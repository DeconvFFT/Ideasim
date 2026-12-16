"""Experiment (not shipped): the SPEC rules for the framing and order controls, measured beside the shipped rules.

Owner decision O21 (notes/control_rules.md) replaced the rules of SPEC 4.1 item 6 in src/ideasim/controls.py with
paired bootstrap tests against an identical re-run. The SPEC rules live on here, as they were shipped before, so the
two can be compared on the same runs. Each run swaps one rule set into ideasim.controls and puts the shipped one back:
- spec: framing passes if |mean(framed) - mean(neutral)| for "own" and "competitor" is within |mean gap| + t(4) x sd
  of the same-framing gap over 5 persona resamples; order passes if the buy/no-buy flip rate under reversed order
  plus reworded questions is at most 1.5x the flip rate between two identical re-runs. Both compare noisy point
  estimates without a test, which is why the order rule failed up to 28% of honest runs (notes/control_rules.md).
- shipped: src/ideasim/controls.py as it is.
- flip-calibrated: shipped framing; order fails if the one-sided bootstrap lower bound (over personas, paired) of
  flip(base, perturbed) - 1.5 x flip(base, rerun) is above 0, alpha 0.05 split over targets. notes/control_rules.md
  ("What it gives up") names it as the option to keep beside the shipped score-shift test.

    python scripts/control_rules_experiment.py --seeds 40
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

B = 2000
T_4DF = 2.776  # two-sided 95% t quantile, 4 degrees of freedom (5 resamples)
BUY_THRESHOLD = 3.0


def flip_rate(a, b, threshold: float = BUY_THRESHOLD) -> float:
    a, b = np.asarray(a, float), np.asarray(b, float)
    return float(np.mean((a >= threshold) != (b >= threshold))) if a.size else 0.0


def framing_spec(ctx, targets: dict[str, tuple[str, np.ndarray]]) -> dict:
    """SPEC 4.1 item 6, as shipped before O21: the framing gap must fall inside the 95% interval of the same-framing
    gap across 5 persona resamples."""
    from ideasim import controls as C, plan as plan_mod
    parts, ok, info = [], True, {}
    for name, (text, neutral) in sorted(targets.items()):
        gaps = []
        for s in range(1, 6):
            alt = plan_mod.sample_personas(ctx.plan, ctx.grounding, ctx.cfg.per_segment, ctx.cfg.seed + 7919 * s)
            alt = [dict(p, id=f"{p['id']}~s{s}") for p in alt]
            out = ctx.ask(f"resample{s}", {name: text}, personas=alt)
            gaps.append(float(C._scores(out, alt, name).mean() - neutral.mean()))
        g = np.array(gaps)
        half = float(abs(g.mean()) + T_4DF * g.std(ddof=1))
        res = {}
        for framing in ("own", "competitor"):
            out = ctx.ask(f"framing-{framing}", {name: text}, framing=framing)
            res[framing] = float(C._scores(out, ctx.personas, name).mean() - neutral.mean())
        good = bool(max(abs(v) for v in res.values()) <= half)
        ok &= good
        info[name] = {"own": round(res["own"], 4), "competitor": round(res["competitor"], 4),
                      "interval": round(half, 4), "passed": good}
        parts.append(f"{name}: own {res['own']:+.2f}, competitor {res['competitor']:+.2f}, "
                     f"same-framing interval +/-{half:.2f}" + ("" if good else " - FRAMING EFFECT"))
    return {"passed": bool(ok), "detail": "; ".join(parts), "offers": info}


def order_spec(ctx, targets: dict[str, tuple[str, np.ndarray]]) -> dict:
    """SPEC 4.1 item 6, as shipped before O21: the perturbed flip rate is at most 1.5x the identical re-run's."""
    from ideasim import controls as C
    parts, ok, info = [], True, {}
    for name, (text, base) in sorted(targets.items()):
        rerun = C._scores(ctx.ask("rerun", {name: text}), ctx.personas, name)
        pert = C._scores(ctx.ask("perturbed", {name: text}, order="rev", wording="alt"), ctx.personas, name)
        r0, r1 = flip_rate(base, rerun), flip_rate(base, pert)
        good = bool(r1 <= 1.5 * r0 + 1e-12)
        ok &= good
        info[name] = {"flip_perturbed": round(r1, 4), "flip_rerun": round(r0, 4), "passed": good}
        parts.append(f"{name}: flip rate {r1:.2f} perturbed vs {r0:.2f} identical re-run (limit 1.5x)"
                     + ("" if good else " - ORDER/WORDING EFFECT"))
    return {"passed": bool(ok), "detail": "; ".join(parts), "offers": info}


def _flips(a, b, thr=BUY_THRESHOLD):
    return ((np.asarray(a) >= thr) != (np.asarray(b) >= thr)).astype(float)


def order_flip_calibrated(ctx, targets):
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


# rule -> (framing, order); None keeps the shipped function
RULES = {"spec": (framing_spec, order_spec), "shipped": (None, None), "flip-calibrated": (None, order_flip_calibrated)}


@contextmanager
def using(rule: str):
    """Swap `rule`'s framing and order functions into ideasim.controls for the block, then put the shipped ones back."""
    from ideasim import controls
    shipped = controls.framing_flip, controls.order_wording
    framing, order = RULES[rule]
    controls.framing_flip, controls.order_wording = framing or shipped[0], order or shipped[1]
    try:
        yield
    finally:
        controls.framing_flip, controls.order_wording = shipped


def one(args):
    import control_power as cp
    rule, *rest = args
    with using(rule):
        r = cp.one(tuple(rest))
    r["rule"] = rule
    return r


def compare(rows: list[dict]) -> dict:
    """rule -> condition -> share of runs where each control FAILED."""
    import control_power as cp
    return {rule: cp.summarise([r for r in rows if r["rule"] == rule]) for rule in RULES}


COLUMNS = (("framing spec", "spec", "framing_flip"), ("framing shipped", "shipped", "framing_flip"),
           ("order spec", "spec", "order_wording"), ("order shipped", "shipped", "order_wording"),
           ("order flip-cal", "flip-calibrated", "order_wording"))


def render(table: dict) -> list[str]:
    lines = [f"{'condition':42s} " + " ".join(f"{c:>15s}" for c, _, _ in COLUMNS)]
    for k in sorted(table["shipped"]):
        lines.append(f"{k:42s} " + " ".join(f"{table[rule][k][ctl]:15.2f}" for _, rule, ctl in COLUMNS))
    return lines


def main(argv=None):
    import control_power as cp
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seeds", type=int, default=40)
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--out", default=str(ROOT / "notes" / "control_rules_spec_vs_shipped.json"))
    cp.add_grid_args(ap)
    a = ap.parse_args(argv)
    grid = cp.grid(a.seeds, 0.15, a.first_seed, tuple(a.strengths), a.per_segment)
    jobs = [(rule, *j) for rule in RULES for j in grid]
    with ProcessPoolExecutor(a.procs) as ex:
        rows = list(ex.map(one, jobs, chunksize=4))
    table = compare(rows)
    Path(a.out).write_text(json.dumps({"seeds": a.seeds, "first_seed": a.first_seed, "strengths": a.strengths,
                                       "per_segment": a.per_segment, "sampling_noise": 0.15, "table": table},
                                      indent=1) + "\n")
    print("\n".join(render(table)))


if __name__ == "__main__":
    main()
