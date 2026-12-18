"""O22: how often the shipped framing and order controls false-alarm on honest mock runs, and how often each candidate
interval rule fails on a null that the mock's fixed persona pool cannot skew.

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
    PYTHONPATH=$PWD/src:$PWD/scripts .venv/bin/python scripts/control_o22.py collect --first-seeds 5000 6000 \
        --out <scratch>/o22_honest_b56.jsonl.gz
    PYTHONPATH=$PWD/src:$PWD/scripts .venv/bin/python scripts/control_o22.py collect --first-seeds 2000 3000 4000 \
        --conds sycophancy:0.1 sycophancy:0.2 order:0.1 order:0.2 --out <scratch>/o22_biased.jsonl.gz
    OPENBLAS_NUM_THREADS=1 PYTHONPATH=$PWD/src:$PWD/scripts .venv/bin/python scripts/control_o22.py analyse \
        <scratch>/o22_honest.jsonl.gz <scratch>/o22_honest_b56.jsonl.gz <scratch>/o22_biased.jsonl.gz \
        --out notes/control_rules_o22.json
    PYTHONPATH=$PWD/src:$PWD/scripts .venv/bin/python scripts/control_o22.py render notes/control_rules_o22.json

"analyse" counts false alarms per 200-seed block and pooled, with a t interval over the block rates, and tests whether
the blocks differ. It then measures each rule's size on the pool-free null: every honest test's shifts keep their
sizes and take random signs (POOL_FREE_DRAWS draws per test). That is the exact null of an exchangeable re-run given
these sizes, whatever the persona pool does. It recalibrates each rule's per-test alpha so that this size equals the
nominal alpha, and compares detection on the biased runs at the nominal and the recalibrated alphas. Last, it runs the
rules on synthetic null data. Set OPENBLAS_NUM_THREADS=1: with several processes, threaded BLAS slowed it more than
tenfold here.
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
from types import SimpleNamespace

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
STAT_RULES = ("shipped", "t", "signflip")  # the rules whose verdict is a cut of one statistic (recalibrated in C)
POOL_FREE_DRAWS = 50  # random sign draws per honest test on the pool-free null
POOL_FREE_SEED = 20261216
PERMS = 10_000  # seed shuffles between blocks for the joint block test
PERM_SEED = 20261217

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


def _tq(alpha: float, df: int) -> float:
    """t(1 - alpha/2, df), cached."""
    key = (round(alpha, 12), df)
    if key not in _TQ:
        _TQ[key] = t_quantile(1 - alpha / 2, df)
    return _TQ[key]


def t_interval(d, alpha: float) -> tuple[float, float]:
    """mean +/- t(1 - alpha/2, n - 1) x sd / sqrt(n); a constant sample gives [mean, mean], as the shipped code does."""
    d = np.asarray(d, float)
    m = float(d.mean())
    if np.all(d == d[0]):
        return (m, m)
    half = _tq(alpha, d.size - 1) * float(d.std(ddof=1)) / math.sqrt(d.size)
    return (m - half, m + half)


def abs_t(d) -> float:
    """|mean| / (sd / sqrt(n)): the t interval leaves out 0 exactly when this exceeds t(1 - alpha/2, n - 1). A constant
    sample gives inf, or 0 if it is all 0, as t_interval treats it."""
    d = np.asarray(d, float)
    m = float(d.mean())
    if np.all(d == d[0]):
        return 0.0 if m == 0 else math.inf
    return abs(m) / (float(d.std(ddof=1)) / math.sqrt(d.size))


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


def percentile_level(boots) -> float:
    """The shipped interval's attained level for these bootstrap means: at alpha it leaves out 0 exactly when alpha is
    above this value (np.quantile's linear interpolation, solved for the level where a bound crosses 0). 0.0 when
    every mean is on one side of 0; inf when the interval holds 0 at every level."""
    b = np.sort(np.asarray(boots, float))
    last = b.size - 1
    m = int(np.searchsorted(b, 0.0, side="right"))  # means <= 0: the lower bound is > 0 past this position
    if m == 0:
        a_lo = 0.0
    elif m == b.size:
        a_lo = math.inf
    else:
        a_lo = 2 * ((m - 1) + (0.0 - b[m - 1]) / (b[m] - b[m - 1])) / last
    mp = int(np.searchsorted(b, 0.0, side="left"))  # means < 0: the upper bound is < 0 before this position
    if mp == 0:
        a_hi = math.inf
    elif mp == b.size:
        a_hi = 0.0
    else:
        a_hi = 2 * (1 - ((mp - 1) + (0.0 - b[mp - 1]) / (b[mp] - b[mp - 1])) / last)
    return float(min(a_lo, a_hi))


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


def judge(d, alpha: float, seed: int) -> tuple[dict[str, bool], dict[str, float]]:
    """rule -> passed for one test's shifts (seed: the shipped bootstrap seed of this check), and the statistic that
    each of shipped, t and signflip cuts: the shipped interval's attained level, |t| and the sign-flip p-value (see
    nominal_cut). The shipped and BCa intervals share the bootstrap draws."""
    d = np.asarray(d, float)
    m = float(d.mean())
    if np.all(d == d[0]):
        shipped = bca = holds_zero(m, m)
        level = 0.0 if m != 0 else math.inf
    else:
        boots = boot_means(d, seed)
        lo, hi = np.quantile(boots, [alpha / 2, 1 - alpha / 2])
        shipped, bca = holds_zero(float(lo), float(hi)), holds_zero(*_bca_from(d, boots, alpha))
        level = percentile_level(boots)
    p = signflip_p(d, seed + FLIP_SEED)
    return ({"shipped": shipped, "t": holds_zero(*t_interval(d, alpha)), "bca": bca, "signflip": p > alpha},
            {"shipped": level, "t": abs_t(d), "signflip": p})


def verdicts(d, alpha: float, seed: int) -> dict[str, bool]:
    """rule -> passed, for one test's shifts (seed: the shipped bootstrap seed of this check)."""
    return judge(d, alpha, seed)[0]


def nominal_cut(rule: str, alpha: float, n: int) -> float:
    """The cut of the rule's statistic that its test at alpha uses, for n personas (see fails_at)."""
    return _tq(alpha, n - 1) if rule == "t" else alpha


def fails_at(rule: str, stat, cut):
    """Whether the rule fails a test with this statistic at this cut: shipped fails when its attained level is below
    the cut (its alpha), t when |t| is above it, signflip when p is at or below it. Works on arrays too."""
    if rule == "shipped":
        return stat < cut
    if rule == "t":
        return stat > cut
    if rule == "signflip":
        return stat <= cut
    raise ValueError(rule)


def calibrate_cut(stats, rule: str, alpha: float) -> float:
    """The cut at which the rule fails at most a share alpha of these null statistics, and as many as it can."""
    s = np.sort(np.asarray(stats, float))
    k = int(math.floor(alpha * s.size + 1e-9))
    if rule == "t":
        return float(s[s.size - 1 - k])  # at most k statistics lie above the (k + 1)-th largest
    if rule == "shipped":
        return float(s[k])  # at most k lie below the (k + 1)-th smallest
    below = s[s < s[k]]  # signflip: the largest p-value under the (k + 1)-th smallest; at most k are <= it
    return float(below[-1]) if below.size else 0.0


def cut_to_alpha(rule: str, cut: float, n: int) -> float:
    """The per-test alpha a cut means: itself for shipped and signflip, 2 x P(T > cut) with n - 1 df for t."""
    return 2 * (1 - _t_cdf(cut, n - 1)) if rule == "t" else cut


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


