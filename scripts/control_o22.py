"""O22: how often the shipped framing and order controls false-alarm on honest mock runs, and why it is above 5%.

Each mock job runs once with the shipped controls (src/ideasim/controls.py, not changed). A wrapper around
controls.shift_test keeps each test's per-persona shift, (framed or perturbed - first ask) - (re-run - first ask), so
other rules can be judged offline on the same runs:
- shipped: the percentile bootstrap interval of src/ideasim, recomputed from the kept shifts and checked against the
  run's report (same draws, same alpha);
- t: mean +/- t(n - 1) x sd / sqrt(n), at the same level;
- bca: the bias-corrected and accelerated bootstrap interval, from the shipped draws;
- signflip: a paired randomization test. If the framed (or perturbed) ask and the identical re-run are exchangeable
  for each persona, each persona's shift is as likely to be +x as -x, so flipping signs at random gives the exact
  null distribution of the mean shift, whatever the scores look like. Two-sided, 10,000 flips; fails if p <= alpha.

    PYTHONPATH=$PWD/src:$PWD/scripts .venv/bin/python scripts/control_o22.py collect --first-seeds 2000 3000 4000 \
        --out <scratch>/o22_honest.jsonl.gz
    PYTHONPATH=$PWD/src:$PWD/scripts .venv/bin/python scripts/control_o22.py collect --first-seeds 2000 3000 4000 \
        --conds sycophancy:0.1 sycophancy:0.2 order:0.1 order:0.2 --out <scratch>/o22_biased.jsonl.gz
    OPENBLAS_NUM_THREADS=1 PYTHONPATH=$PWD/src:$PWD/scripts .venv/bin/python scripts/control_o22.py analyse \
        <scratch>/o22_honest.jsonl.gz <scratch>/o22_biased.jsonl.gz --out notes/control_rules_o22.json
    PYTHONPATH=$PWD/src:$PWD/scripts .venv/bin/python scripts/control_o22.py render notes/control_rules_o22.json

"analyse" also re-reads the shifts under random signs (the exact null, for the shipped interval's coverage), checks
whether seeds draw new personas (persona_pool), and runs the rules on synthetic null data. Set OPENBLAS_NUM_THREADS=1:
with several processes, threaded BLAS slowed it more than tenfold here.
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import NormalDist

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

N_BOOT = 2000  # the shipped bootstrap draws (src/ideasim/controls.py N_BOOT)
N_FLIP = 10_000
FLIP_SEED = 977  # added to the run's seed for the sign-flip test
SAMPLING = 0.15
ALPHA = 0.05
CONTROLS = {"framing_flip": ("framing-own", "framing-competitor"), "order_wording": ("order-wording",)}
RULES = ("shipped", "t", "bca", "signflip")

# --- statistics (pure; tests/test_control_o22.py pins them) ---


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    """95% Wilson score interval of a binomial share k / n."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, mid - half), min(1.0, mid + half))


def _t_cdf(x: float, df: int) -> float:
    """Student t CDF by Simpson integration of the density (no scipy here); accurate to about 1e-10."""
    if x < 0:
        return 1 - _t_cdf(-x, df)
    c = math.exp(math.lgamma((df + 1) / 2) - math.lgamma(df / 2)) / math.sqrt(df * math.pi)
    m = 2000
    h = x / m
    xs = np.linspace(0.0, x, m + 1)
    f = c * (1 + xs * xs / df) ** (-(df + 1) / 2)
    return 0.5 + float(h / 3 * (f[0] + f[-1] + 4 * f[1:-1:2].sum() + 2 * f[2:-1:2].sum()))


def t_quantile(p: float, df: int) -> float:
    """The p quantile of Student t with df degrees of freedom (bisection on _t_cdf)."""
    if p < 0.5:
        return -t_quantile(1 - p, df)
    lo, hi = 0.0, 1.0
    while _t_cdf(hi, df) < p:
        hi *= 2
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if _t_cdf(mid, df) < p else (lo, mid)
    return (lo + hi) / 2


_TQ: dict = {}


def t_interval(d, alpha: float) -> tuple[float, float]:
    """mean +/- t(1 - alpha/2, n - 1) x sd / sqrt(n); a constant sample gives [mean, mean], as the shipped code does."""
    d = np.asarray(d, float)
    m = float(d.mean())
    if np.all(d == d[0]):
        return (m, m)
    key = (round(alpha, 12), d.size - 1)
    if key not in _TQ:
        _TQ[key] = t_quantile(1 - alpha / 2, d.size - 1)
    half = _TQ[key] * float(d.std(ddof=1)) / math.sqrt(d.size)
    return (m - half, m + half)


def boot_means(d, seed: int, n_boot: int = N_BOOT) -> np.ndarray:
    """The shipped bootstrap means: stats.paired_diff's draws for this seed."""
    d = np.asarray(d, float)
    rng = np.random.default_rng(seed)
    return d[rng.integers(0, d.size, size=(n_boot, d.size))].mean(axis=1)


def shipped_interval(d, alpha: float, seed: int) -> tuple[float, float]:
    """src/ideasim/stats.paired_diff's interval for shifts d (a constant sample gives [mean, mean])."""
    d = np.asarray(d, float)
    m = float(d.mean())
    if np.all(d == d[0]):
        return (m, m)
    lo, hi = np.quantile(boot_means(d, seed), [alpha / 2, 1 - alpha / 2])
    return (float(lo), float(hi))


