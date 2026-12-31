"""The build driver (scripts/crates_backtest/build.py): every stage in order on a made-up crates.io, then the harness.

Stages: select (Stage A, Stage B and the labels), labels (fills raw counts that waited), blind (the blind read of
frame section 7.6), briefs (the probe set), final (probe drops, final draw, licences, items.jsonl) and recompute
(the archive-only check of section 5). No real network: FakeCratesWorldFull answers every request."""
import datetime as dt
import hashlib
import json
import subprocess
import sys

import pytest

from crates_fakes import ROOT, FakeClock, FakeCratesWorldFull
from crates_backtest import build, label, selection
from crates_backtest import rules_v2 as R
from crates_backtest.client import Client
from crates_backtest.github import GitHubSearch
from ideasim import backtest as bt
from ideasim import cli

SEEN = frozenset({"k00003", "k00010"})
PARAMS = dict(target=6, core_pages=40, extend_below=3, extension_pages=10)
RULES_SHA = hashlib.sha256(R.RULES_PATH.read_bytes()).hexdigest()
KINDS = (R.KIND_LIB, R.KIND_TOOL)
SMALL = 2  # the made-up world draws a few cases, not the 75 per class of the owner's answer 3


def when(iso):
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()


class Build:
    """One build folder with one fake world; each stage call builds a fresh client, as a new run of the CLI would."""

    def __init__(self, tmp_path, start="2026-12-16T12:00:00Z", world=None):
        self.out, self.clock = tmp_path / "build", FakeClock(when(start))
        self.world = world or FakeCratesWorldFull(self.clock)
        self.world.clock = self.clock

    def client(self):
        return Client(self.out, transport=self.world, clock=self.clock)

    def gh(self):
        return GitHubSearch(self.out, runner=self.world.gh_runner, clock=self.clock)

    def select(self, **kw):
        return build.stage_select(self.out, self.client(), self.gh(), expect_rules_sha256=RULES_SHA, seen=SEEN,
                                  **{**PARAMS, **kw})

    def jsonl(self, rel):
        return [json.loads(x) for x in (self.out / rel).read_text().splitlines()]

    def probe_rows(self, drop=()):
        rows = [{"id": i["id"], "outcome": i["outcome"], "dropped": i["id"] in drop, "reason": "test",
                 "answers": {}} for i in self.jsonl("probe/items.jsonl")]
        path = self.out.parent / "leakage.jsonl"
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))
        return path

    def blind_read(self):
        """The person's blind read, recorded as the frame asks before labels are joined."""
        build.stage_blind(self.out, self.client())
        path = self.out / "blind" / "read.json"
        form = json.loads(path.read_text())
        path.write_text(json.dumps([{**f, "real_offer": True, "note": "reads as a tool"} for f in form]))

    def spdx(self):
        d = self.out.parent / "spdx"
        d.mkdir(exist_ok=True)
        (d / "MIT.txt").write_text("MIT standard text (stand-in)\n")
        return d


class FixedDraws:
    def __init__(self, times):
        self.times = times

    def get(self, i):
        from crates_backtest.listing import Draw
        return Draw(i, "core", self.times[i - 1])


def full(tmp_path, drop_first_case=True):
    b = Build(tmp_path)
    sel = b.select()
    b.clock.t = when("2026-12-18T12:00:00Z")  # two days on: every raw count that waited can be read
    build.stage_labels(b.out, b.client())
    b.blind_read()
    build.stage_briefs(b.out, b.client(), split_seed=7)
    first_case = sorted(sel["cases"][R.KIND_LIB], key=selection.stage_b_key)[0]
    leak = b.probe_rows(drop={f"crates-{first_case}"} if drop_first_case else set())
    fin = build.stage_final(b.out, b.client(), leakage=leak, spdx_dir=b.spdx(), min_per_class=SMALL)
    return b, sel, fin, first_case


