"""The answer for each failed framing or order control, as the owner reads it (owner decision O23, copy rounds 1 to 3).

One answer per control, in a sub-item under its row: first what the shift could change, in bold ("Could flip the
ranking, end a clear lead and change a verdict" or "Too small to change a result"), then the worst case and whose
test it was, then each result it names in the report's own words (the ranking first, then clear gaps, then verdict
labels as report.md prints them), each with the size in points of the move that changes it and how far the worst case
falls short of it or goes past it. A result another control's answer states at the same size is named once, with
only its margin in the second answer. The control's results stay on its row, the failed ones first. The flag says
the answer in a few words and ends with the control, the failed controls ranked by what is at risk; the summary opens
with every failed check, what it could change and its worst case. No method sentences, internal ids, closing
definition or "as above". report.json's flags are untouched."""
import re

import pytest

from ideasim import controls as controls_mod, impact, report
from test_impact_moves import SD, SEED1, SEED2, _build, _controls, _failed, _parts, _scores

PROBE = "ref:probe/probe-1"
NO = "**Too small to change a result.** "
FAR = 100.0


@pytest.fixture(autouse=True)
def _no_scorer_check(monkeypatch):
    monkeypatch.setattr(report.ssr, "qualify", lambda scorer: {})


def _pair(a, b, diff, ci, clear):
    return {"a": a, "b": b, "diff": diff, "ci": list(ci), "clear": clear}


def _test(lo, hi, level=0.975):
    return {"shift": (lo + hi) / 2, "lo": lo, "hi": hi, "level": level, "passed": False}


def _own(lo, hi):
    return {"own": _test(lo, hi, 0.9875), "competitor": {"passed": True}}


def _report(means, pairwise, good=FAR, bad=-FAR, framing=None, order=None):
    arms = [{"arm": k, "mean": m} for k, m in sorted(means.items(), key=lambda kv: -kv[1])]
    rep = {"arms": arms, "pairwise": pairwise, "controls": _controls(good, bad, framing, order)}
    rep["control_impact"] = impact.of_report(rep)
    return rep


TWO = {"a": 3.0, "b": 2.4}
LEAD = [_pair("a", "b", 0.8, (0.6, 1.0), True)]
S2 = {"self-serve": 3.1905, "done-for-you": 2.5018}
S2_PAIR = [_pair("self-serve", "done-for-you", 0.6888, (0.5454, 0.829), True)]
CASES = {  # name -> a report with failed tests, of every kind of line
    "no": _report({"a": 3.0, "b": 2.2}, LEAD, order={"a": _test(-0.29, -0.03)}),
    "ranking at risk": _report({"a": 3.0, "b": 2.2}, LEAD, order={"a": _test(-0.4, -0.08)}),
    "gap not clear": _report(TWO, [_pair("a", "b", 0.6, (-0.1, 1.3), False)], order={"a": _test(0.05, 0.35)}),
    "edge of clear": _report(TWO, [_pair("a", "b", 0.6, (0.0, 1.2), False)], order={"a": _test(0.05, 0.2)}),
    "edge of a clear lead": _report(TWO, [_pair("a", "b", 0.6, (0.0, 1.2), True)], order={"a": _test(0.05, 0.2)}),
    "seed 2, both": _report(S2, S2_PAIR, 2.3671, 1.8797, framing={"self-serve": _own(-0.2911, -0.0323)},
                            order={"self-serve": _test(-0.40, -0.08)}),
    "seed 2, the same twice": _report(S2, S2_PAIR, 2.3671, 1.8797, framing={"self-serve": _own(-0.2911, -0.0323)},
                                      order={"self-serve": _test(-0.30, -0.08)}),
    "probe": _report(TWO, [_pair("a", "b", 0.6, (0.4, 0.8), True)], 2.3, 1.0, framing={PROBE: _own(0.17, 0.41)}),
    "below known-bad": _report(TWO, [_pair("a", "b", 0.6, (0.4, 0.8), True)], FAR, 2.45,
                               order={"a": _test(0.03, 0.2)}),
    "above known-bad": _report(TWO, [_pair("a", "b", 0.6, (0.4, 0.8), True)], FAR, 2.35,
                               order={"a": _test(0.03, 0.2)}),
    "one offer": _report({"a": 3.0}, [], 2.9, 1.0, order={"a": _test(0.03, 0.2)}),
    "on the known-good median": _report(TWO, [_pair("a", "b", 0.6, (0.4, 0.8), True)], 2.4, -FAR,
                                        order={"b": _test(0.03, 0.2)}),
    "on the known-bad median": _report(TWO, [_pair("a", "b", 0.6, (0.4, 0.8), True)], FAR, 2.4,
                                       order={"b": _test(0.03, 0.2)}),
    "tied": _report({"a": 3.0, "b": 2.996}, [_pair("a", "b", 0.004, (-0.3, 0.31), False)],
                    order={"a": _test(0.05, 0.2)}),
    "alone": _report({"a": 3.0, "b": 2.4, "c": 2.35},
                     [_pair("a", "b", 0.6, (0.4, 0.8), True), _pair("a", "c", 0.65, (0.45, 0.85), True),
                      _pair("b", "c", 0.05, (-0.3, 0.4), False)], order={"a": _test(0.05, 0.2)}),
}


