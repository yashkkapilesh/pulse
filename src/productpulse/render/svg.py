"""SVG share card (1200x630, no external fonts or images)."""

from __future__ import annotations

from html import escape

from productpulse.models import Digest
from productpulse.render import STAR, period
from productpulse.text import truncate


def _e(s: str) -> str:
    return escape(s or "", quote=True)


def render(d: Digest) -> str:
    s = d.stats
    pos, neu, neg = s["positive_pct"], s["neutral_pct"], s["negative_pct"]
    total = max(1, pos + neu + neg)
    bar_w = 1040
    pw, nw = round(bar_w * pos / total), round(bar_w * neu / total)
    gw = bar_w - pw - nw
    top = truncate(s["top_title"], 70) if s["top_title"] else "no mentions yet"
    themes = ", ".join(t.name.strip("“”") for t in d.themes[:3]) or "–"
    rating = f"{s['avg_rating']:.1f}{STAR}" if s["avg_rating"] is not None else "–"
    font = "font-family=\"-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif\""
    stat_boxes = [
        (str(s["mentions"]), "mentions"),
        (f"{pos}%", "positive"),
        (rating, "app rating"),
        (str(s["competitor_moves"]), "competitor moves"),
    ]
    boxes = []
    for i, (val, lab) in enumerate(stat_boxes):
        x = 80 + i * 265
        boxes.append(
            f'<text x="{x}" y="330" font-size="64" font-weight="700" fill="#f8fafc">{_e(val)}</text>'
            f'<text x="{x}" y="368" font-size="22" fill="#94a3b8">{_e(lab)}</text>'
        )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630" role="img" aria-label="{_e(d.product)} pulse: {s["mentions"]} mentions, {pos}% positive">
<title>{_e(d.product)} pulse · {s["mentions"]} mentions · {pos}% positive</title>
<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0f172a"/><stop offset="1" stop-color="#1e1b4b"/></linearGradient></defs>
<rect width="1200" height="630" rx="28" fill="url(#bg)"/>
<g {font}>
<text x="80" y="110" font-size="26" fill="#a5b4fc" letter-spacing="3">WHAT THE INTERNET SAID · LAST {d.window_days} DAYS</text>
<text x="80" y="185" font-size="64" font-weight="800" fill="#ffffff">{_e(truncate(d.product, 28))}</text>
<text x="80" y="230" font-size="24" fill="#cbd5e1">{_e(period(d))}</text>
{"".join(boxes)}
<rect x="80" y="410" width="{bar_w}" height="22" rx="11" fill="#334155"/>
<rect x="80" y="410" width="{pw}" height="22" rx="11" fill="#22c55e"/>
<rect x="{80 + pw}" y="410" width="{nw}" height="22" fill="#64748b"/>
<rect x="{80 + pw + nw}" y="410" width="{gw}" height="22" rx="11" fill="#ef4444"/>
<text x="80" y="460" font-size="20" fill="#94a3b8">{pos}% positive · {neu}% neutral · {neg}% negative</text>
<text x="80" y="515" font-size="24" fill="#e2e8f0">Top: “{_e(top)}”</text>
<text x="80" y="555" font-size="22" fill="#94a3b8">Themes: {_e(truncate(themes, 80))}</text>
<text x="1120" y="595" font-size="18" fill="#64748b" text-anchor="end">made with pulse · github.com/yashkkapilesh/pulse</text>
</g>
</svg>
"""
