import math
from statistics import NormalDist

import numpy as np
import pytest
from hypothesis import given, settings, strategies as st

from ideasim import stats


def test_ci_contains_the_mean_and_is_deterministic():
    x = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    lo, hi = stats.bootstrap_ci(x, seed=1)
    assert lo < np.mean(x) < hi
    assert stats.bootstrap_ci(x, seed=1) == (lo, hi)


def test_constant_data_has_zero_width_ci():
    assert stats.bootstrap_ci([3.0] * 20, seed=0) == (3.0, 3.0)


def test_ci_narrows_with_more_data():
    rng = np.random.default_rng(0)
    small = rng.normal(0, 1, 20)
    big = rng.normal(0, 1, 2000)
    w = lambda ci: ci[1] - ci[0]
    assert w(stats.bootstrap_ci(big, seed=0)) < w(stats.bootstrap_ci(small, seed=0)) / 3


def test_95_ci_coverage_is_close_to_nominal():
    rng = np.random.default_rng(42)
    hits = 0
    trials = 300
    for t in range(trials):
        x = rng.normal(5.0, 2.0, 40)
        lo, hi = stats.bootstrap_ci(x, seed=t, n_boot=1000)
        hits += lo <= 5.0 <= hi
    assert 0.88 <= hits / trials <= 0.99


def test_paired_bootstrap_detects_a_real_difference_and_not_a_null_one():
    rng = np.random.default_rng(3)
    a = rng.normal(0.5, 1, 80)
    b = a - 0.6 + rng.normal(0, 0.3, 80)
    d = stats.paired_diff(a, b, seed=0)
    assert d.lo > 0 and d.p < 0.01
    null = stats.paired_diff(a, a + rng.normal(0, 0.3, 80), seed=0)
    assert null.lo < 0 < null.hi


def test_unpaired_diff_ci():
    a = [4, 5, 4, 5, 4, 5, 4, 5]
    b = [1, 2, 1, 2, 1, 2, 1, 2]
    d = stats.diff(a, b, seed=0)
    assert d.lo > 2 and d.estimate == pytest.approx(3.0)


def test_empty_input_is_an_error():
    with pytest.raises(ValueError):
        stats.bootstrap_ci([], seed=0)


@given(st.lists(st.floats(-100, 100, allow_nan=False), min_size=1, max_size=50), st.integers(0, 10**6))
@settings(max_examples=100, deadline=None)
def test_property_ci_is_ordered_and_within_data_range(x, seed):
    lo, hi = stats.bootstrap_ci(x, seed=seed, n_boot=200)
    assert min(x) - 1e-9 <= lo <= hi <= max(x) + 1e-9


def test_spearman_auroc_brier():
    assert stats.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert stats.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
    assert stats.auroc([0.9, 0.8, 0.2, 0.1], [1, 1, 0, 0]) == 1.0
    assert stats.auroc([0.5, 0.5, 0.5, 0.5], [1, 1, 0, 0]) == 0.5
    assert stats.brier([1.0, 0.0], [1, 0]) == 0.0
    assert stats.brier([0.5, 0.5], [1, 0]) == 0.25


# --- Student t, for the framing and order controls' t interval (owner decision O22) ---------------------------------

# Two-sided t table values to 6 decimals. The 0.99375 and 0.9875 rows are the levels of a framing and an order test
# with two targets (alpha 0.05 / 4 and 0.05 / 2, half in each tail); they were computed one-off from the regularized
# incomplete beta function in mpmath at 40 digits, and the closed-form check below confirms them independently.
T_TABLE = [(0.975, 1, 12.706205), (0.995, 1, 63.656741), (0.9995, 1, 636.619249), (0.995, 2, 9.924843),
           (0.975, 4, 2.776445), (0.975, 10, 2.228139), (0.9995, 10, 4.586894), (0.995, 20, 2.845340),
           (0.975, 30, 2.042272), (0.975, 120, 1.979930), (0.99375, 10, 3.038243), (0.99375, 14, 2.863994),
           (0.9875, 14, 2.509569), (0.99375, 79, 2.556180), (0.9875, 79, 2.284926)]
