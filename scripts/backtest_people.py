"""Which kinds of people a backtest's swarm asked: for one column of the panel, how many items had someone of each kind.

The owner's Rust panel holds developers and the people who manage them, but the planner chooses whom to ask, so an item
can be scored with no manager in it. Look at this after the first few paid items. It also reads an evaluation that
stopped at its cap, which has no predictions.jsonl yet.

    .venv/bin/python scripts/backtest_people.py runs/backtest/<evaluation> work_role [--predictor hybrid]"""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path


def people(out: Path, column: str, predictor: str = "hybrid") -> dict[str, dict]:
    """Per split: how many items were planned, and for each value in the panel how many of them asked someone who has
    it, and how many people that was. An evaluation that stopped early is one group, "so far"."""
    (panel,) = (out / "panel").glob("*.csv")
    with panel.open(newline="") as f:
        values = sorted({row[column] for row in csv.DictReader(f)})
    done = out / "predictions.jsonl"
    rows = [json.loads(line) for line in done.read_text().splitlines()] if done.exists() else []
    split = {r["run_id"]: r["split"] for r in rows if r["predictor"] == predictor}
    found: dict[str, dict] = {}
    for run in sorted((out / "runs" / predictor).glob("*/personas.jsonl")):
        name = split.get(run.parent.name, "not scored" if rows else "so far")
        kinds = Counter(json.loads(line)["traits"][column] for line in run.read_text().splitlines())
        s = found.setdefault(name, {"items": 0, "with": dict.fromkeys(values, 0), "people": dict.fromkeys(values, 0)})
        s["items"] += 1
        for value, n in kinds.items():
            s["with"][value] += 1
            s["people"][value] += n
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("column")
    ap.add_argument("--predictor", default="hybrid")
    a = ap.parse_args(argv)
    for name, s in people(a.out, a.column, a.predictor).items():
        print(f"{name}: {s['items']} items")
        for value, n in s["with"].items():
            print(f"  {value}: asked in {n} of {s['items']} items, {s['people'][value]} people in all")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
