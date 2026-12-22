"""Measure the planner alone on two inputs, a few seeds each (owner decision O20, notes/model-check.md).

Pre-declared pass rule: the old fixture (pocket-bookkeeper on demo_population, which a careful planner rightly calls
unfair) gives at least one blocker on every seed, and the model check's task (solo-bookkeeping on its own population)
gives no blocker on any seed. Caveats are allowed on both. Prints one JSON object; exits 0 only if the rule holds.

    .venv/bin/python scripts/planner_probe.py runs/model-check/o20 --spend-ok [--backend record:<file>] [--seeds 0 1 2]

The default backend calls the real model on the owner's subscription, so it needs --spend-ok. It records every call to
OUT/planner.rec.jsonl, so a second run replays for free."""
import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ideasim import cli, gateway as g, idea as idea_mod, plan as plan_mod

ROOT = Path(__file__).resolve().parent.parent
TASKS = {
    "old": (ROOT / "fixtures/ideas/pocket-bookkeeper.md", ROOT / "fixtures/grounding/demo_population.csv"),
    "new": (ROOT / "fixtures/ideas/solo-bookkeeping.md", ROOT / "fixtures/grounding/solo_bookkeeping_population.csv"),
}


def probe(gw: g.Gateway, task: str, seed: int) -> dict:
    idea_path, table_path = TASKS[task]
    idea, table = idea_mod.load(idea_path), plan_mod.Grounding.load(table_path)
    raw = gw.call("planner", plan_mod.planner_prompt(idea, table, ""), system=plan_mod.PLANNER_SYSTEM,
                  run_id=f"planner-probe-{task}-{seed}", strict=True, seed=seed)
    plan = plan_mod.validate(plan_mod.extract_json(raw), idea, table)
    return {"task": task, "seed": seed, "blockers": plan["blockers"], "caveats": plan["caveats"]}


def verdict(rows: list[dict]) -> dict:
    old_ok = all(r["blockers"] for r in rows if r["task"] == "old")
    new_ok = not any(r["blockers"] for r in rows if r["task"] == "new")
    return {"old_all_blocked": old_ok, "new_none_blocked": new_ok, "passed": old_ok and new_ok}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("--backend", help="default: record:OUT/planner.rec.jsonl")
    ap.add_argument("--spend-ok", action="store_true", help="allow a backend that uses your Claude subscription")
    ap.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    ap.add_argument("--budget-usd", type=float, default=1.0)
    a = ap.parse_args(argv)
    spec = a.backend or f"record:{a.out / 'planner.rec.jsonl'}"
    try:
        with cli.recording_held(spec, a.spend_ok):
            return measure(a, cli.make_backend(spec, a.spend_ok))
    except cli.SpendRefused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    except g.RecordingError as e:
        print(f"stopped: {e}", file=sys.stderr)
        return 5


def measure(a: argparse.Namespace, backend) -> int:
    a.out.mkdir(parents=True, exist_ok=True)
    gw = g.Gateway(backend=backend, budget=g.Budget(usd=a.budget_usd), log_path=a.out / "planner.cost.jsonl")
    jobs = [(t, s) for t in TASKS for s in a.seeds]
    with ThreadPoolExecutor(len(jobs)) as ex:
        rows = list(ex.map(lambda job: probe(gw, *job), jobs))
    res = {"usd": round(gw.spent_usd, 4), "tokens": gw.spent_tokens, **verdict(rows), "rows": rows}
    (a.out / "planner_probe.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
