from __future__ import annotations

import io
import unittest
import urllib.error
from datetime import timedelta

from helpers import FIXTURES, NOW, FakeTransport, cfg
from productpulse import engine
from productpulse.net import FetchError, FixtureMissing, FixtureTransport, LiveTransport, safe_fixture_name
from productpulse.sources import REGISTRY, Context, Source, get_sources, register
from productpulse.sources.appstore import AppStoreSource
from productpulse.sources.feeds import FeedsSource, parse_feed
from productpulse.sources.github_releases import GitHubReleasesSource
from productpulse.sources.hackernews import HackerNewsSource
from productpulse.sources.reddit import RedditSource


def ctx(c, transport, env=None):
    return Context(config=c, transport=transport, now=NOW, since=NOW - timedelta(days=c.window_days), env=env or {})


class TestRegistry(unittest.TestCase):
    def test_builtins_registered(self):
        self.assertTrue({"hackernews", "reddit", "appstore", "github_releases", "feeds"} <= set(get_sources()))

    def test_custom_source_plugs_in(self):
        class Dummy(Source):
            name = "dummy-test"

            def collect(self, ctx):
                from helpers import item

                return [item(source="dummy-test", id="d1")]

        register(Dummy)
        try:
            c = cfg(sources=["dummy-test"])
            raw, warnings = engine.collect(c, FakeTransport({}), NOW)
            self.assertEqual([i.id for i in raw], ["d1"])
            self.assertEqual(warnings, [])
        finally:
            REGISTRY.pop("dummy-test")

    def test_failing_source_becomes_warning(self):
        c = cfg(sources=["hackernews", "nope"])
        raw, warnings = engine.collect(c, FakeTransport({}), NOW)
        self.assertEqual(raw, [])
        self.assertTrue(any("hackernews" in w for w in warnings))
        self.assertTrue(any("unknown source 'nope'" in w for w in warnings))


class TestHackerNews(unittest.TestCase):
    def test_parse_story_and_comment(self):
        t = FakeTransport(
            {
                "hackernews-lumenote.json": {
                    "hits": [
                        {
                            "objectID": "1",
                            "created_at_i": int(NOW.timestamp()),
                            "title": "Lumenote &amp; me",
                            "url": "https://x.example",
                            "points": 5,
                            "num_comments": 2,
                            "_tags": ["story"],
                        },
                        {
                            "objectID": "2",
                            "created_at_i": int(NOW.timestamp()),
                            "comment_text": "<p>I <i>love</i> Lumenote</p>",
                            "story_title": "S",
                            "_tags": ["comment"],
                        },
                        {"bad": True},
                    ]
                }
            }
        )
        items = HackerNewsSource().collect(ctx(cfg(), t))
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0].title, "Lumenote & me")
        self.assertEqual(items[0].url, "https://news.ycombinator.com/item?id=1")
        self.assertEqual(items[1].text, "I love Lumenote")
        self.assertIn("numericFilters=created_at_i", t.calls[0][0])
        self.assertTrue(t.calls[0][0].startswith("https://hn.algolia.com/"))

    def test_bad_shape_raises(self):
        with self.assertRaises(FetchError):
            HackerNewsSource().collect(ctx(cfg(), FakeTransport({"hackernews-lumenote.json": {"nope": 1}})))


