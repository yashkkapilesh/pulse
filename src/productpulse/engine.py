"""Collect -> filter -> dedupe -> sentiment -> score -> rank -> themes -> stats."""

from __future__ import annotations

import os
from collections import Counter
from datetime import datetime, timedelta, timezone

from productpulse import scoring, sentiment
from productpulse.config import Config
from productpulse.dedupe import dedupe
from productpulse.models import Digest, Item
from productpulse.net import FetchError, Transport
from productpulse.sources import Context, get_sources
from productpulse.text import count_phrase
from productpulse.themes import build_themes


def collect(cfg: Config, transport: Transport, now: datetime, env: dict[str, str] | None = None) -> tuple[list[Item], list[str]]:
    since = now - timedelta(days=cfg.window_days)
    ctx = Context(config=cfg, transport=transport, now=now, since=since, env=dict(env or {}))
    registry = get_sources()
    items: list[Item] = []
    for name in cfg.sources:
        cls = registry.get(name)
        if cls is None:
            ctx.warn(f"unknown source {name!r} (available: {', '.join(sorted(registry))})")
            continue
        src = cls()
        if not src.enabled(ctx):
            continue
        try:
            got = src.collect(ctx)
        except FetchError as e:
            ctx.warn(f"{name}: {e}")
            continue
        except Exception as e:  # a buggy (plugin) source must not sink the digest
            ctx.warn(f"{name}: unexpected {type(e).__name__}: {e}")
            continue
        for it in got:
            if src.targeted:
                it.targeted = True
        items.extend(got[: cfg.max_items_per_source * 10])
    return items, ctx.warnings


def _mentions_any(item: Item, phrases: list[str]) -> bool:
    blob = f"{item.title}\n{item.text}"
    return any(count_phrase(blob, p) for p in phrases)


def analyze(cfg: Config, raw: list[Item], now: datetime, warnings: list[str] | None = None) -> Digest:
    since = now - timedelta(days=cfg.window_days)
    dropped: Counter[str] = Counter()
    seen: set[str] = set()
    kept: list[Item] = []
    for it in raw:
        if it.uid in seen:
            dropped["duplicate"] += 1
            continue
        seen.add(it.uid)
        if not (since <= it.created <= now + timedelta(hours=1)):
            dropped["outside_window"] += 1
            continue
        if cfg.exclude and _mentions_any(it, cfg.exclude):
            dropped["excluded"] += 1
            continue
        if not it.targeted and not _mentions_any(it, cfg.keywords):
            dropped["irrelevant"] += 1
            continue
        kept.append(it)

    before = len(kept)
    kept = dedupe(kept)
    dropped["duplicate"] += before - len(kept)

    for it in kept:
        lab, s = sentiment.classify(f"{it.title}. {it.text}", it.rating)
        it.sentiment, it.sentiment_score = lab, s
        kws = cfg.keywords if it.competitor is None else _competitor_keywords(cfg, it.competitor)
        scoring.score_item(
            it,
            now=now,
            half_life_days=cfg.half_life_days,
            keywords=kws,
            source_weight=cfg.source_weights.get(it.source, 1.0),
        )

    ranked = scoring.rank(kept)
    mentions = [i for i in ranked if i.competitor is None]
    moves = [i for i in ranked if i.competitor is not None]
    ignore = list(cfg.keywords) + [cfg.product] + [k for c in cfg.competitors for k in [c.name, *c.keywords]]
    ignore += cfg.theme_stopwords
    themes = build_themes(mentions, ignore_words=ignore)

    stats = compute_stats(mentions, moves, dropped)
    stats["top_n"] = cfg.top_n
    digest = Digest(
        product=cfg.product,
        generated_at=now,
        window_start=since,
        window_end=now,
        window_days=cfg.window_days,
        mentions=mentions,
        competitor_moves=moves,
        themes=themes,
        stats=stats,
        warnings=list(warnings or []),
    )
    digest.summary = template_summary(digest)
    return digest


def _competitor_keywords(cfg: Config, name: str) -> list[str]:
    for c in cfg.competitors:
        if c.name == name:
            return c.keywords
    return [name]


def pct(part: int, whole: int) -> int:
    return round(100 * part / whole) if whole else 0


def compute_stats(mentions: list[Item], moves: list[Item], dropped: Counter[str]) -> dict:
    n = len(mentions)
    sent = Counter(i.sentiment for i in mentions)
    reviews = [i for i in mentions if i.kind == "review"]
    ratings = Counter(i.rating for i in reviews if i.rating)
    by_source = Counter(i.source for i in mentions)
    by_comp = Counter(i.competitor for i in moves)
    top = mentions[0] if mentions else None
    return {
        "mentions": n,
        "positive": sent["positive"],
        "negative": sent["negative"],
        "neutral": sent["neutral"],
        "positive_pct": pct(sent["positive"], n),
        "negative_pct": pct(sent["negative"], n),
        "neutral_pct": pct(sent["neutral"], n),
        "by_source": dict(sorted(by_source.items(), key=lambda x: (-x[1], x[0]))),
        "reviews": len(reviews),
        "avg_rating": round(sum(i.rating or 0 for i in reviews) / len(reviews), 2) if reviews else None,
        "rating_histogram": {str(k): ratings.get(k, 0) for k in range(5, 0, -1)},
        "total_points": sum(i.points for i in mentions),
        "total_comments": sum(i.comments for i in mentions),
        "competitor_moves": len(moves),
        "by_competitor": dict(sorted(by_comp.items(), key=lambda x: (-x[1], str(x[0])))),
        "top_title": top.title if top else "",
        "top_url": top.url if top else "",
        "dropped": {k: v for k, v in sorted(dropped.items()) if v},
    }


def template_summary(d: Digest) -> str:
    s = d.stats
    if not s["mentions"] and not s["competitor_moves"]:
        return f"Quiet period: no mentions of {d.product} found in the last {d.window_days} days."
    parts = [
        f"{d.product} was mentioned {s['mentions']} times in the last {d.window_days} days "
        f"({s['positive_pct']}% positive, {s['negative_pct']}% negative)."
    ]
    if s["by_source"]:
        src, cnt = next(iter(s["by_source"].items()))
        parts.append(f"Most of the conversation happened on {SOURCE_LABELS.get(src, src)} ({cnt}).")
    if d.themes:
        top = d.themes[0]
        mood = "mostly positive" if top.positive > top.negative else ("mostly negative" if top.negative > top.positive else "mixed")
        parts.append(f"The biggest theme was {top.name} ({top.count} mentions, {mood}).")
    if s["reviews"]:
        parts.append(f"App Store reviews averaged {s['avg_rating']:.1f}★ across {s['reviews']} reviews.")
    if s["competitor_moves"]:
        comps = ", ".join(str(c) for c in s["by_competitor"])
        parts.append(f"Competitors shipped {s['competitor_moves']} updates ({comps}).")
    if s["top_title"]:
        parts.append(f"Top mention: “{s['top_title']}”.")
    return " ".join(parts)


SOURCE_LABELS = {
    "hackernews": "Hacker News",
    "reddit": "Reddit",
    "appstore": "the App Store",
    "github_releases": "GitHub",
    "feeds": "RSS feeds",
}


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def env_snapshot() -> dict[str, str]:
    """Only the env vars sources are allowed to see."""
    return {k: os.environ[k] for k in ("GITHUB_TOKEN",) if os.environ.get(k)}
