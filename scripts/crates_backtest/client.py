"""GET for crates.io and static.crates.io: store first, then at most one request per second with a fixed User-Agent.

Every network attempt is appended to <out>/requests.jsonl with its UTC time. A 200 or 404 is an answer and is kept in
the raw store, so a re-run (or a resumed build) asks the store first and makes no request for anything it already
has. Rate limits (429), server errors (5xx) and dropped connections are retried a few times with a growing pause and
never kept. Any other status stops the build: it is better to look than to keep a wrong answer.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from . import frame
from .store import Entry, RawStore

ALLOWED_HOSTS = frozenset({"crates.io", "static.crates.io"})
KEPT = (200, 404)
RETRY = (429, 500, 502, 503, 504)
RETRIES = 4
BACKOFF_S = 5.0
TIMEOUT_S = 120


class ClientError(RuntimeError):
    pass


class TransportError(OSError):
    """The connection failed before any HTTP status arrived."""


class SystemClock:
    monotonic = staticmethod(time.monotonic)
    sleep = staticmethod(time.sleep)

    @staticmethod
    def now() -> dt.datetime:
        return dt.datetime.now(dt.timezone.utc)


def utc_iso(t: dt.datetime) -> str:
    return t.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def urllib_transport(url: str, headers: dict) -> tuple[int, bytes]:
    """The real transport: urllib through the environment's proxy settings."""
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise TransportError(str(e)) from e


class Pacer:
    """Keeps request starts at least `interval` seconds apart."""

    def __init__(self, clock, interval: float):
        self.clock, self.interval, self.last = clock, interval, None

    def wait(self) -> None:
        if self.last is not None:
            gap = self.last + self.interval - self.clock.monotonic()
            if gap > 0:
                self.clock.sleep(gap)
        self.last = self.clock.monotonic()


class RequestLog:
    def __init__(self, out: Path):
        self.path = Path(out) / "requests.jsonl"

    def write(self, row: dict) -> None:
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, sort_keys=True) + "\n")


class Client:
    def __init__(self, out: Path, transport=None, clock=None, user_agent: str = frame.USER_AGENT,
                 interval: float = frame.CRATES_INTERVAL_S):
        self.out = Path(out)
        self.out.mkdir(parents=True, exist_ok=True)
        self.store = RawStore(self.out)
        self.log = RequestLog(self.out)
        self.transport = transport or urllib_transport
        self.clock = clock or SystemClock()
        self.pacer = Pacer(self.clock, interval)
        self.headers = {"User-Agent": user_agent, "Accept": "application/json, text/html;q=0.9"}
        self.network_calls = 0

    def get(self, url: str) -> Entry:
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.hostname not in ALLOWED_HOSTS:
            raise ClientError(f"refusing {url!r}: only https on host crates.io or static.crates.io")
        kept = self.store.get(url)
        if kept is not None:
            return kept
        last = None
        for attempt in range(1 + RETRIES):
            if attempt:
                self.clock.sleep(BACKOFF_S * 2 ** (attempt - 1))
            self.pacer.wait()
            when = utc_iso(self.clock.now())
            self.network_calls += 1
            try:
                status, body = self.transport(url, dict(self.headers))
            except TransportError as e:
                self.log.write({"t": when, "via": "https", "url": url, "status": None, "error": str(e)[:200]})
                last = f"connection failed: {e}"
                continue
            self.log.write({"t": when, "via": "https", "url": url, "status": status, "bytes": len(body),
                            "sha256": hashlib.sha256(body).hexdigest()})
            if status in KEPT:
                return self.store.put(url, status, body, when)
            last = f"HTTP {status}"
            if status not in RETRY:
                break
        raise ClientError(f"GET {url} failed: {last}")

    def get_json(self, url: str):
        """(status, parsed JSON or None for a 404)."""
        e = self.get(url)
        return e.status, (e.json() if e.status == 200 else None)
