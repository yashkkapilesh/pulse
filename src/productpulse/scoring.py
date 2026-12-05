"""Deterministic ranking.

    score = 10 x source_weight x engagement x recency x relevance

    engagement = 1 + ln(1 + points + 2*comments + rating_extremity)
                 rating_extremity = 2 * |stars - 3| for reviews (1- and 5-star reviews matter most)
    recency    = 0.5 ** (age_days / half_life_days)
    relevance  = 1 + 0.5 * min(title_keyword_hits, 2) + 0.25 * min(body_keyword_hits, 2)

Logarithmic engagement keeps one viral thread from drowning everything else;
recency decay keeps a 29-day-old post from outranking yesterday's.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from datetime import datetime

from productpulse.models import Item
from productpulse.text import count_phrase


def engagement_raw(item: Item) -> float:
    raw = max(0, item.points) + 2 * max(0, item.comments)
    if item.rating is not None:
        raw += 2 * abs(item.rating - 3)
    return float(raw)


def engagement(item: Item) -> float:
    return 1.0 + math.log1p(engagement_raw(item))


def recency(item: Item, now: datetime, half_life_days: float) -> float:
    age_days = max(0.0, (now - item.created).total_seconds() / 86400.0)
    return 0.5 ** (age_days / half_life_days)


def keyword_hits(item: Item, keywords: Iterable[str]) -> tuple[int, int]:
    kws = list(keywords)
    title = sum(count_phrase(item.title, k) for k in kws)
    body = sum(count_phrase(item.text, k) for k in kws)
    return title, body


def relevance(item: Item, keywords: Iterable[str]) -> float:
    t, b = keyword_hits(item, keywords)
    return 1.0 + 0.5 * min(t, 2) + 0.25 * min(b, 2)


def score_item(
    item: Item,
    *,
    now: datetime,
    half_life_days: float,
    keywords: Iterable[str],
    source_weight: float,
) -> float:
    e = engagement(item)
    r = recency(item, now, half_life_days)
    k = relevance(item, keywords)
    item.score_parts = {"source_weight": source_weight, "engagement": e, "recency": r, "relevance": k}
    item.score = 10.0 * source_weight * e * r * k
    return item.score


def rank(items: list[Item]) -> list[Item]:
    """Sort by score desc; ties broken by newest first, then uid (fully deterministic)."""
    return sorted(items, key=lambda i: (-round(i.score, 9), -i.created.timestamp(), i.uid))