def pool_free_test(job) -> dict:
    """One honest test on the pool-free null: its shifts keep their sizes and take random signs, `draws` times. Returns
    each rule's failures per draw at the test's alpha, the statistics for recalibration, and how many draws' verdicts
    disagree with their statistics (must be 0). The shipped and BCa intervals use the run's bootstrap draws, as
    shipped. The sign-flip test compares each draw with one fixed set of N_FLIP flips of the same sizes, made with the
    run's flip seed: a valid randomization test, since a draw and the flips are exchangeable."""
    a, alpha, bseed, draws, seed = job
    a = np.abs(np.asarray(a, float))
    n = a.size
    fail = {rule: np.zeros(draws, bool) for rule in RULES}
    stat = {"shipped": np.full(draws, math.inf), "t": np.zeros(draws), "signflip": np.ones(draws)}
    nz = a != 0
    if not nz.any():
        return {"fail": fail, "stat": stat, "mismatch": 0}  # all shifts 0: every rule passes every draw
    rng = np.random.default_rng(seed)
    idx = np.random.default_rng(bseed).integers(0, n, size=(N_BOOT, n))
    flips = np.random.default_rng(bseed + FLIP_SEED).integers(0, 2, size=(N_FLIP, int(nz.sum()))) * 2.0 - 1.0
    ref = np.sort(np.abs((flips * a[nz]).sum(axis=1)))
    tq = _tq(alpha, n - 1)
    mismatch = 0
    for j in range(draws):
        s = a * (rng.integers(0, 2, n) * 2.0 - 1.0)
        m = float(s.mean())
        if np.all(s == s[0]):
            ok_ship = ok_bca = holds_zero(m, m)
            stat["shipped"][j] = 0.0 if m != 0 else math.inf
        else:
            boots = s[idx].mean(axis=1)
            lo, hi = np.quantile(boots, [alpha / 2, 1 - alpha / 2])
            ok_ship, ok_bca = holds_zero(float(lo), float(hi)), holds_zero(*_bca_from(s, boots, alpha))
            stat["shipped"][j] = percentile_level(boots)
        ok_t = holds_zero(*t_interval(s, alpha))
        stat["t"][j] = abs_t(s)
        obs = abs(float(s[nz].sum()))
        stat["signflip"][j] = (1 + ref.size - int(np.searchsorted(ref, obs - 1e-9, side="left"))) / (N_FLIP + 1)
        ok_flip = stat["signflip"][j] > alpha
        for rule, ok in (("shipped", ok_ship), ("t", ok_t), ("bca", ok_bca), ("signflip", ok_flip)):
            fail[rule][j] = not ok
        mismatch += (bool(fails_at("shipped", stat["shipped"][j], alpha)) != (not ok_ship)) + \
            (bool(fails_at("t", stat["t"][j], tq)) != (not ok_t))
    return {"fail": fail, "stat": stat, "mismatch": mismatch}


def exact_rx2_p(fails: list[int], totals: list[int]) -> float:
    """Freeman-Halton exact test that r groups share one failure rate: the share of tables with the same margins
    (multivariate hypergeometric) that are no more likely than the observed one. Enumerates every table; the last
    two groups are done as one vector."""
    K, N, r = sum(fails), sum(totals), len(totals)
    lc = [np.array([math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1) for k in range(n + 1)])
          for n in totals]
    base = math.lgamma(N + 1) - math.lgamma(K + 1) - math.lgamma(N - K + 1)
    obs = sum(lc[i][k] for i, k in enumerate(fails)) - base
    total = 0.0
    if r < 2:
        return 1.0

    def walk(i, left, acc):
        nonlocal total
        if i == r - 2:
            ks = np.arange(max(0, left - totals[i + 1]), min(left, totals[i]) + 1)
            if ks.size:
                lp = acc + lc[i][ks] + lc[i + 1][left - ks] - base
                total += float(np.exp(lp[lp <= obs + 1e-9]).sum())
            return
        for k in range(0, min(left, totals[i]) + 1):
            walk(i + 1, left - k, acc + lc[i][k])

    walk(0, K, 0.0)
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


def mcnemar_p(b: int, c: int) -> float:
    """Exact two-sided McNemar test: of the b + c runs where two rules disagree, is the split b : c even?"""
    m = b + c
    if m == 0:
        return 1.0
    tail = sum(math.exp(math.lgamma(m + 1) - math.lgamma(i + 1) - math.lgamma(m - i + 1) - m * math.log(2))
               for i in range(min(b, c) + 1))
    return min(1.0, 2 * tail)


def block_chi2(F: np.ndarray, labels: np.ndarray, blocks: int) -> np.ndarray:
    """Pearson's r x 2 chi-square of failures by block, summed over the columns of F (seeds x columns, 0 or 1), for
    each row of labels (shuffles x seeds, the block of each seed). Columns that never or always fail are left out."""
    F = F[:, (F.sum(0) > 0) & (F.sum(0) < F.shape[0])].astype(float)
    labels = np.atleast_2d(labels)
    if F.shape[1] == 0:
        return np.zeros(labels.shape[0])
    p = F.mean(0)
    onehot = (labels[:, :, None] == np.arange(blocks)).astype(float)  # shuffles x seeds x blocks
    k = np.einsum("psb,sg->pbg", onehot, F)
    e = onehot.sum(1)[:, :, None] * p
    return ((k - e) ** 2 / (e * (1 - p))).sum(axis=(1, 2))


def block_perm_test(F: np.ndarray, labels: np.ndarray, blocks: int, perms: int = PERMS, seed: int = PERM_SEED,
                    batch: int = 500) -> dict:
    """Do the blocks differ more than chance, allowing for links between columns? Seeds are shuffled between blocks
    (block sizes kept), each seed taking all its columns along, so columns that share seeds stay as linked as they
    are; the summed chi-square is set against its shuffled distribution. The same seed gives the same shuffles."""
    x = float(block_chi2(F, labels, blocks)[0])
    rng = np.random.default_rng(seed)
    sims = []
    for start in range(0, perms, batch):
        m = min(batch, perms - start)
        sims.append(block_chi2(F, rng.permuted(np.tile(labels, (m, 1)), axis=1), blocks))
    sim = np.concatenate(sims)
    cols = int(((F.sum(0) > 0) & (F.sum(0) < F.shape[0])).sum())
    df = cols * (blocks - 1)
    return {"columns": cols, "chi2": x, "df": df, "p_df": chi2_sf_even(x, df) if df and df % 2 == 0 else None,
            "p_perm": (1 + int((sim >= x - 1e-9).sum())) / (1 + perms), "perm_mean": float(sim.mean()),
            "perm_sd": float(sim.std()), "perms": perms}


def block_t_interval(fails: list[int], totals: list[int]) -> tuple[float, float, float]:
    """Mean of the block rates and its 95% t interval over blocks (df = blocks - 1), clipped to [0, 1]. It takes its
    width from the spread between blocks, so it allows for more spread than binomial; it is still conditional on
    whatever all blocks share."""
    r = np.array([k / n for k, n in zip(fails, totals)])
    m = float(r.mean())
    half = _tq(0.05, r.size - 1) * float(r.std(ddof=1)) / math.sqrt(r.size)
    return (m, max(0.0, m - half), min(1.0, m + half))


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


def control_of(check: str) -> str:
    return next(c for c, checks in CONTROLS.items() if check in checks)


def load(paths) -> list[dict]:
    rows = []
    for p in paths:
        with gzip.open(p, "rt") as f:
            rows += [json.loads(line) for line in f]
    return rows


def block_of(seed: int) -> str:
    return f"{seed // 1000 * 1000}-{seed // 1000 * 1000 + 199}"


def rate(k: int, n: int) -> dict:
    """Raw counts only: render computes each share and Wilson interval from k and n and rounds once."""
    return {"k": int(k), "n": int(n)}


def _map(fn, items: list, procs: int, chunksize: int = 1) -> list:
    if procs <= 1:
        return [fn(x) for x in items]
    with ProcessPoolExecutor(procs) as ex:
        return list(ex.map(fn, items, chunksize=chunksize))


def _judge_tests(tests: list[dict]) -> list[tuple[dict, dict]]:
    return [judge(shifts(t), t["alpha"], t["bseed"]) for t in tests]


def judge_rows(rows: list[dict], procs: int = 4) -> None:
    """Add each test's verdict under every rule (v), the statistics behind them (s), its count of nonzero shifts and
    their signs. Check the recomputed shipped verdict against the report, each control's outcome against its tests,
    and each verdict against its statistic."""
    judged = _map(_judge_tests, [r["tests"] for r in rows], procs, chunksize=64)
    for r, vs in zip(rows, judged):
        for t, (v, s) in zip(r["tests"], vs):
            t["v"], t["s"] = v, s
            if t["v"]["shipped"] != t["passed"]:
                raise RuntimeError(f"recomputed shipped verdict differs from the report: {r['seed']} {t['check']}")
            for rule in STAT_RULES:
                if bool(fails_at(rule, s[rule], nominal_cut(rule, t["alpha"], t["n"]))) == v[rule]:
                    raise RuntimeError(f"{rule} verdict differs from its statistic: {r['seed']} {t['check']}")
            t["k"] = len(t["nz"])
            t["npos"] = sum(x > 0 for _, x in t["nz"])
        for c, checks in CONTROLS.items():
            if all(t["v"]["shipped"] for t in r["tests"] if t["check"] in checks) != r["control_passed"][c]:
                raise RuntimeError("control outcome differs from its tests")


def control_failed(r: dict, control: str, rule: str) -> bool:
    return not all(t["v"][rule] for t in r["tests"] if t["check"] in CONTROLS[control])


def control_failed_at(r: dict, control: str, rule: str, cuts: dict) -> bool:
    """Whether the control fails under the rule with each test at its check's recalibrated cut."""
    return any(bool(fails_at(rule, t["s"][rule], cuts[f"{t['check']}|{r['n_personas']}"][rule]["cut"]))
               for t in r["tests"] if t["check"] in CONTROLS[control])


