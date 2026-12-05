"""SVG share card (1200x630): the digest as a newspaper front page.

Emerald masthead field with the nameplate, a double rule and the headline; below it
the hero number and the mentions-per-day chart. Text is measured with
:mod:`productpulse.render.textfit`, so nothing overflows; every string is escaped.
"""

from __future__ import annotations

from html import escape

from productpulse.models import Digest
from productpulse.render import (
    FAMILY_LINE,
    REPO_URL,
    bucket_days,
    daily,
    finding,
    peak,
    peak_head,
    period,
    short_date,
    source_name,
    source_order,
)
from productpulse.render.fonts import SANS, font_face_css
from productpulse.render.textfit import ellipsize, fit, text_width

W, H, M = 1200, 630, 64
FIELD, INK, INK2, RULE = "#00A86B", "#111111", "#555555", "#E4E4E4"
POS, NEG = "#00A86B", "#D7261E"
SHADES = ("#111111", "#555555", "#8C8C8C", "#BDBDBD")
HEADLINE_SIZES = (60, 58, 56, 54, 52, 50, 48)


def _e(s: str) -> str:
    return escape(s or "", quote=True)


def _n(v: float) -> str:
    """Compact coordinate: at most one decimal."""
    r = round(v, 1)
    return str(int(r)) if r == int(r) else f"{r}"


def _text(x: float, y: float, s: str, size: int, weight: int = 400, fill: str = INK, anchor: str = "start") -> str:
    a = "" if anchor == "start" else f' text-anchor="{anchor}"'
    return f'<text x="{_n(x)}" y="{_n(y)}" font-size="{size}" font-weight="{weight}" fill="{fill}"{a}>{_e(s)}</text>'


def layout(d: Digest) -> dict:
    """Compute every text block and position. Separate from drawing so tests can check the fit."""
    s = d.stats
    edition = ellipsize(f"{d.window_days}-day edition, {period(d)}", 520, 20, 600)
    nameplate = ellipsize(f"{d.product} Pulse", W - 2 * M - text_width(edition, 20, 600) - 40, 30, 900)
    size, lines = fit(finding(d), W - 2 * M, HEADLINE_SIZES, 2, 800)
    base1 = 128 + round(size * 0.8)
    lh = round(size * 1.08)
    baselines = [base1 + i * lh for i in range(len(lines))]
    band_h = baselines[-1] + round(size * 0.26) + 30
    body_top = band_h + 34
    return {
        "nameplate": nameplate,
        "edition": edition,
        "headline_size": size,
        "headline": lines,
        "baselines": baselines,
        "band_h": band_h,
        "body_top": body_top,
        "hero": f"{s['mentions']:,}",
    }


