"""scripts/control_impact.py makes the evidence for the report's answer to each failed framing or order control ("Could
flip the ranking, ..." or "Too small to change a result"): the answers of saved runs, and the check that the gate and
the decisions are what they were at a base commit. These tests hold that
the check can fail, and that a saved run is read as the shipped controls judged it. Only the Claude call is mocked
(MockSim)."""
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
    """What `observe` sees of one mock run with this checkout's code: 45 personas, a 0.1 order bias, two failed
    tests and one answer."""
    out = ci.mock_run("order", 0.1, 3001, ci.MID_SCALE, 15)
    assert len(out["report"]["control_impact"]) == 2
    return ci.observation(out["report"], out["md"], out["prompts"], True)


def _base(new, answers=True):
    """The same run as a base commit would have left it: with the same decisions in other words (answers), or with
    no answer at all. Either way report.md and the judges' prompts are the same without what each code adds."""
    base = copy.deepcopy(new)
    if not answers:
        del base["report"]["control_impact"]
    base["md"], base["prompts"] = base["md_plain"], base["prompts_plain"]
    return base


def test_the_observation_takes_out_exactly_the_lines_and_the_flags_answers(new):
    assert new["md_plain"] == new["md_bare"] != new["md"]
    assert "Worst-case shift" not in new["md_plain"] and "- control failed: order_wording\n" in new["md_plain"]
    assert "Worst-case shift" in new["md"]
    for role in ("judge", "judge_b"):
        (sent,), (plain,) = new["prompts"][role], new["prompts_plain"][role]
        assert "Worst-case shift" in sent and "Worst-case shift" not in plain


@pytest.mark.parametrize("answers", [True, False])
def test_a_run_that_differs_only_by_the_new_lines_compares_as_the_same(new, answers):
    assert ci.compare(_base(new, answers), new) == ([], 2, 0)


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
    (lambda o: o.update(md_plain=o["md_plain"].replace("CONTROLS: FAIL", "CONTROLS: PASS")), "report.md"),
    (lambda o: o["prompts_plain"].update(judge=[o["prompts_plain"]["judge"][0] + "x"]), "judge prompt"),
    (lambda o: o["prompts_plain"].update(judge_b=[o["prompts_plain"]["judge_b"][0] + "x"]), "judge_b prompt"),
    (lambda o: o["report"]["control_impact"][0].update(could_change=False), "control_impact"),
    (lambda o: o["report"]["control_impact"][1]["nearest"].update(at=0.31), "control_impact"),
    (lambda o: o["report"]["control_impact"][0].update(far_bound=0.32), "control_impact"),
    (lambda o: o["report"]["control_impact"].reverse(), "control_impact"),
])
def test_the_comparison_names_a_difference_in_the_gate_or_in_what_the_writer_and_judges_get(new, change, named):
    base = _base(new)
    change(base)
    diffs, _, _ = ci.compare(base, new)
    assert named in diffs


def _seen(new, md):
    """The observation of the same run with this report.md."""
    return ci.observation(new["report"], md, new["prompts"], True)


def test_an_answer_out_of_place_is_a_difference(new):
    """One answer per failed control in a sub-item under its row, its flag leading with it, the summary opening with
    it and its worst case, and nothing else changed in report.md."""
    base = _base(new)
    (a,) = impact.answers(new["report"])
    md = new["md"]
    assert ci.compare(base, new)[0] == []
    sub = f"  - {a['line']}\n"
    assert sub in md
    for wrong in (md.replace(sub, sub * 2), md.replace(sub, "").replace("\n## Judge\n", f"\n{sub}\n## Judge\n"),
                  md.replace(sub, sub.replace("**Could flip", "**Too small? Could flip"))):
        assert wrong != md
        assert ("report.md does not say each failed control's answer once, under its FAIL"
                in ci.compare(base, _seen(new, wrong))[0])
    bare = md.replace(f"- {a['flag']}\n", "- control failed: order_wording\n")
    assert "a failed control's flag does not carry its answer" in ci.compare(base, _seen(new, bare))[0]
    other = md.replace("(worst case 0.55 points)", "(worst case 0.56 points)")
    assert other != md
    assert ("the summary does not open with each failed control's answer and its worst case"
            in ci.compare(base, _seen(new, other))[0])
    moved = md.replace(" Failed: ref:probe/probe-1,", " Failed: x; ref:probe/probe-1,")
    assert moved != md and "report.md holds more than the answers" in ci.compare(base, _seen(new, moved))[0]
    more = copy.deepcopy(new)
    more["md_plain"] = more["md_plain"].replace("## Judge", "## Judges")
    assert "report.md holds more than the answers" in ci.compare(base, more)[0]


