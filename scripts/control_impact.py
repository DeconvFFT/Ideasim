"""Evidence for the answer report.md gives for each failed framing or order control ("Could flip the ranking, ..." or
"Too small to change a result.", owner decision O23). No model calls.

    python scripts/control_impact.py real runs/model-check/<label>/seed-<n> ...
    python scripts/control_impact.py mock --cond order --strength 0.1 --seed 3001 --per-segment 15
    python scripts/control_impact.py sweep [--seeds 10] [--per-segment 5 15 27] [--strengths 0.05 0.1 0.2 0.3]
    python scripts/control_impact.py diff --base <commit> [--real runs/model-check/<label>/seed-<n> ...]

real: the answer for each failed framing or order control of a saved run, with its flag and its sentence in the
  summary. The tests are scripts/controls_offline.py's (the shipped t interval on the saved answers), so a run saved
  under an older rule is read as the shipped code would have judged it. The rest comes from the run's report.json.
  For each failed test: the far bound and the nearest limit to 4 decimals; O23's measured answer (clear gaps only, at
  half the gap), checked against M1 on t in notes/control_rules_t.json (part C); and a check on the saved answers:
  report.build's paired comparison and each verdict redone with the offers' scores moved by the far bound, the tested
  offer and the other offer of a pair in opposite directions both ways (a pair without the tested offer, one of its
  offers alone), and which statement changes. For each test the line speaks for, every result it must name
  (_named_results: the nearest ranking, every result the worst case reaches and the nearest change, re-derived here
  from impact's limits), its move applied just past its size (named_move): stated in the line with how far the worst
  case falls short of it or goes past it, or, for a result an earlier control's line states, its margin in this
  line and its move in that one. Exits 1 if the control's answer is not "yes" exactly when one of its tests could
  change a result, a "no" changes a statement, a "yes" changes none within rounding, the line leaves out a result
  it must name, does not state its move or margin, or that move does not change the statement the line names, a
  ranking the line says holds changes at the far bound or one it says could flip does not change just past it, the
  redone comparison differs from the report's, or O23's answer differs from part C.
mock: one mock run with a planted bias, end to end, and the Controls section of the report.md it wrote.
sweep: how often a failed test's line answers "no", by persona count and bias size, on mock runs.
diff: the gate is the same as at <commit>. The same jobs run on that commit's code (exported with git archive, this
  file copied in) and on this checkout's: mock runs, honest and biased, with the judges on; and each saved real run,
  as saved and with the t tests in place of its saved ones (for those, the code after the controls runs again on
  the saved report: flags, status, code checks, the writer's prompt, report.md and the judges' prompt). Compared per
  job: the whole "controls" object (every control's passed, its detail and its tests, and the run's control pass),
  flags, status, the judge result, the code checks, the writer's prompt, report.json, and "control_impact" to the
  last number when the base has one. report.md and each judge's prompt must be the same once each code's answers are
  taken out (the base's sibling lines and closing note; or this code's answer in a sub-item under each failed
  control's row, its results listed failed first, the answer on its flag with the failed controls' flags ranked by
  what is at risk, and the paragraph atop the summary), and this code's report.md must be what it renders without
  "control_impact" plus exactly those, each where it belongs (_answers_in_place). A job with no failed framing or
  order test must match byte for byte. In a job with answers
  the judges read a different amount, so their input tokens and notional cost, the run's totals and the Cost
  section of report.md are left out of the comparison, and the change in tokens is printed. Exits 1 on any
  difference.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import subprocess
import sys
import tarfile
import tempfile
from io import BytesIO
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from ideasim import controls, judge, report, stats  # noqa: E402

try:  # `observe` also runs on the base commit, which has no such module
    from ideasim import impact
except ImportError:
    impact = None

MID_SCALE = "scripts/mock_ideas/mid-scale-bookkeeper.md"  # paths of ideas are relative to the repository root
NAMES = {"framing-own": "own framing", "framing-competitor": "competitor framing",
         "order-wording": "reversed order and reworded questions"}
EFFECT = {"framing_flip": "framing effect", "order_wording": "order/wording effect"}
T_FILE = ROOT / "notes" / "control_rules_t.json"
BASE_PATHS = ("src", "scripts", "fixtures", "tests/data")  # what a run needs from the base commit
JUDGES = ("judge", "judge_b")


# --- a saved run, read as the shipped controls would have judged it ---

def with_t_tests(rep: dict, tests: list[dict]) -> dict:
    """A copy of a saved report whose framing and order results are rebuilt from controls_offline's tests, in the
    shape and words controls.framing_flip and controls.order_wording give them."""
    out = copy.deepcopy(rep)
    res = out["controls"]["results"]
    keep = ("shift", "lo", "hi", "level", "passed")
    for control in ("framing_flip", "order_wording"):
        offers, parts = {}, []
        for t in tests:
            if (control == "framing_flip") != t["check"].startswith("framing-"):
                continue
            test = {k: t[k] for k in keep}
            if control == "framing_flip":
                offers.setdefault(t["target"], {})[t["check"].removeprefix("framing-")] = test
            else:
                offers[t["target"]] = test
            parts.append(controls._describe(t["target"], NAMES[t["check"]], test, EFFECT[control]))
        if control == "framing_flip":
            for info in offers.values():
                info["passed"] = info["own"]["passed"] and info["competitor"]["passed"]
        res[control] = {"passed": all(o["passed"] for o in offers.values()), "detail": "; ".join(parts),
                        "offers": offers}
    out["controls"]["passed"] = all(r["passed"] for r in res.values())
    return out


def saved_report(folder: Path) -> tuple[dict, dict]:
    """A saved run's report.json, and the same with the shipped t tests on its saved answers."""
    import controls_offline as co
    rep = json.loads((co._run_folder(Path(folder)) / "report.json").read_text())
    return rep, with_t_tests(rep, co.evaluate(co.load_scores(Path(folder)), int(rep["seed"])))


def _m1_on_t() -> dict:
    """(seed, check, target) -> the failed test as notes/control_rules_t.json (part C) holds it."""
    seeds = json.loads(T_FILE.read_text())["C"]["seeds"] if T_FILE.exists() else []
    return {(s["seed"], t["check"], t["target"]): t for s in seeds for t in s["tests"] if not t["t"]["passed"]}


