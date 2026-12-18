"""Could a failed framing or order test change a conclusion of the report? (owner decision O23)

Not a gate. A framing or order test fails when the t interval of its shift leaves out 0 (controls.shift_test); that
alone fails the control and flags the run. This module reads a finished report and says, for each failed test, whether
a shift that size could change one of the report's conclusions about the offers, with the numbers behind the answer.
report.json keeps the answers as "control_impact". report.md nests each as a line under its control (lines) and adds
the control's answer to its flag (report.render_md); report.json's flags, the judge's code checks and the writer do
not read them.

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


YES = "Yes, could change a result:"
NO = "No, failed but too small to change a result:"
FLAG = {True: "yes, could change a result", False: "no, too small to change a result"}


def _offer(target: str) -> str:
    """An offer as report.md names it; the reference probe by a plain name."""
    stem = target.removeprefix(PROBE)
    if stem == target:
        return target
    return "probe offer" if stem == "probe-1" else f"probe offer {stem}"


def _size(at: float) -> str:
    return " at all" if at == 0 else f" {at:.2f} points"


def _move(n: dict, size: str) -> str:
    """How the two offers of a pair's limit move to reach it: in opposite directions, or one alone (other_way)."""
    o = n.get("other_way")
    return f"if {o} alone moves{size}" if o else f"if they move{size} in opposite directions"


def _order(r: dict, at_risk: bool) -> tuple[str, str]:
    """A ranking limit as a clause, and its short form for a line that repeats it."""
    a, b = r["offers"]
    if at_risk:
        return (f"the ranking could change ({a} and {b} swap {_move(r, _size(r['at']))})",
                "the ranking could change, as above")
    return f"the ranking holds ({a} and {b} swap only {_move(r, _size(r['at']))})", "the ranking holds, as above"


def _clear(n: dict, at_risk: bool) -> tuple[str, str]:
    a, b = n["offers"]
    what = f"{a}'s clear lead over {b}" if n["clear"] else f"the difference between {a} and {b}"
    short = f"{what} {'is at risk' if at_risk else 'holds'}, as above"
    if n["at"] == 0:
        return f"{what} is on the edge of clear: a shift of any size could tip it {_move(n, '')}", short
    then = "becomes no clear difference" if n["clear"] else "becomes clear"
    return f"{what} {then} {'' if at_risk else 'only '}{_move(n, _size(n['at']))}", short


def _verdict(n: dict, side: bool, at_risk: bool) -> tuple[str, str]:
    """side: the offer is above the known-good median, or below the known-bad one, as the report's verdict says."""
    (x,) = n["offers"]
    only, size = "" if at_risk else "only ", _size(n["at"])
    if n["median"] == "known-good":
        now, then = ("LEAN YES", "NO") if side else ("NO", "LEAN YES")
        return (f"{x}'s {now} turns {then} {only}if its score {'falls' if side else 'rises'}{size}",
                f"{x}'s {now} {'is at risk' if at_risk else 'holds'}, as above")
    where = "is no longer below" if side else "drops below"
    return (f"{x} {where} the known-bad median {only}if its score {'rises' if side else 'falls'}{size}",
            f"{x}'s place against the known-bad median {'is at risk' if at_risk else 'holds'}, as above")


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


def lines(rep: dict) -> list[tuple[dict, str]]:
    """Each entry of rep["control_impact"] with the line report.md nests under its failed control, in report order.
    The answer first; then what is at risk in the report's words, each with the size of the move that changes it
    and the move, in no direction its limit does not hold (module docstring): the ranking, and the nearest change
    when that is not the ranking. A clause the line above also holds is said in short, "as above"; a line that holds
    the same clauses as the line above says "the same as above"."""
    out, above = [], []
    for e in sorted(rep.get("control_impact") or [], key=lambda e: e["control"]):
        n, far = e["nearest"], e["far_bound"]
        if n["change"] == "order":
            clauses = [_order(n, e["could_change"])]
        else:
            mine = (_clear(n, e["could_change"]) if n["change"] == "clear"
                    else _verdict(n, _side(rep, n), e["could_change"]))
            r = ranking(rep, e["target"])
            rank = _order(r, reaches(far, r["at"])) if r else None
            clauses = [mine] if rank is None else [rank, mine] if reaches(far, r["at"]) else [mine, rank]
        full = [f for f, _ in clauses]
        body = "the same as above" if full == above else "; ".join(
            short if f in above else f for f, short in clauses)
        above = full
        who = _offer(e["target"]) + ("" if len(TESTS[e["control"]]) == 1 else f", {e['test']}")
        out.append((e, f"**{YES if e['could_change'] else NO}** {body}. Worst-case shift {abs(far):.2f} points "
                        f"({who})."))
    return out
