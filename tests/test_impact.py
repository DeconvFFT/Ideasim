"""src/ideasim/impact.py: for each failed framing or order test, whether its shift could change a conclusion of the
report: the ranking of the offers, whether a gap is clear, or an offer's verdict (owner decision O23). It reads a
finished report and never decides pass or fail."""
import itertools

import numpy as np
import pytest
from hypothesis import given, settings, strategies as st

from ideasim import impact, stats

FAR = 100.0  # verdict thresholds this far away never set the nearest limit


def _pair(a, b, diff, ci, clear):
    return {"a": a, "b": b, "diff": diff, "ci": list(ci), "clear": clear}


def _line(rep):
    """What report.md says right after "<control>: FAIL." in a report with one failed control."""
    (a,) = impact.answers({**rep, "control_impact": impact.of_report(rep)})
    return a["line"]


def _nearest(offer, means, pairwise, good=FAR, bad=-FAR):
    return min(impact.limits(means, pairwise, good, bad)[offer], key=lambda x: x["at"])


def _failed(shift, lo, hi, level=0.975):
    return {"shift": shift, "lo": lo, "hi": hi, "level": level, "passed": False}


def _report(means, pairwise, good, bad, framing=None, order=None):
    """A report with the fields impact reads. framing: target -> {"own": test, "competitor": test}; order: target ->
    test."""
    arms = [{"arm": k, "mean": m} for k, m in sorted(means.items(), key=lambda kv: -kv[1])]
    results = {"known_bad_reference": {"passed": True, "good_median": good, "bad_median": bad},
               "framing_flip": {"passed": False, "detail": "", "offers": framing or {}},
               "order_wording": {"passed": False, "detail": "", "offers": order or {}}}
    return {"arms": arms, "pairwise": pairwise, "controls": {"status": "run", "passed": False, "results": results}}


TWO = {"a": 3.0, "b": 2.4}
CLEAR = [_pair("a", "b", 0.6, (0.4, 0.8), True)]
LEAD = {"a": 3.0, "b": 2.2}  # a clear lead of 0.8 whose interval starts at 0.6: it stops being clear at 0.3
CLEAR_LEAD = [_pair("a", "b", 0.8, (0.6, 1.0), True)]


def test_a_clear_gap_swaps_ranks_at_half_its_size_and_stops_being_clear_at_half_its_lower_end():
    """Shifts in opposite directions on the two offers move their gap and its interval by twice their size: the
    interval reaches 0 at half its lower end (0.2), and the ranks swap at half the gap (0.3)."""
    for offer in ("a", "b"):
        got = {x["change"]: x for x in impact.limits(TWO, CLEAR, FAR, -FAR)[offer] if x["change"] != "verdict"}
        assert got["order"]["at"] == pytest.approx(0.3) and got["clear"]["at"] == pytest.approx(0.2)
        near = _nearest(offer, TWO, CLEAR)
        assert (near["change"], near["clear"], near["offers"]) == ("clear", True, ["a", "b"])
        assert near["swap_at"] == pytest.approx(0.3)


def test_measured_by_o23_a_clear_gap_sets_half_its_size_and_a_gap_that_is_not_clear_sets_nothing():
    """O23's rule, which scripts/control_rules_experiment.py keeps for its tables."""
    pairwise = CLEAR + [_pair("a", "c", 0.7, (-0.1, 1.5), False)]
    got = impact.limits({**TWO, "c": 2.3}, pairwise, FAR, -FAR, o23=True)
    assert [(x["change"], x["at"]) for x in got["b"] if x["change"] != "verdict"] == [("order", pytest.approx(0.3))]
    assert [x["change"] for x in got["c"]] == ["verdict", "verdict"]


def test_a_gap_that_is_not_clear_still_sets_half_its_size():
    """The report ranks the two offers by mean whether or not the gap is clear, so the order it shows can flip."""
    pairwise = [_pair("a", "b", 0.6, (-0.9, 2.1), False)]
    near = _nearest("a", TWO, pairwise)
    assert near["at"] == pytest.approx(0.3) and near["change"] == "order" and near["clear"] is False


