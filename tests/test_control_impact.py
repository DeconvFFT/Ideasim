"""scripts/control_impact.py makes the evidence for the report's "could this shift change a conclusion?" line:
the lines of saved runs, and the check that the gate is what it was at a base commit. These tests hold that the check
can fail, and that a saved run is read as the shipped controls judged it. Only the Claude call is mocked (MockSim)."""
import copy
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import control_impact as ci  # noqa: E402

from ideasim import impact, judge  # noqa: E402


@pytest.fixture(scope="module")
def new():
    """What `observe` sees of one mock run with this checkout's code: 45 personas, a 0.1 order bias, two lines."""
    out = ci.mock_run("order", 0.1, 3001, ci.MID_SCALE, 15)
    assert len(out["report"]["control_impact"]) == 2
    return {**out, "checks": judge.code_checks(out["report"])}


def _base(new):
    """The same run as code without the line would have left it."""
    lines = {f"- {impact.line(e)}" for e in new["report"]["control_impact"]}
    base = copy.deepcopy(new)
    del base["report"]["control_impact"]
    base["md"] = ci._without(new["md"], lines)
    base["prompts"] = {role: [ci._without(p, lines) for p in ps] for role, ps in new["prompts"].items()}
    return base


def test_a_run_that_differs_only_by_the_new_lines_compares_as_the_same(new):
    assert ci.compare(_base(new), new) == ([], 2, 0)


def _passes(obs):
    obs["report"]["controls"]["results"]["order_wording"]["passed"] = True


def _other_writer_prompt(obs):
    obs["prompts"]["writer"][0] += " "


@pytest.mark.parametrize("change, named", [
    (_passes, "controls"),
    (lambda o: o["report"]["controls"].update(passed=True), "controls"),
    (lambda o: o["report"]["flags"].pop(), "flags"),
    (lambda o: o["report"].update(status="ok"), "status"),
    (lambda o: o["report"]["judge"].update(status="pass"), "judge"),
    (lambda o: o["checks"].update(controls_passed=True), "code checks"),
    (_other_writer_prompt, "writer prompt"),
    (lambda o: o["report"]["arms"][0].update(mean=1.0), "report.json"),
    (lambda o: o.update(md=o["md"].replace("CONTROLS: FAIL", "CONTROLS: PASS")), "report.md"),
    (lambda o: o["prompts"].update(judge=[o["prompts"]["judge"][0] + "x"]), "judge prompt"),
    (lambda o: o["prompts"].update(judge_b=[o["prompts"]["judge_b"][0] + "x"]), "judge_b prompt"),
])
def test_the_comparison_names_a_difference_in_the_gate_or_in_what_the_writer_and_judges_get(new, change, named):
    base = _base(new)
    change(base)
    diffs, _, _ = ci.compare(base, new)
    assert named in diffs


def test_a_closing_note_out_of_place_is_a_difference(new):
    """The note is there once when a test failed, and not at all when none did."""
    twice = copy.deepcopy(new)
    twice["md"] = twice["md"].replace(impact.NOTE, impact.NOTE + "\n\n" + impact.NOTE)
    assert "report.md does not hold the closing note once, and only with lines" in ci.compare(_base(new), twice)[0]
    calm = copy.deepcopy(_base(new))
    calm["report"]["control_impact"] = []
    stray = copy.deepcopy(calm)
    stray["md"] = stray["md"].replace("\n## Judge\n", f"\n{impact.NOTE}\n\n## Judge\n")
    assert "report.md does not hold the closing note once, and only with lines" in ci.compare(calm, stray)[0]


def test_a_failed_test_without_its_line_is_a_difference(new):
    short = copy.deepcopy(new)
    gone = short["report"]["control_impact"].pop()
    short["md"] = ci._without(short["md"], {f"- {impact.line(gone)}"})
    diffs, n, _ = ci.compare(_base(new), short)
    assert n == 1 and "2 failed framing or order tests but 1 lines" in diffs


def test_a_saved_run_is_read_with_the_results_its_own_controls_gave(tmp_path):
    """controls_offline's tests on the saved answers, put back in the report's shape, are the framing and order
    results the run itself made (which also hold the re-run noise). So a run saved under an older rule is shown as
    the shipped controls would have judged it."""
    from ideasim import gateway as g, run as run_mod, sim
    cfg = run_mod.RunConfig(idea_path=ROOT / ci.MID_SCALE, out_dir=tmp_path / "seed-3001", seed=3001, per_segment=15,
                            grounding_path=ROOT / "fixtures" / "grounding" / "demo_population.csv", controls=True,
                            judge=False, references_dir=ROOT / "fixtures" / "reference")
    gw = g.Gateway(backend=sim.MockSim(sampling_noise=0.15, order_sensitive=0.1), budget=g.Budget(usd=50.0))
    rep = json.loads(json.dumps(run_mod.run(cfg, gw).report))
    saved, as_shipped = ci.saved_report(tmp_path / "seed-3001")
    assert saved == rep
    for control in ("framing_flip", "order_wording"):
        own = copy.deepcopy(rep["controls"]["results"][control])
        for info in own["offers"].values():
            del info["rerun_noise"]
        assert as_shipped["controls"]["results"][control] == own
    assert as_shipped["controls"]["passed"] is rep["controls"]["passed"] is False
    assert impact.of_report(as_shipped) == rep["control_impact"]


def _scores(means, n=40, seed=0):
    """Per-persona scores with exactly these means."""
    rng = np.random.default_rng(seed)
    out = {}
    for k, m in means.items():
        noise = rng.normal(0, 0.2, n)
        out[k] = m + noise - noise.mean()
    return out


