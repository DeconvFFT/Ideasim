"""The moves a control's line names change the statements it names (owner decision O23).

The answer report.md gives under a failed framing or order control's FAIL says what results are at risk, at what
size each changes, how the scores would have to move for it to, and how far the worst case falls short of that size
or goes past it: "The ranking holds: a and b swap only if they move 0.34 points in opposite directions (0.05 to
spare)", "done-for-you's LEAN YES turns NO if its score falls 0.13 points (exceeded by 0.16)"; a result another
control's line states at the same size, only by name and margin ("Against the sizes given for the framing shift: the
ranking of self-serve and done-for-you (exceeded by 0.06)"). These tests read each move from
the line's words, as the owner reads them, apply it to per-persona scores just past the size the line prints, and redo
report.build: the statement the clause names must change. Words that fix a direction must hold in that direction;
words that leave it open must hold in one of them. A line that ties the move of an offer it does not test to the sign
of the printed shift ("the other way") is read that way, and fails where that direction changes nothing."""
import itertools
import re
from types import SimpleNamespace as NS

import numpy as np
import pytest

from ideasim import impact, report, stats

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
ANSWER = r"\*\*(Could [^*]+|Too small to change a result)\.\*\* (Worst-case shift .+)"
PART = r"(Worst-case shift (\d+\.\d\d) points \((.+?)\)\.)(.*)"
MARGIN = (r"(?P<text>.+) \((?:(?P<spare>\d+\.\d\d) to spare|exceeded by (?P<over>\d+\.\d\d)"
          r"|(?P<exact>reached exactly)|(?P<edge>on the edge))\)")
SHARED = r"Against the sizes given for the (framing|order and wording) shift: (.+)"
CONTROL = {"framing": "framing_flip", "order and wording": "order_wording"}
CLEAR = (  # (a clear lead now, the words)
    (True, r"(?P<a>\S+)'s clear lead over (?P<b>\S+) becomes no clear difference (?P<only>only )?(?P<how>if .+)"),
    (False, r"[Tt]he difference between (?P<a>\S+) and (?P<b>\S+) becomes clear (?P<only>only )?(?P<how>if .+)"),
    (True, r"(?P<a>\S+)'s clear lead over (?P<b>\S+) is on the edge of clear: a shift of any size could tip it to no "
           r"clear difference (?P<how>if .+)"),
    (False, r"No clear difference between (?P<a>\S+) and (?P<b>\S+), but it is on the edge of clear: a shift of any "
            r"size could tip it to clear (?P<how>if .+)"))
IN_ORDER = ("order", "clear", "verdict")  # the order a part names results in


def _margin(m):
    """How far the worst case falls short of a size (negative) or goes past it, as the words say; None on the edge."""
    return None if m["edge"] else -float(m["spare"]) if m["spare"] else float(m["over"] or 0)


def _parts(text):
    """A control's line as the owner reads it: what it says the shift could change (its lead, in bold), then for each
    test it speaks for the worst case, whose test it was, the clauses it states, each with how far the worst case
    falls short of its size or goes past it (None for a clause with no size), and the results it gives only that
    margin for, against the sizes another control's line states: (that control, the result's name, the margin, None
    "on the edge"). No sentence of the line says the same twice."""
    m = re.fullmatch(ANSWER, text)
    assert m, text
    sentences, parts = [], []
    for part in re.split(r" (?=Worst-case shift )", m.group(2)):
        p = re.fullmatch(PART, part)
        assert p and (not p.group(4) or (p.group(4).startswith(" ") and p.group(4).endswith("."))), (text, part)
        sentences.append(p.group(1))
        clauses, shared = [], []
        for sentence in p.group(4)[1:-1].split(". ") if p.group(4) else []:
            sentences.append(sentence)
            if s := re.fullmatch(SHARED, sentence):
                for item in s.group(2).split(", "):
                    c = re.fullmatch(MARGIN, item)
                    assert c, (text, item)
                    shared.append((CONTROL[s.group(1)], c["text"], _margin(c)))
                continue
            c = re.fullmatch(MARGIN, sentence)
            assert not (c and c["edge"]), (text, sentence)
            clauses.append((c["text"], _margin(c)) if c else (sentence, None))
        parts.append((float(p.group(2)), p.group(3), clauses, shared))
    assert len(sentences) == len(set(sentences)), ("a sentence repeats", text)
    return m.group(1), parts


