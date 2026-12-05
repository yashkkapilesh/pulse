"""Collapse near-duplicate items (cross-posts, same link on HN and Reddit, ...).

Two items are duplicates when either
* their normalised discussion URL or external link match, or
* their titles have Jaccard similarity >= ``TITLE_THRESHOLD`` (and both titles
  have at least 4 content words, so short generic titles never collide).

The survivor is the item with the highest raw engagement (ties: oldest, then
uid). The others are recorded in ``survivor.also_seen`` and their engagement is
added to the survivor, because the conversation really happened in both places.
"""

from __future__ import annotations

from productpulse.models import Item
from productpulse.scoring import engagement_raw
from productpulse.text import content_tokens, normalize_url, title_similarity

TITLE_THRESHOLD = 0.8
MIN_TITLE_TOKENS = 4


def _keys(item: Item) -> set[str]:
    keys = {normalize_url(item.url)}
    if item.link:
        keys.add(normalize_url(item.link))
    keys.discard("")
    return keys


def dedupe(items: list[Item]) -> list[Item]:
    ordered = sorted(items, key=lambda i: (-engagement_raw(i), i.created.timestamp(), i.uid))
    kept: list[Item] = []
    key_owner: dict[str, Item] = {}
    for it in ordered:
        if it.kind == "review":  # reviews share a store URL; they are unique by id
            kept.append(it)
            continue
        match: Item | None = None
        for k in _keys(it):
            if k in key_owner:
                match = key_owner[k]
                break
        if match is None and it.kind != "review" and len(content_tokens(it.title)) >= MIN_TITLE_TOKENS:
            for other in kept:
                if other.kind == "review" or other.competitor != it.competitor:
                    continue
                if len(content_tokens(other.title)) >= MIN_TITLE_TOKENS and title_similarity(it.title, other.title) >= TITLE_THRESHOLD:
                    match = other
                    break
        if match is not None:
            match.also_seen.append(it.url)
            match.points += max(0, it.points)
            match.comments += max(0, it.comments)
            for k in _keys(it):
                key_owner.setdefault(k, match)
            continue
        kept.append(it)
        for k in _keys(it):
            key_owner.setdefault(k, it)
    return kept
