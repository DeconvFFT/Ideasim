"""Final draw and weights (frame section 4). Pure functions; they run after the leakage probe, in part 2.

Final draw: for each kind k, n_k = min(cases_k, controls_k); take n_k of each class in sha256("20261216:" + name)
order. If the n_k add up to more than 90, scale them down in proportion to exactly 90 (largest remainders, ties to
the library kind first). This reads "the total number of cases" as the cases left after n_k = min(...).

Weights: pi_k is the share of eligible Stage B crates of kind k with y = 1 (Wilson 95 percent interval). A case
weighs pi_k / 0.5 and a control (1 - pi_k) / 0.5, times kind k's share of eligible Stage B crates.
"""
from __future__ import annotations

import math

from . import frame
from .rules_v2 import KIND_LIB, KIND_TOOL
from .selection import stage_b_key

KINDS = (KIND_LIB, KIND_TOOL)
Z95 = 1.959963984540054


def _scale(n: dict, cap: int) -> dict:
    total = sum(n.values())
    if total <= cap:
        return dict(n)
    exact = {k: n[k] * cap / total for k in n}
    out = {k: math.floor(v) for k, v in exact.items()}
    by_rest = sorted(n, key=lambda k: (-(exact[k] - out[k]), KINDS.index(k) if k in KINDS else len(KINDS)))
    for k in by_rest[:cap - sum(out.values())]:
        out[k] += 1
    return out


def final_draw(cases: dict, controls: dict, cap: int = frame.FINAL_MAX_CASES) -> dict:
    kinds = sorted(set(cases) | set(controls), key=lambda k: KINDS.index(k) if k in KINDS else len(KINDS))
    n = _scale({k: min(len(cases.get(k, [])), len(controls.get(k, []))) for k in kinds}, cap)
    return {k: {"cases": sorted(cases.get(k, []), key=stage_b_key)[:n[k]],
                "controls": sorted(controls.get(k, []), key=stage_b_key)[:n[k]]} for k in kinds}


def wilson(successes: int, n: int, z: float = Z95):
    if n == 0:
        return None
    p = successes / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, centre - half), min(1.0, centre + half)


def weights(stage_b_rows) -> dict:
    """stage_b_rows: every crate checked in Stage B, each with kind, eligible and y (None when not eligible)."""
    elig = [r for r in stage_b_rows if r["eligible"]]
    total = len(elig)
    out = {}
    for k in KINDS:
        e = sum(1 for r in elig if r["kind"] == k)
        s = sum(1 for r in elig if r["kind"] == k and r["y"] == 1)
        pi = s / e if e else None
        share = e / total if total else None
        out[k] = {"eligible": e, "successes": s, "pi": pi, "wilson95": wilson(s, e), "share": share,
                  "w_case": None if pi is None else pi / 0.5 * share,
                  "w_control": None if pi is None else (1 - pi) / 0.5 * share}
    return out
