"""scripts/control_t.py sets the shipped t interval (owner decision O22) against O21's percentile bootstrap on the mock
and on the saved real seeds (notes/control_rules.md, "The t interval on the mock and the real seeds"). These tests pin
how it compares runs, counts paired verdicts, reads a saved seed and a replay, and that the section's tables are the
render of notes/control_rules_t.json."""
import gzip
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import control_o22 as o22  # noqa: E402
import control_t as ct  # noqa: E402

from ideasim import controls  # noqa: E402


def _test(check, target, d, alpha, bseed, passed=None, lo_hi=None):
    """A recorded test as control_o22's collect keeps it; passed, lo and hi default to the t interval's."""
    d = np.asarray(d, float)
    lo, hi = lo_hi or o22.t_interval(d, alpha)
    return {"check": check, "target": target, "shift": round(float(d.mean()), 4), "lo": round(lo, 4),
            "hi": round(hi, 4), "passed": o22.holds_zero(lo, hi) if passed is None else passed, "alpha": alpha,
            "bseed": bseed, "n": int(d.size), "nz": [[int(i), float(d[i])] for i in np.flatnonzero(d)]}


SHIFTS = {"framing-own": [1.0, 0, 0, -1.0, 0, 0, 1.17, 0], "framing-competitor": [0.0] * 8,
          "order-wording": [1.0, 1.0, 1.0, 1.0, 0, 0, 0, 0]}


def _run(passed_of=None, seed=2000, idea="a.md", n=8):
    """A run with one target: framing own and competitor, then order; control outcomes from the tests' verdicts."""
    tests = []
    for check, d in SHIFTS.items():
        alpha = 0.025 if check == "order-wording" else 0.0125
        t = _test(check, "self-serve", d, alpha, seed + (307 if check == "order-wording" else 211))
        if passed_of:
            t["passed"] = passed_of(t)
        tests.append(t)
    ok = {c: all(t["passed"] for t in tests if t["check"] in checks) for c, checks in ct.CONTROLS.items()}
    return {"cond": "honest", "strength": 0.0, "seed": seed, "idea": idea, "n_personas": n, "control_passed": ok,
            "tests": tests}


def _old_verdict(t):
    return o22.holds_zero(*o22.shipped_interval(o22.shifts(t), t["alpha"], t["bseed"]))


def test_a_run_that_matches_its_record_agrees_on_every_count():
    new, old = _run(), _run(passed_of=_old_verdict)
    res = ct.compare_run(new, old)
    assert res["mismatches"] == []
    assert {k: res[k] for k in ct.COUNTS[:11]} == {
        "tests": 3, "same_test": 3, "shifts_identical": 3, "signs_same": 3, "alpha_equal": 3, "verdict_equal": 3,
        "bounds_equal": 3, "own_verdict_equal": 3, "own_bounds_equal": 3, "controls": 2, "controls_equal": 2}
    assert res["max_diff"] == 0.0
    # On these shifts the old bootstrap fails the order test (4 of 8 personas moved up) and t does not.
    assert (res["old_fail"], res["t_fail"], res["old_only"], res["t_only"]) == (1, 0, 1, 0)


def test_each_kind_of_disagreement_is_counted_and_named():
    new, old = _run(), _run(passed_of=_old_verdict)
    new["tests"][0]["nz"][0][1] += 1e-9  # a shift off in its last bits
    new["tests"][1]["passed"] = False  # a verdict that is not the t verdict
    new["control_passed"]["framing_flip"] = True
    new["tests"][2]["alpha"] = 0.05
    res = ct.compare_run(new, old)
    assert (res["shifts_identical"], res["signs_same"], res["verdict_equal"], res["alpha_equal"]) == (2, 3, 2, 2)
    assert res["max_diff"] == pytest.approx(1e-9, rel=1e-3)
    # Shifts off in their last bits are counted, not listed; the order test's own interval is now at alpha 0.05,
    # so its bounds move, and 4 of 8 personas moving up leaves out 0.
    assert {(m["check"], m["what"]) for m in res["mismatches"]} == {
        ("framing-competitor", "verdict_equal"), ("framing-competitor", "own_verdict_equal"),
        ("order-wording", "alpha_equal"), ("order-wording", "own_verdict_equal"),
        ("order-wording", "own_bounds_equal")}
    assert res["controls_equal"] == 2  # framing passes under t, as the report says
    new["control_passed"]["framing_flip"] = False
    assert ct.compare_run(new, old)["controls_equal"] == 1


