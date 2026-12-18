"""A run's report says, for each failed framing or order test, whether its shift could change a conclusion (owner
decision O23). The t interval alone still decides pass or fail. Only the Claude call is mocked (MockSim)."""
import copy
import json
import re
import sys
from pathlib import Path

import pytest

from ideasim import gateway as g, judge, report, run as run_mod, sim, web

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import control_rules_experiment as exp  # noqa: E402

QUESTION = "could change a result"
ANSWERS = ("**Yes, could change a result:** ", "**No, too small to change a result:** ")
OLD_NOTE = "A conclusion, for the lines above, is the ranking of the offers"
DETAIL = ("ref:probe/probe-1, reversed order and reworded questions: +0.18 against an identical re-run (97.5% CI +0.05 "
          "to +0.31), FAIL (order/wording effect); self-serve, reversed order and reworded questions: +0.37 against an "
          "identical re-run (97.5% CI +0.20 to +0.55), FAIL (order/wording effect)")
ROW = ("- order_wording: FAIL. **Yes, could change a result:** worst-case shift 0.55 points (self-serve). The ranking "
       "could flip: self-serve and done-for-you swap if they move 0.41 points in opposite directions (exceeded by "
       "0.14). self-serve's clear lead over done-for-you becomes no clear difference if they move 0.30 points in "
       f"opposite directions (exceeded by 0.25). Failed: {DETAIL}.")
FLAG = ("- Ranking could flip: order/wording worst-case shift 0.55 points, past the 0.41-point move that swaps "
        "self-serve and done-for-you (control failed: order_wording)")
OPENING = ("**Failed checks:** The order/wording shift could swap self-serve and done-for-you (worst case 0.55 points, "
           "past the 0.41-point move that does it).")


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
    """45 personas, a 0.1 order bias: both order tests fail. The lead of self-serve is clear, its interval starts at
    0.60 and the gap is 0.81: both far bounds reach 0.30, where the lead stops being clear, and the probe's (0.31)
    falls short of 0.41, where the ranks swap."""
    return _run(tmp_path_factory.mktemp("biased"), order_sensitive=0.1)


def _lines(md):
    """The control rows that carry an answer."""
    return [ln for ln in md.splitlines() if ln.startswith("- ") and any(a in ln for a in ANSWERS)]


def test_each_failed_control_gets_its_answer_right_after_its_fail_with_the_worst_case_and_its_numbers(biased):
    """Both order tests fail and both could change a result: the control's one answer speaks for the larger worst
    case, self-serve's, and its failed results follow it."""
    rep, md, _ = biased
    assert rep["controls"]["results"]["order_wording"]["passed"] is False
    got = {e["target"]: e for e in rep["control_impact"]}
    assert set(got) == {"self-serve", "ref:probe/probe-1"} and len(rep["control_impact"]) == 2
    assert all(e["could_change"] for e in got.values())
    for e in got.values():
        assert e["control"] == "order_wording" and e["nearest"]["change"] == "clear" and e["nearest"]["clear"]
        assert e["could_change"] is (abs(e["far_bound"]) >= e["nearest"]["at"])
    assert rep["controls"]["results"]["order_wording"]["detail"] == DETAIL
    assert _lines(md) == [ROW]
    lines = md.splitlines()
    assert FLAG in lines and "- control failed: order_wording" not in lines
    assert "control failed: order_wording" in rep["flags"] and not any(QUESTION in f for f in rep["flags"])


def test_the_summary_opens_with_the_answer_in_the_flag_s_numbers(biased):
    _, md, _ = biased
    assert f"\n## Summary\n\n{OPENING}\n\n" in md


def test_no_closing_sentence_follows_the_controls(biased):
    rep, md, _ = biased
    lines = md.splitlines()
    top = lines.index("## Controls")
    last = max(i for i, ln in enumerate(lines) if i > top and ln.startswith("- ") and "FAIL" in ln)
    assert lines[last] == ROW and lines[last + 1:last + 3] == ["", "## Judge"] and OLD_NOTE not in md


def test_a_no_sits_right_after_its_control_s_fail_and_says_once_it_is_too_small(biased):
    """Both intervals narrowed, the probe's to 0.10 to 0.20 and self-serve's to 0.10 to 0.15: short of 0.30, where the
    lead stops being clear. The answer speaks for the probe's, the larger."""
    from ideasim import impact
    rep = copy.deepcopy(biased[0])
    offers = rep["controls"]["results"]["order_wording"]["offers"]
    offers["ref:probe/probe-1"].update(shift=0.15, lo=0.1, hi=0.2)
    offers["self-serve"].update(shift=0.125, lo=0.1, hi=0.15)
    rep["control_impact"] = impact.of_report(rep)
    lines = report.render_md(rep).splitlines()
    assert _lines("\n".join(lines)) == [
        "- order_wording: FAIL. **No, too small to change a result:** worst-case shift 0.20 points (measured on "
        "reference offer probe-1, and assumed to apply to your offers). The ranking holds: self-serve and done-for-you "
        "swap only if they move 0.41 points in opposite directions (0.21 to spare). self-serve's clear lead over "
        "done-for-you becomes no clear difference only if they move 0.30 points in opposite directions (0.10 to "
        f"spare). Failed: {DETAIL}."]
    assert ("- Results hold: order/wording worst-case shift 0.20 points, short of the 0.30-point move that ends "
            "self-serve's clear lead over done-for-you (control failed: order_wording)") in lines


def test_the_answer_is_in_its_control_s_list_item_on_the_local_page(biased):
    _, md, _ = biased
    page = web.render_markdown(md)
    assert f"<li>{web._inline(ROW[2:])}</li>" in page and f"<li>{web._inline(FLAG[2:])}</li>" in page
    assert page.count("<strong>Yes, could change a result:</strong>") == 1 and "<ul><li><strong>" not in page


def test_a_run_whose_tests_all_pass_has_no_such_line(tmp_path):
    rep, md, _ = _run(tmp_path)
    assert rep["controls"]["passed"] is True
    assert rep["control_impact"] == [] and _lines(md) == [] and QUESTION not in md and OLD_NOTE not in md
    assert "**Failed checks:**" not in md and "(control failed: " not in md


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


def test_both_judges_read_the_answers_the_owner_reads(biased):
    _, md, prompts = biased
    for role in ("judge", "judge_b"):
        (sent,) = prompts[role]
        for ln in [ROW, FLAG, OPENING]:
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
    assert re.search(r"[Tt]he difference between self-serve and done-for-you (becomes clear|is on the edge of clear)",
                     md)
    assert "No clear difference between self-serve and done-for-you" in md


def test_a_report_saved_before_this_line_existed_renders_as_it_did(biased):
    """Without control_impact, report.md is the one with the answers taken out: the flag, the summary's opening
    paragraph, and the answer after FAIL, with the results in the order the control wrote them."""
    rep = copy.deepcopy(biased[0])
    del rep["control_impact"]
    before = report.render_md(rep)
    assert _lines(before) == [] and QUESTION not in before
    now = report.render_md(biased[0])
    now = (now.replace(f"{FLAG}\n", "- control failed: order_wording\n").replace(f"{OPENING}\n\n", "")
           .replace(f"{ROW}\n", f"- order_wording: FAIL. {DETAIL}\n"))
    assert before == now
