"""Could a failed framing or order test change a conclusion of the report? (owner decision O23)

Not a gate. A framing or order test fails when the t interval of its shift leaves out 0 (controls.shift_test); that
alone fails the control and flags the run. This module reads a finished report and says, for each failed test, whether
a shift that size could change one of the report's conclusions about the offers, with the numbers behind the answer.
report.json keeps the answers as "control_impact". report.md says them once per control (answers): in a sub-item
under the control's FAIL, on its flag, and at the top of the summary (summary; report.render_md). report.json's flags,
the judge's code checks and the writer do not read them.

A limit is the smallest shift of an offer's score at which one thing the report states about that offer changes:
- order: half the gap to another offer. Shifts in opposite directions on the two swap their ranks at half the gap.
  Every gap sets one, clear or not: the report ranks the offers by mean either way ("Ranked offers", claim C1).
- clear: half the distance from the nearer end of the gap's 95% interval to 0. Opposite shifts move the interval by
  twice their size, so at that size a clear gap ("a scores higher than b") stops being clear, and a gap that is not
  clear ("No clear difference between a and b") becomes clear. Every gap sets one; `clear` says which way it goes.
- verdict: the distance of the offer's mean from the known-good median (LEAN YES or NO) and from the known-bad
  median ("also below the known-bad median").
So a pair's limit is min(|diff|, |lo|, |hi|) / 2. Opposite shifts are the worst case: a test measures the bias on one
offer, and the line must never say "no" when the other offer could carry the same bias the other way
(notes/control_rules.md, "The line under each failed test"). That other offer can move as far as the tested one, in
either direction, so what the report states about it counts too, marked `other_way` (the offer that moves): its
verdict, at its own distance from each median, and its gaps to offers that did not move, at their full size (one
offer moving alone moves a gap by its size). A failed test could change something when the far end of its interval
(the bound farther from 0) reaches the nearest limit of the offer it tested. The reference probe is not one of the
run's offers and stands in for all of them, so it takes the nearest limit of any offer.

A limit is a size, not a direction: which way a report's score is off is not known from the sign of a test's shift.
So the line names the move that reaches a limit without tying it to that sign: a verdict changes when its offer's
score moves that far toward the median (falls from above it, rises from below), a pair's ranks or clarity when its
two offers move that far in opposite directions, and a gap between two other offers when one of them moves that far
alone.

O23 measured this as rule M1 (notes/control_rules.md, "Margin rules measured") with clear gaps only, at half the gap.
scripts/control_rules_experiment.py keeps that rule through limits(o23=True) and takes its arithmetic from here.
"""
from __future__ import annotations

PROBE = "ref:probe/"
# control -> (key of the test in the control's result for a target, None when the result is the test; its name)
TESTS = {"framing_flip": (("own", "own framing"), ("competitor", "competitor framing")),
         "order_wording": ((None, "reversed order and reworded questions"),)}
MEDIANS = ("known-good", "known-bad")
SHOWN = ("at", "gap", "mean", "value", "swap_at")


def _gap(p: dict, o23: bool = False, other_way: str | None = None) -> list[dict]:
    """A gap's limits: where its two offers swap ranks, and where its clarity changes. Moving in opposite directions,
    the two offers get there at half the gap and half the distance from the nearer end of its interval to 0. One
    offer moving alone (other_way, the offer that moves) gets there at the whole of each."""
    k = 1 if other_way else 2
    pair = {"offers": [p["a"], p["b"]], "gap": abs(p["diff"]), "clear": bool(p["clear"]),
            **({"other_way": other_way} if other_way else {})}
    steps = [{"at": abs(p["diff"]) / k, "change": "order", **pair}]
    if not o23:
        lo, hi = p["ci"]
        steps.append({"at": min(abs(lo), abs(hi)) / k, "change": "clear", **pair, "ci": [lo, hi],
                      "swap_at": abs(p["diff"]) / k})
    return steps


