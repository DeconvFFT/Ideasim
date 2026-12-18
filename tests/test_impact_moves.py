"""The moves a line names change the statements it names (owner decision O23).

A line under a failed framing or order test says what result is at risk, at what size it changes and how the scores
would have to move for it to: "done-for-you's LEAN YES turns NO if its score falls 0.13 points", "the ranking holds
(a and b swap only if they move 0.34 points in opposite directions)". These tests read each move from the line's
words, as the owner reads them, apply it to per-persona scores just past the size the line prints, and redo
report.build: the statement the clause names must change. Words that fix a direction must hold in that direction;
words that leave it open must hold in one of them. A line that ties the move of an offer it does not test to the sign
of the printed shift ("the other way") is read that way, and fails where that direction changes nothing."""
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


SIZE = r"(?: (\d+\.\d\d) points| at all)?"
ANSWER = (r"\*\*(Yes, could change a result|No, failed but too small to change a result):\*\* (.+)\. "
          r"Worst-case shift (\d+\.\d\d) points \((.+)\)\.")
CLEAR = (r"(?P<a>\S+)'s clear lead over (?P<b>\S+) becomes no clear difference (?P<only>only )?(?P<how>if .+)",
         r"the difference between (?P<a>\S+) and (?P<b>\S+) becomes clear (?P<only>only )?(?P<how>if .+)",
         r"(?P<a>\S+)'s clear lead over (?P<b>\S+) is on the edge of clear: a shift of any size could tip it "
         r"(?P<how>if .+)",
         r"the difference between (?P<a>\S+) and (?P<b>\S+) is on the edge of clear: a shift of any size could tip "
         r"it (?P<how>if .+)")


def _clauses(text):
    """A line as the owner reads it: the answer, the clauses between it and the worst case, and the worst case."""
    m = re.fullmatch(ANSWER, text)
    assert m, text
    return m.group(1).startswith("Yes"), m.group(2).split("; "), float(m.group(3))


def _statement(clause, controls):
    """What a clause names: kind (order, clear or verdict), the offers a and b (b None for a verdict), the move its
    words name (how), whether it says the statement is at risk, `says` (the statement as a function of the scores:
    what report.build, or the verdict rule, then says) and `now` (for a verdict, whether the words put the offer
    above the known-good median, or below the known-bad one)."""
    res = controls["results"]["known_bad_reference"]
    if m := re.fullmatch(r"the ranking (could change|holds) \((\S+) and (\S+) swap (only )?(if .+)\)", clause):
        risk, a, b, only, how = m.groups()

        def says(scores):
            order = [x["arm"] for x in _build(scores, controls)["arms"]]
            return order.index(a) < order.index(b)
        return {"kind": "order", "a": a, "b": b, "how": how, "risk": risk == "could change", "says": says}
    for pattern in CLEAR:
        if m := re.fullmatch(pattern, clause):
            a, b = m["a"], m["b"]

            def says(scores):
                (p,) = [p for p in _build(scores, controls)["pairwise"] if {p["a"], p["b"]} == {a, b}]
                return p["a"] if p["clear"] else None
            return {"kind": "clear", "a": a, "b": b, "how": m["how"], "risk": not m.groupdict().get("only"),
                    "says": says}
    if m := re.fullmatch(r"(\S+)'s (LEAN YES|NO) turns (NO|LEAN YES) (only )?(if its score .+)", clause):
        a, now, then, only, how = m.groups()
        assert now != then, clause
        return {"kind": "verdict", "a": a, "b": None, "how": how, "risk": not only, "now": now == "LEAN YES",
                "says": lambda scores: float(scores[a].mean()) > res["good_median"],
                "rule": lambda scores: float(scores[a].mean()) > res["good_median"]}
    if m := re.fullmatch(r"(\S+) (drops below|is no longer below) the known-bad median (only )?(if its score .+)",
                         clause):
        a, where, only, how = m.groups()
        return {"kind": "verdict", "a": a, "b": None, "how": how, "risk": not only, "now": where != "drops below",
                "says": lambda scores: float(scores[a].mean()) < res["bad_median"],
                "rule": lambda scores: float(scores[a].mean()) < res["bad_median"]}
    pytest.fail(f"no statement read from: {clause}")