def _said(name):
    return impact.answers(CASES[name])


def _clauses(line):
    """The sentences of a one-part answer after its worst case: the results it names, each with its margin."""
    m = re.fullmatch(r"\*\*[^*]+\.\*\* Worst-case shift \d+\.\d\d points \([^()]+\)\. (.+)\.", line)
    assert m and "Worst-case shift" not in m.group(1), line
    return m.group(1).split(". ")


def _lead(text):
    return re.match(r"\*\*([^*]+)\.\*\* ", text).group(1)


@pytest.mark.parametrize("name", sorted(CASES))
def test_each_answer_opens_with_what_the_shift_could_change_then_the_worst_case(name):
    said = _said(name)
    assert said
    for a in said:
        lead = _lead(a["line"])
        assert lead.startswith("Could ") if a["could_change"] else lead == "Too small to change a result", a["line"]
        assert a["line"].startswith(f"**{lead}.** Worst-case shift "), a["line"]


def test_a_no_says_once_that_it_is_too_small_to_change_a_result():
    (a,) = _said("no")
    assert not a["could_change"]
    assert a["line"] == (NO + "Worst-case shift 0.29 points (a). The ranking holds: a and b swap only if they move "
                              "0.40 points in opposite directions (0.11 to spare). a's clear lead over b becomes no "
                              "clear difference only if they move 0.30 points in opposite directions (0.01 to spare).")
    assert a["line"].lower().count("too small") == 1 and "still fails" not in a["line"] and "control" not in a["line"]
    assert a["flag"] == "Too small to change a result (control failed: order_wording)"
    assert impact.summary(CASES["no"]).endswith(
        " The order and wording shift is too small to change a result (worst case 0.29 points, 0.01 short of the "
        "0.30 points that would end a's clear lead over b).")


@pytest.mark.parametrize("name", sorted(CASES))
def test_every_number_is_a_size_in_points_or_how_far_the_worst_case_is_from_one(name):
    for text in [a["line"] for a in _said(name)] + [impact.summary(CASES[name])]:
        numbers = re.findall(r"\d+\.\d\d", text)
        sized = re.findall(r"(\d+\.\d\d)(?: points| to spare| short of)|exceeded by (\d+\.\d\d)", text)
        assert len(numbers) == len(sized), text
        assert not re.search(r"(?<!\w)[+-]\d|\d%|\d\.\d{3}", text), text


@pytest.mark.parametrize("name", sorted(CASES))
def test_a_flag_is_the_answer_in_a_few_words_with_no_number(name):
    for a in _said(name):
        assert a["flag"] == f"{_lead(a['line'])} (control failed: {a['control']})", a["flag"]
        assert not re.search(r"\d", a["flag"]), a["flag"]