def bca_interval(d, alpha: float, seed: int) -> tuple[float, float]:
    """Bias-corrected and accelerated interval (Efron 1987) from the shipped draws. z0 counts ties at the estimate as
    half; the acceleration comes from the jackknife."""
    d = np.asarray(d, float)
    m = float(d.mean())
    if np.all(d == d[0]):
        return (m, m)
    return _bca_from(d, boot_means(d, seed), alpha)


def _bca_from(d: np.ndarray, boots: np.ndarray, alpha: float) -> tuple[float, float]:
    m = float(d.mean())
    nd = NormalDist()
    below = (np.sum(boots < m) + 0.5 * np.sum(boots == m)) / boots.size
    z0 = nd.inv_cdf(min(max(below, 1e-6), 1 - 1e-6))
    jack = (d.sum() - d) / (d.size - 1)
    u = jack.mean() - jack
    den = 6 * float(np.sum(u * u)) ** 1.5
    a = float(np.sum(u ** 3)) / den if den > 0 else 0.0
    levels = []
    for q in (alpha / 2, 1 - alpha / 2):
        z = nd.inv_cdf(q)
        levels.append(nd.cdf(z0 + (z0 + z) / (1 - a * (z0 + z))))
    lo, hi = np.quantile(boots, levels)
    return (float(lo), float(hi))


def signflip_p(d, seed: int, n_flip: int = N_FLIP) -> float:
    """Two-sided paired randomization test of mean 0: (1 + #flips with |sum| >= |observed sum|) / (n_flip + 1).
    Zero shifts do not change under a flip, so only the nonzero ones are drawn."""
    d = np.asarray(d, float)
    nz = d[d != 0]
    if nz.size == 0:
        return 1.0
    obs = abs(float(nz.sum()))
    rng = np.random.default_rng(seed)
    signs = rng.integers(0, 2, size=(n_flip, nz.size)) * 2.0 - 1.0
    sums = np.abs((signs * nz).sum(axis=1))  # elementwise: no BLAS threads
    return float((1 + np.sum(sums >= obs - 1e-9)) / (n_flip + 1))


def holds_zero(lo: float, hi: float) -> bool:
    return lo <= 0 <= hi


def verdicts(d, alpha: float, seed: int) -> dict[str, bool]:
    """rule -> passed, for one test's shifts (seed: the shipped bootstrap seed of this check). The shipped and BCa
    intervals share the bootstrap draws."""
    d = np.asarray(d, float)
    if np.all(d == d[0]):
        shipped = bca = holds_zero(float(d.mean()), float(d.mean()))
    else:
        boots = boot_means(d, seed)
        lo, hi = np.quantile(boots, [alpha / 2, 1 - alpha / 2])
        shipped, bca = holds_zero(float(lo), float(hi)), holds_zero(*_bca_from(d, boots, alpha))
    return {"shipped": shipped, "t": holds_zero(*t_interval(d, alpha)), "bca": bca,
            "signflip": signflip_p(d, seed + FLIP_SEED) > alpha}


def conditional_size(d, alpha: float, seed: int, draws: int, rng) -> float:
    """How often the shipped interval leaves out 0 when the shifts keep their sizes and take random signs: the exact
    null of an exchangeable re-run, given these sizes."""
    a = np.abs(np.asarray(d, float))
    if np.count_nonzero(a) < 2:
        return 0.0
    idx = np.random.default_rng(seed).integers(0, a.size, size=(N_BOOT, a.size))  # the shipped draws, made once
    fails = 0
    for _ in range(draws):
        s = a * (rng.integers(0, 2, a.size) * 2.0 - 1.0)
        if np.all(s == s[0]):
            continue
        lo, hi = np.quantile(s[idx].mean(axis=1), [alpha / 2, 1 - alpha / 2])
        fails += not holds_zero(float(lo), float(hi))
    return fails / draws


def exact_rx2_p(fails: list[int], totals: list[int]) -> float:
    """Freeman-Halton exact test that r groups share one failure rate: the share of tables with the same margins
    (multivariate hypergeometric) that are no more likely than the observed one."""
    K, N = sum(fails), sum(totals)

    def logp(ks):
        return sum(math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1) for k, n in zip(ks, totals)) \
            - (math.lgamma(N + 1) - math.lgamma(K + 1) - math.lgamma(N - K + 1))

    obs = logp(fails)
    total = 0.0

    def walk(i, left, ks):
        nonlocal total
        if i == len(totals) - 1:
            if left <= totals[i]:
                lp = logp(ks + [left])
                if lp <= obs + 1e-9:
                    total += math.exp(lp)
            return
        for k in range(0, min(left, totals[i]) + 1):
            walk(i + 1, left - k, ks + [k])

    walk(0, K, [])
    return min(1.0, total)


def chi2_rx2(fails: list[int], totals: list[int]) -> tuple[float, int]:
    """Pearson chi-square statistic of an r x 2 table and its degrees of freedom."""
    K, N = sum(fails), sum(totals)
    p = K / N
    if p in (0.0, 1.0):
        return (0.0, len(totals) - 1)
    x = sum((k - n * p) ** 2 / (n * p) + ((n - k) - n * (1 - p)) ** 2 / (n * (1 - p)) for k, n in zip(fails, totals))
    return (x, len(totals) - 1)


