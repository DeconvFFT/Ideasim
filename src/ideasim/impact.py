"""Could a failed framing or order test change a conclusion of the report? (owner decision O23)

Not a gate. A framing or order test fails when the t interval of its shift leaves out 0 (controls.shift_test); that
alone fails the control and flags the run. This module reads a finished report and says, for each failed test, whether
a shift that size could change one of the report's conclusions about the offers, with the numbers behind the answer.
report.json keeps the answers as "control_impact". report.md says them once per control (answers): right after the
control's FAIL, on its flag, and at the top of the summary (summary; report.render_md). report.json's flags, the
judge's code checks and the writer do not read them.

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
NO = "No, too small to change a result:"
TEST = {"framing_flip": "framing", "order_wording": "order/wording"}


def _who(e: dict) -> str:
    """Whose test a worst case is: the offer as report.md names it (with its framing), or the reference probe by its
    own name and what the line assumes of it."""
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


def _order(r: dict, far: float) -> dict:
    """A ranking limit as a clause of the line, with what the flag and the summary say of it."""
    a, b = r["offers"]
    risk = reaches(far, r["at"])
    out = {"limit": r, "risk": risk, "lead": "Ranking could flip", "verb": "swap", "obj": f"{a} and {b}",
           "edge": f"the ranking is on the edge, so a shift of any size could swap {a} and {b}"}
    if r["at"] == 0:
        return {**out, "text": f"The ranking is on the edge: a shift of any size could swap {a} and {b} {_move(r, '')}"}
    return {**out, "text": f"The ranking {'could flip' if risk else 'holds'}: {a} and {b} swap "
                           f"{'' if risk else 'only '}{_move(r, _size(r['at']))}{_margin(far, r['at'])}"}


def _clear(n: dict, far: float, risk: bool) -> dict:
    a, b = n["offers"]
    what = f"{a}'s clear lead over {b}" if n["clear"] else f"the difference between {a} and {b}"
    out = {"limit": n, "risk": risk, "edge": f"{what} is on the edge of clear, so a shift of any size could tip it",
           **({"lead": "Clear lead could go", "verb": "end", "obj": f"{a}'s clear lead over {b}"} if n["clear"] else
              {"lead": "Difference could turn clear", "verb": "make",
               "obj": f"the difference between {a} and {b} clear"})}
    if n["at"] == 0:
        return {**out, "text": f"{what} is on the edge of clear: a shift of any size could tip it {_move(n, '')}"}
    then = "becomes no clear difference" if n["clear"] else "becomes clear"
    return {**out, "text": f"{what} {then} {'' if risk else 'only '}{_move(n, _size(n['at']))}{_margin(far, n['at'])}"}


def _verdict(n: dict, side: bool, far: float, risk: bool) -> dict:
    """side: the offer is above the known-good median, or below the known-bad one, as the report's verdict says."""
    (x,) = n["offers"]
    only, size, margin = "" if risk else "only ", _size(n["at"]), _margin(far, n["at"])
    if n["median"] == "known-good":
        now, then = ("LEAN YES", "NO") if side else ("NO", "LEAN YES")
        way = "falls" if side else "rises"
        out = {"limit": n, "risk": risk, "lead": "Verdict could change", "verb": "turn",
               "obj": f"{x}'s {now} to {then}",
               "edge": f"{x}'s {now} is on the edge, so a shift of any size could turn it {then}"}
        if n["at"] == 0:
            return {**out, "text": f"{x}'s {now} is on the edge: a shift of any size could turn it {then} if its score "
                                   f"{way}"}
        return {**out, "text": f"{x}'s {now} turns {then} {only}if its score {way}{size}{margin}"}
    where, way = ("is no longer below", "rises") if side else ("drops below", "falls")
    move = f"take it {'above' if side else 'below'}"
    out = {"limit": n, "risk": risk, "lead": "Verdict could change",
           "verb": "lift" if side else "put", "obj": f"{x} {'above' if side else 'below'} the known-bad median",
           "edge": f"{x} is on the edge of the known-bad median, so a shift of any size could {move}"}
    if n["at"] == 0:
        return {**out, "text": f"{x} is on the edge of the known-bad median: a shift of any size could {move} if its "
                               f"score {way}"}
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
    """What an entry puts at risk, in the report's words: the ranking (with two offers or more), then its nearest
    change when that is not the ranking."""
    n, far = e["nearest"], e["far_bound"]
    r = n if n["change"] == "order" else ranking(rep, e["target"])
    out = [_order(r, far)] if r else []
    if n["change"] == "clear":
        out.append(_clear(n, far, e["could_change"]))
    elif n["change"] == "verdict":
        out.append(_verdict(n, _side(rep, n), far, e["could_change"]))
    return out


