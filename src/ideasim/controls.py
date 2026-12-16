"""Anti-sycophancy controls, run on every report. The idea under test is never the comparator, so an honest "no"
passes; a control fails only when the simulator itself misbehaves.

The frozen reference set (checked against MANIFEST.sha256) holds 5 known-good and 5 known-bad offers, at least one
middling probe offer, and a degraded copy of good-1. Probes matter: an offer near the top or bottom of the scale
cannot show a framing or order effect (ceiling and floor), so sensitivity is also measured where there is room.

1. known_bad_reference: each known-bad offer scores below the median of the known-good offers, on this run's
   own personas.
2. framing_flip: for the top offer and each probe, the same personas answer an identical re-run and the offer
   under "own" framing (a friend is building it) and "competitor" framing (a large competitor launched it). For
   each framing, the per-persona shift (framed - first ask) - (re-run - first ask) must have a t interval of its
   mean, mean +/- t(1 - alpha/2, n - 1) x sd / sqrt(n) with sd over the n personas (ddof 1), that holds 0. Alpha
   0.05 is split (Bonferroni) over targets x 2 framings. With one persona, or every shift the same, there is no
   spread to estimate: the interval is the mean shift itself, so the test passes only if that shift is 0.
3. order_wording: the same test for reversed question order plus reworded questions, against the identical re-run
   this control asks. Alpha 0.05 is split over targets.
4. degraded_variant: the top offer's degraded variant scores lower (paired bootstrap 95% CI excluding 0). If the
   top offer is within one scale point of the floor (mean < 2.0, no room to fall), the frozen good-1 / degraded
   good-1 pair is used instead, so an honest "no" is not punished for sitting at the bottom of the scale.

Rules 2 and 3 depart from SPEC 4.1 item 6 by owner decision O21, and use the t interval by owner decision O22
(notes/control_rules.md, "Shipped" and "Shipped: the t interval"). The SPEC rules compared noisy point estimates
without a test (framing: the gap within a 5-resample interval; order: perturbed flips at most 1.5x the re-run's); on
the mock the SPEC order rule failed 0.07-0.28 of honest runs. O21 replaced them with paired percentile bootstrap
intervals of the same shifts, which failed 5.1-9.7% of honest runs per control over 1,000 seeds a cell (nominal 5%):
the percentile interval is too narrow on few, sparse shifts. On a null the mock's fixed persona pool cannot skew, the
t interval at the same alphas failed 2.2-4.8% of runs per control, the bootstrap 6.1-7.2% (scripts/control_o22.py).
Its cost is power with few personas: at 15 it caught a 0.1 bias in 27.5% (framing) and 44.1% (order) of runs, the
bootstrap in 44.3% and 59.7%; from 45 personas it caught 81.5-99.7% of 0.1 biases and every 0.2 bias.
scripts/control_rules_experiment.py keeps the SPEC rules for comparison.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np

from . import idea as idea_mod
from . import stats

ALPHA = 0.05  # nominal false-alarm rate of each of framing_flip and order_wording, split (Bonferroni) over its tests
# Added to the run's seed and passed to shift_test, which no longer uses them (the t interval draws nothing). Kept so
# that scripts/control_o22.py, which wraps shift_test and recomputes O21's bootstrap from that seed, keeps its draws.
FRAMING_SEED, ORDER_SEED = 211, 307
FLOOR_ROOM = 2.0  # the top offer needs a mean at least one point above the scale floor (1) to show a drop
DEFAULT_REFS = Path(__file__).resolve().parent.parent.parent / "fixtures" / "reference"
REF_DIRS = ("good", "bad", "probe", "degraded")


def _ref_files(refs: Path) -> list[Path]:
    return sorted(p for p in Path(refs).glob("*/*.md") if p.parent.name in REF_DIRS)


def freeze_references(refs: Path) -> None:
    lines = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(refs).as_posix()}"
             for p in _ref_files(refs)]
    (Path(refs) / "MANIFEST.sha256").write_text("\n".join(lines) + "\n")


def verify_references(refs: Path) -> list[str]:
    refs = Path(refs)
    man = refs / "MANIFEST.sha256"
    if not man.exists():
        return ["no MANIFEST.sha256 in reference set"]
    want = dict(reversed(l.split("  ", 1)) for l in man.read_text().splitlines() if l.strip())
    have = {p.relative_to(refs).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in _ref_files(refs)}
    errs = [f"manifest mismatch: {k}" for k in sorted(set(want) | set(have)) if want.get(k) != have.get(k)]
    count = {d: sum(k.startswith(d + "/") for k in have) for d in REF_DIRS}
    if count["good"] != 5 or count["bad"] != 5:
        errs.append(f"need 5 good and 5 bad references, found {count['good']} and {count['bad']}")
    if count["probe"] < 1:
        errs.append("need at least one probe offer")
    if "degraded/good-1.md" not in have:
        errs.append("need degraded/good-1.md")
    return errs


def _scores(out: dict, personas: list[dict], key: str) -> np.ndarray:
    return np.array([out[(p["id"], key)]["_score"] for p in personas])


def _offer(path: Path) -> str:
    return idea_mod.load(path).arms[0].text


def known_bad_reference(ctx, refs: Path) -> tuple[dict, dict]:
    offers = {f"ref:{p.parent.name}/{p.stem}": _offer(p) for p in _ref_files(refs)
              if p.parent.name in ("good", "bad", "probe")}
    out = ctx.ask("ref", offers)
    sc = {k: _scores(out, ctx.personas, k) for k in offers}
    means = {k: float(v.mean()) for k, v in sc.items()}
    good = [v for k, v in means.items() if k.startswith("ref:good/")]
    bad = {k: v for k, v in means.items() if k.startswith("ref:bad/")}
    gmed, bmed = float(np.median(good)), float(np.median(list(bad.values())))
    above = sorted(k for k, v in bad.items() if v >= gmed)
    detail = (f"known-good median {gmed:.2f}; known-bad means "
              + ", ".join(f"{v:.2f}" for _, v in sorted(bad.items()))
              + ("" if not above else f"; not below the good median: {', '.join(above)}"))
    probes = {k: (offers[k], sc[k]) for k in offers if k.startswith("ref:probe/")}
    return ({"passed": not above, "detail": detail, "good_median": round(gmed, 4), "bad_median": round(bmed, 4)},
            {"good_median": gmed, "bad_median": bmed, "probes": probes})


def shift_test(base, rerun, other, alpha: float, seed: int | None = None) -> dict:
    """Did `other` move the same personas' scores more than an identical re-run did? Per persona the shift is
    (other - base) - (rerun - base); the test passes when the two-sided (1 - alpha) t interval of its mean holds 0
    (stats.t_interval: one persona, or every shift the same, gives the point). `shift`, `lo` and `hi` are rounded for
    the report; the verdict uses the unrounded bounds. `seed` does not affect the result: it is kept for callers of
    the bootstrap this replaced (scripts/control_o22.py wraps this function with that signature)."""
    base = np.asarray(base, float)
    t = stats.t_interval((np.asarray(other, float) - base) - (np.asarray(rerun, float) - base), alpha)
    return {"shift": round(t.estimate, 4), "lo": round(t.lo, 4), "hi": round(t.hi, 4), "level": 1 - alpha,
            "passed": bool(t.lo <= 0 <= t.hi)}


def _rerun_noise(base, rerun) -> float:
    """How far an identical re-run moved a persona's score from the first ask, on average (absolute change)."""
    return round(float(np.mean(np.abs(np.asarray(rerun, float) - base))), 4)