class TestReddit(unittest.TestCase):
    def test_search_and_subreddits(self):
        c = cfg(subreddits=["lumenote", "productivity"])
        post = {
            "data": {
                "id": "a",
                "title": "Lumenote rocks",
                "permalink": "/r/productivity/comments/a/x/",
                "created_utc": NOW.timestamp(),
                "score": 3,
                "num_comments": 1,
                "subreddit": "productivity",
            }
        }
        nsfw = {"data": {**post["data"], "id": "b", "over_18": True}}
        listing = {"data": {"children": [post, nsfw]}}
        t = FakeTransport({"reddit-search.json": listing, "reddit-r-lumenote.json": listing, "reddit-r-productivity.json": listing})
        items = RedditSource().collect(ctx(c, t))
        urls = [u for u, _, _ in t.calls]
        self.assertIn("/r/lumenote/new.json", urls[1])  # product subreddit: read newest posts
        self.assertIn("/r/productivity/search.json", urls[2])
        self.assertIn("restrict_sr=1", urls[2])
        self.assertEqual(len(items), 3)  # NSFW skipped
        self.assertTrue(items[1].targeted)
        self.assertFalse(items[0].targeted)

    def test_reddit_failure_is_warning(self):
        context = ctx(cfg(), FakeTransport({}))
        self.assertEqual(RedditSource().collect(context), [])
        self.assertTrue(context.warnings)


class TestAppStore(unittest.TestCase):
    def test_parse_reviews_skip_metadata(self):
        c = cfg(apps=[{"id": "1600000001", "country": "us"}])
        t = FixtureTransport(FIXTURES)
        items = AppStoreSource().collect(ctx(c, t))
        self.assertTrue(all(i.kind == "review" and 1 <= i.rating <= 5 for i in items))
        self.assertEqual(len(items), 28)
        self.assertIn("itunes.apple.com/us/rss/customerreviews/page=1/id=1600000001/sortby=mostrecent/json", t.requests[0])

    def test_single_entry_dict(self):
        c = cfg(apps=[{"id": "1", "country": "gb"}])
        entry = {
            "im:rating": {"label": "4"},
            "id": {"label": "9"},
            "updated": {"label": "2026-12-01T00:00:00-07:00"},
            "title": {"label": "t"},
            "content": {"label": "c"},
        }
        t = FakeTransport({"appstore-1-gb-p1.json": {"feed": {"entry": entry}}})
        items = AppStoreSource().collect(ctx(c, t))
        self.assertEqual(items[0].rating, 4)
        self.assertEqual(items[0].url, "https://apps.apple.com/gb/app/id1?see-all=reviews")


class TestGitHub(unittest.TestCase):
    def test_token_header_and_drafts(self):
        c = cfg(competitors=[{"name": "Inkroot", "github": ["inkroot-app/inkroot"]}])
        t = FixtureTransport(FIXTURES)
        fake = FakeTransport({"github-inkroot-app-inkroot.json": (FIXTURES / "github-inkroot-app-inkroot.json").read_bytes()})
        items = GitHubReleasesSource().collect(ctx(c, fake, env={"GITHUB_TOKEN": "t0ken"}))
        self.assertEqual(fake.calls[0][2]["Authorization"], "Bearer t0ken")
        self.assertTrue(fake.calls[0][0].startswith("https://api.github.com/repos/inkroot-app/inkroot/releases"))
        self.assertEqual(len(items), 4)  # draft skipped
        self.assertTrue(all(i.competitor == "Inkroot" for i in items))
        no_token = FakeTransport(fake.responses)
        GitHubReleasesSource().collect(ctx(c, no_token))
        self.assertNotIn("Authorization", no_token.calls[0][2])
        self.assertIsNotNone(t)


