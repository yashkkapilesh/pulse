"""Self-contained HTML report, laid out like a weekly newspaper.

No JS, no external assets (fonts are embedded as data URIs), strict CSP.
Every user-derived string goes through :func:`e` or :func:`a`.
"""

from __future__ import annotations

import math
from html import escape

from productpulse import __version__
from productpulse.models import Digest, Item, Theme
from productpulse.render import (
    FAMILY_LINE,
    REPO_URL,
    Day,
    badge_markdown,
    bucket_days,
    daily,
    engagement_parts,
    finding,
    first_line,
    lede,
    notable_reviews,
    peak,
    period,
    rating_text,
    safe_url,
    short_date,
    source_name,
    source_order,
    where,
)
from productpulse.render import svg as svg_render
from productpulse.render.fonts import MONO, SANS, font_face_css
from productpulse.text import truncate

CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:"

#: Stacking shades for sources, biggest source first (darkest, at the bottom of each bar).
SHADES = 5
PLOT_H = 270  # px, whole plot including the annotation zone
BARS_H = 200  # px, the bar area at the bottom of the plot
GUTTER = 28  # px, room for y-axis labels

_LIGHT = (
    "--paper:#ffffff;--ink:#111111;--ink2:#555555;--rule:#e4e4e4;--field:#00a86b;--on-field:#111111;"
    "--field-rule:rgba(17,17,17,.38);--pos:#00754a;--neg:#c4231b;--pos-mark:#00a86b;--neg-mark:#d7261e;"
    "--s0:#111111;--s1:#555555;--s2:#8c8c8c;--s3:#bdbdbd;--s4:#dadada;--tint:#f6f6f6;color-scheme:light"
)
_DARK = (
    "--paper:#121212;--ink:#f2f2f2;--ink2:#a8a8a8;--rule:#2e2e2e;--field:#00774c;--on-field:#f2f2f2;"
    "--field-rule:rgba(242,242,242,.4);--pos:#3ccf91;--neg:#ff7a6e;--pos-mark:#1fbf7f;--neg-mark:#ff5a4e;"
    "--s0:#f2f2f2;--s1:#a8a8a8;--s2:#737373;--s3:#4d4d4d;--s4:#383838;--tint:#1b1b1b;color-scheme:dark"
)