def test_a_failed_test_without_its_entry_is_a_difference(new):
    short = copy.deepcopy(new)
    short["report"]["control_impact"].pop()
    diffs, n, _ = ci.compare(_base(new, answers=False), short)
    assert n == 1 and "2 failed framing or order tests but 1 entries" in diffs
    assert "control_impact" in ci.compare(_base(new), short)[0]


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
SEED2_LINE = ("**Could end a clear lead and change a verdict.** Worst-case shift 0.29 points (self-serve, own "
              "framing). The ranking holds: self-serve and done-for-you swap only if they move 0.34 points in opposite "
              "directions (0.05 to spare). self-serve's clear lead over done-for-you becomes no clear difference if "
              "they move 0.27 points in opposite directions (exceeded by 0.02). done-for-you's LEAN YES turns NO if "
              "its score falls 0.13 points (exceeded by 0.16).")
SEED2_ORDER = ("**Could flip the ranking, end a clear lead and change a verdict.** Worst-case shift 0.40 points "
               "(self-serve). Against the sizes given for the framing shift: the ranking of self-serve and "
               "done-for-you (exceeded by 0.06), self-serve's clear lead over done-for-you (exceeded by 0.13), "
               "done-for-you's LEAN YES (exceeded by 0.27).")


def test_seed_2_s_lines_are_the_ones_these_checks_read():
    """Real seed 2's two answers, from its means, gap and medians and its two failed tests on self-serve: the order
    answer gives each result the framing answer states by name, with its own margin."""
    rep = {"arms": [{"arm": "self-serve", "mean": 3.1905}, {"arm": "done-for-you", "mean": 2.5018}],
           "pairwise": [{"a": "self-serve", "b": "done-for-you", "diff": 0.6888, "ci": [0.5454, 0.829], "clear": True}],
           "controls": {"results": {
               "known_bad_reference": {"good_median": 2.3671, "bad_median": 1.8797},
               "framing_flip": {"offers": {"self-serve": {"own": {"shift": -0.1617, "lo": -0.2911, "hi": -0.0323,
                                                                  "level": 0.9875, "passed": False}}}},
               "order_wording": {"offers": {"self-serve": {"shift": -0.24, "lo": -0.4016, "hi": -0.08, "level": 0.975,
                                                           "passed": False}}}}}}
    rep["control_impact"] = impact.of_report(rep)
    assert [a["line"] for a in impact.answers(rep)] == [SEED2_LINE, SEED2_ORDER]


def test_the_check_on_saved_answers_moves_the_offer_a_line_names_the_way_the_line_states():
    """Real seed 2's means and medians: self-serve's own-framing line names done-for-you's verdict at 0.1347. Moved
    just past that toward the known-good median (down), done-for-you's LEAN YES turns NO, and the line states that
    move. Short of it, nothing turns."""
    arms = _scores({"self-serve": 3.1905, "done-for-you": 2.5018})
    rep = _saved(arms, good=2.3671, bad=1.8797)
    ok, reads = ci.named_move(rep, arms, SEED2_NEAR, SEED2_LINE, 0.1349)
    assert ok and any("done-for-you down" in r and "LEAN YES -> NO" in r for r in reads), reads
    assert not ci.named_move(rep, arms, SEED2_NEAR, SEED2_LINE, 0.13)[0]


