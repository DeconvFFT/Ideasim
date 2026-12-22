"""One crate's check: fetch only what the next rule needs, apply rules_v2 in order, stop at the first failure.
Fake crates.io transport and fake `gh`; records are hand-made."""
import datetime as dt
import json

import pytest

from crates_fakes import FakeClock, detail, gh_item, gh_response, listed, readme_html, version
from crates_backtest import rules_v2 as R
from crates_backtest.checks import Checker
from crates_backtest.client import Client
from crates_backtest.github import GitHubSearch
from crates_backtest.listing import Pages

API = "https://crates.io/api/v1/crates/"
README = "https://static.crates.io/readmes/widget/widget-0.1.0.html"
USER = "https://crates.io/api/v1/crates?user_id=7&sort=new&per_page=100"


class World:
    def __init__(self, clock, replies):
        self.clock, self.replies, self.calls = clock, replies, []

    def __call__(self, url, headers):
        self.calls.append(url)
        return self.replies.get(url, (404, b"{}"))


class GhRunner:
    def __init__(self, items):
        self.items, self.calls = items, []

    def __call__(self, argv):
        self.calls.append(argv)
        q = argv[-1]
        hits = [it for it in self.items if f"repo:{it['full_name'].lower()}" in q.lower()]
        return 0, gh_response(hits), b""


def user_page(crates, next_page=None):
    return json.dumps({"crates": crates, "meta": {"total": len(crates), "next_page": next_page}}).encode()


def setup(tmp_path, v0=None, readme=None, user=None, gh=None, extra=None, seen=frozenset()):
    clock = FakeClock()
    v0 = v0 or version()
    replies = {API + "widget": (200, json.dumps(detail(versions=[v0])).encode()),
               README: readme if readme is not None else (200, readme_html().encode()),
               USER: user if user is not None else (200, user_page([listed("widget", v0["created_at"])]))}
    replies.update(extra or {})
    world = World(clock, replies)
    runner = GhRunner(gh if gh is not None else [gh_item("alice/widget")])
    client = Client(tmp_path, transport=world, clock=clock)
    search = GitHubSearch(tmp_path, runner=runner, clock=clock)
    pages = Pages()
    pages.add(1, [listed("widget", v0["created_at"], downloads=800, repo="https://github.com/alice/widget")])
    return Checker(client, search, seen), pages.crates["widget"], world, runner


def run(chk, item, winner=True, window=R.CORE_WINDOW):
    c = chk.pre(item, winner=winner, window=window)
    if c.awaiting_i6:
        chk.gh.lookup([c.repo])
        c = chk.finish(c)
    return c


def test_a_seen_crate_and_a_crate_that_is_not_its_owners_first_are_dropped_without_a_request(tmp_path):
    chk, item, world, _ = setup(tmp_path, seen=frozenset({"widget"}))
    c = chk.pre(item, winner=True, window=R.CORE_WINDOW)
    assert c.eligible is False and c.stopped_at == "I1" and world.calls == []
    chk2, item2, world2, _ = setup(tmp_path / "b")
    c2 = chk2.pre(item2, winner=False, window=R.CORE_WINDOW)
    assert c2.eligible is False and c2.stopped_at == "I7" and world2.calls == []


def test_a_failure_on_the_first_versions_record_stops_before_the_readme(tmp_path):
    chk, item, world, _ = setup(tmp_path, v0=version(license="GPL-3.0-only", loc=20))
    c = chk.pre(item, winner=True, window=R.CORE_WINDOW)
    assert c.eligible is False and world.calls == [API + "widget"]
    assert not c.rules["I2"]["ok"] and not c.rules["I5b"]["ok"] and c.rules["I1"]["ok"]
    assert c.stopped_at == "I2"


def test_a_crate_that_passes_the_record_and_readme_rules_waits_for_the_github_search(tmp_path):
    chk, item, world, runner = setup(tmp_path)
    c = chk.pre(item, winner=True, window=R.CORE_WINDOW)
    assert c.awaiting_i6 and c.eligible is None and c.repo == ("alice", "widget")
    assert world.calls == [API + "widget", README] and runner.calls == []
    assert [k for k in c.rules] == ["I1", "I7", "I2", "I3", "I5b", "I4", "I4b", "I5"]


