"""Small, dependency-free text helpers."""

from __future__ import annotations

import html
import re
import urllib.parse

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9'+-]*")

TRACKING_PARAMS = {"fbclid", "gclid", "ref", "ref_src", "ref_url", "source", "s", "share_id", "mc_cid", "mc_eid"}

STOPWORDS = frozenset(
    """a about above after again against all am an and any are as at be because been before being below
    between both but by can could did do does doing down during each few for from further had has have having
    he her here hers him his how i if in into is it its itself just me more most my no nor not of off on once
    only or other our ours out over own same she should so some such than that the their theirs them then there
    these they this those through to too under until up very was we were what when where which while who whom
    why will with would you your yours im ive dont doesnt didnt cant wont isnt its thats also really get got one
    use using used app apps like even still much make made way thing things anyone does new now time been
    know think want need going go well lot back see try tried since every day days year years week weeks
    ago been via vs http https www com amp quot gt lt nbsp""".split()
)


def strip_html(s: str) -> str:
    """Remove tags and unescape entities. For display text only (never re-emitted unescaped)."""
    s = _TAG_RE.sub(" ", s or "")
    s = html.unescape(s)
    return _WS_RE.sub(" ", s).strip()


def tokens(s: str) -> list[str]:
    return _TOKEN_RE.findall((s or "").lower().replace("’", "'"))


def content_tokens(s: str) -> list[str]:
    out = []
    for t in tokens(s):
        if t.endswith("'s"):
            t = t[:-2]
        t = t.strip("'-+")
        if len(t) > 2 and t not in STOPWORDS and not t.isdigit():
            out.append(t)
    return out


def normalize_url(url: str) -> str:
    """Canonical form for dedupe: https, no www, no tracking params/fragment/trailing slash."""
    if not url:
        return ""
    try:
        p = urllib.parse.urlsplit(url.strip())
    except ValueError:
        return url.strip().lower()
    host = (p.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if host in {"old.reddit.com", "np.reddit.com", "m.reddit.com"}:
        host = "reddit.com"
    query = [
        (k, v)
        for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in TRACKING_PARAMS
    ]
    query.sort()
    path = p.path.rstrip("/") or ""
    q = urllib.parse.urlencode(query)
    return f"https://{host}{path}" + (f"?{q}" if q else "")


def title_similarity(a: str, b: str) -> float:
    """Jaccard similarity of content-token sets (0..1)."""
    ta, tb = set(content_tokens(a)), set(content_tokens(b))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def count_phrase(text: str, phrase: str) -> int:
    """Case-insensitive whole-word phrase count."""
    if not phrase:
        return 0
    pat = r"(?<![a-z0-9])" + re.escape(phrase.lower()) + r"(?![a-z0-9])"
    return len(re.findall(pat, (text or "").lower()))


def truncate(s: str, n: int) -> str:
    s = s or ""
    return s if len(s) <= n else s[: max(0, n - 1)].rstrip() + "…"