def _saved(arms, good=2.4065, bad=2.117):
    return {"arms": [{"arm": k} for k in arms], "seed": 1,
            "controls": {"results": {"known_bad_reference": {"good_median": good, "bad_median": bad}}}}


def test_the_check_on_saved_answers_reads_the_other_offer_s_verdict_when_it_moves_the_other_way():
    """Real seed 1's means and medians: done-for-you is 0.2406 above the known-good median. Self-serve tested at
    0.2153 changes nothing; at 0.255, done-for-you moved as far the other way turns NO."""
    arms = _scores({"self-serve": 3.3081, "done-for-you": 2.6471})
    rep, held = _saved(arms), {"self-serve"}
    before = ci.saved_statements(rep, arms, held, 0.0)
    assert "done-for-you's verdict" in before
    assert ci._changed(before, ci.saved_statements(rep, arms, held, 0.2153)) == []
    changed = ci._changed(before, ci.saved_statements(rep, arms, held, 0.255))
    assert any(c.startswith("done-for-you's verdict, done-for-you down: LEAN YES -> NO") for c in changed), changed


def test_the_check_on_saved_answers_reads_a_gap_between_two_other_offers_when_one_of_them_moves():
    """b and c are 0.05 apart (95% interval about -0.04 to +0.14) and a is far above both: a tested at 0.1, with b or
    c moving as far the other way, swaps b and c; at 0.01 nothing changes."""
    arms = _scores({"a": 3.0, "b": 2.4, "c": 2.35})
    rep = _saved(arms, good=10.0, bad=-10.0)
    before = ci.saved_statements(rep, arms, {"a"}, 0.0)
    assert ci._changed(before, ci.saved_statements(rep, arms, {"a"}, 0.01)) == []
    changed = ci._changed(before, ci.saved_statements(rep, arms, {"a"}, 0.1))
    assert any(c.startswith("b over c") and "-> c ranks first" in c for c in changed), changed


SEED2_NEAR = {"at": 0.1347, "change": "verdict", "offers": ["done-for-you"], "mean": 2.5018, "median": "known-good",
              "value": 2.3671, "other_way": "done-for-you"}


def _seed2_line(near):
    """Real seed 2's own-framing line on self-serve, with its nearest limit `near`."""
    return impact.line({"control": "framing_flip", "test": "own framing", "target": "self-serve", "shift": -0.16,
                        "far_bound": -0.29, "level": 0.9875, "could_change": True,
                        "nearest": {k: impact.r2(v) if k in impact.SHOWN else v for k, v in near.items()}})


def test_the_check_on_saved_answers_moves_the_offer_a_line_names_the_way_the_line_states():
    """Real seed 2's means and medians: self-serve's own-framing line names done-for-you's verdict at 0.1347. Moved
    just past that toward the known-good median (down), done-for-you's LEAN YES turns NO, and the line states that
    move. Short of it, nothing turns."""
    arms = _scores({"self-serve": 3.1905, "done-for-you": 2.5018})
    rep = _saved(arms, good=2.3671, bad=1.8797)
    text = _seed2_line(SEED2_NEAR)
    ok, reads = ci.named_move(rep, arms, SEED2_NEAR, text, 0.1349)
    assert ok and any("done-for-you down" in r and "LEAN YES -> NO" in r for r in reads), reads
    assert not ci.named_move(rep, arms, SEED2_NEAR, text, 0.13)[0]


def test_the_check_on_saved_answers_fails_a_line_that_states_another_move():
    """Repair round 1's words, done-for-you moving "the other way" (against self-serve's negative shift: up), state a
    move that changes nothing, so the check disagrees with that line even where the statement does change."""
    arms = _scores({"self-serve": 3.1905, "done-for-you": 2.5018})
    rep = _saved(arms, good=2.3671, bad=1.8797)
    old = ("framing_flip, self-serve, own framing: could this shift change a conclusion? Yes. The shift is -0.16, and "
           "-0.29 at the far end of its 98.75% interval. That reaches 0.13, where done-for-you's verdict changes if "
           "its score moves that far the other way (mean 2.50, known-good median 2.37).")
    ok, reads = ci.named_move(rep, arms, SEED2_NEAR, old, 0.1349)
    assert not ok and any("the line does not state this move" in r for r in reads), reads


def test_the_check_on_saved_answers_moves_one_other_offer_alone_for_a_gap_between_two_others():
    """b and c are 0.05 apart and a, tested, is far above both: the line names b alone moving 0.05, which swaps b and
    c one way and not the other."""
    arms = _scores({"a": 3.0, "b": 2.4, "c": 2.35})
    rep = _saved(arms, good=10.0, bad=-10.0)
    near = {"at": 0.05, "change": "order", "offers": ["b", "c"], "gap": 0.05, "clear": False, "other_way": "b"}
    text = impact.line({"control": "order_wording", "test": "reversed order and reworded questions", "target": "a",
                        "shift": 0.06, "far_bound": 0.1, "level": 0.975, "could_change": True, "nearest": near})
    ok, reads = ci.named_move(rep, arms, near, text, 0.0502)
    assert ok and any("c ranks first" in r for r in reads), reads


def test_the_check_on_saved_answers_reads_a_swapped_pair_s_clarity_with_the_new_leader_first():
    """x leads y by 1.0. Moved 1.0 each the opposite way, y leads by 1.0 with an interval well above 0: report.build,
    ranking y first, would call that gap clear. Real seed 1's probe check at 0.4078 is such a case (done-for-you
    first by 0.1546, 95% CI -0.2807 to -0.0285)."""
    arms = _scores({"x": 3.0, "y": 2.0})
    rep = _saved(arms, good=10.0, bad=-10.0)
    after = ci.saved_statements(rep, arms, {"x"}, 1.0)
    assert after["x over y, x down and y the other way"].startswith("y ranks first, clear ["), after
