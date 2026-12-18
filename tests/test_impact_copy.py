"""The line under each failed framing or order test, as the owner reads it (owner decision O23, copy round 1).

The answer comes first. Then what is at risk, in the report's own words (the verdict label report.md prints, the
ranking, a clear gap), each with the size in points of the move that changes it. Then the worst-case shift and whose
test it was. No method sentences, internal ids or closing definition, and a conclusion two lines share is said once.
report.md nests each line under its control and adds each failed control's answer to its flag; report.json's flags
are untouched."""
import re

import pytest

from ideasim import impact, report
from test_impact_moves import SD, SEED1, SEED2, _build, _controls, _failed, _scores

PROBE = "ref:probe/probe-1"
YES, NO = "**Yes, could change a result:** ", "**No, failed but too small to change a result:** "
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
    "edge of clear": _report(TWO, [_pair("a", "b", 0.6, (0.0, 1.2), False)], order={"a": _test(0.05, 0.35)}),
    "edge of a clear lead": _report(TWO, [_pair("a", "b", 0.6, (0.0, 1.2), True)], order={"a": _test(0.05, 0.35)}),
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
    "alone": _report({"a": 3.0, "b": 2.4, "c": 2.35},
                     [_pair("a", "b", 0.6, (0.4, 0.8), True), _pair("a", "c", 0.65, (0.45, 0.85), True),
                      _pair("b", "c", 0.05, (-0.3, 0.4), False)], order={"a": _test(0.05, 0.2)}),
}


def _said(name):
    return impact.lines(CASES[name])


def _body(text):
    return re.fullmatch(r"\*\*[^*]+:\*\* (.+)\. Worst-case shift .+", text).group(1)


@pytest.mark.parametrize("name", sorted(CASES))
def test_each_line_opens_with_its_answer(name):
    said = _said(name)
    assert said
    for e, text in said:
        assert text.startswith(YES if e["could_change"] else NO), text


def test_a_no_says_once_that_the_test_failed_but_is_too_small():
    ((e, text),) = _said("no")
    assert not e["could_change"]
    assert text.count("failed") == 1 and text.count("too small") == 1
    assert "still fails" not in text and "control" not in text


@pytest.mark.parametrize("name", sorted(CASES))
def test_every_number_is_a_size_in_points(name):
    for _, text in _said(name):
        assert re.findall(r"\d+\.\d\d", text) == re.findall(r"(\d+\.\d\d) points", text), text
        assert not re.search(r"[+-]\d|\d%|\d\.\d{3}", text), text


@pytest.mark.parametrize("name", sorted(CASES))
def test_no_method_sentence_internal_id_or_statistics_word(name):
    banned = ("The line counts", "stands in", "ref:", "could this shift change a conclusion", "far end", "interval",
              "still fails", "A conclusion, for the lines above", "nearest", "limit", "mean ", "median (mean",
              "toward the", "the other way", "t test", "CI")
    for _, text in _said(name):
        assert not [w for w in banned if w in text], text


@pytest.mark.parametrize("name", ["edge of clear", "edge of a clear lead"])
def test_a_limit_of_zero_says_a_shift_of_any_size_could_tip_the_gap(name):
    ((e, text),) = _said(name)
    assert e["nearest"]["at"] == 0
    assert "is on the edge of clear: a shift of any size could tip it if they move in opposite directions" in text
    assert "0.00" not in text and "at all" not in text
    lead = "a's clear lead over b" if name == "edge of a clear lead" else "the difference between a and b"
    assert _body(text).endswith(f"; {lead} is on the edge of clear: a shift of any size could tip it if they move "
                                "in opposite directions")


def test_the_probe_is_named_plainly():
    ((_, text),) = _said("probe")
    assert text.endswith("Worst-case shift 0.41 points (probe offer, own framing).")
    assert "probe-1" not in text and "ref:" not in text


@pytest.mark.parametrize("name", sorted(CASES))
def test_the_ranking_is_on_every_line_of_two_offers_or_more_and_first_when_it_could_change(name):
    rep = CASES[name]
    for e, text in impact.lines(rep):
        body = _body(text)
        if len(rep["arms"]) < 2:
            assert "ranking" not in body and "swap" not in body, text
        elif body != "the same as above":
            assert "the ranking holds" in body or "the ranking could change" in body, text
            assert ("the ranking could change" in body) is body.startswith("the ranking could change"), text


def test_a_ranking_that_could_change_reads_first_with_the_swap_and_its_size():
    ((_, text),) = _said("ranking at risk")
    assert text == ("**Yes, could change a result:** the ranking could change (a and b swap if they move 0.40 points "
                    "in opposite directions); a's clear lead over b becomes no clear difference if they move 0.30 "
                    "points in opposite directions. Worst-case shift 0.40 points (a).")


def test_a_ranking_that_holds_says_only_how_far_the_swap_is():
    ((_, text),) = _said("no")
    assert "; the ranking holds (a and b swap only if they move 0.40 points in opposite directions)." in text


def test_a_gap_between_two_other_offers_names_the_offer_that_moves_alone():
    ((_, text),) = _said("alone")
    assert re.search(r"\b(b|c) alone moves 0\.05 points\b", text), text


def test_a_verdict_near_the_known_bad_median_says_so_in_the_report_s_words():
    ((_, below),) = _said("below known-bad")
    ((_, above),) = _said("above known-bad")
    assert _body(below).startswith("b is no longer below the known-bad median if its score rises 0.05 points; ")
    assert _body(above).startswith("b drops below the known-bad median if its score falls 0.05 points; ")


