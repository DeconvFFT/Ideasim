"""The answer for each failed framing or order control, as the owner reads it (owner decision O23, copy rounds 1 and 2).

One answer per control, right after its FAIL: "Yes, could change a result:" or "No, too small to change a result:",
then the worst case and whose test it was, then what is at risk in the report's own words (the ranking first, then a
clear gap, then a verdict label as report.md prints it), each with the size in points of the move that changes it and
how far the worst case falls short of it or goes past it. The control's results follow, the failed ones first. The
flag leads with the result at risk and its numbers and ends with the control; the summary opens with every failed
check in the same numbers. No method sentences, internal ids, closing definition or "as above". report.json's flags
are untouched."""
import re

import pytest

from ideasim import controls as controls_mod, impact, report
from test_impact_moves import SD, SEED1, SEED2, _build, _controls, _failed, _scores

PROBE = "ref:probe/probe-1"
YES, NO = "**Yes, could change a result:** ", "**No, too small to change a result:** "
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
    """The sentences after the worst case: what is at risk."""
    m = re.fullmatch(r"\*\*[^*]+:\*\* worst-case shift \d+\.\d\d points \([^()]+\)\. (.+)\.", line)
    return m.group(1).split(". ")


@pytest.mark.parametrize("name", sorted(CASES))
def test_each_answer_opens_with_yes_or_no_then_the_worst_case(name):
    said = _said(name)
    assert said
    for a in said:
        assert a["line"].startswith((YES if a["could_change"] else NO) + "worst-case shift "), a["line"]


def test_a_no_says_once_that_it_is_too_small_to_change_a_result():
    (a,) = _said("no")
    assert not a["could_change"]
    assert a["line"].count("too small") == 1 and "still fails" not in a["line"] and "control" not in a["line"]
    assert a["flag"].startswith("Results hold: ") and a["flag"].endswith(" (control failed: order_wording)")


@pytest.mark.parametrize("name", sorted(CASES))
def test_every_number_is_a_size_in_points_or_how_far_the_worst_case_is_from_one(name):
    for a in _said(name):
        for text in (a["line"], a["flag"], a["sentence"]):
            numbers = re.findall(r"\d+\.\d\d", text)
            sized = re.findall(r"(\d+\.\d\d)(?: points|-point| to spare)|exceeded by (\d+\.\d\d)", text)
            assert len(numbers) == len(sized), text
            assert not re.search(r"(?<!\w)[+-]\d|\d%|\d\.\d{3}", text), text


@pytest.mark.parametrize("name", sorted(CASES))
def test_no_method_sentence_internal_id_statistics_word_or_pointer_to_another_line(name):
    banned = ("The line counts", "stands in", "ref:", "could this shift change a conclusion", "far end", "interval",
              "still fails", "A conclusion, for the lines above", "nearest", "limit", "mean ", "median (mean",
              "toward the", "the other way", "t test", "CI", "as above", "same as", "probe offer")
    for a in _said(name):
        for text in (a["line"], a["flag"], a["sentence"]):
            assert not [w for w in banned if w in text], text


@pytest.mark.parametrize("name", ["edge of clear", "edge of a clear lead"])
def test_a_size_of_zero_says_a_shift_of_any_size_could_tip_the_gap(name):
    (a,) = _said(name)
    assert a["parts"][0]["nearest"]["at"] == 0
    lead = "a's clear lead over b" if name == "edge of a clear lead" else "The difference between a and b"
    assert _clauses(a["line"])[-1] == (f"{lead} is on the edge of clear: a shift of any size could tip it if they "
                                       "move in opposite directions")
    assert "0.00" not in a["line"] + a["flag"] + a["sentence"] and "at all" not in a["line"]
    assert "is on the edge of clear, so a shift of any size could tip it" in a["sentence"]


def test_a_tied_ranking_says_a_shift_of_any_size_could_swap_the_offers():
    (a,) = _said("tied")
    assert (a["parts"][0]["nearest"]["change"], a["parts"][0]["nearest"]["at"]) == ("order", 0.0)
    assert a["line"] == (YES + "worst-case shift 0.20 points (a). The ranking is on the edge: a shift of any size "
                               "could swap a and b if they move in opposite directions.")
    assert a["flag"] == ("Ranking could flip: order/wording worst-case shift 0.20 points; the ranking is on the edge, "
                         "so a shift of any size could swap a and b (control failed: order_wording)")
    assert a["sentence"] == ("The order/wording shift could swap a and b (worst case 0.20 points; the ranking is on "
                             "the edge, so a shift of any size could swap a and b).")


