"""Case-control selection (frame sections 1 and 4) on a made-up crates.io.

The pipeline settles GitHub searches lazily to save calls. Each scenario is compared with a naive reference written
here, which reads the frame literally: after every page it applies rules_v2.evaluate to every Stage A crate."""
import datetime as dt
import hashlib
import json
import random
import re

import pytest

from crates_fakes import FakeClock, FakeCratesWorld
from crates_backtest import frame, selection
from crates_backtest import rules_v2 as R
from crates_backtest.client import Client
from crates_backtest.github import GitHubSearch

SEEN = frozenset({"k00003", "k00010"})
KINDS = (R.KIND_LIB, R.KIND_TOOL)


def bounds(w):
    lo = dt.datetime.combine(w[0], dt.time(), dt.timezone.utc)
    return lo.timestamp(), (lo + dt.timedelta(days=(w[1] - w[0]).days + 1)).timestamp()


def sha_order(names):
    return sorted(names, key=lambda n: hashlib.sha256(("20261216:" + n).encode()).hexdigest())


def reference(world, target, core_pages, extend_below, extension_pages, ratio=(6, 5), min_dl=500):
    rng = random.Random(20261216)
    listed, memo = {}, {}

    def ev(name, winner, window):
        key = (name, winner, window)
        if key not in memo:
            c = world.crates[name]
            st, html = world.readme(c)
            r = R.repo_of(c["repo"])
            rec = {"name": name, "detail": world.detail(c), "readme_status": st, "readme_html": html,
                   "github": world.gh.get(f"{r[0]}/{r[1]}".lower()) if r else None,
                   "user_crates": world.user_crates(c["uid"]), "i7_winner": winner}
            memo[key] = R.evaluate(rec, SEEN, window)
        return memo[key]

    def cases(pref, winners, window):
        out = {k: [] for k in KINDS}
        for x in pref:
            if x["downloads"] >= min_dl:
                e = ev(x["name"], x["name"] in winners, window)
                if e["eligible"] and world.truth[x["name"]] == 1:
                    out[e["kind"]].append(x["name"])
        return out

    k, ext, window = 0, False, R.CORE_WINDOW
    while True:
        k += 1
        T = rng.uniform(*bounds(R.CORE_WINDOW if k <= core_pages else R.EXTENDED_WINDOW))
        for x in [world.listed(c) for c in world.by_time if c["t"] * 1e6 <= round(T * 1e6)][:world.page_size]:
            listed.setdefault(R.canon(x["name"]), x)
        pref = [x for x in listed.values() if R.prefilter(x)]
        winners = R.i7_winners(pref)
        n = sum(map(len, cases(pref, winners, window).values()))
        if n >= target:
            reason = "target reached"
            break
        if not ext and k == core_pages:
            if n >= extend_below:
                reason = "core page cap"
                break
            ext, window = True, R.EXTENDED_WINDOW
            if sum(map(len, cases(pref, winners, window).values())) >= target:
                reason = "target reached"
                break
        elif ext and k == core_pages + extension_pages:
            reason = "extension page cap"
            break
    got = cases(pref, winners, window)
    controls, checked = {kk: [] for kk in KINDS}, 0
    for name in sha_order([x["name"] for x in pref]):
        if all(len(controls[kk]) * ratio[1] >= len(got[kk]) * ratio[0] for kk in KINDS):
            break
        checked += 1
        e = ev(name, name in winners, window)
        kk = e["kind"]
        if e["eligible"] and world.truth[name] == 0 and len(controls[kk]) * ratio[1] < len(got[kk]) * ratio[0]:
            controls[kk].append(name)
    return {"pages": k, "reason": reason, "cases": {kk: sha_order(v) for kk, v in got.items()}, "controls": controls,
            "checked": checked}


class Labeler:
    def __init__(self, world):
        self.world, self.calls = world, []

    def __call__(self, chk):
        self.calls.append(chk)
        return {"y": self.world.truth[chk.name], "S": 0}


def run(tmp_path, world, **params):
    clock = FakeClock()
    client = Client(tmp_path, transport=world, clock=clock)
    gh = GitHubSearch(tmp_path, runner=world.gh_runner, clock=clock)
    lab = Labeler(world)
    out = selection.run(tmp_path, client, gh, lab, seen=SEEN, **params)
    return out, client, gh, lab