def nominal_split(targets: int = 2) -> dict:
    """Each control's per-test alpha and number of tests with `targets` targets (the top offer and the one probe), read
    from src/ideasim/controls.py: its framing_flip and order_wording run on constant scores while a stand-in for
    shift_test records the alpha each test gets."""
    from ideasim import controls
    personas = [{"id": "a"}, {"id": "b"}]

    def ask(label, offers, **kw):
        return {(p["id"], k): {"_score": 3.0} for p in personas for k in offers}

    ctx = SimpleNamespace(personas=personas, cfg=SimpleNamespace(seed=0), ask=ask)
    tg = {f"target-{i}": ("offer", np.full(len(personas), 3.0)) for i in range(targets)}
    shipped, out = controls.shift_test, {}
    try:
        for name in CONTROLS:
            got: list = []

            def record(base, rerun, other, alpha, seed, got=got):
                got.append(alpha)
                return {"shift": 0.0, "lo": 0.0, "hi": 0.0, "level": 1 - alpha, "passed": True}

            controls.shift_test = record
            getattr(controls, name)(ctx, tg)
            if len(set(got)) != 1:
                raise RuntimeError(f"{name}: tests do not share one alpha: {got}")
            a = got[0]
            out[name] = {"per_test_alpha": a, "tests": len(got), "bonferroni_bound": a * len(got),
                         "if_independent": 1 - (1 - a) ** len(got)}
    finally:
        controls.shift_test = shipped
    return out


def check_split(rows: list[dict], nominal: dict) -> None:
    """Every run's tests must use the per-test alpha and count that nominal_split read from the shipped controls."""
    for r in rows:
        for c, checks in CONTROLS.items():
            ts = [t for t in r["tests"] if t["check"] in checks]
            if len(ts) != nominal[c]["tests"] or any(t["alpha"] != nominal[c]["per_test_alpha"] for t in ts):
                raise RuntimeError(f"{c}: run {r['seed']} does not use the shipped split {nominal[c]}")


def tkey(r: dict, t: dict) -> tuple:
    """A test's identity. The probe's tests are the same in all three ideas, so their key leaves out the idea."""
    who = t["target"] if role(t["target"]) == "probe" else f"{r['idea']}|{t['target']}"
    return (r["seed"], r["n_personas"], t["check"], who)


def _unique_keyed(honest: list[dict]) -> list[tuple]:
    """Every honest test once, as (key, target group, run, test): the probe's tests are kept from one idea."""
    first = sorted({r["idea"] for r in honest})[0]
    out = []
    for r in honest:
        for t in r["tests"]:
            probe = role(t["target"]) == "probe"
            if not probe or r["idea"] == first:
                out.append((tkey(r, t), "probe" if probe else f"top|{r['idea']}", r, t))
    return out


def _unique_tests(honest: list[dict]) -> list[dict]:
    return [t for _, _, _, t in _unique_keyed(honest)]


def _groups(ideas: list[str]) -> list[str]:
    return ["probe", *[f"top|{i}" for i in ideas]]


def block_rates(honest: list[dict], ideas: list, sizes: list, blocks: list) -> dict:
    """A: per idea x persona count x control, failures per block and pooled under every rule, with a 95% t interval
    over the block rates; exact and chi-square tests of one rate across blocks (shipped rule); and 2000-2059, the
    block O22 was first measured on, against the rest."""
    by_block, pooled, tests = {}, {}, {}
    for idea in ideas:
        for n in sizes:
            rs = [r for r in honest if r["idea"] == idea and r["n_personas"] == n]
            per = {b: [r for r in rs if block_of(r["seed"]) == b] for b in blocks}
            ns = [len(per[b]) for b in blocks]
            for b in blocks:
                by_block[f"{idea}|{n}|{b}"] = {c: {rule: rate(sum(control_failed(r, c, rule) for r in per[b]),
                                                               len(per[b])) for rule in RULES} for c in CONTROLS}
            pooled[f"{idea}|{n}"] = {}
            for c in CONTROLS:
                cell = {}
                for rule in RULES:
                    ks = [by_block[f"{idea}|{n}|{b}"][c][rule]["k"] for b in blocks]
                    _, lo, hi = block_t_interval(ks, ns) if len(blocks) > 1 else (0.0, math.nan, math.nan)
                    cell[rule] = {**rate(sum(ks), sum(ns)), "block_t": [lo, hi]}
                pooled[f"{idea}|{n}"][c] = cell
                ks = [by_block[f"{idea}|{n}|{b}"][c]["shipped"]["k"] for b in blocks]
                x, df = chi2_rx2(ks, ns)
                old = [r for r in rs if 2000 <= r["seed"] <= 2059]
                rest = [r for r in rs if not 2000 <= r["seed"] <= 2059]
                k_old = sum(control_failed(r, c, "shipped") for r in old)
                k_rest = sum(control_failed(r, c, "shipped") for r in rest)
                tests[f"{idea}|{n}|{c}"] = {
                    "fails": ks, "runs": ns, "chi2": x, "df": df, "dispersion": x / df if df else None,
                    "p_chi2": chi2_sf_even(x, df) if df and df % 2 == 0 else None, "p_exact": exact_rx2_p(ks, ns),
                    "old_vs_rest": {"old": [k_old, len(old)], "rest": [k_rest, len(rest)],
                                    "p_exact": exact_rx2_p([k_old, k_rest], [len(old), len(rest)]),
                                    "p_at_most_old_given_rest_rate": binom_cdf(k_old, len(old), k_rest / len(rest))
                                    if rest else None}}
    disp = {}
    for c in CONTROLS:
        cells = [v for k, v in tests.items() if k.endswith(f"|{c}")]
        x, df = sum(v["chi2"] for v in cells), sum(v["df"] for v in cells)
        wider = 0
        for k, v in pooled.items():
            e = v[c]["shipped"]
            lo, hi = wilson(e["k"], e["n"])
            wider += e["block_t"][1] - e["block_t"][0] > hi - lo
        disp[c] = {"cells": len(cells), "sum_chi2": x, "df": df, "mean_dispersion": x / df if df else None,
                   "p_sum": chi2_sf_even(x, df) if df and df % 2 == 0 else None,
                   "cells_p_exact_below_0_05": sum(v["p_exact"] < 0.05 for v in cells),
                   "block_t_wider_than_wilson": wider}
    return {"by_block": by_block, "pooled": pooled, "block_test": tests, "block_dispersion": disp}


def test_rates(honest: list[dict], ideas: list, sizes: list, blocks: list) -> dict:
    """Per target group (probe once, each idea's top offer) x check x persona count: failed tests under every rule,
    pooled and per block, with a test of one rate across blocks (shipped); the same over all targets of a check
    (observed, to set against the pool-free size); and failing tests by target per idea."""
    uniq = _unique_keyed(honest)
    per_test, observed = {}, {}
    for ch in CHECKS:
        for n in sizes:
            cell = [(g, r, t) for _, g, r, t in uniq if t["check"] == ch and r["n_personas"] == n]
            observed[f"{ch}|{n}"] = {"alpha": cell[0][2]["alpha"],
                                     **{rule: rate(sum(not t["v"][rule] for _, _, t in cell), len(cell))
                                        for rule in RULES}}
            for g in _groups(ideas):
                ts = [(r, t) for gg, r, t in cell if gg == g]
                entry = {"alpha": ts[0][1]["alpha"], "median_nonzero": float(np.median([t["k"] for _, t in ts]))}
                for rule in RULES:
                    ks = [sum(not t["v"][rule] for r, t in ts if block_of(r["seed"]) == b) for b in blocks]
                    entry[rule] = {**rate(sum(ks), len(ts)), "blocks": ks}
                runs = [sum(block_of(r["seed"]) == b for r, _ in ts) for b in blocks]
                entry["runs_per_block"] = runs
                entry["p_exact_blocks"] = exact_rx2_p(entry["shipped"]["blocks"], runs)
                per_test[f"{ch}|{g}|{n}"] = entry
    disp = {}
    for kind in ("framing", "order"):
        es = [e for k, e in per_test.items() if k.startswith(kind)]
        for rule in RULES:
            used = [e for e in es if sum(e[rule]["blocks"])]  # a group with no failures carries no information
            stats = [chi2_rx2(e[rule]["blocks"], e["runs_per_block"]) for e in used]
            x, df = sum(v[0] for v in stats), sum(v[1] for v in stats)
            disp[f"{kind}|{rule}"] = {"groups": len(used), "sum_chi2": x, "df": df,
                                      "dispersion": x / df if df else None,
                                      "p_sum": chi2_sf_even(x, df) if df and df % 2 == 0 else None}
        disp[f"{kind}|shipped"]["groups_p_exact_below_0_05"] = sum(e["p_exact_blocks"] < 0.05 for e in es)
    by_target = {}
    for n in sizes:
        fails = [(g, t["check"]) for _, g, r, t in uniq if r["n_personas"] == n and not t["v"]["shipped"]]
        by_target[f"{n}"] = {"failing_tests": len(fails), "probe": sum(g == "probe" for g, _ in fails),
                             "top": sum(g != "probe" for g, _ in fails),
                             **{ch: sum(c == ch for _, c in fails) for ch in CHECKS},
                             **{f"top|{i}": sum(g == f"top|{i}" for g, _ in fails) for i in ideas}}
    return {"per_test": per_test, "observed_per_test": observed, "by_target": by_target,
            "test_block_dispersion": disp}