def _moves(how, a, b, e):
    """The moves the words allow, each {offer: +1 up or -1 down}, whether the words fix them (all must change the
    statement) or leave the direction open (one must), and the size they name (0 for "at all", or none)."""
    against = 1 if e["far_bound"] < 0 else -1  # "the other way": against the shift the line prints
    if m := re.fullmatch(r"if they move" + SIZE + r" in opposite directions", how):
        return [{a: 1, b: -1}, {a: -1, b: 1}], False, float(m.group(1) or 0)
    if m := re.fullmatch(r"if (\S+) alone moves" + SIZE, how):
        return [{m.group(1): 1}, {m.group(1): -1}], False, float(m.group(2) or 0)
    if m := re.fullmatch(r"if its score (falls|rises)" + SIZE, how):
        return [{a: -1 if m.group(1) == "falls" else 1}], True, float(m.group(2) or 0)
    if m := re.fullmatch(r"if its score moves" + SIZE + " the other way", how):
        return [{a: against}], True, float(m.group(1) or 0)
    pytest.fail(f"no move read from: {how}")


def _moved(scores, move, size):
    return {k: v + move.get(k, 0) * size for k, v in scores.items()}


def _resolve(clause, above):
    """A clause said in short ("..., as above") as the clause of the line above that it names."""
    m = (re.fullmatch(r"(the ranking (?:could change|holds)), as above", clause)
         or re.fullmatch(r"(.+) (?:is at risk|holds), as above", clause))
    if not m:
        return clause
    head = m.group(1)
    bad = re.fullmatch(r"(\S+)'s place against the known-bad median", head)
    hits = [c for c in above if (re.match(rf"{re.escape(bad.group(1))} (drops below|is no longer below) the known-bad "
                                          r"median ", c) if bad else c.startswith(head + " "))]
    assert len(hits) == 1, (clause, above)
    return hits[0]


def _check(scores, controls):
    """Each line of the report built on these scores, read as the owner reads it. The answer is the entry's, and the
    worst case its far bound. Each clause's move, just past the size it prints (rounded to 2 decimals), changes the
    statement it names, in every direction the words fix and in one of the directions they leave open. A ranking
    that holds also holds at the worst case. A verdict's label is the report's. Each line names its nearest change
    and, with two offers or more, the ranking. "As above" reads the line above."""
    rep = _build(scores, controls)
    lines, above = [], []
    for e, text in impact.lines(rep):
        yes, clauses, worst = _clauses(text)
        assert yes is e["could_change"] and worst == abs(e["far_bound"]), text
        full = above if clauses == ["the same as above"] else [_resolve(c, above) for c in clauses]
        kinds = []
        for clause in full:
            st = _statement(clause, controls)
            moves, fixed, size = _moves(st["how"], st["a"], st["b"], e)
            before = st["says"](scores)
            changed = [st["says"](_moved(scores, m, size + 0.0051)) != before for m in moves]
            assert (all(changed) if fixed else any(changed)), (text, clause, moves, changed)
            if st["kind"] == "order":
                assert yes or not st["risk"], text
                if not st["risk"]:
                    assert all(st["says"](_moved(scores, m, worst)) == before for m in moves), (text, clause)
            else:
                assert st["risk"] is yes, (text, clause)
            if st["kind"] == "verdict":
                assert st["now"] is st["rule"](scores), (text, clause)
            kinds.append(st["kind"])
        assert e["nearest"]["change"] in kinds and ("order" in kinds) is (len(rep["arms"]) > 1), text
        if kinds == ["order"]:
            assert _statement(full[0], controls)["risk"] is yes, text
        above = full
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
    assert text.startswith("**Yes, could change a result:** done-for-you's LEAN YES turns NO if its score falls ")


@pytest.mark.parametrize("sign", [-1, 1])
@pytest.mark.parametrize("far", [0.2153, 0.255])
def test_real_seed_1_s_line_names_a_move_of_done_for_you_that_turns_its_verdict(far, sign):
    """Seed 1's own-framing test on self-serve: at its real far bound, 0.2153, a "no" short of done-for-you's verdict
    at 0.2406; at 0.255, a "yes". Either way the line names that verdict and a move of done-for-you that turns it."""
    test = {"own": _failed(sign * far, 0.9875), "competitor": {"passed": True}}
    (text,) = _check(_scores(SEED1, SD), _controls(2.4065, 2.117, framing={"self-serve": test}))
    assert text.startswith("**Yes, could change a result:** done-for-you's LEAN YES turns NO if its score falls "
                           if far > 0.24 else
                           "**No, failed but too small to change a result:** done-for-you's LEAN YES turns NO only "
                           "if its score falls ")


