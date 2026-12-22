"""Model check: one fixed task on Idea Sim's hardest path, run before any change of model or effort.

The task is a full `ideasim run` of fixtures/ideas/solo-bookkeeping.md on its own grounding table
(fixtures/grounding/solo_bookkeeping_population.csv) with controls on. That path covers the planner's tree, every
persona worker, the scorer, all four controls, both judge lenses and the writer. The task's answer is known by
construction: the $12-a-month self-serve arm must beat the $400-a-month 12-month-contract arm. Its inputs are written
so that a careful planner has no blocker to report (one buyer, one market, offers in one layout of plain facts, a
table whose columns pick out the buyer); tests/test_model_check.py holds them to that.

A seed passes when all of these hold:
- the run exits 0 and writes exactly one report.json;
- the report's status is "ok", so it has no flags: every control passed, the scorer is qualified, no role's replies
  were unusable, the judge did not block and the planner named no blocker;
- the report lists no planner blocker (a planner caveat, a limit on reading the result, does not fail a seed; each
  "plan_problems" item of a report from before that split counts as a blocker);
- self-serve ranks first, clearly ahead of done-for-you;
- each model given with --expect is the one the report says ran that role.

`run` runs the seeds and then checks them; `verify` re-checks a finished folder. Both print one JSON summary with the
pass rate, notional cost, tokens and wall time, per seed the share of its cap spent and the planner's blockers and
caveats, and per role (from each seed's cost.jsonl, all seeds pooled) the calls, the unusable replies, the efforts
that ran and the p99 seconds per call. Both exit 0 only when every seed passed. notes/model-check.md says when and how
to use it. The default backend calls the real model on the owner's subscription, so `run` needs --spend-ok for it.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from ideasim import cli  # noqa: E402

IDEA = ROOT / "fixtures" / "ideas" / "solo-bookkeeping.md"
GROUNDING = ROOT / "fixtures" / "grounding" / "solo_bookkeeping_population.csv"
# The one buyer the task's brief names, as the table's columns pick it out.
BUYER = {"work_status": ["self_employed_solo"]}
BUYER_WORDS = ("self-employed people in the United States who work alone",)
WINNER, LOSER = "self-serve", "done-for-you"
RECORD = "model_check.json"
# Import this checkout's ideasim, not whichever copy the environment has installed.
CLI = (f"import sys; sys.path.insert(0, {str(ROOT / 'src')!r}); "
       "from ideasim.cli import main; sys.exit(main(sys.argv[1:]))")


UNUSABLE = ("cut_off", "refused", "empty")


def call_stats(rows: list[dict]) -> dict[str, dict]:
    """Per role, from cost-log rows: calls, and how many a recording answered (`replayed`); unusable replies by kind
    and their share; the efforts that ran; p99 and slowest seconds per call that reached a model (nearest rank, so with
    fewer than 100 calls the p99 is the slowest call; None when no such row has a time); notional USD."""
    out: dict[str, dict] = {}
    for r in rows:
        t = out.setdefault(str(r.get("role")), {"calls": 0, "replayed": 0, **dict.fromkeys(UNUSABLE, 0),
                                                 "efforts": set(), "times": [], "usd": 0.0})
        t["calls"] += 1
        t["replayed"] += bool(r.get("replayed"))
        if r.get("incident") in UNUSABLE:
            t[r["incident"]] += 1
        if r.get("effort") is not None:
            t["efforts"].add(str(r["effort"]))
        if isinstance(r.get("seconds"), (int, float)) and not r.get("replayed"):
            t["times"].append(float(r["seconds"]))
        t["usd"] += r.get("usd") or 0.0
    for t in out.values():
        times = sorted(t.pop("times"))
        t["unusable_share"] = round(sum(t[k] for k in UNUSABLE) / t["calls"], 4)
        t["efforts"] = sorted(t["efforts"])
        t["p99_seconds"] = times[math.ceil(0.99 * len(times)) - 1] if times else None
        t["max_seconds"] = times[-1] if times else None
        t["usd"] = round(t["usd"], 6)
    return dict(sorted(out.items()))


def cost_rows(d: Path) -> list[dict]:
    p = d / "cost.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.is_file() else []


def run_seed(out: Path, seed: int, backend: str, budget_usd: float, spend_ok: bool = False) -> dict:
    d = out / f"seed-{seed}"
    if d.exists():
        raise SystemExit(f"{d} already exists: give a new folder so old results are not mixed in")
    d.mkdir(parents=True)
    cmd = [sys.executable, "-c", CLI, "run", str(IDEA), "--grounding", str(GROUNDING), "--seed", str(seed),
           "--backend", backend, "--budget-usd", str(budget_usd), "--out", str(d), *["--spend-ok"] * spend_ok]
    t0 = time.monotonic()
    with open(d / "run.log", "wb") as log:
        code = subprocess.run(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT).returncode
    rec = {"seed": seed, "exit": code, "seconds": round(time.monotonic() - t0, 1), "budget_usd": budget_usd}
    (d / RECORD).write_text(json.dumps(rec, indent=2) + "\n")
    return rec


def check_seed(d: Path, expect: dict[str, str]) -> dict:
    problems: list[str] = []
    rec = json.loads((d / RECORD).read_text()) if (d / RECORD).is_file() else None
    if rec is None:
        problems.append(f"no {RECORD}: this folder was not written by `model_check.py run`")
    elif rec.get("exit") != 0:
        problems.append(f"the run exited {rec.get('exit')} (see {d.name}/run.log)")
    row = {"seed": d.name, "seconds": (rec or {}).get("seconds"), "budget_usd": (rec or {}).get("budget_usd"),
           "usd": None, "cap_share": None, "tokens": None, "backend": None, "models": {},
           "planner_blockers": [], "planner_caveats": []}
    reports = sorted(d.glob("run-*/report.json"))
    if len(reports) != 1:
        problems.append(f"expected one report.json, found {len(reports)}")
    else:
        r = json.loads(reports[0].read_text())
        row.update(usd=r.get("cost", {}).get("usd"), tokens=r.get("cost", {}).get("tokens"),
                   backend=r.get("backend"), models=r.get("models", {}))
        if row["budget_usd"] and row["usd"] is not None:
            row["cap_share"] = round(row["usd"] / row["budget_usd"], 4)
        if r.get("status") != "ok":
            problems.append(f"status {r.get('status')!r}: " + "; ".join(r.get("flags", [])))
        # O20: a planner caveat is a limit on reading the result and passes; a blocker fails, as does each of a
        # report's "plan_problems" from before the split, which did not say which kind it was.
        row["planner_blockers"] = [*(r.get("plan_blockers") or []), *(r.get("plan_problems") or [])]
        row["planner_caveats"] = list(r.get("plan_caveats") or [])
        problems += [f"the planner named a blocker: {b}" for b in row["planner_blockers"]]
        ranks = {a.get("arm"): a.get("rank") for a in r.get("arms", [])}
        if ranks.get(WINNER) != 1:
            problems.append(f"{WINNER} ranked {ranks.get(WINNER)}, not 1")
        pair = next((p for p in r.get("pairwise", []) if {p.get("a"), p.get("b")} == {WINNER, LOSER}), None)
        ahead = pair is not None and (pair.get("diff", 0) > 0) == (pair.get("a") == WINNER)
        if not (pair and pair.get("clear") and ahead):
            problems.append(f"{WINNER} is not clearly ahead of {LOSER}")
        for role, model in expect.items():
            if row["models"].get(role) != model:
                problems.append(f"{role} ran {row['models'].get(role)!r}, expected {model!r}")
    row["passed"], row["problems"] = not problems, problems
    return row


def verify(out: Path, expect: dict[str, str]) -> dict:
    seeds = [d for d in sorted(out.glob("seed-*")) if d.is_dir()]
    rows = [check_seed(d, expect) for d in seeds]
    problems = [] if rows else [f"no seed-* folders under {out}"]
    if len({json.dumps([r["backend"], r["models"]], sort_keys=True) for r in rows}) > 1:
        problems.append("the seeds did not all run on the same backend and models")
    passed = sum(r["passed"] for r in rows)
    total = lambda k: round(sum(r[k] or 0 for r in rows), 6)  # noqa: E731
    task = f"ideasim run {IDEA.relative_to(ROOT)} --grounding {GROUNDING.relative_to(ROOT)} (controls on)"
    return {"task": task, "seeds": len(rows), "passed": passed,
            "pass_rate": round(passed / len(rows), 3) if rows else 0.0, "usd": total("usd"),
            "tokens": total("tokens"), "seconds": total("seconds"),
            "backend": rows[0]["backend"] if rows else None, "models": rows[0]["models"] if rows else {},
            "per_role": call_stats([x for d in seeds for x in cost_rows(d)]),
            "ok": passed == len(rows) and not problems, "problems": problems, "per_seed": rows}


def _expect(pairs: list[str]) -> dict[str, str]:
    out = {}
    for p in pairs:
        role, sep, model = p.partition("=")
        if not (sep and role and model):
            raise SystemExit(f"--expect takes role=model, got {p!r}")
        out[role] = model
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run the fixed task on each seed into OUT, then verify it")
    r.add_argument("out", type=Path)
    r.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    r.add_argument("--backend", default="claude-cli")
    r.add_argument("--spend-ok", action="store_true", help="allow a backend that uses your Claude subscription")
    r.add_argument("--budget-usd", type=float, default=5.0, help="notional cap per seed (default 5)")
    v = sub.add_parser("verify", help="check a folder written by `run`")
    v.add_argument("out", type=Path)
    for sp in (r, v):
        sp.add_argument("--expect", action="append", default=[], metavar="ROLE=MODEL",
                        help="fail a seed unless the report says this model ran this role (repeatable)")
    args = p.parse_args(argv)
    expect = _expect(args.expect)
    if args.cmd == "run":
        try:
            cli.check_spend(args.backend, args.spend_ok)  # each run would refuse too, but only after its folder exists
        except cli.SpendRefused as e:
            print(f"refused: {e}", file=sys.stderr)
            return 2
        for seed in args.seeds:
            run_seed(args.out, seed, args.backend, args.budget_usd, args.spend_ok)
    summary = verify(args.out, expect)
    print(json.dumps(summary, indent=2))
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
