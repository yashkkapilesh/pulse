"""Apple App Store customer reviews via the public RSS (JSON flavour, no key)."""

from __future__ import annotations

import urllib.parse
from typing import Any

from productpulse.models import Item
from productpulse.net import FetchError, FixtureMissing
from productpulse.sources import Context, Source, register
from productpulse.sources._util import as_int, parse_date, parse_json

FEED = "https://itunes.apple.com/{country}/rss/customerreviews/page={page}/id={id}/sortby=mostrecent/json"


def _label(obj: Any) -> str:
    if isinstance(obj, dict):
        v = obj.get("label", "")
        return v if isinstance(v, str) else str(v)
    return ""


@register
class AppStoreSource(Source):
    name = "appstore"
    description = "Apple App Store customer reviews (public RSS JSON, keyless)"
    targeted = True

    def enabled(self, ctx: Context) -> bool:
        return bool(ctx.config.apps)

    def collect(self, ctx: Context) -> list[Item]:
        items: list[Item] = []
        for app in ctx.config.apps:
            for page in range(1, ctx.config.appstore_pages + 1):
                url = FEED.format(country=urllib.parse.quote(app.country), page=page, id=urllib.parse.quote(app.id))
                try:
                    body = ctx.transport.get(url, fixture=f"appstore-{app.id}-{app.country}-p{page}.json")
                except FixtureMissing:
                    break
                data = parse_json(body, "appstore")
                feed = data.get("feed") if isinstance(data, dict) else None
                if not isinstance(feed, dict):
                    raise FetchError("appstore: unexpected response shape")
                entries = feed.get("entry") or []
                if isinstance(entries, dict):
                    entries = [entries]
                page_items = [it for e in entries if (it := self._to_item(e, app.id, app.country, app.name))]
                items.extend(page_items)
                if not page_items:
                    break
                oldest = min(i.created for i in page_items)
                if oldest < ctx.since:
                    break
        return items

    @staticmethod
    def _to_item(e: Any, app_id: str, country: str, app_name: str) -> Item | None:
        if not isinstance(e, dict) or "im:rating" not in e:
            return None  # the first entry of some feeds is app metadata, not a review
        rid = _label(e.get("id"))
        created = parse_date(_label(e.get("updated")))
        if not rid or created is None:
            return None
        rating = max(1, min(5, as_int(_label(e.get("im:rating"))) or 3))
        author = e.get("author") or {}
        return Item(
            source="appstore",
            id=f"{app_id}-{rid}",
            kind="review",
            title=_label(e.get("title")),
            text=_label(e.get("content"))[:4000],
            url=f"https://apps.apple.com/{country}/app/id{app_id}?see-all=reviews",
            created=created,
            author=_label(author.get("name")) if isinstance(author, dict) else "",
            points=max(0, as_int(_label(e.get("im:voteSum")))),
            rating=rating,
            channel=f"App Store {country.upper()}" + (f" · v{_label(e.get('im:version'))}" if e.get("im:version") else ""),
            targeted=True,
        )
