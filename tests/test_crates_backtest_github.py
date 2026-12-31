"""GitHub search for I6 through `gh api`: batches of at most 8 repositories, at most 30 calls a minute, answers kept
and re-used per repository so a resumed build asks nothing twice. Fake `gh` runner."""
import json

import pytest

from crates_fakes import FakeClock, gh_item, gh_response
from crates_backtest import github as G


class Runner:
    """Answers `gh api -X GET search/repositories -f q=...` from a table of known repositories."""

    def __init__(self, clock, known=(), incomplete_once=(), fail=None):
        self.clock, self.calls = clock, []
        self.known = {k.lower(): gh_item(k) for k in known}
        self.incomplete_once = {k.lower() for k in incomplete_once}
        self.fail = list(fail or [])

    def __call__(self, argv):
        self.calls.append((self.clock.monotonic(), list(argv)))
        if self.fail:
            return self.fail.pop(0)
        q = argv[-1].removeprefix("q=")
        repos = [t.removeprefix("repo:").lower() for t in q.split() if t.startswith("repo:")]
        hide = {r for r in repos if r in self.incomplete_once and len(repos) > 1}
        items = [self.known[r] for r in repos if r in self.known and r not in hide]
        return 0, gh_response(items, incomplete=bool(hide)), b""


def make(tmp_path, **kw):
    clock = FakeClock()
    r = Runner(clock, **kw)
    return G.GitHubSearch(tmp_path, runner=r, clock=clock), r, clock


REPOS = [("alice", f"r{i}") for i in range(9)]


def test_nine_repositories_take_two_calls_in_the_frames_query_form(tmp_path):
    gh, r, _ = make(tmp_path, known=[f"alice/r{i}" for i in range(9)])
    out = gh.lookup(REPOS)
    assert len(r.calls) == 2
    argv = r.calls[0][1]
    assert argv[:6] == ["gh", "api", "-X", "GET", "search/repositories", "-f"]
    assert argv[6] == "q=" + " ".join(f"repo:alice/r{i}" for i in range(8)) + " fork:true"
    assert r.calls[1][1][6] == "q=repo:alice/r8 fork:true"
    assert all(out[("alice", f"r{i}")]["full_name"] == f"alice/r{i}" for i in range(9))


def test_calls_are_at_least_two_seconds_apart(tmp_path):
    gh, r, _ = make(tmp_path)
    gh.lookup([("a", f"r{i}") for i in range(24)])
    starts = [c[0] for c in r.calls]
    assert len(starts) == 3 and all(b - a >= 2.0 for a, b in zip(starts, starts[1:]))


def test_names_match_without_case_and_a_missing_repository_is_none(tmp_path):
    gh, _, _ = make(tmp_path, known=["Alice/Widget"])
    out = gh.lookup([("alice", "widget"), ("bob", "gone")])
    assert out[("alice", "widget")]["full_name"] == "Alice/Widget"
    assert out[("bob", "gone")] is None


def test_a_new_search_on_the_same_folder_answers_known_repositories_from_the_store(tmp_path):
    gh, r, _ = make(tmp_path, known=["alice/r1"])
    gh.lookup(REPOS[:3])
    gh2, r2, _ = make(tmp_path, known=["alice/r1"])
    out = gh2.lookup([REPOS[1], REPOS[0]])            # another batch shape: still no call
    assert r2.calls == [] and out[REPOS[1]]["full_name"] == "alice/r1" and out[REPOS[0]] is None
    assert gh2.lookup([REPOS[4]]) == {REPOS[4]: None} and len(r2.calls) == 1


def test_repositories_missing_from_an_incomplete_answer_are_asked_again_one_by_one(tmp_path):
    gh, r, _ = make(tmp_path, known=["alice/r0", "alice/r1"], incomplete_once=["alice/r1"])
    out = gh.lookup(REPOS[:2])
    assert out[REPOS[1]]["full_name"] == "alice/r1"
    assert r.calls[1][1][6] == "q=repo:alice/r1 fork:true"


def test_a_rate_limited_call_is_retried_and_other_failures_stop_the_build(tmp_path):
    gh, r, clock = make(tmp_path, known=["alice/r0"], fail=[(1, b"", b"API rate limit exceeded")])
    assert gh.lookup(REPOS[:1])[REPOS[0]]["full_name"] == "alice/r0"
    assert len(r.calls) == 2 and max(clock.sleeps) >= G.RATE_LIMIT_PAUSE_S
    gh2, _, _ = make(tmp_path / "b", fail=[(1, b"", b"HTTP 422: Validation Failed")])
    with pytest.raises(G.GitHubError, match="422"):
        gh2.lookup(REPOS[:1])
    assert not list((tmp_path / "b" / "raw").rglob("*.json"))


def test_each_call_is_logged_with_its_time_and_query(tmp_path):
    gh, _, _ = make(tmp_path)
    gh.lookup(REPOS[:2])
    rows = [json.loads(x) for x in (tmp_path / "requests.jsonl").read_text().splitlines()]
    assert len(rows) == 1 and rows[0]["via"] == "gh" and rows[0]["t"].endswith("Z")
    assert rows[0]["query"] == "repo:alice/r0 repo:alice/r1 fork:true" and len(rows[0]["sha256"]) == 64