def test_a_whole_build_writes_items_the_harness_loads_freezes_and_verifies_with_a_licences_folder(tmp_path):
    b, sel, fin, dropped = full(tmp_path)
    set_dir = b.out / "set"
    items = bt.load_items(set_dir / "items.jsonl")
    by_class = {(json.loads(i.provenance)["kind"], i.outcome) for i in items}
    assert {k for k, _ in by_class} <= set(KINDS)
    for k in KINDS:  # equal cases and controls within each kind (owner's answer 3)
        n1 = sum(1 for i in items if i.outcome == 1 and i.category == k)
        assert n1 == sum(1 for i in items if i.outcome == 0 and i.category == k)
    assert f"crates-{dropped}" not in {i.id for i in items}
    assert fin["dropped_by_probe"] == [f"crates-{dropped}"]
    for i in items:
        name = i.id.removeprefix("crates-")
        lic = set_dir / "licences" / f"crates-{name}.txt"
        assert lic.is_file() and i.licence.endswith(f"licence text in licences/crates-{name}.txt")
        assert json.loads(i.provenance)["licence"]["text_sha256"] == hashlib.sha256(lic.read_bytes()).hexdigest()
        assert i.outcome_definition == label.OUTCOME_DEFINITION and not i.synthetic
    fingerprint = bt.freeze(set_dir, seed=7)
    fs = bt.load_frozen(set_dir)
    assert fs.fingerprint == fingerprint and (set_dir / "licences").is_dir()
    assert cli.main(["backtest", "verify", str(set_dir)]) == 0
    manifest = (set_dir / bt.MANIFEST_NAME).read_text()
    assert "licences" not in manifest  # the manifest does not cover the licence files ...
    assert build.items_mod.licence_problems(set_dir) == []  # ... the items' provenance does
    first = sorted((set_dir / "licences").iterdir())[0]
    first.write_text(first.read_text() + "edited\n")
    assert build.items_mod.licence_problems(set_dir) == [f"licences/{first.name} changed since the build"]


def test_items_carry_the_sources_and_provenance_of_frame_section_6(tmp_path):
    b, sel, fin, _ = full(tmp_path, drop_first_case=False)
    items = bt.load_items(b.out / "set" / "items.jsonl")
    labels = {r["name"]: r["label"] for r in b.jsonl("labels_complete.jsonl")}
    cands = {r["name"]: r for r in b.jsonl("candidates.jsonl")}
    pages = {p["draw"]: p for p in b.jsonl("pages.jsonl")}
    for i in items:
        name = i.id.removeprefix("crates-")
        p, lab, c = json.loads(i.provenance), labels[name], cands[name]
        assert (i.title, i.category, i.outcome, i.outcome_value) == (name, c["kind"], lab["y"], lab["S"])
        assert i.outcome_date == lab["outcome_date"]
        assert i.brief.startswith(f"---\ntitle: {name}\ncategory: {c['kind']}\n---\n\n## Arm: main\n\n**{name} 0.1.0**")
        urls = [u for u, _ in i.sources]
        num = c["first_version"]["num"]
        assert urls[:2] == [f"https://crates.io/crates/{name}/{num}",
                            f"https://static.crates.io/readmes/{name}/{name}-{num}.html"]
        assert f"https://crates.io/api/v1/crates/{name}/downloads" in urls
        assert urls[-1] == c["first_version"]["repository"]
        assert p["stage"] == ("A" if c["stage_a"] else "B") and p["stage_b_rank"] == c["stage_b_rank"]
        assert (p["seed"], p["page"], p["page_time"]) == (20261216, c["page"], pages[c["page"]]["T"])
        assert p["rules_v2_sha256"] == RULES_SHA
        assert p["brief_sha256"] == hashlib.sha256((ROOT / "scripts/crates_backtest/brief.py").read_bytes()).hexdigest()
        assert p["scrub_log"] == [] and p["i8_count"] == c["rules"]["I8"]["count"]
        assert p["i6"] == c["rules"]["I6"] and p["kind"] == c["kind"]
        w = fin["weights"][c["kind"]]["w_case" if i.outcome else "w_control"]
        assert p["weight"] == (None if w is None else pytest.approx(w))
        assert set(p["features"]) == {"readme_prose_chars", "first_version", "publisher_crates_before_launch",
                                      "github_owner_type"}
        assert p["features"]["readme_prose_chars"] == c["rules"]["I4"]["prose_chars"]
        assert p["features"]["publisher_crates_before_launch"] >= 0
        assert {"S", "raw", "sensitivity", "spike_flag", "self_use_flag", "user_owned", "readme_3000"} <= \
            set(p["secondary"])
        assert p["secondary"]["self_use_flag"] is (True if i.outcome else None)  # the fake has no dependents
        retrieved = {r["url"] for r in p["retrievals"]}
        assert f"https://crates.io/api/v1/crates/{name}" in retrieved
        assert all(len(r["sha256"]) == 64 and r["retrieved_at"] for r in p["retrievals"])


