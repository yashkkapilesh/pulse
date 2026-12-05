"""Accessible, script-free navigation for long self-contained reports."""
import re
from functools import wraps
from html import escape, unescape

CSS = """
.report-index{position:sticky;
top:0;
z-index:20;
background:var(--sheet,var(--paper,var(--ground,#fff)));
color:var(--ink,#18251e);
border-bottom:1px solid var(--rule,#dce2da);
padding:12px max(5vw,16px);
font:400 14px/1.45 var(--sans,system-ui,sans-serif)}

.report-index summary{cursor:pointer;
font-size:13px;
letter-spacing:.025em;
min-height:36px;
align-items:center}
.report-index-links{display:flex;
gap:8px 24px;
flex-wrap:wrap;
padding:5px 0}
.report-index-links a{text-decoration:none;
border-bottom:1px solid transparent;
padding:7px 0;
min-height:34px}
.report-index-links a:hover{border-color:currentColor}
.report-index a:focus-visible,.report-skip:focus-visible{outline:2px solid currentColor;
outline-offset:4px}
.report-skip{position:fixed;
top:-100px;
left:16px;
z-index:100;
background:#fff;
color:#15261c;
padding:14px 18px}
.report-skip:focus{top:12px}
h2[id]{scroll-margin-top:110px}
th[scope=col]{font-variant-numeric:tabular-nums}

@media(min-width:800px){.report-index summary{display:none}
.report-index:not([open]) .report-index-links{display:flex}
}

@media(max-width:799px){.report-index-links{max-height:190px;
overflow:auto;
display:grid;
grid-template-columns:1fr 1fr;
gap:4px 20px}
.report-index summary{display:flex}
.report-index a{overflow-wrap:anywhere}
.report-section{scroll-margin-top:80px}
}

@media print{.report-index,.report-skip{display:none!important}
thead{display:table-header-group}
tr,figure{break-inside:avoid}
details>summary{break-after:avoid}
}

@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto!important}
}

"""

def enhance_html(markup: str) -> str:
    """Keep the original report and its CSP; add safe heading links and table semantics."""
    if 'class="report-index"' in markup:
        return markup
    used = set(re.findall(r'\bid=[\"\']([^\"\']+)', markup))
    links = []
    def heading(match):
        attrs, content = match.groups()
        existing = re.search(r'\bid=[\"\']([^\"\']+)', attrs)
        if existing:
            anchor = unescape(existing.group(1))
        else:
            n = len(links) + 1
            anchor = f'report-section-{n}'
            while anchor in used:
                n += 1
                anchor = f'report-section-{n}'
            used.add(anchor)
            attrs += f' id="{anchor}"'
        label = ' '.join(unescape(re.sub(r'<[^>]+>', '', content)).split())
        if label:
            links.append((anchor, label))
        return f'<h2{attrs}>{content}</h2>'
    markup = re.sub(r'<h2\b([^>]*)>([\s\S]*?)</h2>', heading, markup, flags=re.I)
    if not links:
        return markup
    nav = (
        '<a class="report-skip" href="#'
        + escape(links[0][0], quote=True) + '">Skip to results</a>'
    )
    nav += (
        '<details class="report-index" open><summary>On this page</summary>'
        '<nav class="report-index-links" aria-label="Report sections">'
    )
    nav += ''.join(
        f'<a href="#{escape(anchor, quote=True)}">{escape(label)}</a>'
        for anchor, label in links
    )
    nav += '</nav></details>'
    markup = re.sub(r'(<body\b[^>]*>)', lambda m: m.group(1) + nav, markup, count=1, flags=re.I)
    markup = markup.replace('</head>', '<style>' + CSS + '</style></head>', 1)
    def header_cell(match):
        attrs = match.group(1)
        scope = ' scope="col"' if 'scope=' not in attrs else ''
        return '<th' + attrs + scope + '>'
    markup = re.sub(r'<th(?!ead)\b([^>]*)>', header_cell, markup)
    return markup


def enhance_report(function):
    """Preserve the renderer's name and signature for public library callers."""
    @wraps(function)
    def wrapped(*args, **kwargs):
        return enhance_html(function(*args, **kwargs))
    return wrapped