# Upper-tail levels a control test can use: framing 1 - 0.05 / (4 k) and order 1 - 0.05 / (2 k) for k = 1..4 targets.
CONTROL_LEVELS = sorted({1 - 0.05 / (4 * k) for k in range(1, 5)} | {1 - 0.05 / (2 * k) for k in range(1, 5)})


@pytest.mark.parametrize("p, df, want", T_TABLE)
def test_t_quantile_matches_t_tables(p, df, want):
    assert stats.t_ppf(p, df) == pytest.approx(want, abs=5.1e-7)
    assert stats.t_ppf(1 - p, df) == pytest.approx(-want, abs=5.1e-7)


def _t_cdf_closed_form(t: float, df: int) -> float:
    """Student t CDF for whole df from its closed form (Abramowitz and Stegun 26.7.3 and 26.7.4): sums of powers of
    cos(theta), theta = atan(|t| / sqrt(df)). No special function, so it checks stats.t_ppf independently."""
    th = math.atan(abs(t) / math.sqrt(df))
    s, c = math.sin(th), math.cos(th)
    if df % 2 == 0:  # A = sin(th) [1 + 1/2 cos^2 + (1 3)/(2 4) cos^4 + ... + cos^(df - 2)]
        term = total = 1.0
        for k in range(1, df // 2):
            term *= c * c * (2 * k - 1) / (2 * k)
            total += term
        a = s * total
    else:  # A = 2/pi [th + sin(th) (cos + 2/3 cos^3 + ... + cos^(df - 2))]; df = 1 is 2 th / pi
        term = total = c if df > 1 else 0.0
        for k in range(1, (df - 1) // 2):
            term *= c * c * (2 * k) / (2 * k + 1)
            total += term
        a = 2 / math.pi * (th + s * total)
    return 0.5 + math.copysign(a / 2, t)


def _closed_form_quantile(p: float, df: int) -> float:
    lo, hi = 0.0, 1.0
    while _t_cdf_closed_form(hi, df) < p:
        lo, hi = hi, 2 * hi
    for _ in range(200):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if _t_cdf_closed_form(mid, df) < p else (lo, mid)
    return (lo + hi) / 2


@pytest.mark.parametrize("df", [1, 2, 3, 4, 5, 13, 14, 15, 44, 79, 80, 81, 242])
def test_t_quantile_at_every_control_level_matches_the_closed_form(df):
    """Down to the smallest tail a control uses (0.05 / 16 = 0.3125%, framing with four targets), and down to one
    degree of freedom (two personas), where the tail is heaviest."""
    for p in CONTROL_LEVELS:
        assert stats.t_ppf(p, df) == pytest.approx(_closed_form_quantile(p, df), rel=1e-9), p
    assert _closed_form_quantile(0.99375, 14) == pytest.approx(2.863994, abs=5e-7)  # the table row above


@pytest.mark.parametrize("p", [0.975, 0.99375])
def test_t_quantile_falls_to_the_normal_quantile_as_df_grows(p):
    z = NormalDist().inv_cdf(p)
    dfs = (10, 100, 1000, 10**4, 10**5, 10**6)
    ts = [stats.t_ppf(p, df) for df in dfs]
    assert all(a > b > z for a, b in zip(ts, ts[1:]))
    for df, t in zip(dfs[2:], ts[2:]):  # the first Cornish-Fisher term, (z^3 + z) / (4 df), is the gap
        assert t - z == pytest.approx((z ** 3 + z) / (4 * df), rel=0.01), df


@pytest.mark.parametrize("p, df", [(0.0, 5), (1.0, 5), (-0.1, 5), (0.975, 0), (0.975, -2)])
def test_t_quantile_refuses_a_level_outside_0_1_and_df_below_or_at_0(p, df):
    with pytest.raises(ValueError):
        stats.t_ppf(p, df)


def test_t_survival_is_one_minus_the_cdf_at_the_quantile():
    for p in CONTROL_LEVELS:
        for df in (1, 4, 14, 80):
            assert 1 - stats.t_sf(stats.t_ppf(p, df), df) == pytest.approx(p, abs=1e-12)
    assert stats.t_sf(0.0, 7) == pytest.approx(0.5) and stats.t_sf(-1.0, 7) == pytest.approx(1 - stats.t_sf(1.0, 7))


def test_the_t_distribution_is_the_backtests_own():
    """stats keeps a copy of backtest.t_ppf and t_sf so the controls need not import the backtest; the copies must
    not drift apart."""
    from ideasim import backtest as bt
    for p in [0.6, 0.9, 0.975, 0.999, *CONTROL_LEVELS]:
        for df in (1, 2, 3, 7, 14, 44, 80, 1000, 2.5):
            assert stats.t_ppf(p, df) == bt.t_ppf(p, df) and stats.t_sf(p * 4, df) == bt.t_sf(p * 4, df)


def test_t_interval_is_the_mean_plus_minus_t_times_the_sample_sd_over_root_n():
    # 1..5: mean 3, sample sd sqrt(10 / 4), so sd / sqrt(5) = sqrt(0.5); t(0.975, 4) = 2.776445
    iv = stats.t_interval([1.0, 2.0, 3.0, 4.0, 5.0], 0.05)
    assert iv.estimate == 3.0
    assert (iv.lo, iv.hi) == (pytest.approx(3 - 2.776445 * math.sqrt(0.5), abs=1e-6),
                              pytest.approx(3 + 2.776445 * math.sqrt(0.5), abs=1e-6))
    d = [1.17, 1.17, -0.72] + [0.0] * 8  # mock-like shifts, 11 personas, at 98.75%: t(0.99375, 10) = 3.038243
    m = sum(d) / 11
    se = math.sqrt(sum((x - m) ** 2 for x in d) / 10) / math.sqrt(11)
    iv = stats.t_interval(d, 0.0125)
    assert (iv.estimate, iv.lo, iv.hi) == (pytest.approx(m, abs=1e-15), pytest.approx(m - 3.038243 * se, abs=1e-6),
                                           pytest.approx(m + 3.038243 * se, abs=1e-6))


@pytest.mark.parametrize("x", [[0.4], [0.0], [-1.17] * 15, [0.0] * 15, [2.5] * 2])
def test_t_interval_with_no_spread_to_estimate_is_the_point(x):
    """One value, or every value the same: the sample sd is 0 or undefined, and the interval is the mean itself."""
    iv = stats.t_interval(x, 0.0125)
    assert iv.estimate == iv.lo == iv.hi == x[0]


@pytest.mark.parametrize("alpha", [0.0, 1.0, -0.05, 1.5])
def test_t_interval_refuses_an_empty_sample_and_an_alpha_outside_0_1(alpha):
    with pytest.raises(ValueError):
        stats.t_interval([], 0.05)
    with pytest.raises(ValueError):
        stats.t_interval([1.0, 2.0], alpha)


@given(st.lists(st.floats(-5, 5, allow_nan=False), min_size=1, max_size=60), st.randoms(use_true_random=False),
       st.sampled_from([0.0125, 0.025, 0.05]))
@settings(max_examples=200, deadline=None)
def test_t_interval_does_not_depend_on_the_order_of_the_values_to_the_last_bit(x, rnd, alpha):
    """Sums are exact (math.fsum), so a report and a re-computation that lists the personas in another order agree
    exactly, not just to the last printed digit."""
    y = list(x)
    rnd.shuffle(y)
    assert stats.t_interval(y, alpha) == stats.t_interval(x, alpha)


@given(st.lists(st.floats(-5, 5, allow_nan=False), min_size=2, max_size=60), st.sampled_from([0.0125, 0.025]))
@settings(max_examples=200, deadline=None)
def test_t_interval_is_ordered_and_centred_on_the_mean(x, alpha):
    iv = stats.t_interval(x, alpha)
    assert iv.lo <= iv.estimate <= iv.hi
    assert iv.hi - iv.estimate == pytest.approx(iv.estimate - iv.lo, abs=1e-9)
    assert iv.estimate == pytest.approx(float(np.mean(x)), abs=1e-12)
