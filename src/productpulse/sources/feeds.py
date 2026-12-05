"""Generic RSS 2.0 / Atom feeds.

* ``competitors[].feeds`` -- competitor changelogs and blogs; every entry is a
  "competitor move".
* ``feeds`` -- anything else that may mention you (Google Alerts RSS, a
  newsletter, a blog search feed). Entries must match your keywords.

XML hardening: documents containing a DOCTYPE/ENTITY declaration are rejected
before parsing, so entity-expansion and external-entity tricks never run.
"""

from __future__ import annotations

import hashlib
import xml.etree.ElementTree as ET

from productpulse.models import Item
from productpulse.net import FetchError
from productpulse.sources import Context, Source, register
from productpulse.sources._util import parse_date, slug
from productpulse.text import strip_html

ATOM = "{http://www.w3.org/2005/Atom}"
CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"
DC_DATE = "{http://purl.org/dc/elements/1.1/}date"


def parse_feed(body: bytes) -> list[dict[str, str]]:
    """Parse RSS or Atom into a list of {title, link, summary, date, id} dicts."""
    head = body[:4096].lower()
    if b"<!doctype" in head or b"<!entity" in body.lower():
        raise FetchError("feed contains a DOCTYPE/ENTITY declaration; refusing to parse")
    try:
        root = ET.fromstring(body)  # noqa: S314  (DOCTYPE/ENTITY rejected above; stdlib only)
    except ET.ParseError as e:
        raise FetchError(f"feed is not well-formed XML: {e}") from e
    out: list[dict[str, str]] = []
    if root.tag == f"{ATOM}feed":
        for e in root.findall(f"{ATOM}entry"):
            link = ""
            for ln in e.findall(f"{ATOM}link"):
                if ln.get("rel", "alternate") == "alternate" and ln.get("href"):
                    link = ln.get("href", "")
                    break
            out.append(
                {
                    "title": (e.findtext(f"{ATOM}title") or "").strip(),
                    "link": link,
                    "summary": e.findtext(f"{ATOM}summary") or e.findtext(f"{ATOM}content") or "",
                    "date": e.findtext(f"{ATOM}published") or e.findtext(f"{ATOM}updated") or "",
                    "id": (e.findtext(f"{ATOM}id") or link).strip(),
                }
            )
        return out
    channel = root.find("channel")
    if root.tag != "rss" or channel is None:
        raise FetchError("not an RSS 2.0 or Atom feed")
    for e in channel.findall("item"):
        link = (e.findtext("link") or "").strip()
        out.append(
            {
                "title": (e.findtext("title") or "").strip(),
                "link": link,
                "summary": e.findtext(CONTENT) or e.findtext("description") or "",
                "date": e.findtext("pubDate") or e.findtext(DC_DATE) or "",
                "id": (e.findtext("guid") or link).strip(),
            }
        )
    return out


@register
class FeedsSource(Source):
    name = "feeds"
    description = "RSS/Atom feeds: competitor changelogs + any feed that may mention you"

    def enabled(self, ctx: Context) -> bool:
        return bool(ctx.config.feeds or any(c.feeds for c in ctx.config.competitors))

    def collect(self, ctx: Context) -> list[Item]:
        jobs: list[tuple[str, str, str | None]] = [(f.url, f.name, None) for f in ctx.config.feeds]
        for c in ctx.config.competitors:
            jobs.extend((u, f"{c.name} changelog", c.name) for u in c.feeds)
        items: list[Item] = []
        for url, name, competitor in jobs:
            fixture = "feed-" + hashlib.sha256(url.encode()).hexdigest()[:12] + ".xml"
            try:
                entries = parse_feed(ctx.transport.get(url, fixture=fixture))
            except FetchError as e:
                ctx.warn(f"feeds {url}: {e}")
                continue
            for e in entries[: ctx.config.max_items_per_source]:
                created = parse_date(e["date"])
                link = e["link"]
                if created is None or not link.startswith("https://"):
                    continue
                title = strip_html(e["title"])
                if competitor and competitor.lower() not in title.lower():
                    title = f"{competitor}: {title}"
                items.append(
                    Item(
                        source="feeds",
                        id=f"{slug(name or url)[:40]}-{hashlib.sha256(e['id'].encode()).hexdigest()[:10]}",
                        kind="release" if competitor else "mention",
                        title=title,
                        text=strip_html(e["summary"])[:4000],
                        url=link,
                        created=created,
                        competitor=competitor,
                        channel=name or url,
                        targeted=competitor is not None,
                    )
                )
        return items
