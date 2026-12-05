"""Markdown digest, written like a short weekly newsletter.

It is what gets committed to repos, pasted into Slack/Notion and added to the
GitHub job summary, so it reads top to bottom as prose: headline, the numbers,
the top stories, what reviewers said, themes, competitor moves, sources.
"""

from __future__ import annotations

import re

from productpulse import __version__
from productpulse.models import Digest, Item
from productpulse.render import (
    FAMILY_LINE,
    REPO_URL,
    STAR,
    badge_markdown,
    bucket_days,
    daily,
    engagement_parts,
    finding,
    first_line,
    lede,
    notable_reviews,
    peak,
    period,
    rating_text,
    safe_url,
    short_date,
    source_name,
    where,
)
from productpulse.text import truncate

_MD_SPECIAL = re.compile(r"([\\`*_\[\]<>|#])")
SPARK = "▁▂▃▄▅▆▇█"


def esc(s: str) -> str:
    """Escape user-derived text for inline Markdown (also neutralises raw HTML)."""
    s = (s or "").replace("\r", " ").replace("\n", " ")
    return _MD_SPECIAL.sub(r"\\\1", s)


def link(text: str, url: str) -> str:
    u = safe_url(url)
    if not u:
        return esc(text)
    u = u.replace(" ", "%20").replace("(", "%28").replace(")", "%29")
    return f"[{esc(text)}]({u})"


def sparkline(values: list[int]) -> str:
    """One block character per value; zero is a baseline dot so empty days stay visible."""
    mx = max(values, default=0)
    if mx <= 0:
        return "·" * len(values)
    return "".join("·" if v == 0 else SPARK[min(len(SPARK) - 1, round(v / mx * (len(SPARK) - 1)))] for v in values)


def _date(it: Item) -> str:
    return short_date(it.created.date())