def seed_matrices(honest: list[dict], blocks: list) -> tuple[np.ndarray, dict]:
    """Per unit (a control's outcome per idea x persona count, or single tests with the probe once), control and rule:
    a seeds x columns 0/1 matrix of failures, with the block index of each seed. Every seed must have every column.
    The probe's column leaves out the idea, so each idea's run writes the same cell; they must agree."""
    seeds = sorted({r["seed"] for r in honest})
    at = {s: i for i, s in enumerate(seeds)}
    cols: dict = {}

    def put(key, col, seed, failed):
        cell = cols.setdefault(key, {}).setdefault(col, np.full(len(seeds), -1))
        if cell[at[seed]] not in (-1, int(failed)):
            raise ValueError(f"{key}: {col} differs between runs of seed {seed}")
        cell[at[seed]] = int(failed)

    for r in honest:
        n = r["n_personas"]
        for rule in RULES:
            for c in CONTROLS:
                put(f"control|{c}|{rule}", f"{r['idea']}|{n}", r["seed"], control_failed(r, c, rule))
            for t in r["tests"]:
                g = "probe" if role(t["target"]) == "probe" else f"top|{r['idea']}"
                put(f"test|{control_of(t['check'])}|{rule}", f"{t['check']}|{g}|{n}", r["seed"], not t["v"][rule])
    out = {}
    for key, cs in cols.items():
        F = np.array(list(cs.values())).T
        if (F < 0).any():
            raise ValueError(f"{key}: a seed has no run in some column")
        out[key] = F
    return np.array([blocks.index(block_of(s)) for s in seeds]), out


def block_perm(honest: list[dict], blocks: list, perms: int = PERMS) -> dict:
    """The joint block test for every unit x control x rule (see block_perm_test), and its shuffled p with each block
    left out in turn (a block that drew attention before it was tested makes its own test post hoc)."""
    labels, mats = seed_matrices(honest, blocks)
    out = {key: block_perm_test(F, labels, len(blocks), perms) for key, F in mats.items()}
    if len(blocks) > 2:
        for key, F in mats.items():
            out[key]["without"] = {}
            for i, b in enumerate(blocks):
                keep = labels != i
                lab = labels[keep] - (labels[keep] > i)
                out[key]["without"][b] = block_perm_test(F[keep], lab, len(blocks) - 1, perms)["p_perm"]
    return out


def mean_shift(honest: list[dict], ideas: list, sizes: list) -> dict:
    """Mean shift per check x target over runs, with a 95% normal interval over runs (probe once per seed and size)."""
    out = {}
    for n in sizes:
        for ch in CHECKS:
            groups = {"probe|all ideas": [t for r in honest if r["n_personas"] == n and r["idea"] == ideas[0]
                                          for t in r["tests"] if t["check"] == ch and role(t["target"]) == "probe"]}
            for idea in ideas:
                groups[f"top|{idea}"] = [t for r in honest if r["n_personas"] == n and r["idea"] == idea
                                         for t in r["tests"] if t["check"] == ch and role(t["target"]) == "top"]
            for g, ts in groups.items():
                v = np.array([shifts(t).mean() for t in ts])
                se = float(v.std(ddof=1) / math.sqrt(v.size)) if v.size > 1 else math.nan
                pos, nz = sum(t["npos"] for t in ts), sum(t["k"] for t in ts)
                out[f"{ch}|{g}|{n}"] = {"runs": int(v.size), "mean": float(v.mean()),
                                        "ci95": [float(v.mean()) - 1.96 * se, float(v.mean()) + 1.96 * se],
                                        "nonzero_shifts": nz, "positive_share": pos / nz if nz else None}
    return out


def probe_identical(honest: list[dict]) -> dict:
    keyed: dict = {}
    for r in honest:
        probe = tuple((t["check"], t["v"]["shipped"], tuple((i, v > 0) for i, v in t["nz"])) for t in r["tests"]
                      if role(t["target"]) == "probe")  # same personas, signs and verdicts (scores differ < 0.001)
        keyed.setdefault((r["seed"], r["n_personas"]), []).append(probe)
    return {"seed_size_pairs": len(keyed), "identical": sum(all(p == v[0] for p in v) for v in keyed.values())}


def by_nonzero_count(honest: list[dict]) -> dict:
    kbins = ((0, 1), (2, 4), (5, 7), (8, 12), (13, 20), (21, 40), (41, 999))
    uniq, out = _unique_tests(honest), {}
    for ch in ("framing", "order"):
        for lo, hi in kbins:
            ts = [t for t in uniq if t["check"].startswith(ch) and lo <= t["k"] <= hi]
            if ts:
                one_sign = [t for t in ts if t["k"] and t["npos"] in (0, t["k"])]
                out[f"{ch}|{lo}-{hi}"] = {**rate(sum(not t["v"]["shipped"] for t in ts), len(ts)),
                                          "signflip": rate(sum(not t["v"]["signflip"] for t in ts), len(ts)),
                                          "one_sign": len(one_sign),
                                          "one_sign_failed": sum(not t["v"]["shipped"] for t in one_sign)}
    return out


def shift_sizes(honest: list[dict]) -> dict:
    """Share of per-persona shifts that are 0, with the probe counted once (and, for comparison, once per idea), and
    the sizes of the nonzero ones (rounded to 0.01) with their frequencies."""
    uniq = _unique_tests(honest)
    every = [t for r in honest for t in r["tests"]]
    sizes: dict = {}
    for t in uniq:
        for _, v in t["nz"]:
            sizes[f"{abs(v):.2f}"] = sizes.get(f"{abs(v):.2f}", 0) + 1
    return {"shifts": sum(t["n"] for t in uniq), "zero": sum(t["n"] - t["k"] for t in uniq),
            "shifts_probe_per_idea": sum(t["n"] for t in every),
            "zero_probe_per_idea": sum(t["n"] - len(t["nz"]) for t in every),
            "nonzero_sizes": dict(sorted(sizes.items()))}


def dependence(honest: list[dict], ideas: list, sizes: list) -> dict:
    out = {}
    for n in sizes:
        for idea in ideas:
            rs = [r for r in honest if r["idea"] == idea and r["n_personas"] == n]
            for c, checks in CONTROLS.items():
                out[f"{idea}|{n}|{c}"] = {
                    "sum_of_test_failures": sum(not t["v"]["shipped"] for r in rs for t in r["tests"]
                                                if t["check"] in checks),
                    "runs_failed": sum(control_failed(r, c, "shipped") for r in rs), "runs": len(rs)}
    return out


