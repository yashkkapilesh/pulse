"""Theme clustering: a fixed, readable taxonomy plus emergent keywords.

1. Each item is tagged with every taxonomy theme whose trigger words appear in
   its title or text (``TAXONOMY`` below -- edit or extend it freely).
2. Emergent themes: content words (not stopwords, not product/competitor names,
   not already a taxonomy trigger) that appear in at least ``MIN_DF`` distinct
   items become ad-hoc themes, top ``MAX_EMERGENT`` by document frequency.
3. Themes are ordered by item count, then name.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from productpulse.models import Item, Theme
from productpulse.text import content_tokens, tokens

TAXONOMY: dict[str, tuple[str, ...]] = {
    "Pricing & plans": (
        "price",
        "pricing",
        "expensive",
        "cheap",
        "subscription",
        "paywall",
        "cost",
        "costs",
        "overpriced",
        "pricey",
        "plan",
        "plans",
        "lifetime",
        "trial",
        "refund",
    ),
    "Performance": (
        "slow",
        "fast",
        "faster",
        "speed",
        "lag",
        "laggy",
        "snappy",
        "performance",
        "battery",
        "lightweight",
        "bloated",
        "startup",
    ),
    "Bugs & reliability": (
        "bug",
        "bugs",
        "buggy",
        "crash",
        "crashes",
        "crashing",
        "broken",
        "freeze",
        "freezes",
        "glitch",
        "error",
        "errors",
        "lost",
        "data-loss",
    ),
    "Sync & offline": ("sync", "syncing", "synced", "offline", "cloud", "devices", "conflict", "conflicts"),
    "Design & UX": (
        "design",
        "ui",
        "ux",
        "interface",
        "clean",
        "ugly",
        "beautiful",
        "intuitive",
        "confusing",
        "clunky",
        "dark",
        "theme",
        "polished",
    ),
    "Feature requests": ("wish", "request", "feature", "features", "roadmap", "missing", "please", "would"),
    "Integrations & export": (
        "integration",
        "integrations",
        "api",
        "export",
        "import",
        "markdown",
        "plugin",
        "plugins",
        "zapier",
        "calendar",
    ),
    "Support": ("support", "helpdesk", "replied", "refunded", "responsive"),
    "AI features": ("ai", "gpt", "llm", "summarize", "summary", "assistant", "copilot"),
    "Privacy & security": ("privacy", "private", "encryption", "encrypted", "e2e", "security", "tracking"),
}

MIN_DF = 3
MAX_EMERGENT = 3
MAX_EXAMPLES = 3

_SHORT = frozenset({"ai", "ui", "ux", "e2e"})
_TRIGGERS = {w for words in TAXONOMY.values() for w in words}


def tag_items(items: list[Item]) -> None:
    for it in items:
        blob = f"{it.title} {it.text}"
        toks = set(content_tokens(blob)) | {t for t in tokens(blob) if t in _SHORT}
        it.themes = [name for name, words in TAXONOMY.items() if toks.intersection(words)]


def _emergent(items: list[Item], ignore: set[str]) -> list[str]:
    df: Counter[str] = Counter()
    for it in items:
        df.update(set(content_tokens(f"{it.title} {it.text}")))
    cands = [(w, n) for w, n in df.items() if n >= MIN_DF and w not in ignore and w not in _TRIGGERS and len(w) > 3]
    cands.sort(key=lambda x: (-x[1], x[0]))
    return [w for w, _ in cands[:MAX_EMERGENT]]


def build_themes(items: list[Item], ignore_words: Iterable[str] = ()) -> list[Theme]:
    """Tag ``items`` in place and return aggregated themes (items assumed ranked)."""
    ignore = {w.lower() for phrase in ignore_words for w in phrase.split()}
    from productpulse.sentiment import LEXICON

    ignore |= set(LEXICON)  # sentiment words are not topics
    tag_items(items)
    for word in _emergent(items, ignore):
        name = f"“{word}”"
        for it in items:
            if word in content_tokens(f"{it.title} {it.text}"):
                it.themes.append(name)

    buckets: dict[str, list[Item]] = {}
    for it in items:
        for t in it.themes:
            buckets.setdefault(t, []).append(it)
    themes: list[Theme] = []
    for name, its in buckets.items():
        kws = [name.strip("“”")] if name.startswith("“") else []
        if not kws:
            words = TAXONOMY[name]
            c: Counter[str] = Counter()
            for it in its:
                c.update(w for w in content_tokens(f"{it.title} {it.text}") if w in words)
            kws = [w for w, _ in sorted(c.items(), key=lambda x: (-x[1], x[0]))[:4]]
        themes.append(
            Theme(
                name=name,
                count=len(its),
                positive=sum(1 for i in its if i.sentiment == "positive"),
                negative=sum(1 for i in its if i.sentiment == "negative"),
                neutral=sum(1 for i in its if i.sentiment == "neutral"),
                examples=[i.uid for i in its[:MAX_EXAMPLES]],
                keywords=kws,
            )
        )
    themes.sort(key=lambda t: (-t.count, t.name))
    return themes
