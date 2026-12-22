"""One crate's inclusion check, fetching only what the next rule needs.

Order (cheapest first, each step only if every rule so far passed):
1. I1 seen list and I7 (from the caller), with no request;
2. the crate record (`/api/v1/crates/<name>`): I1 window, I2, I3, I5b, and the record parts of I4 and I5;
3. the README as rendered at first publish (static.crates.io): I4, I4b, I5;
4. GitHub search (batched by the caller through GitHubSearch): I6;
5. the publisher's crates (`/api/v1/crates?user_id=<id>&sort=new&per_page=100`, further pages only while they reach
   back 30 days before launch): I8.
The decision equals rules_v2.evaluate on the same records; stopping early only saves requests. A crate's row keeps
its rule results and the sha256 and retrieval time of every response it used, and no download count.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from . import rules_v2 as R
from .listing import Listed

API = "https://crates.io/api/v1/crates"
DETAIL_URL = API + "/{name}"
README_URL = "https://static.crates.io/readmes/{name}/{name}-{num}.html"
USER_URL = API + "?user_id={uid}&sort=new&per_page=100"
EVAL_ORDER = ("I1", "I7", "I2", "I3", "I5b", "I4", "I4b", "I5", "I6", "I8")
assert set(EVAL_ORDER) == set(R.RULE_IDS)


def window_name(window) -> str:
    return "core" if tuple(window) == R.CORE_WINDOW else "extended"


@dataclass
class Check:
    listed: Listed
    window: str
    winner: bool
    rules: dict = field(default_factory=dict)
    v0: dict | None = None
    sources: list = field(default_factory=list)
    flags: list = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.listed.name

    @property
    def stopped_at(self):
        return next((r for r in EVAL_ORDER if r in self.rules and not self.rules[r]["ok"]), None)

    @property
    def awaiting_i6(self) -> bool:
        return self.stopped_at is None and "I6" not in self.rules

    @property
    def eligible(self):
        if self.stopped_at:
            return False
        return True if all(r in self.rules for r in EVAL_ORDER) else None

    @property
    def kind(self):
        return R.kind(self.v0) if self.v0 else None

    @property
    def repo(self):
        return R.repo_of(self.v0.get("repository")) if self.v0 else None

    def _set(self, rid: str, result: dict) -> None:
        self.rules[rid] = result
        self.rules = {k: self.rules[k] for k in EVAL_ORDER if k in self.rules}

    def row(self) -> dict:
        v = self.v0 or {}
        first = None if not v else {
            "id": v.get("id"), "num": v.get("num"), "created_at": v.get("created_at"), "license": v.get("license"),
            "repository": v.get("repository"), "description": v.get("description"),
            "bin_names": v.get("bin_names") or [], "readme_path": v.get("readme_path"), "dl_path": v.get("dl_path"),
            "yanked": v.get("yanked"), "total_code_lines": (v.get("linecounts") or {}).get("total_code_lines"),
            "published_by": {k: (v.get("published_by") or {}).get(k) for k in ("id", "login")},
        }
        return {"name": self.name, "page": self.listed.page, "listing_created_at": self.listed.created_at,
                "listing_repository": self.listed.repository, "window": self.window, "i7_winner": self.winner,
                "rules": self.rules, "stopped_at": self.stopped_at, "eligible": self.eligible, "kind": self.kind,
                "first_version": first, "repo": "/".join(self.repo) if self.repo else None,
                "flags": sorted(set(self.flags)), "sources": self.sources}


class Checker:
    def __init__(self, client, gh, seen: frozenset):
        self.client, self.gh, self.seen = client, gh, seen

    def _fetch(self, chk: Check, url: str):
        e = self.client.get(url)
        chk.sources.append({"url": url, "status": e.status, "sha256": e.sha256, "retrieved_at": e.retrieved_at})
        return e

    def pre(self, item: Listed, winner: bool, window) -> Check:
        """Rules I1 to I5b and I7. Ends either failed or waiting for the I6 search."""
        chk = Check(item, window_name(window), winner)
        if R.canon(item.name) in self.seen:
            chk._set("I1", {"ok": False, "why": "seen during design"})
            return chk
        chk._set("I7", R.i7(winner))
        if not winner:
            return chk
        e = self._fetch(chk, DETAIL_URL.format(name=item.name))
        if e.status != 200:
            chk._set("I1", {"ok": False, "why": "crate record not found", "status": e.status})
            return chk
        rec = e.json()
        v0 = chk.v0 = R.first_version(rec)
        name = rec["crate"]["name"]
        chk._set("I1", R.i1(name, v0, self.seen, window))
        chk._set("I2", R.i2(v0))
        chk._set("I3", R.i3(name, v0))
        chk._set("I5b", R.i5b(v0))
        early4 = R.i4(v0, None, None)
        if early4["why"] in ("first version has no description", "first version has no README"):
            chk._set("I4", early4)
        early5 = R.i5(name, v0, None)
        if not early5["ok"]:
            chk._set("I5", early5)
        if chk.stopped_at:
            return chk
        e = self._fetch(chk, README_URL.format(name=name, num=v0["num"]))
        html = e.body.decode("utf-8", "replace") if e.status == 200 else None
        chk._set("I4", R.i4(v0, e.status, html))
        if e.status == 200:
            chk._set("I4b", R.i4b(html))
            chk._set("I5", R.i5(name, v0, html))
        return chk

    def finish(self, chk: Check) -> Check:
        """Rules I6 and I8 for a crate waiting on I6 whose repository the search already answered."""
        if not chk.awaiting_i6:
            return chk
        if not self.gh.is_known(chk.repo):
            raise RuntimeError(f"{chk.name}: GitHub search has not answered for {chk.repo}")
        r6 = R.i6(self.gh.lookup([chk.repo])[chk.repo])
        chk._set("I6", r6)
        if r6.get("flag"):
            chk.flags.append(r6["flag"])
        if not r6["ok"]:
            return chk
        at = R.launch(chk.v0)
        uid = (chk.v0.get("published_by") or {}).get("id")
        crates = self.user_crates(chk, uid, at) if uid else []
        chk._set("I8", R.i8(chk.name, chk.v0, at, crates))
        return chk

    def user_crates(self, chk: Check, uid, at: dt.datetime) -> list:
        url, out = USER_URL.format(uid=uid), []
        lo = at - dt.timedelta(days=R.BULK_DAYS)
        while True:
            e = self._fetch(chk, url)
            if e.status != 200:
                raise RuntimeError(f"{chk.name}: publisher {uid} crate list returned HTTP {e.status}")
            body = e.json()
            page = body.get("crates") or []
            out += page
            nxt = (body.get("meta") or {}).get("next_page")
            if len(page) < 100 or not nxt or min(R.parse_time(c["created_at"]) for c in page) < lo:
                return out
            if f"user_id={uid}" not in nxt:
                raise RuntimeError(f"{chk.name}: next page {nxt!r} does not keep user_id={uid}")
            url = API + nxt
