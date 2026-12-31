"""GitHub repository search for rule I6, through `gh api -X GET search/repositories -f q=...`.

A call asks about at most 8 repositories (query built by rules_v2.i6_query, with fork:true so forks are not hidden).
Calls are at least 2 seconds apart (30 a minute at most). Each answer is kept in the raw store under its query, and
the store is read back per repository: a repository answered by any earlier call, in any batch, is not asked again.
A repository missing from an answer marked incomplete is asked again on its own; if it is still missing it counts as
not found, which I6 keeps and flags `repo_unverified`.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

from . import frame
from .client import Pacer, RequestLog, SystemClock, utc_iso
from .rules_v2 import MAX_REPOS_PER_SEARCH, i6_query
from .store import RawStore

KEY_PREFIX = "gh:search/repositories?q="
RATE_LIMIT_PAUSE_S = 60.0
RETRIES = 3


class GitHubError(RuntimeError):
    pass


def gh_runner(argv):
    p = subprocess.run(argv, capture_output=True, timeout=120)
    return p.returncode, p.stdout, p.stderr


def _key(repo) -> str:
    return f"{repo[0]}/{repo[1]}".lower()


def _repos_in(query: str) -> list[str]:
    return [t.removeprefix("repo:").lower() for t in query.split() if t.startswith("repo:")]


class GitHubSearch:
    def __init__(self, out: Path, runner=None, clock=None, interval: float = frame.GH_INTERVAL_S):
        self.store = RawStore(out)
        self.log = RequestLog(out)
        self.runner = runner or gh_runner
        self.clock = clock or SystemClock()
        self.pacer = Pacer(self.clock, interval)
        self.calls = 0
        self.known: dict[str, dict | None] = {}
        for k in self.store.keys(KEY_PREFIX):
            self._learn(k.removeprefix(KEY_PREFIX), self.store.get(k).json())

    def _learn(self, query: str, answer: dict) -> list[str]:
        """Record what an answer settles; return the repositories it leaves open (incomplete and missing)."""
        found = {it["full_name"].lower(): it for it in answer.get("items", [])}
        open_ = []
        for r in _repos_in(query):
            if r in found:
                self.known[r] = found[r]
            elif not answer.get("incomplete_results") or len(_repos_in(query)) == 1:
                self.known.setdefault(r, None)
            else:
                open_.append(r)
        return open_

    def _call(self, query: str) -> dict:
        argv = ["gh", "api", "-X", "GET", "search/repositories", "-f", f"q={query}"]
        for attempt in range(1 + RETRIES):
            self.pacer.wait()
            when = utc_iso(self.clock.now())
            self.calls += 1
            code, out, err = self.runner(argv)
            self.log.write({"t": when, "via": "gh", "query": query, "status": code, "bytes": len(out),
                            "sha256": hashlib.sha256(out).hexdigest()})
            if code == 0:
                answer = json.loads(out)
                self.store.put(KEY_PREFIX + query, 200, out, when)
                return answer
            msg = (err or b"").decode("utf-8", "replace").strip()
            if "rate limit" not in msg.lower() or attempt == RETRIES:
                raise GitHubError(f"gh search failed ({code}): {msg[:300]}")
            self.clock.sleep(RATE_LIMIT_PAUSE_S)
        raise GitHubError("unreachable")

    def lookup(self, repos) -> dict:
        """{(owner, repo): search item or None} for every repository asked, calling only for unknown ones."""
        repos = list(dict.fromkeys(repos))
        todo, seen = [], set()
        for rp in repos:
            if _key(rp) not in self.known and _key(rp) not in seen:
                todo.append(rp)
                seen.add(_key(rp))
        for i in range(0, len(todo), MAX_REPOS_PER_SEARCH):
            q = i6_query(todo[i:i + MAX_REPOS_PER_SEARCH])
            for r in self._learn(q, self._call(q)):
                one = next(rp for rp in todo if _key(rp) == r)
                q1 = i6_query([one])
                self._learn(q1, self._call(q1))
        return {rp: self.known[_key(rp)] for rp in repos}

    def is_known(self, repo) -> bool:
        return _key(repo) in self.known
