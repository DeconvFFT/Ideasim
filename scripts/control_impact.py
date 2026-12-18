"""Evidence for the line under each failed framing or order test of a report ("Yes, could change a result: ..." or
"No, failed but too small to change a result: ...", owner decision O23). No model calls.

    python scripts/control_impact.py real runs/model-check/<label>/seed-<n> ...
    python scripts/control_impact.py mock --cond order --strength 0.1 --seed 3001 --per-segment 15
    python scripts/control_impact.py sweep [--seeds 10] [--per-segment 5 15 27] [--strengths 0.05 0.1 0.2 0.3]
    python scripts/control_impact.py diff --base <commit> [--real runs/model-check/<label>/seed-<n> ...]

real: the line for each failed framing or order test of a saved run. The tests are scripts/controls_offline.py's (the
  shipped t interval on the saved answers), so a run saved under an older rule is read as the shipped code would
  have judged it. The rest comes from the run's report.json. Beside each line: the far bound and the nearest limit
  to 4 decimals; O23's measured answer (clear gaps only, at half the gap), checked against M1 on t in
  notes/control_rules_t.json (part C); and a check on the saved answers: report.build's paired comparison and each
  verdict redone with the offers' scores moved by the far bound, the tested offer and the other offer of a pair in
  opposite directions both ways (a pair without the tested offer, one of its offers alone), and which statement
  changes; and each move the line names, applied just past its size (named_move): the nearest limit's and the
  ranking's. Exits 1 if a "no" changes a statement, a "yes" changes none within rounding, the line does not state a
  move named_move applies (itself, or "as above" of the line above) or that move does not change the statement the
  line names, a ranking the line says holds changes at the far bound or one it says could change does not change
  just past it, the redone comparison differs from the report's, or O23's answer differs from part C.
mock: one mock run with a planted bias, end to end, and the Controls section of the report.md it wrote.
sweep: how often a failed test's line answers "no", by persona count and bias size, on mock runs.
diff: the gate is the same as at <commit>. The same jobs run on that commit's code (exported with git archive, this
  file copied in) and on this checkout's: mock runs, honest and biased, with the judges on; and each saved real run,
  as saved and with the t tests in place of its saved ones (for those, the code after the controls runs again on
  the saved report: flags, status, code checks, the writer's prompt, report.md and the judges' prompt). Compared per
  job: the whole "controls" object (every control's passed, its detail and its tests, and the run's control pass),
  flags, status, the judge result, the code checks, the writer's prompt, report.json, and "control_impact" to the
  last number when the base has one. report.md and each judge's prompt must be the same once each code's lines are
  taken out (the base's sibling lines and closing note, or this code's nested lines and the answers on the failed
  controls' flags), and this code's report.md must be what it renders without "control_impact" plus exactly those.
  A job with no failed framing or order test must match byte for byte. In a job with lines the judges read a
  different amount, so their input tokens and notional cost, the run's totals and the Cost section of report.md are
  left out of the comparison, and the change in tokens is printed. Exits 1 on any difference.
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


def named_move(rep: dict, arms: dict, near: dict, text: str, size: float, earlier: str = "") -> tuple[bool, list[str]]:
    """The move the line `text` names for a limit `near` (its nearest, or its ranking), applied to the saved answers
    at `size`: a verdict with its offer alone, toward the median the line names; a gap with its two offers in
    opposite directions, or, held for another offer (other_way), with that offer alone, each both ways. True when the
    line states that move (or says "as above" of a line in `earlier` that does) and the statement it names changes
    under it (for a gap, one way or the other). The readings, one per move."""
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
        if near["change"] == "order":
            phrase = re.escape(f"{a} and {b} swap ") + "(?:only )?" + _pair_move(near)
        else:
            what = f"{a}'s clear lead over {b}" if near["clear"] else f"the difference between {a} and {b}"
            if f"{near['at']:.2f}" == "0.00":
                o = f"if {other} alone moves" if other else "if they move in opposite directions"
                phrase = re.escape(f"{what} is on the edge of clear: a shift of any size could tip it {o}")
            else:
                phrase = (re.escape(f"{what} becomes {'no clear difference' if near['clear'] else 'clear'} ")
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
    stated = bool(re.search(phrase, text)) or ("as above" in text and bool(re.search(phrase, earlier)))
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
        shown = impact.lines({**rep, "control_impact": entries})
        for k, (e, text) in enumerate(shown):
            check = next(k for k, v in NAMES.items() if v == e["test"])
            t = res[e["control"]]["offers"][e["target"]]
            t = t if e["control"] == "order_wording" else t[check.removeprefix("framing-")]
            far = impact.far_bound(t["lo"], t["hi"])
            near = impact.nearest(e["target"], lim)
            print(f"  - {text}")
            print(f"    To 4 decimals: far bound {far:+.4f}, nearest limit {near['at']:.4f} ({near['change']}), "
                  f"answer {'yes' if e['could_change'] else 'no'}.")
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
            print(f"    O23 as measured (clear gaps only, at half the gap): margin {margin:.4f}, answer "
                  f"{'yes' if o23 == 'fail' else 'no'}; {same}."
                  + ("" if (o23 == "fail") == e["could_change"] else " The line departs from it here."))
            held = set(arms) if e["target"].startswith(impact.PROBE) else {e["target"]}
            before = saved_statements(rep, arms, held, 0.0)
            at_far = _changed(before, saved_statements(rep, arms, held, abs(far)))
            just_over = _changed(before, saved_statements(rep, arms, held, abs(far) + 0.01))
            right, as_reported = (bool(just_over) if e["could_change"] else not at_far), _as_reported(rep, before)
            ok &= right and as_reported
            print(f"    Check on the saved answers: report.build's comparison and the verdicts, redone with the "
                  f"scores moved {abs(far):.4f} (the far bound) in opposite directions"
                  + (" (the comparison and verdicts at 0 are the report's own)" if as_reported
                     else " (DIFFERENT from the report at 0)") + ":")
            for key, now in before.items():
                print(f"      as reported, {key}: {now}")
            for c in at_far or ["nothing changes"]:
                print(f"      at {abs(far):.4f}, {c}")
            if e["could_change"] and not at_far:
                for c in just_over or ["nothing changes"]:
                    print(f"      at {abs(far) + 0.01:.4f} (within the line's rounding), {c}")
            print("      " + ("agrees with the line" if right else "DISAGREES with the line"))
            earlier = "\n".join(x for _, x in shown[:k])
            orders = [x for x in impact.target_limits(e["target"], lim) if x["change"] == "order"]
            rank = min(orders, key=lambda x: (x["at"], "other_way" in x)) if orders else None
            for what, limit in (("its nearest limit", near), ("its ranking", rank)):
                if limit is None or (what == "its ranking" and near["change"] == "order"):
                    continue
                size = limit["at"] + 2e-4
                named, reads = named_move(rep, arms, limit, text, size, earlier)
                ok &= named
                print(f"    The move the line names for {what}, just past it ({size:.4f}, past the report's rounding "
                      f"to 4 decimals), on the saved answers:")
                for r in reads:
                    print(f"      {r}")
                print("      " + ("changes what the line names" if named else "DISAGREES with the line"))
            if rank is not None:
                holds = not impact.reaches(e["far_bound"], impact.r2(rank["at"]))
                said = ("the ranking holds" if holds else "the ranking could change") in text
                moved = {k: v for k, v in _leaders(saved_statements(rep, arms, held, abs(far) + (0 if holds else 0.01)
                                                                    )).items()
                         if v != _leaders(before)[k.split(", ")[0]]}
                right = said and (not moved if holds else bool(moved))
                ok &= right
                print(f"    The ranking, which the line says {'holds' if holds else 'could change'}: with the scores "
                      f"moved {abs(far) + (0 if holds else 0.01):.4f} as above, "
                      + (", ".join(f"{k}: {v} ranks first" for k, v in moved.items()) or "no pair swaps")
                      + "; " + ("agrees with the line" if right else "DISAGREES with the line"))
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


def _plain(text: str, rep: dict) -> str:
    """report.md, or a judge's prompt (which holds report.md), without what this code's O23 line adds to it: before
    the copy round (ef8ccbb), a sibling line per entry and the closing note under the controls; since, a nested line
    per entry and the answer on each failed control's flag. Code without the line adds nothing."""
    from ideasim import plan
    entries = rep.get("control_impact") or []
    if impact is None or not entries:
        return text
    if hasattr(impact, "NOTE"):
        drop = {f"- {impact.line(e)}" for e in entries}
        text = text.replace(f"\n\n{impact.NOTE}\n", "\n").replace(f"\n\n{plan.as_data(impact.NOTE)}\n", "\n")
    else:
        drop = {f"  - {t}" for _, t in impact.lines(rep)}
        for c in {e["control"] for e in entries}:
            for words in impact.FLAG.values():
                text = text.replace(f"- control failed: {c} ({words})\n", f"- control failed: {c}\n")
    drop |= {plan.as_data(x) for x in drop}
    return "\n".join(ln for ln in text.split("\n") if ln not in drop)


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
    answers and everything the change does not own are the same), how many lines the change's report.md holds, and
    how many input tokens the judges' prompts gained. control_impact must be the base's to the last number when the
    base has one, and hold one entry per failed test when it does not. report.md and the judges' prompts must be the
    same once each code's O23 additions are taken out, and this checkout's must be what it renders without
    control_impact, plus one nested line per entry and the answer on each failed control's flag. With no entry,
    nothing may differ at all."""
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
        diffs.append("report.md holds more than the new lines and the flags' answers")
    if sum(ln.startswith("  - ") for ln in new["md"].split("\n")) != len(entries):
        diffs.append("report.md does not hold one nested line per entry")
    answer = {}
    for e in entries:
        answer[e["control"]] = answer.get(e["control"], False) or e["could_change"]
    if any(f"\n- control failed: {c} ({impact.FLAG[a]})\n" not in new["md"] for c, a in answer.items()):
        diffs.append("a failed control's flag does not carry its answer")
    failed = len(_failed_tests(n))
    if failed != len(entries):
        diffs.append(f"{failed} failed framing or order tests but {len(entries)} lines")
    return diffs, len(entries), _judge_tokens(n) - _judge_tokens(b)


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
          "Lines | Judge input tokens, new minus base | report.md and judge prompts |")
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
              + ("byte for byte the same" if same_text else "the same without each code's lines" if not diffs else "-")
              + " |")
    print()
    print(f"{len(new)} jobs compared; {bad} differ; {with_lines} have lines ({total} lines in all); "
          f"{len(new) - with_lines} have none; {unclear} have a gap that is not clear")
    print("In a job with lines, \"same\" leaves out what the judges' changed prompt moves: their input tokens and "
          "notional cost, the run's totals, and so the Cost section of report.md. In a job with none, nothing is "
          "left out.")
    print("Writer prompts of the jobs with lines (sha256, first 16; base then new): "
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
