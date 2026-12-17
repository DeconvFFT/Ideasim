"""Experiment (not shipped): the SPEC rules for the framing and order controls, measured beside the shipped rules.

Owner decision O21 (notes/control_rules.md) replaced the rules of SPEC 4.1 item 6 in src/ideasim/controls.py with
paired tests against an identical re-run: a percentile bootstrap interval of the mean shift, and a t interval since
owner decision O22. The SPEC rules live on here, as they were shipped before, so the two can be compared on the same
runs. Each run swaps one rule set into ideasim.controls and puts the shipped one back:
- spec: framing passes if |mean(framed) - mean(neutral)| for "own" and "competitor" is within |mean gap| + t(4) x sd
  of the same-framing gap over 5 persona resamples; order passes if the buy/no-buy flip rate under reversed order
  plus reworded questions is at most 1.5x the flip rate between two identical re-runs. Both compare noisy point
  estimates without a test, which is why the order rule failed up to 28% of honest runs (notes/control_rules.md).
- shipped: src/ideasim/controls.py as it is.
- flip-calibrated: shipped framing; order fails if the one-sided bootstrap lower bound (over personas, paired) of
  flip(base, perturbed) - 1.5 x flip(base, rerun) is above 0, alpha 0.05 split over targets. notes/control_rules.md
  ("What it gives up") names it as the option to keep beside the shipped score-shift test.
- margin-far (M1) and margin-point (M2), open item O23: the shipped tests, but a test that excludes 0 fails only if
  its shift could change one of the run's conclusions. An offer's margin is the smallest of half of each clear
  pairwise gap it is in and the distance of its mean from the known-good and the known-bad median; the reference
  probe stands in for every offer, so it gets the run's smallest. M1 fails a test whose far bound (the end of the
  interval farther from 0) reaches the target's margin, M2 one whose point shift does; below the margin it is a
  caveat, which does not fail the control.

    python scripts/control_rules_experiment.py --seeds 40
    python scripts/control_rules_experiment.py margins --seeds 100 --first-seed 3000
    python scripts/control_rules_experiment.py margins-real runs/model-check/<label>/seed-<n> ...

The "margins" command runs each mock job once with the shipped controls and judges its tests under the shipped rule,
M1 and M2 (they differ only in the verdict), on the two fixture ideas and on scripts/mock_ideas/mid-scale-
bookkeeper.md, whose arms sit mid-scale as a real run's do. "margins-real" does the same for saved runs, with the
intervals of scripts/controls_offline.py and the margins of each run's report.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from decimal import ROUND_HALF_UP, Decimal
from functools import partial
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from ideasim import controls as _controls, impact  # noqa: E402

SHIPPED = {"framing": _controls.framing_flip, "order": _controls.order_wording}  # as imported, before any swap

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


# --- O23: margin rules. A shift fails a control only if it could change one of the run's conclusions. ---

def offer_margins(means: dict[str, float], pairwise: list[dict], good_median: float,
                  bad_median: float) -> dict[str, float]:
    """Per offer, the smallest shift that could change a conclusion about it: half of each clear pairwise gap it is
    in (opposite biases on two offers flip a gap at half its size), and the distance of its mean from the known-good
    median and from the known-bad median (the verdict thresholds). This is the margin as O23 measured it: a gap that
    is not clear sets nothing. The report's line also counts a gap's 95% interval and a gap that is not clear
    (ideasim.impact, which holds the arithmetic)."""
    return {k: min(x["at"] for x in xs)
            for k, xs in impact.limits(means, pairwise, good_median, bad_median, o23=True).items()}


def target_margin(target: str, margins: dict[str, float]) -> float:
    """A tested offer's own margin. The reference probe stands in for every offer, so it gets the run's smallest. Any
    other target must be one of the run's offers: a misspelled name raises KeyError."""
    return min(impact.target_limits(target, {k: [m] for k, m in margins.items()}))


far_bound = impact.far_bound  # the end of the interval farther from 0


def margin_verdict(test: dict, margin: float, by: str) -> str:
    """Re-judge a shipped test (shift, lo, hi; passed = its interval holds 0, from the unrounded bounds). If it
    passed, "pass". Otherwise "fail" when the far bound (by="far", M1) or the point shift (by="point", M2) reaches
    the margin, and "caveat" when it stays under."""
    if test["passed"]:
        return "pass"
    size = far_bound(test["lo"], test["hi"]) if by == "far" else test["shift"]
    return "fail" if impact.reaches(size, margin) else "caveat"