@pytest.mark.parametrize("name", sorted(CASES))
def test_no_method_sentence_internal_id_statistics_word_or_pointer_to_another_line(name):
    banned = ("The line counts", "stands in", "ref:", "could this shift change a conclusion", "far end", "interval",
              "still fails", "A conclusion, for the lines above", "nearest", "limit", "mean ", "median (mean",
              "toward the", "the other way", "t test", "CI", "as above", "same as", "probe offer", "framing_flip",
              "order_wording", "order/wording", "Results hold", "Yes,", "No,", "ranking holds;", "the ranking holds.")
    for text in [a["line"] for a in _said(name)] + [impact.summary(CASES[name])]:
        assert not [w for w in banned if w in text], text


@pytest.mark.parametrize("name, clause, summary", [
    ("edge of clear", "No clear difference between a and b, but it is on the edge of clear: a shift of any size could "
                      "tip it to clear if they move in opposite directions",
     "could make the difference between a and b clear (worst case 0.20 points)"),
    ("edge of a clear lead", "a's clear lead over b is on the edge of clear: a shift of any size could tip it to no "
                             "clear difference if they move in opposite directions",
     "could end a's clear lead over b (worst case 0.20 points)")])
def test_a_size_of_zero_says_the_gap_is_on_the_edge_of_clear_in_the_report_s_words(name, clause, summary):
    (a,) = _said(name)
    assert a["parts"][0]["nearest"]["at"] == 0
    assert _clauses(a["line"])[-1] == clause
    text = a["line"] + a["flag"] + impact.summary(CASES[name])
    assert "0.00" not in text and "at all" not in text
    assert f"The order and wording shift {summary}." in impact.summary(CASES[name])


def test_a_tied_ranking_says_a_shift_of_any_size_could_swap_the_offers():
    (a,) = _said("tied")
    assert (a["parts"][0]["nearest"]["change"], a["parts"][0]["nearest"]["at"]) == ("order", 0.0)
    assert a["line"] == ("**Could flip the ranking and make a gap clear.** Worst-case shift 0.20 points (a). The "
                         "ranking is on the edge: a shift of any size could swap a and b if they move in opposite "
                         "directions. The difference between a and b becomes clear if they move 0.15 points in "
                         "opposite directions (exceeded by 0.05).")
    assert a["flag"] == "Could flip the ranking and make a gap clear (control failed: order_wording)"
    assert impact.summary(CASES["tied"]).startswith(
        "**Failed checks:** The order and wording shift could swap a and b and make the difference between a and b "
        "clear (worst case 0.20 points).")


@pytest.mark.parametrize("name, clause, summary", [
    ("on the known-good median", "b's NO is on the edge: a shift of any size could turn it LEAN YES if its score rises",
     "turn b's NO to LEAN YES"),
    ("on the known-bad median", "b is on the edge of the known-bad median: a shift of any size could take it below if "
                                "its score falls",
     "put b below the known-bad median")])
def test_a_verdict_on_its_median_says_a_shift_of_any_size_could_change_it(name, clause, summary):
    (a,) = _said(name)
    assert (a["parts"][0]["nearest"]["change"], a["parts"][0]["nearest"]["at"]) == ("verdict", 0.0)
    assert a["line"] == ("**Could end a clear lead and change a verdict.** Worst-case shift 0.20 points (b). The "
                         "ranking holds: a and b swap only if they move 0.30 points in opposite directions (0.10 to "
                         "spare). "
                         "a's clear lead over b becomes no clear difference if they move 0.20 points in opposite "
                         f"directions (reached exactly). {clause}.")
    assert a["flag"] == "Could end a clear lead and change a verdict (control failed: order_wording)"
    assert impact.summary(CASES[name]).startswith(
        f"**Failed checks:** The order and wording shift could end a's clear lead over b and {summary} (worst case "
        "0.20 points).")


