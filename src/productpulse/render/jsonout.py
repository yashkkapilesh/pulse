"""Machine-readable output (stable keys; schema_version bumps on breaking changes)."""

from __future__ import annotations

import json
from dataclasses import asdict

from productpulse import __version__
from productpulse.models import Digest
from productpulse.render import badge_url, headline


def _iso(dt) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def to_dict(d: Digest) -> dict:
    return {
        "schema_version": 1,
        "tool": {"name": "pulse", "version": __version__},
        "product": d.product,
        "generated_at": _iso(d.generated_at),
        "window": {"start": _iso(d.window_start), "end": _iso(d.window_end), "days": d.window_days},
        "headline": headline(d),
        "summary": d.summary,
        "summary_source": d.summary_source,
        "stats": d.stats,
        "themes": [asdict(t) for t in d.themes],
        "mentions": [i.to_dict() for i in d.mentions],
        "competitor_moves": [i.to_dict() for i in d.competitor_moves],
        "badge_url": badge_url(d),
        "warnings": d.warnings,
    }


def render(d: Digest) -> str:
    return json.dumps(to_dict(d), indent=2, ensure_ascii=False) + "\n"