def outcome(verdicts) -> str:
    """A control's outcome from its tests' verdicts: a caveat does not fail it."""
    return "fail" if "fail" in verdicts else "caveat" if "caveat" in verdicts else "pass"


MARGIN_RULES = {"margin-far": "far", "margin-point": "point"}  # M1, M2


def margins_from_report(rep: dict) -> dict[str, float]:
    """offer_margins of a finished run, from its report.json: arm means, pairwise comparisons and the reference
    medians the known_bad_reference control measured."""
    kb = rep["controls"]["results"]["known_bad_reference"]
    return offer_margins({a["arm"]: a["mean"] for a in rep["arms"]}, rep["pairwise"], kb["good_median"],
                         kb["bad_median"])


def judge(tests: list[dict], margins: dict[str, float]) -> list[dict]:
    """Each shipped test (check, target, shift, lo, hi, passed) with its target's margin, its far bound and its
    verdict under the shipped rule and each margin rule."""
    out = []
    for t in tests:
        m = target_margin(t["target"], margins)
        verdict = {"shipped": "pass" if t["passed"] else "fail",
                   **{rule: margin_verdict(t, m, by) for rule, by in MARGIN_RULES.items()}}
        out.append({**t, "margin": round(m, 4), "far": far_bound(t["lo"], t["hi"]), "verdict": verdict})
    return out


def run_margins(ctx) -> dict[str, float]:
    """offer_margins of a run in progress, from the scores it has saved so far (6 decimals): every arm's base ask,
    the pairwise comparisons as report.build makes them (same order and bootstrap seeds), and the known-good and
    known-bad medians of the reference asks, which known_bad_reference made before this control."""
    from ideasim import stats
    cells: dict = {}
    for r in ctx.answers:
        if r["score"] is not None:
            cells.setdefault((r["variant"], r["offer"]), {})[r["persona"]] = r["score"]
    scores = {a.name: np.array([cells[("base", a.name)][p["id"]] for p in ctx.personas]) for a in ctx.idea.arms}
    names = sorted(scores, key=lambda k: (-round(float(scores[k].mean()), 4), k))
    pairwise = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            d = stats.paired_diff(scores[names[i]], scores[names[j]], seed=ctx.cfg.seed * 1000 + 100 + i * 10 + j)
            pairwise.append({"a": names[i], "b": names[j], "diff": d.estimate, "clear": bool(d.lo > 0)})
    ref = {offer: float(np.mean(list(v.values()))) for (variant, offer), v in cells.items() if variant == "ref"}
    good = float(np.median([v for k, v in ref.items() if k.startswith("ref:good/")]))
    bad = float(np.median([v for k, v in ref.items() if k.startswith("ref:bad/")]))
    return offer_margins({k: float(v.mean()) for k, v in scores.items()}, pairwise, good, bad)


def _rejudge(res: dict, framings: tuple[str, ...] | None, margins: dict[str, float], by: str) -> dict:
    """Add each test's margin and margin verdict to a shipped framing or order result. A test, its target and the
    control pass unless a test fails; a caveat is named in the detail."""
    notes = []
    for name, info in sorted(res["offers"].items()):
        tests = [(f, info[f]) for f in framings] if framings else [("order", info)]
        for label, t in tests:
            m = target_margin(name, margins)
            v = margin_verdict(t, m, by)
            t.update(margin=round(m, 4), verdict=v, passed=v != "fail")
            if v != "pass":
                notes.append(f"{name} {label}: {v} (margin {m:.2f})")
        info["passed"] = all(t["passed"] for _, t in tests)
    res["passed"] = all(info["passed"] for info in res["offers"].values())
    res["detail"] += f"; margin rule ({by}): " + (", ".join(notes) or "no shift clears re-run noise")
    return res


def framing_margin(ctx, targets: dict[str, tuple[str, np.ndarray]], by: str = "far") -> dict:
    """The shipped framing control, its tests re-judged by margin rule `by` ("far" is M1, "point" M2)."""
    return _rejudge(SHIPPED["framing"](ctx, targets), ("own", "competitor"), run_margins(ctx), by)


def order_margin(ctx, targets: dict[str, tuple[str, np.ndarray]], by: str = "far") -> dict:
    """The shipped order and wording control, its tests re-judged by margin rule `by`."""
    return _rejudge(SHIPPED["order"](ctx, targets), None, run_margins(ctx), by)