def test_the_probe_is_named_as_a_reference_offer_whose_shift_is_assumed_to_apply_to_the_owner_s_offers():
    (a,) = _said("probe")
    assert a["line"].startswith("**Could flip the ranking, end a clear lead and change a verdict.** Worst-case shift "
                                "0.41 points (measured on reference offer probe-1, own framing, and assumed to apply "
                                "to your offers). ")


@pytest.mark.parametrize("name", sorted(CASES))
def test_the_ranking_comes_first_on_every_answer_of_two_offers_or_more(name):
    rep = CASES[name]
    for a in _said(name):
        _, ((_, _, clauses, shared), *_) = _parts(a["line"])
        if len(rep["arms"]) < 2:
            assert "ranking" not in a["line"] and "swap" not in a["line"], a["line"]
        elif clauses:
            assert clauses[0][0].startswith(("The ranking holds: ", "The ranking could flip: ",
                                             "The ranking is on the edge: ")), a["line"]
        else:
            assert shared[0][1].startswith("the ranking of "), a["line"]


@pytest.mark.parametrize("name", sorted(CASES))
def test_each_size_says_how_far_the_worst_case_falls_short_of_it_or_goes_past_it(name):
    for a in _said(name):
        worst = abs(a["parts"][0]["far_bound"])
        for clause in _clauses(a["line"]) if "Against the sizes" not in a["line"] else []:
            size = re.search(r" (\d+\.\d\d) points", clause)
            if not size:
                assert "a shift of any size" in clause, clause
                continue
            d = round(worst - float(size.group(1)), 2)
            tail = f"({-d:.2f} to spare)" if d < 0 else f"(exceeded by {d:.2f})" if d > 0 else "(reached exactly)"
            assert clause.endswith(" " + tail), (clause, worst)
            assert (" only " in clause or clause.startswith("The ranking holds")) is (d < 0), clause


def test_a_ranking_that_could_flip_reads_first_with_the_swap_its_size_and_how_far_past_it():
    (a,) = _said("ranking at risk")
    assert a["line"] == (
        "**Could flip the ranking and end a clear lead.** Worst-case shift 0.40 points (a). The ranking could flip: a "
        "and b swap if they move 0.40 points in opposite directions (reached exactly). a's clear lead over b becomes "
        "no clear difference if they move 0.30 points in opposite directions (exceeded by 0.10).")
    assert a["flag"] == "Could flip the ranking and end a clear lead (control failed: order_wording)"
    assert impact.summary(CASES["ranking at risk"]).startswith(
        "**Failed checks:** The order and wording shift could swap a and b and end a's clear lead over b (worst case "
        "0.40 points).")


def test_a_gap_between_two_other_offers_names_the_offer_that_moves_alone():
    (a,) = _said("alone")
    assert re.search(r"\b(b|c) alone moves 0\.05 points\b", a["line"]), a["line"]


def test_a_verdict_near_the_known_bad_median_says_so_in_the_report_s_words():
    (below,) = _said("below known-bad")
    (above,) = _said("above known-bad")
    assert _clauses(below["line"])[-1] == "b is no longer below the known-bad median if its score rises 0.05 points " \
                                         "(exceeded by 0.15)"
    assert _clauses(above["line"])[-1] == "b drops below the known-bad median if its score falls 0.05 points " \
                                         "(exceeded by 0.15)"
    assert impact.summary(CASES["below known-bad"]).startswith(
        "**Failed checks:** The order and wording shift could end a's clear lead over b and lift b above the known-bad "
        "median ")
    assert impact.summary(CASES["above known-bad"]).startswith(
        "**Failed checks:** The order and wording shift could end a's clear lead over b and put b below the known-bad "
        "median ")


