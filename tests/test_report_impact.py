"""A run's report says, for each failed framing or order test, whether its shift could change the ranking or a verdict
(owner decision O23). The t interval alone still decides pass or fail. Only the Claude call is mocked (MockSim)."""
import copy
import html
import json
import sys
from pathlib import Path

import pytest

from ideasim import gateway as g, judge, report, run as run_mod, sim, web

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import control_rules_experiment as exp  # noqa: E402

QUESTION = "could this change the ranking or a verdict?"


class Prompts(sim.MockSim):
    """The mock, keeping what each role was sent."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.prompts = {}

    def __call__(self, req):
        self.prompts.setdefault(req.role, []).append(req.prompt)
        return super().__call__(req)


def _run(tmp_path, per_segment=15, seed=3001, **bias):
    """The mid-scale mock idea, whose arms sit where a real run's do (about 3.2 and 2.6)."""
    backend = Prompts(sampling_noise=0.15, **bias)
    cfg = run_mod.RunConfig(idea_path=Path(exp.MID_SCALE), out_dir=tmp_path, seed=seed, per_segment=per_segment,
                            grounding_path=ROOT / "fixtures" / "grounding" / "demo_population.csv", controls=True,
                            references_dir=ROOT / "fixtures" / "reference")
    res = run_mod.run(cfg, g.Gateway(backend=backend, budget=g.Budget(usd=50.0)))
    return res.report, (res.out_dir / "report.md").read_text(), backend.prompts


@pytest.fixture(scope="module")
def biased(tmp_path_factory):
    """45 personas, a 0.1 order bias: both order tests fail. The top offer's interval reaches half its lead; the
    probe's does not reach the nearest change of any offer."""
    return _run(tmp_path_factory.mktemp("biased"), order_sensitive=0.1)


def _lines(md):
    return [ln for ln in md.splitlines() if QUESTION in ln]


def test_each_failed_test_gets_one_line_under_its_control_with_the_answer_and_its_numbers(biased):
    rep, md, _ = biased
    assert rep["controls"]["results"]["order_wording"]["passed"] is False
    got = {e["target"]: e for e in rep["control_impact"]}
    assert set(got) == {"self-serve", "ref:probe/probe-1"} and len(rep["control_impact"]) == 2
    assert got["self-serve"]["could_change"] is True and got["ref:probe/probe-1"]["could_change"] is False
    for e in got.values():
        assert e["control"] == "order_wording" and e["nearest"]["change"] == "order"
        assert e["could_change"] is (abs(e["far_bound"]) >= e["nearest"]["at"])
    lines = md.splitlines()
    at = next(i for i, ln in enumerate(lines) if ln.startswith("- order_wording: FAIL."))
    probe, top = lines[at + 1], lines[at + 2]
    assert probe.startswith(f"- order_wording, ref:probe/probe-1, reversed order and reworded questions: {QUESTION} "
                            "No. The shift is ")
    assert probe.endswith("so the nearest change of any offer counts. The control still fails.")
    assert top.startswith(f"- order_wording, self-serve, reversed order and reworded questions: {QUESTION} Yes. ")
    assert "self-serve and done-for-you swap ranks" in top and "half of their" in top
    assert _lines(md) == [probe, top]


def test_the_line_is_a_list_item_on_the_local_page(biased):
    _, md, _ = biased
    page = web.render_markdown(md)
    assert len(_lines(md)) == 2
    for ln in _lines(md):
        assert f"<li>{html.escape(ln[2:], quote=True)}</li>" in page


def test_a_run_whose_tests_all_pass_has_no_such_line(tmp_path):
    rep, md, _ = _run(tmp_path)
    assert rep["controls"]["passed"] is True
    assert rep["control_impact"] == [] and _lines(md) == []


def test_the_gate_does_not_read_the_answer(biased):
    """Pass or fail, the flags and the status are the same whatever the lines say, or with none."""
    rep = biased[0]
    assert rep["controls"]["passed"] is False and "control failed: order_wording" in rep["flags"]
    variants = [[], [dict(e, could_change=False) for e in rep["control_impact"]],
                [dict(e, could_change=True) for e in rep["control_impact"]]]
    for impact in variants:
        other = copy.deepcopy(rep)
        other["control_impact"] = impact
        report.finalise(other)
        assert (other["flags"], other["status"]) == (rep["flags"], rep["status"])
        assert judge.code_checks(other) == judge.code_checks(rep) == {"controls_passed": False,
                                                                      "caveats_present": True}


def test_the_writer_is_sent_what_it_was_sent_before(biased):
    """The summary may hold only numbers that are in a claim, and these numbers are in none."""
    rep, _, prompts = biased
    (sent,) = prompts["writer"]
    assert QUESTION not in sent and "control_impact" not in sent and "could_change" not in sent
    data = json.loads(sent.split("<data>\n")[1].split("\n</data>")[0])
    assert set(data) == {"arms", "pairwise", "claims", "controls"} and data["controls"] == rep["controls"]


def test_both_judges_read_the_lines_the_owner_reads(biased):
    _, md, prompts = biased
    assert len(_lines(md)) == 2
    for role in ("judge", "judge_b"):
        (sent,) = prompts[role]
        for ln in _lines(md):
            assert ln in sent


def test_a_gap_that_is_not_clear_gives_a_yes_where_the_measured_margin_would_have_said_no(tmp_path):
    """Seed 3022 at 15 personas: the report finds no clear difference between the two offers. The margin O23
    measured counted clear gaps only, so here it fell back to the distance from a reference median, about 1.6, and
    a shift of 0.68 with an interval to 1.03 would have read as unable to change anything."""
    rep, md, _ = _run(tmp_path, per_segment=5, seed=3022, sycophantic=0.3)
    (pair,) = rep["pairwise"]
    assert pair["clear"] is False
    got = {e["target"]: e for e in rep["control_impact"]}
    top = got["self-serve"]
    assert min(exp.margins_from_report(rep).values()) > abs(top["far_bound"]) > 1.0
    assert all(e["could_change"] for e in got.values())
    assert top["nearest"]["change"] == "clear" and top["nearest"]["at"] <= 0.05
    assert "not clear now, becomes clear" in md and "No clear difference between self-serve and done-for-you" in md


def test_a_report_saved_before_this_line_existed_renders_as_it_did(biased):
    rep = copy.deepcopy(biased[0])
    del rep["control_impact"]
    assert _lines(report.render_md(rep)) == []
    assert report.render_md(rep) == "\n".join(ln for ln in report.render_md(biased[0]).splitlines()
                                              if QUESTION not in ln) + "\n"