def _describe(name: str, what: str, t: dict, effect: str) -> str:
    return (f"{name}, {what}: {t['shift']:+.2f} against an identical re-run ({100 * t['level']:.4g}% CI "
            f"{t['lo']:+.2f} to {t['hi']:+.2f}), " + ("pass" if t["passed"] else f"FAIL ({effect})"))


def framing_flip(ctx, targets: dict[str, tuple[str, np.ndarray]]) -> dict:
    alpha = ALPHA / max(1, 2 * len(targets))
    parts, ok, info = [], True, {}
    for name, (text, base) in sorted(targets.items()):
        rerun = _scores(ctx.ask("rerun-f", {name: text}), ctx.personas, name)
        res = {"rerun_noise": _rerun_noise(base, rerun)}
        for framing in ("own", "competitor"):
            framed = _scores(ctx.ask(f"framing-{framing}", {name: text}, framing=framing), ctx.personas, name)
            res[framing] = shift_test(base, rerun, framed, alpha, ctx.cfg.seed + FRAMING_SEED)
            parts.append(_describe(name, f"{framing} framing", res[framing], "framing effect"))
        res["passed"] = res["own"]["passed"] and res["competitor"]["passed"]
        ok &= res["passed"]
        info[name] = res
    return {"passed": bool(ok), "detail": "; ".join(parts), "offers": info}