def test_two_controls_that_put_the_same_results_at_risk_state_them_once():
    """Seed 2's numbers: the framing answer states each result with its size; the order answer, held to the same
    sizes, gives each only by name with its own margin."""
    framing, order = _said("seed 2, both")
    assert framing["line"] == (
        "**Could end a clear lead and change a verdict.** Worst-case shift 0.29 points (self-serve, own framing). The "
        "ranking holds: self-serve and done-for-you swap only if they move 0.34 points in opposite directions (0.05 "
        "to spare). self-serve's clear lead over done-for-you becomes no clear difference if they move 0.27 points in "
        "opposite directions (exceeded by 0.02). done-for-you's LEAN YES turns NO if its score falls 0.13 points "
        "(exceeded by 0.16).")
    assert order["line"] == (
        "**Could flip the ranking, end a clear lead and change a verdict.** Worst-case shift 0.40 points (self-serve). "
        "Against the sizes given for the framing shift: the ranking of self-serve and done-for-you (exceeded by "
        "0.06), self-serve's clear lead over done-for-you (exceeded by 0.13), done-for-you's LEAN YES (exceeded by "
        "0.27).")
    (same,) = [a for a in _said("seed 2, the same twice") if a["control"] == "order_wording"]
    assert same["line"] == (
        "**Could end a clear lead and change a verdict.** Worst-case shift 0.30 points (self-serve). Against the sizes "
        "given for the framing shift: the ranking of self-serve and done-for-you (0.04 to spare), self-serve's clear "
        "lead over done-for-you (exceeded by 0.03), done-for-you's LEAN YES (exceeded by 0.17).")


def test_a_result_another_answer_states_at_another_size_is_stated_again_with_its_own_move():
    """Three offers, framing on a and order on c: a and b swap when they move 0.30 points in opposite directions
    (a's test) or when a alone moves 0.60 (c's, which holds neither): both answers state it, each with its move."""
    rep = _report(THREE, THREE_PAIRS, framing={"a": _own(0.1, 0.35)}, order={"c": _test(0.1, 0.65)})
    framing, order = impact.answers(rep)
    assert "The ranking could flip: a and b swap if they move 0.30 points in opposite directions (exceeded by " \
           "0.05)." in framing["line"]
    assert "The ranking could flip: a and b swap if a alone moves 0.60 points (exceeded by 0.05)." in order["line"]
    assert "Against the sizes" not in order["line"]


def test_the_summary_names_a_result_once_then_points_back_at_it():
    """Seed 2's numbers, framing first: the order sentence refers to the lead and verdict the framing sentence
    names, each alone of its kind there, and names the ranking, which is new."""
    assert impact.summary(CASES["seed 2, the same twice"]) == (
        "**Failed checks:** The framing shift could end self-serve's clear lead over done-for-you and turn "
        "done-for-you's LEAN YES to NO (worst case 0.29 points). The order and wording shift could end that lead and "
        "turn that verdict (worst case 0.30 points).")
    assert impact.summary(CASES["seed 2, both"]) == (
        "**Failed checks:** The order and wording shift could swap self-serve and done-for-you, end self-serve's clear "
        "lead over done-for-you and turn done-for-you's LEAN YES to NO (worst case 0.40 points). The framing shift "
        "could end that lead and turn that verdict (worst case 0.29 points).")


SEVERAL = _report(S2, S2_PAIR, 2.3671, 1.8797,
                  framing={"self-serve": {"own": _test(-0.2911, -0.0323, 0.9875),
                                          "competitor": _test(0.05, 0.31, 0.9875)},
                           PROBE: {"own": _test(0.02, 0.18, 0.9875), "competitor": {"passed": True}}},
                  order={"self-serve": _test(-0.40, -0.08), PROBE: _test(0.05, 0.12)})