def test_the_check_on_saved_answers_reads_how_far_past_the_size_the_line_says_the_worst_case_goes():
    """Seed 2's framing answer: worst case 0.2911, done-for-you's verdict at 0.1347, so 0.16 past it. A line that
    says another margin, or none, does not state the move."""
    arms = _scores({"self-serve": 3.1905, "done-for-you": 2.5018})
    rep = _saved(arms, good=2.3671, bad=1.8797)
    assert ci.named_move(rep, arms, SEED2_NEAR, SEED2_LINE, 0.1349, far=-0.2911)[0]
    for wrong in ("(exceeded by 0.15)", "(0.16 to spare)", ""):
        text = SEED2_LINE.replace(" (exceeded by 0.16)", f" {wrong}".rstrip())
        assert not ci.named_move(rep, arms, SEED2_NEAR, text, 0.1349, far=-0.2911)[0], text


def test_the_check_on_saved_answers_fails_a_line_that_states_another_move():
    """Repair round 1's move, done-for-you "the other way" (against self-serve's negative shift: up), in today's
    words: done-for-you rising changes nothing, so the check disagrees with that line even where the statement does
    change."""
    arms = _scores({"self-serve": 3.1905, "done-for-you": 2.5018})
    rep = _saved(arms, good=2.3671, bad=1.8797)
    old = SEED2_LINE.replace("if its score falls 0.13 points", "if its score rises 0.13 points")
    ok, reads = ci.named_move(rep, arms, SEED2_NEAR, old, 0.1349)
    assert not ok and any("the line does not state this move" in r for r in reads), reads


def test_the_check_on_saved_answers_moves_one_other_offer_alone_for_a_gap_between_two_others():
    """b and c are 0.05 apart and a, tested, is far above both: the line names b alone moving 0.05, which swaps b and
    c one way and not the other."""
    arms = _scores({"a": 3.0, "b": 2.4, "c": 2.35})
    rep = _saved(arms, good=10.0, bad=-10.0)
    near = {"at": 0.05, "change": "order", "offers": ["b", "c"], "gap": 0.05, "clear": False, "other_way": "b"}
    text = ("**Could flip the ranking.** Worst-case shift 0.10 points (a). The ranking could flip: b and c swap if b "
            "alone moves 0.05 points (exceeded by 0.05).")
    ok, reads = ci.named_move(rep, arms, near, text, 0.0502, far=0.1)
    assert ok and any("c ranks first" in r for r in reads), reads


def test_the_check_on_saved_answers_reads_a_swapped_pair_s_clarity_with_the_new_leader_first():
    """x leads y by 1.0. Moved 1.0 each the opposite way, y leads by 1.0 with an interval well above 0: report.build,
    ranking y first, would call that gap clear. Real seed 1's probe check at 0.4078 is such a case (done-for-you
    first by 0.1546, 95% CI -0.2807 to -0.0285)."""
    arms = _scores({"x": 3.0, "y": 2.0})
    rep = _saved(arms, good=10.0, bad=-10.0)
    after = ci.saved_statements(rep, arms, {"x"}, 1.0)
    assert after["x over y, x down and y the other way"].startswith("y ranks first, clear ["), after


def _two(framing, order):
    """Two offers 1.0 apart with a tight interval (its lead stays clear to about 0.45), b 0.1 above the known-good
    median, and a framing and an order test failing on a with these far bounds: their saved answers, the report,
    its limits and its two answers."""
    arms = _scores({"a": 3.5, "b": 2.5})
    rep = {"arms": [{"arm": "a", "mean": 3.5}, {"arm": "b", "mean": 2.5}], "seed": 1,
           "pairwise": [{"a": "a", "b": "b", "diff": 1.0, "ci": [0.91, 1.09], "clear": True}],
           "controls": {"results": {
               "known_bad_reference": {"good_median": 2.4, "bad_median": 1.0},
               "framing_flip": {"offers": {"a": {"own": {"shift": framing / 2, "lo": framing / 4, "hi": framing,
                                                         "level": 0.9875, "passed": False}}}},
               "order_wording": {"offers": {"a": {"shift": order / 2, "lo": order / 4, "hi": order, "level": 0.975,
                                                  "passed": False}}}}}}
    rep["control_impact"] = impact.of_report(rep)
    lim = impact.limits({"a": 3.5, "b": 2.5}, rep["pairwise"], 2.4, 1.0)
    return arms, rep, lim, impact.answers(rep)


