"""The move a line names changes the statement it names (owner decision O23).

A line under a failed framing or order test says at what size a conclusion of the report changes and how the scores
would have to move for it to: "done-for-you's verdict changes if its score moves that far toward the known-good
median", "a and b swap ranks if their scores move that far in opposite directions". These tests read that move from
the line's words, as the owner reads them, apply it to per-persona scores just past the size the line prints, and redo
report.build: the statement the line names must change. Words that fix a direction must hold in that direction; words
that leave it open must hold in one of them. A line that ties the move of an offer it does not test to the sign of the
printed shift ("the other way") is read that way, and fails where that direction changes nothing."""
import itertools
import re
from types import SimpleNamespace as NS

import numpy as np
import pytest

from ideasim import impact, report

PROBE = "ref:probe/probe-1"


@pytest.fixture(autouse=True)
def _no_scorer_check(monkeypatch):
    """report.build also scores a held-out set with the run's scorer. That says nothing about the offers."""
    monkeypatch.setattr(report.ssr, "qualify", lambda scorer: {})


def _scores(means, sd, n=80, seed=0):
    """Per-persona scores with exactly these means; sd[k] is offer k's own noise, and a noise all offers share
    (which a paired comparison cancels) keeps them looking like scores."""
    rng = np.random.default_rng(seed)
    shared = rng.normal(0, 0.4, n)
    out = {}
    for k, m in means.items():
        x = shared + rng.normal(0, sd[k], n)
        out[k] = m + x - x.mean()
    return out


def _controls(good, bad, framing=None, order=None):
    return {"status": "run", "passed": False, "results": {
        "known_bad_reference": {"passed": True, "good_median": good, "bad_median": bad},
        "framing_flip": {"passed": False, "detail": "", "offers": framing or {}},
        "order_wording": {"passed": False, "detail": "", "offers": order or {}}}}


def _failed(far, level=0.975):
    """A failed test whose interval runs from a quarter of the far bound to the far bound."""
    lo, hi = sorted((far, far / 4))
    return {"shift": far / 2, "lo": lo, "hi": hi, "level": level, "passed": False}


def _build(scores, controls, seed=1):
    """report.build on these scores, with the least of a run around it."""
    n = len(next(iter(scores.values())))
    personas = [{"id": f"p{i:03d}", "segment": "all"} for i in range(n)]
    arms = [NS(name=k) for k in scores]
    ctx = NS(cfg=NS(seed=seed, backend_name="mock"), idea=NS(arms=arms, title="t", category="c", sha256="s"),
             personas=personas, objection_q="q", plan={"segments": []}, grounding=NS(fidelity="f", source="s"),
             scorer=NS(name="s", embedder=NS(name="hashing")), run_id="r", gw=NS(model_for=lambda role: "m"))
    base = {(p["id"], a.name): {"_dist": [0.0], "_score": float(scores[a.name][i]), "q": ""}
            for i, p in enumerate(personas) for a in arms}
    return report.build(ctx, base, scores, controls)


def _statement(text, controls):
    """The statement a line names, as a function of the scores (what report.build, or the verdict rule, then says),
    the offers it is about, and the move its words name."""
    res = controls["results"]["known_bad_reference"]
    if m := re.search(r"where (\S+) and (\S+) swap ranks (if .+?) \(", text):
        a, b, how = m.groups()

        def says(scores):
            order = [x["arm"] for x in _build(scores, controls)["arms"]]
            return order.index(a) < order.index(b)
    elif m := re.search(r"where the difference between (\S+) and (\S+), (?:not )?clear now, "
                        r"(?:stops being|becomes) clear (if .+?) \(its 95%", text):
        a, b, how = m.groups()

        def says(scores):
            (p,) = [p for p in _build(scores, controls)["pairwise"] if {p["a"], p["b"]} == {a, b}]
            return p["a"] if p["clear"] else None
    elif m := re.search(r"where (\S+)'s verdict changes (if .+?) \(mean [\d.]+, (known-good|known-bad) median", text):
        a, how, median = m.groups()
        b = None
        value = res["good_median"] if median == "known-good" else res["bad_median"]

        def says(scores):
            mean = float(scores[a].mean())
            return mean > value if median == "known-good" else mean < value
    else:
        pytest.fail(f"no statement read from: {text}")
    return says, a, b, how


