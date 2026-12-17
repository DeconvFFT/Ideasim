"""scripts/control_impact.py makes the evidence for the report's "could this shift change a conclusion?" line:
the lines of saved runs, and the check that the gate is what it was at a base commit. These tests hold that the check
can fail, and that a saved run is read as the shipped controls judged it. Only the Claude call is mocked (MockSim)."""
import copy
import json
import sys
from pathlib import Path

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