@pytest.mark.parametrize("name, clause, edge", [
    ("on the known-good median", "b's NO is on the edge: a shift of any size could turn it LEAN YES if its score rises",
     "b's NO is on the edge, so a shift of any size could turn it LEAN YES"),
    ("on the known-bad median", "b is on the edge of the known-bad median: a shift of any size could take it below if "
                                "its score falls",
     "b is on the edge of the known-bad median, so a shift of any size could take it below")])
def test_a_verdict_on_its_median_says_a_shift_of_any_size_could_change_it(name, clause, edge):
    (a,) = _said(name)
    assert (a["parts"][0]["nearest"]["change"], a["parts"][0]["nearest"]["at"]) == ("verdict", 0.0)
    assert a["line"] == (YES + "worst-case shift 0.20 points (b). The ranking holds: a and b swap only if they move "
                               f"0.30 points in opposite directions (0.10 to spare). {clause}.")
    assert a["flag"] == (f"Verdict could change: order/wording worst-case shift 0.20 points; {edge}; ranking holds "
                         "(control failed: order_wording)")
    assert a["sentence"].endswith(f"(worst case 0.20 points; {edge}); the ranking holds.")


def test_the_probe_is_named_as_a_reference_offer_whose_shift_is_assumed_to_apply_to_the_owner_s_offers():
    (a,) = _said("probe")
    assert a["line"].startswith(YES + "worst-case shift 0.41 points (measured on reference offer probe-1, own "
                                      "framing, and assumed to apply to your offers). ")


@pytest.mark.parametrize("name", sorted(CASES))
def test_the_ranking_comes_first_on_every_answer_of_two_offers_or_more(name):
    rep = CASES[name]
    for a in _said(name):
        first = _clauses(a["line"])[0]
        if len(rep["arms"]) < 2:
            assert "ranking" not in a["line"] and "swap" not in a["line"], a["line"]
        else:
            assert first.startswith(("The ranking holds: ", "The ranking could flip: ", "The ranking is on the edge: ")
                                    ), a["line"]
            assert sum("ranking" in c for c in _clauses(a["line"])) == 1, a["line"]


@pytest.mark.parametrize("name", sorted(CASES))
def test_each_size_says_how_far_the_worst_case_falls_short_of_it_or_goes_past_it(name):
    for a in _said(name):
        worst = abs(a["parts"][0]["far_bound"])
        for clause in _clauses(a["line"]):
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
        "**Yes, could change a result:** worst-case shift 0.40 points (a). The ranking could flip: a and b swap if "
        "they move 0.40 points in opposite directions (reached exactly). a's clear lead over b becomes no clear "
        "difference if they move 0.30 points in opposite directions (exceeded by 0.10).")


def test_a_ranking_that_holds_says_how_far_the_swap_is_and_what_is_to_spare():
    (a,) = _said("no")
    assert ("The ranking holds: a and b swap only if they move 0.40 points in opposite directions (0.11 to spare)."
            in a["line"])


def test_a_gap_between_two_other_offers_names_the_offer_that_moves_alone():
    (a,) = _said("alone")
    assert re.search(r"\b(b|c) alone moves 0\.05 points\b", a["line"]), a["line"]


def test_a_verdict_near_the_known_bad_median_says_so_in_the_report_s_words():
    (below,) = _said("below known-bad")
    (above,) = _said("above known-bad")
    assert _clauses(below["line"])[1] == "b is no longer below the known-bad median if its score rises 0.05 points " \
                                        "(exceeded by 0.15)"
    assert _clauses(above["line"])[1] == "b drops below the known-bad median if its score falls 0.05 points " \
                                        "(exceeded by 0.15)"
    assert below["sentence"].startswith("The order/wording shift could lift b above the known-bad median ")
    assert above["sentence"].startswith("The order/wording shift could put b below the known-bad median ")