def _moves(how, a, b, e, scores, controls):
    """The moves the words allow, each {offer: +1 up or -1 down}, and whether the words fix them (all must change the
    statement) or leave the direction open (one must)."""
    res = controls["results"]["known_bad_reference"]
    against = 1 if e["far_bound"] < 0 else -1  # "the other way": against the shift the line prints
    if how == "if their scores move that far in opposite directions":
        return [{a: 1, b: -1}, {a: -1, b: 1}], False
    if m := re.fullmatch(r"if (\S+)'s score alone moves that far", how):
        return [{m.group(1): 1}, {m.group(1): -1}], False
    if m := re.fullmatch(r"if (\S+)'s score moves that far the other way", how):
        return [{m.group(1): against}], True
    if how == "if its score moves that far the other way":
        return [{a: against}], True
    if m := re.fullmatch(r"if its score moves that far toward the (known-good|known-bad) median", how):
        value = res["good_median" if m.group(1) == "known-good" else "bad_median"]
        return [{a: 1 if value > scores[a].mean() else -1}], True
    if how == "if its score moves that far":
        return [{a: 1}, {a: -1}], False
    pytest.fail(f"no move read from: {how}")


def _moved(scores, move, size):
    return {k: v + move.get(k, 0) * size for k, v in scores.items()}


def _check(scores, controls):
    """Each line of the report built on these scores: the move it names, just past the size it prints (which is
    rounded to 2 decimals), changes the statement it names. Where it says the ranks still hold at the far bound and
    swap only at a larger size, the same move holds them at the first and swaps them past the second."""
    rep = _build(scores, controls)
    lines = []
    for e in rep["control_impact"]:
        text = impact.line(e)
        says, a, b, how = _statement(text, controls)
        moves, fixed = _moves(how, a, b, e, scores, controls)
        size = float(re.search(r"(?:reaches|is short of) (\d+\.\d\d), where", text).group(1)) + 0.0051
        before = says(scores)
        changed = [says(_moved(scores, m, size)) != before for m in moves]
        assert (all(changed) if fixed else any(changed)), (text, moves, changed)
        if m := re.search(r"Their ranks would still hold at (\d+\.\d\d): they swap only at (\d+\.\d\d)\.", text):
            order = _statement(f"where {a} and {b} swap ranks {how} (", controls)[0]
            hold, swap = float(m.group(1)), float(m.group(2)) + 0.0051
            assert all(order(_moved(scores, mv, hold)) == order(scores) for mv in moves), text
            assert any(order(_moved(scores, mv, swap)) != order(scores) for mv in moves), text
        lines.append(text)
    return lines


SEED1 = {"self-serve": 3.3081, "done-for-you": 2.6471}  # real seed 1's means and medians (report.json)
SEED2 = {"self-serve": 3.1905, "done-for-you": 2.5018}  # real seed 2's
SD = {"self-serve": 0.3, "done-for-you": 0.3}


@pytest.mark.parametrize("sign", [-1, 1])
def test_real_seed_2_s_line_names_a_move_of_done_for_you_that_turns_its_verdict(sign):
    """Seed 2's own-framing test on self-serve, far bound 0.2911 either way. The nearest change is done-for-you's
    verdict, 0.1347 above the known-good median: done-for-you moving that far down turns it, whichever way
    self-serve's shift points. Moving it up changes nothing."""
    test = {"own": _failed(sign * 0.2911, 0.9875), "competitor": {"passed": True}}
    (text,) = _check(_scores(SEED2, SD), _controls(2.3671, 1.8797, framing={"self-serve": test}))
    assert "Yes." in text and "where done-for-you's verdict changes" in text


@pytest.mark.parametrize("sign", [-1, 1])
@pytest.mark.parametrize("far", [0.2153, 0.255])
def test_real_seed_1_s_line_names_a_move_of_done_for_you_that_turns_its_verdict(far, sign):
    """Seed 1's own-framing test on self-serve: at its real far bound, 0.2153, a "no" short of done-for-you's verdict
    at 0.2406; at 0.255, a "yes". Either way the line names that verdict and a move of done-for-you that turns it."""
    test = {"own": _failed(sign * far, 0.9875), "competitor": {"passed": True}}
    (text,) = _check(_scores(SEED1, SD), _controls(2.4065, 2.117, framing={"self-serve": test}))
    assert ("Yes." if far > 0.24 else "No.") in text and "where done-for-you's verdict changes" in text


@pytest.mark.parametrize("sign", [-1, 1])
def test_real_seed_1_s_probe_line_names_a_move_of_done_for_you_that_turns_its_verdict(sign):
    (text,) = _check(_scores(SEED1, SD), _controls(2.4065, 2.117, order={PROBE: _failed(sign * 0.4078)}))
    assert "where done-for-you's verdict changes" in text


@pytest.mark.parametrize("sign", [-1, 1])
def test_a_gap_between_two_other_offers_changes_under_the_move_the_line_names(sign):
    """a is tested and sits far above b and c, which are 0.05 apart: the nearest change is that gap, and the line
    names one of b and c moving alone."""
    scores = _scores({"a": 3.0, "b": 2.4, "c": 2.35}, {"a": 0.05, "b": 0.05, "c": 0.3})
    (text,) = _check(scores, _controls(10.0, -10.0, order={"a": _failed(sign * 0.12)}))
    assert re.search(r"where (b and c swap ranks|the difference between b and c)", text), text


