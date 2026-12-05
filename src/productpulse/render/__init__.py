"""Renderers: Markdown, HTML, JSON, SVG share card, badge."""

from __future__ import annotations

import re
import urllib.parse

from productpulse.models import Digest, Item
from productpulse.text import strip_html, truncate

SOURCE_NAMES = {
    "hackernews": "Hacker News",
    "reddit": "Reddit",
    "appstore": "App Store",
    "github_releases": "GitHub",
    "feeds": "RSS",
}


STAR = "\u2605"


def source_name(s: str) -> str:
    return SOURCE_NAMES.get(s, s)


def safe_url(url: str) -> str:
    """Return the URL only if it is http(s); otherwise an empty string."""
    try:
        p = urllib.parse.urlsplit(url or "")
    except ValueError:
        return ""
    return url if p.scheme in ("https", "http") and p.netloc else ""


def headline(d: Digest) -> str:
    s = d.stats
    bits = [f"{s['mentions']} mentions", f"{s['positive_pct']}% positive"]
    if s["avg_rating"] is not None:
        bits.append(f"{s['avg_rating']:.1f}★ avg")
    if s["competitor_moves"]:
        bits.append(f"{s['competitor_moves']} competitor moves")
    return " · ".join(bits)


def engagement_label(it: Item) -> str:
    if it.kind == "review":
        votes = f" · {it.points} helpful" if it.points else ""
        return STAR * (it.rating or 0) + votes
    bits = []
    if it.points:
        bits.append(f"{it.points} {'reactions' if it.kind == 'release' else 'pts'}")
    if it.comments:
        bits.append(f"{it.comments} comments")
    return " · ".join(bits) or "–"


_MD_HEADING = re.compile(r"^\s{0,3}#{1,6}\s*")


def first_line(text: str, n: int = 160) -> str:
    """First meaningful non-heading line of a (markdown) body, plain text."""
    heading = ""
    for raw in (text or "").splitlines():
        is_heading = bool(_MD_HEADING.match(raw))
        line = _MD_HEADING.sub("", raw).strip().lstrip("-*+ ").strip()
        line = strip_html(line).replace("**", "").replace("`", "")
        if len(line) <= 3:
            continue
        if is_heading:
            heading = heading or line
            continue
        return truncate(line, n)
    return truncate(heading, n)


def notable_reviews(d: Digest, n: int = 3) -> tuple[list[Item], list[Item]]:
    reviews = [i for i in d.mentions if i.kind == "review" and i.text]
    loved = sorted((i for i in reviews if i.sentiment == "positive"), key=lambda i: (-(i.rating or 0), -i.score))[:n]
    hurting = sorted((i for i in reviews if i.sentiment == "negative"), key=lambda i: ((i.rating or 0), -i.score))[:n]
    return loved, hurting


def period(d: Digest) -> str:
    a, b = d.window_start, d.window_end
    if a.year == b.year:
        return f"{a:%b} {a.day} – {b:%b} {b.day}, {b.year}"
    return f"{a:%b} {a.day}, {a.year} – {b:%b} {b.day}, {b.year}"


def badge_url(d: Digest) -> str:
    s = d.stats
    color = "brightgreen" if s["positive_pct"] >= 60 else ("yellow" if s["positive_pct"] >= 40 else "red")
    msg = f"{s['mentions']} mentions · {s['positive_pct']}% positive"

    def enc(x: str) -> str:
        return urllib.parse.quote(x.replace("-", "--").replace("_", "__"), safe="")

    return f"https://img.shields.io/badge/{enc('pulse (30d)' if d.window_days == 30 else f'pulse ({d.window_days}d)')}-{enc(msg)}-{color}"


def badge_markdown(d: Digest) -> str:
    return f"[![pulse]({badge_url(d)})](https://github.com/yashkkapilesh/pulse)"
