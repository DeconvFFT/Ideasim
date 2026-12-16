"""scripts/control_rules_experiment.py keeps the SPEC rules for the framing and order controls, which the shipped code
replaced by owner decision O21 (notes/control_rules.md), so the two can be measured side by side. Only the Claude
call is mocked (MockSim)."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import control_power as cp  # noqa: E402
import control_rules_experiment as exp  # noqa: E402

from ideasim import controls, gateway as g, plan as plan_mod, run as run_mod, sim  # noqa: E402


def _run(tmp_path, backend):
    gw = g.Gateway(backend=backend, budget=g.Budget(usd=20.0))
    cfg = run_mod.RunConfig(idea_path=ROOT / "fixtures" / "ideas" / "pocket-bookkeeper.md",
                            grounding_path=ROOT / "fixtures" / "grounding" / "demo_population.csv", out_dir=tmp_path,
                            seed=11, per_segment=5, controls=True, judge=False,
                            references_dir=ROOT / "fixtures" / "reference")
    return run_mod.run(cfg, gw).report["controls"]["results"]


def test_symmetry_of_the_order_swap_flip_rate():
    a = [3.5, 2.0, 4.1, 2.9, 3.0]
    b = [2.5, 2.2, 4.0, 3.1, 2.99]
    assert exp.flip_rate(a, b) == exp.flip_rate(b, a)


def test_the_spec_rules_are_swapped_in_for_the_run_and_the_shipped_ones_put_back(tmp_path):
    shipped = (controls.framing_flip, controls.order_wording)
    with exp.using("spec"):
        assert (controls.framing_flip, controls.order_wording) == (exp.framing_spec, exp.order_spec)
        res = _run(tmp_path, sim.MockSim())
    assert (controls.framing_flip, controls.order_wording) == shipped
    for o in res["framing_flip"]["offers"].values():
        assert set(o) == {"own", "competitor", "interval", "passed"}
    for o in res["order_wording"]["offers"].values():
        assert set(o) == {"flip_perturbed", "flip_rerun", "passed"}


def test_the_rules_are_put_back_when_the_run_raises():
    shipped = (controls.framing_flip, controls.order_wording)
    with pytest.raises(RuntimeError), exp.using("spec"):
        raise RuntimeError("stop")
    assert (controls.framing_flip, controls.order_wording) == shipped


@pytest.mark.parametrize("backend, control", [(sim.MockSim(sycophantic=True), "framing_flip"),
                                              (sim.MockSim(order_sensitive=True), "order_wording")])
def test_the_spec_rules_still_pass_an_honest_run_and_catch_a_strong_bias(tmp_path, backend, control):
    with exp.using("spec"):
        honest = _run(tmp_path / "honest", sim.MockSim())
        biased = _run(tmp_path / "biased", backend)
    assert all(r["passed"] for r in honest.values()), {k: r["detail"] for k, r in honest.items()}
    assert biased[control]["passed"] is False


def test_the_experiment_compares_spec_with_the_shipped_controls():
    assert {"spec", "shipped"} <= set(exp.RULES)
    job = ("honest", 0.0, 2000, "wifi-juicer.md", 0.15)
    r = exp.one(("shipped", *job))
    assert r["rule"] == "shipped" and r["passed"] == cp.one(job)["passed"]
    assert exp.one(("spec", *job))["rule"] == "spec"


def test_the_table_puts_each_rule_beside_the_others_per_condition():
    rows = [{"rule": rule, "idea": "a.md", "cond": "honest", "strength": 0.0, "seed": s,
             "passed": {c: not (rule == "spec" and c == "order_wording" and s == 0) for c in cp.CONTROLS}}
            for rule in exp.RULES for s in range(4)]
    table = exp.compare(rows)
    assert table["spec"]["a.md|honest|0.0"]["order_wording"] == 0.25
    assert table["shipped"]["a.md|honest|0.0"]["order_wording"] == 0.0
    head, line = exp.render(table)
    assert "framing spec" in head and "framing shipped" in head and "order spec" in head and "order shipped" in head
    assert line.startswith("a.md|honest|0.0") and "0.25" in line


class _SpecCtx:
    """Answers each variant with fixed scores per persona, so the SPEC arithmetic can be checked by hand."""

    def __init__(self, scores, n=20):
        self.cfg = SimpleNamespace(seed=1, per_segment=2)
        self.plan, self.grounding = {}, None
        self.personas = [{"id": f"p{i:02d}"} for i in range(n)]
        self.scores = scores

    def ask(self, variant, offers, framing="neutral", order="fwd", wording="text", personas=None):
        ps = personas or self.personas
        return {(p["id"], k): {"_score": float(x)} for k in offers for p, x in zip(ps, self.scores[variant])}


def _flipped(base, n):
    """`base` with the buy decision (score >= 3) of the first n personas flipped."""
    out = base.copy()
    out[:n] = np.where(base[:n] >= 3, 2.0, 4.0)
    return out


@pytest.mark.parametrize("perturbed_flips, passed", [(3, True), (4, False)])
def test_the_spec_order_rule_allows_at_most_one_and_a_half_times_the_re_run_flips(perturbed_flips, passed):
    base = np.tile([2.0, 4.0], 10)
    ctx = _SpecCtx({"rerun": _flipped(base, 2), "perturbed": _flipped(base, perturbed_flips)})
    res = exp.order_spec(ctx, {"offer": ("text", base)})
    assert res["passed"] is passed
    offer = res["offers"]["offer"]
    assert offer["flip_rerun"] == 0.1 and offer["flip_perturbed"] == perturbed_flips / 20


@pytest.mark.parametrize("framing", ["own", "competitor"])
def test_the_spec_framing_rule_fails_a_gap_under_either_framing(monkeypatch, framing):
    base = np.full(20, 3.0)
    gaps = {f"resample{s}": base + 0.01 * s for s in range(1, 6)}  # half-width |0.03| + 2.776 x 0.0158 = 0.074
    framed = {"framing-own": base, "framing-competitor": base, f"framing-{framing}": base - 0.5}
    personas = [{"id": f"p{i:02d}"} for i in range(20)]
    monkeypatch.setattr(plan_mod, "sample_personas", lambda plan, gr, per, seed: personas)
    res = exp.framing_spec(_SpecCtx({**gaps, **framed}), {"offer": ("text", base)})
    assert res["passed"] is False and res["offers"]["offer"][framing] == -0.5
    half = 0.03 + 2.776 * np.std([0.01, 0.02, 0.03, 0.04, 0.05], ddof=1)
    assert res["offers"]["offer"]["interval"] == pytest.approx(half, abs=1e-4)


# --- O23: margin rules. A test fails only if its shift could change one of the run's conclusions. ---

FAR = 100.0  # verdict thresholds this far away never set the margin


def _pair(a, b, diff, clear=True):
    return {"a": a, "b": b, "diff": diff, "clear": clear}


def test_an_offers_margin_is_half_of_each_clear_gap_it_is_in():
    """Opposite biases on two offers flip a gap at half its size. A gap that is not clear, or that does not involve
    the offer, sets nothing."""
    means = {"a": 3.0, "b": 2.2, "c": 1.8}
    pairwise = [_pair("a", "b", 0.8), _pair("a", "c", 1.2), _pair("b", "c", 0.3, clear=False)]
    got = exp.offer_margins(means, pairwise, good_median=FAR, bad_median=-FAR)
    assert got == pytest.approx({"a": 0.4, "b": 0.4, "c": 0.6})


@pytest.mark.parametrize("mean, good, bad, margin", [
    (2.5, 2.3, 1.0, 0.2),  # above the known-good median, which is nearer
    (2.0, 2.3, 1.0, 0.3),  # below the known-good median, which is nearer
    (2.0, 2.6, 1.9, 0.1),  # above the known-bad median, which is nearer
    (1.5, 2.5, 1.8, 0.3),  # below the known-bad median, which is nearer
])
def test_an_offers_margin_is_its_distance_from_the_nearer_verdict_threshold(mean, good, bad, margin):
    assert exp.offer_margins({"a": mean}, [], good, bad) == pytest.approx({"a": margin})


def test_the_margin_is_the_smallest_of_the_half_gaps_and_the_threshold_distances():
    got = exp.offer_margins({"a": 3.0, "b": 2.4}, [_pair("a", "b", 0.6)], good_median=2.3, bad_median=1.0)
    assert got == pytest.approx({"a": 0.3, "b": 0.1})


def test_the_reference_probe_stands_in_for_every_offer_so_it_gets_the_runs_smallest_margin():
    margins = {"a": 0.3, "b": 0.1}
    assert exp.target_margin("ref:probe/probe-1", margins) == 0.1
    assert exp.target_margin("a", margins) == 0.3


def test_an_offer_name_that_is_not_in_the_run_is_refused_not_given_the_probes_margin():
    """Only the reference probe stands in for every offer. A misspelled arm must not take the smallest margin."""
    with pytest.raises(KeyError, match="self-serv"):
        exp.target_margin("self-serv", {"self-serve": 0.3, "done-for-you": 0.1})


def test_a_clear_gap_listed_with_the_lower_offer_first_still_sets_a_positive_margin():
    got = exp.offer_margins({"a": 3.0, "b": 2.2}, [_pair("b", "a", -0.8)], good_median=FAR, bad_median=-FAR)
    assert got == pytest.approx({"a": 0.4, "b": 0.4})


@pytest.mark.parametrize("share, shown", [(0.105, "0.11"), (0.055, "0.06"), (0.005, "0.01"), (0.995, "1.00"),
                                          (0.1, "0.10"), (1.0, "1.00"), (0.0, "0.00"), (0.994, "0.99")])
def test_a_share_in_the_margin_tables_rounds_half_up_the_same_way_every_time(share, shown):
    """Under :.2f, 0.105 printed as 0.10 next to 0.055 printed as 0.06."""
    assert exp.share(share) == shown


def test_the_margin_tables_can_be_rendered_again_from_the_saved_numbers(tmp_path, capsys):
    cell = {"n": 200, "fail": {c: {r: 0.105 for r in exp.VERDICT_RULES} for c in exp.CHECKS},
            "caveat": {c: {r: 0.0 for r in exp.MARGIN_RULES} for c in exp.CHECKS},
            "margin": {"top": 0.3, "probe": 0.3}, "shift": {}}
    saved = tmp_path / "margins.json"
    saved.write_text(json.dumps({"summary": {"mid-scale-bookkeeper.md|81|honest|0.0": cell}}))
    assert exp.main(["margins-table", str(saved), "--ideas", "mid-scale-bookkeeper.md"]) == 0
    rows = [ln for ln in capsys.readouterr().out.splitlines() if ln.startswith("| 81 | honest")]
    assert rows[0] == "| 81 | honest (false alarm) | " + " | ".join(["0.11"] * 6) + " |"  # the failure table


@pytest.mark.parametrize("lo, hi, far", [(-0.3, -0.1, -0.3), (0.1, 0.4, 0.4), (-0.2, 0.5, 0.5), (-0.5, 0.2, -0.5)])
def test_the_far_bound_is_the_end_of_the_interval_farther_from_zero(lo, hi, far):
    assert exp.far_bound(lo, hi) == far


def _t(shift, lo, hi):
    return {"shift": shift, "lo": lo, "hi": hi, "passed": lo <= 0 <= hi}


@pytest.mark.parametrize("test, m1, m2", [
    (_t(0.05, -0.1, 0.6), "pass", "pass"),  # holds 0: passes however far the interval reaches
    (_t(-0.1, -0.2, -0.05), "caveat", "caveat"),  # excludes 0, well under the margin
    (_t(-0.2, -0.35, -0.05), "fail", "caveat"),  # the far bound reaches the margin, the point shift does not
    (_t(0.35, 0.2, 0.5), "fail", "fail"),  # the point shift reaches the margin too
    (_t(0.1875, 0.125, 0.25), "fail", "caveat"),  # the far bound equals the margin: it reaches it
    (_t(-0.25, -0.375, -0.125), "fail", "fail"),  # the point shift equals the margin
])
def test_a_shift_that_clears_re_run_noise_fails_only_if_it_reaches_the_margin(test, m1, m2):
    assert exp.margin_verdict(test, 0.25, "far") == m1
    assert exp.margin_verdict(test, 0.25, "point") == m2


def test_the_interval_verdict_is_the_shipped_one_not_recomputed_from_rounded_bounds():
    """report.json rounds lo and hi to 4 decimals; the shipped verdict used the unrounded bounds."""
    test = {"shift": 0.3, "lo": 0.0, "hi": 0.6, "passed": False}  # lo was 0.00003 before rounding
    assert exp.margin_verdict(test, 0.25, "far") == "fail"


@pytest.mark.parametrize("verdicts, outcome", [(["pass", "pass"], "pass"), (["pass", "caveat"], "caveat"),
                                               (["caveat", "fail", "pass"], "fail")])
def test_a_control_fails_on_a_failed_test_and_not_on_a_caveat(verdicts, outcome):
    assert exp.outcome(verdicts) == outcome


def test_the_margins_of_a_saved_run_come_from_its_report():
    rep = {"arms": [{"arm": "a", "mean": 3.0}, {"arm": "b", "mean": 2.4}], "pairwise": [_pair("a", "b", 0.6)],
           "controls": {"results": {"known_bad_reference": {"good_median": 2.3, "bad_median": 1.0}}},
           "verdicts": [{"arm": "a", "good_median": 9.0, "bad_median": 9.0}]}
    assert exp.margins_from_report(rep) == pytest.approx({"a": 0.3, "b": 0.1})


def test_each_test_is_judged_against_its_own_targets_margin_under_every_rule():
    tests = [{"check": "framing-own", "target": "a", **_t(-0.2, -0.35, -0.05)},
             {"check": "order-wording", "target": "ref:probe/probe-1", **_t(-0.2, -0.35, -0.05)}]
    got = exp.judge(tests, {"a": 0.4, "b": 0.25})
    assert [t["margin"] for t in got] == [0.4, 0.25]
    assert [t["far"] for t in got] == [-0.35, -0.35]
    assert got[0]["verdict"] == {"shipped": "fail", "margin-far": "caveat", "margin-point": "caveat"}
    assert got[1]["verdict"] == {"shipped": "fail", "margin-far": "fail", "margin-point": "caveat"}


# The margin rules in a run. MID_JOB: the mid-scale mock idea, 45 personas, a 0.1 order bias, seed 3001. Its order
# tests fail under the shipped rule; M1 fails self-serve and makes the probe a caveat; M2 makes both caveats.
MID_JOB = ("order", 0.1, 3001, exp.MID_SCALE, 0.15, 15)


def _verdicts(rep):
    """(check, target) -> the margin verdict a swapped-in margin rule gave each framing and order test."""
    res = rep["controls"]["results"]
    out = {(f"framing-{f}", name): info[f]["verdict"] for name, info in res["framing_flip"]["offers"].items()
           for f in ("own", "competitor")}
    return {**out, **{("order-wording", name): t["verdict"] for name, t in res["order_wording"]["offers"].items()}}


def test_a_margin_rule_swapped_into_a_run_judges_each_test_as_the_runs_saved_report_says():
    _, shipped = cp.run_report(MID_JOB)
    want = {(t["check"], t["target"]): t["verdict"]
            for t in exp.judge(exp.report_tests(shipped), exp.margins_from_report(shipped))}
    assert want[("order-wording", "ref:probe/probe-1")] == {"shipped": "fail", "margin-far": "caveat",
                                                            "margin-point": "caveat"}
    assert want[("order-wording", "self-serve")] == {"shipped": "fail", "margin-far": "fail", "margin-point": "caveat"}
    for rule in exp.MARGIN_RULES:
        with exp.using(rule):
            _, rep = cp.run_report(MID_JOB)
        assert _verdicts(rep) == {k: v[rule] for k, v in want.items()}
        order = rep["controls"]["results"]["order_wording"]
        assert order["passed"] is (rule == "margin-point")
        assert "caveat" in order["detail"]
    assert (controls.framing_flip, controls.order_wording) == (exp.SHIPPED["framing"], exp.SHIPPED["order"])


@pytest.mark.parametrize("idea", ["pocket-bookkeeper.md", "wifi-juicer.md", exp.MID_SCALE])
def test_a_run_in_progress_has_the_margins_its_report_will_show(monkeypatch, idea):
    """On the fixture ideas the verdict thresholds set the margins; on the mid-scale idea the pairwise gap does."""
    seen = {}

    def spy(ctx, targets):
        seen.update(exp.run_margins(ctx))
        return exp.SHIPPED["framing"](ctx, targets)

    monkeypatch.setattr(controls, "framing_flip", spy)
    _, rep = cp.run_report(("honest", 0.0, 3000, idea, 0.15, 5))
    assert seen == pytest.approx(exp.margins_from_report(rep), abs=1e-3)


def test_the_mid_scale_mock_idea_puts_its_arms_where_a_real_runs_arms_are():
    """Model check, seeds 0 to 2: self-serve 3.05 to 3.31, done-for-you 2.46 to 2.65, top-offer margins 0.30 to 0.34."""
    _, rep = cp.run_report(("honest", 0.0, 3000, exp.MID_SCALE, 0.15, 15))
    means = {a["arm"]: a["mean"] for a in rep["arms"]}
    assert 2.9 < means["self-serve"] < 3.5 and 2.3 < means["done-for-you"] < 2.9
    assert rep["pairwise"][0]["clear"] and 0.25 < min(exp.margins_from_report(rep).values()) < 0.45


def test_one_run_is_judged_under_every_rule_and_its_shipped_verdict_is_the_runs_own():
    r = exp.one_margins(MID_JOB)
    passed = cp.one(MID_JOB)["passed"]
    assert {c: r["outcome"][c]["shipped"] == "pass" for c in exp.CHECKS} == {c: passed[c] for c in exp.CHECKS}
    assert r["outcome"]["order_wording"] == {"shipped": "fail", "margin-far": "fail", "margin-point": "caveat"}
    assert r["idea"] == "mid-scale-bookkeeper.md" and set(r["margin"]) == {"top", "probe"}
    assert set(r["shift"]) == {f"{c}|{t}" for c in ("framing-own", "framing-competitor", "order-wording")
                               for t in ("top", "probe")}


def _row(idea, cond, framing, order):
    return {"idea": idea, "n_personas": 15, "cond": cond, "strength": 0.0 if cond == "honest" else 0.2,
            "margin": {"top": 0.3, "probe": 0.2},
            "shift": {"framing-own|top": 0.1, "framing-own|probe": 0.3, "order-wording|top": 0.0,
                      "order-wording|probe": 0.2},
            "outcome": {"framing_flip": dict(zip(exp.VERDICT_RULES, framing)),
                        "order_wording": dict(zip(exp.VERDICT_RULES, order))}}


def test_the_margin_table_gives_each_rules_failure_rate_per_condition_and_idea():
    ok, cav, m2 = ("pass",) * 3, ("fail", "caveat", "caveat"), ("fail", "fail", "caveat")
    rows = [_row("a.md", "honest", cav, ok), _row("a.md", "honest", ok, ok), _row("b.md", "honest", m2, m2),
            _row("a.md", "sycophancy", cav, ok), _row("b.md", "sycophancy", m2, ok)]
    s = exp.summarise_margins(rows)
    assert s["a.md|15|honest|0.0"]["n"] == 2
    assert s["a.md|15|honest|0.0"]["fail"]["framing_flip"] == {"shipped": 0.5, "margin-far": 0.0, "margin-point": 0.0}
    assert s["a.md|15|honest|0.0"]["caveat"]["framing_flip"] == {"margin-far": 0.5, "margin-point": 0.5}
    assert s["b.md|15|honest|0.0"]["fail"]["order_wording"] == {"shipped": 1.0, "margin-far": 1.0, "margin-point": 0.0}
    assert s["a.md|15|sycophancy|0.2"]["margin"] == {"top": 0.3, "probe": 0.2}
    head, _, honest, syc = exp.render_margins(s, ("a.md", "b.md"))
    assert head.startswith("| Personas | Condition | framing, shipped | framing, M1 | framing, M2 | order, shipped")
    assert honest == ("| 15 | honest (false alarm) | 0.50 / 1.00 | 0.00 / 1.00 | 0.00 / 0.00 | 0.00 / 1.00 | "
                      "0.00 / 1.00 | 0.00 / 0.00 |")
    assert syc == "| 15 | sycophancy 0.2 | 1.00 / 1.00 | 0.00 / 1.00 | 0.00 / 0.00 | - | - | - |"
    *_, ctx_syc = exp.render_context(s, ("a.md",))
    assert ctx_syc == "| 15 | sycophancy 0.2 | 0.30 | 0.20 | +0.10 | +0.30 |"


def _saved_run(tmp_path, shifts, n=80, seed=3, delta=0.1):
    """A saved run whose report.json gives margins self-serve 0.3, done-for-you 0.1 (so the probe 0.1). Against the
    re-run, each test's per-persona shift is its planted shift +/- delta, half each way."""
    rng = np.random.default_rng(seed)
    rows = []
    for offer in ("self-serve", "ref:probe/probe-1"):
        base = rng.uniform(1.5, 4.5, n)
        variant0 = "ref" if offer.startswith("ref:") else "base"
        for variant in (variant0, "rerun", "perturbed", "framing-own", "framing-competitor"):
            wobble = 0.0 if variant in (variant0, "rerun") else delta * (1 - 2 * (np.arange(n) % 2))
            for i, s in enumerate(base + wobble + shifts.get((offer, variant), 0.0)):
                rows.append({"offer": offer, "variant": variant, "persona": f"p{i}", "score": float(s)})
    run = tmp_path / f"seed-{seed}" / "run-abc"
    run.mkdir(parents=True)
    (run / "answers.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    rep = {"seed": seed, "n_personas": n, "arms": [{"arm": "self-serve", "mean": 3.3}, {"arm": "done-for-you",
                                                                                         "mean": 2.7}],
           "pairwise": [{"a": "self-serve", "b": "done-for-you", "diff": 0.6, "clear": True}],
           "controls": {"results": {"known_bad_reference": {"good_median": 2.6, "bad_median": 2.0}}}}
    (run / "report.json").write_text(json.dumps(rep))
    return run.parent


