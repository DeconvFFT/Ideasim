"""Could a failed framing or order test change what the report concludes? (owner decision O23)

Not a gate. A framing or order test fails when the t interval of its shift leaves out 0 (controls.shift_test); that
alone fails the control and flags the run. This module reads a finished report and says, for each failed test, whether
a shift that size could change the ranking of the offers or an offer's verdict, with the numbers behind the answer.
report.json keeps the answers as "control_impact" and report.md shows each as a line under its control
(report.render_md). Nothing else reads them: not the flags, not the judge's code checks, not the writer.

A limit is the smallest shift of an offer's score at which one thing the report states about that offer changes:
- order: half the gap to another offer. Shifts in opposite directions on the two swap their ranks at half the gap.
  Every gap sets one, clear or not: the report ranks the offers by mean either way ("Ranked offers", claim C1).
- clear: for a gap the report calls not clear ("No clear difference between a and b"), half the distance from the
  nearer end of its 95% interval to 0. Opposite shifts move the interval by twice their size, and once it leaves 0
  the same data read as a clear difference.
- verdict: the distance of the offer's mean from the known-good median (LEAN YES or NO) and from the known-bad
  median ("also below the known-bad median").
A failed test could change something when the far end of its interval (the bound farther from 0) reaches the nearest
limit of the offer it tested. The reference probe is not one of the run's offers and stands in for all of them, so it
takes the nearest limit of any offer.

O23 measured this as rule M1 (notes/control_rules.md, "Margin rules measured") with clear gaps only. A run whose gap
was not clear was then left with the verdict limits alone, about 1.6 away on the mock, and a bias of 0.2 to 0.5 would
have read as unable to change anything. scripts/control_rules_experiment.py keeps M1 as measured and takes its
arithmetic from here.

Not covered: a shift under half of a clear gap can still leave that gap not clear. The report would name the same
offer first, so the line does not count it, and a clear gap's limit stays the half gap that O23 measured.
"""
from __future__ import annotations

PROBE = "ref:probe/"
# control -> (key of the test in the control's result for a target, None when the result is the test; its name)
TESTS = {"framing_flip": (("own", "own framing"), ("competitor", "competitor framing")),
         "order_wording": ((None, "reversed order and reworded questions"),)}
MEDIANS = ("known-good", "known-bad")
SHOWN = ("at", "gap", "mean", "value")  # a limit's numbers, kept in the report as the line prints them


def limits(means: dict[str, float], pairwise: list[dict], good_median: float,
           bad_median: float) -> dict[str, list[dict]]:
    """Per offer, its limits (see the module docstring), unrounded. `pairwise` is report.json's: a, b, diff and
    clear, and for a gap that is not clear its 95% interval ci. `clear` is taken as given, never recomputed: the
    report decided it on unrounded bounds."""
    out = {k: [{"at": abs(m - v), "change": "verdict", "offers": [k], "mean": m, "median": name, "value": v}
               for name, v in zip(MEDIANS, (good_median, bad_median))] for k, m in means.items()}
    for p in pairwise:
        pair = {"offers": [p["a"], p["b"]], "gap": abs(p["diff"]), "clear": bool(p["clear"])}
        steps = [{"at": abs(p["diff"]) / 2, "change": "order", **pair}]
        if not p["clear"]:
            lo, hi = p["ci"]
            steps.append({"at": max(0.0, min(-lo, hi)) / 2, "change": "clear", **pair, "ci": [lo, hi]})
        for k in pair["offers"]:
            if k in out:
                out[k] += steps
    return out


def target_limits(target: str, limits: dict[str, list]) -> list:
    """The limits a tested offer is held to: its own, or every offer's for the reference probe. Any other target
    must be one of the run's offers: a misspelled name raises KeyError."""
    return [x for xs in limits.values() for x in xs] if target.startswith(PROBE) else list(limits[target])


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


def of_report(rep: dict) -> list[dict]:
    """One entry per failed framing or order test of a report: the control, the test and its target, the shift, the
    far bound of its interval and the interval's level, the nearest limit the target is held to, and could_change.
    Numbers are rounded to 2 decimals, as the line prints them, and could_change is decided on those: the line never
    prints a far bound equal to the limit beside a "no", and since rounding keeps order it never turns a shift that
    reaches the limit into one that does not. Results that hold no such test (controls not run, a reference set
    that failed its manifest, the SPEC rules of reports saved before O21) give no entry."""
    res = (rep.get("controls") or {}).get("results") or {}
    medians = res.get("known_bad_reference") or {}
    if "good_median" not in medians:
        return []
    lim = limits({a["arm"]: a["mean"] for a in rep["arms"]}, rep["pairwise"], medians["good_median"],
                 medians["bad_median"])
    out = []
    for control, parts in TESTS.items():
        for target, info in sorted(((res.get(control) or {}).get("offers") or {}).items()):
            for key, name in parts:
                t = info if key is None else info.get(key)
                if not (isinstance(t, dict) and t.get("passed") is False and {"shift", "lo", "hi", "level"} <= set(t)):
                    continue
                near = _shown(min(target_limits(target, lim), key=lambda x: x["at"]))
                far = r2(far_bound(t["lo"], t["hi"]))
                out.append({"control": control, "test": name, "target": target, "shift": r2(t["shift"]),
                            "far_bound": far, "level": t["level"], "could_change": reaches(far, near["at"]),
                            "nearest": near})
    return out


def line(e: dict) -> str:
    """An entry of of_report as the sentence report.md shows under the failed control. A "no" ends by saying that
    the control still fails: the answer is a reading aid, not a pass."""
    n = e["nearest"]
    names, opposite = " and ".join(n["offers"]), "if their scores move that far in opposite directions"
    if n["change"] == "order":
        what = (f"{names} swap ranks {opposite} (half of their {n['gap']:.2f} gap"
                + ("" if n["clear"] else ", which is not clear") + ")")
    elif n["change"] == "clear":
        what = (f"the difference between {names}, not clear now, becomes clear {opposite} (its 95% interval is "
                f"{n['ci'][0]:.2f} to {n['ci'][1]:.2f})")
    else:
        what = (f"{names}'s verdict changes if its score moves that far (mean {n['mean']:.2f}, {n['median']} median "
                f"{n['value']:.2f})")
    probe = (" A reference probe stands in for every offer, so the nearest change of any offer counts."
             if e["target"].startswith(PROBE) else "")
    return (f"{e['control']}, {e['target']}, {e['test']}: could this change the ranking or a verdict? "
            f"{'Yes' if e['could_change'] else 'No'}. The shift is {e['shift']:+.2f}, and {e['far_bound']:+.2f} at "
            f"the far end of its {100 * e['level']:.4g}% interval. "
            f"That {'reaches' if e['could_change'] else 'is short of'} {n['at']:.2f}, where {what}.{probe}"
            + ("" if e["could_change"] else " The control still fails."))