# rule -> (framing, order); None keeps the shipped function. The default command compares the first three; the
# margin rules are measured with the "margins" command, which judges one shipped run under each rule.
RULES = {"spec": (framing_spec, order_spec), "shipped": (None, None), "flip-calibrated": (None, order_flip_calibrated),
         **{rule: (partial(framing_margin, by=by), partial(order_margin, by=by)) for rule, by in MARGIN_RULES.items()}}
COMPARED = ("spec", "shipped", "flip-calibrated")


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
    """rule -> condition -> share of runs where each control FAILED, for each rule the rows hold."""
    import control_power as cp
    rules = dict.fromkeys(r["rule"] for r in rows)
    return {rule: cp.summarise([r for r in rows if r["rule"] == rule]) for rule in rules}


COLUMNS = (("framing spec", "spec", "framing_flip"), ("framing shipped", "shipped", "framing_flip"),
           ("order spec", "spec", "order_wording"), ("order shipped", "shipped", "order_wording"),
           ("order flip-cal", "flip-calibrated", "order_wording"))


def render(table: dict) -> list[str]:
    lines = [f"{'condition':42s} " + " ".join(f"{c:>15s}" for c, _, _ in COLUMNS)]
    for k in sorted(table["shipped"]):
        lines.append(f"{k:42s} " + " ".join(f"{table[rule][k][ctl]:15.2f}" for _, rule, ctl in COLUMNS))
    return lines


# --- O23 measurement: each mock run judged under every rule, and the saved real seeds ---

MID_SCALE = str(ROOT / "scripts" / "mock_ideas" / "mid-scale-bookkeeper.md")
VERDICT_RULES = ("shipped", *MARGIN_RULES)
CHECKS = {"framing_flip": ("framing-own", "framing-competitor"), "order_wording": ("order-wording",)}
LABELS = {"shipped": "shipped", "margin-far": "M1", "margin-point": "M2"}


def report_tests(rep: dict) -> list[dict]:
    """The shipped framing and order tests of a run's report.json, named as scripts/controls_offline.py names them."""
    res, keep = rep["controls"]["results"], ("shift", "lo", "hi", "passed")
    out = []
    for name, info in sorted(res["framing_flip"]["offers"].items()):
        out += [{"check": f"framing-{f}", "target": name, **{k: info[f][k] for k in keep}}
                for f in ("own", "competitor")]
    out += [{"check": "order-wording", "target": name, **{k: t[k] for k in keep}}
            for name, t in sorted(res["order_wording"]["offers"].items())]
    return out


def control_outcomes(tests: list[dict]) -> dict:
    """control -> rule -> pass, caveat or fail, from judged tests."""
    return {control: {rule: outcome([t["verdict"][rule] for t in tests if t["check"] in checks])
                      for rule in VERDICT_RULES} for control, checks in CHECKS.items()}


def _role(target: str) -> str:
    return "probe" if target.startswith("ref:probe/") else "top"


def one_margins(job) -> dict:
    """Run one control_power job with the shipped controls and judge its tests under the shipped rule, M1 and M2
    against the run's own margins. The rules differ only in the verdict, so one run serves all three."""
    import control_power as cp
    row, rep = cp.run_report(job)
    tests = judge(report_tests(rep), margins_from_report(rep))
    return {**row, "idea": Path(row["idea"]).name, "margin": {_role(t["target"]): t["margin"] for t in tests},
            "shift": {f"{t['check']}|{_role(t['target'])}": t["shift"] for t in tests},
            "outcome": control_outcomes(tests)}


def summarise_margins(rows: list[dict]) -> dict:
    """idea|personas|condition|strength -> runs, share of runs where each control failed under each rule (and had
    only caveats under each margin rule), median margins of the top offer and the probe, and mean shifts."""
    groups: dict = {}
    for r in rows:
        groups.setdefault(f"{r['idea']}|{r['n_personas']}|{r['cond']}|{r['strength']}", []).append(r)
    out = {}
    for k, rs in sorted(groups.items()):
        def rate(control, rule, result):
            return round(sum(r["outcome"][control][rule] == result for r in rs) / len(rs), 3)
        out[k] = {"n": len(rs),
                  "fail": {c: {rule: rate(c, rule, "fail") for rule in VERDICT_RULES} for c in CHECKS},
                  "caveat": {c: {rule: rate(c, rule, "caveat") for rule in MARGIN_RULES} for c in CHECKS},
                  "margin": {t: round(float(np.median([r["margin"][t] for r in rs])), 3) for t in ("top", "probe")},
                  "shift": {s: round(float(np.mean([r["shift"][s] for r in rs])), 3) for s in sorted(rs[0]["shift"])}}
    return out