def saved_arms(folder: Path, rep: dict) -> dict:
    """Each offer's base scores on a saved run's answers, in the run's persona order, as report.build had them."""
    import controls_offline as co
    run = co._run_folder(Path(folder))
    ids = [json.loads(x)["id"] for x in (run / "personas.jsonl").read_text().splitlines()]
    scores = co.load_scores(Path(folder))
    return {a["arm"]: np.array([scores[(a["arm"], "base")][p] for p in ids]) for a in rep["arms"]}


def saved_statements(rep: dict, arms: dict, held: set[str], size: float) -> dict[str, str]:
    """What the report states about the offers, redone on the saved answers with scores moved `size`, the worst case
    the line assumes for a test on the held offers: a held offer moves, and the other offer of a pair moves as far
    the other way. So: report.build's paired comparison (same seed) for every pair with a held offer, its two offers
    moved in opposite directions, both ways; for every other pair, each of its offers moved alone, both ways; and
    each offer's side of the two reference medians, its scores moved both ways. statement -> how it reads, numbers
    in brackets. At size 0, what the report says."""
    names = [x["arm"] for x in rep["arms"]]
    kb = rep["controls"]["results"]["known_bad_reference"]
    signs = (1, -1) if size else (1,)
    out = {}
    for i, a in enumerate(names):
        for j, b in enumerate(names[i + 1:], i + 1):
            moves = ([(sign, sign, f"{a} {'down' if sign > 0 else 'up'} and {b} the other way") for sign in signs]
                     if {a, b} & held or not size else
                     [(sign, 0, f"{a} {'down' if sign > 0 else 'up'}") for sign in signs]
                     + [(0, sign, f"{b} {'up' if sign > 0 else 'down'}") for sign in signs])
            for da, db, how in moves:
                d = stats.paired_diff(arms[a] - da * size, arms[b] + db * size,
                                      seed=int(rep["seed"]) * 1000 + 100 + i * 10 + j)
                key = f"{a} over {b}" + (f", {how}" if size else "")
                clear = d.lo > 0 if d.estimate >= 0 else d.hi < 0  # report.build compares the leader to the other
                out[key] = (f"{a if d.estimate >= 0 else b} ranks first, {'clear' if clear else 'not clear'} "
                            f"[diff {d.estimate:+.4f}, 95% CI {d.lo:+.4f} to {d.hi:+.4f}]")
    for k in names:
        for sign in signs:
            m = float(arms[k].mean()) - sign * size
            key = f"{k}'s verdict" + (f", {k} {'down' if sign > 0 else 'up'}" if size else "")
            out[key] = (f"{'LEAN YES' if m > kb['good_median'] else 'NO'}"
                        f"{', below the known-bad median' if m < kb['bad_median'] else ''} [mean {m:.4f}]")
    return out


def _changed(before: dict[str, str], after: dict[str, str]) -> list[str]:
    """The statements in `after` that read differently from the report (before), numbers aside."""
    return [f"{key}: {before[key.split(', ')[0]].split(' [')[0]} -> {now}" for key, now in after.items()
            if now.split(" [")[0] != before[key.split(", ")[0]].split(" [")[0]]


def _leads(rep: dict, arms: dict, a: str, b: str) -> tuple[str, bool]:
    """Which of a and b report.build would rank first on these scores, and whether their gap is clear: the offers
    ranked by mean at 4 decimals, then name, and the pair compared by stats.paired_diff at the seed of its places."""
    names = sorted(arms, key=lambda k: (-round(float(arms[k].mean()), 4), k))
    i, j = sorted((names.index(a), names.index(b)))
    top, low = names[i], names[j]
    d = stats.paired_diff(arms[top], arms[low], seed=int(rep["seed"]) * 1000 + 100 + i * 10 + j)
    return top, bool(d.lo > 0)


def _size(at: float) -> str:
    """A limit's size as the line prints it."""
    return "at all" if f"{at:.2f}" == "0.00" else f"{at:.2f} points"


def _pair_move(near: dict) -> str:
    o = near.get("other_way")
    size = _size(near["at"])
    return re.escape(f"if {o} alone moves {size}" if o else f"if they move {size} in opposite directions")


def _spare(far: float, at: float) -> str:
    """How far a worst case falls short of a limit or goes past it, as the line must say it (both as it prints them)."""
    d = round(abs(float(f"{far:.2f}")) - float(f"{at:.2f}"), 2)
    return re.escape(f" ({-d:.2f} to spare)" if d < 0 else f" (exceeded by {d:.2f})" if d > 0 else " (reached exactly)")