@pytest.mark.parametrize("case", range(60))
def test_on_random_reports_every_line_names_a_move_that_changes_what_it_names(case):
    """Two or three offers a random distance apart, each with its own noise (so gaps are clear or not), reference
    medians near an offer or far away, and one failed test on the top offer, the second offer or the probe, its far
    bound up or down."""
    rng = np.random.default_rng(case)
    names = ["a", "b", "c"][:int(rng.integers(2, 4))]
    means, mean = {}, float(rng.uniform(2.5, 4.0))
    for k in names:
        means[k], mean = round(mean, 4), mean - float(rng.uniform(0.02, 0.8))
    sd = {k: float(rng.uniform(0.05, 0.6)) for k in names}
    anchor = means[names[int(rng.integers(0, len(names)))]]
    good = round(anchor + float(rng.uniform(-0.3, 0.3)), 4) if rng.random() < 0.7 else 10.0
    bad = round(min(good, anchor) - float(rng.uniform(0.0, 0.5)), 4)
    target = [names[0], names[1], PROBE][int(rng.integers(0, 3))]
    far = float(rng.choice([-1, 1]) * rng.uniform(0.02, 0.6))
    order = rng.random() < 0.5
    test = _failed(far) if order else {"own": _failed(far, 0.9875), "competitor": {"passed": True}}
    controls = _controls(good, bad, **({"order": {target: test}} if order else {"framing": {target: test}}))
    assert len(_check(_scores(means, sd, n=int(rng.integers(30, 90)), seed=case), controls)) == 1


def test_the_reading_above_takes_the_other_way_against_the_printed_shift():
    """The words of repair round 1, "if its score moves that far the other way", read on seed 2: against self-serve's
    negative shift, done-for-you moves up, away from the known-good median, and its verdict holds. So a line in
    those words fails the check above."""
    scores, controls = _scores(SEED2, SD), _controls(2.3671, 1.8797)
    e = {"far_bound": -0.29}
    says, a, b, how = _statement("where done-for-you's verdict changes if its score moves that far the other way "
                                 "(mean 2.50, known-good median 2.37).", controls)
    moves, fixed = _moves(how, a, b, e, scores, controls)
    assert (moves, fixed) == ([{"done-for-you": 1}], True)
    assert says(_moved(scores, moves[0], 0.1398)) == says(scores)
    assert says(_moved(scores, {"done-for-you": -1}, 0.1398)) != says(scores)


def _pair(a, b, diff, ci, clear):
    return {"a": a, "b": b, "diff": diff, "ci": list(ci), "clear": clear}


THREE = {"a": 3.0, "b": 2.4, "c": 2.35}
KINDS = {  # (change, held for another offer) -> means, pairwise, known-good median
    ("order", False): ({"a": 3.0, "b": 2.4}, [_pair("a", "b", 0.6, (-0.9, 2.1), False)], 10.0),
    ("clear", False): ({"a": 3.0, "b": 2.2}, [_pair("a", "b", 0.8, (0.6, 1.0), True)], 10.0),
    ("verdict", False): ({"a": 3.0, "b": 2.2}, [_pair("a", "b", 0.8, (0.6, 1.0), True)], 2.95),
    ("verdict", True): ({"a": 3.0, "b": 2.4}, [_pair("a", "b", 0.6, (0.4, 0.8), True)], 2.3),
    ("order", True): (THREE, [_pair("a", "b", 0.6, (0.4, 0.8), True), _pair("a", "c", 0.65, (0.45, 0.85), True),
                              _pair("b", "c", 0.05, (-0.3, 0.4), False)], 10.0),
    ("clear", True): ({"a": 3.0, "b": 2.4, "c": 1.9},
                      [_pair("a", "b", 0.6, (0.4, 0.8), True), _pair("a", "c", 1.1, (0.9, 1.3), True),
                       _pair("b", "c", 0.5, (0.1, 0.9), True)], 10.0),
}


@pytest.mark.parametrize("kind", sorted(KINDS))
@pytest.mark.parametrize("sign", [-1, 1])
def test_every_wording_the_line_uses_has_a_reading_above(kind, sign):
    """Each kind of nearest change, the tested offer's own and one held for another offer, worded both ways round:
    the reading above knows the words. A new wording must come with its reading."""
    means, pairwise, good = KINDS[kind]
    controls = _controls(good, -10.0, order={"a": _failed(sign * 0.2)})
    rep = {"arms": [{"arm": k, "mean": m} for k, m in means.items()], "pairwise": pairwise, "controls": controls}
    (e,) = impact.of_report(rep)
    assert (e["nearest"]["change"], "other_way" in e["nearest"]) == kind
    says, a, b, how = _statement(impact.line(e), controls)
    moves, _ = _moves(how, a, b, e, {k: np.full(3, m) for k, m in means.items()}, controls)
    assert moves and all(set(m) <= set(means) for m in moves)