def _clauses(text):
    """A line of one part that states all it names: its lead, its clauses (margins left out) and its worst case."""
    lead, ((worst, _, clauses, shared),) = _parts(text)
    assert not shared, text
    return lead, [c for c, _ in clauses], worst


def _statement(clause, controls):
    """What a clause names: kind (order, clear or verdict), the offers a and b (b None for a verdict), median (for a
    verdict, which), name (as a later control's line names it), the move its words name (how), whether it says the
    statement is at risk, `says` (the statement as a function of the scores: what report.build, or the verdict rule,
    then says) and `now` (for a verdict, whether the words put the offer above the known-good median, or below the
    known-bad one)."""
    res = controls["results"]["known_bad_reference"]

    def ranked(a, b):
        def says(scores):
            order = [x["arm"] for x in _build(scores, controls)["arms"]]
            return order.index(a) < order.index(b)
        return says
    pair = {"median": None}
    if m := re.fullmatch(r"The ranking (could flip|holds): (\S+) and (\S+) swap (only )?(if .+)", clause):
        risk, a, b, only, how = m.groups()
        assert (only is None) is (risk == "could flip"), clause
        return {**pair, "kind": "order", "a": a, "b": b, "how": how, "risk": risk == "could flip", "says": ranked(a, b),
                "name": f"the ranking of {a} and {b}"}
    if m := re.fullmatch(r"The ranking is on the edge: a shift of any size could swap (\S+) and (\S+) (if .+)", clause):
        a, b, how = m.groups()
        return {**pair, "kind": "order", "a": a, "b": b, "how": how, "risk": True, "says": ranked(a, b),
                "name": f"the ranking of {a} and {b}"}
    for lead, pattern in CLEAR:
        if m := re.fullmatch(pattern, clause):
            a, b = m["a"], m["b"]

            def says(scores):
                (p,) = [p for p in _build(scores, controls)["pairwise"] if {p["a"], p["b"]} == {a, b}]
                return p["a"] if p["clear"] else None
            return {**pair, "kind": "clear", "a": a, "b": b, "how": m["how"], "risk": not m.groupdict().get("only"),
                    "says": says,
                    "name": f"{a}'s clear lead over {b}" if lead else f"the difference between {a} and {b}"}

    def verdict(a, now, how, risk, median):
        if median == "known-good":
            rule = lambda scores: float(scores[a].mean()) > res["good_median"]  # noqa: E731
            name = f"{a}'s {'LEAN YES' if now else 'NO'}"
        else:
            rule = lambda scores: float(scores[a].mean()) < res["bad_median"]  # noqa: E731
            name = f"{a}'s place {'below' if now else 'above'} the known-bad median"
        return {"kind": "verdict", "a": a, "b": None, "how": how, "risk": risk, "now": now, "median": median,
                "says": rule, "rule": rule, "name": name}
    if m := re.fullmatch(r"(\S+)'s (LEAN YES|NO) turns (NO|LEAN YES) (only )?(if its score .+)", clause):
        a, now, then, only, how = m.groups()
        assert now != then, clause
        return verdict(a, now == "LEAN YES", how, not only, "known-good")
    if m := re.fullmatch(r"(\S+)'s (LEAN YES|NO) is on the edge: a shift of any size could turn it (NO|LEAN YES) "
                         r"(if its score .+)", clause):
        a, now, then, how = m.groups()
        assert now != then, clause
        return verdict(a, now == "LEAN YES", how, True, "known-good")
    if m := re.fullmatch(r"(\S+) is on the edge of the known-bad median: a shift of any size could take it "
                         r"(above|below) (if its score .+)", clause):
        a, to, how = m.groups()
        return verdict(a, to == "above", how, True, "known-bad")
    if m := re.fullmatch(r"(\S+) (drops below|is no longer below) the known-bad median (only )?(if its score .+)",
                         clause):
        a, where, only, how = m.groups()
        return verdict(a, where != "drops below", how, not only, "known-bad")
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