CSS = f"""
:root{{{_LIGHT}}}
:root[data-theme=dark]{{{_DARK}}}
@media (prefers-color-scheme:dark){{:root:not([data-theme=light]){{{_DARK}}}}}
*{{box-sizing:border-box}}
html{{-webkit-text-size-adjust:100%}}
body{{margin:0;background:var(--paper);color:var(--ink);font:400 16px/1.55 {SANS}}}
a{{color:inherit;text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:3px;text-decoration-color:var(--ink2)}}
a:hover{{text-decoration-color:currentColor;text-decoration-thickness:2px}}
a:focus-visible{{outline:2px solid var(--field);outline-offset:2px}}
.wrap{{width:min(1120px,100% - 2*max(5vw,16px));margin-inline:auto}}
.wrap>*,.grid>*{{min-width:0}}
h1,h2,h3,p,figure,blockquote,dl,dd{{margin:0}}
.small{{font-size:13px;line-height:1.45}}
.muted{{color:var(--ink2)}}

/* masthead band */
.band{{background:var(--field);color:var(--on-field);padding:24px 0 36px}}
.masthead{{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:4px 24px;padding-bottom:12px}}
.nameplate{{font-size:24px;font-weight:900;letter-spacing:-.01em;line-height:1.1}}
.edition{{font-size:13px;font-weight:500}}
.double{{border-top:3px solid currentColor;border-bottom:1px solid currentColor;height:7px}}
h1{{font-size:clamp(34px,2.2rem + 1.6vw,52px);font-weight:800;line-height:1.05;letter-spacing:-.02em;margin-top:24px;max-width:30ch;text-wrap:balance}}
.lede{{max-width:70ch;margin-top:16px}}
.figures{{display:flex;flex-wrap:wrap;align-items:flex-end;margin-top:28px;row-gap:20px}}
.fig{{padding:0 28px;border-left:1px solid var(--field-rule)}}
.fig:first-child{{padding-left:0;border-left:0}}
.fig dd{{font-size:44px;font-weight:800;line-height:1;letter-spacing:-.02em}}
.fig.hero dd{{font-size:96px;font-weight:900;line-height:.86;letter-spacing:-.03em}}
.fig dt{{font-size:13px;font-weight:500;margin-top:8px}}

/* sections */
.sec{{margin-top:56px}}
.sec>h2{{font-size:24px;font-weight:700;line-height:1.2;letter-spacing:-.01em;border-top:2px solid var(--ink);padding-top:12px;margin-bottom:20px}}
.chart-sec{{margin-top:32px}}
.chart-sec>h2{{margin-bottom:8px}}
.panel{{border:1px solid var(--rule);background:var(--tint);padding:16px 20px}}

/* chart */
.legend{{display:flex;flex-wrap:wrap;gap:4px 20px;list-style:none;margin:0 0 8px;padding:0;font-size:13px;color:var(--ink2)}}
.legend li{{display:flex;align-items:center;gap:6px}}
.sw{{display:inline-block;width:12px;height:12px}}
.dot{{display:inline-block;width:9px;height:9px;border-radius:50%}}
.dot.pos{{background:var(--pos-mark)}}.dot.neg{{background:var(--neg-mark)}}.dot.even{{border:1.5px solid var(--ink2)}}
.chart{{--plot:{PLOT_H}px;--bars:{BARS_H}px}}
.plot{{position:relative;height:var(--plot)}}
.gl{{position:absolute;left:0;right:0;border-top:1px solid var(--rule)}}
.gl.base{{border-top:2px solid var(--ink)}}
.gl i{{position:absolute;left:0;top:-10px;font-style:normal;font-size:13px;line-height:1;color:var(--ink2);background:var(--paper);padding-right:4px}}
.bars,.xaxis{{display:grid;grid-template-columns:repeat(var(--n),minmax(0,1fr));column-gap:clamp(1px,.35vw,4px);margin-left:{GUTTER}px}}
.bars,.gls{{position:absolute;left:0;right:0;bottom:0;height:var(--bars);align-items:end}}
.col{{height:100%;display:flex;align-items:flex-end}}
.bar{{position:relative;width:100%;display:flex;flex-direction:column-reverse}}
.bar b{{display:block;flex-basis:0;min-height:2px;border-top:1px solid var(--paper)}}
.bar b:first-child{{border-top:0}}
.mark{{position:absolute;left:50%;top:-15px;width:9px;height:9px;margin-left:-4.5px;border-radius:50%}}
.mark.pos{{background:var(--pos-mark)}}.mark.neg{{background:var(--neg-mark)}}.mark.even{{border:1.5px solid var(--ink2);background:var(--paper)}}
.note{{position:absolute;top:0;font-size:13px;line-height:1.4;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}}
.note.end{{text-align:right}}
.leader{{position:absolute;width:0;border-left:1px solid var(--ink)}}
.xaxis{{margin-top:8px;font-size:13px;color:var(--ink2);white-space:nowrap}}
.xaxis span{{overflow:hidden}}

/* stories */
.lead{{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);gap:24px 40px;padding-bottom:24px;border-bottom:1px solid var(--rule)}}
.kicker{{font-size:13px;font-weight:700;color:var(--pos)}}
.byline{{font-size:13px;color:var(--ink2)}}
.lead h3{{font-size:24px;font-weight:800;line-height:1.2;letter-spacing:-.01em;margin:6px 0 10px;text-wrap:balance}}
.lead .numbers{{border-left:1px solid var(--rule);padding-left:24px;display:flex;flex-direction:column;gap:12px;justify-content:center}}
.lead .numbers b{{display:block;font-size:44px;font-weight:800;line-height:1;letter-spacing:-.02em}}
.lead .numbers span{{font-size:13px;color:var(--ink2)}}
.rest{{columns:3 260px;column-gap:40px;column-rule:1px solid var(--rule);margin-top:20px}}
.story{{break-inside:avoid;padding:0 0 18px;margin-bottom:18px;border-bottom:1px solid var(--rule)}}
.story h3{{font-size:16px;font-weight:700;line-height:1.35;margin:4px 0 6px}}
.story p.ex{{color:var(--ink2);margin-bottom:6px}}
.eng{{font-size:13px;color:var(--ink2)}}
.eng b{{color:var(--ink);font-weight:700}}
.mood{{white-space:nowrap}}
.mood::before{{content:"";display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:5px;vertical-align:1px;border:1.5px solid var(--ink2)}}
.mood.positive{{color:var(--pos)}}.mood.positive::before{{background:var(--pos-mark);border-color:var(--pos-mark)}}
.mood.negative{{color:var(--neg)}}.mood.negative::before{{background:var(--neg-mark);border-color:var(--neg-mark)}}

/* reviews */
.rating{{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.4fr);gap:24px 56px;align-items:end;margin-bottom:32px}}
.rating .big{{font-size:44px;font-weight:800;line-height:1;letter-spacing:-.02em}}
.hist{{font-variant-numeric:tabular-nums;display:grid;grid-template-columns:auto minmax(0,1fr) 3ch;gap:6px 12px;align-items:center;font-size:13px}}
.hist .track{{height:10px}}
.hist .fill{{height:100%;background:var(--ink)}}
.hist .n{{text-align:right}}
.quotes{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 56px}}
.quotes h3{{font-size:16px;font-weight:700;padding-bottom:8px;border-bottom:1px solid var(--ink);margin-bottom:4px}}
blockquote{{padding:14px 0;border-bottom:1px solid var(--rule)}}
blockquote p{{margin-top:4px}}
blockquote footer{{margin-top:6px}}
.stars{{display:block;color:var(--ink)}}

/* tables */
.tw{{overflow-x:auto}}
.wide{{min-width:680px}}
table{{width:100%;border-collapse:collapse}}
th,td{{text-align:left;vertical-align:top;padding:10px 16px 10px 0;border-bottom:1px solid var(--rule)}}
th{{font-size:13px;font-weight:600;color:var(--ink2);border-bottom:1px solid var(--ink);white-space:nowrap}}
th:last-child,td:last-child{{padding-right:0}}
.num{{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}}
td .small{{display:block;margin-top:2px}}
.split{{display:flex;width:120px;height:10px;margin-top:7px}}
.split i{{display:block;height:100%}}
.split .p{{background:var(--pos-mark)}}.split .u{{background:var(--s3)}}.split .n{{background:var(--neg-mark)}}
.nowrap{{white-space:nowrap}}

/* share */
.share{{display:grid;grid-template-columns:minmax(0,600px) minmax(0,1fr);gap:24px 40px;align-items:start}}
.share svg{{display:block;width:100%;height:auto;border:1px solid var(--rule)}}
pre{{margin:8px 0 0;padding:12px 14px;border:1px solid var(--rule);background:var(--tint);overflow-x:auto}}
code{{font-family:{MONO};font-size:13px;overflow-wrap:anywhere}}
pre code{{overflow-wrap:normal;white-space:pre}}

/* footer lockup */
.foot{{margin-top:72px;padding:20px 0 40px;border-top:1px solid var(--rule)}}
.lockup{{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:13px}}
.lockup strong{{font-weight:700}}
.foot .small{{margin-top:6px;max-width:90ch}}

@media (max-width:720px){{
  .band{{padding:20px 0 28px}}
  .figures{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:20px 16px}}
  .fig{{padding:12px 0 0;border-left:0;border-top:1px solid var(--field-rule)}}
  .fig.hero{{grid-column:1/-1;border-top:0;padding-top:0}}
  .fig.hero dd{{font-size:80px}}
  .fig dd{{font-size:36px}}
  .lead,.rating,.quotes,.share{{grid-template-columns:minmax(0,1fr)}}
  .lead .numbers{{border-left:0;padding-left:0;flex-direction:row;flex-wrap:wrap;gap:12px 28px;justify-content:flex-start}}
  .lead .numbers>div:last-child{{flex-basis:100%}}
  .quotes{{gap:28px}}
  .chart{{--plot:{PLOT_H - 40}px;--bars:{BARS_H - 40}px}}
  .mark{{width:7px;height:7px;margin-left:-3.5px;top:-12px}}
}}
@media (prefers-reduced-motion:reduce){{*{{transition:none!important}}}}
"""