def _eng(it: Item) -> str:
    return " and ".join(f"{n} {u}" for n, u in engagement_parts(it))


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def render(d: Digest) -> str:
    s = d.stats
    out: list[str] = []
    w = out.append

    w(f"# {esc(finding(d))}")
    w("")
    w(f"**{esc(d.product)} Pulse**, {d.window_days}-day edition, {period(d)}")
    w("")
    w(esc(lede(d)))
    w("")

    # the numbers, as one small table (renders as a clean row on GitHub)
    heads = ["Mentions", "Positive", "Negative"]
    vals = [f"**{s['mentions']:,}**", f"**{s['positive_pct']}%**", f"**{s['negative_pct']}%**"]
    if s["avg_rating"] is not None:
        heads.append("App Store")
        vals.append(f"**{rating_text(d)}** of 5 ({_plural(s['reviews'], 'review')})")
    heads.append("Competitor moves")
    vals.append(f"**{s['competitor_moves']}**")
    w("| " + " | ".join(heads) + " |")
    w("|" + "|".join("---:" for _ in heads) + "|")
    w("| " + " | ".join(vals) + " |")
    w("")

    if d.summary_source != "template":
        w(f"> {esc(d.summary)}")
        w(">")
        w(f"> _Written by {esc(d.summary_source)} from the computed numbers. Every number in this digest is computed by pulse._")
        w("")

    if d.warnings:
        w("<details><summary>Some sources could not be read</summary>")
        w("")
        for msg in d.warnings:
            w(f"- {esc(msg)}")
        w("")
        w("</details>")
        w("")

    # the month at a glance
    days = daily(d)
    if days and s["mentions"]:
        step = bucket_days(d)
        idx, _lead = peak(d, days)
        unit = "day" if step == 1 else "week"
        w(f"## The {d.window_days} days at a glance")
        w("")
        w("```text")
        first, last = short_date(days[0].start), short_date(days[-1].start)
        line = sparkline([x.total for x in days])
        w(line)
        w(first + last.rjust(max(1, len(line) - len(first))))
        w("```")
        w("")
        if idx >= 0:
            busiest = days[idx]
            when = short_date(busiest.start) if step == 1 else f"the week of {short_date(busiest.start)}"
            msg = f"One bar per {unit}. The busiest {unit} was {when}, with {_plural(busiest.total, 'mention')}"
            msg += f" ({busiest.positive} positive, {busiest.negative} negative)."
            w(msg)
            w("")

    # top stories
    top_n = int(s.get("top_n", 10))
    items = d.mentions[:top_n]
    w("## Top stories")
    w("")
    if items:
        lead_it, rest = items[0], items[1:]
        w(f"### {link(lead_it.title, lead_it.url)}")
        w("")
        bits = [f"{esc(where(lead_it))}, {_date(lead_it)}"]
        eng = _eng(lead_it)
        if eng:
            bits.append(eng)
        w(f"{'. '.join(bits)}. {lead_it.sentiment.capitalize()}.")
        ex = first_line(lead_it.text, 240) if lead_it.text else ""
        if ex:
            w("")
            w(f"> {esc(ex)}")
        w("")
        if rest:
            w("**Also making the rounds**")
            w("")
            for it in rest:
                eng = _eng(it)
                tail = f"{esc(where(it))}, {_date(it)}" + (f", {eng}" if eng else "")
                w(f"- {link(truncate(it.title, 110), it.url)}  ")
                w(f"  {tail}. {it.sentiment.capitalize()}.")
            w("")
    else:
        w("_Nothing about this product turned up in this window._")
        w("")

    # reviews
    loved, hurting = notable_reviews(d)
    if s["reviews"] or loved or hurting:
        w("## What reviewers said")
        w("")
        if s["avg_rating"] is not None:
            words = {"5": "five", "4": "four", "3": "three", "2": "two", "1": "one"}
            hist = ", ".join(f"{v} {words.get(k, k)}-star" for k, v in s["rating_histogram"].items() if v)
            w(f"App Store reviews averaged **{rating_text(d)} out of 5** across {_plural(s['reviews'], 'review')} ({hist}).")
            w("")
        for title, group in (("Praise", loved), ("Complaints", hurting)):
            if not group:
                continue
            w(f"**{title}**")
            w("")
            for it in group:
                w(f"> {STAR * (it.rating or 0)} **{esc(it.title)}**  ")
                w(f"> {esc(truncate(it.text, 280))}  ")
                w(f"> {esc(it.author or 'Anonymous')}, {_date(it)}, {link(where(it), it.url)}")
                w("")

    # themes
    w("## What people talked about")
    w("")
    if d.themes:
        for t in d.themes[:8]:
            if t.positive > t.negative * 2:
                verdict = "mostly praise"
            elif t.negative > t.positive * 2:
                verdict = "mostly complaints"
            else:
                verdict = "mixed"
            ex = d.item_by_uid(t.examples[0]) if t.examples else None
            line = f"- **{esc(t.name)}**, {_plural(t.count, 'mention')}: {verdict} ({t.positive} positive, {t.negative} negative)."
            if ex:
                line += f" For example: {link(truncate(ex.title, 80), ex.url)}"
            w(line)
    else:
        w("_Not enough mentions to find themes._")
    w("")

    # competitors, grouped by competitor
    w("## Competitor moves")
    w("")
    if d.competitor_moves:
        groups: dict[str, list[Item]] = {}
        for it in d.competitor_moves[:12]:
            groups.setdefault(it.competitor or "Other", []).append(it)
        for comp, its in groups.items():
            w(f"**{esc(comp)}**")
            w("")
            for it in its:
                summary = first_line(it.text)
                line = f"- {link(it.title, it.url)}, {_date(it)}"
                if it.points:
                    line += f", {it.points} reactions"
                line += "."
                if summary and summary != it.title:
                    line += f" {esc(summary)}" + ("" if summary[-1:] in ".!?…" else ".")
                w(line)
            w("")
    else:
        w("_No competitor releases or changelog entries in this window._")
        w("")

    # sources
    w("## Where it came from")
    w("")
    srcs = ", ".join(f"{source_name(src)} {cnt}" for src, cnt in s["by_source"].items())
    para = f"Mentions by source: {srcs}." if srcs else "No mentions from any source."
    dropped = s["dropped"]
    if dropped:
        n = sum(dropped.values())
        why = ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in dropped.items())
        para += f" Filtered out {_plural(n, 'item')}: {why}."
    w(para)
    w("")
    w(
        "Stories are ranked by score = 10 × source weight × (1 + ln(1 + points + 2 × comments + rating extremity)) "
        "× 0.5^(age / half-life) × keyword relevance. Sentiment comes from a transparent word lexicon; star ratings "
        "decide it for reviews. Same input, same digest."
    )
    w("")
    w("---")
    w("")
    llm = f" Summary written by {esc(d.summary_source)}." if d.summary_source != "template" else ""
    w(
        f"<sub><b>pulse</b> &nbsp; {FAMILY_LINE} &nbsp; [{REPO_URL}](https://{REPO_URL})<br>"
        f"Generated locally by pulse v{__version__} on {d.generated_at:%Y-%m-%d} from public posts. "
        f"No tracking, nothing uploaded.{llm}</sub>"
    )
    w("")
    w(badge_markdown(d))
    w("")
    return "\n".join(out)
