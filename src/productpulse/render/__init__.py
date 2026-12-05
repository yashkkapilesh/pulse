"""Renderers: Markdown, HTML, JSON, SVG share card, badge."""

from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass, field
from datetime import date, timedelta

from productpulse.models import Digest, Item, Theme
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


# --- editorial helpers shared by every surface ------------------------------------

FAMILY_LINE = "Part of the PM tools family"
REPO_URL = "github.com/yashkkapilesh/pulse"


def short_date(d: date) -> str:
    return f"{d:%b} {d.day}"


def theme_label(t: Theme, *, lower: bool = False) -> str:
    """Theme name for prose. ``lower`` lowercases a leading capital unless it starts an acronym."""
    name = t.name
    if lower and len(name) > 1 and name[0].isupper() and not name[1].isupper():
        name = name[0].lower() + name[1:]
    return name


def praised_theme(d: Digest) -> Theme | None:
    cands = [t for t in d.themes if t.positive > t.negative and t.positive >= 2]
    return max(cands, key=lambda t: (t.positive, t.count, t.name), default=None)


def complained_theme(d: Digest) -> Theme | None:
    cands = [t for t in d.themes if t.negative > t.positive and t.negative >= 2]
    return max(cands, key=lambda t: (t.negative, t.count, t.name), default=None)


def finding(d: Digest) -> str:
    """The digest's headline, written like a newspaper headline. Deterministic."""
    s = d.stats
    n, moves = s["mentions"], s["competitor_moves"]
    if not n:
        if moves:
            return f"No one mentioned {d.product}; competitors shipped {moves} update{'s' if moves != 1 else ''}"
        return f"A quiet month: no one mentioned {d.product}"
    good, bad = praised_theme(d), complained_theme(d)
    if good and bad and good.name != bad.name:
        return f"{theme_label(good)} won praise; {theme_label(bad, lower=True)} drew the complaints"
    if good:
        return f"{s['positive_pct']}% positive, led by praise for {theme_label(good, lower=True)}"
    if bad:
        return f"{theme_label(bad)} drove the complaints, {s['negative_pct']}% negative overall"
    return f"{d.product} came up {n} time{'s' if n != 1 else ''} in {d.window_days} days"


@dataclass
class Day:
    """One bucket of the mentions-per-day chart."""

    start: date
    by_source: dict[str, int] = field(default_factory=dict)
    positive: int = 0
    negative: int = 0
    neutral: int = 0

    @property
    def total(self) -> int:
        return self.positive + self.negative + self.neutral

    @property
    def mood(self) -> str:
        """``positive`` / ``negative`` if one side outnumbers the other, else ``even``."""
        if self.positive > self.negative:
            return "positive"
        if self.negative > self.positive:
            return "negative"
        return "even"


def bucket_days(d: Digest) -> int:
    """Days per bar: daily up to ~two months, weekly beyond that."""
    span = (d.window_end.date() - d.window_start.date()).days + 1
    return 1 if span <= 62 else 7


def daily(d: Digest) -> list[Day]:
    """Own-product mentions per day (or week), stacked by source, with the sentiment split."""
    first, last = d.window_start.date(), d.window_end.date()
    step = bucket_days(d)
    days: list[Day] = []
    cur = first
    while cur <= last:
        days.append(Day(cur))
        cur += timedelta(days=step)
    for it in d.mentions:
        idx = (it.created.date() - first).days // step
        if not 0 <= idx < len(days):
            continue
        day = days[idx]
        day.by_source[it.source] = day.by_source.get(it.source, 0) + 1
        if it.sentiment == "positive":
            day.positive += 1
        elif it.sentiment == "negative":
            day.negative += 1
        else:
            day.neutral += 1
    return days


def peak(d: Digest, days: list[Day]) -> tuple[int, Item | None]:
    """Index of the busiest bucket (latest wins ties) and its highest-ranked mention."""
    if not days or not any(x.total for x in days):
        return -1, None
    idx = max(range(len(days)), key=lambda i: (days[i].total, i))
    step = bucket_days(d)
    lo, hi = days[idx].start, days[idx].start + timedelta(days=step)
    lead = next((it for it in d.mentions if lo <= it.created.date() < hi), None)
    return idx, lead


MOOD_PHRASE = {"positive": "mostly positive", "negative": "mostly negative", "even": "evenly split"}


def peak_head(d: Digest, day: Day) -> str:
    """ "Dec 2, 6 mentions, mostly negative": the busiest bucket with its count and mood (matches the chart dot)."""
    when = short_date(day.start) if bucket_days(d) == 1 else f"Week of {short_date(day.start)}"
    return f"{when}, {day.total} mention{'s' if day.total != 1 else ''}, {MOOD_PHRASE[day.mood]}"


def source_order(d: Digest) -> list[str]:
    """Sources by mention count (biggest first); this is also the stacking order, bottom up."""
    return list(d.stats["by_source"])


def lede(d: Digest) -> str:
    """One sentence of context under the headline."""
    s = d.stats
    n = s["mentions"]
    if not n:
        return f"Nothing about {d.product} turned up on the sources pulse watched between {period(d)}."
    order = source_order(d)
    where = f", most often on {source_name(order[0])}" if order else ""
    days = daily(d)
    idx, lead = peak(d, days)
    text = f"{d.product} came up {n} time{'s' if n != 1 else ''} in {d.window_days} days{where}."
    if idx >= 0 and lead is not None:
        busiest = "Busiest day" if bucket_days(d) == 1 else "Busiest week"
        text += f" {busiest}: {peak_head(d, days[idx])}. Top story: \u201c{truncate(lead.title, 80)}\u201d."
    return text


def rating_text(d: Digest) -> str:
    s = d.stats
    if s["avg_rating"] is None:
        return ""
    return f"{s['avg_rating']:.1f}"


def engagement_parts(it: Item) -> list[tuple[str, str]]:
    """(number, unit) pairs for an item's engagement, e.g. [("412", "points"), ("187", "comments")]."""
    out: list[tuple[str, str]] = []
    if it.kind == "review":
        if it.points:
            out.append((f"{it.points}", "found helpful"))
        return out
    if it.points:
        unit = "reactions" if it.kind == "release" else ("point" if it.points == 1 else "points")
        out.append((f"{it.points:,}", unit))
    if it.comments:
        out.append((f"{it.comments:,}", "comment" if it.comments == 1 else "comments"))
    return out


def where(it: Item) -> str:
    """Source plus channel, written as a byline: "Reddit, r/productivity"."""
    src = source_name(it.source)
    ch = (it.channel or "").strip()
    if it.source == "hackernews":
        return f"{src} comment" if ch.startswith("comment") else src
    if it.source == "appstore" and ch:
        return ch.replace(" · ", ", ")
    return f"{src}, {ch}" if ch else src