def _held(scores, controls, moved, a, b, seed=1):
    """Which of a and b leads clearly in `moved` (None: no clear difference), on the bootstrap draws report.build gave
    that pair on `scores`. report.build seeds a pair's draws by the two offers' ranks, so a move that reorders three
    offers or more draws some pairs' intervals afresh, which the limit model (impact, kept as it is) does not
    foresee: a clear gap's size can then be off by a hundredth or two (notes/control_rules.md, "The line under each
    failed test")."""
    names = [x["arm"] for x in _build(scores, controls, seed)["arms"]]
    i, j = sorted((names.index(a), names.index(b)))
    d = stats.paired_diff(moved[names[i]], moved[names[j]], seed=seed * 1000 + 100 + i * 10 + j)
    return names[i] if d.lo > 0 else names[j] if d.hi < 0 else None


def _changes(st, scores, controls, moved, now):
    """Whether a statement reads differently on the moved scores: as report.build redone says it, or for a clear gap
    of three offers or more that the move reorders, on the pair's own draws (_held)."""
    if st["says"](moved) != now:
        return True
    if st["kind"] != "clear" or len(scores) < 3:
        return False
    assert _held(scores, controls, scores, st["a"], st["b"]) == now, "report.build's pair draws are not _held's"
    order = [x["arm"] for x in _build(scores, controls)["arms"]]
    return (order != [x["arm"] for x in _build(moved, controls)["arms"]]
            and _held(scores, controls, moved, st["a"], st["b"]) != now)


def _key(st):
    return st["kind"], tuple(x for x in (st["a"], st["b"]) if x), st["median"]


def _alone(how):
    m = re.match(r"if (\S+) alone moves", how)
    return m.group(1) if m else None


def _must(rep, e):
    """What the line must name for a failed test, from the report's limits (impact.limits, the decision layer): each
    result at the smallest size the test is held to for it (on a tie, an offer's own move before another offer's),
    and which of them it must name: its nearest ranking, every result its worst case reaches (both at 2 decimals, as
    the line prints them) and its nearest change."""
    res = rep["controls"]["results"]["known_bad_reference"]
    lim = impact.limits({a["arm"]: a["mean"] for a in rep["arms"]}, rep["pairwise"], res["good_median"],
                        res["bad_median"])
    best = {}
    for x in sorted(impact.target_limits(e["target"], lim), key=lambda x: (x["at"], "other_way" in x)):
        best.setdefault((x["change"], tuple(x["offers"]), x.get("median")), x)
    n = e["nearest"]
    must = {k for k, x in best.items() if impact.reaches(e["far_bound"], impact.r2(x["at"]))}
    must |= {(n["change"], tuple(n["offers"]), n.get("median"))}
    must |= {next(k for k, x in best.items() if x["change"] == "order")} if len(rep["arms"]) > 1 else set()
    return best, must


def _lead(risky):
    """What a line's lead must say, from the results it names at risk."""
    if not risky:
        return "Too small to change a result"
    leads = {s["name"] for s in risky if s["kind"] == "clear" and "'s clear lead over " in s["name"]}
    gaps = {s["name"] for s in risky if s["kind"] == "clear"} - leads
    verdicts = {s["a"] for s in risky if s["kind"] == "verdict"}
    words = ((["flip the ranking"] if any(s["kind"] == "order" for s in risky) else [])
             + ([f"end {'a clear lead' if len(leads) == 1 else f'{len(leads)} clear leads'}"] if leads else [])
             + ([f"make {'a gap' if len(gaps) == 1 else f'{len(gaps)} gaps'} clear"] if gaps else [])
             + ([f"change {'a verdict' if len(verdicts) == 1 else f'{len(verdicts)} verdicts'}"] if verdicts else []))
    return "Could " + (words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1])


