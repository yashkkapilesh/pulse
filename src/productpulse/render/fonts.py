"""Bundled fonts (SIL OFL 1.1), embedded as base64 data URIs so reports stay self-contained."""

from __future__ import annotations

import base64
from functools import cache
from importlib import resources

SANS = '"Schibsted Grotesk", ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif'
MONO = '"JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace'

_FILES = {
    "sans": ("Schibsted Grotesk", "schibsted-grotesk.woff2", "400 900"),
    "mono": ("JetBrains Mono", "jetbrains-mono.woff2", "400 700"),
}


@cache
def _data_uri(filename: str) -> str:
    data = (resources.files("productpulse") / "assets" / "fonts" / filename).read_bytes()
    return "data:font/woff2;base64," + base64.b64encode(data).decode("ascii")


def font_face_css(*, mono: bool = True) -> str:
    """``@font-face`` rules for the sans (always) and the mono (optional)."""
    rules = []
    for key in ("sans", "mono") if mono else ("sans",):
        family, filename, weights = _FILES[key]
        rules.append(
            f'@font-face{{font-family:"{family}";src:url({_data_uri(filename)}) format("woff2");'
            f"font-weight:{weights};font-style:normal;font-display:swap}}"
        )
    return "".join(rules)