def e(s: object) -> str:
    return escape(str(s if s is not None else ""), quote=True)


def a(text: str, url: str) -> str:
    u = safe_url(url)
    if not u:
        return e(text)
    return f'<a href="{e(u)}" rel="noopener noreferrer nofollow">{e(text)}</a>'


def _date(it: Item) -> str:
    return short_date(it.created.date())


def nice_step(top: int) -> int:
    """Gridline step giving two to four lines up to ``top``."""
    if top <= 4:
        return 1 if top <= 3 else 2
    raw = top / 3
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 5, 10):
        if raw <= m * mag:
            return int(m * mag)
    return int(10 * mag)  # pragma: no cover


_MARK = {"positive": "pos", "negative": "neg", "even": "even"}


def _shade(i: int) -> str:
    return f"var(--s{min(i, SHADES - 1)})"


def _mood(sentiment: str) -> str:
    return f'<span class="mood {e(sentiment)}">{e(sentiment.capitalize())}</span>'


def _eng_html(it: Item) -> str:
    bits = [f"<b>{e(n)}</b> {e(u)}" for n, u in engagement_parts(it)]
    return ", ".join(bits)


def _day_title(d: Digest, day: Day, step: int) -> str:
    label = short_date(day.start) if step == 1 else f"Week of {short_date(day.start)}"
    if not day.total:
        return f"{label}: no mentions"
    srcs = ", ".join(f"{n} {source_name(s)}" for s, n in sorted(day.by_source.items(), key=lambda x: (-x[1], x[0])))
    plural = "s" if day.total != 1 else ""
    return f"{label}: {day.total} mention{plural} ({srcs}); {day.positive} positive, {day.negative} negative"