def _check(scores, controls):
    """Each control's line in the report built on these scores, read as the owner reads it. Its answer is yes exactly
    when one of the control's failed tests could change a result, and its lead names the kinds of result the line
    puts at risk. Each worst case it prints is one of those tests' far bounds, and the first is that of the test the
    line speaks for. Each clause's move, just past the size it prints (rounded to 2 decimals), changes the statement
    it names, in every direction the words fix and in one of the directions they leave open; it says the statement
    is at risk exactly when the worst case reaches that size, and how far the worst case falls short of the size or
    goes past it (for a clear gap of three offers or more, when the move also reorders them, on the pair's own draws:
    _held). A ranking that holds also holds at the worst case. A verdict's label is the report's. The first
    part names, at the sizes its test is held to (_must), its nearest ranking, every result its worst case reaches
    and its nearest change: the ranking first, then clear gaps, then verdicts. Each later part names only results at
    risk that no part before it names. A result an earlier control's line states at the same size and move is not
    stated again: the line gives its name and margin against that size. Every failed test that could change a
    result has its nearest change named at risk."""
    rep = _build(scores, controls)
    lines, stated = [], {}  # stated: (control, name) -> (statement, size, who moves alone)
    for a in impact.answers(rep):
        mine = [e for e in rep["control_impact"] if e["control"] == a["control"]]
        lead, parts = _parts(a["line"])
        assert (lead != "Too small to change a result") is a["could_change"] is any(e["could_change"] for e in mine)
        before, risky, mine_stated = set(), {}, {}
        for k, (worst, who, clauses, shared) in enumerate(parts):
            (e,) = [e for e in mine if e is a["parts"][k]]
            assert worst == abs(e["far_bound"]) and who.startswith(("measured on reference offer", e["target"])), who
            said, kinds = {}, ([], [])
            for clause, margin in clauses:
                st = _statement(clause, controls)
                moves, fixed, size = _moves(st["how"], st["a"], st["b"], e)
                now = st["says"](scores)
                changed = [_changes(st, scores, controls, _moved(scores, m, size + 0.0051), now) for m in moves]
                assert (all(changed) if fixed else any(changed)), (a["line"], clause, moves, changed)
                assert st["risk"] is (worst >= size), (a["line"], clause)
                assert (margin is None) is (size == 0), (a["line"], clause)
                assert margin is None or margin == round(worst - size, 2), (a["line"], clause, margin)
                assert st["risk"] or all(st["says"](_moved(scores, m, worst)) == now
                                         for m in moves), (a["line"], clause)
                if st["kind"] == "verdict":
                    assert st["now"] is st["rule"](scores), (a["line"], clause)
                assert not any(v[0]["name"] == st["name"] and v[1:] == (size, _alone(st["how"]))
                               for v in stated.values()), ("stated again", a["line"], clause)
                said[_key(st)] = (st, size, _alone(st["how"]), st["risk"])
                mine_stated[(a["control"], st["name"])] = (st, size, _alone(st["how"]))
                kinds[0].append(st["kind"])
            for src, name, margin in shared:
                assert src != a["control"] and (src, name) in stated, ("no size stated for", a["line"], src, name)
                st, size, alone = stated[(src, name)]
                moves, _, _ = _moves(st["how"], st["a"], st["b"], e)
                assert (margin is None) is (size == 0), (a["line"], name)
                assert margin is None or margin == round(worst - size, 2), (a["line"], name, margin)
                risk = worst >= size
                now = st["says"](scores)
                assert risk or all(st["says"](_moved(scores, m, worst)) == now for m in moves), (a["line"], name)
                said[_key(st)] = (st, size, alone, risk)
                kinds[1].append(st["kind"])
            assert all(sorted(x, key=IN_ORDER.index) == x for x in kinds), a["line"]
            best, must = _must(rep, e)
            if k:
                must = {x for x in must - before if impact.reaches(e["far_bound"], impact.r2(best[x]["at"]))}
                assert said and not set(said) & before, ("a later part names nothing new", a["line"])
            assert set(said) == must, ("names other results than its test puts at stake", a["line"], set(said), must)
            for x, (st, size, alone, risk) in said.items():
                assert size == impact.r2(best[x]["at"]), (a["line"], st["name"], size, best[x])
                assert st["kind"] == "verdict" or alone == best[x].get("other_way"), (a["line"], st["name"])
                if risk:
                    risky[x] = st
            before |= set(said)
        assert lead == _lead(list(risky.values())), (a["line"], lead)
        for e in mine:
            n = e["nearest"]
            assert not e["could_change"] or (n["change"], tuple(n["offers"]), n.get("median")) in risky, a["line"]
        first = max(mine, key=lambda e: (e["could_change"], round(abs(e["far_bound"]) - e["nearest"]["at"], 2)))
        assert len(rep["arms"]) > 2 or abs(a["parts"][0]["far_bound"]) == abs(first["far_bound"]), a["line"]
        stated |= mine_stated
        lines.append(a["line"])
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
    assert re.match(r"\*\*Could [^*]*change a verdict\.\*\* Worst-case shift 0\.29 points "
                    r"\(self-serve, own framing\)\. ", text), text
    assert text.endswith(". done-for-you's LEAN YES turns NO if its score falls 0.13 points (exceeded by 0.16).")