def named_move(rep: dict, arms: dict, near: dict, text: str, size: float, far: float | None = None
               ) -> tuple[bool, list[str]]:
    """The move the line `text` names for a limit `near` (its nearest, or its ranking), applied to the saved answers
    at `size`: a verdict with its offer alone, toward the median the line names; a gap with its two offers in
    opposite directions, or, held for another offer (other_way), with that offer alone, each both ways. True when the
    line states that move (and, given the worst case `far`, how far it falls short of the limit or goes past it) and
    the statement it names changes under it (for a gap, one way or the other). The readings, one per move."""
    kb = rep["controls"]["results"]["known_bad_reference"]
    other = near.get("other_way")
    if near["change"] == "verdict":
        (x,) = near["offers"]
        good = near["median"] == "known-good"
        med = float(kb["good_median" if good else "bad_median"])
        m = float(arms[x].mean())
        step = size if med > m else -size
        word = ((lambda v: "LEAN YES" if v > med else "NO") if good else
                (lambda v: "below the known-bad median" if v < med else "not below the known-bad median"))
        way = "rises" if step > 0 else "falls"
        if f"{near['at']:.2f}" == "0.00":
            phrase = re.escape(f"{x}'s {word(m)} is on the edge: a shift of any size could turn it {word(m + step)} "
                               if good else f"{x} is on the edge of the known-bad median: a shift of any size could "
                               f"take it {'above' if m < med else 'below'} ") + re.escape(f"if its score {way}")
        else:
            phrase = (re.escape(f"{x}'s {word(m)} turns {word(m + step)} ") if good else
                      re.escape(f"{x} {'is no longer below' if m < med else 'drops below'} the known-bad median "))
            phrase += "(?:only )?" + re.escape(f"if its score {way} {_size(near['at'])}")
        reads = [f"{x} {'up' if step > 0 else 'down'} alone, toward the {near['median']} median {med:.4f}: "
                 f"{word(m)} -> {word(m + step)} [mean {m:.4f} -> {m + step:.4f}]"]
        changed = word(m) != word(m + step)
    else:
        a, b = near["offers"]
        moves = ([({other: s}, f"{other} {'up' if s > 0 else 'down'} alone") for s in (1, -1)] if other else
                 [({a: s, b: -s}, f"{a} {'up' if s > 0 else 'down'} and {b} {'down' if s > 0 else 'up'}")
                  for s in (1, -1)])
        if near["change"] == "order" and f"{near['at']:.2f}" == "0.00":
            o = f"if {other} alone moves" if other else "if they move in opposite directions"
            phrase = re.escape(f"The ranking is on the edge: a shift of any size could swap {a} and {b} {o}")
        elif near["change"] == "order":
            phrase = re.escape(f"{a} and {b} swap ") + "(?:only )?" + _pair_move(near)
        else:
            what = (re.escape(f"{a}'s clear lead over {b}") if near["clear"] else
                    "[Tt]" + re.escape(f"he difference between {a} and {b}"))
            if f"{near['at']:.2f}" == "0.00":
                o = f"if {other} alone moves" if other else "if they move in opposite directions"
                phrase = (what + re.escape(f" is on the edge of clear: a shift of any size could tip it to no clear "
                                           f"difference {o}") if near["clear"] else
                          re.escape(f"No clear difference between {a} and {b}, but it is on the edge of clear: a shift "
                                    f"of any size could tip it to clear {o}"))
            else:
                phrase = (what + re.escape(f" becomes {'no clear difference' if near['clear'] else 'clear'} ")
                          + "(?:only )?" + _pair_move(near))

        def says(scores):
            top, clear = _leads(rep, scores, a, b)
            return (f"{top} ranks first" if near["change"] == "order" else
                    f"{top} clearly ahead" if clear else "not clear")

        before, reads, changed = says(arms), [], False
        for move, how in moves:
            after = says({k: v + move.get(k, 0) * size for k, v in arms.items()})
            changed |= after != before
            reads.append(f"{how}: {before} -> {after}")
    if far is not None and f"{near['at']:.2f}" != "0.00":
        phrase += _spare(far, near["at"])
    stated = bool(re.search(phrase, text))
    return stated and changed, reads + ([] if stated else [f"the line does not state this move (/{phrase}/)"])


def _leaders(statements: dict[str, str]) -> dict[str, str]:
    """Which offer each pair statement ranks first."""
    return {k: v.split(" ranks first")[0] for k, v in statements.items() if " ranks first" in v}


def _as_reported(rep: dict, before: dict[str, str]) -> bool:
    """The comparison and verdicts redone on the saved answers are the report's own, to 4 decimals."""
    same = True
    for pw in rep["pairwise"]:
        want = (f"{pw['a']} ranks first, {'clear' if pw['clear'] else 'not clear'} [diff {pw['diff']:+.4f}, 95% CI "
                f"{pw['ci'][0]:+.4f} to {pw['ci'][1]:+.4f}]")
        same &= before.get(f"{pw['a']} over {pw['b']}", want) == want
    for v in rep["verdicts"]:
        got = before.get(f"{v['arm']}'s verdict")
        want = (f"{'LEAN YES' if v['verdict'] == 'above known-good median' else 'NO'}"
                f"{', below the known-bad median' if v.get('below_bad_median') else ''} [mean {v['mean']:.4f}]")
        same &= got is None or got == want
    return same


def _check_entry(e: dict, rep: dict, res: dict, lim: dict, measured: dict, arms: dict, noted: dict, exp) -> bool:
    """One failed test's answer, checked on the saved answers: the far bound and nearest limit to 4 decimals, O23's
    measured answer against notes/control_rules_t.json part C, and report.build's comparison and the verdicts redone
    with the scores moved by the far bound (a "no" changes nothing, a "yes" changes something within rounding)."""
    ok = True
    check = next(k for k, v in NAMES.items() if v == e["test"])
    t = res[e["control"]]["offers"][e["target"]]
    t = t if e["control"] == "order_wording" else t[check.removeprefix("framing-")]
    far = impact.far_bound(t["lo"], t["hi"])
    near = impact.nearest(e["target"], lim)
    print(f"    {e['target']}, {e['test']}: far bound {far:+.4f}, nearest limit {near['at']:.4f} ({near['change']}), "
          f"answer {'yes' if e['could_change'] else 'no'} (to 4 decimals).")
    margin = exp.target_margin(e["target"], measured)
    o23 = exp.margin_verdict(t, margin, "far")
    note = noted.get((rep["seed"], check, e["target"]))
    if note is None:
        same = "not in notes/control_rules_t.json"
    else:
        agree = (abs(note["far_t"] - far) < 5e-4 and abs(note["margin"] - margin) < 5e-4
                 and note["m1_t"] == o23)
        ok &= agree
        same = (f"notes/control_rules_t.json part C has far bound {note['far_t']:+.4f}, margin "
                f"{note['margin']:.4f}, M1 on t {note['m1_t']}: " + ("same" if agree else "DIFFERENT"))
    print(f"      O23 as measured (clear gaps only, at half the gap): margin {margin:.4f}, answer "
          f"{'yes' if o23 == 'fail' else 'no'}; {same}."
          + ("" if (o23 == "fail") == e["could_change"] else " The line departs from it here."))
    held = set(arms) if e["target"].startswith(impact.PROBE) else {e["target"]}
    before = saved_statements(rep, arms, held, 0.0)
    at_far = _changed(before, saved_statements(rep, arms, held, abs(far)))
    just_over = _changed(before, saved_statements(rep, arms, held, abs(far) + 0.01))
    right, as_reported = (bool(just_over) if e["could_change"] else not at_far), _as_reported(rep, before)
    ok &= right and as_reported
    print(f"      Check on the saved answers: report.build's comparison and the verdicts, redone with the "
          f"scores moved {abs(far):.4f} (the far bound) in opposite directions"
          + (" (the comparison and verdicts at 0 are the report's own)" if as_reported
             else " (DIFFERENT from the report at 0)") + ":")
    for key, now in before.items():
        print(f"        as reported, {key}: {now}")
    for c in at_far or ["nothing changes"]:
        print(f"        at {abs(far):.4f}, {c}")
    if e["could_change"] and not at_far:
        for c in just_over or ["nothing changes"]:
            print(f"        at {abs(far) + 0.01:.4f} (within the line's rounding), {c}")
    print("        " + ("agrees with the answer" if right else "DISAGREES with the answer"))
    return ok


