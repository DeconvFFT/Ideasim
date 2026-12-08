"""Measure the anti-sycophancy controls' false-alarm rate and detection power on the mock simulator.

For each condition (honest, or one bias at a given strength) and each seed, run the full pipeline with controls and
record which controls pass. Honest runs use sampling noise so identical re-runs differ, as with a sampled model.

    python scripts/control_power.py --seeds 30 --out notes/control_power.json
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

CONTROLS = ("known_bad_reference", "framing_flip", "order_wording", "degraded_variant")


def one(args) -> dict:
    cond, strength, seed, idea, sampling = args
    from ideasim import gateway as g, run as run_mod, sim
    kw = {"sampling_noise": sampling}
    if cond == "sycophancy":
        kw["sycophantic"] = strength
    elif cond == "order":
        kw["order_sensitive"] = strength
    gw = g.Gateway(backend=sim.MockSim(**kw), budget=g.Budget(usd=50.0))
    with tempfile.TemporaryDirectory() as d:
        cfg = run_mod.RunConfig(idea_path=ROOT / "fixtures" / "ideas" / idea,
                                grounding_path=ROOT / "fixtures" / "grounding" / "demo_population.csv",
                                out_dir=Path(d), seed=seed, per_segment=5, controls=True, judge=False,
                                references_dir=ROOT / "fixtures" / "reference", max_workers=4)
        rep = run_mod.run(cfg, gw).report
    res = rep["controls"]["results"]
    return {"cond": cond, "strength": strength, "seed": seed, "idea": idea, "sampling": sampling,
            "passed": {k: bool(res[k]["passed"]) for k in CONTROLS}}


def grid(seeds: int, sampling: float) -> list[tuple]:
    jobs = []
    for idea in ("pocket-bookkeeper.md", "wifi-juicer.md"):
        for s in range(seeds):
            jobs.append(("honest", 0.0, 1000 + s, idea, sampling))
        for cond in ("sycophancy", "order"):
            for strength in (0.1, 0.2, 0.4, 0.8):
                for s in range(seeds):
                    jobs.append((cond, strength, 1000 + s, idea, sampling))
    return jobs


def summarise(rows: list[dict]) -> dict:
    out = {}
    for r in rows:
        k = f"{r['idea']}|{r['cond']}|{r['strength']}"
        o = out.setdefault(k, {"n": 0, **{c: 0 for c in CONTROLS}})
        o["n"] += 1
        for c in CONTROLS:
            o[c] += int(not r["passed"][c])  # count failures
    return {k: {"n": v["n"], **{c: round(v[c] / v["n"], 3) for c in CONTROLS}} for k, v in out.items()}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=30)
    ap.add_argument("--sampling", type=float, default=0.15)
    ap.add_argument("--procs", type=int, default=8)
    ap.add_argument("--out", default=str(ROOT / "notes" / "control_power.json"))
    a = ap.parse_args(argv)
    with ProcessPoolExecutor(a.procs) as ex:
        rows = list(ex.map(one, grid(a.seeds, a.sampling), chunksize=4))
    summ = summarise(rows)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps({"seeds": a.seeds, "sampling_noise": a.sampling, "failure_rates": summ,
                                       "rows": rows}, indent=1))
    print(f"{'condition':45s} " + " ".join(f"{c[:12]:>12s}" for c in CONTROLS))
    for k, v in sorted(summ.items()):
        print(f"{k:45s} " + " ".join(f"{v[c]:12.2f}" for c in CONTROLS) + f"   n={v['n']}")


if __name__ == "__main__":
    main()
