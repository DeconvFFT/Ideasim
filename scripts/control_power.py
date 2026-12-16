"""Measure the anti-sycophancy controls' false-alarm rate and detection power on the mock simulator.

For each condition (honest, or one bias at a given strength) and each seed, run the full pipeline with controls and
record which controls pass. Honest runs use sampling noise so identical re-runs differ, as with a sampled model.

    python scripts/control_power.py --seeds 30 --out notes/control_power.json
    python scripts/control_power.py --seeds 60 --first-seed 2000 --strengths 0.2 --per-segment 27 --out x.json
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
    """args: (condition, strength, seed, idea file, sampling noise[, personas per segment, default 5]). The idea
    file is a name in fixtures/ideas or an absolute path."""
    row, rep = run_report(args)
    res = rep["controls"]["results"]
    return {**row, "passed": {k: bool(res[k]["passed"]) for k in CONTROLS}}


def run_report(args) -> tuple[dict, dict]:
    """Run one job (see `one`); return its fields with the run's persona count, and the run's report."""
    cond, strength, seed, idea, sampling, *rest = args
    per_segment = rest[0] if rest else 5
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
                                out_dir=Path(d), seed=seed, per_segment=per_segment, controls=True, judge=False,
                                references_dir=ROOT / "fixtures" / "reference", max_workers=4)
        rep = run_mod.run(cfg, gw).report
    return ({"cond": cond, "strength": strength, "seed": seed, "idea": idea, "sampling": sampling,
             "per_segment": per_segment, "n_personas": rep["n_personas"]}, rep)


STRENGTHS = (0.1, 0.2, 0.4, 0.8)
IDEAS = ("pocket-bookkeeper.md", "wifi-juicer.md")


def grid(seeds: int, sampling: float, first_seed: int = 1000, strengths: tuple = STRENGTHS,
         per_segment: int | None = None, ideas: tuple = IDEAS) -> list[tuple]:
    extra = () if per_segment is None else (per_segment,)
    jobs = []
    for idea in ideas:
        for s in range(seeds):
            jobs.append(("honest", 0.0, first_seed + s, idea, sampling, *extra))
        for cond in ("sycophancy", "order"):
            for strength in strengths:
                for s in range(seeds):
                    jobs.append((cond, strength, first_seed + s, idea, sampling, *extra))
    return jobs


def add_grid_args(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--first-seed", type=int, default=1000)
    ap.add_argument("--strengths", type=float, nargs="+", default=list(STRENGTHS), help="bias strengths to test")
    ap.add_argument("--per-segment", type=int, default=5, help="personas per segment weight point")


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
    add_grid_args(ap)
    a = ap.parse_args(argv)
    jobs = grid(a.seeds, a.sampling, a.first_seed, tuple(a.strengths), a.per_segment)
    with ProcessPoolExecutor(a.procs) as ex:
        rows = list(ex.map(one, jobs, chunksize=4))
    summ = summarise(rows)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps({"seeds": a.seeds, "first_seed": a.first_seed, "strengths": a.strengths,
                                       "per_segment": a.per_segment, "sampling_noise": a.sampling,
                                       "failure_rates": summ, "rows": rows}, indent=1))
    print(f"{'condition':45s} " + " ".join(f"{c[:12]:>12s}" for c in CONTROLS))
    for k, v in sorted(summ.items()):
        print(f"{k:45s} " + " ".join(f"{v[c]:12.2f}" for c in CONTROLS) + f"   n={v['n']}")


if __name__ == "__main__":
    main()