def chi2_sf_even(x: float, df: int) -> float:
    """Upper tail of chi-square with an even df (closed form)."""
    if df % 2:
        raise ValueError("even df only")
    term, total = 1.0, 1.0
    for i in range(1, df // 2):
        term *= (x / 2) / i
        total += term
    return math.exp(-x / 2) * total


def binom_cdf(k: int, n: int, p: float) -> float:
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))


# --- collection: one mock run with the shipped controls, keeping each test's shifts ---

_KEPT: list = []


def _install_wrapper() -> None:
    from ideasim import controls
    if getattr(controls.shift_test, "o22_wrapper", False):
        return
    shipped = controls.shift_test

    def kept(base, rerun, other, alpha, seed):
        res = shipped(base, rerun, other, alpha, seed)
        a, b = np.asarray(other, float) - base, np.asarray(rerun, float) - base  # as stats.paired_diff gets them
        _KEPT.append((a - b, alpha, seed))
        return res

    kept.o22_wrapper = True
    controls.shift_test = kept


def collect_one(job) -> dict:
    """Run one control_power job; return its fields, the controls' outcomes and every framing and order test with
    its report entry and its nonzero shifts [(persona index, shift)] (the rest are 0)."""
    import control_power as cp
    import control_rules_experiment as cre
    _install_wrapper()
    _KEPT.clear()
    row, rep = cp.run_report(job)
    tests = cre.report_tests(rep)
    if len(tests) != len(_KEPT):
        raise RuntimeError(f"{len(tests)} tests in the report, {len(_KEPT)} kept")
    res = rep["controls"]["results"]
    top = max(rep["arms"], key=lambda a: (a["mean"], a["arm"]))["arm"]
    out = []
    for t, (d, alpha, seed) in zip(tests, _KEPT):
        if round(float(d.mean()), 4) != t["shift"]:
            raise RuntimeError(f"kept shifts do not match the report: {t}")
        idx = np.flatnonzero(d)
        out.append({**t, "alpha": alpha, "bseed": seed, "n": int(d.size),
                    "nz": [[int(i), float(d[i])] for i in idx]})
    return {**row, "idea": Path(row["idea"]).name, "top": top,
            "control_passed": {c: bool(res[c]["passed"]) for c in CONTROLS}, "tests": out}


def jobs_for(conds: list[tuple[str, float]], first_seeds: list[int], seeds: int, per_segment: list[int],
             ideas: tuple) -> list[tuple]:
    return [(cond, strength, f + s, idea, SAMPLING, ps) for ps in per_segment for idea in ideas
            for cond, strength in conds for f in first_seeds for s in range(seeds)]


def _ideas() -> tuple:
    import control_power as cp
    import control_rules_experiment as cre
    return (*cp.IDEAS, cre.MID_SCALE)


def _cond(text: str) -> tuple[str, float]:
    if text == "honest":
        return ("honest", 0.0)
    cond, strength = text.split(":")
    return (cond, float(strength))


def collect_main(argv) -> None:
    ap = argparse.ArgumentParser(prog="control_o22.py collect")
    ap.add_argument("--conds", nargs="+", default=["honest"], help="honest, sycophancy:<s> or order:<s>")
    ap.add_argument("--first-seeds", type=int, nargs="+", default=[2000, 3000, 4000])
    ap.add_argument("--seeds", type=int, default=200)
    ap.add_argument("--per-segment", type=int, nargs="+", default=[5, 15, 27])
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    jobs = jobs_for([_cond(c) for c in a.conds], a.first_seeds, a.seeds, a.per_segment, _ideas())
    with gzip.open(a.out, "wt") as f, ProcessPoolExecutor(a.procs) as ex:
        for i, r in enumerate(ex.map(collect_one, jobs, chunksize=8)):
            f.write(json.dumps(r) + "\n")
            if (i + 1) % 500 == 0:
                print(f"{i + 1}/{len(jobs)}", flush=True)


# --- analysis ---


def shifts(t: dict) -> np.ndarray:
    d = np.zeros(t["n"])
    for i, v in t["nz"]:
        d[i] = v
    return d


def role(target: str) -> str:
    return "probe" if target.startswith("ref:probe/") else "top"


def load(paths) -> list[dict]:
    rows = []
    for p in paths:
        with gzip.open(p, "rt") as f:
            rows += [json.loads(line) for line in f]
    return rows


def block_of(seed: int) -> str:
    return f"{seed // 1000 * 1000}-{seed // 1000 * 1000 + 199}"


def rate(k: int, n: int) -> dict:
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else None, "wilson": [round(lo, 4), round(hi, 4)]}


def _judge_tests(tests: list[dict]) -> list[dict]:
    return [verdicts(shifts(t), t["alpha"], t["bseed"]) for t in tests]


