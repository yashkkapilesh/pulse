"""The only place pulse touches the network.

Every source fetches through a :class:`Transport`. Two implementations ship:

* :class:`LiveTransport` -- HTTPS only, timeouts, response-size cap, redirect
  guard, per-host politeness delay and retry with backoff on 429/5xx.
* :class:`FixtureTransport` -- reads recorded responses from a directory, so the
  demo and the test-suite never touch the network.
"""

from __future__ import annotations

import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from productpulse import __version__

#: Descriptive User-Agent. Identifies the tool, never the person running it.
USER_AGENT = f"product-pulse/{__version__} (+https://github.com/yashkkapilesh/pulse)"
DEFAULT_TIMEOUT = 15.0
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
MAX_RETRIES = 3
MAX_RETRY_AFTER = 60.0
#: Minimum seconds between requests to the same host.
HOST_DELAYS = {"www.reddit.com": 2.0, "reddit.com": 2.0, "old.reddit.com": 2.0}
DEFAULT_HOST_DELAY = 0.5


class FetchError(Exception):
    """A request failed in a way the caller should report and move on from."""


class FixtureMissing(FetchError):
    """Offline mode: no recorded response exists for this request."""


class Transport(Protocol):
    def get(self, url: str, *, fixture: str, headers: dict[str, str] | None = None) -> bytes:
        """Return the response body for ``url``.

        ``fixture`` is a stable, filesystem-safe key that offline transports use
        to locate a recorded response (``<dir>/<fixture>``).
        """
        ...


def require_https(url: str) -> None:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or not parts.netloc:
        raise FetchError(f"refusing non-HTTPS URL: {url!r}")


def safe_fixture_name(name: str) -> str:
    """Make a fixture key safe to use as a single path component."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-.")
    if not cleaned:
        raise ValueError("empty fixture name")
    return cleaned[:150]


class _HttpsOnlyRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        require_https(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class LiveTransport:
    """Real HTTPS fetcher with conservative defaults."""

    def __init__(
        self,
        timeout: float = DEFAULT_TIMEOUT,
        max_bytes: int = MAX_RESPONSE_BYTES,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        opener: urllib.request.OpenerDirector | None = None,
    ) -> None:
        self.timeout = timeout
        self.max_bytes = max_bytes
        self._sleep = sleep
        self._clock = clock
        self._last: dict[str, float] = {}
        self._opener = opener or urllib.request.build_opener(_HttpsOnlyRedirect())

    def _polite_wait(self, host: str) -> None:
        delay = HOST_DELAYS.get(host, DEFAULT_HOST_DELAY)
        last = self._last.get(host)
        if last is not None:
            wait = delay - (self._clock() - last)
            if wait > 0:
                self._sleep(wait)
        self._last[host] = self._clock()

    def get(self, url: str, *, fixture: str, headers: dict[str, str] | None = None) -> bytes:
        require_https(url)
        host = urllib.parse.urlsplit(url).hostname or ""
        hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json, application/xml;q=0.9, */*;q=0.5"}
        hdrs.update(headers or {})
        backoff = 2.0
        last_err: Exception | None = None
        for attempt in range(MAX_RETRIES):
            self._polite_wait(host)
            req = urllib.request.Request(url, headers=hdrs, method="GET")
            try:
                with self._opener.open(req, timeout=self.timeout) as resp:
                    body = resp.read(self.max_bytes + 1)
                    if len(body) > self.max_bytes:
                        raise FetchError(f"response from {host} exceeds {self.max_bytes} bytes")
                    return body
            except urllib.error.HTTPError as e:
                last_err = e
                if e.code == 429 or 500 <= e.code < 600:
                    wait = backoff
                    retry_after = e.headers.get("Retry-After") if e.headers else None
                    if retry_after and retry_after.strip().isdigit():
                        wait = float(retry_after.strip())
                    if attempt < MAX_RETRIES - 1:
                        self._sleep(min(wait, MAX_RETRY_AFTER))
                        backoff *= 2
                        continue
                raise FetchError(f"HTTP {e.code} from {host}") from e
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                last_err = e
                if attempt < MAX_RETRIES - 1:
                    self._sleep(backoff)
                    backoff *= 2
                    continue
                raise FetchError(f"network error contacting {host}: {e}") from e
        raise FetchError(f"giving up on {host}: {last_err}")  # pragma: no cover


class FixtureTransport:
    """Serve recorded responses from ``directory/<fixture>``."""

    def __init__(self, directory: str | os.PathLike[str], max_bytes: int = MAX_RESPONSE_BYTES) -> None:
        self.directory = Path(directory)
        if not self.directory.is_dir():
            raise FileNotFoundError(f"fixture directory not found: {self.directory}")
        self.max_bytes = max_bytes
        self.requests: list[str] = []

    def get(self, url: str, *, fixture: str, headers: dict[str, str] | None = None) -> bytes:
        require_https(url)
        self.requests.append(url)
        path = self.directory / safe_fixture_name(fixture)
        if not path.is_file():
            raise FixtureMissing(f"no fixture {path.name!r} for {url}")
        if path.stat().st_size > self.max_bytes:
            raise FetchError(f"fixture {path.name} exceeds {self.max_bytes} bytes")
        return path.read_bytes()
