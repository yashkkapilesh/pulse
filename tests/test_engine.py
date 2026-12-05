from __future__ import annotations

import unittest
from datetime import timedelta

from helpers import NOW, cfg, item
from productpulse import engine, scoring, sentiment
from productpulse.config import ConfigError, from_dict
from productpulse.dedupe import dedupe
from productpulse.text import count_phrase, normalize_url, title_similarity
from productpulse.themes import build_themes


class TestConfig(unittest.TestCase):
    def test_minimal_defaults(self):
        c = from_dict({"product": "Acme"})
        self.assertEqual(c.keywords, ["Acme"])
        self.assertEqual(c.window_days, 30)
        self.assertIn("hackernews", c.sources)

    def test_requires_product(self):
        with self.assertRaises(ConfigError):
            from_dict({"keywords": ["x"]})

    def test_rejects_bad_values(self):
        with self.assertRaises(ConfigError):
            from_dict({"product": "A", "window_days": 0})
        with self.assertRaises(ConfigError):
            from_dict({"product": "A", "apps": [{"id": "abc"}]})
        with self.assertRaises(ConfigError):
            from_dict({"product": "A", "competitors": [{"name": "B", "github": ["not-a-repo"]}]})
        with self.assertRaises(ConfigError):
            from_dict({"product": "A", "subreddits": ["bad/name"]})

    def test_shorthand_forms(self):
        c = from_dict(
            {"product": "A", "apps": ["123"], "feeds": ["https://x.example/f.xml"], "competitors": ["B"], "subreddits": ["r/foo"]}
        )
        self.assertEqual(c.apps[0].country, "us")
        self.assertEqual(c.feeds[0].url, "https://x.example/f.xml")
        self.assertEqual(c.competitors[0].keywords, ["B"])
        self.assertEqual(c.subreddits, ["foo"])


class TestText(unittest.TestCase):
    def test_normalize_url(self):
        a = normalize_url("http://www.Example.com/post/?utm_source=x&b=2&a=1#frag")
        b = normalize_url("https://example.com/post?a=1&b=2")
        self.assertEqual(a, b)
        self.assertEqual(normalize_url("https://old.reddit.com/r/x/"), "https://reddit.com/r/x")

    def test_title_similarity(self):
        self.assertGreater(title_similarity("Lumenote 3.0 is out with sync", "Lumenote 3.0 is out with sync!"), 0.99)
        self.assertLess(title_similarity("Lumenote pricing", "Inkroot crashes on launch"), 0.2)

    def test_count_phrase_whole_word(self):
        self.assertEqual(count_phrase("Lumenote, lumenote's and LUMENOTE", "lumenote"), 3)
        self.assertEqual(count_phrase("lumenotes app", "lumenote"), 0)


class TestSentiment(unittest.TestCase):
    def test_basic_labels(self):
        self.assertEqual(sentiment.classify("I love it, fast and beautiful")[0], "positive")
        self.assertEqual(sentiment.classify("Crashes constantly, buggy and slow")[0], "negative")
        self.assertEqual(sentiment.classify("Released version 3 today")[0], "neutral")

    def test_negation_flips(self):
        self.assertEqual(sentiment.classify("not good, not reliable")[0], "negative")

    def test_rating_dominates(self):
        self.assertEqual(sentiment.classify("love it", rating=1)[0], "negative")
        self.assertEqual(sentiment.classify("crashes sometimes", rating=5)[0], "positive")
        self.assertEqual(sentiment.classify("released", rating=3)[0], "neutral")

    def test_deterministic(self):
        t = "Great app but the price is expensive and sync is slow"
        self.assertEqual(sentiment.score_text(t), sentiment.score_text(t))