def test_a_raw_count_in_the_gap_does_not_stop_selection_and_the_labels_stage_lists_every_wait(tmp_path):
    clock = FakeClock(when("2026-12-16T12:00:00Z"))
    world = FakeCratesWorldFull(clock, n=0, bulk_owner_crates=0, page_size=10)
    for i, name in enumerate(["early", "early2", "later"]):
        day = 17 if name != "later" else 30
        world.put(name, when(f"2026-09-{day}T0{i + 1}:00:00Z"), f"own{i}", downloads=900, y=1)
    b = Build(tmp_path, world=world)
    sel = b.select(target=3, core_pages=1, extend_below=1, extension_pages=1,
                   draws=FixedDraws([when("2026-10-10T00:00:00Z")]))
    assert sorted(sum(sel["cases"].values(), [])) == ["early", "early2", "later"]
    labs = {r["name"]: r["label"] for r in b.jsonl("labels.jsonl")}
    assert labs["early"]["raw"] is None and labs["later"]["raw"] is not None  # 09-17 is X - 90 on 12-16
    with pytest.raises(label.LabelWait) as e:
        build.stage_labels(b.out, b.client())
    assert [(w.name, w.part, w.dates, w.until) for w in e.value.waits] == [
        ("early", "raw", ("2026-09-17",), "2026-12-17T23:45:00Z"),
        ("early2", "raw", ("2026-09-17",), "2026-12-17T23:45:00Z")]
    assert not (b.out / "labels_complete.jsonl").exists()
    assert build.main(["labels", "--out", str(b.out)], client=b.client()) == build.EXIT_WAIT
    b.clock.t = when("2026-12-18T00:00:00Z")
    done = build.stage_labels(b.out, b.client())
    assert done["complete"] == 3 and all(r["label"]["raw"] for r in b.jsonl("labels_complete.jsonl"))


def test_selection_after_the_safe_days_goes_on_with_a_proven_y_and_the_labels_stage_fills_s(tmp_path):
    # Build day 2026-12-21: 09-21 and 09-22 are in neither source, and S of a crate launched on 09-17 needs both.
    clock = FakeClock(when("2026-12-21T12:00:00Z"))
    world = FakeCratesWorldFull(clock, n=0, bulk_owner_crates=0, page_size=10)
    world.put("early", when("2026-09-17T01:00:00Z"), "own0", downloads=900, y=1)
    world.put("quiet", when("2026-09-17T02:00:00Z"), "own1", downloads=10, y=0)
    world.put("later", when("2026-09-30T03:00:00Z"), "own2", downloads=900, y=1)
    b = Build(tmp_path, start="2026-12-21T12:00:00Z", world=world)
    sel = b.select(target=2, core_pages=1, extend_below=1, extension_pages=1,
                   draws=FixedDraws([when("2026-10-10T00:00:00Z")]))
    assert sorted(sel["cases"][R.KIND_LIB]) == ["early", "later"] and sel["controls"][R.KIND_LIB] == ["quiet"]
    labs = {r["name"]: r["label"] for r in b.jsonl("labels.jsonl")}
    assert (labs["early"]["S"], labs["early"]["y_proof"]) == (None, "S over the readable days is 500 or more")
    assert (labs["quiet"]["S"], labs["quiet"]["y_proof"]) == (None, "all-time downloads under 500")
    assert labs["later"]["S"] == 57 * 12
    with pytest.raises(label.LabelWait) as e:
        build.stage_labels(b.out, b.client())
    assert [(w.name, w.part, w.dates) for w in e.value.waits] == [
        ("early", "S", ("2026-09-21", "2026-09-22")), ("quiet", "S", ("2026-09-21", "2026-09-22"))]
    plan = build.plan(b.out, b.clock.now())
    assert plan["labels"]["requests"] == 0 and "2 not due yet" in plan["labels"]["note"]
    b.clock.t = when("2026-12-23T00:00:00Z")
    assert build.plan(b.out, b.clock.now())["labels"]["requests"] == 2
    build.stage_labels(b.out, b.client())
    done = {r["name"]: r["label"] for r in b.jsonl("labels_complete.jsonl")}
    assert (done["early"]["S"], done["quiet"]["S"], done["later"]["S"]) == (57 * 12, 57, 57 * 12)
    assert all(d["y_proof"] is None and d["raw"] is not None for d in done.values())