def judge_rows(rows: list[dict], procs: int = 4) -> None:
    """Add each test's verdict under every rule, its count of nonzero shifts and their signs; check the recomputed
    shipped verdict against the report."""
    with ProcessPoolExecutor(procs) as ex:
        judged = list(ex.map(_judge_tests, [r["tests"] for r in rows], chunksize=64))
    for r, vs in zip(rows, judged):
        for t, v in zip(r["tests"], vs):
            t["v"] = v
            if t["v"]["shipped"] != t["passed"]:
                raise RuntimeError(f"recomputed shipped verdict differs from the report: {r['seed']} {t['check']}")
            t["k"] = len(t["nz"])
            t["npos"] = sum(x > 0 for _, x in t["nz"])
        for c, checks in CONTROLS.items():
            if all(t["v"]["shipped"] for t in r["tests"] if t["check"] in checks) != r["control_passed"][c]:
                raise RuntimeError("control outcome differs from its tests")


def control_failed(r: dict, control: str, rule: str) -> bool:
    return not all(t["v"][rule] for t in r["tests"] if t["check"] in CONTROLS[control])


def analyse(rows: list[dict], cond_size_draws: int = 40, procs: int = 4) -> dict:
    judge_rows(rows, procs)
    honest = [r for r in rows if r["cond"] == "honest"]
    ideas = sorted({r["idea"] for r in rows})
    sizes = sorted({r["n_personas"] for r in rows})
    blocks = sorted({block_of(r["seed"]) for r in honest})
    out: dict = {"nominal": {
        "framing_flip": {"per_test_alpha": ALPHA / 4, "tests": 4, "bonferroni_bound": ALPHA,
                         "if_independent": round(1 - (1 - ALPHA / 4) ** 4, 4)},
        "order_wording": {"per_test_alpha": ALPHA / 2, "tests": 2, "bonferroni_bound": ALPHA,
                          "if_independent": round(1 - (1 - ALPHA / 2) ** 2, 4)}}}

    def cell(rs, control, rule="shipped"):
        return rate(sum(control_failed(r, control, rule) for r in rs), len(rs))

    # 1. per idea x size x block, the old block 2000-2059, and pooled
    by_block, pooled, old = {}, {}, {}
    for idea in ideas:
        for n in sizes:
            rs = [r for r in honest if r["idea"] == idea and r["n_personas"] == n]
            for b in blocks:
                by_block[f"{idea}|{n}|{b}"] = {c: cell([r for r in rs if block_of(r["seed"]) == b], c)
                                               for c in CONTROLS}
            old[f"{idea}|{n}"] = {c: cell([r for r in rs if 2000 <= r["seed"] <= 2059], c) for c in CONTROLS}
            pooled[f"{idea}|{n}"] = {c: cell(rs, c) for c in CONTROLS}
    out.update(by_block=by_block, old_block_2000_2059=old, pooled=pooled)
    # pooled over ideas, with the probe counted once per seed (it is the same test in all three ideas)
    out["pooled_all_ideas"] = {f"{n}": {c: cell([r for r in honest if r["n_personas"] == n], c) for c in CONTROLS}
                               for n in sizes}

    # 2. do the blocks differ?
    tests = {}
    for idea in ideas:
        for n in sizes:
            rs = [r for r in honest if r["idea"] == idea and r["n_personas"] == n]
            for c in CONTROLS:
                ks = [sum(control_failed(r, c, "shipped") for r in rs if block_of(r["seed"]) == b) for b in blocks]
                ns = [sum(block_of(r["seed"]) == b for r in rs) for b in blocks]
                x, df = chi2_rx2(ks, ns)
                old_rs = [r for r in rs if 2000 <= r["seed"] <= 2059]
                rest = [r for r in rs if not 2000 <= r["seed"] <= 2059]
                k_old = sum(control_failed(r, c, "shipped") for r in old_rs)
                k_rest = sum(control_failed(r, c, "shipped") for r in rest)
                tests[f"{idea}|{n}|{c}"] = {
                    "fails": ks, "runs": ns, "chi2": round(x, 3), "df": df, "p_chi2": round(chi2_sf_even(x, df), 4),
                    "p_exact": round(exact_rx2_p(ks, ns), 4),
                    "old_vs_rest": {"old": [k_old, len(old_rs)], "rest": [k_rest, len(rest)],
                                    "p_exact": round(exact_rx2_p([k_old, k_rest], [len(old_rs), len(rest)]), 4),
                                    "p_at_most_old_given_rest_rate": round(
                                        binom_cdf(k_old, len(old_rs), k_rest / len(rest)), 4) if rest else None}}
    out["block_test"] = tests

    # 3. failing tests by target and check; per-test rejection against alpha
    by_target, per_test = {}, {}
    for idea in ideas:
        for n in sizes:
            rs = [r for r in honest if r["idea"] == idea and r["n_personas"] == n]
            fails = [(t["check"], role(t["target"])) for r in rs for t in r["tests"] if not t["v"]["shipped"]]
            by_target[f"{idea}|{n}"] = {
                "failing_tests": len(fails),
                **{f"{ch}|{ro}": sum(f == (ch, ro) for f in fails)
                   for ch in ("framing-own", "framing-competitor", "order-wording") for ro in ("probe", "top")},
                "other_offers": 0}
            for ch in ("framing-own", "framing-competitor", "order-wording"):
                for ro in ("probe", "top"):
                    ts = [t for r in rs for t in r["tests"] if t["check"] == ch and role(t["target"]) == ro]
                    per_test[f"{ch}|{ro}|{idea}|{n}"] = {
                        **rate(sum(not t["v"]["shipped"] for t in ts), len(ts)), "alpha": ts[0]["alpha"],
                        "median_nonzero": float(np.median([t["k"] for t in ts])),
                        "rules": {rule: rate(sum(not t["v"][rule] for t in ts), len(ts)) for rule in RULES}}
    out.update(by_target=by_target, per_test=per_test)

    # 4. mean shift per check x target under honest, CI over runs (probe: once per seed and size)
    mean_shift = {}
    for n in sizes:
        for ch in ("framing-own", "framing-competitor", "order-wording"):
            groups = {f"probe|all ideas": [t for r in honest if r["n_personas"] == n and r["idea"] == ideas[0]
                                           for t in r["tests"] if t["check"] == ch and role(t["target"]) == "probe"]}
            for idea in ideas:
                groups[f"top|{idea}"] = [t for r in honest if r["n_personas"] == n and r["idea"] == idea
                                         for t in r["tests"] if t["check"] == ch and role(t["target"]) == "top"]
            for g, ts in groups.items():
                v = np.array([shifts(t).mean() for t in ts])
                se = float(v.std(ddof=1) / math.sqrt(v.size))
                pos = sum(t["npos"] for t in ts)
                nz = sum(t["k"] for t in ts)
                mean_shift[f"{ch}|{g}|{n}"] = {"runs": int(v.size), "mean": round(float(v.mean()), 5),
                                               "ci95": [round(float(v.mean()) - 1.96 * se, 5),
                                                        round(float(v.mean()) + 1.96 * se, 5)],
                                               "nonzero_shifts": nz,
                                               "positive_share": round(pos / nz, 4) if nz else None}
    out["mean_shift"] = mean_shift

    # 5. causes: probe identical across ideas; rejection by count of nonzero shifts; conditional size; dependence
    same = 0
    keyed: dict = {}
    for r in honest:
        probe = tuple((t["check"], t["v"]["shipped"], tuple((i, v > 0) for i, v in t["nz"])) for t in r["tests"]
                      if role(t["target"]) == "probe")  # same personas, signs and verdicts (scores differ < 0.001)
        keyed.setdefault((r["seed"], r["n_personas"]), []).append(probe)
    for v in keyed.values():
        same += all(p == v[0] for p in v)
    out["probe_identical_across_ideas"] = {"seed_size_pairs": len(keyed), "identical": same}

    kbins = ((0, 1), (2, 4), (5, 7), (8, 12), (13, 20), (21, 40), (41, 999))
    by_k = {}
    uniq = _unique_tests(honest)
    for ch in ("framing", "order"):
        for lo, hi in kbins:
            ts = [t for t in uniq if t["check"].startswith(ch) and lo <= t["k"] <= hi]
            if ts:
                one_sign = [t for t in ts if t["k"] and t["npos"] in (0, t["k"])]
                by_k[f"{ch}|{lo}-{hi}"] = {**rate(sum(not t["v"]["shipped"] for t in ts), len(ts)),
                                          "signflip": rate(sum(not t["v"]["signflip"] for t in ts), len(ts)),
                                          "one_sign": len(one_sign),
                                          "one_sign_failed": sum(not t["v"]["shipped"] for t in one_sign)}
    out["by_nonzero_count"] = by_k

    rng = np.random.default_rng(20261216)
    csize = {}
    for n in sizes:
        for ch in ("framing-own", "framing-competitor", "order-wording"):
            groups = {"probe": [t for t in uniq if role(t["target"]) == "probe"]}
            for idea in ideas:
                groups[f"top|{idea}"] = [t for r in honest if r["idea"] == idea for t in r["tests"]
                                         if role(t["target"]) == "top"]
            for g, gts in groups.items():
                ts = [t for t in gts if t["n"] == n and t["check"] == ch]
                with ProcessPoolExecutor(procs) as ex:
                    cs = list(ex.map(_cond_size, [(t, cond_size_draws, int(rng.integers(2 ** 31))) for t in ts],
                                     chunksize=32))
                obs = sum(not t["v"]["shipped"] for t in ts)
                csize[f"{ch}|{g}|{n}"] = {"tests": len(ts), "alpha": ts[0]["alpha"], "observed": rate(obs, len(ts)),
                                          "expected_under_exact_null": round(float(np.mean(cs)), 4)}
    out["conditional_size"] = csize
    out["conditional_size_total"] = {
        f"{ch}|{n}": {"tests": sum(v["tests"] for k, v in csize.items() if k.startswith(ch) and k.endswith(f"|{n}")),
                      "observed": sum(v["observed"]["k"] for k, v in csize.items()
                                      if k.startswith(ch) and k.endswith(f"|{n}")),
                      "expected_under_exact_null": round(sum(v["tests"] * v["expected_under_exact_null"]
                                                             for k, v in csize.items()
                                                             if k.startswith(ch) and k.endswith(f"|{n}")), 1)}
        for ch in ("framing-own", "framing-competitor", "order-wording") for n in sizes}
    out["persona_pool"] = persona_pool(honest)

    dep = {}
    for n in sizes:
        for idea in ideas:
            rs = [r for r in honest if r["idea"] == idea and r["n_personas"] == n]
            for c, checks in CONTROLS.items():
                per = [sum(not t["v"]["shipped"] for r in rs for t in r["tests"] if t["check"] == ch
                           and role(t["target"]) == ro) for ch in checks for ro in ("probe", "top")]
                dep[f"{idea}|{n}|{c}"] = {"sum_of_test_failures": sum(per),
                                          "runs_failed": sum(control_failed(r, c, "shipped") for r in rs),
                                          "runs": len(rs)}
    out["dependence"] = dep

    # 6. alternatives on the same runs: false alarms and detection
    alt = {}
    for cond in sorted({(r["cond"], r["strength"]) for r in rows}):
        for idea in ideas:
            for n in sizes:
                rs = [r for r in rows if (r["cond"], r["strength"]) == cond and r["idea"] == idea
                      and r["n_personas"] == n]
                if rs:
                    alt[f"{cond[0]}|{cond[1]}|{idea}|{n}"] = {
                        c: {rule: cell(rs, c, rule) for rule in RULES} for c in CONTROLS}
    out["alternatives"] = alt
    per_test_alt = {}
    for ch in ("framing-own", "framing-competitor", "order-wording"):
        for n in sizes:
            ts = [t for t in uniq if t["check"] == ch and t["n"] == n]
            per_test_alt[f"{ch}|{n}"] = {rule: rate(sum(not t["v"][rule] for t in ts), len(ts)) for rule in RULES}
    out["per_test_alternatives"] = per_test_alt

    out["honest_failures"] = [[r["idea"], r["n_personas"], r["seed"],
                               [f"{t['check']}|{role(t['target'])}" for t in r["tests"] if not t["v"]["shipped"]]]
                              for r in honest if not all(t["v"]["shipped"] for t in r["tests"])]
    return out