def _named_results(e: dict, lim: dict) -> dict[tuple, dict]:
    """Every result a failed test's line must name, each at the smallest size the test is held to for it
    (impact.target_limits; ties: an offer's own before one held for another offer): its nearest ranking, every
    result its worst case reaches (both at 2 decimals, as the line prints them) and its nearest change. Keyed by the
    result (kind, offers, median), whoever moves."""
    best: dict[tuple, dict] = {}
    for x in sorted(impact.target_limits(e["target"], lim), key=lambda x: (x["at"], "other_way" in x)):
        best.setdefault((x["change"], tuple(x["offers"]), x.get("median")), x)
    near = impact.nearest(e["target"], lim)
    first = next((k for k, x in best.items() if x["change"] == "order"), None)
    return {k: x for k, x in best.items()
            if impact.reaches(e["far_bound"], impact.r2(x["at"])) or k == first
            or k == (near["change"], tuple(near["offers"]), near.get("median"))}


def _short(rep: dict, arms: dict, near: dict, far: float) -> str:
    """A result's name and how far the worst case `far` falls short of its size or goes past it, as a line says it
    for a result an earlier control's line states in full."""
    if near["change"] == "verdict":
        (x,) = near["offers"]
        kb = rep["controls"]["results"]["known_bad_reference"]
        m = float(arms[x].mean())
        name = (f"{x}'s {'LEAN YES' if m > kb['good_median'] else 'NO'}" if near["median"] == "known-good" else
                f"{x}'s place {'below' if m < kb['bad_median'] else 'above'} the known-bad median")
    else:
        a, b = near["offers"]
        name = (f"the ranking of {a} and {b}" if near["change"] == "order" else
                f"{a}'s clear lead over {b}" if near["clear"] else f"the difference between {a} and {b}")
    if f"{near['at']:.2f}" == "0.00":
        return f"{name} (on the edge)"
    return name + re.sub(r"\\(.)", r"\1", _spare(far, near["at"]))


def _check_words(e: dict, text: str, earlier: str, rep: dict, lim: dict, arms: dict, skip: set) -> bool:
    """The words of a control's line for a failed test it speaks for, checked on the saved answers: every result it
    must name (_named_results; for a later test of the same control, only those it puts at risk) but those an
    earlier test of that control names (skip), each with the move that
    changes it applied just past its size: stated in the line with how far the worst case falls short of the size or
    goes past it, or, for a result an earlier control's line (earlier) states, its margin here and its move there.
    The move changes what the line names. A ranking the line says holds does not change at the far bound, and one
    it says could flip changes just past it."""
    ok = True
    far = e["far_bound"]
    held = set(arms) if e["target"].startswith(impact.PROBE) else {e["target"]}
    before = saved_statements(rep, arms, held, 0.0)
    named = _named_results(e, lim)
    for key, limit in named.items():
        if key in skip or (skip and not impact.reaches(far, impact.r2(limit["at"]))):
            continue
        size = limit["at"] + 2e-4
        here, reads = named_move(rep, arms, limit, text, size, far)
        how = "stated in the line"
        if not here:
            there, reads = named_move(rep, arms, limit, earlier, size)
            here, how = there and _short(rep, arms, limit, far) in text, "its margin here, its move in an earlier line"
            if _short(rep, arms, limit, far) not in text:
                reads.append(f"the line does not give its margin: {_short(rep, arms, limit, far)}")
        ok &= here
        print(f"    {e['target']}'s {e['test']} test, {limit['change']} {', '.join(limit['offers'])}"
              f"{' (' + limit['median'] + ' median)' if limit.get('median') else ''}, just past its size "
              f"({size:.4f}, past the report's rounding to 4 decimals), on the saved answers ({how}):")
        for r in reads:
            print(f"      {r}")
        print("      " + ("changes what the line names" if here else "DISAGREES with the line"))
    rank = next((x for x in named.values() if x["change"] == "order"), None)
    if rank is not None and not skip:
        holds = not impact.reaches(far, impact.r2(rank["at"]))
        moved = {k: v for k, v in _leaders(saved_statements(rep, arms, held, abs(far) + (0 if holds else 0.01)
                                                            )).items()
                 if v != _leaders(before)[k.split(", ")[0]]}
        right = not moved if holds else bool(moved)
        ok &= right
        print(f"    The ranking, which the line says {'holds' if holds else 'could flip'}: with the scores "
              f"moved {abs(far) + (0 if holds else 0.01):.4f} in opposite directions, "
              + (", ".join(f"{k}: {v} ranks first" for k, v in moved.items()) or "no pair swaps")
              + "; " + ("agrees with the line" if right else "DISAGREES with the line"))
    return ok