class TestScoring(unittest.TestCase):
    def test_engagement_log_scale(self):
        small = scoring.engagement(item(points=10))
        big = scoring.engagement(item(points=10000))
        self.assertLess(big / small, 4)  # one viral post can't drown everything
        self.assertGreater(big, small)

    def test_recency_half_life(self):
        it = item(created=NOW - timedelta(days=7))
        self.assertAlmostEqual(scoring.recency(it, NOW, 7), 0.5)

    def test_rating_extremity(self):
        self.assertGreater(scoring.engagement_raw(item(rating=1)), scoring.engagement_raw(item(rating=3)))

    def test_relevance_capped(self):
        it = item(title="lumenote lumenote lumenote lumenote", text="lumenote " * 10)
        self.assertEqual(scoring.relevance(it, ["lumenote"]), 2.5)

    def test_score_formula(self):
        it = item(points=100, comments=0, created=NOW, title="Lumenote")
        s = scoring.score_item(it, now=NOW, half_life_days=7, keywords=["lumenote"], source_weight=1.0)
        import math

        self.assertAlmostEqual(s, 10 * (1 + math.log1p(100)) * 1.0 * 1.5)

    def test_rank_ties_deterministic(self):
        a, b = item(id="a"), item(id="b")
        a.score = b.score = 5
        self.assertEqual([i.id for i in scoring.rank([b, a])], ["a", "b"])


class TestDedupe(unittest.TestCase):
    def test_same_link_merges_and_sums(self):
        hn = item(
            source="hackernews",
            id="1",
            title="Lumenote open protocol",
            url="https://news.ycombinator.com/item?id=1",
            link="https://lumenote.example.com/blog/x?utm_source=hn",
            points=100,
        )
        rd = item(
            id="2",
            title="Totally different words here",
            url="https://www.reddit.com/r/a/comments/2/",
            link="https://lumenote.example.com/blog/x",
            points=50,
        )
        out = dedupe([rd, hn])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].id, "1")
        self.assertEqual(out[0].points, 150)
        self.assertEqual(out[0].also_seen, ["https://www.reddit.com/r/a/comments/2/"])

    def test_similar_titles_merge(self):
        a = item(id="a", title="Lumenote 3.0 is out and the encrypted sync is fantastic", url="https://r.example/a")
        b = item(id="b", title="Lumenote 3.0 is out and the encrypted sync is fantastic!", url="https://r.example/b")
        self.assertEqual(len(dedupe([a, b])), 1)

    def test_short_titles_and_reviews_never_merge(self):
        a = item(id="a", title="Great app", url="https://r.example/a")
        b = item(id="b", title="Great app", url="https://r.example/b")
        self.assertEqual(len(dedupe([a, b])), 2)
        r1 = item(id="r1", kind="review", url="https://apps.apple.com/x", rating=5)
        r2 = item(id="r2", kind="review", url="https://apps.apple.com/x", rating=5)
        self.assertEqual(len(dedupe([r1, r2])), 2)


class TestAnalyze(unittest.TestCase):
    def test_filters(self):
        c = cfg(exclude=["lumenote cosmetics"])
        raw = [
            item(id="ok"),
            item(id="ok"),  # exact duplicate uid
            item(id="old", created=NOW - timedelta(days=40)),
            item(id="excl", title="Lumenote Cosmetics cream"),
            item(id="irrelevant", title="Something else entirely"),
            item(id="targeted", title="No keyword", targeted=True, kind="review", rating=5),
        ]
        d = engine.analyze(c, raw, NOW)
        self.assertEqual({i.id for i in d.mentions}, {"ok", "targeted"})
        self.assertEqual(d.stats["dropped"], {"duplicate": 1, "excluded": 1, "irrelevant": 1, "outside_window": 1})

    def test_competitor_items_separated(self):
        d = engine.analyze(cfg(), [item(id="m"), item(id="c", competitor="Inkroot", kind="release", targeted=True)], NOW)
        self.assertEqual([i.id for i in d.competitor_moves], ["c"])
        self.assertEqual(d.stats["competitor_moves"], 1)

    def test_empty_digest(self):
        d = engine.analyze(cfg(), [], NOW)
        self.assertEqual(d.stats["mentions"], 0)
        self.assertIn("Quiet period", d.summary)


class TestThemes(unittest.TestCase):
    def test_taxonomy_and_emergent(self):
        its = [
            item(id=str(i), title=t)
            for i, t in enumerate(
                [
                    "Lumenote is too expensive",
                    "Price went up again",
                    "Sync conflict lost data",
                    "Widgets widgets",
                    "widgets broken",
                    "widgets blank",
                ]
            )
        ]
        for it in its:
            it.sentiment = "neutral"
        themes = {t.name: t for t in build_themes(its, ignore_words=["lumenote"])}
        self.assertEqual(themes["Pricing & plans"].count, 2)
        self.assertIn("Sync & offline", themes)
        self.assertIn("“widgets”", themes)


if __name__ == "__main__":
    unittest.main()