def test_a_gap_that_is_not_clear_also_sets_half_the_distance_from_its_interval_to_zero():
    """The report says "No clear difference". Opposite shifts of 0.05 move the interval's lower end from -0.1 to 0,
    and past that the same data would read as a clear difference."""
    pairwise = [_pair("a", "b", 0.6, (-0.1, 1.3), False)]
    for offer in ("a", "b"):
        near = _nearest(offer, TWO, pairwise)
        assert near["at"] == pytest.approx(0.05) and near["change"] == "clear" and near["ci"] == [-0.1, 1.3]


def test_the_nearer_end_of_the_interval_counts_whichever_offer_the_pair_lists_first():
    """report.json lists the higher offer first, so the lower end is the nearer one. Listed the other way round
    it is the upper end."""
    near = _nearest("a", TWO, [_pair("b", "a", -0.6, (-1.3, 0.1), False)])
    assert near["at"] == pytest.approx(0.05) and near["change"] == "clear"


def test_a_gap_whose_interval_ends_at_zero_can_be_changed_by_any_shift():
    assert _nearest("a", TWO, [_pair("a", "b", 0.6, (0.0, 1.2), False)])["at"] == 0.0


def test_the_report_s_own_clear_field_says_which_way_the_gap_would_change_not_the_rounded_bounds():
    """report.json rounds the interval to 4 decimals and `clear` was decided on the unrounded bounds, so an interval
    that prints as 0.00 to 1.20 can be clear (lower end 0.00004) or not (-0.00004). Any shift changes either."""
    for clear in (True, False):
        near = _nearest("a", TWO, [_pair("a", "b", 0.6, (0.0, 1.2), clear)])
        assert (near["at"], near["change"], near["clear"]) == (0.0, "clear", clear)
        rep = _report(TWO, [_pair("a", "b", 0.6, (0.0, 1.2), clear)], FAR, -FAR, order={"a": _failed(0.02, 0.01, 0.03)})
        assert ("a's clear lead over b is on the edge of clear: a shift of any size could tip it to no clear "
                "difference if they move in opposite directions." if clear else
                "No clear difference between a and b, but it is on the edge of clear: a shift of any size could tip "
                "it to clear if they move in opposite directions.") in _line(rep)


@pytest.mark.parametrize("mean, good, bad, at, median", [
    (2.5, 2.3, 1.0, 0.2, "known-good"), (2.0, 2.3, 1.0, 0.3, "known-good"),
    (2.0, 2.6, 1.9, 0.1, "known-bad"), (1.5, 2.5, 1.8, 0.3, "known-bad"),
])
def test_an_offer_s_verdict_changes_where_its_mean_crosses_a_reference_median(mean, good, bad, at, median):
    near = _nearest("a", {"a": mean}, [], good, bad)
    assert near["at"] == pytest.approx(at)
    assert (near["change"], near["median"], near["offers"]) == ("verdict", median, ["a"])


def test_a_gap_between_two_other_offers_counts_for_a_third_at_its_full_size():
    """c's own gaps are 1.9 and 2.0 wide. But the worst case the line assumes moves a or b as far the other way as c,
    and a alone moving 0.1 swaps a and b; c is held to that at the gap's full size, not half of it."""
    means = {"a": 3.0, "b": 2.9, "c": 1.0}
    pairwise = [_pair("a", "b", 0.1, (-0.2, 0.4), False), _pair("a", "c", 2.0, (1.5, 2.5), True),
                _pair("b", "c", 1.9, (1.4, 2.4), True)]
    near = _nearest("c", means, pairwise)
    assert (near["at"], near["change"], near["offers"], near["other_way"]) == (pytest.approx(0.1), "order",
                                                                               ["a", "b"], "a")
    assert _nearest("a", means, pairwise)["at"] == pytest.approx(0.05)


