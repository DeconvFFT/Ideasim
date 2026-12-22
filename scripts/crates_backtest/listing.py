"""Listing candidates (frame section 3).

Page times: rng = random.Random(20261216); draw i is T = rng.uniform(start, end) in epoch seconds, where the window
is the core one for draws 1 to CORE_PAGES and the extended one after that (only reached if the extension is
triggered). One stream, so draw i never depends on how many draws were read. Each draw reads one page,
`GET /api/v1/crates?sort=new&per_page=100&seek=<t>` with t = base64url(JSON [microseconds of T, 2147483647]) and the
padding stripped, as the pilot's seek.py. The page holds the 100 crates created just before T, newest first.
Crates already seen on an earlier page are counted once. The prefilter (I3 on listing name and current repository)
only chooses which crates get a detail call.
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import random
from dataclasses import dataclass, field

from . import frame
from . import rules_v2 as R


def seek_token(t: float) -> str:
    us = round(t * 1_000_000)
    raw = json.dumps([us, frame.SEEK_TIE], separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_seek(token: str) -> list:
    return json.loads(base64.urlsafe_b64decode(token + "=" * (-len(token) % 4)))


def window_bounds(window) -> tuple[float, float]:
    """[00:00Z of the first D0 date, 00:00Z of the day after the last) in epoch seconds."""
    lo = dt.datetime.combine(window[0], dt.time(), dt.timezone.utc)
    hi = dt.datetime.combine(window[1] + dt.timedelta(days=1), dt.time(), dt.timezone.utc)
    return lo.timestamp(), hi.timestamp()


@dataclass(frozen=True)
class Draw:
    index: int          # 1-based, in draw order
    phase: str          # "core" or "extension"
    t: float            # epoch seconds

    @property
    def token(self) -> str:
        return seek_token(self.t)

    @property
    def url(self) -> str:
        return frame.LISTING_URL.format(token=self.token)

    @property
    def iso(self) -> str:
        return dt.datetime.fromtimestamp(self.t, dt.timezone.utc).isoformat().replace("+00:00", "Z")


class Draws:
    def __init__(self, seed: int = frame.SEED, core_pages: int = frame.CORE_PAGES):
        self.rng = random.Random(seed)
        self.core_pages = core_pages
        self.made: list[Draw] = []

    def get(self, i: int) -> Draw:
        while len(self.made) < i:
            n = len(self.made) + 1
            phase = "core" if n <= self.core_pages else "extension"
            lo, hi = window_bounds(R.CORE_WINDOW if phase == "core" else R.EXTENDED_WINDOW)
            self.made.append(Draw(n, phase, self.rng.uniform(lo, hi)))
        return self.made[i - 1]


@dataclass
class Listed:
    name: str
    created_at: str
    downloads: int
    repository: str | None
    page: int
    raw: dict = field(repr=False)

    @property
    def prefiltered(self) -> bool:
        return R.prefilter(self.raw)

    def as_rule_input(self) -> dict:
        return {"name": self.name, "created_at": self.created_at, "repository": self.repository}


class Pages:
    """Crates from the pages read so far, each counted once under its canonical name, first page wins."""

    def __init__(self):
        self.crates: dict[str, Listed] = {}

    def add(self, page: int, crates) -> list[Listed]:
        new = []
        for c in crates:
            k = R.canon(c["name"])
            if k in self.crates:
                continue
            x = Listed(c["name"], c["created_at"], int(c.get("downloads") or 0), c.get("repository"), page, c)
            self.crates[k] = x
            new.append(x)
        return new

    def prefiltered(self) -> list[Listed]:
        return [c for c in self.crates.values() if c.prefiltered]


def fetch_page(client, draw: Draw) -> list[dict]:
    status, body = client.get_json(draw.url)
    if status != 200 or not isinstance(body, dict) or not isinstance(body.get("crates"), list):
        raise RuntimeError(f"listing page {draw.index} ({draw.iso}) did not return crates (HTTP {status})")
    return body["crates"]