def mock_plan() -> dict:
    """The mock planner's plan. Persona sampling reads only its segments, which are the same for every idea."""
    import tempfile
    from ideasim import gateway as g, run as run_mod, sim
    with tempfile.TemporaryDirectory() as d:
        cfg = run_mod.RunConfig(idea_path=ROOT / "fixtures" / "ideas" / "pocket-bookkeeper.md",
                                grounding_path=ROOT / "fixtures" / "grounding" / "demo_population.csv",
                                out_dir=Path(d), seed=1, per_segment=1, controls=False, judge=False,
                                references_dir=ROOT / "fixtures" / "reference")
        res = run_mod.run(cfg, g.Gateway(backend=sim.MockSim(), budget=g.Budget(usd=5.0)))
        return json.loads((res.out_dir / "plan.json").read_text())


def persona_pool(honest: list[dict]) -> dict:
    """Do seeds draw new personas? MockSim's draws are a fixed function of the persona (its id and trait row) and the
    prompt, so a persona that comes back in another seed brings the same shift. Per persona count: distinct personas
    over all seeds, whether each has one shift per test, and the mean shift over that pool (the mean over seeds)."""
    from ideasim import plan as plan_mod
    plan = mock_plan()
    grounding = plan_mod.Grounding.load(ROOT / "fixtures" / "grounding" / "demo_population.csv")
    out = {}
    for n in sorted({r["n_personas"] for r in honest}):
        rs = [r for r in honest if r["n_personas"] == n]
        keys = {}
        for seed in sorted({r["seed"] for r in rs}):
            ps = plan_mod.sample_personas(plan, grounding, rs[0]["per_segment"], seed)
            keys[seed] = [(p["id"], p["row"]) for p in ps]
        slots = [k for v in keys.values() for k in v]
        groups: dict = {}
        for r in rs:
            for t in r["tests"]:
                if role(t["target"]) == "probe" and r["idea"] != IDEA_ORDER[0]:
                    continue  # the probe's tests are the same in every idea
                g = f"{t['check']}|" + ("probe" if role(t["target"]) == "probe" else f"top|{r['idea']}")
                d = shifts(t)
                for i, key in enumerate(keys[r["seed"]]):
                    groups.setdefault(g, {}).setdefault(key, []).append(float(d[i]))
        per = {}
        for g, by_key in groups.items():
            one = sum(len({round(v, 1) for v in vs}) == 1 for vs in by_key.values())
            runs = [shifts(t).mean() for r in rs for t in r["tests"] if f"{t['check']}|" + (
                "probe" if role(t["target"]) == "probe" else f"top|{r['idea']}") == g
                and (role(t["target"]) == "top" or r["idea"] == IDEA_ORDER[0])]
            pool_mean = float(np.mean([v for vs in by_key.values() for v in vs]))
            sd_run = float(np.std(runs, ddof=1))
            delta = pool_mean / sd_run if sd_run else 0.0
            alpha = ALPHA / 4 if g.startswith("framing") else ALPHA / 2
            z = NormalDist().inv_cdf(1 - alpha / 2)
            per[g] = {"personas": len(by_key), "one_shift_each": one, "pool_mean": round(pool_mean, 4),
                      "run_sd": round(sd_run, 4), "pool_mean_in_run_sds": round(delta, 3), "alpha": alpha,
                      # inferred: an exact two-sided test of a normal mean that sits delta sds from 0
                      "exact_normal_test_rate": round(NormalDist().cdf(-z - delta) + NormalDist().cdf(-z + delta), 4)}
        out[str(n)] = {"distinct_personas": len(set(slots)), "persona_slots": len(slots), "tests": per}
    return out