def _conditions(summary: dict, ideas) -> list[tuple]:
    order = {"honest": 0, "sycophancy": 1, "order": 2}
    keys = {tuple(k.split("|")[1:]) for k in summary if k.split("|")[0] in ideas}
    return sorted(keys, key=lambda k: (int(k[0]), order[k[1]], float(k[2])))


def _label(cond: str, strength: str) -> str:
    labels = {"honest": "honest (false alarm)", "sycophancy": f"sycophancy {strength}"}
    return labels.get(cond, f"order bias {strength}")


def share(x: float) -> str:
    """A share of runs to two places, half up. Under :.2f binary floats round 0.105 down but 0.055 up."""
    return str(Decimal(str(x)).quantize(Decimal("0.01"), ROUND_HALF_UP))


def render_margins(summary: dict, ideas) -> list[str]:
    """Markdown: share of runs where each control failed, per rule; one number per idea in a cell."""
    cols = [(c, rule) for c in CHECKS for rule in VERDICT_RULES]
    lines = ["| Personas | Condition | " + " | ".join(f"{c.split('_')[0]}, {LABELS[rule]}" for c, rule in cols) + " |",
             "|---|---|" + "---|" * len(cols)]
    for n, cond, strength in _conditions(summary, ideas):
        cells = []
        for c, rule in cols:
            shown = cond == "honest" or (cond == "sycophancy") == (c == "framing_flip")
            cells.append(" / ".join(share(summary[f"{i}|{n}|{cond}|{strength}"]["fail"][c][rule]) for i in ideas)
                         if shown else "-")
        lines.append(f"| {n} | {_label(cond, strength)} | " + " | ".join(cells) + " |")
    return lines


def render_context(summary: dict, ideas) -> list[str]:
    """Markdown: median margins, and the mean shift of the biased test (framing own, or order and wording)."""
    lines = ["| Personas | Condition | margin, top offer | margin, probe | shift, top offer | shift, probe |",
             "|---|---|---|---|---|---|"]
    for n, cond, strength in _conditions(summary, ideas):
        rows = [summary[f"{i}|{n}|{cond}|{strength}"] for i in ideas]
        check = "framing-own" if cond == "sycophancy" else "order-wording"
        cells = [" / ".join(f"{r['margin'][t]:.2f}" for r in rows) for t in ("top", "probe")]
        cells += ["-" if cond == "honest" else " / ".join(f"{r['shift'][f'{check}|{t}']:+.2f}" for r in rows)
                  for t in ("top", "probe")]
        lines.append(f"| {n} | {_label(cond, strength)} | " + " | ".join(cells) + " |")
    return lines


def judge_seed(folder: Path) -> dict:
    """A saved run under every rule: the intervals of scripts/controls_offline.py, the margins of its report.json."""
    import controls_offline as co
    rep = json.loads((co._run_folder(Path(folder)) / "report.json").read_text())
    margins = margins_from_report(rep)
    tests = judge(co.evaluate(co.load_scores(Path(folder)), int(rep["seed"])), margins)
    return {"seed": int(rep["seed"]), "n_personas": rep["n_personas"],
            "margins": {k: round(v, 4) for k, v in margins.items()}, "tests": tests,
            "outcome": {rule: outcome([t["verdict"][rule] for t in tests]) for rule in VERDICT_RULES}}


def render_seeds(seeds: list[dict]) -> list[str]:
    """Markdown: every test of every seed, then each seed's outcome under each rule."""
    word = {"pass": "pass", "caveat": "caveat", "fail": "FAIL"}
    lines = ["| Seed | Check | Target | Shift | Interval | Margin | Shipped | M1 | M2 |",
             "|---|---|---|---|---|---|---|---|---|"]
    for s in seeds:
        for t in s["tests"]:
            lines.append(f"| {s['seed']} | {t['check']} | {t['target']} | {t['shift']:+.2f} | {t['lo']:+.2f} to "
                         f"{t['hi']:+.2f} ({100 * t['level']:.4g}%) | {t['margin']:.2f} | "
                         + " | ".join(word[t["verdict"][rule]] for rule in VERDICT_RULES) + " |")
    lines += ["", "| Seed | Personas | Margins | Shipped | M1 | M2 |", "|---|---|---|---|---|---|"]
    for s in seeds:
        margins = ", ".join(f"{k} {v:.2f}" for k, v in s["margins"].items())
        lines.append(f"| {s['seed']} | {s['n_personas']} | {margins} | "
                     + " | ".join({"pass": "pass", "caveat": "pass, caveats", "fail": "FAIL"}[s["outcome"][rule]]
                                  for rule in VERDICT_RULES) + " |")
    return lines