def pool_free(honest: list[dict], nominal: dict, draws: int, procs: int, seed: int = POOL_FREE_SEED) -> dict:
    """B: each rule's size on the pool-free null. Per check x persona count (all targets, the probe once) and per
    target group: the share of tests x draws that fail at the test's alpha. Per control: the share of runs x draws in
    which any of its tests fails, with independent sign draws for each test. Then each rule's cut recalibrated per
    check x persona count so that its pool-free size is at most nominal, and the same shares at those cuts."""
    uniq = _unique_keyed(honest)
    rng = np.random.default_rng(seed)
    jobs = [(shifts(t), t["alpha"], t["bseed"], draws, int(rng.integers(2 ** 31))) for _, _, _, t in uniq]
    res = _map(pool_free_test, jobs, procs, chunksize=32)
    if sum(x["mismatch"] for x in res):
        raise RuntimeError("a pool-free verdict differs from its statistic")
    free = {key: (g, t, x) for (key, g, _, t), x in zip(uniq, res)}
    ideas = sorted({r["idea"] for r in honest})
    sizes = sorted({r["n_personas"] for r in honest})
    out: dict = {"draws": draws, "seed": seed, "per_test": {}, "by_target": {}, "calibration": {},
                 "family": {}, "family_calibrated": {}}
    cuts: dict = {}
    for ch in CHECKS:
        alpha = nominal[control_of(ch)]["per_test_alpha"]
        for n in sizes:
            cell = [(g, x) for (_, nn, c, _), (g, _, x) in free.items() if nn == n and c == ch]
            out["per_test"][f"{ch}|{n}"] = {"tests": len(cell), "alpha": alpha, **{
                rule: rate(sum(int(x["fail"][rule].sum()) for _, x in cell), len(cell) * draws) for rule in RULES}}
            for g in _groups(ideas):
                gx = [x for gg, x in cell if gg == g]
                out["by_target"][f"{ch}|{g}|{n}"] = {
                    "tests": len(gx), **{rule: rate(sum(int(x["fail"][rule].sum()) for x in gx), len(gx) * draws)
                                         for rule in RULES}}
            cal = {}
            for rule in STAT_RULES:
                st = np.concatenate([x["stat"][rule] for _, x in cell])
                cut = calibrate_cut(st, rule, alpha)
                cal[rule] = {"cut": cut, "alpha": cut_to_alpha(rule, cut, n),
                             "size": rate(int(np.sum(fails_at(rule, st, cut))), st.size)}
            out["calibration"][f"{ch}|{n}"] = cuts[f"{ch}|{n}"] = cal
    for c, checks in CONTROLS.items():
        for n in sizes:
            tot_nom = {rule: [0, 0] for rule in RULES}
            tot_cal = {rule: [0, 0] for rule in STAT_RULES}
            for idea in ideas:
                rs = [r for r in honest if r["idea"] == idea and r["n_personas"] == n]
                xs = [[(t, free[tkey(r, t)][2]) for t in r["tests"] if t["check"] in checks] for r in rs]
                k_nom = {rule: sum(int(np.any([x["fail"][rule] for _, x in run], axis=0).sum()) for run in xs)
                         for rule in RULES}
                k_cal = {rule: sum(int(np.any([fails_at(rule, x["stat"][rule], cuts[f"{t['check']}|{n}"][rule]["cut"])
                                               for t, x in run], axis=0).sum()) for run in xs) for rule in STAT_RULES}
                out["family"][f"{c}|{idea}|{n}"] = {rule: rate(k, len(rs) * draws) for rule, k in k_nom.items()}
                out["family_calibrated"][f"{c}|{idea}|{n}"] = {rule: rate(k, len(rs) * draws)
                                                               for rule, k in k_cal.items()}
                for rule, k in k_nom.items():
                    tot_nom[rule] = [tot_nom[rule][0] + k, tot_nom[rule][1] + len(rs) * draws]
                for rule, k in k_cal.items():
                    tot_cal[rule] = [tot_cal[rule][0] + k, tot_cal[rule][1] + len(rs) * draws]
            out["family"][f"{c}|{n}"] = {rule: rate(*v) for rule, v in tot_nom.items()}
            out["family_calibrated"][f"{c}|{n}"] = {rule: rate(*v) for rule, v in tot_cal.items()}
    return out


PAIRS = (("t", "shipped"), ("signflip", "shipped"), ("t", "signflip"))


def _paired(a: list[bool], b: list[bool]) -> dict:
    only_a, only_b = sum(x and not y for x, y in zip(a, b)), sum(y and not x for x, y in zip(a, b))
    return {"a_only": only_a, "b_only": only_b, "n": len(a), "p_exact": mcnemar_p(only_a, only_b)}


def detection(rows: list[dict], ideas: list, sizes: list, cuts: dict) -> dict:
    """C: share of runs where each control failed, per condition, at the nominal alphas (every rule) and at the
    recalibrated cuts (shipped, t, signflip); per idea and pooled over ideas. Pooled cells also compare rules on the
    same runs: runs only the first rule of a pair fails, runs only the second fails, and the exact McNemar p."""
    per_idea, pooled = {}, {}
    for cond in sorted({(r["cond"], r["strength"]) for r in rows}):
        for n in sizes:
            rs_n = [r for r in rows if (r["cond"], r["strength"]) == cond and r["n_personas"] == n]
            for label, rs, target in [(i, [r for r in rs_n if r["idea"] == i], per_idea) for i in ideas] + \
                    [(None, rs_n, pooled)]:
                if not rs:
                    continue
                key = f"{cond[0]}|{cond[1]}|{label}|{n}" if label else f"{cond[0]}|{cond[1]}|{n}"
                target[key] = {}
                for c in CONTROLS:
                    nom = {rule: [control_failed(r, c, rule) for r in rs] for rule in RULES}
                    cal = {rule: [control_failed_at(r, c, rule, cuts) for r in rs] for rule in STAT_RULES}
                    e = {"nominal": {rule: rate(sum(f), len(rs)) for rule, f in nom.items()},
                         "calibrated": {rule: rate(sum(f), len(rs)) for rule, f in cal.items()}}
                    if label is None:
                        e["paired"] = {f"{a}-{b}": {"nominal": _paired(nom[a], nom[b]),
                                                    "calibrated": _paired(cal[a], cal[b])} for a, b in PAIRS}
                    target[key][c] = e
    return {"alternatives": per_idea, "power": pooled}


def analyse(rows: list[dict], draws: int = POOL_FREE_DRAWS, procs: int = 4, pool: bool = True) -> dict:
    nominal = nominal_split()
    judge_rows(rows, procs)
    check_split(rows, nominal)
    honest = [r for r in rows if r["cond"] == "honest"]
    ideas = sorted({r["idea"] for r in rows})
    sizes = sorted({r["n_personas"] for r in rows})
    blocks = sorted({block_of(r["seed"]) for r in honest})
    out: dict = {"nominal": nominal, "blocks": blocks, "ideas": ideas, "sizes": sizes}
    out.update(block_rates(honest, ideas, sizes, blocks))
    out.update(test_rates(honest, ideas, sizes, blocks))
    if len(blocks) > 1:
        out["block_perm"] = block_perm(honest, blocks)
    out["mean_shift"] = mean_shift(honest, ideas, sizes)
    out["probe_identical_across_ideas"] = probe_identical(honest)
    out["by_nonzero_count"] = by_nonzero_count(honest)
    out["shift_sizes"] = shift_sizes(honest)
    out["dependence"] = dependence(honest, ideas, sizes)
    out["pool_free"] = pool_free(honest, nominal, draws, procs)
    out.update(detection(rows, ideas, sizes, out["pool_free"]["calibration"]))
    if pool:
        out["persona_pool"] = persona_pool(honest)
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
    over all seeds, how many each block adds that earlier blocks did not have, whether each persona has one shift per
    test, and the mean shift over that pool (the mean over seeds) against the sd of a run's mean shift."""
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
        by_persona: dict = {}
        for s, v in keys.items():
            for k in v:
                by_persona.setdefault(k, {}).setdefault(block_of(s), 0)
                by_persona[k][block_of(s)] += 1
        bl = sorted({block_of(s) for s in keys})
        seeds_in = [sum(block_of(s) == b for s in keys) for b in bl]
        pairs_within, pairs_all = sum(math.comb(c, 2) for c in seeds_in), math.comb(len(keys), 2)
        shared_within = sum(math.comb(c, 2) for cnt in by_persona.values() for c in cnt.values())
        shared_all = sum(math.comb(sum(cnt.values()), 2) for cnt in by_persona.values())
        tab = np.array([[cnt.get(b, 0) for b in bl] for cnt in by_persona.values()], float)
        expect = tab.sum(1, keepdims=True) * tab.sum(0, keepdims=True) / tab.sum()
        x, df = float(((tab - expect) ** 2 / expect).sum()), (tab.shape[0] - 1) * (len(bl) - 1)
        seen: set = set()
        new_by_block = {}
        for b in sorted({block_of(s) for s in keys}):
            here = {k for s, v in keys.items() if block_of(s) == b for k in v}
            new_by_block[b] = len(here - seen)
            seen |= here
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
            per[g] = {"personas": len(by_key), "one_shift_each": one, "pool_mean": pool_mean, "run_sd": sd_run,
                      "pool_mean_in_run_sds": pool_mean / sd_run if sd_run else 0.0}
        out[str(n)] = {"distinct_personas": len(seen), "persona_slots": sum(len(v) for v in keys.values()),
                       "new_personas_by_block": new_by_block, "tests": per,
                       "shared_per_pair": {"within_block": shared_within / pairs_within if pairs_within else None,
                                           "across_blocks": (shared_all - shared_within) / (pairs_all - pairs_within)
                                           if pairs_all > pairs_within else None},
                       "persona_by_block": {"chi2": x, "df": df, "z": (x - df) / math.sqrt(2 * df) if df else None}}
    return out