def test_a_result_named_against_another_answer_s_size_is_checked_against_the_move_that_answer_states():
    """The order answer gives the ranking and b's verdict only by name and margin, against the framing answer's
    sizes. The check on saved answers reads each move in the framing answer and each margin in the order answer: a
    wrong margin, or a move no earlier answer states, is a disagreement."""
    arms, rep, lim, (framing, order) = _two(0.2, 0.3)
    assert framing["line"] == ("**Could change a verdict.** Worst-case shift 0.20 points (a, own framing). The ranking "
                               "holds: a and b swap only if they move 0.50 points in opposite directions (0.30 to "
                               "spare). b's LEAN YES turns NO if its score falls 0.10 points (exceeded by 0.10).")
    assert order["line"] == ("**Could change a verdict.** Worst-case shift 0.30 points (a). Against the sizes given "
                             "for the framing shift: the ranking of a and b (0.20 to spare), b's LEAN YES (exceeded "
                             "by 0.20).")
    (e,) = [e for e in rep["control_impact"] if e["control"] == "order_wording"]
    earlier = framing["line"] + "\n"
    assert ci._check_words(e, order["line"], earlier, rep, lim, arms, set())
    assert not ci._check_words(e, order["line"].replace("(exceeded by 0.20)", "(exceeded by 0.10)"), earlier, rep,
                               lim, arms, set())
    assert not ci._check_words(e, order["line"].replace(", b's LEAN YES (exceeded by 0.20)", ""), earlier, rep, lim,
                               arms, set())
    assert not ci._check_words(e, order["line"], "", rep, lim, arms, set())


ENTRIES = [{"control": "framing_flip", "could_change": False, "far_bound": 0.22},
           {"control": "order_wording", "could_change": True, "far_bound": -0.41}]
RANKED = ("# r\n\n## Summary\n\n**Failed checks:** The order and wording shift could swap x and y (worst case 0.41 "
          "points). The framing shift is too small to change a result (worst case 0.22 points, 0.02 short of the 0.24 "
          "points that would turn that verdict).\n\nText.\n\nFlags:\n"
          "- Could flip the ranking (control failed: order_wording)\n- unusable worker replies: 1 not JSON\n"
          "- Too small to change a result (control failed: framing_flip)\n\n## Controls\n\nCONTROLS: FAIL\n"
          "- framing_flip: FAIL. x\n  - **Too small to change a result.** Worst-case shift 0.22 points (x).\n"
          "- order_wording: FAIL. y\n  - **Could flip the ranking.** Worst-case shift 0.41 points (x).\n\n## Judge\n")


def test_failed_controls_flags_out_of_their_rank_are_a_difference():
    """The flag of a control that could flip the ranking comes before one too small to change a result, whatever
    their names."""
    assert ci._answers_in_place(RANKED, ENTRIES) == []
    lines = RANKED.split("\n")
    i, j = lines.index("- Could flip the ranking (control failed: order_wording)"), lines.index(
        "- Too small to change a result (control failed: framing_flip)")
    lines[i], lines[j] = lines[j], lines[i]
    assert "the failed controls' flags are not ranked by what is at risk" in ci._answers_in_place("\n".join(lines),
                                                                                                    ENTRIES)


def test_without_its_answers_report_md_has_its_flags_back_in_finalise_s_order():
    """finalise lists failed controls by name; report.md ranks them by what is at risk. Taking the answers out puts
    each flag back as finalise wrote it, in its order, and leaves every other line where it was."""
    rep = {"control_impact": ENTRIES, "controls": {"results": {"framing_flip": {"detail": "x"},
                                                               "order_wording": {"detail": "y"}}}}
    assert ci._plain(RANKED, rep) == (
        "# r\n\n## Summary\n\nText.\n\nFlags:\n- control failed: framing_flip\n- unusable worker replies: 1 not JSON\n"
        "- control failed: order_wording\n\n## Controls\n\nCONTROLS: FAIL\n- framing_flip: FAIL. x\n"
        "- order_wording: FAIL. y\n\n## Judge\n")