SCENARIOS = {
    "target": dict(target=6, core_pages=40, extend_below=3, extension_pages=10),
    "core cap": dict(target=200, core_pages=6, extend_below=1, extension_pages=10),
    "extension": dict(target=12, core_pages=3, extend_below=10, extension_pages=30),
    "extension cap": dict(target=400, core_pages=3, extend_below=300, extension_pages=4),
}


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_the_lazy_pipeline_makes_the_same_selection_as_a_literal_reading_of_the_frame(tmp_path, name):
    world = FakeCratesWorld()
    p = SCENARIOS[name]
    ref = reference(world, **p)
    out, *_ = run(tmp_path, world, **p)
    assert (out["pages_processed"], out["stop_reason"]) == (ref["pages"], ref["reason"])
    assert out["cases"] == ref["cases"] and out["controls"] == ref["controls"]
    assert out["stage_b"]["checked"] == ref["checked"]
    expect_reason = {"target": "target reached", "core cap": "core page cap", "extension": "target reached",
                     "extension cap": "extension page cap"}[name]
    assert out["stop_reason"] == expect_reason and out["extended"] == (name.startswith("extension"))
    assert sum(map(len, out["cases"].values())) > 0


def test_the_frames_numbers_are_the_defaults():
    assert (frame.TARGET_CASES, frame.CORE_PAGES, frame.EXTEND_BELOW, frame.STAGE_A_MIN_DOWNLOADS) == (90, 120, 60, 500)
    assert frame.CONTROL_RATIO == (6, 5) and frame.STAGE_B_SALT == "20261216:"
    d = selection.run.__kwdefaults__
    assert (d["target"], d["core_pages"], d["extend_below"], d["extension_pages"], d["ratio"], d["min_downloads"],
            d["seed"]) == (90, 120, 60, frame.EXTENSION_PAGES, (6, 5), 500, 20261216)


def test_stage_a_reads_records_only_for_crates_with_500_downloads_and_labels_only_eligible_crates(tmp_path):
    world = FakeCratesWorld()
    out, client, gh, lab = run(tmp_path, world, **SCENARIOS["target"])
    last = json.loads((tmp_path / "runs.jsonl").read_text().splitlines()[-1])
    stage_a_urls = world.calls[:last["stage_a_crates_io_calls"]]
    assert last["crates_io_calls"] == len(world.calls) > last["stage_a_crates_io_calls"]
    details = [u.rsplit("/", 1)[1] for u in stage_a_urls if "/api/v1/crates/" in u]
    assert details and all(world.crates[n]["downloads"] >= 500 for n in details)
    assert all(c.eligible is True for c in lab.calls)
    assert len({c.name for c in lab.calls}) == len(lab.calls)