def test_a_control_with_several_failed_tests_gets_one_answer_for_the_test_nearest_to_or_furthest_past_a_change():
    """Framing fails three times (self-serve twice, the probe once), order twice: one answer each, for the largest
    worst case, since with two offers every test is held to the same statements."""
    framing, order = impact.answers(SEVERAL)
    assert len(SEVERAL["control_impact"]) == 5
    assert framing["line"].startswith("**Could end a clear lead and change a verdict.** Worst-case shift 0.31 points "
                                      "(self-serve, competitor framing). ")
    assert order["line"].startswith("**Could flip the ranking, end a clear lead and change a verdict.** Worst-case "
                                    "shift 0.40 points (self-serve). ")
    for a in (framing, order):
        assert a["line"].count("Worst-case shift") == 1 and a["line"].count("**") == 2


THREE = {"a": 3.0, "b": 2.4, "c": 1.9}
THREE_PAIRS = [_pair("a", "b", 0.6, (0.4, 0.8), True), _pair("a", "c", 1.1, (0.9, 1.3), True),
               _pair("b", "c", 0.5, (0.1, 0.9), True)]


def test_with_three_offers_a_second_test_speaks_only_for_results_at_risk_the_first_does_not_name():
    """c's order test (worst case 0.25) could swap b and c and end b's clear lead over c; a's (0.22) could end that
    lead too, moving b alone 0.10, and a's own lead over b at 0.20. The answer speaks for c's first, then for a's
    with a's lead only: once each, and no sentence twice."""
    rep = _report(THREE, THREE_PAIRS, order={"a": _test(0.05, 0.22), "c": _test(0.1, 0.25)})
    (a,) = impact.answers(rep)
    lead, parts = _parts(a["line"])
    assert lead == "Could flip the ranking and end 2 clear leads" and a["could_change"], a["line"]
    assert [(p[0], p[1]) for p in parts] == [(0.25, "c"), (0.22, "a")], a["line"]
    assert [c for c, _ in parts[1][2]] == ["a's clear lead over b becomes no clear difference if they move 0.20 "
                                           "points in opposite directions"], a["line"]
    assert a["line"].count("b's clear lead over c") == 1


@pytest.mark.parametrize("name", sorted(CASES))
def test_a_flag_leads_with_the_answer_and_ends_with_the_control(name):
    for a in _said(name):
        assert a["flag"].startswith("Could " if a["could_change"] else "Too small to change a result ("), a["flag"]
        assert a["flag"].endswith(f" (control failed: {a['control']})")


def test_a_flag_names_every_kind_of_result_its_answer_puts_at_risk():
    framing, order = _said("seed 2, both")
    assert framing["flag"] == "Could end a clear lead and change a verdict (control failed: framing_flip)"
    assert order["flag"] == ("Could flip the ranking, end a clear lead and change a verdict (control failed: "
                             "order_wording)")


def test_the_flags_and_summary_rank_failed_controls_by_what_is_at_risk():
    """Flip the ranking, then another result, then a control with no answer, then too small; by name within each."""
    def answer(flips, could):
        return {"flips": flips, "could_change": could}
    assert [impact.risk_rank(x) for x in (answer(True, True), answer(False, True), None, answer(False, False))] == [
        0, 1, 2, 3]
    flags = ["control failed: framing_flip", "unusable worker replies: 1 not JSON", "control failed: order_wording",
             "control failed: degraded_variant"]
    said = {"framing_flip": {"flips": False, "could_change": False, "flag": "Too small to change a result (control "
                                                                             "failed: framing_flip)"},
            "order_wording": {"flips": True, "could_change": True, "flag": "Could flip the ranking (control failed: "
                                                                            "order_wording)"}}
    assert report._flags(flags, said) == ["Could flip the ranking (control failed: order_wording)",
                                          "unusable worker replies: 1 not JSON", "control failed: degraded_variant",
                                          "Too small to change a result (control failed: framing_flip)"]


# --- in report.md, from report.build ------------------------------------------------------------------------------

EFFECT = {"framing_flip": "framing effect", "order_wording": "order/wording effect"}