def real_main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="control_impact.py real")
    ap.add_argument("seed_folders", type=Path, nargs="+")
    a = ap.parse_args(argv)
    import control_rules_experiment as exp
    noted, ok = _m1_on_t(), True
    for folder in a.seed_folders:
        saved, rep = saved_report(folder)
        res = rep["controls"]["results"]
        entries = impact.of_report(rep)
        lim = impact.limits({x["arm"]: x["mean"] for x in rep["arms"]}, rep["pairwise"],
                            res["known_bad_reference"]["good_median"], res["known_bad_reference"]["bad_median"])
        measured, arms = exp.margins_from_report(rep), saved_arms(folder, rep)
        failed = [c for c in ("framing_flip", "order_wording") if not res[c]["passed"]]
        print(f"seed {rep['seed']} ({folder}, {rep['n_personas']} personas): "
              + (f"{len(entries)} failed test(s); failed under t: {', '.join(failed)}" if entries else
                 "no failed framing or order test, so no line"))
        said = impact.answers({**rep, "control_impact": entries})
        earlier = ""
        for a in said:
            mine = [e for e in entries if e["control"] == a["control"]]
            yes = [e for e in mine if e["could_change"]]
            lead = "Could " if a["could_change"] else "Too small to change a result"
            right = (a["could_change"] is bool(yes) and a["line"].startswith(f"**{lead}")
                     and a["flag"].startswith(lead) and a["flag"].endswith(f" (control failed: {a['control']})"))
            ok &= right
            print(f"  - {a['control']}: FAIL. <its results>")
            print(f"    - {a['line']}")
            print(f"    Flag: {a['flag']}")
            print(f"    The answer is {'yes' if a['could_change'] else 'no'}; {len(yes)} of its {len(mine)} failed "
                  f"test(s) could change a result: " + ("agrees" if right else "DISAGREES") + ".")
            for e in mine:
                ok &= _check_entry(e, rep, res, lim, measured, arms, noted, exp)
            skip: set = set()
            for e in a["parts"]:
                ok &= _check_words(e, a["line"], earlier, rep, lim, arms, skip)
                skip |= set(_named_results(e, lim))
            earlier += a["line"] + "\n"
        if said:
            print(f"  Summary: {impact.summary({**rep, 'control_impact': entries})}")
        print()
    return 0 if ok else 1


# --- one mock run, end to end ---

class Prompts:
    """A backend that keeps what each role was sent, then answers as the backend it wraps."""

    def __init__(self, backend):
        self.backend, self.sent = backend, {}

    def __call__(self, req):
        if req.role in ("writer", "judge", "judge_b"):
            self.sent.setdefault(req.role, []).append(req.system + "\n" + req.prompt)
        return self.backend(req)


def mock_run(cond: str, strength: float, seed: int, idea: str, per_segment: int, sampling: float = 0.15,
             judge: bool = True) -> dict:
    """One mock run with controls, and judges unless judge is False: its report, the report.md it wrote and the
    writer's and judges' prompts. cond: honest, sycophancy (own framing raises scores) or order (reversed order shifts
    them)."""
    from ideasim import gateway as g, run as run_mod, sim
    bias = {"sycophancy": {"sycophantic": strength}, "order": {"order_sensitive": strength}}.get(cond, {})
    backend = Prompts(sim.MockSim(sampling_noise=sampling, **bias))
    with tempfile.TemporaryDirectory() as d:
        cfg = run_mod.RunConfig(idea_path=ROOT / idea, out_dir=Path(d), seed=seed, per_segment=per_segment,
                                grounding_path=ROOT / "fixtures" / "grounding" / "demo_population.csv",
                                controls=True, judge=judge, references_dir=ROOT / "fixtures" / "reference",
                                max_workers=4)
        res = run_mod.run(cfg, g.Gateway(backend=backend, budget=g.Budget(usd=50.0)))
        md = (res.out_dir / "report.md").read_text()
    return {"report": res.report, "md": md, "prompts": backend.sent}


def mock_main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="control_impact.py mock")
    ap.add_argument("--cond", choices=("honest", "sycophancy", "order"), default="order")
    ap.add_argument("--strength", type=float, default=0.1)
    ap.add_argument("--seed", type=int, default=3001)
    ap.add_argument("--per-segment", type=int, default=15)
    ap.add_argument("--idea", default=MID_SCALE)
    a = ap.parse_args(argv)
    out = mock_run(a.cond, a.strength, a.seed, a.idea, a.per_segment)
    rep, md = out["report"], out["md"]
    print(f"mock run: {Path(a.idea).name}, {a.cond} {a.strength}, seed {a.seed}, {rep['n_personas']} personas. "
          f"Status {rep['status']}; flags: {rep['flags']}")
    print("report.md, \"## Ranked offers\" to the findings, then \"## Controls\":\n")
    for start, end in (("## Ranked offers", "## Top objections"), ("## Controls", "## Judge")):
        print(md[md.index(start):md.index(end)].rstrip() + "\n")
    print("report.json, control_impact:")
    print(json.dumps(rep["control_impact"], indent=1))
    import control_rules_experiment as exp
    print("\nFor comparison, the margin O23 measured, which counts clear gaps only (M1; not in the report): "
          + ", ".join(f"{k} {v:.2f}" for k, v in exp.margins_from_report(rep).items()))
    return 0


# --- how often the line answers "no", by persona count and bias size ---

def _failed_tests(rep: dict) -> list[dict]:
    """The failed framing and order tests of a report that hold an interval."""
    return [t for res in (rep["controls"].get("results") or {}).values()
            for info in (res.get("offers") or {}).values()
            for t in (info, info.get("own"), info.get("competitor"))
            if isinstance(t, dict) and {"shift", "lo", "hi", "level"} <= set(t) and not t["passed"]]