def chart(d: Digest) -> str:
    """Mentions per day stacked by source, with each day's mood as a dot on top."""
    days = daily(d)
    step = bucket_days(d)
    order = source_order(d)
    rank = {s: i for i, s in enumerate(order)}
    n = len(days)
    top_total = max((x.total for x in days), default=0)
    stepv = nice_step(max(top_total, 1))
    top = max(stepv, math.ceil(max(top_total, 1) / stepv) * stepv)
    idx, lead = peak(d, days)

    out: list[str] = []
    unit = "day" if step == 1 else "week"
    out.append('<figure class="chart">')
    legend = [
        f'<li><span class="sw" style="background:{_shade(rank[s])}"></span>{e(source_name(s))} {d.stats["by_source"][s]}</li>'
        for s in order
    ]
    legend += [
        '<li><span class="dot pos"></span>More positive than negative</li>',
        '<li><span class="dot neg"></span>More negative</li>',
        '<li><span class="dot even"></span>Even</li>',
    ]
    out.append(f'<ul class="legend" aria-label="Legend">{"".join(legend)}</ul>')
    peak_txt = ""
    if idx >= 0:
        peak_txt = f" Busiest {unit}: {short_date(days[idx].start)} with {days[idx].total} mentions."
    out.append(f'<div class="plot" role="img" aria-label="Mentions per {unit}, {e(period(d))}, stacked by source.{e(peak_txt)}">')
    # gridlines, positioned inside the bar area
    out.append('<div class="gls" aria-hidden="true">')
    for v in range(0, top + 1, stepv):
        pct = v / top * 100
        cls = "gl base" if v == 0 else "gl"
        label = "" if v == 0 else f"<i>{v}</i>"
        out.append(f'<span class="{cls}" style="bottom:{pct:.2f}%">{label}</span>')
    out.append("</div>")
    out.append(f'<div class="bars" style="--n:{n}">')
    for day in days:
        title = e(_day_title(d, day, step))
        if not day.total:
            out.append(f'<div class="col" title="{title}"></div>')
            continue
        h = day.total / top * 100
        segs = "".join(
            f'<b style="flex-grow:{c};background:{_shade(rank.get(s, SHADES - 1))}"></b>'
            for s, c in sorted(day.by_source.items(), key=lambda x: (rank.get(x[0], 99), x[0]))
        )
        out.append(
            f'<div class="col" title="{title}"><div class="bar" style="height:{h:.2f}%"><i class="mark {_MARK[day.mood]}"></i>{segs}</div></div>'
        )
    out.append("</div>")
    if idx >= 0 and lead is not None:
        frac = (idx + 0.5) / n
        x = f"calc({GUTTER}px + (100% - {GUTTER}px) * {frac:.4f})"
        end = frac > 0.55
        room = f"calc((100% - {GUTTER}px) * {frac if end else 1 - frac:.4f} - 8px)"
        pos = f"right:calc((100% - {GUTTER}px) * {1 - frac:.4f})" if end else f"left:{x}"
        bar_frac = days[idx].total / top
        leader_top = 44
        label = short_date(days[idx].start) if step == 1 else f"Week of {short_date(days[idx].start)}"
        out.append(
            f'<p class="note{" end" if end else ""}" style="{pos};max-width:min(52ch,{room})">'
            f"<strong>{e(label)}, {days[idx].total} mentions.</strong> Led by “{e(truncate(lead.title, 90))}”</p>"
        )
        out.append(
            f'<span class="leader" style="left:{x};top:{leader_top}px;height:max(0px,calc(var(--plot) - var(--bars) * {bar_frac:.4f} - {leader_top + 18}px))"></span>'
        )
    out.append("</div>")
    every = 7 if step == 1 else 4
    ticks = "".join(
        f'<span style="grid-column:{i + 1}/span {min(every, n - i)}">{e(short_date(days[i].start))}</span>'
        for i in range(0, n, every)
        if n - i >= 4 or i == 0
    )
    out.append(f'<div class="xaxis" style="--n:{n}" aria-hidden="true">{ticks}</div>')
    out.append("</figure>")
    return "".join(out)


