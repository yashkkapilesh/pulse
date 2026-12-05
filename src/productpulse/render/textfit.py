"""Measure and fit text for the SVG card without a layout engine.

Widths are Schibsted Grotesk advance widths at weight 800 (units per em = 2048),
measured once from the bundled font. Lighter weights are narrower, so using the
800 table for them errs on the safe side; weight 900 adds 3%. Characters not in
the table count as 0.62 em.
"""

from __future__ import annotations

_CHARS = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~ –—‘’“”…·•é"
# fmt: off
_W800 = (
    1311, 878, 1242, 1257, 1321, 1292, 1278, 1194, 1282, 1282, 1258, 1318, 1219, 1317, 1241, 781, 1204, 1266, 617, 645,
    1290, 640, 1903, 1294, 1263, 1319, 1318, 985, 1141, 812, 1294, 1279, 1859, 1282, 1298, 1143, 1544, 1420, 1480, 1541,
    1257, 1216, 1506, 1570, 933, 1249, 1542, 1214, 1971, 1604, 1571, 1424, 1571, 1458, 1357, 1448, 1507, 1492, 2126, 1575,
    1379, 1331, 608, 857, 1527, 1258, 1917, 1431, 471, 746, 746, 802, 1300, 622, 929, 643, 1011, 643, 629, 1300,
    1300, 1300, 1184, 1918, 784, 1011, 784, 1300, 1024, 1024, 764, 587, 763, 1300, 394, 1024, 2048, 622, 622, 1149,
    1149, 1769, 643, 1300, 1241,
)
# fmt: on
_EM = {c: w / 2048 for c, w in zip(_CHARS, _W800, strict=True)}
_DEFAULT_EM = 0.62
ELLIPSIS = "…"


def text_width(text: str, size: float, weight: int = 800) -> float:
    """Estimated rendered width in px of ``text`` at ``size`` px."""
    em = sum(_EM.get(c, _DEFAULT_EM) for c in text)
    return em * size * (1.03 if weight >= 900 else 1.0)


def ellipsize(text: str, max_width: float, size: float, weight: int = 800) -> str:
    """Return ``text`` unchanged if it fits, else the longest whole-word prefix that fits plus an ellipsis.

    A single word wider than the space is cut mid-word, since there is no boundary to use.
    """
    text = " ".join((text or "").split())
    if text_width(text, size, weight) <= max_width:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if text_width(text[:mid].rstrip() + ELLIPSIS, size, weight) <= max_width:
            lo = mid
        else:
            hi = mid - 1
    cut = text[:lo]
    if lo < len(text) and text[lo] != " " and " " in cut:
        cut = cut[: cut.rindex(" ")]  # never end mid-word when a word boundary is available
    return (cut.rstrip(" ,;:–—-") + ELLIPSIS) if cut.strip() else ELLIPSIS


def wrap(text: str, max_width: float, size: float, weight: int = 800) -> list[str]:
    """Greedy word wrap. A single word wider than the line is ellipsized."""
    lines: list[str] = []
    cur = ""
    for word in " ".join((text or "").split()).split(" "):
        if not word:
            continue
        cand = f"{cur} {word}" if cur else word
        if text_width(cand, size, weight) <= max_width:
            cur = cand
            continue
        if cur:
            lines.append(cur)
        cur = word if text_width(word, size, weight) <= max_width else ellipsize(word, max_width, size, weight)
    if cur:
        lines.append(cur)
    return lines


def fit(text: str, max_width: float, sizes: tuple[float, ...], max_lines: int, weight: int = 800) -> tuple[float, list[str]]:
    """Pick the largest size in ``sizes`` (descending) at which ``text`` wraps into ``max_lines``.

    If even the smallest size needs more lines, the last kept line ends in an ellipsis.
    """
    for size in sizes:
        lines = wrap(text, max_width, size, weight)
        if len(lines) <= max_lines:
            return size, lines
    size = sizes[-1]
    lines = wrap(text, max_width, size, weight)
    kept = lines[:max_lines]
    rest = " ".join(lines[max_lines - 1 :])
    kept[-1] = ellipsize(rest + ELLIPSIS, max_width, size, weight) if rest else ELLIPSIS
    if not kept[-1].endswith(ELLIPSIS):
        kept[-1] = ellipsize(kept[-1], max_width, size, weight)
    return size, kept