def test_an_offer_is_held_to_its_partners_verdicts_and_the_probe_to_every_offer_s_limits():
    """a's lead over b stops being clear at 0.2, but b's verdict changes at 0.1 if b's score moves that far down. With
    a third offer c just under b, a is held to b and c swapping at their full 0.05 gap (one of them moving the other
    way), and the probe, which stands in for every offer, to half of it."""
    limits = impact.limits({"a": 3.0, "b": 2.4}, CLEAR, good_median=2.3, bad_median=1.0)
    assert min(x["at"] for x in impact.target_limits("a", limits)) == pytest.approx(0.1)
    assert min(x["at"] for x in impact.target_limits("ref:probe/probe-1", limits)) == pytest.approx(0.1)
    pairwise = CLEAR + [_pair("a", "c", 0.65, (0.45, 0.85), True), _pair("b", "c", 0.05, (-0.3, 0.4), False)]
    limits = impact.limits({"a": 3.0, "b": 2.4, "c": 2.35}, pairwise, FAR, -FAR)
    assert min(x["at"] for x in impact.target_limits("a", limits)) == pytest.approx(0.05)
    assert min(x["at"] for x in impact.target_limits("ref:probe/probe-1", limits)) == pytest.approx(0.025)


SEED1 = {"self-serve": 3.3081, "done-for-you": 2.6471}  # real seed 1's offers, gap and medians (report.json)
SEED1_PAIR = [_pair("self-serve", "done-for-you", 0.661, (0.5349, 0.7871), True)]


def _seed1_own_framing(lo):
    """Real seed 1's own-framing test on self-serve (shift -0.1129, interval -0.2153 to -0.0106), its low end
    moved to `lo`: its entry and its line."""
    test = {"own": _failed(-0.1129, lo, -0.0106, 0.9875), "competitor": {"passed": True}}
    rep = _report(SEED1, SEED1_PAIR, 2.4065, 2.117, framing={"self-serve": test})
    (e,) = impact.of_report(rep)
    return e, _line(rep)


def test_a_shift_that_could_move_the_other_offer_across_its_verdict_answers_yes():
    """Real seed 1 with the far bound at -0.255. Self-serve's own nearest change is 0.27, where its lead stops being
    clear. But the halving assumes done-for-you can move as far the other way, and done-for-you, at 2.6471, is
    0.2406 above the known-good median 2.4065: self-serve up 0.255 and done-for-you down 0.255 turns done-for-you's
    LEAN YES into NO."""
    e, line = _seed1_own_framing(-0.255)
    assert (e["far_bound"], e["nearest"]["at"], e["could_change"]) == (-0.26, 0.24, True)
    assert (e["nearest"]["change"], e["nearest"]["offers"], e["nearest"]["other_way"]) == ("verdict",
                                                                                         ["done-for-you"],
                                                                                         "done-for-you")
    assert line == (
        "**Could change a verdict.** Worst-case shift 0.26 points (self-serve, own framing). The ranking holds: "
        "self-serve and done-for-you swap only if they move 0.33 points in opposite directions (0.07 to spare). "
        "done-for-you's LEAN YES turns NO if its score falls 0.24 points (exceeded by 0.02).")
    assert _changes(SEED1, SEED1_PAIR, 2.4065, 2.117, "self-serve", 0.255)


def test_real_seed_1_s_own_framing_line_still_says_no_against_the_other_offer_s_verdict():
    """At the real far bound, -0.2153, done-for-you moved as far down stays above the known-good median."""
    e, line = _seed1_own_framing(-0.2153)
    assert (e["far_bound"], e["nearest"]["at"], e["could_change"]) == (-0.22, 0.24, False)
    assert line == (
        "**Too small to change a result.** Worst-case shift 0.22 points (self-serve, own framing). The ranking "
        "holds: self-serve and done-for-you swap only if they move 0.33 points in opposite directions (0.11 to "
        "spare). done-for-you's LEAN YES turns NO only if its score falls 0.24 points (0.02 to spare).")
    assert not _changes(SEED1, SEED1_PAIR, 2.4065, 2.117, "self-serve", 0.2153)