def test_two_controls_that_put_the_same_result_at_risk_each_say_it_in_full():
    framing, order = _said("seed 2, both")
    assert framing["line"] == (
        "**Yes, could change a result:** worst-case shift 0.29 points (self-serve, own framing). The ranking holds: "
        "self-serve and done-for-you swap only if they move 0.34 points in opposite directions (0.05 to spare). "
        "done-for-you's LEAN YES turns NO if its score falls 0.13 points (exceeded by 0.16).")
    assert order["line"] == (
        "**Yes, could change a result:** worst-case shift 0.40 points (self-serve). The ranking could flip: "
        "self-serve and done-for-you swap if they move 0.34 points in opposite directions (exceeded by 0.06). "
        "done-for-you's LEAN YES turns NO if its score falls 0.13 points (exceeded by 0.27).")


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
    assert framing["line"].startswith(YES + "worst-case shift 0.31 points (self-serve, competitor framing). ")
    assert order["line"].startswith(YES + "worst-case shift 0.40 points (self-serve). ")
    for a in (framing, order):
        assert a["line"].count("orst-case shift") == 1 and a["line"].count("could change a result") == 1


THREE = {"a": 3.0, "b": 2.4, "c": 1.9}
THREE_PAIRS = [_pair("a", "b", 0.6, (0.4, 0.8), True), _pair("a", "c", 1.1, (0.9, 1.3), True),
               _pair("b", "c", 0.5, (0.1, 0.9), True)]


def test_with_three_offers_a_second_test_that_puts_something_else_at_risk_gets_its_own_worst_case():
    """a's order test reaches b's clear lead over c moving b alone (0.10); c's, held to a's lead over b at its full
    size with b alone moving, reaches that (0.20) but not c's own gaps. Both could change a result, and each says
    its own."""
    rep = _report(THREE, THREE_PAIRS, order={"a": _test(0.05, 0.15), "c": _test(0.1, 0.25)})
    (a,) = impact.answers(rep)
    parts = re.split(r" (?=Worst-case shift )", a["line"])
    assert len(parts) == 2 and a["could_change"], a["line"]
    assert {re.search(r"orst-case shift (\d\.\d\d) points \((\w)\)", x).groups() for x in parts} == {
        ("0.15", "a"), ("0.25", "c")}


@pytest.mark.parametrize("name", sorted(CASES))
def test_a_flag_leads_with_the_result_at_risk_then_its_numbers_and_ends_with_the_control(name):
    leads = ("Ranking could flip: ", "Clear lead could go: ", "Difference could turn clear: ",
             "Verdict could change: ")
    for a in _said(name):
        e = a["parts"][0]
        assert a["flag"].startswith(leads if a["could_change"] else ("Results hold: ",)), a["flag"]
        assert f" worst-case shift {abs(e['far_bound']):.2f} points" in a["flag"]
        assert a["flag"].endswith(f" (control failed: {a['control']})")
        assert sorted(re.findall(r"\d+\.\d\d", a["flag"])) == sorted(re.findall(r"\d+\.\d\d", a["sentence"]))


def test_a_flag_names_the_result_it_could_change_and_says_when_the_ranking_holds():
    framing, order = _said("seed 2, both")
    assert framing["flag"] == ("Verdict could change: framing worst-case shift 0.29 points, past the 0.13-point move "
                               "that turns done-for-you's LEAN YES to NO; ranking holds (control failed: framing_flip)")
    assert order["flag"] == ("Ranking could flip: order/wording worst-case shift 0.40 points, past the 0.34-point move "
                             "that swaps self-serve and done-for-you (control failed: order_wording)")
    (no,) = _said("no")
    assert no["flag"] == ("Results hold: order/wording worst-case shift 0.29 points, short of the 0.30-point move "
                          "that ends a's clear lead over b (control failed: order_wording)")



def test_a_worst_case_that_reaches_a_size_exactly_is_as_large_as_it_on_the_flag_and_in_the_summary():
    (a,) = _said("ranking at risk")
    assert "(reached exactly)" in a["line"]
    assert a["flag"] == ("Ranking could flip: order/wording worst-case shift 0.40 points, as large as the 0.40-point "
                         "move that swaps a and b (control failed: order_wording)")
    assert a["sentence"] == ("The order/wording shift could swap a and b (worst case 0.40 points, as large as the "
                             "0.40-point move that does it).")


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
    for a in impact.answers(rep):
        for text in (a["line"], a["flag"], a["sentence"]):
            for x, now, then in re.findall(r"(\S+)'s (LEAN YES|NO) (?:turns|to) (NO|LEAN YES)", text):
                assert words[x] == now and then != now, (text, words)
                seen += 1
    assert seen


def _row(md, name):
    (row,) = [ln for ln in md.splitlines() if ln.startswith(f"- {name}: ")]
    return row