def test_the_final_draw_rebalances_within_kind_when_a_licence_text_does_not_match(tmp_path):
    b = Build(tmp_path)
    sel = b.select()
    b.clock.t = when("2026-12-18T12:00:00Z")
    build.stage_labels(b.out, b.client())
    b.blind_read()
    build.stage_briefs(b.out, b.client(), split_seed=7)
    controls = sorted(sel["controls"][R.KIND_LIB], key=selection.stage_b_key)
    b.world.wrong_licence.add(controls[0])
    b.world.no_licence.add(controls[1])
    fin = build.stage_final(b.out, b.client(), leakage=b.probe_rows(), spdx_dir=b.spdx(), min_per_class=SMALL)
    ids = {i.id for i in bt.load_items(b.out / "set" / "items.jsonl")}
    assert fin["dropped_by_licence"] == [f"crates-{controls[0]}"] and f"crates-{controls[0]}" not in ids
    assert f"crates-{controls[1]}" in ids
    p = json.loads(next(i for i in bt.load_items(b.out / "set" / "items.jsonl")
                        if i.id == f"crates-{controls[1]}").provenance)
    assert p["licence"]["text_source"] == "spdx"
    n_lib = min(len(sel["cases"][R.KIND_LIB]), len(controls) - 1)
    assert fin["draw"][R.KIND_LIB]["controls"] == [c for c in controls if c != controls[0]][:n_lib]


def test_final_refuses_a_probe_file_that_misses_an_item_or_names_another_outcome(tmp_path):
    b = Build(tmp_path)
    b.select()
    b.clock.t = when("2026-12-18T12:00:00Z")
    build.stage_labels(b.out, b.client())
    b.blind_read()
    build.stage_briefs(b.out, b.client(), split_seed=7)
    leak = b.probe_rows()
    rows = [json.loads(x) for x in leak.read_text().splitlines()]
    leak.write_text("".join(json.dumps(r) + "\n" for r in rows[1:]))
    with pytest.raises(build.BuildError, match="was not probed"):
        build.stage_final(b.out, b.client(), leakage=leak, spdx_dir=b.spdx(), min_per_class=SMALL)
    rows[0]["outcome"] = 1 - rows[0]["outcome"]
    leak.write_text("".join(json.dumps(r) + "\n" for r in rows))
    with pytest.raises(build.BuildError, match="outcome"):
        build.stage_final(b.out, b.client(), leakage=leak, spdx_dir=b.spdx(), min_per_class=SMALL)
    assert not (b.out / "set").exists()