def _figures(d: Digest) -> str:
    s = d.stats
    figs = [
        ("hero", f"{s['mentions']:,}", "mentions"),
        ("", f"{s['positive_pct']}%", "positive"),
        ("", f"{s['negative_pct']}%", "negative"),
    ]
    if s["avg_rating"] is not None:
        figs.append(("", rating_text(d), f"App Store stars, {s['reviews']} review{'s' if s['reviews'] != 1 else ''}"))
    figs.append(("", f"{s['competitor_moves']}", "competitor moves"))
    items = "".join(f'<div class="fig {c}"><dd>{e(v)}</dd><dt>{e(lab)}</dt></div>' for c, v, lab in figs)
    return f'<dl class="figures">{items}</dl>'


def _kicker(it: Item) -> str:
    return f'<p class="kicker">{e(it.themes[0].strip("“”"))}</p>' if it.themes else ""


def stories(d: Digest) -> str:
    top_n = int(d.stats.get("top_n", 10))
    items = d.mentions[:top_n]
    if not items:
        return '<p class="muted">Nothing about this product turned up in this window.</p>'
    lead, rest = items[0], items[1:]
    out = ['<div class="lead"><div>']
    out.append(_kicker(lead))
    out.append(f"<h3>{a(lead.title, lead.url)}</h3>")
    ex = first_line(lead.text, 280) if lead.text else ""
    if ex:
        out.append(f"<p>{e(ex)}</p>")
    out.append(f'<p class="byline" style="margin-top:10px">{e(where(lead))}, {e(_date(lead))}. {_mood(lead.sentiment)}</p>')
    out.append('</div><div class="numbers">')
    parts = engagement_parts(lead)
    for num, unit in parts:
        out.append(f"<div><b>{e(num)}</b><span>{e(unit)}</span></div>")
    out.append(f"<div><span>Ranked first with a score of {lead.score:.1f}</span></div>")
    out.append("</div></div>")
    if rest:
        out.append('<div class="rest">')
        for it in rest:
            out.append('<article class="story">')
            out.append(f'<p class="byline">{e(where(it))}, {e(_date(it))}</p>')
            out.append(f"<h3>{a(truncate(it.title, 140), it.url)}</h3>")
            ex = first_line(it.text, 150) if it.text else ""
            if ex and ex != it.title:
                out.append(f'<p class="ex">{e(ex)}</p>')
            eng = _eng_html(it)
            out.append(f'<p class="eng">{eng + ". " if eng else ""}{_mood(it.sentiment)}</p>')
            out.append("</article>")
        out.append("</div>")
    return "".join(out)


def stars_svg(rating: int) -> str:
    """Five small stars drawn as paths (the bundled font has no star glyph)."""
    pts = []
    for k in range(10):
        r = 7.5 if k % 2 == 0 else 3.1
        ang = math.pi / 2 + k * math.pi / 5
        pts.append(f"{8 + r * math.cos(ang):.2f},{8 - r * math.sin(ang):.2f}")
    poly = " ".join(pts)
    shapes = []
    for i in range(5):
        fill = 'fill="currentColor"' if i < rating else 'fill="none" stroke="currentColor" stroke-width="1.2"'
        shapes.append(f'<polygon transform="translate({i * 18} 0)" points="{poly}" {fill}/>')
    return (
        f'<svg class="stars" width="88" height="16" viewBox="0 0 88 16" role="img" aria-label="{rating} out of 5 stars">'
        f"{''.join(shapes)}</svg>"
    )