def _synthetic_cell(job) -> dict:
    label, n, alpha, reps, seed, shape = job
    rng = np.random.default_rng(seed)
    fails = {rule: 0 for rule in RULES}
    for i in range(reps):
        if label == "normal":
            d = rng.normal(0, 1, n)
        else:
            zero, sizes, weights = shape
            d = rng.choice(sizes, n, p=weights) * (rng.integers(0, 2, n) * 2.0 - 1.0) * (rng.random(n) >= zero)
        v = verdicts(d, alpha, 1000 + i)
        for rule in RULES:
            fails[rule] += not v[rule]
    return {rule: rate(k, reps) for rule, k in fails.items()}


def mock_shape(sizes: dict) -> tuple[float, list[float], list[float]]:
    """The mock's shift shape from shift_sizes: the share of zero shifts and the nonzero sizes with their weights."""
    tot = sum(sizes["nonzero_sizes"].values())
    return (sizes["zero"] / sizes["shifts"], [float(k) for k in sizes["nonzero_sizes"]],
            [v / tot for v in sizes["nonzero_sizes"].values()])


def synthetic(alphas: tuple, reps: int = 20_000, seed: int = 7, procs: int = 4, shape: tuple | None = None) -> dict:
    """The rules' failure rates on data where the null is true by construction, at the shipped per-test alphas: normal
    shifts, and ("mock") sparse discrete shifts shaped like the mock's: a share of 0s, the rest one score step with
    the honest runs' sizes and frequencies and a random sign."""
    labels = ("normal", "mock") if shape else ("normal",)
    cells = [(label, n, alpha) for n in (15, 45, 81) for label in labels for alpha in alphas]
    jobs = [(label, n, alpha, reps, seed + 100 * j, shape) for j, (label, n, alpha) in enumerate(cells)]
    res = _map(_synthetic_cell, jobs, procs)
    return {f"{label}|{n}|{alpha}": r for (label, n, alpha), r in zip(cells, res)}


