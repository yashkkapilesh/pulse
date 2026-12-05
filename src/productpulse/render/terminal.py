"""What ``pulse run`` / ``pulse demo`` print when they finish (to stderr).

Fits 80 columns, one bold line (the headline), the signature colour only on the
hero number, yellow/red only for warnings/errors. Colour is off when the stream
is not a terminal, when ``NO_COLOR`` is set, or when ``TERM=dumb``.
"""

from __future__ import annotations

import os
import textwrap
from collections.abc import Mapping
from pathlib import Path
from typing import TextIO

from productpulse.models import Digest
from productpulse.render import finding, period, rating_text, source_name
from productpulse.text import truncate

WIDTH = 80
BOLD, DIM, RESET = "\033[1m", "\033[2m", "\033[0m"
EMERALD = "\033[38;5;36m"
YELLOW, RED = "\033[33m", "\033[31m"


def use_color(stream: TextIO, env: Mapping[str, str] | None = None) -> bool:
    env = os.environ if env is None else env
    if "NO_COLOR" in env or env.get("TERM") == "dumb":
        return False
    isatty = getattr(stream, "isatty", None)
    return bool(isatty and isatty())


def paint(text: str, code: str, color: bool) -> str:
    return f"{code}{text}{RESET}" if color and text else text


def warning(msg: str, color: bool) -> str:
    return f"pulse: {paint('warning', YELLOW, color)}: {msg}"


def error(msg: str, color: bool) -> str:
    return f"pulse: {paint('error', RED, color)}: {msg}"


def summary(d: Digest, written: list[Path], color: bool, badge_hint: str = "") -> str:
    """The end-of-run summary: masthead, headline, figures, top stories, files."""
    s = d.stats
    lines: list[str] = []
    add = lines.append
    add(f"{truncate(d.product, 40)} Pulse  {paint(period(d), DIM, color)}")
    add("")
    for part in textwrap.wrap(finding(d), WIDTH - 2):
        add(paint(part, BOLD, color))
    add("")

    figs = [
        (f"{s['mentions']:,}", "mentions", True),
        (f"{s['positive_pct']}%", "positive", False),
        (f"{s['negative_pct']}%", "negative", False),
    ]
    if s["avg_rating"] is not None:
        figs.append((rating_text(d), f"average App Store rating ({s['reviews']} reviews)", False))
    figs.append((str(s["competitor_moves"]), "competitor moves", False))
    numw = max(len(v) for v, _, _ in figs)
    for v, label, hero in figs:
        num = v.rjust(numw + 4)
        add(f"{paint(num, BOLD + EMERALD, color) if hero else num}  {label}")

    top = d.mentions[:3]
    if top:
        add("")
        add("Top stories")
        for it in top:
            src = truncate(source_name(it.source), 12)
            tw = WIDTH - 2 - 7 - 2 - 2 - 12
            title = truncate(" ".join(it.title.split()), tw)
            add(f"{it.score:>7.1f}  {title:<{tw}}  {src}".rstrip())

    if written:
        add("")
        add("Wrote")
        for p in written:
            add(f"  {p}")
    if badge_hint:
        add("")
        add(badge_hint)
    return "\n".join(lines)