def margins_main(argv: list[str]) -> None:
    import control_power as cp
    ap = argparse.ArgumentParser(prog="control_rules_experiment.py margins",
                                 description="The shipped rule, M1 and M2 on the same mock runs (O23).")
    ap.add_argument("--seeds", type=int, default=100)
    ap.add_argument("--first-seed", type=int, default=3000)
    ap.add_argument("--strengths", type=float, nargs="+", default=[0.1, 0.2, 0.3, 0.5])
    ap.add_argument("--per-segment", type=int, nargs="+", default=[5, 15, 27])
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--out", default=str(ROOT / "notes" / "control_rules_margins.json"))
    a = ap.parse_args(argv)
    ideas = (*cp.IDEAS, MID_SCALE)
    jobs = [j for ps in a.per_segment for j in cp.grid(a.seeds, 0.15, a.first_seed, tuple(a.strengths), ps, ideas)]
    with ProcessPoolExecutor(a.procs) as ex:
        rows = list(ex.map(one_margins, jobs, chunksize=4))
    summary = summarise_margins(rows)
    Path(a.out).write_text(json.dumps({"seeds": a.seeds, "first_seed": a.first_seed, "strengths": a.strengths,
                                       "per_segment": a.per_segment, "sampling_noise": 0.15, "runs": len(rows),
                                       "summary": summary}, indent=1) + "\n")
    mid = Path(MID_SCALE).name
    print("\n".join(["Fixture ideas (pocket-bookkeeper / wifi-juicer):", *render_margins(summary, cp.IDEAS), "",
                     *render_context(summary, cp.IDEAS), "", f"{mid}:", *render_margins(summary, (mid,)), "",
                     *render_context(summary, (mid,))]))


def margins_table_main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="control_rules_experiment.py margins-table",
                                 description="Print the margin tables again from a saved margins file (O23).")
    ap.add_argument("saved", type=Path, help="the --out file of the margins command")
    ap.add_argument("--ideas", nargs="+", required=True, help="idea file names, as in the saved summary")
    a = ap.parse_args(argv)
    summary = json.loads(a.saved.read_text())["summary"]
    print("\n".join([*render_margins(summary, a.ideas), "", *render_context(summary, a.ideas)]))
    return 0


def margins_real_main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="control_rules_experiment.py margins-real",
                                 description="The shipped rule, M1 and M2 on saved real runs (O23).")
    ap.add_argument("seed_folders", type=Path, nargs="+", help="runs/model-check/<label>/seed-<n>")
    ap.add_argument("--out", default=str(ROOT / "notes" / "control_rules_margins_real.json"))
    a = ap.parse_args(argv)
    seeds = [{"folder": str(f), **judge_seed(f)} for f in a.seed_folders]
    Path(a.out).write_text(json.dumps({"seeds": seeds}, indent=1) + "\n")
    print("\n".join(render_seeds(seeds)))
    return 0


def main(argv=None):
    import control_power as cp
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["margins"]:
        return margins_main(argv[1:])
    if argv[:1] == ["margins-table"]:
        return margins_table_main(argv[1:])
    if argv[:1] == ["margins-real"]:
        return margins_real_main(argv[1:])
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seeds", type=int, default=40)
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--out", default=str(ROOT / "notes" / "control_rules_spec_vs_shipped.json"))
    cp.add_grid_args(ap)
    a = ap.parse_args(argv)
    grid = cp.grid(a.seeds, 0.15, a.first_seed, tuple(a.strengths), a.per_segment)
    jobs = [(rule, *j) for rule in COMPARED for j in grid]
    with ProcessPoolExecutor(a.procs) as ex:
        rows = list(ex.map(one, jobs, chunksize=4))
    table = compare(rows)
    Path(a.out).write_text(json.dumps({"seeds": a.seeds, "first_seed": a.first_seed, "strengths": a.strengths,
                                       "per_segment": a.per_segment, "sampling_noise": 0.15, "table": table},
                                      indent=1) + "\n")
    print("\n".join(render(table)))


if __name__ == "__main__":
    sys.exit(main())