def test_a_gap_between_two_other_offers_is_named_with_the_offer_that_moves_alone():
    """a's own gaps are far; b moving alone swaps b and c at their 0.05 gap, and makes their clear 0.5 gap unclear at
    0.1, the low end of its interval."""
    order = [_pair("a", "b", 0.6, (0.4, 0.8), True), _pair("a", "c", 0.65, (0.45, 0.85), True),
             _pair("b", "c", 0.05, (-0.3, 0.4), False)]
    rep = _report({"a": 3.0, "b": 2.4, "c": 2.35}, order, FAR, -FAR, order={"a": _failed(0.06, 0.02, 0.1)})
    assert _line(rep) == ("**Could flip the ranking.** Worst-case shift 0.10 points (a). The ranking could flip: b and "
                          "c swap if b alone moves 0.05 points (exceeded by 0.05).")
    clear = [_pair("a", "b", 0.6, (0.4, 0.8), True), _pair("a", "c", 1.1, (0.9, 1.3), True),
             _pair("b", "c", 0.5, (0.1, 0.9), True)]
    rep = _report({"a": 3.0, "b": 2.4, "c": 1.9}, clear, FAR, -FAR, order={"a": _failed(0.1, 0.05, 0.15)})
    assert _line(rep) == ("**Could end a clear lead.** Worst-case shift 0.15 points (a). The ranking holds: a and b "
                          "swap only if they move 0.30 points in opposite directions (0.15 to spare). b's clear lead "
                          "over c becomes no clear difference if b alone moves 0.10 points (exceeded by 0.05).")


def test_a_target_that_is_neither_an_offer_nor_a_probe_is_refused():
    with pytest.raises(KeyError, match="self-serv"):
        impact.target_limits("self-serv", {"self-serve": [], "done-for-you": []})


def test_only_failed_framing_and_order_tests_get_an_entry():
    ok = {"shift": 0.5, "lo": -0.1, "hi": 1.1, "level": 0.9875, "passed": True}
    rep = _report(TWO, CLEAR, 1.0, 0.5, framing={"a": {"own": _failed(-0.1, -0.2, -0.05, 0.9875), "competitor": ok}},
                  order={"a": ok, "ref:probe/probe-1": _failed(0.2, 0.1, 0.35)})
    got = [(e["control"], e["target"], e["test"]) for e in impact.of_report(rep)]
    assert got == [("framing_flip", "a", "own framing"),
                   ("order_wording", "ref:probe/probe-1", "reversed order and reworded questions")]


def test_the_answer_is_decided_at_the_far_end_of_the_interval_not_at_the_point_shift():
    """Shift 0.2, interval to 0.35, nearest limit 0.3: the point is short of it, the interval reaches it."""
    (e,) = impact.of_report(_report(LEAD, CLEAR_LEAD, FAR, -FAR, order={"a": _failed(0.2, 0.05, 0.35)}))
    assert (e["shift"], e["far_bound"], e["nearest"]["at"], e["could_change"]) == (0.2, 0.35, 0.3, True)
    (e,) = impact.of_report(_report(LEAD, CLEAR_LEAD, FAR, -FAR, order={"a": _failed(-0.2, -0.29, -0.11)}))
    assert (e["far_bound"], e["could_change"]) == (-0.29, False)


def test_a_far_bound_equal_to_the_limit_reaches_it():
    (e,) = impact.of_report(_report(LEAD, CLEAR_LEAD, FAR, -FAR, order={"a": _failed(-0.2, -0.3, -0.1)}))
    assert e["could_change"] is True


def test_the_answer_follows_from_the_two_numbers_the_line_prints():
    """Far bound 0.2951 and limit 0.3049 both print as 0.30. The line must not print "0.30 ... short of 0.30"."""
    pairwise = [_pair("a", "b", 0.8, (0.6098, 1.0), True)]
    rep = _report(LEAD, pairwise, FAR, -FAR, order={"a": _failed(0.2, 0.1, 0.2951)})
    (e,) = impact.of_report(rep)
    assert (e["far_bound"], e["nearest"]["at"], e["could_change"]) == (0.3, 0.3, True)
    line = _line(rep)
    assert line.startswith("**Could end a clear lead.** Worst-case shift 0.30 points (a). ")
    assert "becomes no clear difference if they move 0.30 points in opposite directions (reached exactly)" in line