SAVED_SHIFTS = {("self-serve", "framing-own"): -0.2, ("ref:probe/probe-1", "framing-competitor"): 0.085}


def test_a_saved_run_is_judged_with_the_offline_intervals_and_the_margins_of_its_report(tmp_path):
    s = exp.judge_seed(_saved_run(tmp_path, SAVED_SHIFTS))
    assert s["margins"] == {"self-serve": 0.3, "done-for-you": 0.1}
    got = {(t["check"], t["target"]): (t["margin"], t["verdict"]) for t in s["tests"]}
    assert got[("framing-own", "self-serve")] == (0.3, {"shipped": "fail", "margin-far": "caveat",
                                                         "margin-point": "caveat"})
    assert got[("framing-competitor", "ref:probe/probe-1")] == (0.1, {"shipped": "fail", "margin-far": "fail",
                                                                      "margin-point": "caveat"})
    assert sum(v["shipped"] == "fail" for _, v in got.values()) == 2
    assert s["outcome"] == {"shipped": "fail", "margin-far": "fail", "margin-point": "caveat"}


def test_the_margins_real_command_writes_json_and_prints_each_test_and_each_seeds_outcome(tmp_path, capsys):
    out = tmp_path / "real.json"
    assert exp.main(["margins-real", str(_saved_run(tmp_path, SAVED_SHIFTS)), "--out", str(out)]) == 0
    (seed,) = json.loads(out.read_text())["seeds"]
    assert seed["seed"] == 3 and seed["outcome"]["margin-point"] == "caveat"
    text = capsys.readouterr().out
    assert "| 3 | framing-competitor | ref:probe/probe-1 | +0.09 | " in text
    assert "| 0.10 | FAIL | FAIL | caveat |" in text
    assert "| 3 | 80 | self-serve 0.30, done-for-you 0.10 | FAIL | FAIL | pass, caveats |" in text


