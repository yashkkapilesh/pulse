"""Core data structures shared by sources, the engine and renderers."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

#: Item kinds. ``mention`` = someone talking about you, ``review`` = app store
#: review, ``release`` = a competitor shipping something.
KINDS = ("mention", "review", "release")


@dataclass
class Item:
    """One thing the internet said, normalised across sources."""

    source: str
    id: str
    title: str
    url: str
    created: datetime
    kind: str = "mention"
    text: str = ""
    author: str = ""
    link: str = ""  # external link the item points at (e.g. HN story URL)
    points: int = 0  # upvotes / score / reactions
    comments: int = 0
    rating: int | None = None  # 1-5 for reviews
    competitor: str | None = None  # set when the item is about a competitor
    channel: str = ""  # e.g. subreddit, app country, repo, feed name
    targeted: bool = False  # inherently about the target (skips the keyword filter)
    # Filled in by the engine:
    score: float = 0.0
    score_parts: dict[str, float] = field(default_factory=dict)
    sentiment: str = "neutral"
    sentiment_score: float = 0.0
    themes: list[str] = field(default_factory=list)
    also_seen: list[str] = field(default_factory=list)

    @property
    def uid(self) -> str:
        return f"{self.source}:{self.id}"

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["created"] = self.created.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        d["score"] = round(self.score, 4)
        d["score_parts"] = {k: round(v, 4) for k, v in self.score_parts.items()}
        d["sentiment_score"] = round(self.sentiment_score, 4)
        return d


@dataclass
class Theme:
    name: str
    count: int
    positive: int
    negative: int
    neutral: int
    examples: list[str]  # item uids
    keywords: list[str]


@dataclass
class Digest:
    """Everything a renderer needs. All numbers are computed by code."""

    product: str
    generated_at: datetime
    window_start: datetime
    window_end: datetime
    window_days: int
    mentions: list[Item]  # own-product mentions + reviews, ranked
    competitor_moves: list[Item]  # competitor releases / changelog entries, ranked
    themes: list[Theme]
    stats: dict[str, Any]
    warnings: list[str] = field(default_factory=list)
    summary: str = ""
    summary_source: str = "template"  # "template" or "llm:<provider>"

    def item_by_uid(self, uid: str) -> Item | None:
        for it in self.mentions + self.competitor_moves:
            if it.uid == uid:
                return it
        return None