def test_the_report_bounds_are_set_against_the_t_interval_rounded_to_4_decimals():
    new, old = _run(), _run(passed_of=_old_verdict)
    new["tests"][0]["lo"] += 1e-4
    res = ct.compare_run(new, old)
    assert (res["bounds_equal"], res["own_bounds_equal"], res["verdict_equal"]) == (2, 2, 3)
    assert [(m["check"], m["what"]) for m in res["mismatches"]] == [("framing-own", "own_bounds_equal")]


def test_every_run_must_have_a_record():
    with pytest.raises(ValueError, match="no record"):
        ct.equivalence([_run(seed=2001)], [_run(seed=2000)])
    res = ct.equivalence([_run(seed=2000, idea="b.md")], [_run(seed=2000, idea="a.md"),
                                                         _run(seed=2000, idea="b.md", passed_of=_old_verdict)])
    assert res["runs"] == 1 and list(res["cells"]) == ["b.md|8"] and res["total"]["verdict_equal"] == 3
    assert res["total"]["max_diff"] == 0.0 and res["cells"]["b.md|8"]["runs"] == 1


def test_the_old_verdict_must_be_the_one_the_runs_report_gave():
    r = _run(passed_of=_old_verdict)
    assert ct.judge_run(r) == [(True, True), (True, True), (False, True)]
    r["tests"][2]["passed"] = True
    with pytest.raises(RuntimeError, match="differs from the report"):
        ct.judge_run(r)


def test_the_t_verdict_is_the_shipped_interval_and_must_be_control_o22s(monkeypatch):
    r = _run(passed_of=_old_verdict)
    seen = []
    from ideasim import stats
    shipped = stats.t_interval
    monkeypatch.setattr(stats, "t_interval", lambda d, alpha: seen.append(alpha) or shipped(d, alpha))
    assert ct.judge_run(r) == [(True, True), (True, True), (False, True)] and seen == [0.0125, 0.0125, 0.025]
    monkeypatch.setattr(o22, "t_interval", lambda d, alpha: (0.1, 0.2))
    with pytest.raises(RuntimeError, match="differs from control_o22"):
        ct.judge_run(r)


def test_paired_counts_and_the_exact_mcnemar_p():
    fails = [(True, False), (True, True), (False, False), (False, True), (True, False)]
    assert ct.paired(fails) == {"n": 5, "old": 3, "t": 2, "old_only": 2, "t_only": 1, "p": o22.mcnemar_p(2, 1)}
    assert ct.paired([(False, False)] * 4)["p"] == 1.0


def test_runs_are_counted_per_idea_and_pooled_over_ideas():
    rows = [_run(passed_of=_old_verdict, idea=i) for i in ("a.md", "b.md")]
    cells = ct.compare_rules(rows, [ct.judge_run(r) for r in rows])
    assert cells["honest|0.0|order_wording|a.md|8"] == {"n": 1, "old": 1, "t": 0, "old_only": 1, "t_only": 0,
                                                        "p": 1.0}
    assert cells["honest|0.0|order_wording|all|8"]["n"] == 2 and cells["honest|0.0|order_wording|all|8"]["old"] == 2
    assert cells["honest|0.0|framing_flip|all|8"]["old"] == 0


def test_counts_are_set_against_the_o22_results_file():
    cells = {"honest|0.0|framing_flip|a.md|15": {"old": 5, "t": 2},
             "sycophancy|0.1|framing_flip|a.md|15": {"old": 50, "t": 40},
             "honest|0.0|framing_flip|all|15": {"old": 5, "t": 2, "old_only": 3, "t_only": 0}}
    rec = {"pooled": {"a.md|15": {"framing_flip": {"shipped": {"k": 5}, "t": {"k": 2}}}},
           "alternatives": {"sycophancy|0.1|a.md|15": {"framing_flip": {"nominal": {"shipped": {"k": 50},
                                                                                    "t": {"k": 41}}}}},
           "power": {"honest|0.0|15": {"framing_flip": {"nominal": {"shipped": {"k": 5}, "t": {"k": 2}},
                                                        "paired": {"t-shipped": {"nominal": {"a_only": 0,
                                                                                             "b_only": 3}}}}}}}
    res = ct.check_against(cells, rec)
    assert res == {"numbers": 8, "differ": ["sycophancy|0.1|framing_flip|a.md|15 t: 40 here, 41 recorded"]}