def test_the_ranks_sentence_follows_from_the_two_numbers_the_line_prints():
    """Far bound 0.3951 and half the gap 0.4049 both print as 0.40: the line must not say the ranking holds with a
    worst case of 0.40 and a swap only at 0.40."""
    pairwise = [_pair("a", "b", 0.8098, (0.6, 1.0), True)]
    rep = _report(LEAD, pairwise, FAR, -FAR, order={"a": _failed(0.2, 0.1, 0.3951)})
    (e,) = impact.of_report(rep)
    assert (e["far_bound"], e["nearest"]["swap_at"]) == (0.4, 0.4)
    assert "The ranking could flip: a and b swap if they move 0.40 points in opposite directions (reached exactly)" \
        in _line(rep)
    assert "ranking holds" not in _line(rep)


def test_results_that_hold_no_shift_test_give_no_entry_and_do_not_raise():
    """The SPEC rules (scripts/control_rules_experiment.py, and reports saved before O21) keep other fields; a
    reference set that fails its manifest gives results with no offers and no medians."""
    spec = _report(TWO, CLEAR, 1.0, 0.5,
                   framing={"a": {"own": -0.5, "competitor": 0.1, "interval": 0.07, "passed": False}},
                   order={"a": {"flip_perturbed": 0.4, "flip_rerun": 0.1, "passed": False}})
    assert impact.of_report(spec) == []
    broken = {"arms": [], "pairwise": [], "controls": {"status": "run", "passed": False, "results": {
        k: {"passed": False, "detail": "reference set: no MANIFEST.sha256 in reference set"}
        for k in ("known_bad_reference", "framing_flip", "order_wording", "degraded_variant")}}}
    assert impact.of_report(broken) == []
    assert impact.of_report({"arms": [], "pairwise": [], "controls": {"status": "not run"}}) == []


def test_a_no_names_the_nearest_change_and_its_worst_case_and_says_the_test_failed():
    rep = _report(LEAD, CLEAR_LEAD, FAR, -FAR, order={"a": _failed(-0.16, -0.29, -0.03)})
    assert _line(rep) == (
        "**Too small to change a result.** Worst-case shift 0.29 points (a). The ranking holds: a and b swap only "
        "if they move 0.40 points in opposite directions (0.11 to spare). a's clear lead over b becomes no clear "
        "difference only if they move 0.30 points in opposite directions (0.01 to spare).")


def test_a_yes_names_the_change_the_shift_reaches():
    rep = _report(LEAD, CLEAR_LEAD, FAR, -FAR, order={"a": _failed(-0.24, -0.4, -0.08)})
    assert _line(rep) == (
        "**Could flip the ranking and end a clear lead.** Worst-case shift 0.40 points (a). The ranking could flip: a "
        "and b swap if "
        "they move 0.40 points in opposite directions (reached exactly). a's clear lead over b becomes no clear "
        "difference if they move 0.30 points in opposite directions (exceeded by 0.10).")


SEED2 = {"self-serve": 3.1905, "done-for-you": 2.5018}  # real seed 2's offers, gap and own-framing test
SEED2_PAIR = [_pair("self-serve", "done-for-you", 0.6888, (0.5454, 0.829), True)]
SEED2_TEST = {"own": _failed(-0.1617, -0.2911, -0.0323, 0.9875), "competitor": {"passed": True}}


def test_a_yes_that_makes_a_clear_lead_unclear_says_the_ranks_would_still_hold():
    """Real seed 2's offers and own-framing test on self-serve, with the reference medians far away: the lead stops
    being clear at 0.2727, the far bound is 0.2911 and the ranks swap only at 0.3444. O23 as measured counted the
    ranks only and said no. (Seed 2's own medians put a nearer change first: the next test.)"""
    means, pairwise = SEED2, SEED2_PAIR
    rep = _report(means, pairwise, FAR, -FAR, framing={"self-serve": SEED2_TEST})
    (e,) = impact.of_report(rep)
    assert (e["far_bound"], e["nearest"]["at"], e["nearest"]["change"], e["could_change"]) == (-0.29, 0.27, "clear",
                                                                                               True)
    assert _line(rep) == (
        "**Could end a clear lead.** Worst-case shift 0.29 points (self-serve, own framing). The ranking holds: "
        "self-serve and done-for-you swap only if they move 0.34 points in opposite directions (0.05 to spare). "
        "self-serve's clear lead over done-for-you becomes no clear difference if they move 0.27 points in opposite "
        "directions (exceeded by 0.02).")
    o23 = impact.limits(means, pairwise, 2.3671, 1.8797, o23=True)["self-serve"]
    assert not impact.reaches(e["far_bound"], min(x["at"] for x in o23))


