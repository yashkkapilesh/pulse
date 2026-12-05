"""Pluggable sources.

A source is a class with a unique ``name`` and a ``collect(ctx)`` method that
returns :class:`~productpulse.models.Item` objects. Register it with
``@register`` and import its module below -- or ship it in your own package and
expose it through the ``productpulse.sources`` entry-point group::

    [project.entry-points."productpulse.sources"]
    mastodon = "my_pkg.mastodon:MastodonSource"

See CONTRIBUTING.md for a walkthrough.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from importlib import metadata
from typing import ClassVar

from productpulse.config import Config
from productpulse.models import Item
from productpulse.net import Transport


@dataclass
class Context:
    """Everything a source needs. Sources must fetch only via ``ctx.transport``."""

    config: Config
    transport: Transport
    now: datetime
    since: datetime
    env: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)


class Source:
    """Base class for sources."""

    name: ClassVar[str] = ""
    description: ClassVar[str] = ""
    #: True if items from this source are inherently about the target (e.g. your
    #: own app's reviews), so they skip the keyword filter.
    targeted: ClassVar[bool] = False

    def enabled(self, ctx: Context) -> bool:
        """Return False when the config gives this source nothing to do."""
        return True

    def collect(self, ctx: Context) -> list[Item]:  # pragma: no cover - interface
        raise NotImplementedError


REGISTRY: dict[str, type[Source]] = {}


def register(cls: type[Source]) -> type[Source]:
    if not cls.name:
        raise ValueError(f"{cls.__name__} must define a non-empty 'name'")
    if cls.name in REGISTRY and REGISTRY[cls.name] is not cls:
        raise ValueError(f"source name {cls.name!r} already registered")
    REGISTRY[cls.name] = cls
    return cls


def _load_entry_points() -> None:
    try:
        eps = metadata.entry_points(group="productpulse.sources")
    except Exception:  # pragma: no cover - defensive
        return
    for ep in eps:
        try:
            cls = ep.load()
            if isinstance(cls, type) and issubclass(cls, Source):
                register(cls)
        except Exception:  # noqa: S112  # pragma: no cover - a broken plugin must not break pulse
            continue


def get_sources() -> dict[str, type[Source]]:
    return dict(REGISTRY)


# Built-in sources register themselves on import.
from productpulse.sources import appstore, feeds, github_releases, hackernews, reddit  # noqa: E402,F401

_load_entry_points()
