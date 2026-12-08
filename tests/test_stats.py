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