def _key(c: dict) -> tuple:
    """What a clause states, whatever the shift it is read against. Whose test holds an offer to its verdict does not
    change the words (the offer's score moves either way); for a gap it does (one offer alone, at the full size)."""
    n = c["limit"]
    return (n["change"], tuple(n["offers"]), n["at"], n.get("median"),
            n.get("other_way") if n["change"] != "verdict" else None)


def _parts(rep: dict, entries: list[dict]) -> list[tuple[dict, list[dict]]]:
    """The failed tests of one control the line speaks for, each with its clauses: first the one that could flip the
    ranking, else the one furthest past its nearest change (or nearest to it), then any test whose clauses say
    something the ones before do not, or that a larger shift there would. A test held to the same statements with a
    shift no larger adds nothing (always so with two offers)."""
    def rank(e):
        r = ranking(rep, e["target"]) if e["nearest"]["change"] != "order" else e["nearest"]
        return (e["could_change"], bool(r) and reaches(e["far_bound"], r["at"]),
                round(abs(e["far_bound"]) - e["nearest"]["at"], 2), abs(e["far_bound"]))
    out: list[tuple[dict, list[dict]]] = []
    for e in sorted(entries, key=rank, reverse=True):
        mine = _clauses(rep, e)
        if not any([_key(c) for c in mine] == [_key(c) for c in cl] and abs(e["far_bound"]) <= abs(s["far_bound"])
                   for s, cl in out):
            out.append((e, mine))
    return out


def answers(rep: dict) -> list[dict]:
    """One answer per control with a failed framing or order test, in report order. could_change: whether any of its
    failed tests could change a result. line: what report.md says right after "<control>: FAIL.", the answer first,
    then for the test it speaks for (_parts) its worst case and what is at risk, the ranking first, each with the size
    in points of the move that changes it, how the scores move (module docstring) and how far the worst case falls
    short of it or goes past it. flag: the answer on the control's flag, the result at risk (or that results hold)
    first. sentence: the same, for the top of the summary. parts: the tests the line speaks for."""
    entries = rep.get("control_impact") or []
    out = []
    for control in sorted({e["control"] for e in entries}):
        parts = _parts(rep, [e for e in entries if e["control"] == control])
        e, clauses = parts[0]
        yes, far = e["could_change"], abs(e["far_bound"])
        said = [f"worst-case shift {abs(x['far_bound']):.2f} points ({_who(x)}). "
                + ". ".join(_cap(c["text"]) for c in cl) + "." for x, cl in parts]
        lead = next(c for c in clauses if c["risk"]) if yes else clauses[-1]
        holds = yes and clauses[0] is not lead and not clauses[0]["risk"]
        if lead["limit"]["at"] == 0:
            flag_cmp = how = f"; {lead['edge']}"
        else:
            at = f"{lead['limit']['at']:.2f}-point move"
            cmp = ("past" if far > lead["limit"]["at"] else "as large as") if yes else "short of"
            flag_cmp = f", {cmp} the {at} that {lead['verb']}s {lead['obj']}"
            how = f", {cmp} the {at} that " + ("does it" if yes else f"would {lead['verb']} {lead['obj']}")
        what = f"could {lead['verb']} {lead['obj']}" if yes else "is too small to change a result"
        out.append({
            "control": control, "could_change": yes, "parts": [x for x, _ in parts],
            "line": f"**{YES if yes else NO}** " + " ".join([said[0], *("W" + x[1:] for x in said[1:])]),
            "flag": f"{lead['lead'] if yes else 'Results hold'}: {TEST[control]} worst-case shift {far:.2f} points"
                    f"{flag_cmp}{'; ranking holds' if holds else ''} (control failed: {control})",
            "sentence": f"The {TEST[control]} shift {what} (worst case {far:.2f} points{how})"
                        f"{'; the ranking holds' if holds else ''}."})
    return out


def summary(rep: dict) -> str:
    """The paragraph that opens report.md's summary when a framing or order test failed: every failed control, those
    that could change a result first, each with its answer and its flag's numbers. Built from the report, never by the
    writer. Empty when no framing or order test failed."""
    said = {a["control"]: a for a in answers(rep)}
    if not said:
        return ""
    failed = sorted((k for k, r in rep["controls"]["results"].items() if not r["passed"]),
                    key=lambda k: (k not in said, not (k in said and said[k]["could_change"]), k))
    return "**Failed checks:** " + " ".join(
        said[k]["sentence"] if k in said else f"The {TEST.get(k, k.replace('_', ' '))} check failed." for k in failed)
