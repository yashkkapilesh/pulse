"""Hacker News stories and comments via the public Algolia search API (no key)."""

from __future__ import annotations

import urllib.parse

from productpulse.models import Item
from productpulse.net import FetchError
from productpulse.sources import Context, Source, register
from productpulse.sources._util import as_int, parse_date, parse_json, slug
from productpulse.text import strip_html, truncate

API = "https://hn.algolia.com/api/v1/search_by_date"


@register
class HackerNewsSource(Source):
    name = "hackernews"
    description = "Hacker News stories + comments (Algolia API, keyless)"

    def collect(self, ctx: Context) -> list[Item]:
        items: list[Item] = []
        since_ts = int(ctx.since.timestamp())
        for kw in ctx.config.keywords:
            params = {
                "query": kw,
                "tags": "(story,comment)",
                "numericFilters": f"created_at_i>{since_ts}",
                "hitsPerPage": str(min(ctx.config.max_items_per_source, 1000)),
            }
            url = f"{API}?{urllib.parse.urlencode(params)}"
            body = ctx.transport.get(url, fixture=f"hackernews-{slug(kw)}.json")
            data = parse_json(body, "hackernews")
            if not isinstance(data, dict) or not isinstance(data.get("hits"), list):
                raise FetchError("hackernews: unexpected response shape")
            for h in data["hits"]:
                it = self._to_item(h)
                if it:
                    items.append(it)
        return items

    @staticmethod
    def _to_item(h: dict) -> Item | None:
        if not isinstance(h, dict) or not h.get("objectID"):
            return None
        created = parse_date(h.get("created_at_i")) or parse_date(h.get("created_at"))
        if created is None:
            return None
        oid = str(h["objectID"])
        tags = h.get("_tags") or []
        hn_url = f"https://news.ycombinator.com/item?id={urllib.parse.quote(oid)}"
        if "comment" in tags or h.get("comment_text"):
            text = strip_html(h.get("comment_text") or "")
            story = strip_html(h.get("story_title") or "")
            title = truncate(text, 110) if text else f"Comment on: {story}"
            return Item(
                source="hackernews",
                id=oid,
                kind="mention",
                title=title,
                text=text,
                url=hn_url,
                created=created,
                author=str(h.get("author") or ""),
                points=as_int(h.get("points")),
                comments=0,
                channel=f"comment on “{truncate(story, 60)}”" if story else "comment",
            )
        return Item(
            source="hackernews",
            id=oid,
            kind="mention",
            title=strip_html(h.get("title") or ""),
            text=strip_html(h.get("story_text") or ""),
            url=hn_url,
            link=str(h.get("url") or ""),
            created=created,
            author=str(h.get("author") or ""),
            points=as_int(h.get("points")),
            comments=as_int(h.get("num_comments")),
            channel="story",
        )