@pytest.mark.parametrize("sign", [-1, 1])
@pytest.mark.parametrize("far", [0.2153, 0.255])
def test_real_seed_1_s_line_names_a_move_of_done_for_you_that_turns_its_verdict(far, sign):
    """Seed 1's own-framing test on self-serve: at its real far bound, 0.2153, a "no" short of done-for-you's verdict
    at 0.2406; at 0.255, a "yes". Either way the line names that verdict and a move of done-for-you that turns it."""
    test = {"own": _failed(sign * far, 0.9875), "competitor": {"passed": True}}
    (text,) = _check(_scores(SEED1, SD), _controls(2.4065, 2.117, framing={"self-serve": test}))
    assert re.match(r"\*\*Could [^*]*change a verdict\.\*\* " if far > 0.24 else
                    r"\*\*Too small to change a result\.\*\* ", text), text
    assert (". done-for-you's LEAN YES turns NO if its score falls 0.24 points (exceeded by 0.02)." if far > 0.24 else
            ". done-for-you's LEAN YES turns NO only if its score falls 0.24 points (0.02 to spare).") in text


@pytest.mark.parametrize("sign", [-1, 1])
def test_real_seed_1_s_probe_line_names_a_move_of_done_for_you_that_turns_its_verdict(sign):
    (text,) = _check(_scores(SEED1, SD), _controls(2.4065, 2.117, order={PROBE: _failed(sign * 0.4078)}))
    assert text.endswith(". done-for-you's LEAN YES turns NO if its score falls 0.24 points (exceeded by 0.17).")


