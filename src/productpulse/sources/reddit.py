"""Reddit posts via the public JSON endpoints (no key).

* Global search for your keywords across Reddit.
* For each configured subreddit: if the subreddit *is* your product (its name
  matches a keyword, e.g. r/lumenote) we read its newest posts; otherwise we
  search that subreddit for your keywords.

Politeness: descriptive User-Agent, >= 2 s between requests (see ``net.py``),
retries with backoff and ``Retry-After`` on HTTP 429.
"""

from __future__ import annotations

import urllib.parse

from productpulse.models import Item
from productpulse.net import FetchError
from productpulse.sources import Context, Source, register
from productpulse.sources._util import as_int, parse_date, parse_json, slug
from productpulse.text import strip_html

BASE = "https://www.reddit.com"


def _time_filter(days: int) -> str:
    if days <= 1:
        return "day"
    if days <= 7:
        return "week"
    if days <= 31:
        return "month"
    return "year"


def _query(keywords: list[str]) -> str:
    return " OR ".join(f'"{k}"' if " " in k else k for k in keywords)


@register
class RedditSource(Source):
    name = "reddit"
    description = "Reddit search + subreddit posts (public JSON, keyless)"

    def collect(self, ctx: Context) -> list[Item]:
        cfg = ctx.config
        limit = str(min(cfg.max_items_per_source, 100))
        t = _time_filter(cfg.window_days)
        q = _query(cfg.keywords)
        kw_slugs = {slug(k).replace("-", "") for k in cfg.keywords}
        requests: list[tuple[str, str, bool]] = [
            (
                f"{BASE}/search.json?" + urllib.parse.urlencode({"q": q, "sort": "new", "t": t, "limit": limit, "raw_json": "1"}),
                "reddit-search.json",
                False,
            )
        ]
        for sub in cfg.subreddits:
            sub_q = urllib.parse.quote(sub)
            if slug(sub).replace("-", "") in kw_slugs:
                url = f"{BASE}/r/{sub_q}/new.json?" + urllib.parse.urlencode({"limit": limit, "raw_json": "1"})
                requests.append((url, f"reddit-r-{slug(sub)}.json", True))
            else:
                url = f"{BASE}/r/{sub_q}/search.json?" + urllib.parse.urlencode(
                    {"q": q, "restrict_sr": "1", "sort": "new", "t": t, "limit": limit, "raw_json": "1"}
                )
                requests.append((url, f"reddit-r-{slug(sub)}.json", False))

        items: list[Item] = []
        for url, fixture, targeted in requests:
            try:
                data = parse_json(ctx.transport.get(url, fixture=fixture), "reddit")
            except FetchError as e:
                ctx.warn(f"reddit: {e}")
                continue
            children = (data.get("data") or {}).get("children") if isinstance(data, dict) else None
            if not isinstance(children, list):
                ctx.warn("reddit: unexpected response shape")
                continue
            for ch in children:
                d = ch.get("data") if isinstance(ch, dict) else None
                it = self._to_item(d, targeted)
                if it:
                    items.append(it)
        return items

    @staticmethod
    def _to_item(d: dict | None, targeted: bool) -> Item | None:
        if not isinstance(d, dict) or not d.get("id") or d.get("over_18"):
            return None
        created = parse_date(d.get("created_utc"))
        if created is None:
            return None
        permalink = str(d.get("permalink") or "")
        if not permalink.startswith("/r/"):
            return None
        link = str(d.get("url") or "")
        url = BASE + permalink
        return Item(
            source="reddit",
            id=str(d["id"]),
            kind="mention",
            title=strip_html(str(d.get("title") or "")),
            text=strip_html(str(d.get("selftext") or ""))[:4000],
            url=url,
            link="" if link.rstrip("/") == url.rstrip("/") or "/comments/" in link else link,
            created=created,
            author=str(d.get("author") or ""),
            points=as_int(d.get("score")),
            comments=as_int(d.get("num_comments")),
            channel=f"r/{d.get('subreddit', '')}",
            targeted=targeted,
        )
