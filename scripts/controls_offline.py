"""Apply the shipped framing and order control rules (owner decision O21) to a finished run's saved answers, with no
model calls.

    python scripts/controls_offline.py runs/model-check/<label>/seed-<n> [--seed N]

Runs made before O21 were judged by the SPEC rules; this shows what the shipped rules say about them. Runs made since
hold the same tests in report.json. Both are paired bootstraps over the same personas, against an identical re-run:
- framing: mean(framed - rerun) for "own" and "competitor", alpha 0.05 split over targets x 2 framings;
- order and wording: mean(perturbed - rerun), alpha 0.05 split over targets.
A test fails if its interval excludes 0. The draws are those of src/ideasim/controls.py (seed + 211 for framing,
seed + 307 for order, B = 2000). Since O21 the framing control asks its own re-run (variant "rerun-f"), which the
framing tests use when the run saved it; a run saved before has one re-run per target (variant "rerun"), and both
tests share it. Personas are taken in id order, so the intervals can differ from report.json in the last digits.

Prints one JSON object; exits 0 if every test passes, 1 if any fails, 2 on bad input.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

B = 2000
FRAMING_OFFSET, ORDER_OFFSET = 211, 307


def _run_folder(path: Path) -> Path:
    runs = sorted(path.glob("run-*/answers.jsonl"))
    if len(runs) != 1:
        raise ValueError(f"expected one run-*/answers.jsonl under {path}, found {len(runs)}")
    return runs[0].parent


def load_scores(path: Path) -> dict:
    """(offer, variant) -> {persona: score}, from the scored answers only."""
    scores: dict = defaultdict(dict)
    for line in (_run_folder(Path(path)) / "answers.jsonl").open():
        row = json.loads(line)
        if row["score"] is None:
            continue
        cell = scores[(row["offer"], row["variant"])]
        if row["persona"] in cell:
            raise ValueError(f"more than one scored answer for {row['persona']} on {row['offer']} {row['variant']}")
        cell[row["persona"]] = float(row["score"])
    return dict(scores)


def paired_interval(diff: np.ndarray, alpha: float, rng_seed: int) -> tuple[float, float]:
    rng = np.random.default_rng(rng_seed)
    m = diff[rng.integers(0, len(diff), (B, len(diff)))].mean(1)
    return float(np.quantile(m, alpha / 2)), float(np.quantile(m, 1 - alpha / 2))


def _test(scores, target, rerun_variant, variant, check, alpha, rng_seed) -> dict:
    rerun, other = scores[(target, rerun_variant)], scores[(target, variant)]
    ids = sorted(set(rerun) & set(other))
    diff = np.array([other[i] - rerun[i] for i in ids])
    lo, hi = paired_interval(diff, alpha, rng_seed)
    return {"check": check, "target": target, "rerun": rerun_variant, "n": len(ids),
            "shift": round(float(diff.mean()), 4), "lo": round(lo, 4), "hi": round(hi, 4), "level": 1 - alpha,
            "passed": bool(lo <= 0 <= hi)}


def evaluate(scores: dict, seed: int) -> list[dict]:
    targets = sorted(offer for offer, variant in scores if variant == "rerun")
    out = []
    for target in targets:
        rerun = "rerun-f" if (target, "rerun-f") in scores else "rerun"
        for framing in ("own", "competitor"):
            out.append(_test(scores, target, rerun, f"framing-{framing}", f"framing-{framing}",
                             0.05 / (2 * len(targets)), seed + FRAMING_OFFSET))
    for target in targets:
        out.append(_test(scores, target, "rerun", "perturbed", "order-wording", 0.05 / len(targets),
                         seed + ORDER_OFFSET))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("seed_folder", type=Path, help="runs/model-check/<label>/seed-<n>")
    ap.add_argument("--seed", type=int, help="the run's seed (default: the seed in its report.json)")
    a = ap.parse_args(argv)
    try:
        seed = a.seed
        if seed is None:
            seed = int(json.loads((_run_folder(a.seed_folder) / "report.json").read_text())["seed"])
        tests = evaluate(load_scores(a.seed_folder), seed)
    except (OSError, ValueError, KeyError) as e:
        print(f"controls_offline: {e}", file=sys.stderr)
        return 2
    passed = all(t["passed"] for t in tests)
    print(json.dumps({"seed": seed, "passed": passed, "tests": tests}, indent=1))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