@pytest.mark.parametrize("sign", [-1, 1])
def test_a_gap_between_two_other_offers_changes_under_the_move_the_line_names(sign):
    """a is tested and sits far above b and c, which are 0.05 apart: the nearest change is that gap, and the line
    names one of b and c moving alone."""
    scores = _scores({"a": 3.0, "b": 2.4, "c": 2.35}, {"a": 0.05, "b": 0.05, "c": 0.3})
    (text,) = _check(scores, _controls(10.0, -10.0, order={"a": _failed(sign * 0.12)}))
    assert re.search(r"b and c swap if (b|c) alone moves|b's clear lead over c|[Tt]he difference between b and c",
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


def test_on_random_reports_with_three_failed_tests_each_control_gets_one_line_for_its_worst_case():
    """Both framing tests and the order test fail on one target, at random far bounds: one line per control, and the
    framing line speaks for the larger of its two worst cases (the same target holds both to the same statements).
    The order line states nothing the framing line states (_check): the same target holds it to the same sizes, so
    it gives each result the framing line states only by name and margin."""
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
        assert len(lines) == 2
        worst = float(re.match(r"\*\*[^*]+\*\* Worst-case shift (\d+\.\d\d) points", lines[0]).group(1))
        assert worst == max(abs(impact.r2(far[0])), abs(impact.r2(far[1])))
        assert "Against the sizes given for the framing shift: the ranking of " in lines[1]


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
    (a,) = impact.answers(rep)
    e = a["parts"][0]
    assert (e["nearest"]["change"], "other_way" in e["nearest"]) == kind
    _, clauses, _ = _clauses(a["line"])
    for clause in clauses:
        st = _statement(clause, controls)
        moves, _, _ = _moves(st["how"], st["a"], st["b"], e)
        assert moves and all(set(m) <= set(means) for m in moves)


def test_on_random_reports_of_three_offers_a_later_part_names_only_new_results_at_risk():
    """Three offers, framing tests failing on two of them (or one and the probe) at random far bounds, so the framing
    line can speak for more than one test: no sentence of a line repeats (_parts), and each part after the first
    names only results at risk that no part before it names, at the sizes its own test is held to (_check). Some of
    these lines do speak for two tests, so the check is not empty."""
    several = 0
    for case in range(40):
        rng = np.random.default_rng(2000 + case)
        means, mean = {}, float(rng.uniform(2.5, 4.0))
        for k in "abc":
            means[k], mean = round(mean, 4), mean - float(rng.uniform(0.02, 0.5))
        good = round(means["b"] + float(rng.uniform(-0.3, 0.3)), 4)
        targets = [str(t) for t in rng.choice(["a", "b", "c", PROBE], size=2, replace=False)]
        framing = {t: {"own": _failed(float(rng.choice([-1, 1]) * rng.uniform(0.02, 0.6)), 0.9875),
                       "competitor": {"passed": True}} for t in targets}
        sd = {k: float(rng.uniform(0.05, 0.5)) for k in means}
        (line,) = _check(_scores(means, sd, n=60, seed=case), _controls(good, round(good - 0.5, 4), framing=framing))
        several += len(_parts(line)[1]) > 1
    assert several >= 5, several


@pytest.mark.parametrize("sign", [-1, 1])
def test_real_seed_1_s_order_line_gives_the_verdict_the_framing_line_states_only_by_its_margin(sign):
    """Seed 1: framing fails on self-serve (worst case 0.22, a no) and order on the probe (0.41). Both are held to
    done-for-you's LEAN YES at 0.24, the framing test as the other offer's, the probe as done-for-you's own: the
    same sentence but for its margin, so the order line gives it by name and margin only (_check)."""
    controls = _controls(2.4065, 2.117, framing={"self-serve": {"own": _failed(sign * 0.2153, 0.9875),
                                                                "competitor": {"passed": True}}},
                         order={PROBE: _failed(sign * 0.4078)})
    framing, order = _check(_scores(SEED1, SD), controls)
    assert "done-for-you's LEAN YES turns NO only if its score falls 0.24 points (0.02 to spare)." in framing
    assert "done-for-you's LEAN YES (exceeded by 0.17)" in order and "turns NO" not in order


def test_on_random_reports_with_two_controls_on_different_targets_no_sentence_is_stated_twice():
    """Two or three offers; framing fails on one target and order on another (an offer or the probe), at random far
    bounds: the order line states nothing the framing line states at the same size and move (_check)."""
    shared = 0
    for case in range(40):
        rng = np.random.default_rng(3000 + case)
        names = ["a", "b", "c"][:int(rng.integers(2, 4))]
        means, mean = {}, float(rng.uniform(2.5, 4.0))
        for k in names:
            means[k], mean = round(mean, 4), mean - float(rng.uniform(0.02, 0.6))
        good = round(means[names[-1]] + float(rng.uniform(-0.2, 0.4)), 4)
        first, second = (str(t) for t in rng.choice(names + [PROBE], size=2, replace=False))
        far = [float(rng.choice([-1, 1]) * rng.uniform(0.02, 0.6)) for _ in range(2)]
        controls = _controls(good, round(good - 0.5, 4),
                             framing={first: {"own": _failed(far[0], 0.9875), "competitor": {"passed": True}}},
                             order={second: _failed(far[1])})
        sd = {k: float(rng.uniform(0.05, 0.5)) for k in names}
        lines = _check(_scores(means, sd, n=60, seed=case), controls)
        assert len(lines) == 2
        shared += "Against the sizes given for the framing shift: " in lines[1]
    assert shared >= 10, shared