def limits(means: dict[str, float], pairwise: list[dict], good_median: float, bad_median: float,
           o23: bool = False) -> dict[str, list[dict]]:
    """Per offer, the limits it is held to (see the module docstring), unrounded: its own first, then, for the other
    offer of each pair it is in, that offer's verdict and its gaps to the rest, marked other_way. `pairwise` is
    report.json's: a, b, diff, its 95% interval ci and clear. `clear` is taken as given, never recomputed: the
    report decided it on unrounded bounds. o23: O23's measured rule instead, which counts an offer's own clear gaps
    at half their size, and nothing else of a pair."""
    own = {k: [{"at": abs(m - v), "change": "verdict", "offers": [k], "mean": m, "median": name, "value": v}
               for name, v in zip(MEDIANS, (good_median, bad_median))] for k, m in means.items()}
    for p in pairwise:
        if o23 and not p["clear"]:
            continue
        for k in (p["a"], p["b"]):
            if k in own:
                own[k] += _gap(p, o23)
    if o23:
        return own
    out = {k: list(xs) for k, xs in own.items()}
    for p in pairwise:
        for k, o in ((p["a"], p["b"]), (p["b"], p["a"])):
            if k in out and o in own:
                out[k] += [{**x, "other_way": o} for x in own[o] if x["change"] == "verdict"]
                out[k] += [x for q in pairwise if o in (q["a"], q["b"]) and k not in (q["a"], q["b"])
                           for x in _gap(q, other_way=o)]
    return out


def target_limits(target: str, limits: dict[str, list]) -> list:
    """The limits a tested offer is held to: its own list in `limits`, or every offer's for the reference probe. Any
    other target must be one of the run's offers: a misspelled name raises KeyError."""
    return [x for xs in limits.values() for x in xs] if target.startswith(PROBE) else list(limits[target])


def nearest(target: str, limits: dict[str, list]) -> dict:
    """The nearest limit a tested offer is held to. On a tie an offer's own statement comes before the same statement
    held for another offer (other_way), so the probe's line names an offer's own change, not another offer's."""
    return min(target_limits(target, limits), key=lambda x: (x["at"], "other_way" in x))


def far_bound(lo: float, hi: float) -> float:
    """The end of the interval farther from 0."""
    return lo if abs(lo) > abs(hi) else hi


def reaches(size: float, limit: float) -> bool:
    """A shift as large as the limit reaches it."""
    return abs(size) >= limit


def r2(x: float) -> float:
    return float(f"{float(x):.2f}")


def _shown(limit: dict) -> dict:
    """A limit with its numbers as the line prints them."""
    out = {k: r2(v) if k in SHOWN else v for k, v in limit.items()}
    return {**out, "ci": [r2(x) for x in out["ci"]]} if "ci" in out else out


def _limits(rep: dict) -> dict[str, list[dict]] | None:
    """limits() of a report, or None when its results hold no reference medians."""
    medians = ((rep.get("controls") or {}).get("results") or {}).get("known_bad_reference") or {}
    if "good_median" not in medians:
        return None
    return limits({a["arm"]: a["mean"] for a in rep["arms"]}, rep["pairwise"], medians["good_median"],
                  medians["bad_median"])


def of_report(rep: dict) -> list[dict]:
    """One entry per failed framing or order test of a report: the control, the test and its target, the shift, the
    far bound of its interval and the interval's level, the nearest limit the target is held to, and could_change.
    Numbers are rounded to 2 decimals, as the line prints them, and could_change is decided on those: the line never
    prints a far bound equal to the limit beside a "no", and since rounding keeps order it never turns a shift that
    reaches the limit into one that does not. Results that hold no such test (controls not run, a reference set
    that failed its manifest, the SPEC rules of reports saved before O21) give no entry."""
    res = (rep.get("controls") or {}).get("results") or {}
    lim = _limits(rep)
    if lim is None:
        return []
    out = []
    for control, parts in TESTS.items():
        for target, info in sorted(((res.get(control) or {}).get("offers") or {}).items()):
            for key, name in parts:
                t = info if key is None else info.get(key)
                if not (isinstance(t, dict) and t.get("passed") is False and {"shift", "lo", "hi", "level"} <= set(t)):
                    continue
                near = _shown(nearest(target, lim))
                far = r2(far_bound(t["lo"], t["hi"]))
                out.append({"control": control, "test": name, "target": target, "shift": r2(t["shift"]),
                            "far_bound": far, "level": t["level"], "could_change": reaches(far, near["at"]),
                            "nearest": near})
    return out


TEST = {"framing_flip": "framing", "order_wording": "order and wording"}
KINDS = ("order", "clear", "verdict")  # the order an answer names results in: the ranking, clear gaps, verdicts


def _who(e: dict) -> str:
    """Whose test a worst case is: the offer as report.md names it (with its framing), or the reference probe by its
    own name and what the answer assumes of it."""
    framing = f", {e['test']}" if len(TESTS[e["control"]]) > 1 else ""
    stem = e["target"].removeprefix(PROBE)
    if stem == e["target"]:
        return f"{stem}{framing}"
    return f"measured on reference offer {stem}{framing}, and assumed to apply to your offers"