class TestFeeds(unittest.TestCase):
    RSS = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>
      <item><title>v2 &amp; more</title><link>https://a.example/v2</link><pubDate>Tue, 01 Dec 2026 10:00:00 GMT</pubDate>
      <description>&lt;b&gt;Big&lt;/b&gt; release</description></item>
      <item><title>bad link</title><link>javascript:alert(1)</link><pubDate>Tue, 01 Dec 2026 10:00:00 GMT</pubDate></item>
      </channel></rss>"""
    ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom"><title>t</title>
      <entry><title>Lumenote news</title><link href="https://b.example/1"/><id>1</id><updated>2026-12-02T00:00:00Z</updated>
      <summary>hello</summary></entry></feed>"""

    def test_parse_rss_and_atom(self):
        rss = parse_feed(self.RSS)
        self.assertEqual(rss[0]["title"], "v2 & more")
        atom = parse_feed(self.ATOM)
        self.assertEqual(atom[0]["link"], "https://b.example/1")

    def test_rejects_entities(self):
        bomb = b'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">]><rss><channel></channel></rss>'
        with self.assertRaises(FetchError):
            parse_feed(bomb)
        with self.assertRaises(FetchError):
            parse_feed(b"<html><body>not a feed</body></html>")

    def test_competitor_feed_items(self):
        import hashlib

        url = "https://c.example/changelog.rss"
        key = "feed-" + hashlib.sha256(url.encode()).hexdigest()[:12] + ".xml"
        c = cfg(competitors=[{"name": "Notefold", "feeds": [url]}])
        items = FeedsSource().collect(ctx(c, FakeTransport({key: self.RSS})))
        self.assertEqual(len(items), 1)  # javascript: link dropped
        self.assertEqual(items[0].kind, "release")
        self.assertEqual(items[0].title, "Notefold: v2 & more")
        self.assertEqual(items[0].text, "Big release")


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeOpener:
    def __init__(self, results):
        self.results = list(results)
        self.requests = []

    def open(self, req, timeout=None):
        self.requests.append((req, timeout))
        r = self.results.pop(0)
        if isinstance(r, Exception):
            raise r
        return FakeResp(r)


class TestLiveTransport(unittest.TestCase):
    def test_https_only(self):
        with self.assertRaises(FetchError):
            LiveTransport(opener=FakeOpener([])).get("http://example.com", fixture="x")
        with self.assertRaises(FetchError):
            FixtureTransport(FIXTURES).get("file:///etc/passwd", fixture="x")

    def test_user_agent_timeout_and_size_cap(self):
        op = FakeOpener([b"ok", b"x" * 20])
        lt = LiveTransport(opener=op, sleep=lambda s: None, max_bytes=10)
        self.assertEqual(lt.get("https://api.example.com/a", fixture="a"), b"ok")
        req, timeout = op.requests[0]
        self.assertTrue(req.get_header("User-agent").startswith("product-pulse/"))
        self.assertNotIn("@", req.get_header("User-agent"))
        self.assertEqual(timeout, 15.0)
        with self.assertRaises(FetchError):
            lt.get("https://api.example.com/b", fixture="b")

    def test_retry_on_429_honours_retry_after(self):
        import email.message

        hdrs = email.message.Message()
        hdrs["Retry-After"] = "7"
        err = urllib.error.HTTPError("https://www.reddit.com/x", 429, "Too Many", hdrs, None)
        sleeps = []
        op = FakeOpener([err, b"done"])
        lt = LiveTransport(opener=op, sleep=sleeps.append, clock=lambda: 1000.0)
        self.assertEqual(lt.get("https://www.reddit.com/x", fixture="x"), b"done")
        self.assertIn(7.0, sleeps)

    def test_gives_up_on_404(self):
        err = urllib.error.HTTPError("https://a.example/x", 404, "NF", None, None)
        with self.assertRaises(FetchError):
            LiveTransport(opener=FakeOpener([err]), sleep=lambda s: None).get("https://a.example/x", fixture="x")

    def test_polite_delay_per_host(self):
        sleeps = []
        lt = LiveTransport(opener=FakeOpener([b"1", b"2"]), sleep=sleeps.append, clock=lambda: 50.0)
        lt.get("https://www.reddit.com/a", fixture="a")
        lt.get("https://www.reddit.com/b", fixture="b")
        self.assertEqual(sleeps, [2.0])

    def test_fixture_names_are_safe(self):
        self.assertEqual(safe_fixture_name("../../etc/passwd"), "etc-passwd")
        with self.assertRaises(FixtureMissing):
            FixtureTransport(FIXTURES).get("https://x.example", fixture="../pyproject.toml")


if __name__ == "__main__":
    unittest.main()