def reviews(d: Digest) -> str:
    s = d.stats
    loved, hurting = notable_reviews(d)
    if s["avg_rating"] is None and not (loved or hurting):
        return ""
    out = ['<section class="sec"><h2>What reviewers said</h2>']
    if s["avg_rating"] is not None:
        hist = s["rating_histogram"]
        mx = max(hist.values()) or 1
        rows = "".join(
            f'<span>{k} star{"s" if k != "1" else ""}</span><span class="track"><span class="fill" style="display:block;width:{v / mx * 100:.1f}%"></span></span><span class="n">{v}</span>'
            for k, v in hist.items()
        )
        out.append(
            f'<div class="rating"><div><p class="big">{e(rating_text(d))} <span style="font-size:24px;font-weight:700">out of 5</span></p>'
            f'<p class="muted" style="margin-top:6px">Average of {s["reviews"]} App Store review{"s" if s["reviews"] != 1 else ""} in this window.</p></div>'
            f'<div class="hist" aria-label="Rating histogram">{rows}</div></div>'
        )
    if loved or hurting:
        out.append('<div class="quotes">')
        for title, group in (("Praise", loved), ("Complaints", hurting)):
            out.append(f"<div><h3>{title}</h3>")
            if not group:
                out.append('<p class="muted" style="padding:14px 0">None in this window.</p>')
            for it in group:
                out.append(
                    f"<blockquote>{stars_svg(it.rating or 0)}<p><strong>{e(it.title)}</strong></p>"
                    f"<p>{e(truncate(it.text, 400))}</p>"
                    f'<footer class="small muted">{e(it.author or "Anonymous")}, {e(_date(it))}, {a(where(it), it.url)}</footer></blockquote>'
                )
            out.append("</div>")
        out.append("</div>")
    out.append("</section>")
    return "".join(out)


def _split(t: Theme) -> str:
    total = max(1, t.count)
    return (
        f'<span class="split" role="img" aria-label="{t.positive} positive, {t.neutral} neutral, {t.negative} negative">'
        f'<i class="p" style="width:{t.positive / total * 100:.1f}%"></i><i class="u" style="width:{t.neutral / total * 100:.1f}%"></i>'
        f'<i class="n" style="width:{t.negative / total * 100:.1f}%"></i></span>'
    )


def themes(d: Digest) -> str:
    if not d.themes:
        return '<p class="muted">Not enough mentions to find themes.</p>'
    rows = []
    for t in d.themes[:10]:
        ex = d.item_by_uid(t.examples[0]) if t.examples else None
        rows.append(
            f'<tr><td><strong>{e(t.name)}</strong><span class="small muted">{e(", ".join(t.keywords))}</span></td>'
            f'<td class="num">{t.count}</td><td class="num">{t.positive}</td><td class="num">{t.negative}</td><td>{_split(t)}</td>'
            f"<td>{a(truncate(ex.title, 80), ex.url) if ex else ''}</td></tr>"
        )
    return (
        '<div class="tw"><table class="wide"><thead><tr><th>Theme</th><th class="num">Mentions</th><th class="num">Positive</th>'
        '<th class="num">Negative</th><th>Split</th><th>Example</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table></div>"
    )


def competitors(d: Digest) -> str:
    if not d.competitor_moves:
        return '<p class="muted">No competitor releases or changelog entries in this window.</p>'
    rows = []
    for it in d.competitor_moves[:15]:
        summ = first_line(it.text)
        rows.append(
            f'<tr><td class="nowrap"><strong>{e(it.competitor)}</strong></td><td>{a(it.title, it.url)}'
            f"{f'<span class=small style=color:var(--ink2)>{e(summ)}</span>' if summ else ''}</td>"
            f'<td class="nowrap">{e(_date(it))}</td><td class="num">{it.points or "–"}</td></tr>'
        )
    return (
        '<div class="tw"><table class="wide"><thead><tr><th>Competitor</th><th>Update</th><th>Date</th><th class="num">Reactions</th></tr></thead><tbody>'
        + "".join(rows)
        + "</tbody></table></div>"
    )


