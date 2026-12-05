"""Competitor GitHub releases via the public REST API.

Works keyless (60 requests/hour per IP). Set ``GITHUB_TOKEN`` to raise the
limit; the token is read from the environment and only ever sent to
api.github.com.
"""

from __future__ import annotations

import urllib.parse

from productpulse.models import Item
from productpulse.net import FetchError
from productpulse.sources import Context, Source, register
from productpulse.sources._util import as_int, parse_date, parse_json, slug
from productpulse.text import strip_html

API = "https://api.github.com/repos/{owner}/{repo}/releases?per_page={n}"


@register
class GitHubReleasesSource(Source):
    name = "github_releases"
    description = "Competitor GitHub releases (REST API; optional GITHUB_TOKEN)"
    targeted = True

    def enabled(self, ctx: Context) -> bool:
        return any(c.github for c in ctx.config.competitors)

    def collect(self, ctx: Context) -> list[Item]:
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        token = ctx.env.get("GITHUB_TOKEN", "").strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        items: list[Item] = []
        for comp in ctx.config.competitors:
            for full in comp.github:
                owner, repo = full.split("/", 1)
                url = API.format(
                    owner=urllib.parse.quote(owner, safe=""),
                    repo=urllib.parse.quote(repo, safe=""),
                    n=min(ctx.config.max_items_per_source, 100),
                )
                try:
                    body = ctx.transport.get(url, fixture=f"github-{slug(owner)}-{slug(repo)}.json", headers=headers)
                    data = parse_json(body, "github")
                except FetchError as e:
                    ctx.warn(f"github_releases {full}: {e}")
                    continue
                if not isinstance(data, list):
                    ctx.warn(f"github_releases {full}: unexpected response shape")
                    continue
                for r in data:
                    it = self._to_item(r, full, comp.name)
                    if it:
                        items.append(it)
        return items

    @staticmethod
    def _to_item(r: object, full: str, competitor: str) -> Item | None:
        if not isinstance(r, dict) or r.get("draft"):
            return None
        created = parse_date(r.get("published_at") or r.get("created_at"))
        url = str(r.get("html_url") or "")
        if created is None or not url.startswith("https://"):
            return None
        tag = str(r.get("tag_name") or "")
        name = strip_html(str(r.get("name") or "")) or tag
        title = name if tag and tag in name else (f"{name} ({tag})" if tag else name)
        reactions = r.get("reactions") if isinstance(r.get("reactions"), dict) else {}
        return Item(
            source="github_releases",
            id=f"{full}@{tag or r.get('id')}",
            kind="release",
            title=f"{competitor} {title}".strip() if competitor.lower() not in title.lower() else title,
            text=str(r.get("body") or "")[:4000],
            url=url,
            created=created,
            author=str((r.get("author") or {}).get("login", "")) if isinstance(r.get("author"), dict) else "",
            points=as_int(reactions.get("total_count")),
            competitor=competitor,
            channel=full + (" (pre-release)" if r.get("prerelease") else ""),
            targeted=True,
        )