def _detail(control, offers):
    """A control's detail as controls.framing_flip and controls.order_wording write it, for the tests that hold
    numbers."""
    parts = []
    for target, info in sorted(offers.items()):
        tests = ([("reversed order and reworded questions", info)] if control == "order_wording" else
                 [(f"{k} framing", info[k]) for k in ("own", "competitor") if "lo" in info.get(k, {})])
        parts += [controls_mod._describe(target, what, t, EFFECT[control]) for what, t in tests]
    return "; ".join(parts)


def _md(means, controls):
    """report.md of a report.build on these means, with the verdicts controls.run_all gives by its rule."""
    scores, ref = _scores(means, SD), controls["results"]["known_bad_reference"]
    for name, res in controls["results"].items():
        res["detail"] = res.get("detail") or (_detail(name, res["offers"]) if "offers" in res else "")
    controls["verdicts"] = [
        {"arm": k, "mean": round(float(v.mean()), 4), "good_median": ref["good_median"],
         "bad_median": ref["bad_median"],
         "verdict": f"{'above' if v.mean() > ref['good_median'] else 'below'} known-good median",
         "below_bad_median": bool(v.mean() < ref["bad_median"])} for k, v in scores.items()]
    rep = _build(scores, controls)
    report.finalise(rep)
    return rep, report.render_md(rep)


def _pass(lo, hi, level=0.9875):
    return {"shift": round((lo + hi) / 2, 4), "lo": lo, "hi": hi, "level": level, "passed": True}


@pytest.fixture(scope="module")
def seed2():
    """Real seed 2's means and medians, and its two failed tests on self-serve: own framing (far bound -0.29) and
    order (-0.40); the probe's framing tests pass."""
    controls = _controls(2.3671, 1.8797, framing={"self-serve": _own(-0.2911, -0.0323),
                                                  PROBE: {"own": _pass(-0.24, 0.01), "competitor": _pass(-0.11, 0.13)}},
                         order={"self-serve": _test(-0.40, -0.08)})
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(report.ssr, "qualify", lambda scorer: {})
        return _md(SEED2, controls)


@pytest.fixture(scope="module")
def seed1():
    """Real seed 1's means and medians and its own-framing test: a no."""
    controls = _controls(2.4065, 2.117, framing={"self-serve": _own(-0.2153, -0.0137)})
    controls["results"]["order_wording"]["passed"] = True
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(report.ssr, "qualify", lambda scorer: {})
        return _md(SEED1, controls)


def _verdict_words(md):
    return dict(re.findall(r"^- (\S+): \*\*(LEAN YES|NO)\*\*\.", md, re.M))


@pytest.mark.parametrize("which", ["seed1", "seed2"])
def test_a_verdict_label_is_the_one_report_md_prints_and_turns_into_the_other(which, request):
    rep, md = request.getfixturevalue(which)
    words = _verdict_words(md)
    seen = 0
    for text in [a["line"] for a in impact.answers(rep)] + [impact.summary(rep)]:
        for x, now, then in re.findall(r"(\S+)'s (LEAN YES|NO) (?:turns|to) (NO|LEAN YES)", text):
            assert words[x] == now and then != now, (text, words)
            seen += 1
        for x, now in re.findall(r"(\S+)'s (LEAN YES|NO) \(", text):
            assert words[x] == now, (text, words)
    assert seen


def _row(md, name):
    (row,) = [ln for ln in md.splitlines() if ln.startswith(f"- {name}: ")]
    return row


def test_the_answer_sits_in_a_sub_item_under_its_control_s_row_whose_failed_results_come_first(seed2):
    rep, md = seed2
    lines = md.splitlines()
    for a in impact.answers(rep):
        detail = rep["controls"]["results"][a["control"]]["detail"].split("; ")
        failed = [x for x in detail if "FAIL" in x]
        passed = [x for x in detail if "FAIL" not in x]
        assert failed
        row = _row(md, a["control"])
        assert row == (f"- {a['control']}: FAIL. Failed: {'; '.join(failed)}."
                       + (f" Passed: {'; '.join(passed)}." if passed else ""))
        assert lines[lines.index(row) + 1] == f"  - {a['line']}"
    assert "Passed: ref:probe/probe-1, own framing: " in _row(md, "framing_flip")
    assert len([ln for ln in lines if ln.startswith("  ")]) == 2