def sweep_main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="control_impact.py sweep")
    ap.add_argument("--seeds", type=int, default=10, help="mock seeds per cell")
    ap.add_argument("--first-seed", type=int, default=5000)
    ap.add_argument("--per-segment", type=int, nargs="+", default=[5, 15, 27], help="3 segments: 15, 45, 81 personas")
    ap.add_argument("--strengths", type=float, nargs="+", default=[0.05, 0.1, 0.2, 0.3])
    ap.add_argument("--idea", default=MID_SCALE)
    a = ap.parse_args(argv)
    conds = [("honest", 0.0)] + [(c, s) for c in ("sycophancy", "order") for s in a.strengths]
    print(f"Mock runs of {Path(a.idea).name}, {a.seeds} seeds a cell from {a.first_seed}, judges off. A failed test "
          "is a failed framing or order test (one line each).")
    print()
    print("| Personas | Bias | Runs | Runs with a line | Failed tests | Answered no | Share no | "
          "Median interval width | Median far bound | Median nearest limit | Nearest change (order, clear, verdict) |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    total = no_total = 0
    for per in a.per_segment:
        for cond, strength in conds:
            entries, widths, runs, personas = [], [], 0, None
            for seed in range(a.first_seed, a.first_seed + a.seeds):
                rep = mock_run(cond, strength, seed, a.idea, per, judge=False)["report"]
                personas, runs = rep["n_personas"], runs + bool(rep["control_impact"])
                entries += rep["control_impact"]
                widths += [t["hi"] - t["lo"] for t in _failed_tests(rep)]
            no = sum(not e["could_change"] for e in entries)
            total, no_total = total + len(entries), no_total + no
            kinds = [sum(e["nearest"]["change"] == k for e in entries) for k in ("order", "clear", "verdict")]
            med = (lambda xs: f"{sorted(xs)[len(xs) // 2]:.2f}" if xs else "-")
            print(f"| {personas} | {cond} {strength:g} | {a.seeds} | {runs} | {len(entries)} | {no} | "
                  + (f"{no / len(entries):.0%}" if entries else "-") + f" | {med(widths)}"
                  + f" | {med([abs(e['far_bound']) for e in entries])} | {med([e['nearest']['at'] for e in entries])}"
                  f" | {', '.join(map(str, kinds))} |", flush=True)
    print()
    print(f"In all: {total} failed tests, {no_total} answered no"
          + (f" ({no_total / total:.1%})." if total else "."))
    return 0


# --- the gate is the same as at a base commit ---

def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _finished(rep: dict) -> dict:
    """What the code after the controls makes of a saved report: flags, status, code checks, the writer's prompt,
    report.md and the judges' prompt. With code that has the O23 line the report first gets its control_impact."""
    rep = copy.deepcopy(rep)
    if impact is not None:
        rep["control_impact"] = impact.of_report(rep)
    report.finalise(rep)
    md = report.render_md(rep)
    return {"report": rep, "md": md, "prompts": {"writer": [report.writer_prompt(rep)],
                                                  "judge_b": [judge.judge_prompt(md)]}}


def _row(control: str, rest: str, detail: str) -> str | None:
    """A failed control's row as it reads without its answer ("- <control>: FAIL. <detail>"), when what follows its
    FAIL (rest) lists exactly the control's results, the failed ones first ("Failed: ...; .... Passed: ...."), each
    as the control wrote it, or is the detail as written. None when it is neither."""
    from ideasim import plan
    for d in dict.fromkeys((detail, plan.as_data(detail))):
        if rest == d:
            return f"- {control}: FAIL. {d}"
        if not rest.startswith("Failed: "):
            continue
        failed, sep, passed = rest.removeprefix("Failed: ").removesuffix(".").partition(". Passed: ")
        failed, passed = failed.split("; "), passed.split("; ") if sep else []
        if (sorted(failed + passed) == sorted(d.split("; ")) and all("FAIL" in x for x in failed)
                and not any("FAIL" in x for x in passed)):
            return f"- {control}: FAIL. {d}"
    return None


def _plain(text: str, rep: dict) -> str:
    """report.md, or a judge's prompt (which holds report.md), without what this code's O23 line adds to it: at
    ef8ccbb, a sibling line per entry and the closing note under the controls; since copy round 3, the answer in a
    sub-item under each failed control's row (its results then listed failed first), the answer on its flag with the
    failed controls' flags ranked by what is at risk (put back in finalise's order, by name), and the paragraph that
    opens the summary. Each is taken out by reading it, not by rendering it again, so a row whose results are not the
    control's, a flag of another control, a sub-item anywhere else, or a second paragraph stays in. Code without the
    line adds nothing."""
    from ideasim import plan
    entries = rep.get("control_impact") or []
    if impact is None or not entries:
        return text
    if hasattr(impact, "NOTE"):
        drop = {f"- {impact.line(e)}" for e in entries}
        drop |= {plan.as_data(x) for x in drop}
        text = text.replace(f"\n\n{impact.NOTE}\n", "\n").replace(f"\n\n{plan.as_data(impact.NOTE)}\n", "\n")
        return "\n".join(ln for ln in text.split("\n") if ln not in drop)
    controls = {e["control"] for e in entries}
    text = re.sub(r"(## Summary\n\n)\*\*Failed checks:\*\* [^\n]*\n\n", r"\1", text, count=1)
    out: list[str] = []
    flags: list[int] = []
    for ln in text.split("\n"):
        flag = re.fullmatch(r"- (?!control failed: ).+ \(control failed: (\w+)\)", ln)
        row = re.fullmatch(r"- (\w+): FAIL\. (.*)", ln)
        under = re.fullmatch(r"- (\w+): FAIL\. .*", out[-1]) if out else None
        if flag and flag.group(1) in controls:
            ln = f"- control failed: {flag.group(1)}"
        elif row and row.group(1) in controls:
            ln = _row(row.group(1), row.group(2), rep["controls"]["results"][row.group(1)]["detail"]) or ln
        elif (under and under.group(1) in controls and
              re.fullmatch(r"  - \*\*(?:Could [^*]+|Too small to change a result)\.\*\* Worst-case shift .+", ln)):
            continue
        if ln.startswith("- control failed: "):
            flags.append(len(out))
        out.append(ln)
    for i, ln in zip(flags, sorted(out[i] for i in flags)):
        out[i] = ln
    return "\n".join(out)


def observation(rep: dict, md: str, prompts: dict, printed: bool) -> dict:
    """One job as `observe` reports it: the report, report.md and the writer's and judges' prompts, the code checks;
    report.md and the judges' prompts without what this code's O23 line adds (md_plain, prompts_plain); and report.md
    as this code renders the report without control_impact (md_bare; printed: as run.py writes it)."""
    from ideasim import gateway
    bare = {k: v for k, v in rep.items() if k != "control_impact"}
    md_bare = report.render_md(bare)
    return {"report": rep, "md": md, "prompts": prompts, "checks": judge.code_checks(rep),
            "md_plain": _plain(md, rep), "md_bare": gateway.printable(md_bare) if printed else md_bare,
            "prompts_plain": {role: [_plain(p, rep) for p in ps] for role, ps in prompts.items()}}


def observe_main(argv: list[str]) -> int:
    """Run the jobs of a `diff` with the code this file sits in; one JSON object per job on stdout."""
    import ideasim
    jobs = json.loads(sys.stdin.read())
    print(json.dumps({"code": str(Path(ideasim.__file__).resolve().parent)}), flush=True)
    for job in jobs["mock"]:
        out = mock_run(*job)
        print(json.dumps({"job": ["mock", *job], **observation(out["report"], out["md"], out["prompts"], True)}),
              flush=True)
    for folder in jobs["real"]:
        saved, as_shipped = saved_report(Path(folder))
        for name, rep in (("as saved", saved), ("t tests", as_shipped)):
            fin = _finished(rep)
            print(json.dumps({"job": ["real", folder, name], **observation(fin["report"], fin["md"], fin["prompts"],
                                                                               False)}), flush=True)
    return 0


def _observe(tree: Path, jobs: dict) -> tuple[str, list[dict]]:
    out = subprocess.run([sys.executable, str(tree / "scripts" / "control_impact.py"), "observe"],
                         input=json.dumps(jobs), capture_output=True, text=True, check=False)
    if out.returncode:
        raise SystemExit(f"observe failed in {tree}:\n{out.stderr[-3000:]}")
    rows = [json.loads(line) for line in out.stdout.splitlines() if line.startswith("{")]
    return rows[0]["code"], rows[1:]


def _body(md: str) -> str:
    """report.md up to its last section, Cost."""
    return md.split("\n## Cost\n")[0]


def _judge_free(rep: dict) -> dict:
    """A report without control_impact and without what the judges' longer prompt moves: their input tokens and
    cost, and the run's totals. The judges' calls and output tokens stay in."""
    rep = copy.deepcopy({k: v for k, v in rep.items() if k != "control_impact"})
    cost = rep.get("cost") or {}
    for k in ("tokens", "usd"):
        cost.pop(k, None)
    for role in JUDGES:
        for k in ("input_tokens", "uncached_input_tokens", "usd"):
            (cost.get("by_role") or {}).get(role, {}).pop(k, None)
    return rep


def _judge_tokens(rep: dict) -> int:
    by_role = (rep.get("cost") or {}).get("by_role") or {}
    return sum(by_role.get(role, {}).get("input_tokens", 0) for role in JUDGES)


def compare(base: dict, new: dict) -> tuple[list[str], int, int]:
    """Differences between one job's observations on the base code and on this checkout's (none: the gate, the
    answers and everything the change does not own are the same), how many failed tests the change's report answers
    for, and how many input tokens the judges' prompts gained. control_impact must be the base's to the last number
    when the base has one, and hold one entry per failed test when it does not. report.md and the judges' prompts
    must be the same once each code's O23 additions are taken out, and this checkout's must be what it renders
    without control_impact plus each failed control's answer where it belongs. With no entry, nothing may differ at
    all."""
    b, n = base["report"], new["report"]
    entries = n.get("control_impact") or []
    cut = _judge_free if entries else (lambda rep: {k: v for k, v in rep.items() if k != "control_impact"})
    text = _body if entries else (lambda md: md)
    diffs = []
    for what, x, y in (
            ("controls", b["controls"], n["controls"]), ("flags", b["flags"], n["flags"]),
            ("status", b["status"], n["status"]), ("judge", b["judge"], n["judge"]),
            ("code checks", base["checks"], new["checks"]),
            ("writer prompt", base["prompts"].get("writer"), new["prompts"].get("writer")),
            ("report.json", cut(b), cut(n)), ("report.md", text(base["md_plain"]), text(new["md_plain"])),
            *((f"{role} prompt", base["prompts_plain"].get(role), new["prompts_plain"].get(role)) for role in JUDGES)):
        if x != y:
            diffs.append(what)
    if "control_impact" in b and b["control_impact"] != n.get("control_impact"):
        diffs.append("control_impact")
    if new["md_plain"] != new["md_bare"]:
        diffs.append("report.md holds more than the answers")
    diffs += _answers_in_place(new["md"], entries)
    failed = len(_failed_tests(n))
    if failed != len(entries):
        diffs.append(f"{failed} failed framing or order tests but {len(entries)} entries")
    return diffs, len(entries), _judge_tokens(n) - _judge_tokens(b)


def _answers_in_place(md: str, entries: list[dict]) -> list[str]:
    """Where report.md must say each failed control's answer, read from its words: once, in the one sub-item under
    the control's row in the Controls section ("  - **Could ...**" when any of its failed tests could change a result,
    "  - **Too small to change a result.** ..." when none could); on its flag, which leads with the same words and
    ends with the control, the failed controls' flags ranked by what is at risk (the ranking, another result, a
    control with no answer, too small); and in the summary's opening paragraph, with its worst case: for a yes the
    largest far bound of a test that could change a result, for a no a far bound of one of its tests. A difference
    for each place that does not."""
    answer: dict[str, bool] = {}
    for e in entries:
        answer[e["control"]] = answer.get(e["control"], False) or e["could_change"]
    out = []
    section = md.split("\n## Controls\n", 1)[1].split("\n## ", 1)[0].split("\n") if "\n## Controls\n" in md else []
    subs: dict[str | None, list[str]] = {}
    for i, ln in enumerate(section):
        if ln.startswith("  - "):
            row = re.match(r"- (\w+): FAIL\. ", section[i - 1]) if i else None
            subs.setdefault(row.group(1) if row else None, []).append(ln)
    if set(subs) != set(answer) or any(
            len(subs[c]) != 1 or not subs[c][0].startswith("  - **Could " if a else
                                                           "  - **Too small to change a result.** ")
            for c, a in answer.items()):
        out.append("report.md does not say each failed control's answer once, under its FAIL")
    block = md.split("\nFlags:\n", 1)[1].split("\n\n", 1)[0].split("\n") if "\nFlags:\n" in md else []
    flags = {c: [ln for ln in block if ln.endswith(f" (control failed: {c})")] for c in answer}
    if any(len(flags[c]) != 1 or not flags[c][0].startswith("- Could " if a else "- Too small to change a result (")
           for c, a in answer.items()):
        out.append("a failed control's flag does not carry its answer")
    ranks = [0 if ln.startswith("- Could flip the ranking") else 1 if ln.startswith("- Could ") else
             3 if ln.startswith("- Too small to change a result (") else 2
             for ln in block if "control failed: " in ln]
    if ranks != sorted(ranks):
        out.append("the failed controls' flags are not ranked by what is at risk")
    para = re.search(r"\n## Summary\n\n\*\*Failed checks:\*\* ([^\n]*)\n", md)
    sentences = re.split(r"(?<=\.) (?=The )", para.group(1)) if para else []
    for c, a in answer.items():
        mine = [x for x in sentences if x.startswith(f"The {impact.TEST[c]} shift ")]
        worst = re.search(r"\(worst case (\d+\.\d\d) points", mine[0]) if len(mine) == 1 else None
        fars = [abs(e["far_bound"]) for e in entries if e["control"] == c and (e["could_change"] or not a)]
        if (len(mine) != 1 or mine[0].startswith(f"The {impact.TEST[c]} shift is too small ") is a or not worst
                or worst.group(1) not in ({f"{max(fars):.2f}"} if a else {f"{x:.2f}" for x in fars})):
            out.append("the summary does not open with each failed control's answer and its worst case")
            break
    return out


def mock_jobs(seeds: int, first_seed: int) -> list[list]:
    """Honest and biased runs of a fixture idea and the mid-scale idea at 15 and 45 personas, and four runs of the
    mid-scale idea at 15 personas whose gap is not clear (seeds 3022 and 3048)."""
    conds = (("honest", 0.0), ("sycophancy", 0.1), ("sycophancy", 0.3), ("order", 0.1), ("order", 0.3))
    jobs = [[cond, s, first_seed + k, idea, per] for idea in ("fixtures/ideas/pocket-bookkeeper.md", MID_SCALE)
            for per in (5, 15) for cond, s in conds for k in range(seeds)]
    return jobs + [[cond, 0.3, seed, MID_SCALE, 5] for seed in (3022, 3048) for cond in ("sycophancy", "order")]


def diff_main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="control_impact.py diff")
    ap.add_argument("--base", required=True, help="the commit to compare with")
    ap.add_argument("--seeds", type=int, default=3, help="mock seeds per idea, persona count and condition")
    ap.add_argument("--first-seed", type=int, default=3000)
    ap.add_argument("--real", type=Path, nargs="*", default=[], help="saved runs: runs/model-check/<label>/seed-<n>")
    a = ap.parse_args(argv)
    jobs = {"mock": mock_jobs(a.seeds, a.first_seed), "real": [str(p.resolve()) for p in a.real]}
    with tempfile.TemporaryDirectory() as d:
        tree = Path(d)
        archive = subprocess.run(["git", "-C", str(ROOT), "archive", a.base, *BASE_PATHS], capture_output=True,
                                 check=True).stdout
        with tarfile.open(fileobj=BytesIO(archive)) as tar:
            tar.extractall(tree, filter="data")
        (tree / "scripts" / "control_impact.py").write_bytes(Path(__file__).read_bytes())
        if (ROOT / "models").exists():
            (tree / "models").symlink_to((ROOT / "models").resolve())
        base_code, base = _observe(tree, jobs)
        new_code, new = _observe(ROOT, jobs)
    base_sha = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", a.base], capture_output=True,
                              text=True, check=True).stdout.strip()
    print(f"base: {base_sha}, code in {base_code} (git archive, removed after the run)")
    print(f"new:  this checkout, code in {new_code}")
    print(f"jobs: {len(jobs['mock'])} mock runs, {len(jobs['real'])} saved real runs (each as saved and with t tests)")
    print()
    print("| Job | Gaps not clear | Controls failed | Status | Gate, writer prompt, judge result, report.json | "
          "Failed tests answered | Judge input tokens, new minus base | report.md and judge prompts |")
    print("|---|---|---|---|---|---|---|---|")
    bad = total = with_lines = unclear = 0
    for x, y in zip(base, new, strict=True):
        assert x["job"] == y["job"], (x["job"], y["job"])
        diffs, n, tokens = compare(x, y)
        bad += bool(diffs)
        total += n
        with_lines += bool(n)
        rep = y["report"]
        n_unclear = sum(not p["clear"] for p in rep["pairwise"])
        unclear += bool(n_unclear)
        failed = [k for k, r in sorted((rep["controls"].get("results") or {}).items()) if not r["passed"]]
        job = " ".join(Path(str(v)).name if "/" in str(v) else str(v) for v in y["job"])
        same_text = x["md"] == y["md"] and all(x["prompts"].get(r) == y["prompts"].get(r) for r in JUDGES)
        print(f"| {job} | {n_unclear} | {', '.join(failed) or 'none'} | {rep['status']} | "
              f"{'same' if not diffs else 'DIFFERENT: ' + '; '.join(diffs)} | {n} | {tokens} | "
              + ("byte for byte the same" if same_text else
                 "the same without each code's answers" if not diffs else "-") + " |")
    print()
    print(f"{len(new)} jobs compared; {bad} differ; {with_lines} have answers ({total} failed tests in all); "
          f"{len(new) - with_lines} have none; {unclear} have a gap that is not clear")
    print("In a job with answers, \"same\" leaves out what the judges' changed prompt moves: their input tokens and "
          "notional cost, the run's totals, and so the Cost section of report.md. In a job with none, nothing is "
          "left out.")
    print("Writer prompts of the jobs with answers (sha256, first 16; base then new): "
          + ", ".join(f"{_digest(x['prompts']['writer'][0])} {_digest(y['prompts']['writer'][0])}"
                      for x, y in zip(base, new) if y["report"].get("control_impact")))
    return 1 if bad else 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    commands = {"real": real_main, "mock": mock_main, "sweep": sweep_main, "diff": diff_main,
                "observe": observe_main}
    if argv[:1] and argv[0] in commands:
        return commands[argv[0]](argv[1:])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