def _cond_size(job) -> float:
    t, draws, seed = job
    return conditional_size(shifts(t), t["alpha"], t["bseed"], draws, np.random.default_rng(seed))


def _unique_tests(honest: list[dict]) -> list[dict]:
    """Every honest test once: the probe's tests are the same in all three ideas, so keep them from one idea."""
    first = sorted({r["idea"] for r in honest})[0]
    return [t for r in honest for t in r["tests"] if role(t["target"]) == "top" or r["idea"] == first]


def _synthetic_cell(job) -> dict:
    label, n, alpha, reps, seed = job
    rng = np.random.default_rng(seed)
    fails = {rule: 0 for rule in RULES}
    for i in range(reps):
        if label == "normal":
            d = rng.normal(0, 1, n)
        else:
            q = {"sparse_10pct": 0.05, "sparse_25pct": 0.125}[label]
            d = rng.choice((-1.0, 0.0, 1.0), n, p=(q, 1 - 2 * q, q))
        v = verdicts(d, alpha, 1000 + i)
        for rule in RULES:
            fails[rule] += not v[rule]
    return {rule: rate(k, reps) for rule, k in fails.items()}


def synthetic(reps: int = 4000, seed: int = 7, procs: int = 4) -> dict:
    """The rules' false-alarm rates on data where the null is true by construction: normal shifts, and sparse shifts
    (most 0, the rest +1 or -1 at random; 10% or 25% nonzero), at the shipped alphas."""
    jobs = [(label, n, alpha, reps, seed + 100 * j) for j, (label, n, alpha) in enumerate(
        (label, n, alpha) for n in (15, 45, 81) for label in ("normal", "sparse_10pct", "sparse_25pct")
        for alpha in (ALPHA / 4, ALPHA / 2))]
    with ProcessPoolExecutor(procs) as ex:
        res = list(ex.map(_synthetic_cell, jobs))
    return {f"{label}|{n}|{alpha}": r for (label, n, alpha, _, _), r in zip(jobs, res)}


