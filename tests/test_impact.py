"""src/ideasim/impact.py: for each failed framing or order test, whether its shift could change the ranking of the
offers or an offer's verdict (owner decision O23). It reads a finished report and never decides pass or fail."""
import itertools

import pytest
from hypothesis import given, settings, strategies as st

from ideasim import impact

FAR = 100.0  # verdict thresholds this far away never set the nearest limit


def _pair(a, b, diff, ci, clear):
    return {"a": a, "b": b, "diff": diff, "ci": list(ci), "clear": clear}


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


def test_a_clear_gap_sets_half_its_size_for_both_offers():
    """Shifts in opposite directions on the two offers swap their ranks at half the gap."""
    for offer in ("a", "b"):
        near = _nearest(offer, TWO, CLEAR)
        assert near["at"] == pytest.approx(0.3) and near["change"] == "order" and near["offers"] == ["a", "b"]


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


def test_the_report_s_own_clear_field_is_used_not_one_recomputed_from_rounded_bounds():
    """report.json rounds the interval to 4 decimals; `clear` was decided on the unrounded bounds."""
    rounded_up = [_pair("a", "b", 0.6, (0.0001, 1.2), False)]
    assert _nearest("a", TWO, rounded_up)["at"] == 0.0
    rounded_down = [_pair("a", "b", 0.6, (0.0, 1.2), True)]
    assert _nearest("a", TWO, rounded_down)["at"] == pytest.approx(0.3)


@pytest.mark.parametrize("mean, good, bad, at, median", [
    (2.5, 2.3, 1.0, 0.2, "known-good"), (2.0, 2.3, 1.0, 0.3, "known-good"),
    (2.0, 2.6, 1.9, 0.1, "known-bad"), (1.5, 2.5, 1.8, 0.3, "known-bad"),
])
def test_an_offer_s_verdict_changes_where_its_mean_crosses_a_reference_median(mean, good, bad, at, median):
    near = _nearest("a", {"a": mean}, [], good, bad)
    assert near["at"] == pytest.approx(at)
    assert (near["change"], near["median"], near["offers"]) == ("verdict", median, ["a"])


def test_a_gap_between_two_other_offers_sets_nothing_for_a_third():
    means = {"a": 3.0, "b": 2.9, "c": 1.0}
    pairwise = [_pair("a", "b", 0.1, (-0.2, 0.4), False), _pair("a", "c", 2.0, (1.5, 2.5), True),
                _pair("b", "c", 1.9, (1.4, 2.4), True)]
    assert _nearest("c", means, pairwise)["at"] == pytest.approx(0.95)
    assert _nearest("a", means, pairwise)["at"] == pytest.approx(0.05)


def test_the_reference_probe_is_held_to_the_nearest_limit_of_any_offer_and_an_offer_to_its_own():
    limits = impact.limits({"a": 3.0, "b": 2.4}, CLEAR, good_median=2.3, bad_median=1.0)
    assert min(x["at"] for x in impact.target_limits("a", limits)) == pytest.approx(0.3)
    assert min(x["at"] for x in impact.target_limits("ref:probe/probe-1", limits)) == pytest.approx(0.1)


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
    (e,) = impact.of_report(_report(TWO, CLEAR, FAR, -FAR, order={"a": _failed(0.2, 0.05, 0.35)}))
    assert (e["shift"], e["far_bound"], e["nearest"]["at"], e["could_change"]) == (0.2, 0.35, 0.3, True)
    (e,) = impact.of_report(_report(TWO, CLEAR, FAR, -FAR, order={"a": _failed(-0.2, -0.29, -0.11)}))
    assert (e["far_bound"], e["could_change"]) == (-0.29, False)


def test_a_far_bound_equal_to_the_limit_reaches_it():
    (e,) = impact.of_report(_report(TWO, CLEAR, FAR, -FAR, order={"a": _failed(-0.2, -0.3, -0.1)}))
    assert e["could_change"] is True


def test_the_answer_follows_from_the_two_numbers_the_line_prints():
    """Far bound 0.2951 and limit 0.3049 both print as 0.30. The line must not print "0.30 ... short of 0.30"."""
    pairwise = [_pair("a", "b", 0.6098, (0.4, 0.8), True)]
    (e,) = impact.of_report(_report(TWO, pairwise, FAR, -FAR, order={"a": _failed(0.2, 0.1, 0.2951)}))
    assert (e["far_bound"], e["nearest"]["at"], e["could_change"]) == (0.3, 0.3, True)
    assert "+0.30 at the far end" in impact.line(e) and "That reaches 0.30" in impact.line(e)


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


START = "order_wording, a, reversed order and reworded questions: could this change the ranking or a verdict? "


