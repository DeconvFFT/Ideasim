"""scripts/control_o22.py measures the shipped control tests' false alarms on honest mock runs (open item O22) and
judges other rules offline on the same shifts. These tests pin its statistics and check that the shifts it keeps
reproduce the shipped verdicts. Only the Claude call is mocked (MockSim)."""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import control_o22 as o  # noqa: E402

from ideasim import stats  # noqa: E402


def test_wilson_interval_matches_known_values():
    lo, hi = o.wilson(5, 10)
    assert (round(lo, 4), round(hi, 4)) == (0.2366, 0.7634)
    lo, hi = o.wilson(0, 10)
    assert lo == 0.0 and round(hi, 4) == 0.2775


@pytest.mark.parametrize("p, df, want", [(0.975, 10, 2.228139), (0.995, 20, 2.845340), (0.975, 14, 2.144787),
                                         (0.025, 10, -2.228139)])
def test_t_quantile_matches_tables(p, df, want):
    assert o.t_quantile(p, df) == pytest.approx(want, abs=1e-5)


def test_the_shipped_interval_is_the_one_stats_paired_diff_gives():
    rng = np.random.default_rng(1)
    for n in (15, 81):
        d = rng.choice([-1.0, 0.0, 0.0, 0.0, 1.17], n)
        ref = stats.paired_diff(d, np.zeros(n), seed=2211, n_boot=2000, alpha=0.0125)
        assert o.shipped_interval(d, 0.0125, 2211) == (ref.lo, ref.hi)
    assert o.shipped_interval(np.zeros(15), 0.0125, 1) == (0.0, 0.0)


def test_sign_flip_p_value_is_exact_for_one_signed_shifts():
    assert o.signflip_p(np.zeros(20), 1) == 1.0
    d = np.r_[np.ones(8), np.zeros(30)]  # all 8 nonzero shifts positive: exact two-sided p = 2 / 2**8
    assert o.signflip_p(d, 5) == pytest.approx(2 / 256, abs=0.003)
    assert o.signflip_p(np.r_[np.ones(4), -np.ones(4)], 5) == 1.0


def test_t_and_bca_intervals_agree_with_the_percentile_interval_on_large_normal_samples():
    d = np.random.default_rng(3).normal(0.2, 1, 400)
    p, t, b = o.shipped_interval(d, 0.05, 9), o.t_interval(d, 0.05), o.bca_interval(d, 0.05, 9)
    assert max(abs(p[0] - t[0]), abs(p[1] - t[1]), abs(p[0] - b[0]), abs(p[1] - b[1])) < 0.03


def test_every_rule_fails_a_large_shift_and_passes_no_shift():
    d = np.r_[np.full(30, 1.0), np.zeros(51)]
    assert o.verdicts(d, 0.0125, 4) == {r: False for r in o.RULES}
    assert o.verdicts(np.zeros(81), 0.0125, 4) == {r: True for r in o.RULES}


def test_conditional_size_needs_two_nonzero_shifts_and_is_a_share():
    rng = np.random.default_rng(0)
    assert o.conditional_size(np.r_[1.0, np.zeros(14)], 0.025, 1, 50, rng) == 0.0
    s = o.conditional_size(np.r_[np.ones(6), np.zeros(9)], 0.025, 1, 200, rng)
    assert 0.0 < s < 0.2  # one sign in 6 nonzero shifts (2 / 64 of draws) fails the shipped interval


def test_exact_and_chi_square_block_tests():
    assert o.exact_rx2_p([0, 5], [5, 5]) == pytest.approx(2 / 252)
    assert o.exact_rx2_p([3, 3, 3], [50, 50, 50]) == pytest.approx(1.0)
    x, df = o.chi2_rx2([10, 20, 30], [100, 100, 100])
    assert df == 2 and o.chi2_sf_even(x, 2) == pytest.approx(math.exp(-x / 2))
    assert o.binom_cdf(1, 60, 0.0) == 1.0


def test_collect_one_keeps_the_shifts_of_every_shipped_test():
    r = o.collect_one(("honest", 0.0, 2001, "pocket-bookkeeper.md", 0.15, 5))
    assert [t["check"] for t in r["tests"]] == ["framing-own", "framing-competitor"] * 2 + ["order-wording"] * 2
    for t in r["tests"]:
        assert o.verdicts(o.shifts(t), t["alpha"], t["bseed"])["shipped"] == t["passed"]
        assert round(float(o.shifts(t).mean()), 4) == t["shift"]
    assert r["n_personas"] == 15 and r["top"] == "self-serve"


def test_conditional_size_uses_the_shipped_interval():
    d = np.r_[np.full(5, 1.17), np.full(2, -1.0), np.zeros(38)]
    want = []
    rng = np.random.default_rng(9)
    for _ in range(30):
        s = np.abs(d) * (rng.integers(0, 2, d.size) * 2.0 - 1.0)
        want.append(not o.holds_zero(*o.shipped_interval(s, 0.0125, 77)))
    assert o.conditional_size(d, 0.0125, 77, 30, np.random.default_rng(9)) == pytest.approx(np.mean(want))
