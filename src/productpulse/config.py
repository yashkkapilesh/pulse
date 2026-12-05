"""Load and validate ``pulse.json`` (or ``pulse.toml`` on Python 3.11+)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

MAX_CONFIG_BYTES = 256 * 1024

DEFAULT_SOURCE_WEIGHTS: dict[str, float] = {
    "hackernews": 1.2,
    "reddit": 1.0,
    "appstore": 1.1,
    "github_releases": 1.0,
    "feeds": 0.8,
}


class ConfigError(ValueError):
    pass


@dataclass
class Competitor:
    name: str
    keywords: list[str] = field(default_factory=list)
    github: list[str] = field(default_factory=list)  # "owner/repo"
    feeds: list[str] = field(default_factory=list)  # changelog / blog RSS or Atom URLs


@dataclass
class Feed:
    url: str
    name: str = ""


@dataclass
class App:
    id: str
    country: str = "us"
    name: str = ""


@dataclass
class Config:
    product: str
    keywords: list[str]
    exclude: list[str] = field(default_factory=list)
    window_days: int = 30
    half_life_days: float = 7.0
    sources: list[str] = field(default_factory=lambda: list(DEFAULT_SOURCE_WEIGHTS))
    source_weights: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_SOURCE_WEIGHTS))
    apps: list[App] = field(default_factory=list)
    subreddits: list[str] = field(default_factory=list)
    feeds: list[Feed] = field(default_factory=list)
    competitors: list[Competitor] = field(default_factory=list)
    top_n: int = 10
    max_items_per_source: int = 100
    appstore_pages: int = 1
    theme_stopwords: list[str] = field(default_factory=list)  # words never used as emergent themes
    options: dict[str, Any] = field(default_factory=dict)  # free-form, for plugin sources


def _str_list(value: Any, key: str) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ConfigError(f"'{key}' must be a list of strings")
    return [v.strip() for v in value if v.strip()]


def _num(value: Any, key: str, lo: float, hi: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"'{key}' must be a number")
    if not lo <= value <= hi:
        raise ConfigError(f"'{key}' must be between {lo} and {hi}")
    return value


def from_dict(data: dict[str, Any]) -> Config:
    if not isinstance(data, dict):
        raise ConfigError("config must be an object")
    product = data.get("product")
    if not isinstance(product, str) or not product.strip():
        raise ConfigError("'product' (your product name) is required")
    keywords = _str_list(data.get("keywords"), "keywords") or [product.strip()]

    apps: list[App] = []
    for a in data.get("apps", []) or []:
        if isinstance(a, (str, int)):
            a = {"id": str(a)}
        if not isinstance(a, dict) or not str(a.get("id", "")).isdigit():
            raise ConfigError("each entry in 'apps' needs a numeric App Store 'id'")
        country = str(a.get("country", "us")).lower()
        if not (len(country) == 2 and country.isalpha()):
            raise ConfigError(f"invalid App Store country code: {country!r}")
        apps.append(App(id=str(a["id"]), country=country, name=str(a.get("name", ""))))

    feeds: list[Feed] = []
    for f in data.get("feeds", []) or []:
        if isinstance(f, str):
            f = {"url": f}
        if not isinstance(f, dict) or not isinstance(f.get("url"), str):
            raise ConfigError("each entry in 'feeds' needs a 'url'")
        feeds.append(Feed(url=f["url"], name=str(f.get("name", ""))))

    competitors: list[Competitor] = []
    for c in data.get("competitors", []) or []:
        if isinstance(c, str):
            c = {"name": c}
        if not isinstance(c, dict) or not isinstance(c.get("name"), str):
            raise ConfigError("each competitor needs a 'name'")
        gh = _str_list(c.get("github"), "competitors[].github")
        for repo in gh:
            if repo.count("/") != 1:
                raise ConfigError(f"GitHub repo must look like 'owner/repo': {repo!r}")
        competitors.append(
            Competitor(
                name=c["name"].strip(),
                keywords=_str_list(c.get("keywords"), "competitors[].keywords") or [c["name"].strip()],
                github=gh,
                feeds=_str_list(c.get("feeds"), "competitors[].feeds"),
            )
        )

    weights = dict(DEFAULT_SOURCE_WEIGHTS)
    for k, v in (data.get("source_weights") or {}).items():
        weights[str(k)] = float(_num(v, f"source_weights.{k}", 0, 10))

    subreddits = [s.removeprefix("r/") for s in _str_list(data.get("subreddits"), "subreddits")]
    for s in subreddits:
        if not s.replace("_", "").isalnum():
            raise ConfigError(f"invalid subreddit name: {s!r}")

    cfg = Config(
        product=product.strip(),
        keywords=keywords,
        exclude=_str_list(data.get("exclude"), "exclude"),
        window_days=int(_num(data.get("window_days", 30), "window_days", 1, 365)),
        half_life_days=float(_num(data.get("half_life_days", 7), "half_life_days", 0.5, 365)),
        sources=_str_list(data.get("sources"), "sources") or list(DEFAULT_SOURCE_WEIGHTS),
        source_weights=weights,
        apps=apps,
        subreddits=subreddits,
        feeds=feeds,
        competitors=competitors,
        top_n=int(_num(data.get("top_n", 10), "top_n", 1, 100)),
        max_items_per_source=int(_num(data.get("max_items_per_source", 100), "max_items_per_source", 1, 1000)),
        theme_stopwords=_str_list(data.get("theme_stopwords"), "theme_stopwords"),
        appstore_pages=int(_num(data.get("appstore_pages", 1), "appstore_pages", 1, 10)),
        options=data.get("options") or {},
    )
    return cfg


def load(path: str | Path) -> Config:
    p = Path(path)
    if not p.is_file():
        raise ConfigError(f"config file not found: {p} (create one with `pulse init`)")
    raw = p.read_bytes()
    if len(raw) > MAX_CONFIG_BYTES:
        raise ConfigError("config file is too large")
    if p.suffix == ".toml":
        try:
            import tomllib
        except ImportError as e:  # pragma: no cover - py3.10
            raise ConfigError("TOML config needs Python 3.11+; use pulse.json instead") from e
        try:
            data = tomllib.loads(raw.decode("utf-8"))
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
            raise ConfigError(f"invalid TOML in {p}: {e}") from e
    else:
        try:
            data = json.loads(raw.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            raise ConfigError(f"invalid JSON in {p}: {e}") from e
    return from_dict(data)


def template(product: str = "YourProduct") -> dict[str, Any]:
    """Starter config written by ``pulse init``."""
    return {
        "product": product,
        "keywords": [product.lower()],
        "exclude": [],
        "window_days": 30,
        "half_life_days": 7,
        "sources": list(DEFAULT_SOURCE_WEIGHTS),
        "apps": [{"id": "000000000", "country": "us", "name": product}],
        "subreddits": [],
        "feeds": [],
        "competitors": [
            {
                "name": "CompetitorA",
                "keywords": ["competitora"],
                "github": ["competitor-org/competitor-repo"],
                "feeds": ["https://competitora.example.com/changelog.xml"],
            }
        ],
        "top_n": 10,
    }
