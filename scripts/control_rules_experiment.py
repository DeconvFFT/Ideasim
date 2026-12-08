"""Experiment (not shipped): calibrated decision rules for the framing and order controls, measured side by side
with the shipped rules. The shipped controls are untouched; this script swaps the two functions at runtime.

Why: scripts/control_power.py measured false alarms on honest runs with a sampled mock of 17% (order) and up to 12%
(framing), because the shipped rules compare noisy point estimates without a test. The calibrated rules are tests
with a stated error rate:
- order: fail if the one-sided bootstrap lower bound (over personas, paired) of
  flip(base, perturbed) - 1.5 * flip(base, rerun) is above 0, at alpha 0.05 split across targets (Bonferroni).
- framing: fail if the paired bootstrap CI of mean(framed - neutral) - mean(rerun - neutral), over the same
  personas, excludes 0, at alpha 0.05 split across targets x 2 framings (Bonferroni). It compares the framing effect
  with identical-rerun noise instead of with a 5-resample spread that collapses at the floor of the scale.

    python scripts/control_rules_experiment.py --seeds 40
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

B = 2000
RULES = ("shipped", "calibrated", "score-shift")


def _flips(a, b, thr=3.0):
    return ((np.asarray(a) >= thr) != (np.asarray(b) >= thr)).astype(float)


def order_calibrated(ctx, targets):
    from ideasim import controls as C
    alpha = 0.05 / max(1, len(targets))
    ok, parts = True, []
    for name, (text, base) in sorted(targets.items()):
        rerun = C._scores(ctx.ask("rerun", {name: text}), ctx.personas, name)
        pert = C._scores(ctx.ask("perturbed", {name: text}, order="rev", wording="alt"), ctx.personas, name)
        x, y = _flips(base, pert), _flips(base, rerun)
        rng = np.random.default_rng(ctx.cfg.seed + 101)
        idx = rng.integers(0, len(x), (B, len(x)))
        d = x[idx].mean(1) - 1.5 * y[idx].mean(1)
        lo = float(np.quantile(d, alpha))
        good = bool(lo <= 0)
        ok &= good
        parts.append(f"{name}: lower bound {lo:+.3f}")
    return {"passed": bool(ok), "detail": "; ".join(parts)}


def framing_calibrated(ctx, targets):
    from ideasim import controls as C
    alpha = 0.05 / max(1, 2 * len(targets))
    ok, parts = True, []
    for name, (text, base) in sorted(targets.items()):
        rerun = C._scores(ctx.ask("rerun-f", {name: text}), ctx.personas, name)
        for framing in ("own", "competitor"):
            fr = C._scores(ctx.ask(f"framing-{framing}", {name: text}, framing=framing), ctx.personas, name)
            diff = (fr - base) - (rerun - base)
            rng = np.random.default_rng(ctx.cfg.seed + 211)
            idx = rng.integers(0, len(diff), (B, len(diff)))
            m = diff[idx].mean(1)
            lo, hi = float(np.quantile(m, alpha / 2)), float(np.quantile(m, 1 - alpha / 2))
            good = bool(lo <= 0 <= hi)
            ok &= good
            parts.append(f"{name}/{framing}: [{lo:+.2f}, {hi:+.2f}]")
    return {"passed": bool(ok), "detail": "; ".join(parts)}


def order_score_shift(ctx, targets):
    """Paired test of the intent-score shift under reversed order + reworded questions, against identical-rerun noise."""
    from ideasim import controls as C
    alpha = 0.05 / max(1, len(targets))
    ok, parts = True, []
    for name, (text, base) in sorted(targets.items()):
        rerun = C._scores(ctx.ask("rerun", {name: text}), ctx.personas, name)
        pert = C._scores(ctx.ask("perturbed", {name: text}, order="rev", wording="alt"), ctx.personas, name)
        diff = (pert - base) - (rerun - base)
        rng = np.random.default_rng(ctx.cfg.seed + 307)
        m = diff[rng.integers(0, len(diff), (B, len(diff)))].mean(1)
        lo, hi = float(np.quantile(m, alpha / 2)), float(np.quantile(m, 1 - alpha / 2))
        good = bool(lo <= 0 <= hi)
        ok &= good
        parts.append(f"{name}: [{lo:+.2f}, {hi:+.2f}]")
    return {"passed": bool(ok), "detail": "; ".join(parts)}


def one(args):
    rule, *rest = args
    from ideasim import controls
    import control_power as cp
    if rule in ("calibrated", "score-shift"):
        controls.framing_flip = framing_calibrated
        controls.order_wording = order_calibrated if rule == "calibrated" else order_score_shift
    r = cp.one(tuple(rest))
    r["rule"] = rule
    return r


def main(argv=None):
    import control_power as cp
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=40)
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--out", default=str(ROOT / "notes" / "control_rules_experiment.json"))
    a = ap.parse_args(argv)
    jobs = [(rule, *j) for rule in RULES for j in cp.grid(a.seeds, 0.15)]
    with ProcessPoolExecutor(a.procs) as ex:
        rows = list(ex.map(one, jobs, chunksize=4))
    table = {}
    for rule in RULES:
        table[rule] = cp.summarise([r for r in rows if r["rule"] == rule])
    Path(a.out).write_text(json.dumps({"seeds": a.seeds, "table": table}, indent=1))
    keys = sorted(table["shipped"])
    print(f"{'condition':42s} {'framing ship':>12s} {'framing cal':>12s} {'order ship':>11s} {'order flip-cal':>15s} {'order shift':>12s}")
    for k in keys:
        s, c, d = table["shipped"][k], table["calibrated"][k], table["score-shift"][k]
        print(f"{k:42s} {s['framing_flip']:12.2f} {c['framing_flip']:12.2f} {s['order_wording']:11.2f} "
              f"{c['order_wording']:15.2f} {d['order_wording']:12.2f}")


if __name__ == "__main__":
    main()