def sources(d: Digest) -> str:
    s = d.stats
    total = max(1, s["mentions"])
    rows = "".join(
        f'<tr><td>{e(source_name(src))}</td><td class="num">{cnt}</td><td class="num">{round(cnt / total * 100)}%</td></tr>'
        for src, cnt in s["by_source"].items()
    )
    out = []
    if rows:
        out.append(
            '<div class="tw" style="max-width:560px"><table><thead><tr><th>Source</th><th class="num">Mentions</th>'
            f'<th class="num">Share</th></tr></thead><tbody>{rows}</tbody></table></div>'
        )
    dropped = s["dropped"]
    if dropped:
        n = sum(dropped.values())
        why = ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in dropped.items())
        out.append(f'<p style="margin-top:16px;max-width:70ch">Filtered out {n} item{"s" if n != 1 else ""}: {e(why)}.</p>')
    out.append(
        '<p class="small muted" style="margin-top:12px;max-width:80ch">Ranking: score = 10 × source weight × (1 + ln(1 + points + 2 × comments + rating extremity)) '
        "× 0.5^(age / half-life) × keyword relevance. Sentiment uses a transparent word lexicon; star ratings decide it for reviews. "
        "Every number here is computed by code: the same input always gives the same digest.</p>"
    )
    return "".join(out)


def render(d: Digest) -> str:
    title = finding(d)
    parts: list[str] = []
    p = parts.append
    p("<!DOCTYPE html>")
    p('<html lang="en"><head><meta charset="utf-8">')
    p(f'<meta http-equiv="Content-Security-Policy" content="{CSP}">')
    p('<meta name="viewport" content="width=device-width,initial-scale=1">')
    p('<meta name="referrer" content="no-referrer">')
    p('<meta name="color-scheme" content="light dark">')
    p(f"<title>{e(title)} | {e(d.product)} Pulse, {e(period(d))}</title>")
    p(f"<style>{font_face_css()}{CSS}</style></head><body>")

    p('<header class="band"><div class="wrap">')
    p(
        f'<div class="masthead"><p class="nameplate">{e(d.product)} Pulse</p>'
        f'<p class="edition">{d.window_days}-day edition, {e(period(d))}</p></div><div class="double"></div>'
    )
    p(f"<h1>{e(title)}</h1>")
    p(f'<p class="lede">{e(lede(d))}</p>')
    p(_figures(d))
    p('</div></header><main class="wrap">')

    if d.warnings:
        p(
            '<section class="sec panel" role="status"><p><strong>Some sources could not be read.</strong> The numbers below leave them out.</p><ul class="small">'
        )
        p("".join(f"<li>{e(w)}</li>" for w in d.warnings))
        p("</ul></section>")

    unit = "day" if bucket_days(d) == 1 else "week"
    p(f'<section class="sec chart-sec"><h2>Mentions per {unit}</h2>{chart(d)}</section>')

    if d.summary_source != "template":
        p(
            f'<section class="sec"><h2>In brief</h2><p style="max-width:70ch">{e(d.summary)}</p>'
            f'<p class="small muted" style="margin-top:8px">Written by {e(d.summary_source)} from the computed numbers. Every number is computed by pulse.</p></section>'
        )

    p(f'<section class="sec"><h2>Top stories</h2>{stories(d)}</section>')
    p(reviews(d))
    p(f'<section class="sec"><h2>What people talked about</h2>{themes(d)}</section>')
    p(f'<section class="sec"><h2>Competitor moves</h2>{competitors(d)}</section>')
    p(f'<section class="sec"><h2>Where it came from</h2>{sources(d)}</section>')
    p(
        f'<section class="sec"><h2>Share this edition</h2><div class="share"><div>{svg_render.render(d, embed_fonts=False)}</div>'
        "<div><p>The share card is saved next to this report as an SVG. For your README, a live badge:</p>"
        f"<pre><code>{e(badge_markdown(d))}</code></pre></div></div></section>"
    )
    p("</main>")
    llm_note = f" The summary paragraph was written by {e(d.summary_source)}." if d.summary_source != "template" else ""
    p(
        f'<footer class="foot"><div class="wrap"><p class="lockup"><strong>pulse</strong><span>{FAMILY_LINE}</span>'
        f'<a href="https://{REPO_URL}">{REPO_URL}</a></p>'
        f'<p class="small muted">Generated locally by pulse v{__version__} on {d.generated_at:%Y-%m-%d} from public posts. '
        f"No tracking, nothing uploaded.{llm_note}</p></div></footer>"
    )
    p("</body></html>")
    return "\n".join(parts) + "\n"
