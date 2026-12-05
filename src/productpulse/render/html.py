"""Self-contained HTML report (no JS, no external assets, strict CSP)."""

from __future__ import annotations

from html import escape

from productpulse import __version__
from productpulse.models import Digest, Item
from productpulse.render import (
    STAR,
    badge_markdown,
    engagement_label,
    first_line,
    headline,
    notable_reviews,
    period,
    safe_url,
    source_name,
)
from productpulse.render import svg as svg_render
from productpulse.text import truncate

CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:"

CSS = """
:root{--bg:#f8fafc;--card:#fff;--ink:#0f172a;--muted:#64748b;--line:#e2e8f0;--pos:#16a34a;--neg:#dc2626;--neu:#64748b;--acc:#4f46e5}
@media (prefers-color-scheme:dark){:root{--bg:#0b1120;--card:#111827;--ink:#e5e7eb;--muted:#94a3b8;--line:#1f2937;--acc:#a5b4fc}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif}
main{max-width:980px;margin:0 auto;padding:32px 20px 64px}h1{font-size:30px;margin:0 0 4px}h2{font-size:20px;margin:36px 0 12px}
.muted{color:var(--muted)}.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin:12px 0}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}.stat b{display:block;font-size:30px}
.bar{display:flex;height:14px;border-radius:7px;overflow:hidden;background:var(--line);margin:8px 0}.bar span{display:block}
.pos{color:var(--pos)}.neg{color:var(--neg)}.neu{color:var(--neu)}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:8px 6px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:600}td.num{text-align:right;white-space:nowrap}a{color:var(--acc)}
blockquote{margin:0;padding:12px 16px;border-left:4px solid var(--line)}blockquote.good{border-color:var(--pos)}blockquote.bad{border-color:var(--neg)}
.pill{display:inline-block;font-size:12px;padding:1px 8px;border-radius:999px;border:1px solid var(--line);color:var(--muted)}
.share svg{width:100%;height:auto;border-radius:14px}code{font-size:12px;word-break:break-all}footer{margin-top:40px;font-size:13px}
"""


def e(s: object) -> str:
    return escape(str(s if s is not None else ""), quote=True)


def a(text: str, url: str) -> str:
    u = safe_url(url)
    if not u:
        return e(text)
    return f'<a href="{e(u)}" rel="noopener noreferrer nofollow">{e(text)}</a>'


def _date(it: Item) -> str:
    return f"{it.created:%b} {it.created.day}"