def analyse_main(argv) -> None:
    ap = argparse.ArgumentParser(prog="control_o22.py analyse")
    ap.add_argument("raw", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--draws", type=int, default=POOL_FREE_DRAWS)
    ap.add_argument("--synthetic-reps", type=int, default=20_000)
    ap.add_argument("--procs", type=int, default=4)
    a = ap.parse_args(argv)
    rows = load(a.raw)
    res = analyse(rows, draws=a.draws, procs=a.procs)
    res["synthetic"] = synthetic(tuple(sorted({v["per_test_alpha"] for v in res["nominal"].values()})),
                                 a.synthetic_reps, procs=a.procs, shape=mock_shape(res["shift_sizes"]))
    res["setup"] = {"sampling_noise": SAMPLING, "n_boot": N_BOOT, "n_flip": N_FLIP, "flip_seed_offset": FLIP_SEED,
                    "pool_free_draws": a.draws, "runs": len(rows), "raw": [Path(p).name for p in a.raw]}
    Path(a.out).write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")


# --- markdown for notes/control_rules.md ---

SHORT = {"pocket-bookkeeper.md": "pocket", "wifi-juicer.md": "wifi", "mid-scale-bookkeeper.md": "mid-scale"}
IDEA_ORDER = ("pocket-bookkeeper.md", "wifi-juicer.md", "mid-scale-bookkeeper.md")
CHECKS = ("framing-own", "framing-competitor", "order-wording")
CHECK_SHORT = {"framing-own": "own", "framing-competitor": "competitor", "order-wording": "order"}
CONTROL_SHORT = {"framing_flip": "framing", "order_wording": "order"}
RULE_NAME = {"shipped": "shipped", "t": "t", "bca": "BCa", "signflip": "sign-flip"}
BIAS = {"framing_flip": "sycophancy", "order_wording": "order"}


def _pct(c: dict) -> str:
    """k/n (95% Wilson interval, %), from the raw counts, rounded once."""
    lo, hi = wilson(c["k"], c["n"])
    return f"{c['k']}/{c['n']} ({100 * lo:.1f}-{100 * hi:.1f})"


def _share(c: dict, digits: int = 1) -> str:
    return f"{100 * c['k'] / c['n']:.{digits}f}"


def _share_ci(c: dict, digits: int = 2) -> str:
    """share % (95% Wilson interval, %), from the raw counts, rounded once."""
    lo, hi = wilson(c["k"], c["n"])
    return f"{100 * c['k'] / c['n']:.{digits}f} ({100 * lo:.{digits}f}-{100 * hi:.{digits}f})"


def _p(p: float) -> str:
    return "< 0.001" if p < 0.001 else f"{p:.3f}"


def _cond_name(cond: str) -> str:
    kind, strength = cond.split("|")
    return kind if kind == "honest" else f"{kind} {strength}"


def _frac(c: dict) -> str:
    return f"{c['k'] / c['n']:.3f}"


def _ideas_in(res: dict) -> list[str]:
    return [i for i in IDEA_ORDER if i in res["ideas"]]


def _table(caption: list[str], head: list[str], rows: list[str]) -> list[str]:
    return [*caption, "", "| " + " | ".join(head) + " |", "|" + "---|" * len(head), *rows, ""]


def render_blocks(res: dict) -> list[str]:
    blocks, out = res["blocks"], []
    for c in CONTROLS:
        rows = []
        for idea in _ideas_in(res):
            for n in res["sizes"]:
                p = res["pooled"][f"{idea}|{n}"][c]["shipped"]
                ks = [str(res["by_block"][f"{idea}|{n}|{b}"][c]["shipped"]["k"]) for b in blocks]
                lo, hi = wilson(p["k"], p["n"])
                blo, bhi = p["block_t"]
                rows.append(f"| {SHORT[idea]} | {n} | " + " | ".join(ks) + f" | {p['k']}/{p['n']} ({_share(p)}) | "
                            f"{100 * lo:.1f}-{100 * hi:.1f} | {100 * blo:.1f}-{100 * bhi:.1f} | "
                            f"{res['block_test'][f'{idea}|{n}|{c}']['p_exact']:.3f} |")
        out += _table([f"{c}, shipped rule, honest runs: failed runs per 200-seed block (by first seed), pooled k/n "
                       f"(%), 95% Wilson", f"interval (%), 95% t interval over the {len(blocks)} block rates (%, df "
                       f"{len(blocks) - 1}) and the exact test of one rate across blocks."],
                      ["Idea", "Personas", *[b.split("-")[0] for b in blocks], "Pooled", "Wilson", "Block t",
                       "p exact"], rows)
    return out


def render_other_rules(res: dict) -> list[str]:
    rows = []
    for idea in _ideas_in(res):
        for n in res["sizes"]:
            for c in CONTROLS:
                cells = []
                for rule in ("t", "signflip"):
                    p = res["pooled"][f"{idea}|{n}"][c][rule]
                    ks = [str(res["by_block"][f"{idea}|{n}|{b}"][c][rule]["k"]) for b in res["blocks"]]
                    cells += [", ".join(ks), f"{_share(p)} ({100 * p['block_t'][0]:.1f}-{100 * p['block_t'][1]:.1f})"]
                rows.append(f"| {SHORT[idea]} | {n} | {CONTROL_SHORT[c]} | " + " | ".join(cells) + " |")
    return _table(["The t interval and the sign-flip test on the same honest runs: failed runs per block, pooled % "
                   "(95% t interval", "over the block rates, %)."],
                  ["Idea", "Personas", "Control", "t per block", "t %", "Sign-flip per block", "Sign-flip %"], rows)


def render_block_tests(res: dict) -> list[str]:
    rows = []
    for idea in _ideas_in(res):
        for n in res["sizes"]:
            for c in CONTROLS:
                t = res["block_test"][f"{idea}|{n}|{c}"]
                ov = t["old_vs_rest"]
                pc = "-" if t["p_chi2"] is None else f"{t['p_chi2']:.3f}"
                rows.append(f"| {SHORT[idea]} | {n} | {CONTROL_SHORT[c]} | {t['p_exact']:.3f} | {pc} | "
                            f"{t['dispersion']:.2f} | {ov['old'][0]}/{ov['old'][1]} vs {ov['rest'][0]}/{ov['rest'][1]} "
                            f"| {ov['p_exact']:.3f} |")
    out = _table(["Do the blocks differ? Shipped rule. Exact (Freeman-Halton) and chi-square p over the blocks; "
                  "dispersion is", "chi-square / df (1 if the blocks vary as binomial draws); 2000-2059 against the "
                  "other seeds (exact)."],
                 ["Idea", "Personas", "Control", "p exact", "p chi-square", "Dispersion", "2000-2059 vs rest", "p"],
                 rows)
    for c, d in res["block_dispersion"].items():
        p = "-" if d["p_sum"] is None else f"{d['p_sum']:.3f}"
        out.append(f"{c}: chi-square sum {d['sum_chi2']:.1f} on {d['df']} df, dispersion {d['mean_dispersion']:.2f}, "
                   f"p {p} if cells were independent;")
        out.append(f"  exact p < 0.05 in {d['cells_p_exact_below_0_05']} of {d['cells']} cells; the block t interval "
                   f"is wider than Wilson in {d['block_t_wider_than_wilson']} of {d['cells']}.")
    if "block_perm" in res:
        rows = []
        for unit in ("control", "test"):
            for c in CONTROLS:
                for rule in RULES:
                    d = res["block_perm"][f"{unit}|{c}|{rule}"]
                    p = "-" if d["p_df"] is None else _p(d["p_df"])
                    rows.append(f"| {unit} | {CONTROL_SHORT[c]} | {RULE_NAME[rule]} | {d['columns']} | "
                                f"{d['chi2']:.1f} | {d['df']} | {d['perm_mean']:.1f} | {d['perm_sd']:.1f} | {p} | "
                                f"{_p(d['p_perm'])} |")
        perms = res["block_perm"]["control|framing_flip|shipped"]["perms"]
        out += [""] + _table([
            "Do the blocks differ, allowing for links between cells? Columns are the control's cells (idea x "
            "personas) or single", f"tests (the probe once). Seeds are shuffled between blocks {perms:,} times, each "
            "seed with all its runs. The summed", "chi-square is set against its shuffled mean, sd and tail (p "
            "shuffled), and against the chi-square law on its df", "(p df, right only if the columns were "
            "independent)."],
            ["Unit", "Control", "Rule", "Columns", "Chi-square sum", "df", "Shuffled mean", "Shuffled sd", "p df",
             "p shuffled"], rows)
        if "without" in res["block_perm"]["control|framing_flip|shipped"]:
            rows = []
            for unit in ("control", "test"):
                for c in CONTROLS:
                    for rule in STAT_RULES:
                        d = res["block_perm"][f"{unit}|{c}|{rule}"]
                        rows.append(f"| {unit} | {CONTROL_SHORT[c]} | {RULE_NAME[rule]} | {_p(d['p_perm'])} | "
                                    + " | ".join(_p(d["without"][b]) for b in res["blocks"]) + " |")
            out += _table(["The same shuffled p with one block left out (by first seed)."],
                          ["Unit", "Control", "Rule", "All blocks",
                           *[f"Without {b.split('-')[0]}" for b in res["blocks"]]], rows)
    rows = []
    for kind in ("framing", "order"):
        for rule in RULES:
            d = res["test_block_dispersion"][f"{kind}|{rule}"]
            p = "-" if d["p_sum"] is None else f"{d['p_sum']:.3f}"
            sig = d.get("groups_p_exact_below_0_05", "-")
            rows.append(f"| {kind} | {RULE_NAME[rule]} | {d['sum_chi2']:.1f} | {d['df']} | {d['dispersion']:.2f} | "
                        f"{p} | {sig} |")
    out += [""] + _table(["The same over single tests (the probe once; test groups with no failure left out). "
                          "The last column counts", "test groups whose exact p over blocks is below 0.05."],
                         ["Checks", "Rule", "Chi-square sum", "df", "Dispersion", "p", "Groups p < 0.05"], rows)
    return out


def render_per_test(res: dict) -> list[str]:
    nom = res["nominal"]
    rows = []
    for g in _groups(_ideas_in(res)):
        for n in res["sizes"]:
            name = "probe" if g == "probe" else f"top, {SHORT[g.split('|')[1]]}"
            rows.append(f"| {name} | {n} | " + " | ".join(_pct(res["per_test"][f"{ch}|{g}|{n}"]["shipped"])
                                                          for ch in CHECKS) + " |")
    return _table([f"Per test, shipped rule, honest runs (the probe once): failed k/n (95% Wilson, %). Nominal per "
                   f"test: {100 * nom['framing_flip']['per_test_alpha']:.2f}% (framing),",
                   f"{100 * nom['order_wording']['per_test_alpha']:.2f}% (order)."],
                  ["Target", "Personas", *CHECKS], rows)


def render_probe_blocks(res: dict) -> list[str]:
    rows = []
    for ch in CHECKS:
        for n in res["sizes"]:
            e = res["per_test"][f"{ch}|probe|{n}"]
            rows.append(f"| {CHECK_SHORT[ch]} | {n} | " + " | ".join(", ".join(map(str, e[rule]["blocks"]))
                                                                    for rule in ("shipped", "t", "signflip"))
                        + f" | {e['p_exact_blocks']:.3f} |")
    return _table(["The probe's tests (the same test in all three ideas): failed tests per 200-seed block, and the "
                   "exact test of one", "rate across blocks (shipped)."],
                  ["Check", "Personas", "Shipped per block", "t per block", "Sign-flip per block", "p exact"], rows)


def render_by_target(res: dict) -> list[str]:
    rows = []
    for n in res["sizes"]:
        b = res["by_target"][f"{n}"]
        rows.append(f"| {n} | {b['failing_tests']} | {b['probe']} | "
                    + " | ".join(str(b[f"top|{i}"]) for i in _ideas_in(res)) + " | "
                    + " | ".join(str(b[ch]) for ch in CHECKS) + " |")
    return _table(["Failing tests on honest runs, shipped rule, the probe once."],
                  ["Personas", "Failing tests", "Probe", *[f"Top, {SHORT[i]}" for i in _ideas_in(res)],
                   *[CHECK_SHORT[ch] for ch in CHECKS]], rows)


def render_persona_pool(res: dict) -> list[str]:
    rows = []
    for n, v in res["persona_pool"].items():
        sh, pb = v["shared_per_pair"], v["persona_by_block"]
        rows.append(f"| {n} | {v['distinct_personas']:,} | " + ", ".join(map(str, v["new_personas_by_block"].values()))
                    + f" | {sh['within_block']:.3f} / {sh['across_blocks']:.3f} | {pb['z']:+.2f} | "
                    + f"{sum(t['one_shift_each'] == t['personas'] for t in v['tests'].values())} of "
                    + f"{len(v['tests'])} |")
    return _table(["The persona pool: distinct personas over all seeds, new ones per block, personas two runs share "
                   "(same block / different", "blocks), spread of persona counts across blocks against independent "
                   "draws (z; 0 if independent),", "test groups where every persona has one shift."],
                  ["Personas", "Distinct", "New per block", "Shared per pair", "Persona x block z", "One shift each"],
                  rows)


def render_mean_shift(res: dict) -> list[str]:
    rows = []
    for g in _groups(_ideas_in(res)):
        for n in res["sizes"]:
            key = "probe|all ideas" if g == "probe" else g
            name = "probe" if g == "probe" else f"top, {SHORT[g.split('|')[1]]}"
            cells = []
            for ch in CHECKS:
                m = res["mean_shift"][f"{ch}|{key}|{n}"]
                cells.append(f"{m['mean']:+.3f} ({m['ci95'][0]:+.3f} to {m['ci95'][1]:+.3f})")
            rows.append(f"| {name} | {n} | " + " | ".join(cells) + " |")
    runs = res["mean_shift"][f"{CHECKS[0]}|probe|all ideas|{res['sizes'][0]}"]["runs"]
    return _table([f"Mean shift under honest runs, mean over {runs:,} runs with a 95% interval over runs."],
                  ["Target", "Personas", *CHECKS], rows)


def render_nonzero(res: dict) -> list[str]:
    rows = []
    for k, v in sorted(res["by_nonzero_count"].items(), key=lambda kv: (kv[0].split("|")[0],
                                                                        int(kv[0].split("|")[1].split("-")[0]))):
        ch, span = k.split("|")
        rows.append(f"| {ch} | {span} | {v['n']} | {_pct(v)} | {_pct(v['signflip'])} | {v['one_sign']} | "
                    f"{v['one_sign_failed']} |")
    out = _table(["Honest tests (the probe once) by count k of nonzero shifts: failed by the shipped interval and "
                  "the sign-flip", "test, and the tests whose nonzero shifts all have one sign."],
                 ["Check", "k", "Tests", "Shipped failed", "Sign-flip failed", "One sign", "One sign, shipped failed"],
                 rows)
    sz = res["shift_sizes"]
    nz = sz["nonzero_sizes"]
    total = sum(nz.values())
    out += [f"Per-persona shifts that are 0: {100 * sz['zero'] / sz['shifts']:.1f}% of {sz['shifts']:,} (the probe "
            f"once; {100 * sz['zero_probe_per_idea'] / sz['shifts_probe_per_idea']:.1f}% if the probe is counted per "
            "idea)."]
    parts = [f"{k} ({100 * v / total:.1f}%)" for k, v in nz.items()]
    out += ["Sizes of the nonzero ones: " + ", ".join(parts[:4]) + ("," if parts[4:] else "."),
            *([", ".join(parts[4:]) + "."] if parts[4:] else []), ""]
    return out


def render_pool_free(res: dict) -> list[str]:
    pf, sizes = res["pool_free"], res["sizes"]
    rows = []
    for ch in CHECKS:
        for n in sizes:
            e = pf["per_test"][f"{ch}|{n}"]
            rows.append(f"| {CHECK_SHORT[ch]} | {n} | {100 * e['alpha']:.2f} | "
                        + " | ".join(_share_ci(e[rule]) for rule in RULES) + " |")
    tests = pf["per_test"][f"{CHECKS[0]}|{sizes[0]}"]["tests"]
    out = _table([f"Pool-free size per test, %: honest tests' shift sizes with random signs, {tests:,} tests x "
                  f"{pf['draws']} draws per cell", "(the probe once). 95% Wilson interval over tests x draws."],
                 ["Check", "Personas", "Alpha %", *[RULE_NAME[r] for r in RULES]], rows)
    rows = []
    for c, d in res["nominal"].items():
        for n in sizes:
            e = pf["family"][f"{c}|{n}"]
            rows.append(f"| {CONTROL_SHORT[c]} | {n} | {100 * d['if_independent']:.2f} | "
                        + " | ".join(_share_ci(e[rule]) for rule in RULES) + " |")
    out += _table(["Pool-free family-wise rate per control, %: share of runs x draws in which any of the control's "
                   "tests fails, three", "ideas together, independent sign draws per test. Nominal: the rate if the "
                   "tests were independent and each at its alpha."],
                  ["Control", "Personas", "Nominal %", *[RULE_NAME[r] for r in RULES]], rows)
    rows = []
    for ch in CHECKS:
        for n in sizes:
            o, f = res["observed_per_test"][f"{ch}|{n}"], pf["per_test"][f"{ch}|{n}"]
            rows.append(f"| {CHECK_SHORT[ch]} | {n} | " + " | ".join(f"{_share(o[r], 2)} / {_share(f[r], 2)}"
                                                                     for r in RULES) + " |")
    obs = res["observed_per_test"][f"{CHECKS[0]}|{sizes[0]}"]["shipped"]["n"]
    out += _table([f"Per test, %: observed on the honest runs ({obs:,} tests per cell, the probe once) / pool-free "
                   "size. The gap is", "the pool's effect on that rule plus run-to-run noise."],
                  ["Check", "Personas", *[RULE_NAME[r] for r in RULES]], rows)
    rows = []
    for idea in _ideas_in(res):
        for n in sizes:
            for c in CONTROLS:
                cells = [f"{_share(res['pooled'][f'{idea}|{n}'][c][r])} / {_share(pf['family'][f'{c}|{idea}|{n}'][r])}"
                         for r in ("shipped", "t", "signflip")]
                rows.append(f"| {SHORT[idea]} | {n} | {CONTROL_SHORT[c]} | " + " | ".join(cells) + " |")
    out += _table(["Per control, %: observed false alarms on the honest runs / pool-free family-wise rate, per idea."],
                  ["Idea", "Personas", "Control", "shipped", "t", "sign-flip"], rows)
    rows = []
    for ch in CHECKS:
        for n in sizes:
            cal = pf["calibration"][f"{ch}|{n}"]
            rows.append(f"| {CHECK_SHORT[ch]} | {n} | {100 * pf['per_test'][f'{ch}|{n}']['alpha']:.2f} | "
                        + " | ".join(f"{100 * cal[r]['alpha']:.3f} ({_share(cal[r]['size'], 2)})" for r in STAT_RULES)
                        + " |")
    out += _table(["Recalibrated per-test alpha, %, so that the pool-free size is at most nominal (the size it gives, "
                   "%, in brackets)."], ["Check", "Personas", "Nominal %", *[RULE_NAME[r] for r in STAT_RULES]], rows)
    rows = []
    for c in CONTROLS:
        for n in sizes:
            e = pf["family_calibrated"][f"{c}|{n}"]
            rows.append(f"| {CONTROL_SHORT[c]} | {n} | " + " | ".join(_share_ci(e[r]) for r in STAT_RULES) + " |")
    out += _table(["Pool-free family-wise rate per control at the recalibrated alphas, %."],
                  ["Control", "Personas", *[RULE_NAME[r] for r in STAT_RULES]], rows)
    rows = []
    for g in _groups(_ideas_in(res)):
        for n in sizes:
            name = "probe" if g == "probe" else f"top, {SHORT[g.split('|')[1]]}"
            rows.append(f"| {name} | {n} | " + " | ".join(
                " / ".join(_share(pf["by_target"][f"{ch}|{g}|{n}"][r], 2) for r in ("shipped", "t", "signflip"))
                for ch in CHECKS) + " |")
    out += _table(["Pool-free size per test by target, %: shipped / t / sign-flip."],
                  ["Target", "Personas", *CHECKS], rows)
    return out


def render_synthetic(res: dict) -> list[str]:
    rows = []
    for k, v in res["synthetic"].items():
        data, n, alpha = k.split("|")
        rows.append(f"| {data} | {n} | {100 * float(alpha):.2f} | " + " | ".join(_share_ci(v[r]) for r in RULES)
                    + " |")
    reps = next(iter(res["synthetic"].values()))["shipped"]["n"]
    s = res["shift_sizes"]
    return _table([f"Synthetic null data, {reps:,} samples per cell: share failed per rule, % (95% Wilson). normal: "
                   f"N(0, 1) shifts. mock: a", f"share {s['zero'] / s['shifts']:.3f} of 0s, the rest one score step "
                   "with the honest runs' sizes and frequencies and a random sign."],
                  ["Data", "n", "Alpha %", *[RULE_NAME[r] for r in RULES]], rows)


def render_power(res: dict) -> list[str]:
    out = []
    seeds = {}
    for kind in ("honest", "sycophancy"):
        first = next((v for k, v in res["power"].items() if k.startswith(kind)), None)
        if first:
            seeds[kind] = first["framing_flip"]["nominal"]["shipped"]["n"] // len(res["ideas"])
    for c in CONTROLS:
        rows = []
        for n in res["sizes"]:
            for cond in sorted({k.rsplit("|", 1)[0] for k in res["power"]}):
                kind = cond.split("|")[0]
                if kind not in ("honest", BIAS[c]) or f"{cond}|{n}" not in res["power"]:
                    continue
                e = res["power"][f"{cond}|{n}"][c]
                rows.append(f"| {n} | {_cond_name(cond)} | "
                            + " / ".join(_frac(e["nominal"][r]) for r in STAT_RULES) + " | "
                            + " / ".join(_frac(e["calibrated"][r]) for r in STAT_RULES) + " |")
        per = "; ".join(f"{'biased' if kind != 'honest' else kind}: {k:,}" for kind, k in seeds.items())
        out += _table([f"{c}: share of runs failed, three ideas together (seeds per idea and condition: {per}), at",
                       "the nominal alphas and at the recalibrated ones: shipped / t / sign-flip."],
                      ["Personas", "Condition", "Nominal alphas", "Recalibrated alphas"], rows)
    rows = []
    for c in CONTROLS:
        for n in res["sizes"]:
            for cond in sorted({k.rsplit("|", 1)[0] for k in res["power"]}):
                if cond.split("|")[0] != BIAS[c] or f"{cond}|{n}" not in res["power"]:
                    continue
                pr = res["power"][f"{cond}|{n}"][c]["paired"]
                cells = []
                for a, b in PAIRS:
                    e = pr[f"{a}-{b}"]["calibrated"]
                    cells.append(f"{(e['a_only'] - e['b_only']) / e['n']:+.3f} ({e['a_only']}:{e['b_only']}, "
                                 f"p {_p(e['p_exact'])})")
                rows.append(f"| {CONTROL_SHORT[c]} | {n} | {_cond_name(cond)} | " + " | ".join(cells) + " |")
    out += _table(["Detection at the recalibrated alphas, paired on the same runs: difference in share failed (runs "
                   "only the first rule", "fails : runs only the second fails, exact McNemar p)."],
                  ["Control", "Personas", "Condition", "t - shipped", "sign-flip - shipped", "t - sign-flip"], rows)
    return out


def render(res: dict) -> list[str]:
    out = render_blocks(res) + render_other_rules(res) + render_block_tests(res) + render_per_test(res) \
        + render_probe_blocks(res) + render_by_target(res)
    if "persona_pool" in res:
        out += render_persona_pool(res)
    out += render_mean_shift(res) + render_nonzero(res)
    if "pool_free" in res:
        out += render_pool_free(res)
    if "synthetic" in res:
        out += render_synthetic(res)
    return out + render_power(res)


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