def render(d: Digest, *, embed_fonts: bool = True) -> str:
    s = d.stats
    L = layout(d)
    out: list[str] = []
    w = out.append
    label = f"{d.product} Pulse, {period(d)}: {finding(d)}. {s['mentions']} mentions, {s['positive_pct']}% positive."
    w(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{_e(label)}">')
    w(f"<title>{_e(label)}</title>")
    style = font_face_css(mono=False) if embed_fonts else ""
    w(f"<style>{style}text{{font-family:{_e(SANS)}}}</style>")
    w(f'<rect width="{W}" height="{H}" fill="#FFFFFF"/>')

    # masthead field
    band_h = L["band_h"]
    w(f'<rect width="{W}" height="{band_h}" fill="{FIELD}"/>')
    w(_text(M, 84, L["nameplate"], 30, 900))
    w(_text(W - M, 84, L["edition"], 20, 600, anchor="end"))
    w(
        f'<rect x="{M}" y="100" width="{W - 2 * M}" height="3" fill="{INK}"/><rect x="{M}" y="107" width="{W - 2 * M}" height="1" fill="{INK}"/>'
    )
    hs = L["headline_size"]
    for line, y in zip(L["headline"], L["baselines"], strict=True):
        w(f'<text x="{M}" y="{y}" font-size="{hs}" font-weight="800" fill="{INK}" letter-spacing="-1">{_e(line)}</text>')

    # left column: hero number + legend
    top, bottom = L["body_top"], 548
    col_w = 330
    avail = bottom - top
    hero_size = 128 if avail > 270 else (112 if avail > 235 else 96)
    while hero_size > 56 and text_width(L["hero"], hero_size, 900) > col_w:
        hero_size -= 8
    y = top + round(hero_size * 0.72)
    w(f'<text x="{M}" y="{y}" font-size="{hero_size}" font-weight="900" fill="{INK}" letter-spacing="-3">{_e(L["hero"])}</text>')
    y += 34
    w(_text(M, y, ellipsize(f"mentions, {s['positive_pct']}% positive", col_w, 22, 700), 22, 700))
    order = source_order(d)
    keys = order[:3] + (["__other"] if len(order) > 4 else order[3:4])
    counts = s["by_source"]

    def _label(src: str) -> str:
        if src == "__other":
            return f"Other {sum(counts[k] for k in order[3:])}"
        return f"{source_name(src)} {counts[src]}"

    left_w = max((text_width(_label(k), 17, 500) for k in keys[::2]), default=0) + 19 + 24
    half = min(max(left_w, 120), col_w / 2 + 30)
    y += 12
    for i, src in enumerate(keys):
        if i % 2 == 0:
            y += 26
        x = M + (i % 2) * half
        room = (half if i % 2 == 0 else col_w - half) - 24
        w(f'<rect x="{_n(x)}" y="{y - 12}" width="12" height="12" fill="{SHADES[i]}"/>')
        w(_text(x + 19, y, ellipsize(_label(src), room, 17, 500), 17, 500, INK2))
    if y + 30 <= bottom:
        y += 30
        w(f'<circle cx="{M + 6}" cy="{y - 6}" r="5" fill="{POS}"/>')
        w(_text(M + 19, y, "mostly positive day", 17, 500, INK2))
        y += 26
        if y <= bottom + 4:
            w(f'<circle cx="{M + 6}" cy="{y - 6}" r="5" fill="{NEG}"/>')
            w(_text(M + 19, y, "mostly negative day", 17, 500, INK2))
    # chart
    out.extend(_chart(d, x0=M + col_w + 40, x1=W - M, top=top, base=bottom - 26, order=keys))

    # footer lockup
    fy = H - 40
    w(_text(M, fy, "pulse", 20, 700))
    x = M + text_width("pulse", 20, 700) + 16
    w(_text(x, fy, FAMILY_LINE, 20, 400, INK2))
    x += text_width(FAMILY_LINE, 20, 400) + 16
    w(_text(x, fy, REPO_URL, 20, 400, INK2))
    w("</svg>")
    return "\n".join(out) + "\n"


def _chart(d: Digest, *, x0: float, x1: float, top: float, base: float, order: list[str]) -> list[str]:
    days = daily(d)
    step = bucket_days(d)
    n = len(days)
    out: list[str] = []
    if not n:
        return out
    slot = (x1 - x0) / n
    bw = max(1.0, slot * 0.72)
    mx = max((x.total for x in days), default=0)
    zone = 72  # room above the tallest bar for the annotation
    plot_h = base - top - zone
    rank = {s: i for i, s in enumerate(order)}
    other = rank.get("__other", len(SHADES) - 1)
    r = max(2.0, min(6.0, bw * 0.32))
    for i, day in enumerate(days):
        if not day.total:
            continue
        x = x0 + i * slot + (slot - bw) / 2
        y = base
        for src, c in sorted(day.by_source.items(), key=lambda kv: (rank.get(kv[0], other), kv[0])):
            h = c / mx * plot_h
            y -= h
            shade = SHADES[min(rank.get(src, other), len(SHADES) - 1)]
            out.append(f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(bw)}" height="{_n(max(h - 1.5, 1))}" fill="{shade}"/>')
        cx, cy = x + bw / 2, y - r - 5
        if day.mood == "even":
            out.append(f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(r - 0.75)}" fill="#FFFFFF" stroke="{INK2}" stroke-width="1.5"/>')
        else:
            out.append(f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(r)}" fill="{POS if day.mood == "positive" else NEG}"/>')
    out.append(f'<rect x="{_n(x0)}" y="{_n(base)}" width="{_n(x1 - x0)}" height="2" fill="{INK}"/>')
    if mx == 0:
        out.append(_text((x0 + x1) / 2, base - 60, "No mentions in this window", 22, 600, INK2, "middle"))
    every = 7 if step == 1 else 4
    for i in range(0, n, every):
        lab = short_date(days[i].start)
        lx = x0 + i * slot + (slot - bw) / 2
        if lx + text_width(lab, 17, 400) > x1:
            out.append(_text(x1, base + 24, lab, 17, 400, INK2, "end"))
        else:
            out.append(_text(lx, base + 24, lab, 17, 400, INK2))
    idx, _lead = peak(d, days)
    if idx >= 0:
        day = days[idx]
        cx = x0 + idx * slot + slot / 2
        bar_top = base - day.total / mx * plot_h - 2 * r - 8
        head = peak_head(d, day)
        note = f"Busiest day: {head}" if step == 1 else f"Busiest week: {head[0].lower()}{head[1:]}"
        ty = top + 16
        right_room, left_room = x1 - cx + 4, cx - x0 + 4
        if right_room >= left_room:
            txt = ellipsize(note, right_room, 17, 600)
            out.append(_text(cx - 4, ty, txt, 17, 600))
        else:
            txt = ellipsize(note, left_room, 17, 600)
            out.append(_text(cx + 4, ty, txt, 17, 600, anchor="end"))
        if bar_top > ty + 12:
            out.append(f'<rect x="{_n(cx - 0.75)}" y="{ty + 8}" width="1.5" height="{_n(bar_top - ty - 8)}" fill="{INK}"/>')
    return out