def test_real_seed_2_s_own_framing_line_names_the_other_offer_s_verdict_and_the_lead_it_also_reaches():
    """With seed 2's own medians, done-for-you (2.5018) is 0.1347 above the known-good median (2.3671): done-for-you
    moved that far down loses its LEAN YES before self-serve's lead stops being clear at 0.2727. The worst case
    reaches both, so the line names both, the lead before the verdict."""
    rep = _report(SEED2, SEED2_PAIR, 2.3671, 1.8797, framing={"self-serve": SEED2_TEST})
    (e,) = impact.of_report(rep)
    assert (e["far_bound"], e["nearest"]["at"], e["nearest"]["change"], e["could_change"]) == (-0.29, 0.13,
                                                                                               "verdict", True)
    assert _line(rep) == (
        "**Could end a clear lead and change a verdict.** Worst-case shift 0.29 points (self-serve, own framing). The "
        "ranking holds: self-serve and done-for-you swap only if they move 0.34 points in opposite directions (0.05 "
        "to spare). self-serve's clear lead over done-for-you becomes no clear difference if they move 0.27 points in "
        "opposite directions (exceeded by 0.02). done-for-you's LEAN YES turns NO if its score falls 0.13 points "
        "(exceeded by 0.16).")


def test_a_gap_that_is_not_clear_is_named_as_such_in_the_line():
    wide = [_pair("a", "b", 0.6, (-0.9, 2.1), False)]
    rep = _report(TWO, wide, FAR, -FAR, order={"a": _failed(0.2, 0.05, 0.35)})
    assert _line(rep) == ("**Could flip the ranking.** Worst-case shift 0.35 points (a). The ranking could flip: a "
                          "and b swap if they move 0.30 points in opposite directions (exceeded by 0.05).")
    near = [_pair("a", "b", 0.6, (-0.1, 1.3), False)]
    rep = _report(TWO, near, FAR, -FAR, order={"a": _failed(0.2, 0.05, 0.35)})
    assert _line(rep).endswith(". The difference between a and b becomes clear if they move 0.05 points in opposite "
                               "directions (exceeded by 0.30).")


def test_a_probe_s_line_names_whose_conclusion_is_nearest_and_the_probe_as_a_reference_offer():
    rep = _report(TWO, CLEAR, 2.3, 1.0, framing={"ref:probe/probe-1": {
        "own": _failed(0.29, 0.17, 0.41, 0.9875), "competitor": {"shift": 0.0, "lo": -1, "hi": 1, "passed": True}}})
    (e,) = impact.of_report(rep)
    assert e["nearest"] == {"at": 0.1, "change": "verdict", "offers": ["b"], "mean": 2.4, "median": "known-good",
                            "value": 2.3}
    assert _line(rep) == (
        "**Could flip the ranking, end a clear lead and change a verdict.** Worst-case shift 0.41 points (measured on "
        "reference offer probe-1, own framing, and assumed to apply to your offers). The ranking could flip: a and b "
        "swap if they move 0.30 points in opposite directions (exceeded by 0.11). a's clear lead over b becomes no "
        "clear difference if they move 0.20 points in opposite directions (exceeded by 0.21). b's LEAN YES turns NO "
        "if its score falls 0.10 points (exceeded by 0.31).")


# --- never "no" when the shift could change something the report states ---

def _slack(means, pairwise, good, bad, moved):
    """How far each thing the report states (and this module covers) is from changing, after each offer's score moves
    by moved[offer]; at 0 or below it has changed. They are: which offer of a pair ranks higher, a gap the report
    calls not clear staying so (its interval, which moves with the difference of the two shifts, still holding 0), a
    gap the report calls clear staying so (its interval still on one side of 0), and each offer's side of the two
    reference medians. Keyed by the offers the statement is about."""
    out = {}
    for p in pairwise:
        d = moved[p["a"]] - moved[p["b"]]
        out[(p["a"], p["b"], "order")] = (p["diff"] + d) * (1 if p["diff"] >= 0 else -1)
        if not p["clear"]:
            out[(p["a"], p["b"], "lower end below 0")] = -(p["ci"][0] + d)
            out[(p["a"], p["b"], "upper end above 0")] = p["ci"][1] + d
        else:
            side = 1 if p["ci"][0] + p["ci"][1] > 0 else -1
            out[(p["a"], p["b"], "interval off 0")] = min(side * (p["ci"][0] + d), side * (p["ci"][1] + d))
    for k, m in means.items():
        for name, median in (("good", good), ("bad", bad)):
            out[(k, name)] = (m + moved[k] - median) * (1 if m >= median else -1)
    return out