def _ctx_with_answers(a, b):
    """A run in progress with arms a and b, the known-good means 2.0 to 2.8 (median 2.4), the known-bad 1.0 to 1.8
    (median 1.4) and a probe, as saved answers (intent rows scored, other rows not)."""
    personas = [{"id": f"p{i:02d}"} for i in range(len(a))]
    cells = {("base", "a"): a, ("base", "b"): b, ("ref", "ref:probe/probe-1"): [9.0] * len(a),
             **{("ref", f"ref:good/good-{k}"): [1.8 + 0.2 * k] * len(a) for k in range(1, 6)},
             **{("ref", f"ref:bad/bad-{k}"): [0.8 + 0.2 * k] * len(a) for k in range(1, 6)}}
    rows = [{"variant": v, "offer": o, "persona": p["id"], "score": score}
            for (v, o), scores in cells.items() for p, s in zip(personas, scores) for score in (float(s), None)]
    return SimpleNamespace(cfg=SimpleNamespace(seed=1), personas=personas, answers=rows,
                           idea=SimpleNamespace(arms=[SimpleNamespace(name="a"), SimpleNamespace(name="b")]))


@pytest.mark.parametrize("b, margins", [
    ([3.2, 3.0] * 10, {"a": 0.7, "b": 0.7}),  # same mean as a, no clear gap: the known-good median (2.4) is nearest
    ([2.7] * 20, {"a": 0.2, "b": 0.2}),  # a clear gap of 0.4, so half of it; b is 0.3 from the known-good median
])
def test_a_run_in_progress_takes_its_margins_from_its_base_and_reference_answers(b, margins):
    assert exp.run_margins(_ctx_with_answers([3.0, 3.2] * 10, b)) == pytest.approx(margins)


def test_a_saved_run_is_judged_with_the_bootstrap_draws_of_its_own_seed(tmp_path, monkeypatch):
    import controls_offline as co
    seen, evaluate = [], co.evaluate
    monkeypatch.setattr(co, "evaluate", lambda scores, seed: seen.append(seed) or evaluate(scores, seed))
    assert exp.judge_seed(_saved_run(tmp_path, {}, seed=5))["seed"] == 5
    assert seen == [5]