def test_final_refuses_items_that_differ_from_the_probed_ones_and_never_rewrites_a_frozen_set(tmp_path):
    b = Build(tmp_path)
    b.select()
    b.clock.t = when("2026-12-18T12:00:00Z")
    build.stage_labels(b.out, b.client())
    b.blind_read()
    build.stage_briefs(b.out, b.client(), split_seed=7)
    leak = b.probe_rows()
    probed = (b.out / "probe" / "items.jsonl").read_text()
    rows = b.jsonl("probe/items.jsonl")
    for r in rows:
        r["brief"] = r["brief"].replace("## Arm: main\n\n", "## Arm: main\n\nEdited after the probe. ")
    (b.out / "probe" / "items.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    with pytest.raises(build.BuildError, match="differs from the probed item"):
        build.stage_final(b.out, b.client(), leakage=leak, spdx_dir=b.spdx(), min_per_class=SMALL)
    assert not (b.out / "set").exists()
    (b.out / "probe" / "items.jsonl").write_text(probed)
    build.stage_final(b.out, b.client(), leakage=leak, spdx_dir=b.spdx(), min_per_class=SMALL)
    bt.freeze(b.out / "set", seed=7)
    frozen = (b.out / "set" / "items.jsonl").read_bytes()
    with pytest.raises(build.BuildError, match="frozen"):
        build.stage_final(b.out, b.client(), leakage=leak, spdx_dir=b.spdx(), min_per_class=SMALL)
    assert (b.out / "set" / "items.jsonl").read_bytes() == frozen and (b.out / "set" / bt.MANIFEST_NAME).exists()


def test_the_labels_stage_refuses_a_label_that_changed_since_selection(tmp_path):
    b = Build(tmp_path)
    b.select()
    b.clock.t = when("2026-12-18T12:00:00Z")
    kept = (b.out / "labels.jsonl").read_text()
    for part in ("S", "y"):
        rows = [json.loads(x) for x in kept.splitlines()]
        r = next(r for r in rows if r["label"]["S"] is not None)
        r["label"][part] = r["label"][part] + 1 if part == "S" else 1 - r["label"]["y"]
        (b.out / "labels.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        with pytest.raises(build.BuildError, match="label changed since selection"):
            build.stage_labels(b.out, b.client())
        assert not (b.out / "labels_complete.jsonl").exists()


def test_the_hard_cut_flag_starts_at_3000_characters_of_readme_prose(tmp_path):
    b = Build(tmp_path)
    sel = b.select()
    b.clock.t = when("2026-12-18T12:00:00Z")
    build.stage_labels(b.out, b.client())
    names = sorted(sel["cases"][R.KIND_LIB])[:2]
    rows = b.jsonl("candidates.jsonl")
    for r in rows:
        if r["name"] in names:
            r["rules"]["I4"]["prose_chars"] = 3000 if r["name"] == names[0] else 2999
    (b.out / "candidates.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    got = build.items_mod.Build(b.out)
    for name, flag in zip(names, (True, False)):
        p = json.loads(build.items_mod.make_item(got, b.client(), name)["provenance"])
        assert p["secondary"]["readme_3000"] is flag
        assert p["features"]["readme_prose_chars"] == (3000 if flag else 2999)


def test_final_refuses_a_set_with_fewer_than_75_cases_or_controls_unless_told_a_lower_floor(tmp_path):
    b = Build(tmp_path)
    b.select()
    b.clock.t = when("2026-12-18T12:00:00Z")
    build.stage_labels(b.out, b.client())
    b.blind_read()
    build.stage_briefs(b.out, b.client(), split_seed=7)
    leak = b.probe_rows()
    n = len(b.world.calls)
    with pytest.raises(build.BuildError, match="75 per class"):
        build.stage_final(b.out, b.client(), leakage=leak, spdx_dir=b.spdx())
    assert not (b.out / "set").exists() and len(b.world.calls) == n  # no package fetched for a set never written
    assert build.main(["final", "--out", str(b.out), "--leakage", str(leak), "--spdx-texts", str(b.spdx())],
                      client=b.client()) == 1
    assert build.main(["final", "--out", str(b.out), "--leakage", str(leak), "--spdx-texts", str(b.spdx()),
                       "--min-per-class", "2"], client=b.client()) == 0
    fin = json.loads((b.out / "final.json").read_text())
    k = sum(len(v["cases"]) for v in fin["draw"].values())
    assert fin["per_class"] == {"cases": k, "controls": k, "floor": 2} and k >= 2


def test_briefs_keep_the_split_seed_written_before_labels_are_joined(tmp_path):
    b = Build(tmp_path)
    b.select()
    b.clock.t = when("2026-12-18T12:00:00Z")
    build.stage_labels(b.out, b.client())
    b.blind_read()
    build.stage_briefs(b.out, b.client(), split_seed=7)
    assert json.loads((b.out / "split_seed.json").read_text())["split_seed"] == 7
    with pytest.raises(build.BuildError, match="split seed"):
        build.stage_briefs(b.out, b.client(), split_seed=8)
    items = bt.load_items(b.out / "probe" / "items.jsonl")
    sel = json.loads((b.out / "selection.json").read_text())
    names = {n for k in KINDS for n in sel["cases"][k] + sel["controls"][k]}
    assert {i.id.removeprefix("crates-") for i in items} == names


def test_briefs_refuse_to_join_labels_before_the_blind_read_is_recorded(tmp_path):
    b = Build(tmp_path)
    b.select()
    b.clock.t = when("2026-12-18T12:00:00Z")
    build.stage_labels(b.out, b.client())
    with pytest.raises(build.BuildError, match="blind read"):
        build.stage_briefs(b.out, b.client(), split_seed=7)
    build.stage_blind(b.out, b.client())
    with pytest.raises(build.BuildError, match="blind read"):  # written but not filled in
        build.stage_briefs(b.out, b.client(), split_seed=7)
    assert not (b.out / "probe").exists() and not (b.out / "split_seed.json").exists()
    b.blind_read()
    assert build.stage_briefs(b.out, b.client(), split_seed=7)["blind_read"] == {"read": 20, "real_offer": 20}


def test_the_blind_read_hides_stage_downloads_and_labels(tmp_path):
    b = Build(tmp_path)
    b.select()
    (b.out / "labels.jsonl").unlink()  # the blind read must not need the labels
    n = len(b.world.calls)
    rows = build.stage_blind(b.out, b.client())
    assert len(b.world.calls) == n  # READMEs come from the raw store
    eligible = [r["name"] for r in b.jsonl("candidates.jsonl") if r["eligible"]]
    expect = sorted(eligible, key=lambda n: hashlib.sha256(f"20261216:blind:{n}".encode()).hexdigest())[:20]
    assert [r["name"] for r in rows] == expect
    md = (b.out / "blind" / "read.md").read_text()
    form = json.loads((b.out / "blind" / "read.json").read_text())
    assert [f["name"] for f in form] == expect and all(f["real_offer"] is None for f in form)
    for word in ("stage", "downloads", "rank", '"y"', "S ="):
        assert word not in md.lower().replace("**", "")
    assert all(f"## {k + 1}. {n}" in md for k, n in enumerate(expect))


def test_the_recompute_waits_for_the_archive_then_checks_every_label(tmp_path):
    b, sel, fin, _ = full(tmp_path, drop_first_case=False)
    with pytest.raises(build.BuildError, match="2027-0"):
        build.stage_recompute(b.out, b.client())
    b.clock.t = when("2027-03-20T00:00:00Z")
    rep = build.stage_recompute(b.out, b.client())
    assert rep["checked"] == len(b.jsonl("labels_complete.jsonl")) and rep["disagree"] == []
    rows = b.jsonl("labels_complete.jsonl")
    rows[0]["label"]["S"] += 1
    rows[1]["label"]["raw"] += 1
    (b.out / "labels_complete.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    n = len(b.world.calls)
    rep = build.stage_recompute(b.out, b.client())
    assert [d["name"] for d in rep["disagree"]] == [rows[0]["name"], rows[1]["name"]] and len(b.world.calls) == n


def test_a_dry_run_prints_planned_requests_and_makes_none(tmp_path, capsys):
    b = Build(tmp_path)

    def no_network(url, headers):
        raise AssertionError(f"dry run asked for {url}")

    for stage in build.STAGES:
        assert build.main([stage, "--out", str(b.out), "--dry-run"],
                          client=Client(b.out, transport=no_network, clock=b.clock)) == 0
    text = capsys.readouterr().out
    assert "select" in text and "1,500" in text and "planned requests" in text
    b.select()
    assert build.main(["final", "--out", str(b.out), "--dry-run"],
                      client=Client(b.out, transport=no_network, clock=b.clock)) == 0
    plan = build.plan(b.out, b.clock.now())
    assert plan["select"]["requests"] == 0
    names = {n for k in KINDS for n in json.loads((b.out / "selection.json").read_text())["cases"][k]}
    assert plan["final"]["requests"] >= len(names)


def test_the_driver_runs_as_a_script_and_lists_its_stages():
    p = subprocess.run([sys.executable, str(ROOT / "scripts" / "crates_backtest" / "build.py"), "--help"],
                       capture_output=True, text=True, cwd=ROOT)
    assert p.returncode == 0, p.stderr
    for stage in ("select", "labels", "blind", "briefs", "final", "recompute"):
        assert stage in p.stdout
    assert build.STAGES == ("select", "labels", "blind", "briefs", "final", "recompute")
