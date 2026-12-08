"""Deterministic statistics: bootstrap CIs, paired and unpaired differences, and backtest metrics."""
from __future__ import annotations

from dataclasses import dataclass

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