def test_the_scorer_cache_is_emptied_in_every_loaded_scorer(monkeypatch):
    from ideasim import ssr
    a, b = {"x": 1, "y": 2}, {"z": 3}
    monkeypatch.setattr(ssr, "_LOADED", {"one": SimpleNamespace(embedder=SimpleNamespace(_cache=a)),
                                         "two": SimpleNamespace(embedder=SimpleNamespace(_cache=b)),
                                         "hashing": SimpleNamespace(embedder=SimpleNamespace())})
    assert ct.empty_scorer_cache() == 3 and a == {} and b == {}


def _saved_seed(tmp_path, seed, since_o21, flags=(), framing_own=-0.2):
    """A saved model-check seed: answers with a planted own-framing shift on self-serve, a report.json with margins
    self-serve 0.3 and done-for-you 0.1 (so the probe 0.1), and the model check's record."""
    rng = np.random.default_rng(seed)
    n, rows = 60, []
    for offer in ("self-serve", "ref:probe/probe-1"):
        base = rng.uniform(1.5, 4.5, n)
        first = "ref" if offer.startswith("ref:") else "base"
        for variant in (first, "rerun", "perturbed", "framing-own", "framing-competitor"):
            wobble = 0.0 if variant in (first, "rerun") else 0.1 * (1 - 2 * (np.arange(n) % 2))
            planted = framing_own if (offer, variant) == ("self-serve", "framing-own") else 0.0
            rows += [{"offer": offer, "variant": variant, "persona": f"p{i:02d}", "score": float(s)}
                     for i, s in enumerate(base + wobble + planted)]
    folder = tmp_path / "label" / f"seed-{seed}"
    run = folder / "run-abc"
    run.mkdir(parents=True)
    (run / "answers.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    if since_o21:
        iv = {"shift": -0.21, "lo": -0.25, "hi": -0.17, "level": 0.9875, "passed": False}
        ok = {"shift": 0.0, "lo": -0.05, "hi": 0.05, "level": 0.9875, "passed": True}
        framing = {"offers": {"self-serve": {"own": iv, "competitor": ok},
                              "ref:probe/probe-1": {"own": ok, "competitor": ok}}, "passed": False}
        order = {"offers": {k: {**ok, "level": 0.975} for k in ("self-serve", "ref:probe/probe-1")}, "passed": True}
    else:
        framing = {"offers": {"self-serve": {"own": -0.2, "competitor": 0.0, "interval": 0.3, "passed": True}},
                   "passed": True}
        order = {"passed": True}
    rep = {"seed": seed, "n_personas": n, "status": "flagged" if flags else "ok", "flags": list(flags),
           "arms": [{"arm": "self-serve", "mean": 3.3, "rank": 1}, {"arm": "done-for-you", "mean": 2.7, "rank": 2}],
           "pairwise": [{"a": "self-serve", "b": "done-for-you", "diff": 0.6, "clear": True}],
           "controls": {"results": {"known_bad_reference": {"good_median": 2.6, "bad_median": 2.0, "passed": True},
                                    "degraded_variant": {"passed": True}, "framing_flip": framing,
                                    "order_wording": order}}}
    (run / "report.json").write_text(json.dumps(rep))
    (folder / "model_check.json").write_text(json.dumps({"seed": seed, "exit": 0, "seconds": 1.0}))
    return folder


def test_a_seed_made_since_o21_takes_its_old_tests_from_its_report(tmp_path):
    s = ct.real_seed(_saved_seed(tmp_path, 4, True, flags=["control failed: framing_flip"]), [])
    assert s["old_source"] == "report.json" and s["margins"] == {"self-serve": 0.3, "done-for-you": 0.1}
    t = {(x["check"], x["target"]): x for x in s["tests"]}
    own = t[("framing-own", "self-serve")]
    assert own["old"] == {"shift": -0.21, "lo": -0.25, "hi": -0.17, "passed": False}
    assert own["t"]["passed"] is False and own["t"]["shift"] == pytest.approx(-0.2, abs=1e-4)
    assert own["far_t"] == own["t"]["lo"] and own["m1_t"] == "caveat"  # the far bound stays under 0.3
    assert own["width_ratio"] == round((own["t"]["hi"] - own["t"]["lo"]) / 0.08, 3)
    assert s["controls"]["framing_flip"] == {"as_run": False, "old": False, "t": False, "m1_t": "caveat"}
    assert s["controls"]["degraded_variant"] == {"as_run": True}
    assert s["other_problems"] == []
    assert s["controls_pass"] == {"old": False, "t": False, "m1_t": True}
    assert s["model_check_pass"] == {"old": False, "t": False, "m1_t": True}


def test_a_flag_other_than_framing_and_order_fails_the_seed_under_every_rule(tmp_path):
    folder = _saved_seed(tmp_path, 4, True, framing_own=0.0,
                         flags=["control failed: framing_flip", "unusable worker replies: 1 not JSON"])
    s = ct.real_seed(folder, [])
    assert s["other_problems"] == ["unusable worker replies: 1 not JSON"]
    assert s["controls_pass"]["t"] is True and s["model_check_pass"] == {"old": False, "t": False, "m1_t": False}


def test_a_seed_made_before_o21_takes_its_old_tests_from_the_record(tmp_path):
    folder = _saved_seed(tmp_path, 1, False)
    with pytest.raises(ValueError, match="before O21"):
        ct.real_seed(folder, [])
    old = [{"check": c, "target": k, "shift": 0.0, "lo": -0.1, "hi": 0.1, "passed": True}
           for k in ("ref:probe/probe-1", "self-serve") for c in ("framing-own", "framing-competitor",
                                                                  "order-wording")]
    s = ct.real_seed(folder, [{"seed": 1, "tests": old}])
    assert s["old_source"] == "controls_offline.py before O22"
    assert s["controls"]["framing_flip"]["old"] is True and s["controls"]["framing_flip"]["t"] is False


def test_the_new_verdicts_are_the_shipped_shift_test(tmp_path, monkeypatch):
    seen = []

    def spy(base, rerun, other, alpha, seed=None):
        seen.append(alpha)
        return {"shift": 0.5, "lo": 0.45, "hi": 0.55, "level": 1 - alpha, "passed": False}

    monkeypatch.setattr(controls, "shift_test", spy)
    s = ct.real_seed(_saved_seed(tmp_path, 4, True), [])
    assert len(seen) == 6 and all(not t["t"]["passed"] for t in s["tests"])
    assert {t["m1_t"] for t in s["tests"] if t["target"] == "ref:probe/probe-1"} == {"fail"}  # 0.55 >= 0.1


def _replay(tmp_path, log, report=None):
    folder = tmp_path / "replay" / "seed-0"
    folder.mkdir(parents=True)
    (folder / "model_check.json").write_text(json.dumps({"seed": 0, "exit": 5, "seconds": 9.5}))
    (folder / "run.log").write_text(log)
    rows = [{"role": "planner", "replayed": True}] + [{"role": "worker", "replayed": True}] * 3
    (folder / "cost.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    rec = tmp_path / "x.rec.jsonl"
    rec.write_text("".join(json.dumps({"role": r, "key": str(i)}) + "\n"
                           for i, r in enumerate(["planner", "worker", "worker", "worker", "writer"])))
    if report:
        (folder / "run-abc").mkdir()
        (folder / "run-abc" / "report.json").write_text(json.dumps(report))
    return folder, rec


def _start(seed_folder, plan="{}", personas="p\n", run="run-abc"):
    (seed_folder / run).mkdir(parents=True, exist_ok=True)
    (seed_folder / run / "plan.json").write_text(plan)
    (seed_folder / run / "personas.jsonl").write_text(personas)
    return seed_folder


def test_a_stopped_replay_says_which_call_had_no_recording(tmp_path):
    folder, rec = _replay(tmp_path, "Loading\nstopped: no recording for role=writer key=0123456789ab\n")
    r = ct.replay_summary(folder, rec)
    assert r["calls"] == {"planner": {"calls": 1, "replayed": 1}, "worker": {"calls": 3, "replayed": 3}}
    assert r["recorded"] == {"planner": 1, "worker": 3, "writer": 1}
    assert r["missed"] == {"role": "writer", "key": "0123456789ab"} and r["exit"] == 5
    assert r["stopped"].startswith("stopped: no recording") and r["report_written"] is False
    assert r["same_as_original"] is None and r["writer_as_run"] is None and ct.replay_matches(r, []) is None
    assert [x for x in ct.render_d({"replays": [r]}) if x.startswith("| 0 ")] == [
        "| 0 | replay | 5 | 1 of 1 | 3 of 3 | 0 of 1 | 0 of 0 | - |",
        "| 0 | replay | writer 0123456789ab | - | no | - | - |"]


def test_a_replay_starts_like_the_original_only_with_the_same_run_plan_and_personas(tmp_path):
    folder, rec = _replay(tmp_path, "stopped: no recording for role=writer key=0123456789ab\n")
    _start(folder)
    assert ct.replay_summary(folder, rec, _start(tmp_path / "orig" / "seed-0"))["same_as_original"] is True
    assert ct.replay_summary(folder, rec, _start(tmp_path / "o2" / "seed-0", personas="q\n"))["same_as_original"] \
        is False
    assert ct.replay_summary(folder, rec, _start(tmp_path / "o3" / "seed-0", run="run-xyz"))["same_as_original"] \
        is False


def test_a_written_replay_report_is_set_against_the_t_tests_of_its_seed(tmp_path):
    iv = {"shift": 0.1, "lo": -0.1, "hi": 0.3, "level": 0.975, "passed": True}
    report = {"arms": [], "pairwise": [], "claims": [],
              "controls": {"results": {"framing_flip": {"offers": {"self-serve": {"own": iv, "competitor": iv}}},
                                       "order_wording": {"offers": {"self-serve": iv}}}}}
    folder, rec = _replay(tmp_path, "status: ok\n", report)
    r = ct.replay_summary(folder, rec)
    want = {k: iv[k] for k in ("shift", "lo", "hi", "passed")}
    seed = {"seed": 0, "tests": [{"check": c, "target": "self-serve", "t": dict(want)}
                                 for c in ("framing-own", "framing-competitor", "order-wording")]}
    assert r["report_written"] and ct.replay_matches(r, [seed]) == "t"
    for t in seed["tests"]:
        t["old"], t["t"] = t["t"], {**t["t"], "lo": 0.05}
    assert ct.replay_matches(r, [seed]) == "old"
    seed["tests"][2]["old"]["passed"] = False
    assert ct.replay_matches(r, [seed]) == "neither"
    orig = tmp_path / "orig" / "seed-0"
    (orig / "run-abc").mkdir(parents=True)
    (orig / "run-abc" / "report.json").write_text(json.dumps(report))
    assert ct.replay_summary(folder, rec, orig)["controls_as_original"] is True
    report["controls"]["results"]["order_wording"]["offers"]["self-serve"] = {**iv, "passed": False}
    (orig / "run-abc" / "report.json").write_text(json.dumps(report))
    assert ct.replay_summary(folder, rec, orig)["controls_as_original"] is False


def test_the_original_reports_writer_request_is_looked_up_in_the_recording(tmp_path):
    from ideasim import gateway
    from ideasim import report as report_mod
    report = {"arms": [{"arm": "a", "mean": 3.1}], "pairwise": [], "claims": [], "controls": {"status": "ok"}}
    key = gateway.Request(role="writer", model="m", prompt=report_mod.writer_prompt(report),
                          system=report_mod.WRITER_SYSTEM, effort="medium", seed=2).key()
    rows = [{"role": "worker", "key": key}, {"role": "writer", "model": "m", "effort": "medium", "key": key}]
    assert ct.writer_as_run(report, rows, 2) == key[:12]
    assert ct.writer_as_run(report, rows, 0) == ""
    assert ct.writer_as_run({**report, "controls": {"status": "not run"}}, rows, 2) == ""
    assert ct.writer_as_run(report, rows[:1], 2) == ""
    folder, _ = _replay(tmp_path, "stopped: no recording for role=writer key=0123456789ab\n")
    rec = tmp_path / "w.rec.jsonl"
    rec.write_text("".join(json.dumps(r) + "\n" for r in rows))
    orig = _start(tmp_path / "orig" / "seed-0")
    (orig / "run-abc" / "report.json").write_text(json.dumps(report))
    (folder / "model_check.json").write_text(json.dumps({"seed": 2, "exit": 5, "seconds": 1.0}))
    r = ct.replay_summary(folder, rec, orig)
    assert r["writer_as_run"] == key[:12] and r["recorded"] == {"worker": 1, "writer": 1}
    (row,) = [x for x in ct.render_d({"replays": [r]}) if x.startswith("| 2 ") and "writer 0123" in x]
    assert row == f"| 2 | replay | writer 0123456789ab | {key[:12]} | no | - | - |"


def test_each_part_is_written_without_touching_the_others(tmp_path):
    p = tmp_path / "t.json"
    ct.write_part(p, "A", {"x": 1})
    ct.write_part(p, "C", {"y": 2})
    ct.write_part(p, "A", {"x": 3})
    assert json.loads(p.read_text()) == {"A": {"x": 3}, "C": {"y": 2}}


def _section(text: str) -> list[str]:
    start = text.index(ct.SECTION)
    end = text.find("\n## ", start + len(ct.SECTION))
    return text[start:end if end > 0 else None].splitlines()


def test_the_sections_tables_are_the_render_of_the_results_file():
    """Every table line of the section in notes/control_rules.md is a line that `control_t.py render` prints from
    notes/control_rules_t.json, so the numbers in the note cannot drift from the saved results."""
    section = _section((ROOT / "notes" / "control_rules.md").read_text())
    tables = [line for line in section if line.startswith("|")]
    rendered = set(ct.render(json.loads((ROOT / "notes" / "control_rules_t.json").read_text())))
    assert len(tables) >= 60
    assert [line for line in tables if line not in rendered] == []
    assert [line for line in section if len(line) > 120] == []


def test_json_values_are_compared_path_by_path():
    a = {"arms": [{"mean": 3.1, "n": 5}], "controls": {"results": {"x": {"lo": -0.1, "detail": "d"}}}}
    b = {"arms": [{"mean": 3.2, "n": 5}], "controls": {"results": {"x": {"lo": -0.1}}}, "claims": []}
    assert ct.diff_paths(a, a) == []
    assert ct.diff_paths(a, b) == [".arms[0].mean", ".claims", ".controls.results.x.detail"]
    assert ct.diff_paths([1, 2], [1, 2, 3]) == ["."] and ct.diff_paths(1.0, 1) == []


def _probe_case(tmp_path, data, answers, stderr="stopped: no recording for role=writer key=0123456789ab\n"):
    """An original seed folder (answers.jsonl, report.json), a recording with a writer row, and a probe."""
    orig = tmp_path / "orig" / "seed-2"
    (orig / "run-abc").mkdir(parents=True)
    rows = [{"variant": v, "offer": o, "persona": p, "score": s, "question": "q"} for v, o, p, s in answers]
    rows.append({"variant": "base", "offer": "a", "persona": "p1", "score": None, "question": "why"})
    (orig / "run-abc" / "answers.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (orig / "run-abc" / "report.json").write_text(json.dumps({**data, "summary": "s", "status": "ok"}))
    rec_rows = [{"role": "worker", "key": "k0"}, {"role": "writer", "model": "m", "effort": "medium", "key": "kw"}]
    probe = {"seed": 2, "exit": 5, "stderr": "Loading\n" + stderr, "writer_data": json.loads(json.dumps(data)),
             "answers": [list(a) for a in answers]}
    return probe, orig, rec_rows


def _writer_data(own_lo=-0.25):
    iv = {"shift": -0.2, "lo": own_lo, "hi": -0.15, "level": 0.9875, "passed": False}
    ok = {"shift": 0.0, "lo": -0.05, "hi": 0.05, "level": 0.975, "passed": True}
    return {"arms": [{"arm": "a", "mean": 3.1}], "pairwise": [], "claims": [{"id": "C1", "text": "t"}],
            "controls": {"results": {"framing_flip": {"offers": {"a": {"own": iv, "competitor": ok}}},
                                     "order_wording": {"offers": {"a": ok}}}}}


def _c_seed(own_lo_t, own_lo_old):
    def t(lo, passed=False):
        return {"shift": -0.2, "lo": lo, "hi": -0.15, "passed": passed}
    ok = {"shift": 0.0, "lo": -0.05, "hi": 0.05, "passed": True}
    return {"seed": 2, "tests": [{"check": "framing-own", "target": "a", "t": t(own_lo_t), "old": t(own_lo_old)},
                                 {"check": "framing-competitor", "target": "a", "t": ok, "old": ok},
                                 {"check": "order-wording", "target": "a", "t": ok, "old": ok}]}


def test_a_probe_is_set_against_the_original_run_and_part_c(tmp_path):
    answers = [("base", "a", "p1", 3.1), ("rerun", "a", "p1", 2.9)]
    probe, orig, rec_rows = _probe_case(tmp_path, _writer_data(), answers)
    s = ct.probe_summary(probe, orig, rec_rows, _c_seed(-0.25, -0.24))
    assert s["missed"] == {"role": "writer", "key": "0123456789ab"} and s["exit"] == 5
    assert s["writer_key"] == ct._writer_key(_writer_data(), rec_rows, 2) and len(s["writer_key"]) == 12
    assert (s["answers"], s["answers_original"], s["answers_common"], s["answers_equal"]) == (2, 2, 2, 2)
    assert s["answers_max_diff"] == 0.0 and s["differ_leaves"] == 0
    assert s["differ"] == {"arms": [], "pairwise": [], "claims": [], "controls": []}
    assert (s["tests_equal_t"], s["tests_equal_old"], s["tests"]) == (3, 2, 3)
    assert (s["verdicts_equal_t"], s["verdicts_equal_old"], s["bounds_max_diff_t"], s["bounds_max_diff_old"]) == (
        3, 3, 0.0, 0.01)
    # The replay's own-framing bound differs from the original report's, and one answer moved in its 6th decimal.
    probe["writer_data"] = _writer_data(own_lo=-0.24)
    probe["answers"][1][3] = 2.900001
    s = ct.probe_summary(probe, orig, rec_rows, _c_seed(-0.25, -0.24))
    assert s["differ"]["controls"] == [".controls.results.framing_flip.offers.a.own.lo"] and s["differ_leaves"] == 1
    assert s["answers_equal"] == 1 and s["answers_max_diff"] == pytest.approx(1e-6)
    assert (s["tests_equal_t"], s["tests_equal_old"]) == (2, 3)
    assert (s["bounds_max_diff_t"], s["bounds_max_diff_old"]) == (0.01, 0.0)
    assert s["answers_median_diff"] == s["answers_max_diff"]
    assert s["writer_key"] != ct._writer_key(_writer_data(), rec_rows, 2)
    lines = ct.render_d({"replays": [], "probes": [{"code": "shipped", **s}]})
    assert [x for x in lines if x.startswith("| 2 |")] == [
        "| 2 | shipped | 5 | writer 0123456789ab | no | 1 of 2 | 1e-06 / 1e-06 | 0, 0, 0, 1 | "
        "3 / 3 | 0.0100 / 0.0000 |"]
    assert "- seed 2, shipped, controls: framing_flip.offers.a.own.lo" in lines


def test_a_probe_that_stopped_before_the_writer_says_so(tmp_path):
    probe, orig, rec_rows = _probe_case(tmp_path, _writer_data(), [("base", "a", "p1", 3.1)],
                                        stderr="stopped: no recording for role=worker key=aaaaaaaaaaaa\n")
    del probe["writer_data"]
    s = ct.probe_summary(probe, orig, rec_rows, _c_seed(-0.25, -0.24))
    assert s == {"seed": 2, "exit": 5, "missed": {"role": "worker", "key": "aaaaaaaaaaaa"}, "writer_data": False}
    assert [x for x in ct.render_d({"replays": [], "probes": [{"code": "before O22", **s}]})
            if x.startswith("| 2 |")] == ["| 2 | before O22 | 5 | worker aaaaaaaaaaaa | - | - | - | - | - | - |"]


def test_the_probe_keeps_what_the_run_hands_the_writer_and_stops_where_the_run_stops(tmp_path, monkeypatch):
    """probe_main runs the CLI's run with recorded:<file> and only listens: report.build and shift_test are wrapped,
    a miss still stops the run. The CLI is faked here; the wrappers and the saved file are real."""
    from ideasim import cli
    from ideasim import report as report_mod
    monkeypatch.setattr(controls, "shift_test", controls.shift_test)  # undone after the test, wrapper and all
    monkeypatch.setattr(report_mod, "build", lambda ctx, base, scores, ctl: {**_writer_data(), "summary": ""})
    monkeypatch.chdir(tmp_path)
    seen = {}

    def fake_main(argv):
        seen["argv"] = argv
        controls.shift_test([3.0, 3.0, 3.0], [3.0, 3.5, 3.0], [2.0, 3.5, 3.0], 0.05, 7)
        ctx = SimpleNamespace(answers=[{"variant": "base", "offer": "a", "persona": "p1", "score": 3.0},
                                       {"variant": "base", "offer": "a", "persona": "p1", "score": None}])
        report_mod.build(ctx, None, None, None)
        print("stopped: no recording for role=writer key=0123456789ab", file=sys.stderr)
        return 5

    monkeypatch.setattr(cli, "main", fake_main)
    rec = tmp_path / "r.rec.jsonl"
    rec.write_text("")
    ct.probe_main([str(tmp_path / "probe"), "--recording", str(rec), "--seed", "2", "--budget-usd", "4.5"])
    argv = seen["argv"]
    assert argv[0] == "run" and argv[argv.index("--backend") + 1] == f"recorded:{rec.resolve()}"
    assert argv[argv.index("--seed") + 1] == "2" and argv[argv.index("--budget-usd") + 1] == "4.5"
    probe = json.loads(gzip.decompress((tmp_path / "probe" / ct.PROBE).read_bytes()))
    assert probe["writer_data"] == _writer_data() and probe["answers"] == [["base", "a", "p1", 3.0]]
    assert probe["exit"] == 5 and "role=writer key=0123456789ab" in probe["stderr"]
    assert probe["kept"] == [{"alpha": 0.05, "n": 3, "nz": [[0, -1.0]]}]
    with pytest.raises(FileExistsError):
        ct.probe_main([str(tmp_path / "probe"), "--recording", str(rec), "--seed", "2", "--budget-usd", "4.5"])


def test_the_real_seed_table_shows_one_shift_when_both_rules_saw_the_same():
    t = {"old": {"shift": -0.11, "lo": -0.2, "hi": -0.02, "passed": False},
         "t": {"shift": -0.11, "lo": -0.21, "hi": -0.01, "passed": False}}
    assert ct._shift(t) == "-0.110"
    t["t"]["shift"] = -0.1101
    assert ct._shift(t) == "-0.110 / -0.110"


def test_two_probes_of_one_seed_say_what_the_code_change_moved():
    base = {"seed": 0, "answers": [["base", "a", "p1", 3.1]], "kept": [{"alpha": 0.05, "n": 2, "nz": [[0, 0.5]]}],
            "writer_data": _writer_data()}
    other = json.loads(json.dumps(base))
    other["writer_data"]["controls"]["results"]["framing_flip"]["offers"]["a"]["own"]["lo"] = -0.3
    q = ct.probe_pair(("shipped", base), ("before O22", other))
    assert q == {"seed": 0, "codes": ["shipped", "before O22"], "answers": 1, "answers_identical": True, "tests": 1,
                 "shifts_identical": True, "differ": ["framing_flip"]}
    other["answers"][0][3] = 3.2
    other["writer_data"]["arms"][0]["mean"] = 3.2
    q = ct.probe_pair(("shipped", base), ("before O22", other))
    assert not q["answers_identical"] and q["differ"] == ["arms", "framing_flip"]
    lines = ct.render_d({"replays": [], "probes": [], "pairs": [q]})
    assert lines[-3:] == ["Seed 0, shipped against before O22: scored answers not identical (1), framing and order "
                          "shifts identical (1 tests);", "what the writer would be shown differs in: arms, "
                          "framing_flip.", ""]


def test_a_long_list_of_differing_fields_is_wrapped_at_120_characters():
    fields = [f".controls.results.framing_flip.offers.ref:probe/probe-1.field_{i}" for i in range(12)]
    p = {"seed": 0, "code": "shipped", "exit": 5, "missed": None, "writer_data": True, "writer_key": "k",
         "answers_equal": 0, "answers_common": 1, "answers_median_diff": 0.1, "answers_max_diff": 0.1, "tests": 1,
         "verdicts_equal_t": 1, "verdicts_equal_old": 1, "bounds_max_diff_t": 0.0, "bounds_max_diff_old": 0.0,
         "differ": {"arms": [], "pairwise": [], "claims": [], "controls": fields}}
    lines = ct.render_d({"replays": [], "probes": [p]})
    start = next(i for i, x in enumerate(lines) if x.startswith("- seed 0, shipped, controls: "))
    block = lines[start:lines.index("", start)]
    assert len(block) > 1 and all(len(x) <= 120 for x in lines)
    assert all(x.startswith("  ") for x in block[1:])
    assert " ".join(x.strip() for x in block).split(": ", 1)[1].split(", ") == [
        f.removeprefix(".controls.results.") for f in fields]