def test_a_full_pass_reads_the_publishers_crates_for_i8_and_is_eligible(tmp_path):
    chk, item, world, runner = setup(tmp_path, v0=version(bins=["widget"]))
    c = run(chk, item)
    assert c.eligible is True and c.kind == R.KIND_TOOL
    assert world.calls[-1] == USER and len(runner.calls) == 1
    assert c.rules["I8"]["count"] == 0 and c.rules["I6"]["repo_created_at"] == "2026-09-01T00:00:00Z"


def test_a_fork_or_an_old_repository_fails_i6_without_the_i8_request(tmp_path):
    chk, item, world, _ = setup(tmp_path, gh=[gh_item("alice/widget", fork=True)])
    c = run(chk, item)
    assert c.eligible is False and c.stopped_at == "I6" and USER not in world.calls


def test_a_repository_search_cannot_find_is_kept_and_flagged(tmp_path):
    chk, item, _, _ = setup(tmp_path, gh=[])
    c = run(chk, item)
    assert c.eligible is True and "repo_unverified" in c.flags


def test_a_missing_readme_file_fails_i4(tmp_path):
    chk, item, _, _ = setup(tmp_path, readme=(404, b""))
    c = chk.pre(item, winner=True, window=R.CORE_WINDOW)
    assert c.eligible is False and c.stopped_at == "I4" and c.rules["I4"]["status"] == 404


def test_i8_reads_further_pages_of_the_publishers_crates_only_while_they_reach_back_30_days(tmp_path):
    L = dt.datetime(2026, 9, 20, 10, tzinfo=dt.timezone.utc)
    newer = [listed(f"n{i}", (L + dt.timedelta(hours=1 + i)).isoformat()) for i in range(100)]
    older = [listed(f"o{i}", (L - dt.timedelta(days=1, hours=i)).isoformat()) for i in range(12)]
    nxt = "?user_id=7&sort=new&per_page=100&seek=abc"
    extra = {"https://crates.io/api/v1/crates" + nxt: (200, user_page(older))}
    chk, item, world, _ = setup(tmp_path, v0=version(created=L.isoformat()), user=(200, user_page(newer, nxt)),
                                extra=extra)
    c = run(chk, item)
    assert c.rules["I8"] == {"ok": False, "why": "bulk publisher", "count": 12}
    assert world.calls[-2:] == [USER, "https://crates.io/api/v1/crates" + nxt]


def test_i8_refuses_a_next_page_that_drops_the_publisher(tmp_path):
    L = dt.datetime(2026, 9, 20, 10, tzinfo=dt.timezone.utc)
    newer = [listed(f"n{i}", (L + dt.timedelta(hours=1 + i)).isoformat()) for i in range(100)]
    chk, item, _, _ = setup(tmp_path, v0=version(created=L.isoformat()),
                            user=(200, user_page(newer, "?sort=new&per_page=100&seek=abc")))
    with pytest.raises(RuntimeError, match="user_id"):
        run(chk, item)


def test_the_row_keeps_rules_and_sources_but_no_download_counts(tmp_path):
    chk, item, _, _ = setup(tmp_path)
    row = run(chk, item).row()
    text = json.dumps(row)
    assert "downloads" not in text
    assert row["name"] == "widget" and row["eligible"] is True and row["first_version"]["num"] == "0.1.0"
    assert {s["url"] for s in row["sources"]} == {API + "widget", README, USER}
    assert all(len(s["sha256"]) == 64 and s["retrieved_at"].endswith("Z") for s in row["sources"])


@pytest.mark.parametrize("v0, readme, gh", [
    (version(), (200, readme_html().encode()), [gh_item("alice/widget")]),
    (version(license="MPL-2.0"), (200, readme_html().encode()), [gh_item("alice/widget")]),
    (version(), (200, readme_html("short").encode()), [gh_item("alice/widget")]),
    (version(desc="a fork of gadget"), (200, readme_html().encode()), [gh_item("alice/widget")]),
    (version(), (200, readme_html().encode()), [gh_item("alice/widget", created="2026-01-01T00:00:00Z")]),
    (version(), (200, readme_html().encode()), []),
])
def test_the_staged_check_agrees_with_evaluate_on_the_same_records(tmp_path, v0, readme, gh):
    chk, item, _, _ = setup(tmp_path, v0=v0, readme=readme, gh=gh)
    c = run(chk, item)
    rec = {"name": "widget", "detail": detail(versions=[v0]), "readme_status": readme[0],
           "readme_html": readme[1].decode(), "github": gh[0] if gh else None,
           "user_crates": [listed("widget", v0["created_at"])], "i7_winner": True}
    assert c.eligible == R.evaluate(rec, seen=frozenset())["eligible"]
