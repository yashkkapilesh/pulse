"""Shared test helpers. Tests never touch the network."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from productpulse.config import from_dict
from productpulse.models import Item
from productpulse.net import FixtureMissing

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "examples" / "fixtures"
NOW = datetime(2026, 12, 5, 9, 0, tzinfo=timezone.utc)


class FakeTransport:
    """Maps fixture keys to in-memory bodies and records every request."""

    def __init__(self, responses: dict[str, bytes | str | object]):
        self.responses = responses
        self.calls: list[tuple[str, str, dict]] = []

    def get(self, url: str, *, fixture: str, headers: dict[str, str] | None = None) -> bytes:
        self.calls.append((url, fixture, dict(headers or {})))
        if fixture not in self.responses:
            raise FixtureMissing(fixture)
        body = self.responses[fixture]
        if isinstance(body, bytes):
            return body
        if isinstance(body, str):
            return body.encode()
        return json.dumps(body).encode()


def cfg(**over):
    data = {"product": "Lumenote", "keywords": ["lumenote"]}
    data.update(over)
    return from_dict(data)


def item(**kw) -> Item:
    base = {
        "source": "reddit",
        "id": "x1",
        "title": "Lumenote is great",
        "url": "https://www.reddit.com/r/x/comments/x1/",
        "created": NOW,
    }
    base.update(kw)
    return Item(**base)