def render(d: Digest) -> str:
    s = d.stats
    top_n = int(s.get("top_n", 10))
    parts: list[str] = []
    p = parts.append
    p("<!DOCTYPE html>")
    p('<html lang="en"><head><meta charset="utf-8">')
    p(f'<meta http-equiv="Content-Security-Policy" content="{CSP}">')
    p('<meta name="viewport" content="width=device-width,initial-scale=1">')
    p('<meta name="referrer" content="no-referrer">')
    p(f"<title>{e(d.product)} pulse · {e(period(d))}</title><style>{CSS}</style></head><body><main>")
    p(f'<p class="muted">What the internet said · last {d.window_days} days · {e(period(d))}</p>')
    p(f"<h1>{e(d.product)} pulse</h1><p><strong>{e(headline(d))}</strong></p>")
    p(f'<div class="card"><p>{e(d.summary)}</p>')
    if d.summary_source != "template":
        p(f'<p class="muted">Summary written by {e(d.summary_source)}. Every number is computed by pulse.</p>')
    p("</div>")

    p('<div class="stats">')
    rating = f"{s['avg_rating']:.1f}{STAR}" if s["avg_rating"] is not None else "–"
    for val, lab in (
        (s["mentions"], "mentions"),
        (f"{s['positive_pct']}%", "positive"),
        (f"{s['negative_pct']}%", "negative"),
        (rating, f"avg rating ({s['reviews']} reviews)"),
        (s["competitor_moves"], "competitor moves"),
    ):
        p(f'<div class="card stat"><b>{e(val)}</b><span class="muted">{e(lab)}</span></div>')
    p("</div>")
    p(
        f'<div class="bar" aria-label="sentiment split"><span style="width:{s["positive_pct"]}%;background:var(--pos)"></span>'
        f'<span style="width:{s["neutral_pct"]}%;background:var(--neu)"></span>'
        f'<span style="width:{s["negative_pct"]}%;background:var(--neg)"></span></div>'
    )
    p(
        f'<p class="muted"><span class="pos">{s["positive"]} positive</span> · '
        f'<span class="neu">{s["neutral"]} neutral</span> · <span class="neg">{s["negative"]} negative</span></p>'
    )

    if d.warnings:
        p('<div class="card"><strong>Collection warnings</strong><ul>')
        p("".join(f"<li>{e(w)}</li>" for w in d.warnings))
        p("</ul></div>")

    p(f"<h2>Top {min(top_n, len(d.mentions))} mentions</h2>")
    if d.mentions:
        p(
            '<div class="card"><table><thead><tr><th>#</th><th>Score</th><th>Mention</th><th>Where</th><th>Engagement</th><th>Mood</th></tr></thead><tbody>'
        )
        for n, it in enumerate(d.mentions[:top_n], 1):
            where = source_name(it.source) + (f" · {it.channel}" if it.channel else "")
            p(
                f'<tr><td>{n}</td><td class="num">{it.score:.1f}</td><td>{a(truncate(it.title, 110), it.url)}'
                f' <span class="muted">{e(_date(it))}</span></td><td>{e(where)}</td><td>{e(engagement_label(it))}</td>'
                f'<td class="{_cls(it.sentiment)}">{e(it.sentiment)}</td></tr>'
            )
        p("</tbody></table></div>")
    else:
        p('<p class="muted">No mentions found in this window.</p>')

    p("<h2>Themes this period</h2>")
    if d.themes:
        p(
            '<div class="card"><table><thead><tr><th>Theme</th><th>Mentions</th><th>+</th><th>−</th><th>Keywords</th><th>Example</th></tr></thead><tbody>'
        )
        for t in d.themes[:10]:
            ex = d.item_by_uid(t.examples[0]) if t.examples else None
            p(
                f'<tr><td>{e(t.name)}</td><td class="num">{t.count}</td><td class="num pos">{t.positive}</td>'
                f'<td class="num neg">{t.negative}</td><td>{e(", ".join(t.keywords))}</td>'
                f"<td>{a(truncate(ex.title, 70), ex.url) if ex else ''}</td></tr>"
            )
        p("</tbody></table></div>")

    loved, hurting = notable_reviews(d)
    if loved or hurting:
        p("<h2>Notable reviews</h2>")
        for title, group, cls in (("What people love", loved, "good"), ("What hurts", hurting, "bad")):
            if not group:
                continue
            p(f"<h3>{title}</h3>")
            for it in group:
                p(
                    f'<div class="card"><blockquote class="{cls}"><strong>{e(it.title)}</strong> '
                    f"{STAR * (it.rating or 0)}<br>{e(truncate(it.text, 400))}<br>"
                    f'<span class="muted">— {e(it.author or "anonymous")}, {e(_date(it))} · '
                    f"{a(it.channel or source_name(it.source), it.url)}</span></blockquote></div>"
                )

    p("<h2>Competitor moves</h2>")
    if d.competitor_moves:
        p('<div class="card"><table><thead><tr><th>Competitor</th><th>Update</th><th>When</th><th>Reactions</th></tr></thead><tbody>')
        for it in d.competitor_moves[:15]:
            summ = first_line(it.text)
            p(
                f'<tr><td><span class="pill">{e(it.competitor)}</span></td><td>{a(it.title, it.url)}'
                f"{'<br><span class=muted>' + e(summ) + '</span>' if summ else ''}</td>"
                f'<td>{e(_date(it))}</td><td class="num">{it.points or "–"}</td></tr>'
            )
        p("</tbody></table></div>")
    else:
        p('<p class="muted">No competitor releases or changelog entries in this window.</p>')

    p("<h2>Share card</h2>")
    p(f'<div class="share">{svg_render.render(d)}</div>')
    p('<p class="muted">README badge:</p>')
    p(f"<div class=card><code>{e(badge_markdown(d))}</code></div>")

    p("<h2>Where the conversation happened</h2><div class=card><ul>")
    for src, cnt in s["by_source"].items():
        p(f"<li>{e(source_name(src))}: {cnt}</li>")
    dropped = ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in s["dropped"].items())
    if dropped:
        p(f'<li class="muted">Filtered out: {e(dropped)}</li>')
    p("</ul></div>")
    p(
        '<footer class="muted">Score = 10 × source weight × (1 + ln(1 + points + 2·comments + rating extremity)) '
        "× 0.5<sup>age / half-life</sup> × keyword relevance. Sentiment uses a transparent word lexicon; "
        f'star ratings dominate for reviews. Generated by <a href="https://github.com/yashkkapilesh/pulse">pulse</a> '
        f"v{__version__} on {d.generated_at:%Y-%m-%d}.</footer>"
    )
    p("</main></body></html>")
    return "\n".join(parts) + "\n"


def _cls(sentiment: str) -> str:
    return {"positive": "pos", "negative": "neg"}.get(sentiment, "neu")