def test_no_closing_definition_follows_the_controls(seed2):
    _, md = seed2
    controls = md.split("## Controls\n", 1)[1].split("\n## ", 1)[0]
    assert controls.rstrip().splitlines()[-1].startswith("  - **Could ")
    assert "A conclusion" not in md and "fails either way" not in md


def test_a_failed_control_s_flag_carries_its_answer_in_report_md_only(seed1, seed2):
    rep1, md1 = seed1
    rep2, md2 = seed2
    assert "- Too small to change a result (control failed: framing_flip)" in md1.splitlines()
    flags = md2.split("\nFlags:\n", 1)[1].split("\n\n", 1)[0].splitlines()
    assert flags[:2] == ["- Could flip the ranking, end a clear lead and change a verdict (control failed: "
                         "order_wording)",
                         "- Could end a clear lead and change a verdict (control failed: framing_flip)"]
    for rep in (rep1, rep2):
        assert [f for f in rep["flags"] if f.startswith("control failed: ")] == [
            f"control failed: {k}" for k, r in sorted(rep["controls"]["results"].items()) if not r["passed"]]
        assert not any("ould" in f or "small" in f or "points" in f for f in rep["flags"])


def test_the_summary_opens_with_every_failed_check_what_it_could_change_and_its_worst_case(seed1, seed2):
    """Built from the report, not by the writer: the check that could flip the ranking comes first."""
    _, md1 = seed1
    _, md2 = seed2
    assert "\n## Summary\n\n**Failed checks:** The framing shift is too small to change a result (worst case 0.22 " \
           "points, 0.02 short of the 0.24 points that would turn done-for-you's LEAN YES to NO).\n\n" in md1
    assert ("\n## Summary\n\n**Failed checks:** The order and wording shift could swap self-serve and done-for-you, "
            "end self-serve's clear lead over done-for-you and turn done-for-you's LEAN YES to NO (worst case 0.40 "
            "points). The framing shift could end that lead and turn that verdict (worst case 0.29 points).\n\n") in md2


def test_the_summary_puts_a_check_that_could_change_a_result_before_one_that_cannot(seed2):
    rep, _ = seed2
    rep = {**rep, "control_impact": [dict(e, could_change=e["control"] == "order_wording")
                                     for e in rep["control_impact"]]}
    para = impact.summary(rep)
    assert para.index("The order and wording shift could") < para.index("The framing shift is too small")


def test_a_failed_control_with_no_answer_keeps_its_flag_as_it_was_and_is_named_in_the_summary(seed2):
    rep, md = seed2
    rep = {**rep, "controls": {**rep["controls"], "results": {
        **rep["controls"]["results"], "degraded_variant": {"passed": False, "detail": "x"}}}}
    report.finalise(rep)
    md = report.render_md(rep)
    assert "- control failed: degraded_variant" in md.splitlines()
    assert "- degraded_variant: FAIL. x" in md.splitlines()
    assert md.splitlines()[md.splitlines().index("- degraded_variant: FAIL. x") + 1].startswith(("- ", ""))
    assert impact.summary(rep).endswith(" The degraded variant check failed.")


def test_a_report_without_answers_renders_no_answer_and_plain_flags(seed2):
    rep, _ = seed2
    bare = {k: v for k, v in rep.items() if k != "control_impact"}
    md = report.render_md(bare)
    assert "Worst-case shift" not in md and "too small to change" not in md and "Failed checks" not in md
    assert "- control failed: framing_flip" in md.splitlines() and not [ln for ln in md.splitlines()
                                                                      if ln.startswith("  - ")]
    assert _row(md, "framing_flip") == f"- framing_flip: FAIL. {rep['controls']['results']['framing_flip']['detail']}"
