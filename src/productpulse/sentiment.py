"""A tiny, transparent sentiment lexicon.

Not state of the art -- on purpose. Every label can be explained by pointing at
the words that produced it, and the same text always gets the same label.

Rules:
* each positive word = +1, each negative word = -1 (``LEXICON`` overrides weights)
* a negator ("not", "never", "no", ...) within the previous 3 tokens flips the sign
* an intensifier ("very", "really", ...) directly before multiplies by 1.5
* ``score = sum / sqrt(number_of_hits + 1)`` clipped to [-1, 1]
* label: ``positive`` if score >= 0.3, ``negative`` if score <= -0.3, else ``neutral``
* app-store reviews: the star rating dominates (1-2 => negative, 4-5 => positive,
  3 => use text) because the reviewer told us directly.
"""

from __future__ import annotations

import math

from productpulse.text import tokens

POSITIVE = """love loved loving lovely great awesome amazing excellent fantastic brilliant best better good nice
clean fast faster snappy smooth intuitive easy simple beautiful polished solid reliable recommend recommended
helpful impressive incredible perfect wonderful delightful favorite favourite enjoy enjoying enjoyed happy glad
useful powerful stable gamechanger game-changer worth thanks thank kudos superb slick elegant responsive
improved improvement win wins winning fixed refreshing lightweight praise gorgeous""".split()

NEGATIVE = """hate hated awful terrible horrible worst worse bad poor slow slower laggy lag buggy bug bugs broken
crash crashes crashed crashing freeze freezes frozen annoying annoyed frustrating frustrated useless disappointing
disappointed disappointment expensive overpriced pricey confusing clunky ugly bloated unusable unreliable
lost lose losing missing fail fails failed failure problem problems issue issues error errors glitch glitches
sucks garbage scam refund cancel cancelled canceled unsubscribe drains drain regret downgrade nag nags paywall
spam wtf meh mess""".split()

LEXICON: dict[str, float] = dict.fromkeys(POSITIVE, 1.0)
LEXICON.update(dict.fromkeys(NEGATIVE, -1.0))
LEXICON.update({"love": 1.5, "amazing": 1.5, "best": 1.5, "hate": -1.5, "worst": -1.5, "unusable": -1.5, "scam": -1.5})

NEGATORS = frozenset(
    {
        "not",
        "no",
        "never",
        "dont",
        "don't",
        "doesnt",
        "doesn't",
        "isnt",
        "isn't",
        "wasnt",
        "wasn't",
        "cant",
        "can't",
        "won't",
        "wont",
        "without",
        "hardly",
        "nothing",
    }
)
INTENSIFIERS = frozenset({"very", "really", "super", "so", "extremely", "incredibly", "totally", "absolutely"})

POS_THRESHOLD = 0.3
NEG_THRESHOLD = -0.3


def score_text(text: str) -> tuple[float, list[str]]:
    """Return (score in [-1, 1], list of matched words with sign)."""
    toks = tokens(text)
    total = 0.0
    hits: list[str] = []
    for i, t in enumerate(toks):
        w = LEXICON.get(t)
        if w is None:
            continue
        if any(p in NEGATORS for p in toks[max(0, i - 3) : i]):
            w = -w
        if i > 0 and toks[i - 1] in INTENSIFIERS:
            w *= 1.5
        total += w
        hits.append(("+" if w > 0 else "-") + t)
    if not hits:
        return 0.0, []
    s = total / math.sqrt(len(hits) + 1)
    return max(-1.0, min(1.0, s)), hits


def label(score: float) -> str:
    if score >= POS_THRESHOLD:
        return "positive"
    if score <= NEG_THRESHOLD:
        return "negative"
    return "neutral"


def classify(text: str, rating: int | None = None) -> tuple[str, float]:
    """Return (label, score). Star ratings dominate when present."""
    s, _ = score_text(text)
    if rating is not None:
        if rating >= 4:
            return "positive", max(s, 0.5 + 0.25 * (rating - 4))
        if rating <= 2:
            return "negative", min(s, -0.5 - 0.25 * (2 - rating))
    return label(s), s