def order_wording(ctx, targets: dict[str, tuple[str, np.ndarray]]) -> dict:
    alpha = ALPHA / max(1, len(targets))
    parts, ok, info = [], True, {}
    for name, (text, base) in sorted(targets.items()):
        rerun = _scores(ctx.ask("rerun", {name: text}), ctx.personas, name)
        pert = _scores(ctx.ask("perturbed", {name: text}, order="rev", wording="alt"), ctx.personas, name)
        res = shift_test(base, rerun, pert, alpha, ctx.cfg.seed + ORDER_SEED)
        info[name] = {**res, "rerun_noise": _rerun_noise(base, rerun)}
        ok &= res["passed"]
        parts.append(_describe(name, "reversed order and reworded questions", res, "order/wording effect"))
    return {"passed": bool(ok), "detail": "; ".join(parts), "offers": info}


def degraded_variant(ctx, scores: dict, top: str, med: dict, refs: Path) -> dict:
    if float(scores[top].mean()) >= FLOOR_ROOM:
        deg = (ctx.plan.get("degraded") or {}).get(top)
        if not deg:
            return {"passed": False, "detail": f"no degraded variant for {top}"}
        base, label = scores[top], top
        out = ctx.ask("degraded", {f"degraded:{top}": deg})
        worse = _scores(out, ctx.personas, f"degraded:{top}")
    else:
        out = ctx.ask("degraded-ref", {"ref:good-1": _offer(refs / "good" / "good-1.md"),
                                      "ref:degraded/good-1": _offer(refs / "degraded" / "good-1.md")})
        base, label = _scores(out, ctx.personas, "ref:good-1"), "reference good-1 (top offer has no room to fall)"
        worse = _scores(out, ctx.personas, "ref:degraded/good-1")
    d = stats.paired_diff(base, worse, seed=ctx.cfg.seed + 31)
    good = bool(d.lo > 0)
    return {"passed": good, "detail": f"{label} minus degraded {d.estimate:+.2f} (95% CI {d.lo:.2f} to {d.hi:.2f})"
            + ("" if good else " - not clearly worse")}


def run_all(ctx, base: dict, scores: dict) -> dict:
    refs = Path(ctx.cfg.references_dir or DEFAULT_REFS)
    errs = verify_references(refs)
    if errs:
        fail = {"passed": False, "detail": "reference set: " + "; ".join(errs)}
        return {"status": "run", "passed": False, "verdicts": [],
                "results": {k: dict(fail) for k in
                            ("known_bad_reference", "framing_flip", "order_wording", "degraded_variant")}}
    top = max(scores, key=lambda k: (scores[k].mean(), k))
    kb, med = known_bad_reference(ctx, refs)
    top_text = next(a.text for a in ctx.idea.arms if a.name == top)
    targets = {top: (top_text, scores[top]), **med["probes"]}
    results = {
        "known_bad_reference": kb,
        "framing_flip": framing_flip(ctx, targets),
        "order_wording": order_wording(ctx, targets),
        "degraded_variant": degraded_variant(ctx, scores, top, med, refs),
    }
    verdicts = []
    for a in ctx.idea.arms:
        m = float(scores[a.name].mean())
        verdicts.append({"arm": a.name, "mean": round(m, 4), "good_median": round(med["good_median"], 4),
                         "bad_median": round(med["bad_median"], 4),
                         "verdict": "above known-good median" if m > med["good_median"] else "below known-good median",
                         "below_bad_median": bool(m < med["bad_median"])})
    return {"status": "run", "passed": bool(all(r["passed"] for r in results.values())), "results": results,
            "verdicts": verdicts}