def test_a_conclusion_two_lines_share_is_said_in_full_once():
    (_, first), (_, second) = _said("seed 2, both")
    assert first == ("**Yes, could change a result:** done-for-you's LEAN YES turns NO if its score falls 0.13 points; "
                     "the ranking holds (self-serve and done-for-you swap only if they move 0.34 points in opposite "
                     "directions). Worst-case shift 0.29 points (self-serve, own framing).")
    assert second == ("**Yes, could change a result:** the ranking could change (self-serve and done-for-you swap if "
                      "they move 0.34 points in opposite directions); done-for-you's LEAN YES is at risk, as above. "
                      "Worst-case shift 0.40 points (self-serve).")


def test_two_lines_that_hold_the_same_results_say_so_in_four_words():
    (_, first), (_, second) = _said("seed 2, the same twice")
    assert _body(first).startswith("done-for-you's LEAN YES turns NO if its score falls 0.13 points")
    assert second == ("**Yes, could change a result:** the same as above. Worst-case shift 0.30 points "
                      "(self-serve).")


@pytest.mark.parametrize("name", sorted(CASES))
def test_no_clause_with_a_number_is_said_twice(name):
    clauses = [c for _, text in _said(name) for c in _body(text).split("; ") if re.search(r"\d", c)]
    assert len(clauses) == len(set(clauses)), clauses


# --- in report.md, from report.build ------------------------------------------------------------------------------

def _md(means, controls):
    """report.md of a report.build on these means, with the verdicts controls.run_all gives by its rule."""
    scores, ref = _scores(means, SD), controls["results"]["known_bad_reference"]
    for res in controls["results"].values():
        res.setdefault("detail", "")
    controls["verdicts"] = [
        {"arm": k, "mean": round(float(v.mean()), 4), "good_median": ref["good_median"],
         "bad_median": ref["bad_median"],
         "verdict": f"{'above' if v.mean() > ref['good_median'] else 'below'} known-good median",
         "below_bad_median": bool(v.mean() < ref["bad_median"])} for k, v in scores.items()]
    rep = _build(scores, controls)
    report.finalise(rep)
    return rep, report.render_md(rep)


@pytest.fixture(scope="module")
def seed2():
    """Real seed 2's means and medians, and its two failed tests on self-serve: own framing (far bound -0.29) and
    order (-0.40)."""
    controls = _controls(2.3671, 1.8797, framing={"self-serve": _own(-0.2911, -0.0323)},
                         order={"self-serve": _test(-0.40, -0.08)})
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(report.ssr, "qualify", lambda scorer: {})
        return _md(SEED2, controls)


@pytest.fixture(scope="module")
def seed1():
    """Real seed 1's means and medians and its own-framing test: a no."""
    controls = _controls(2.4065, 2.117, framing={"self-serve": _own(-0.2153, -0.0137)})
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
    for _, text in impact.lines(rep):
        for x, now, then in re.findall(r"(\S+)'s (LEAN YES|NO) turns (NO|LEAN YES)", text):
            assert words[x] == now and then != now, (text, words)
            seen += 1
        for x, now in re.findall(r"(\S+)'s (LEAN YES|NO) is at risk", text):
            assert words[x] == now, (text, words)
    assert seen


def test_each_line_is_nested_under_its_control_in_report_md(seed2):
    rep, md = seed2
    lines = md.splitlines()
    for name in ("framing_flip", "order_wording"):
        at = next(i for i, ln in enumerate(lines) if ln.startswith(f"- {name}: FAIL."))
        mine = [f"  - {text}" for e, text in impact.lines(rep) if e["control"] == name]
        assert mine and lines[at + 1:at + 1 + len(mine)] == mine
        assert not lines[at + 1 + len(mine)].startswith("  ")


def test_no_closing_definition_follows_the_controls(seed2):
    _, md = seed2
    controls = md.split("## Controls\n", 1)[1].split("\n## ", 1)[0]
    assert controls.rstrip().splitlines()[-1].startswith(("- ", "  - "))
    assert "A conclusion" not in md and "fails either way" not in md


def test_a_failed_control_s_flag_carries_its_answer_in_report_md_only(seed1, seed2):
    rep1, md1 = seed1
    rep2, md2 = seed2
    assert "- control failed: framing_flip (no, too small to change a result)" in md1.splitlines()
    assert "- control failed: framing_flip (yes, could change a result)" in md2.splitlines()
    assert "- control failed: order_wording (yes, could change a result)" in md2.splitlines()
    for rep in (rep1, rep2):
        assert [f for f in rep["flags"] if f.startswith("control failed: ")] == [
            f"control failed: {k}" for k, r in sorted(rep["controls"]["results"].items()) if not r["passed"]]
        assert not any("could change" in f or "too small" in f for f in rep["flags"])


def test_a_failed_control_with_no_line_keeps_its_flag_as_it_was(seed2):
    rep, md = seed2
    rep = {**rep, "controls": {**rep["controls"], "results": {
        **rep["controls"]["results"], "degraded_variant": {"passed": False, "detail": "x"}}}}
    report.finalise(rep)
    md = report.render_md(rep)
    assert "- control failed: degraded_variant" in md.splitlines()


def test_a_report_without_answers_renders_no_line_and_plain_flags(seed2):
    rep, _ = seed2
    bare = {k: v for k, v in rep.items() if k != "control_impact"}
    md = report.render_md(bare)
    assert "could change a result" not in md and "too small to change" not in md
    assert not [ln for ln in md.splitlines() if ln.startswith("  - ")]
    assert "- control failed: framing_flip" in md.splitlines()