def test_the_answer_sits_right_after_the_control_s_fail_and_its_failed_results_come_first(seed2):
    rep, md = seed2
    for a in impact.answers(rep):
        detail = rep["controls"]["results"][a["control"]]["detail"].split("; ")
        failed = [x for x in detail if "FAIL" in x]
        passed = [x for x in detail if "FAIL" not in x]
        assert failed
        assert _row(md, a["control"]) == (f"- {a['control']}: FAIL. {a['line']} Failed: {'; '.join(failed)}."
                                          + (f" Passed: {'; '.join(passed)}." if passed else ""))
    assert "Passed: ref:probe/probe-1, own framing: " in _row(md, "framing_flip")
    assert not [ln for ln in md.splitlines() if ln.startswith("  ")]


def test_no_closing_definition_follows_the_controls(seed2):
    _, md = seed2
    controls = md.split("## Controls\n", 1)[1].split("\n## ", 1)[0]
    assert controls.rstrip().splitlines()[-1].startswith("- ")
    assert "A conclusion" not in md and "fails either way" not in md


def test_a_failed_control_s_flag_carries_its_answer_in_report_md_only(seed1, seed2):
    rep1, md1 = seed1
    rep2, md2 = seed2
    assert ("- Results hold: framing worst-case shift 0.22 points, short of the 0.24-point move that turns "
            "done-for-you's LEAN YES to NO (control failed: framing_flip)") in md1.splitlines()
    assert ("- Verdict could change: framing worst-case shift 0.29 points, past the 0.13-point move that turns "
            "done-for-you's LEAN YES to NO; ranking holds (control failed: framing_flip)") in md2.splitlines()
    assert ("- Ranking could flip: order/wording worst-case shift 0.40 points, past the 0.34-point move that swaps "
            "self-serve and done-for-you (control failed: order_wording)") in md2.splitlines()
    for rep in (rep1, rep2):
        assert [f for f in rep["flags"] if f.startswith("control failed: ")] == [
            f"control failed: {k}" for k, r in sorted(rep["controls"]["results"].items()) if not r["passed"]]
        assert not any("could" in f or "hold" in f or "points" in f for f in rep["flags"])


def test_the_summary_opens_with_every_failed_check_in_its_flag_s_numbers(seed1, seed2):
    """Built from the report, not by the writer: a check that could change a result comes first."""
    _, md1 = seed1
    _, md2 = seed2
    assert "\n## Summary\n\n**Failed checks:** The framing shift is too small to change a result (worst case 0.22 " \
           "points, short of the 0.24-point move that would turn done-for-you's LEAN YES to NO).\n\n" in md1
    assert "\n## Summary\n\n**Failed checks:** The framing shift could turn done-for-you's LEAN YES to NO (worst " \
           "case 0.29 points, past the 0.13-point move that does it); the ranking holds. The order/wording shift " \
           "could swap self-serve and done-for-you (worst case 0.40 points, past the 0.34-point move that does " \
           "it).\n\n" in md2


def test_the_summary_puts_a_check_that_could_change_a_result_before_one_that_cannot(seed2):
    rep, _ = seed2
    rep = {**rep, "control_impact": [dict(e, could_change=e["control"] == "order_wording")
                                     for e in rep["control_impact"]]}
    para = impact.summary(rep)
    assert para.index("The order/wording shift could") < para.index("The framing shift is too small")


def test_a_failed_control_with_no_answer_keeps_its_flag_as_it_was_and_is_named_in_the_summary(seed2):
    rep, md = seed2
    rep = {**rep, "controls": {**rep["controls"], "results": {
        **rep["controls"]["results"], "degraded_variant": {"passed": False, "detail": "x"}}}}
    report.finalise(rep)
    md = report.render_md(rep)
    assert "- control failed: degraded_variant" in md.splitlines()
    assert "- degraded_variant: FAIL. x" in md.splitlines()
    assert impact.summary(rep).endswith(" The degraded variant check failed.")


def test_a_report_without_answers_renders_no_answer_and_plain_flags(seed2):
    rep, _ = seed2
    bare = {k: v for k, v in rep.items() if k != "control_impact"}
    md = report.render_md(bare)
    assert "could change a result" not in md and "too small to change" not in md and "Failed checks" not in md
    assert "- control failed: framing_flip" in md.splitlines()
    assert _row(md, "framing_flip") == f"- framing_flip: FAIL. {rep['controls']['results']['framing_flip']['detail']}"