def _size(at: float) -> str:
    return " at all" if at == 0 else f" {at:.2f} points"


def _move(n: dict, size: str) -> str:
    """How the two offers of a pair's limit move to reach it: in opposite directions, or one alone (other_way)."""
    o = n.get("other_way")
    return f"if {o} alone moves{size}" if o else f"if they move{size} in opposite directions"


def _margin(far: float, at: float) -> str:
    """How far the worst case falls short of a size, or goes past it."""
    d = round(abs(far) - at, 2)
    return f" ({-d:.2f} to spare)" if d < 0 else f" (exceeded by {d:.2f})" if d > 0 else " (reached exactly)"


def _cap(text: str) -> str:
    """A clause as a sentence: "the ..." capitalised; an offer's name kept as written."""
    return "T" + text[1:] if text.startswith("the ") else text


def _join(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def _key(n: dict) -> tuple:
    """The result a limit is about, whoever moves and at whatever size: its kind, its offers and its median."""
    return n["change"], tuple(n["offers"]), n.get("median")


def _stated(c: dict) -> tuple:
    """A clause as its sentence states it, margin aside: its result, the size and, for a pair, who moves (a verdict's
    sentence moves its own offer, whoever's test holds it to it)."""
    return c["key"], c["limit"]["at"], None if c["kind"] == "verdict" else c["limit"].get("other_way")


def _order(r: dict, far: float) -> dict:
    """A ranking limit as a clause. Every clause has its sentence (text), its name when a later control's answer
    gives only its margin (short), and what the summary says the shift could do to it (verb, or ref once the
    summary has named it and nothing else of its kind)."""
    a, b = r["offers"]
    risk = reaches(far, r["at"])
    out = {"limit": r, "risk": risk, "kind": "order", "short": f"the ranking of {a} and {b}",
           "verb": f"swap {a} and {b}", "ref": "flip that ranking"}
    if r["at"] == 0:
        return {**out, "text": f"The ranking is on the edge: a shift of any size could swap {a} and {b} {_move(r, '')}"}
    return {**out, "text": f"The ranking {'could flip' if risk else 'holds'}: {a} and {b} swap "
                           f"{'' if risk else 'only '}{_move(r, _size(r['at']))}{_margin(far, r['at'])}"}


def _clear(n: dict, far: float) -> dict:
    a, b = n["offers"]
    risk = reaches(far, n["at"])
    then = f"{'' if risk else 'only '}{_move(n, _size(n['at']))}{_margin(far, n['at'])}"
    if n["clear"]:
        what = f"{a}'s clear lead over {b}"
        out = {"kind": "lead", "short": what, "verb": f"end {what}", "ref": "end that lead",
               "text": f"{what} becomes no clear difference {then}"}
        edge = f"{what} is on the edge of clear: a shift of any size could tip it to no clear difference"
    else:
        what = f"the difference between {a} and {b}"
        out = {"kind": "gap", "short": what, "verb": f"make {what} clear", "ref": "make that difference clear",
               "text": f"{what} becomes clear {then}"}
        edge = (f"No clear difference between {a} and {b}, but it is on the edge of clear: a shift of any size could "
                "tip it to clear")
    if n["at"] == 0:
        out["text"] = f"{edge} {_move(n, '')}"
    return {**out, "limit": n, "risk": risk}


def _verdict(n: dict, side: bool, far: float) -> dict:
    """side: the offer is above the known-good median, or below the known-bad one, as the report's verdict says."""
    (x,) = n["offers"]
    risk = reaches(far, n["at"])
    only, size, margin = "" if risk else "only ", _size(n["at"]), _margin(far, n["at"])
    out = {"limit": n, "risk": risk, "kind": "verdict"}
    if n["median"] == "known-good":
        now, then = ("LEAN YES", "NO") if side else ("NO", "LEAN YES")
        way = "falls" if side else "rises"
        out.update(short=f"{x}'s {now}", verb=f"turn {x}'s {now} to {then}", ref="turn that verdict")
        if n["at"] == 0:
            return {**out, "text": f"{x}'s {now} is on the edge: a shift of any size could turn it {then} if its score "
                                   f"{way}"}
        return {**out, "text": f"{x}'s {now} turns {then} {only}if its score {way}{size}{margin}"}
    where, way = ("is no longer below", "rises") if side else ("drops below", "falls")
    to = "above" if side else "below"
    out.update(short=f"{x}'s place {'below' if side else 'above'} the known-bad median",
               verb=f"{'lift' if side else 'put'} {x} {to} the known-bad median", ref="change that verdict")
    if n["at"] == 0:
        return {**out, "text": f"{x} is on the edge of the known-bad median: a shift of any size could take it {to} if "
                               f"its score {way}"}
    return {**out, "text": f"{x} {where} the known-bad median {only}if its score {way}{size}{margin}"}


def _side(rep: dict, n: dict) -> bool:
    """Whether a verdict limit's offer is above the known-good median (or below the known-bad one), as the report's
    verdicts say; by their rule on the report's unrounded numbers when it has none (n's are rounded: 3.5125 and
    3.5067 both print as 3.51)."""
    (x,) = n["offers"]
    v = {v["arm"]: v for v in rep.get("verdicts") or []}.get(x)
    if v:
        return v["verdict"] == "above known-good median" if n["median"] == "known-good" else bool(v["below_bad_median"])
    mean = next(a["mean"] for a in rep["arms"] if a["arm"] == x)
    ref = rep["controls"]["results"]["known_bad_reference"]
    return mean > ref["good_median"] if n["median"] == "known-good" else mean < ref["bad_median"]


def ranking(rep: dict, target: str) -> dict | None:
    """The nearest ranking limit a tested offer is held to (the probe: any offer's), as the line prints it; None for a
    report of one offer. Not part of control_impact: the line reads it from the report beside its entry."""
    lim = _limits(rep)
    orders = [x for x in target_limits(target, lim) if x["change"] == "order"] if lim else []
    return _shown(min(orders, key=lambda x: (x["at"], "other_way" in x))) if orders else None


def _clauses(rep: dict, e: dict) -> list[dict]:
    """What an entry's answer names, one clause per result (_key), each at the smallest size the entry is held to for
    it: the ranking (with two offers or more: its nearest swap, reached or not), every other result the worst case
    reaches, and the nearest change (for a "no", the closest it comes). In KINDS order, then by size."""
    far, best = e["far_bound"], {}
    for x in sorted(target_limits(e["target"], _limits(rep)), key=lambda x: (x["at"], "other_way" in x)):
        best.setdefault(_key(x), _shown(x))
    first = next((k for k, x in best.items() if x["change"] == "order"), None)
    named = {k for k, x in best.items() if reaches(far, x["at"])} | {_key(e["nearest"]), first} - {None}
    out = []
    for k, x in sorted(((k, x) for k, x in best.items() if k in named), key=lambda kx: KINDS.index(kx[1]["change"])):
        c = (_order(x, far) if x["change"] == "order" else _clear(x, far) if x["change"] == "clear" else
             _verdict(x, _side(rep, x), far))
        out.append({**c, "key": k})
    return out


def _parts(rep: dict, entries: list[dict]) -> list[tuple[dict, list[dict]]]:
    """The failed tests of one control its answer speaks for, each with its clauses: first the one that could flip the
    ranking, else the one furthest past its nearest change (or nearest to it), with all of its clauses; then each
    other test that puts at risk a result none before it names, with those results only."""
    def rank(e):
        r = ranking(rep, e["target"]) if e["nearest"]["change"] != "order" else e["nearest"]
        return (e["could_change"], bool(r) and reaches(e["far_bound"], r["at"]),
                round(abs(e["far_bound"]) - e["nearest"]["at"], 2), abs(e["far_bound"]))
    out: list[tuple[dict, list[dict]]] = []
    named: set[tuple] = set()
    for e in sorted(entries, key=rank, reverse=True):
        mine = [c for c in _clauses(rep, e) if c["key"] not in named and (c["risk"] or not out)]
        if mine:
            out.append((e, mine))
            named |= {c["key"] for c in mine}
    return out


def _could(clauses: list[dict]) -> str:
    """What a control's failed tests could change, by kind, in KINDS order: "Could flip the ranking, end a clear lead
    and change a verdict"."""
    def some(kind):
        return {c["key"] for c in clauses if c["kind"] == kind}
    n = {k: len(some(k)) for k in ("lead", "gap")}
    verdicts = len({c["key"][1] for c in clauses if c["kind"] == "verdict"})
    words = ((["flip the ranking"] if some("order") else [])
             + ([f"end {'a clear lead' if n['lead'] == 1 else str(n['lead']) + ' clear leads'}"] if n["lead"] else [])
             + ([f"make {'a gap' if n['gap'] == 1 else str(n['gap']) + ' gaps'} clear"] if n["gap"] else [])
             + ([f"change {'a verdict' if verdicts == 1 else str(verdicts) + ' verdicts'}"] if verdicts else []))
    return "Could " + _join(words)


def answers(rep: dict) -> list[dict]:
    """One answer per control with a failed framing or order test, in report order. could_change: whether any of its
    failed tests could change a result. line: what report.md says under "<control>: FAIL.": what the shift could
    change ("Could flip the ranking, ...") or "Too small to change a result", then for each test it speaks for
    (_parts) its worst case and the results it names, the ranking first, each with the size in points of the move
    that changes it, how the scores move (module docstring) and how far the worst case falls short of it or goes
    past it. A result an earlier control's answer states at the same size, with the same move, is not stated again:
    the line gives its margin against the size stated there ("Against the sizes given for the framing shift: ...").
    flag: the same lead, on the control's flag. flips: the ranking is at risk. What the summary says of it (summary):
    risky, the results at risk; worst, the largest worst case of a test that could change one, or for a "no" the
    worst case of the test the line speaks for first; closest, that test's nearest change. parts: the tests the line
    speaks for."""
    entries = rep.get("control_impact") or []
    out, stated = [], {}
    for control in sorted({e["control"] for e in entries}):
        mine = [e for e in entries if e["control"] == control]
        parts = _parts(rep, mine)
        said = []
        for x, cl in parts:
            text = f"Worst-case shift {abs(x['far_bound']):.2f} points ({_who(x)})."
            text += "".join(f" {_cap(c['text'])}." for c in cl if _stated(c) not in stated)
            old = [c for c in cl if _stated(c) in stated]
            for src in dict.fromkeys(stated[_stated(c)] for c in old):
                text += f" Against the sizes given for the {TEST[src]} shift: " + ", ".join(
                    c["short"] + (_margin(x["far_bound"], c["limit"]["at"]) if c["limit"]["at"] else " (on the edge)")
                    for c in old if stated[_stated(c)] == src) + "."
            said.append(text)
        stated |= {_stated(c): control for _, cl in parts for c in cl if _stated(c) not in stated}
        yes = parts[0][0]["could_change"]
        risky = [c for _, cl in parts for c in cl if c["risk"]]
        lead = _could(risky) if yes else "Too small to change a result"
        out.append({
            "control": control, "could_change": yes, "parts": [x for x, _ in parts],
            "line": f"**{lead}.** " + " ".join(said), "flag": f"{lead} (control failed: {control})",
            "flips": any(c["kind"] == "order" for c in risky), "risky": risky,
            "worst": max(abs(e["far_bound"]) for e in mine if e["could_change"]) if yes else
            abs(parts[0][0]["far_bound"]),
            "closest": next(c for c in parts[0][1] if c["key"] == _key(parts[0][0]["nearest"]))})
    return out


def risk_rank(answer: dict | None) -> int:
    """Where a failed control goes among report.md's flags and in the summary: one that could flip the ranking, one
    that could change another result, one this module gives no answer for, one too small to change a result."""
    return 2 if answer is None else 0 if answer["flips"] else 1 if answer["could_change"] else 3


def summary(rep: dict) -> str:
    """The paragraph that opens report.md's summary when a framing or order test failed: every failed control in
    risk_rank order, each with what its shift could change in the report's words and its worst case (for a no, how
    far short it falls of the closest change). A result the paragraph has named, alone of its kind, is "that" one
    after. Built from the report, never by the writer. Empty when no framing or order test failed."""
    said = {a["control"]: a for a in answers(rep)}
    if not said:
        return ""
    failed = sorted((k for k, r in rep["controls"]["results"].items() if not r["passed"]),
                    key=lambda k: (risk_rank(said.get(k)), k))
    named: list[dict] = []

    def say(c):
        same = [x["key"] for x in named if x["kind"] == c["kind"]]
        if c["key"] not in same:
            named.append(c)
        return c["ref"] if same == [c["key"]] else c["verb"]
    out = []
    for k in failed:
        a = said.get(k)
        if a is None:
            out.append(f"The {TEST.get(k, k.replace('_', ' '))} check failed.")
        elif a["could_change"]:
            out.append(f"The {TEST[k]} shift could {_join([say(c) for c in a['risky']])} (worst case "
                       f"{a['worst']:.2f} points).")
        else:
            c = a["closest"]
            out.append(f"The {TEST[k]} shift is too small to change a result (worst case {a['worst']:.2f} points, "
                       f"{c['limit']['at'] - a['worst']:.2f} short of the {c['limit']['at']:.2f} points that would "
                       f"{say(c)}).")
    return "**Failed checks:** " + " ".join(out)
