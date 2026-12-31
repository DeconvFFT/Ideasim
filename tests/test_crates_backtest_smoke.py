"""The real-network smoke may touch only the pilot's own page times and crates already in seen_crates.txt, and never
shows a download count. These tests run it on fakes."""
import json

import pytest

from crates_fakes import FakeClock, detail, gh_item, gh_response, listed, readme_html, version
from crates_backtest import smoke
from crates_backtest.client import Client
from crates_backtest.github import GitHubSearch

SEEN_NAME = "agentchan"          # in seen_crates.txt; every record below is made up
PILOT_T = "2026-09-26T23:29:35Z"


class World:
    def __init__(self, page_names):
        self.calls, self.page_names = [], page_names

    def __call__(self, url, headers):
        self.calls.append(url)
        if "seek=" in url:
            crates = [listed(n, "2026-09-26T23:00:00Z", downloads=123,
                             repo=f"https://github.com/someone/{n}") for n in self.page_names]
            return 200, json.dumps({"crates": crates, "meta": {"next_page": None}}).encode()
        if url.endswith("/crates/" + SEEN_NAME):
            v = version(crate=SEEN_NAME, created="2026-09-26T21:00:00Z", repo=f"https://github.com/someone/{SEEN_NAME}")
            return 200, json.dumps(detail(SEEN_NAME, [v])).encode()
        if "static.crates.io" in url:
            return 200, readme_html().encode()
        return 404, b""


def runner(argv):
    return 0, gh_response([gh_item(f"someone/{SEEN_NAME}")]), b""


def make(tmp_path, page_names):
    clock = FakeClock()
    w = World(page_names)
    return Client(tmp_path, transport=w, clock=clock), GitHubSearch(tmp_path, runner=runner, clock=clock), w


def test_the_pilot_page_times_are_the_seven_in_its_request_log():
    assert len(smoke.PILOT_PAGE_TIMES) == 7 and PILOT_T in smoke.PILOT_PAGE_TIMES


def test_a_page_time_the_pilot_did_not_read_is_refused_before_any_request(tmp_path):
    client, gh, w = make(tmp_path, [SEEN_NAME])
    for t in ("2026-10-02T00:00:00Z", "2026-09-26T23:29:36Z"):
        with pytest.raises(smoke.SmokeError, match="pilot"):
            smoke.run(client, gh, t, SEEN_NAME)
    assert w.calls == []


def test_a_crate_outside_the_seen_list_is_refused_before_any_request(tmp_path):
    client, gh, w = make(tmp_path, ["not-a-seen-crate"])
    with pytest.raises(smoke.SmokeError, match="seen"):
        smoke.run(client, gh, PILOT_T, "not-a-seen-crate")
    assert w.calls == []


def test_a_page_holding_an_unseen_crate_is_deleted_unread_and_stops_the_smoke(tmp_path):
    client, gh, w = make(tmp_path, [SEEN_NAME, "not-a-seen-crate"])
    with pytest.raises(smoke.SmokeError, match="not in seen_crates"):
        smoke.run(client, gh, PILOT_T, SEEN_NAME)
    assert len(w.calls) == 1 and not list((tmp_path / "raw").rglob("*.gz"))


def test_the_smoke_runs_the_rules_on_a_seen_crate_and_reports_no_downloads(tmp_path):
    client, gh, w = make(tmp_path, [SEEN_NAME])
    rep = smoke.run(client, gh, PILOT_T, SEEN_NAME)
    assert rep["page"]["crates"] == 1 and rep["page"]["all_seen"]
    assert rep["rules"]["I1"]["why"] == "seen during design"
    assert all(rep["rules"][r]["ok"] for r in ("I2", "I3", "I4", "I4b", "I5", "I5b", "I6"))
    assert "I8" not in rep["rules"] and "downloads" not in json.dumps(rep)
    assert w.calls[0].startswith("https://crates.io/api/v1/crates?sort=new&per_page=10&seek=")