def test_a_no_names_the_shift_its_far_bound_and_the_nearest_change_and_says_the_control_still_fails():
    (e,) = impact.of_report(_report(TWO, CLEAR, FAR, -FAR, order={"a": _failed(-0.16, -0.29, -0.03)}))
    assert impact.line(e) == (
        START + "No. The shift is -0.16, and -0.29 at the far end of its 97.5% interval. That is short of 0.30, "
        "where a and b swap ranks if their scores move that far in opposite directions (half of their 0.60 gap). "
        "The control still fails.")


def test_a_yes_names_the_change_the_shift_reaches():
    (e,) = impact.of_report(_report(TWO, CLEAR, 2.3, 1.0, order={"a": _failed(-0.24, -0.4, -0.08)}))
    assert impact.line(e) == (
        START + "Yes. The shift is -0.24, and -0.40 at the far end of its 97.5% interval. That reaches 0.30, "
        "where a and b swap ranks if their scores move that far in opposite directions (half of their 0.60 gap).")


def test_a_gap_that_is_not_clear_is_named_as_such_in_the_line():
    wide = [_pair("a", "b", 0.6, (-0.9, 2.1), False)]
    (e,) = impact.of_report(_report(TWO, wide, FAR, -FAR, order={"a": _failed(0.2, 0.05, 0.35)}))
    assert impact.line(e).endswith("That reaches 0.30, where a and b swap ranks if their scores move that far in "
                                   "opposite directions (half of their 0.60 gap, which is not clear).")
    near = [_pair("a", "b", 0.6, (-0.1, 1.3), False)]
    (e,) = impact.of_report(_report(TWO, near, FAR, -FAR, order={"a": _failed(0.2, 0.05, 0.35)}))
    assert impact.line(e).endswith("That reaches 0.05, where the difference between a and b, not clear now, becomes "
                                   "clear if their scores move that far in opposite directions (its 95% interval "
                                   "is -0.10 to 1.30).")


def test_a_probe_s_line_says_whose_conclusion_is_nearest_and_why_the_probe_takes_it():
    rep = _report(TWO, CLEAR, 2.3, 1.0, framing={"ref:probe/probe-1": {
        "own": _failed(0.29, 0.17, 0.41, 0.9875), "competitor": {"shift": 0.0, "lo": -1, "hi": 1, "passed": True}}})
    (e,) = impact.of_report(rep)
    assert e["nearest"] == {"at": 0.1, "change": "verdict", "offers": ["b"], "mean": 2.4, "median": "known-good",
                            "value": 2.3}
    assert impact.line(e) == (
        "framing_flip, ref:probe/probe-1, own framing: could this change the ranking or a verdict? Yes. The shift "
        "is +0.29, and +0.41 at the far end of its 98.75% interval. That reaches 0.10, where b's verdict changes if "
        "its score moves that far (mean 2.40, known-good median 2.30). A reference probe stands in for every offer, "
        "so the nearest change of any offer counts.")


# --- never "no" when the shift could change something the report states ---

def _slack(means, pairwise, good, bad, moved):
    """How far each thing the report states (and this module covers) is from changing, after each offer's score moves
    by moved[offer]; at 0 or below it has changed. They are: which offer of a pair ranks higher, a gap the report
    calls not clear staying so (its interval, which moves with the difference of the two shifts, still holding 0),
    and each offer's side of the two reference medians. Keyed by the offers the statement is about."""
    out = {}
    for p in pairwise:
        d = moved[p["a"]] - moved[p["b"]]
        out[(p["a"], p["b"], "order")] = (p["diff"] + d) * (1 if p["diff"] >= 0 else -1)
        if not p["clear"]:
            out[(p["a"], p["b"], "lower end below 0")] = -(p["ci"][0] + d)
            out[(p["a"], p["b"], "upper end above 0")] = p["ci"][1] + d
    for k, m in means.items():
        for name, median in (("good", good), ("bad", bad)):
            out[(k, name)] = (m + moved[k] - median) * (1 if m >= median else -1)
    return out


def _changes(means, pairwise, good, bad, target, size):
    """Could shifts of `size`, up, down or none on each offer, change a statement about the target (about any offer,
    for the reference probe)?"""
    before = _slack(means, pairwise, good, bad, dict.fromkeys(means, 0.0))
    about = set(means) if target.startswith("ref:probe/") else {target}
    for signs in itertools.product((-1, 0, 1), repeat=len(means)):
        after = _slack(means, pairwise, good, bad, {k: s * size for k, s in zip(means, signs)})
        if any(after[key] <= 0 and after[key] < before[key] for key in before if about & set(key)):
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