def _changes(means, pairwise, good, bad, target, size):
    """Could a shift of `size` change anything the report states, about any offer? The tested offer (any offer, for
    the reference probe) moves up or down by `size`, alone or with one other offer moving as far the other way: the
    worst case the line assumes. The other offer's own statements count too: its verdict, and its gaps to offers
    that did not move."""
    before = _slack(means, pairwise, good, bad, dict.fromkeys(means, 0.0))
    tested = list(means) if target.startswith("ref:probe/") else [target]
    for k, sign, other in itertools.product(tested, (-1, 1), [None, *means]):
        moved = dict.fromkeys(means, 0.0)
        moved[k] = sign * size
        if other not in (None, k):
            moved[other] = -sign * size
        after = _slack(means, pairwise, good, bad, moved)
        if any(after[key] <= 0 and after[key] < before[key] for key in before):
            return True
    return False


def _check(means, pairwise, good, bad, target, far, sign):
    """"No" must mean that no statement changes at the far bound. "Yes" must mean that one changes within 0.01 of
    it: the line decides on numbers rounded to 2 decimals."""
    test = _failed(sign * far / 2, *sorted((sign * far, sign * far / 4)))
    (e,) = impact.of_report(_report(means, pairwise, good, bad, order={target: test}))
    if not e["could_change"]:
        assert not _changes(means, pairwise, good, bad, target, far), e
    else:
        assert _changes(means, pairwise, good, bad, target, far + 0.0101), e
    return e["could_change"]


def test_the_line_never_says_no_when_a_shift_that_size_could_change_what_the_report_states():
    """Every combination of: two offers 0 to 0.6 apart; an interval that starts 0 to 0.9 under the gap (so clear
    gaps, gaps that are not clear, and an interval that ends at 0) and ends 0.05 or 0.5 over it; the pair listed
    either way round; reference medians far away, or 0.05 to 0.25 from an offer; far bounds from 0 to 1, up and
    down; the top offer or the probe as the target. Checked against the brute-force reading above, which shares no
    arithmetic with impact.limits."""
    top, answers = 3.0, []
    for gap, under, over, flip in itertools.product((0.0, 0.1, 0.3, 0.6), (0.0, 0.04, 0.2, 0.3, 0.5, 0.9),
                                                    (0.05, 0.5), (False, True)):
        lo, hi = round(gap - under, 4), round(gap + over, 4)
        pair = _pair("b", "a", -gap, (-hi, -lo), lo > 0) if flip else _pair("a", "b", gap, (lo, hi), lo > 0)
        means = {"a": top, "b": round(top - gap, 4)}
        for good, bad, target, far, sign in itertools.product(
                (FAR, 3.05, 2.75), (-FAR, 2.6, 2.15), ("a", "ref:probe/probe-1"),
                (0.0, 0.01, 0.03, 0.06, 0.12, 0.2, 0.31, 0.5, 1.0), (-1, 1)):
            answers.append(_check(means, [pair], good, bad, target, far, sign))
    assert len(answers) == 31104 and 0.2 < sum(answers) / len(answers) < 0.8  # both answers are well covered