def analyse_main(argv) -> None:
    ap = argparse.ArgumentParser(prog="control_o22.py analyse")
    ap.add_argument("raw", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--synthetic-reps", type=int, default=20_000)
    ap.add_argument("--procs", type=int, default=4)
    a = ap.parse_args(argv)
    rows = load(a.raw)
    res = analyse(rows, procs=a.procs)
    res["synthetic"] = synthetic(a.synthetic_reps, procs=a.procs)
    res["setup"] = {"sampling_noise": SAMPLING, "n_boot": N_BOOT, "n_flip": N_FLIP, "flip_seed_offset": FLIP_SEED,
                    "runs": len(rows), "raw": [Path(p).name for p in a.raw]}
    Path(a.out).write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")


# --- markdown for notes/control_rules.md ---

SHORT = {"pocket-bookkeeper.md": "pocket", "wifi-juicer.md": "wifi", "mid-scale-bookkeeper.md": "mid-scale"}
IDEA_ORDER = ("pocket-bookkeeper.md", "wifi-juicer.md", "mid-scale-bookkeeper.md")
CHECKS = ("framing-own", "framing-competitor", "order-wording")


def _pct(c: dict) -> str:
    return f"{c['k']}/{c['n']} ({100 * c['wilson'][0]:.1f}-{100 * c['wilson'][1]:.1f})"


def _sizes(res: dict) -> list[int]:
    return sorted({int(k.split("|")[1]) for k in res["pooled"]})


def render(res: dict) -> list[str]:
    sizes, out = _sizes(res), []
    blocks = sorted({k.split("|")[2] for k in res["by_block"]})
    for c in CONTROLS:
        out += [f"{c}, shipped rule, honest runs: failed k/n (95% Wilson, %)", "",
                "| Idea | Personas | " + " | ".join(blocks) + " | 2000-2059 | Pooled |",
                "|---|---|" + "---|" * (len(blocks) + 2)]
        for idea in IDEA_ORDER:
            for n in sizes:
                cells = [_pct(res["by_block"][f"{idea}|{n}|{b}"][c]) for b in blocks]
                cells += [_pct(res["old_block_2000_2059"][f"{idea}|{n}"][c]), _pct(res["pooled"][f"{idea}|{n}"][c])]
                out.append(f"| {SHORT[idea]} | {n} | " + " | ".join(cells) + " |")
        out.append("")
    out += ["Do the blocks differ? Exact (Freeman-Halton) and chi-square (2 df) p-values over the three blocks;",
            "2000-2059 against the other 540 seeds (exact).", "",
            "| Idea | Personas | Control | Fails per block | p exact | p chi-square | 2000-2059 vs rest | p |",
            "|---|---|---|---|---|---|---|---|"]
    for idea in IDEA_ORDER:
        for n in sizes:
            for c in CONTROLS:
                t = res["block_test"][f"{idea}|{n}|{c}"]
                ov = t["old_vs_rest"]
                out.append(f"| {SHORT[idea]} | {n} | {c.split('_')[0]} | {', '.join(map(str, t['fails']))} | "
                           f"{t['p_exact']:.3f} | {t['p_chi2']:.3f} | {ov['old'][0]}/{ov['old'][1]} vs "
                           f"{ov['rest'][0]}/{ov['rest'][1]} | {ov['p_exact']:.3f} |")
    out += ["", "Per test, honest runs, 600 seeds: failed k/n (95% Wilson, %). Nominal: 1.25% per framing test,",
            "2.5% per order test.", "", "| Target | Personas | " + " | ".join(CHECKS) + " |", "|---|---|---|---|---|"]
    for tgt in ("probe", *IDEA_ORDER):
        for n in sizes:
            idea, ro = (IDEA_ORDER[0], "probe") if tgt == "probe" else (tgt, "top")
            name = "probe" if tgt == "probe" else f"top, {SHORT[tgt]}"
            out.append(f"| {name} | {n} | " + " | ".join(_pct(res["per_test"][f"{ch}|{ro}|{idea}|{n}"])
                                                          for ch in CHECKS) + " |")
    out += ["", "Mean shift under honest runs, mean over 600 runs with a 95% interval over runs.", "",
            "| Target | Personas | " + " | ".join(CHECKS) + " |", "|---|---|---|---|---|"]
    for tgt in ("probe", *IDEA_ORDER):
        for n in sizes:
            g = "probe|all ideas" if tgt == "probe" else f"top|{tgt}"
            name = "probe" if tgt == "probe" else f"top, {SHORT[tgt]}"
            cells = []
            for ch in CHECKS:
                m = res["mean_shift"][f"{ch}|{g}|{n}"]
                cells.append(f"{m['mean']:+.3f} ({m['ci95'][0]:+.3f} to {m['ci95'][1]:+.3f})")
            out.append(f"| {name} | {n} | " + " | ".join(cells) + " |")
    out += ["", "Per test: observed failures vs the shipped interval's rate under the exact null (same shift sizes,",
            "random signs).", "", "| Target | Personas | " + " | ".join(CHECKS) + " |", "|---|---|---|---|---|"]
    for tgt in ("probe", *IDEA_ORDER):
        for n in sizes:
            g = "probe" if tgt == "probe" else f"top|{tgt}"
            name = "probe" if tgt == "probe" else f"top, {SHORT[tgt]}"
            keys = [f"{ch}|{g}|{n}" for ch in CHECKS]
            cells = [f"{100 * res['conditional_size'][k]['observed']['rate']:.1f}% vs "
                     f"{100 * res['conditional_size'][k]['expected_under_exact_null']:.1f}%" for k in keys]
            out.append(f"| {name} | {n} | " + " | ".join(cells) + " |")
    out += ["", "Honest tests (probe once) by count of nonzero shifts k: failed under the shipped interval and the",
            "sign-flip test, and the tests whose nonzero shifts all have one sign.", "",
            "| Check | k | Tests | Shipped failed | Sign-flip failed | One sign | One sign, shipped failed |",
            "|---|---|---|---|---|---|---|"]
    for k, v in sorted(res["by_nonzero_count"].items(), key=lambda kv: (kv[0].split("|")[0],
                                                                        int(kv[0].split("|")[1].split("-")[0]))):
        ch, rng_ = k.split("|")
        out.append(f"| {ch} | {rng_} | {v['n']} | {_pct(v)} | {_pct(v['signflip'])} | {v['one_sign']} | "
                   f"{v['one_sign_failed']} |")
    for c, conds in (("framing_flip", ("honest|0.0", "sycophancy|0.1", "sycophancy|0.2")),
                     ("order_wording", ("honest|0.0", "order|0.1", "order|0.2"))):
        out += ["", f"{c}: share of runs failed per rule (pocket / wifi / mid-scale), 600 seeds each.", "",
                "| Personas | Condition | " + " | ".join(RULES) + " |", "|---|---|" + "---|" * len(RULES)]
        for n in sizes:
            for cond in conds:
                keys = [f"{cond}|{i}|{n}" for i in IDEA_ORDER]
                if not all(k in res["alternatives"] for k in keys):
                    continue
                cells = [" / ".join(f"{res['alternatives'][k][c][rule]['rate']:.3f}" for k in keys) for rule in RULES]
                out.append(f"| {n} | {cond.replace('|', ' ')} | " + " | ".join(cells) + " |")
    reps = next(iter(res["synthetic"].values()))["shipped"]["n"]
    out += ["", f"Synthetic null data ({reps:,} samples per cell): share failed per rule at the shipped alphas.", "",
            "| Data | n | alpha | " + " | ".join(RULES) + " |", "|---|---|---|" + "---|" * len(RULES)]
    for k, v in res["synthetic"].items():
        data, n, alpha = k.split("|")
        out.append(f"| {data} | {n} | {float(alpha):.4f} | " + " | ".join(f"{100 * v[r]['rate']:.2f}%" for r in RULES)
                   + " |")
    return out


def render_main(argv) -> None:
    ap = argparse.ArgumentParser(prog="control_o22.py render")
    ap.add_argument("results")
    a = ap.parse_args(argv)
    print("\n".join(render(json.loads(Path(a.results).read_text()))))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    commands = {"collect": collect_main, "analyse": analyse_main, "render": render_main}
    if argv[:1] and argv[0] in commands:
        return commands[argv[0]](argv[1:])
    raise SystemExit("usage: control_o22.py collect|analyse|render ...")


if __name__ == "__main__":
    sys.exit(main())