@pytest.mark.parametrize("sign", [-1, 1])
def test_real_seed_1_s_probe_line_names_a_move_of_done_for_you_that_turns_its_verdict(sign):
    (text,) = _check(_scores(SEED1, SD), _controls(2.4065, 2.117, order={PROBE: _failed(sign * 0.4078)}))
    assert "; done-for-you's LEAN YES turns NO if its score falls 0.24 points." in text


@pytest.mark.parametrize("sign", [-1, 1])
def test_a_gap_between_two_other_offers_changes_under_the_move_the_line_names(sign):
    """a is tested and sits far above b and c, which are 0.05 apart: the nearest change is that gap, and the line
    names one of b and c moving alone."""
    scores = _scores({"a": 3.0, "b": 2.4, "c": 2.35}, {"a": 0.05, "b": 0.05, "c": 0.3})
    (text,) = _check(scores, _controls(10.0, -10.0, order={"a": _failed(sign * 0.12)}))
    assert re.search(r"\(b and c swap if (b|c) alone moves|b's clear lead over c|the difference between b and c",
                     text), text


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


def test_on_random_reports_with_three_failed_tests_a_line_read_as_above_holds_too():
    """Both framing tests and the order test fail on one target, at random far bounds: a clause a line says "as
    above", or a whole line that is "the same as above", is read with the words of the line above it, and those hold
    for this line's test."""
    said = 0
    for case in range(30):
        rng = np.random.default_rng(1000 + case)
        names = ["a", "b", "c"][:int(rng.integers(2, 4))]
        means, mean = {}, float(rng.uniform(2.5, 4.0))
        for k in names:
            means[k], mean = round(mean, 4), mean - float(rng.uniform(0.02, 0.8))
        anchor = means[names[int(rng.integers(0, len(names)))]]
        good = round(anchor + float(rng.uniform(-0.3, 0.3)), 4)
        target = [names[0], names[1], PROBE][int(rng.integers(0, 3))]
        far = [float(rng.choice([-1, 1]) * rng.uniform(0.02, 0.6)) for _ in range(3)]
        controls = _controls(good, round(good - 0.4, 4), framing={target: {"own": _failed(far[0], 0.9875),
                                                                          "competitor": _failed(far[1], 0.9875)}},
                             order={target: _failed(far[2])})
        sd = {k: float(rng.uniform(0.05, 0.6)) for k in names}
        lines = _check(_scores(means, sd, n=60, seed=case), controls)
        assert len(lines) == 3
        said += sum("as above" in ln for ln in lines)
    assert said


def test_the_reading_above_takes_the_other_way_against_the_printed_shift():
    """Repair round 1's move, "the other way", put in today's words and read on seed 2: against self-serve's
    negative shift, done-for-you moves up, away from the known-good median, and its verdict holds. So a line in
    those words fails the check above."""
    scores, controls = _scores(SEED2, SD), _controls(2.3671, 1.8797)
    e = {"far_bound": -0.29}
    st = _statement("done-for-you's LEAN YES turns NO if its score moves 0.13 points the other way", controls)
    moves, fixed, size = _moves(st["how"], st["a"], st["b"], e)
    assert (moves, fixed, size) == ([{"done-for-you": 1}], True, 0.13)
    assert st["says"](_moved(scores, moves[0], 0.1398)) == st["says"](scores)
    assert st["says"](_moved(scores, {"done-for-you": -1}, 0.1398)) != st["says"](scores)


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
    the reading above knows every clause of the line. A new wording must come with its reading."""
    means, pairwise, good = KINDS[kind]
    controls = _controls(good, -10.0, order={"a": _failed(sign * 0.2)})
    rep = {"arms": [{"arm": k, "mean": m} for k, m in means.items()], "pairwise": pairwise, "controls": controls}
    rep["control_impact"] = impact.of_report(rep)
    ((e, text),) = impact.lines(rep)
    assert (e["nearest"]["change"], "other_way" in e["nearest"]) == kind
    _, clauses, _ = _clauses(text)
    for clause in clauses:
        st = _statement(clause, controls)
        moves, _, _ = _moves(st["how"], st["a"], st["b"], e)
        assert moves and all(set(m) <= set(means) for m in moves)