def test_with_three_offers_the_line_never_says_no_when_the_other_offer_could_change_its_gap_to_the_third():
    """The top offer (or the probe) tested, the other two 0.05 to 0.4 apart with intervals that start 0 to 0.3
    under their gap, the top one 0.3 or 0.8 above them, and the known-good median far away or at 2.0, near the
    lowest offer. Checked against the brute-force reading above: the offer that moves the other way can swap the two
    others, or change whether their gap is clear, at that gap's full size."""
    def pair(x, y, gap, under):
        lo, hi = round(gap - under, 4), round(gap + 0.3, 4)
        return _pair(x, y, gap, (lo, hi), lo > 0)

    answers = []
    for g1, g2, under, good, target, far, sign in itertools.product(
            (0.3, 0.8), (0.05, 0.2, 0.4), (0.0, 0.1, 0.3), (FAR, 2.0), ("a", "ref:probe/probe-1"),
            (0.02, 0.04, 0.06, 0.12, 0.25), (-1, 1)):
        means = {"a": 3.0, "b": round(3.0 - g1, 4), "c": round(3.0 - g1 - g2, 4)}
        pairwise = [pair("a", "b", g1, 0.1), pair("a", "c", round(g1 + g2, 4), 0.1), pair("b", "c", g2, under)]
        answers.append(_check(means, pairwise, good, -FAR, target, far, sign))
    assert len(answers) == 720 and 0.2 < sum(answers) / len(answers) < 0.8


def _round4(lo, hi):
    return st.floats(lo, hi).map(lambda x: round(x, 4))


@st.composite
def reports(draw):
    """One to three offers a small gap apart, so that gaps that are not clear are common, with the reference medians
    anywhere on the scale."""
    names = ["a", "b", "c"][:draw(st.integers(1, 3))]
    means, mean = {}, draw(_round4(2.0, 4.5))
    for k in names:
        means[k] = mean
        mean = round(mean - draw(_round4(0.0, 0.8)), 4)
    pairwise = []
    for a, b in itertools.combinations(names, 2):
        diff = round(means[a] - means[b], 4)
        lo, hi = round(diff - draw(_round4(0.0, 1.0)), 4), round(diff + draw(_round4(0.0, 1.0)), 4)
        if draw(st.booleans()):
            pairwise.append(_pair(a, b, diff, (lo, hi), lo > 0))
        else:  # the same pair, listed with the lower offer first
            pairwise.append(_pair(b, a, -diff, (-hi, -lo), lo > 0))
    bad = draw(_round4(1.0, 4.0))
    return means, pairwise, round(bad + draw(_round4(0.0, 2.0)), 4), bad


@settings(max_examples=300, deadline=None)
@given(reports(), st.sampled_from(["top", "ref:probe/probe-1"]), _round4(0.0, 1.0), st.sampled_from([-1, 1]))
def test_the_same_holds_for_random_reports_of_up_to_three_offers(rep, target, far, sign):
    means, pairwise, good, bad = rep
    _check(means, pairwise, good, bad, next(iter(means)) if target == "top" else target, far, sign)


@pytest.mark.parametrize("case", range(40))
def test_a_gap_s_limit_is_the_smallest_opposite_shift_that_changes_what_report_build_says_about_the_pair(case):
    """report.build's paired comparison on random scores: which offer ranks higher, and whether the gap is clear (its
    95% paired bootstrap interval, at the same seed, leaves out 0). Opposite shifts just under the pair's nearest
    limit change neither, in either direction; just over it, one direction changes one of them."""
    rng = np.random.default_rng(case)
    n = int(rng.integers(10, 60))
    x = rng.uniform(1, 5, n)
    y = x - rng.normal(rng.uniform(-0.4, 0.6), rng.uniform(0.2, 1.0), n)

    def says(x, y):
        if x.mean() >= y.mean():
            return "x", stats.paired_diff(x, y, seed=7).lo > 0
        return "y", stats.paired_diff(y, x, seed=7).lo > 0

    top, low = (x, y) if x.mean() >= y.mean() else (y, x)
    d = stats.paired_diff(top, low, seed=7)
    pair = _pair("top", "low", d.estimate, (d.lo, d.hi), d.lo > 0)
    m = min(lim["at"] for lim in impact.limits({"top": top.mean(), "low": low.mean()}, [pair], FAR, -FAR)["top"])
    before = says(x, y)
    s = m * (1 - 1e-6)
    assert says(x - s, y + s) == before and says(x + s, y - s) == before
    s = m * (1 + 1e-6) + 1e-12
    assert says(x - s, y + s) != before or says(x + s, y - s) != before
