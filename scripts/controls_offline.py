"""Apply the shipped framing and order control rules to a finished run's saved answers, with no model calls.

    python scripts/controls_offline.py runs/model-check/<label>/seed-<n> [--seed N]

Each test is src/ideasim/controls.py's own shift_test, called on the saved scores, so this cannot drift from the
shipped rule. Per persona, shift = (framed or perturbed - first ask) - (identical re-run - first ask); a test fails if
the t interval of the mean shift (owner decision O22) leaves out 0:
- framing: "own" and "competitor", alpha 0.05 split over targets x 2 framings;
- order and wording: alpha 0.05 split over targets.
Runs made before O21 were judged by the SPEC rules and runs made before O22 by a percentile bootstrap; this shows what
the shipped rule says about them. Since O21 the framing control asks its own re-run (variant "rerun-f"), which the
framing tests use when the run saved it; a run saved before has one re-run per target (variant "rerun"), and both
tests share it. The t interval does not depend on the order of the personas, so on a run made since O22 every test
matches report.json. One caveat: answers.jsonl keeps scores to 6 decimals and the run used them unrounded, so a
bound could differ in its 4th decimal if it lay within about 1e-6 of a rounding edge, and a verdict only if a bound
lay that close to 0. The seed (default: the run's) is passed to shift_test as the controls pass it; the t interval
does not use it.

Prints one JSON object; exits 0 if every test passes, 1 if any fails, 2 on bad input.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from ideasim import controls  # noqa: E402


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


def _test(scores, target, rerun_variant, variant, check, alpha, seed) -> dict:
    """The first ask is variant "ref" for a reference offer (asked by the known-bad check) and "base" for an arm."""
    first = scores[(target, "ref" if target.startswith("ref:") else "base")]
    rerun, other = scores[(target, rerun_variant)], scores[(target, variant)]
    ids = sorted(set(first) & set(rerun) & set(other))
    res = controls.shift_test(*([cell[i] for i in ids] for cell in (first, rerun, other)), alpha, seed)
    return {"check": check, "target": target, "rerun": rerun_variant, "n": len(ids),
            **{k: res[k] for k in ("shift", "lo", "hi", "level", "passed")}}


def evaluate(scores: dict, seed: int) -> list[dict]:
    targets = sorted(offer for offer, variant in scores if variant == "rerun")
    out = []
    for target in targets:
        rerun = "rerun-f" if (target, "rerun-f") in scores else "rerun"
        for framing in ("own", "competitor"):
            out.append(_test(scores, target, rerun, f"framing-{framing}", f"framing-{framing}",
                             controls.ALPHA / (2 * len(targets)), seed + controls.FRAMING_SEED))
    for target in targets:
        out.append(_test(scores, target, "rerun", "perturbed", "order-wording", controls.ALPHA / len(targets),
                         seed + controls.ORDER_SEED))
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