def test_stage_b_walks_every_prefiltered_crate_in_sha256_order_and_stops_at_the_quota(tmp_path):
    world = FakeCratesWorld()
    out, *_ = run(tmp_path, world, **SCENARIOS["target"])
    pref = [json.loads(x) for x in (tmp_path / "prefiltered.jsonl").read_text().splitlines()]
    assert [r["name"] for r in pref] == sha_order([r["name"] for r in pref])
    assert [r["stage_b_rank"] for r in pref] == list(range(len(pref)))
    rows = {r["name"]: r for r in map(json.loads, (tmp_path / "candidates.jsonl").read_text().splitlines())}
    in_b = [r for r in pref if r["stage_b_rank"] < out["stage_b"]["checked"]]
    assert all(rows[r["name"]]["in_stage_b"] for r in in_b)
    for k in KINDS:
        assert len(out["controls"][k]) == -(-len(out["cases"][k]) * 6 // 5)
    assert out["stage_b"]["complete"]


def test_github_search_is_batched_eight_repositories_a_call(tmp_path):
    world = FakeCratesWorld()
    out, client, gh, lab = run(tmp_path, world, **SCENARIOS["extension"])
    sizes = [q.count("repo:") for q in world.gh_calls]
    assert max(sizes) <= 8 and sum(sizes) == len(set(" ".join(world.gh_calls).split()) - {"fork:true"})
    assert len(world.gh_calls) < sum(sizes) / 2


def test_a_rerun_on_the_same_folder_makes_no_request_and_writes_the_same_files(tmp_path):
    world = FakeCratesWorld()
    run(tmp_path, world, **SCENARIOS["extension"])
    files = {f: (tmp_path / f).read_text() for f in selection.OUTPUTS}
    n_calls, n_gh = len(world.calls), len(world.gh_calls)
    out2, client2, gh2, lab2 = run(tmp_path, world, **SCENARIOS["extension"])
    assert len(world.calls) == n_calls and len(world.gh_calls) == n_gh
    assert client2.network_calls == 0 and gh2.calls == 0
    assert {f: (tmp_path / f).read_text() for f in selection.OUTPUTS} == files


def test_a_stopped_build_resumes_without_asking_anything_twice(tmp_path):
    clean = FakeCratesWorld()
    run(tmp_path / "clean", clean, **SCENARIOS["extension"])

    class Dies(FakeCratesWorld):
        budget = len(clean.calls) // 2

        def __call__(self, url, headers):
            if self.budget == 0:
                raise KeyboardInterrupt("stopped")
            self.budget -= 1
            return super().__call__(url, headers)

    world = Dies()
    with pytest.raises(KeyboardInterrupt):
        run(tmp_path / "b", world, **SCENARIOS["extension"])
    first = list(world.calls)
    world.budget = 10 ** 9
    run(tmp_path / "b", world, **SCENARIOS["extension"])
    assert sorted(world.calls) == sorted(clean.calls) and len(world.calls) == len(clean.calls)
    assert len(set(first)) == len(first)
    def no_times(text):  # retrieval times depend on when each request ran; everything else must match
        return re.sub(r'"retrieved_at": "[^"]*"', '"retrieved_at": ""', text)

    for f in selection.OUTPUTS:
        assert no_times((tmp_path / "b" / f).read_text()) == no_times((tmp_path / "clean" / f).read_text())


def test_outputs_keep_labels_apart_from_candidates_and_record_the_frozen_hashes(tmp_path):
    world = FakeCratesWorld()
    out, *_ = run(tmp_path, world, **SCENARIOS["target"])
    cands = (tmp_path / "candidates.jsonl").read_text()
    assert '"downloads"' not in cands and '"y"' not in cands and '"label"' not in cands
    labels = [json.loads(x) for x in (tmp_path / "labels.jsonl").read_text().splitlines()]
    assert labels and all(set(r) == {"name", "label"} for r in labels)
    sel = json.loads((tmp_path / "selection.json").read_text())
    assert sel == out
    assert sel["rules_v2_sha256"] == hashlib.sha256(R.RULES_PATH.read_bytes()).hexdigest()
    assert sel["seen_sha256"] == R.SEEN_SHA256 and sel["seed"] == 20261216
    pages = [json.loads(x) for x in (tmp_path / "pages.jsonl").read_text().splitlines()]
    assert [p["draw"] for p in pages] == list(range(1, out["pages_processed"] + 1))
    assert all(p["url"].startswith("https://crates.io/api/v1/crates?sort=new&per_page=100&seek=") for p in pages)


def test_a_wrong_rules_hash_is_refused_before_any_request(tmp_path):
    world = FakeCratesWorld()
    with pytest.raises(selection.SelectionError, match="rules_v2"):
        run(tmp_path, world, expect_rules_sha256="0" * 64, **SCENARIOS["target"])
    assert world.calls == []


def test_a_label_that_is_not_0_or_1_stops_the_build(tmp_path):
    world = FakeCratesWorld()
    clock = FakeClock()
    client = Client(tmp_path, transport=world, clock=clock)
    gh = GitHubSearch(tmp_path, runner=world.gh_runner, clock=clock)
    with pytest.raises(selection.SelectionError, match="label"):
        selection.run(tmp_path, client, gh, lambda c: {"y": 0.7}, seen=SEEN, **SCENARIOS["target"])


class FixedDraws:
    """Page times chosen by the test; the seeded draws themselves are tested in test_crates_backtest_listing."""

    def __init__(self, times):
        self.times = times

    def get(self, i):
        from crates_backtest.listing import Draw
        return Draw(i, "core", self.times[i - 1])


def test_a_case_that_a_later_page_displaces_stops_counting_toward_the_target(tmp_path):
    def t(day, hour=12):
        return dt.datetime(2026, 10, day, hour, tzinfo=dt.timezone.utc).timestamp()

    world = FakeCratesWorld(n=0, bulk_owner_crates=0, page_size=1)
    world.put("alpha", t(10), "alice", downloads=900, y=1)    # page 1: a case
    world.put("beta", t(5), "alice", downloads=10, y=0)       # page 2: alice's earlier crate takes alpha's place
    world.put("gamma", t(8), "carol", downloads=900, y=1)     # page 3
    world.put("delta", t(12), "dave", downloads=900, y=1)     # page 4: the second case that counts
    draws = FixedDraws([t(10) + 60, t(5) + 60, t(8) + 60, t(12) + 60] + [t(1)] * 6)
    clock = FakeClock()
    client = Client(tmp_path, transport=world, clock=clock)
    gh = GitHubSearch(tmp_path, runner=world.gh_runner, clock=clock)
    out = selection.run(tmp_path, client, gh, Labeler(world), seen=SEEN, target=2, core_pages=10, extend_below=1,
                        extension_pages=1, draws=draws)
    assert out["pages_processed"] == 4 and out["stop_reason"] == "target reached"
    assert out["cases"][R.KIND_LIB] == sha_order(["gamma", "delta"])
    rows = {r["name"]: r for r in map(json.loads, (tmp_path / "candidates.jsonl").read_text().splitlines())}
    assert rows["alpha"]["stopped_at"] == "I7" and rows["alpha"]["stage_a"]
    assert out["controls"][R.KIND_LIB] == ["beta"] and not out["stage_b"]["complete"]
