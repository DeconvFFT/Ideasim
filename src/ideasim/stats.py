"""Deterministic statistics: bootstrap CIs, paired and unpaired differences, Student t (its distribution and the
t interval of a mean), and backtest metrics."""
from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import NormalDist

import numpy as np


@dataclass(frozen=True)
class Diff:
    estimate: float
    lo: float
    hi: float
    p: float  # one-sided bootstrap p-value for "difference <= 0"


def _arr(x) -> np.ndarray:
    a = np.asarray(x, dtype=float)
    if a.size == 0:
        raise ValueError("empty input")
    return a


def bootstrap_ci(x, seed: int, n_boot: int = 2000, alpha: float = 0.05, stat=np.mean) -> tuple[float, float]:
    a = _arr(x)
    if np.all(a == a[0]):
        v = float(a[0])
        return (v, v)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, a.size, size=(n_boot, a.size))
    boots = stat(a[idx], axis=1)
    lo, hi = np.quantile(boots, [alpha / 2, 1 - alpha / 2])
    return (float(max(lo, a.min())), float(min(hi, a.max())))


def paired_diff(a, b, seed: int, n_boot: int = 2000, alpha: float = 0.05) -> Diff:
    a, b = _arr(a), _arr(b)
    if a.shape != b.shape:
        raise ValueError("paired inputs must have the same length")
    d = a - b
    est = float(d.mean())
    if np.all(d == d[0]):
        return Diff(est, est, est, 0.0 if est > 0 else 1.0)
    rng = np.random.default_rng(seed)
    boots = d[rng.integers(0, d.size, size=(n_boot, d.size))].mean(axis=1)
    lo, hi = np.quantile(boots, [alpha / 2, 1 - alpha / 2])
    return Diff(est, float(lo), float(hi), float((boots <= 0).mean()))


def diff(a, b, seed: int, n_boot: int = 2000, alpha: float = 0.05) -> Diff:
    a, b = _arr(a), _arr(b)
    rng = np.random.default_rng(seed)
    ba = a[rng.integers(0, a.size, size=(n_boot, a.size))].mean(axis=1)
    bb = b[rng.integers(0, b.size, size=(n_boot, b.size))].mean(axis=1)
    boots = ba - bb
    lo, hi = np.quantile(boots, [alpha / 2, 1 - alpha / 2])
    return Diff(float(a.mean() - b.mean()), float(lo), float(hi), float((boots <= 0).mean()))


@dataclass(frozen=True)
class Interval:
    estimate: float
    lo: float
    hi: float


_N = NormalDist()

# Student t. The same functions as src/ideasim/backtest.py's (tests/test_stats.py checks they agree); the controls need
# them without importing the backtest.


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for the regularized incomplete beta function (modified Lentz; Press et al., 6.4)."""
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 400):
        m2 = 2 * m
        for aa in (m * (b - m) * x / ((qam + m2) * (a + m2)), -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))):
            d = 1.0 + aa * d
            d = 1.0 / (d if abs(d) > tiny else tiny)
            c = 1.0 + aa / c
            c = c if abs(c) > tiny else tiny
            h *= d * c
        if abs(d * c - 1.0) < 1e-15:
            break
    return h


def _betainc(a: float, b: float, x: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def t_sf(t: float, df: float) -> float:
    """P(T > t) for Student's t with df degrees of freedom (df > 0, not necessarily whole)."""
    if not df > 0:
        raise ValueError("df must be above 0")
    if df > 1e7:
        return 1.0 - _N.cdf(t)
    tail = 0.5 * _betainc(df / 2.0, 0.5, df / (df + t * t))
    return tail if t >= 0 else 1.0 - tail


def t_ppf(q: float, df: float) -> float:
    """Quantile of Student's t: safeguarded Newton from the Cornish-Fisher start."""
    if not 0.0 < q < 1.0:
        raise ValueError("q must be in (0, 1)")
    if not df > 0:
        raise ValueError("df must be above 0")
    if q < 0.5:
        return -t_ppf(1.0 - q, df)
    if q == 0.5:
        return 0.0
    z = _N.inv_cdf(q)
    if df > 1e7:
        return z
    lo, hi = 0.0, 1.0
    while 1.0 - t_sf(hi, df) < q:
        lo, hi = hi, hi * 2.0
    x = min(max(z + (z ** 3 + z) / (4 * df) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * df * df), lo), hi)
    logc = math.lgamma((df + 1) / 2) - math.lgamma(df / 2) - 0.5 * math.log(df * math.pi)
    for _ in range(100):
        f = 1.0 - t_sf(x, df) - q
        if f < 0:
            lo = x
        else:
            hi = x
        nxt = x - f / math.exp(logc - (df + 1) / 2 * math.log1p(x * x / df))
        nxt = nxt if lo < nxt < hi else (lo + hi) / 2
        if abs(nxt - x) <= 1e-12 * max(1.0, abs(x)):
            return nxt
        x = nxt
    return x


def t_interval(x, alpha: float) -> Interval:
    """Two-sided (1 - alpha) t interval of the mean: mean +/- t(1 - alpha/2, n - 1) x sd / sqrt(n), sd with ddof 1.
    The sums are exact (math.fsum), so the result does not depend on the order of x, to the last bit. With one value,
    or every value the same, there is no spread to estimate: the interval is the value itself."""
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be in (0, 1)")
    v = _arr(x).ravel().tolist()
    if all(e == v[0] for e in v):
        return Interval(v[0], v[0], v[0])
    n = len(v)
    m = math.fsum(v) / n
    sd = math.sqrt(math.fsum((e - m) ** 2 for e in v) / (n - 1))
    half = t_ppf(1.0 - alpha / 2, n - 1) * sd / math.sqrt(n)
    return Interval(m, m - half, m + half)


def _rank(x) -> np.ndarray:
    a = _arr(x)
    order = a.argsort(kind="mergesort")
    ranks = np.empty(a.size)
    ranks[order] = np.arange(a.size)
    for v in np.unique(a):  # average ties
        m = a == v
        ranks[m] = ranks[m].mean()
    return ranks


def spearman(x, y) -> float:
    rx, ry = _rank(x), _rank(y)
    if rx.std() == 0 or ry.std() == 0:
        return 0.0
    return float(np.corrcoef(rx, ry)[0, 1])


def auroc(scores, labels) -> float:
    s, y = _arr(scores), _arr(labels)
    pos, neg = s[y == 1], s[y == 0]
    if pos.size == 0 or neg.size == 0:
        raise ValueError("auroc needs both classes")
    gt = (pos[:, None] > neg[None, :]).sum()
    eq = (pos[:, None] == neg[None, :]).sum()
    return float((gt + 0.5 * eq) / (pos.size * neg.size))


def brier(probs, labels) -> float:
    p, y = _arr(probs), _arr(labels)
    return float(((p - y) ** 2).mean())
