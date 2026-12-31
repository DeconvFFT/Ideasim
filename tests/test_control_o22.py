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


# --- added after the O22 review: analysis, its tables and the pool-free null ---

FRAMING, ORDER = ("framing-own", "framing-competitor"), ("order-wording",)
PROBE, TOP = "ref:probe/probe-1", "self-serve"


def _test(check, target, fail, n=15):
    """A test whose shifts are all 0 (every rule passes) or all +1 (every rule fails)."""
    alpha = 0.0125 if check in FRAMING else 0.025
    return {"check": check, "target": target, "shift": 1.0 if fail else 0.0, "lo": 0.0, "hi": 0.0, "passed": not fail,
            "alpha": alpha, "bseed": 7, "n": n, "nz": [[i, 1.0] for i in range(n)] if fail else []}


def _row(idea, seed, fails=(), n=15):
    """An honest run of idea at seed; fails holds the (check, target) pairs that fail."""
    tests = [_test(ch, tg, (ch, tg) in fails, n) for tg in (PROBE, TOP) for ch in FRAMING] + \
        [_test("order-wording", tg, ("order-wording", tg) in fails, n) for tg in (PROBE, TOP)]
    return {"cond": "honest", "strength": 0.0, "seed": seed, "idea": idea, "sampling": 0.15, "per_segment": n // 3,
            "n_personas": n, "top": TOP, "tests": tests,
            "control_passed": {c: all(t["passed"] for t in tests if t["check"] in chs)
                               for c, chs in o.CONTROLS.items()}}


def _rows():
    """Two ideas, three 4-seed blocks. The probe is the same test in both ideas: it fails competitor framing in seed
    2001 and order in 2002. Top offers: pocket fails own framing in 2000 and 3000 and order in 3000; wifi fails order
    in 2003 and competitor framing in 4001."""
    probe = {2001: {("framing-competitor", PROBE)}, 2002: {("order-wording", PROBE)}}
    top = {"pocket-bookkeeper.md": {2000: {("framing-own", TOP)}, 3000: {("framing-own", TOP), ("order-wording", TOP)}},
           "wifi-juicer.md": {2003: {("order-wording", TOP)}, 4001: {("framing-competitor", TOP)}}}
    return [_row(idea, s, probe.get(s, set()) | top[idea].get(s, set()))
            for idea in top for b in (2000, 3000, 4000) for s in range(b, b + 4)]


def test_role_tells_the_probe_from_the_top_offer():
    assert o.role("ref:probe/probe-1") == "probe"
    assert o.role("self-serve") == "top"


def test_control_failed_needs_every_test_of_the_control_to_pass():
    r = _row("pocket-bookkeeper.md", 2000, {("framing-own", TOP)})
    o.judge_rows([r], procs=1)
    assert o.control_failed(r, "framing_flip", "shipped") is True  # one of its four tests failed
    assert o.control_failed(r, "order_wording", "shipped") is False
    both = _row("pocket-bookkeeper.md", 2001, {("order-wording", PROBE), ("order-wording", TOP)})
    o.judge_rows([both], procs=1)
    assert o.control_failed(both, "order_wording", "t") is True


def test_judge_rows_refuses_a_verdict_that_differs_from_the_report():
    r = _row("pocket-bookkeeper.md", 2000, {("framing-own", TOP)})
    t = next(t for t in r["tests"] if t["check"] == "framing-own" and t["target"] == TOP)
    t["passed"] = True  # the report says pass; the kept shifts (all +1) fail; the control's outcome agrees with them
    with pytest.raises(RuntimeError, match="differs from the report"):
        o.judge_rows([r], procs=1)


def test_nominal_split_is_read_from_the_shipped_controls():
    from ideasim import controls
    two = o.nominal_split()
    assert two["framing_flip"]["per_test_alpha"] == controls.ALPHA / 4 and two["framing_flip"]["tests"] == 4
    assert two["order_wording"]["per_test_alpha"] == controls.ALPHA / 2 and two["order_wording"]["tests"] == 2
    three = o.nominal_split(3)  # one more probe: the split follows controls.py, it is not a constant here
    assert three["framing_flip"]["per_test_alpha"] == controls.ALPHA / 6 and three["order_wording"]["tests"] == 3
    rows = _rows()
    rows[0]["tests"][0]["alpha"] = 0.025  # a run that did not use the shipped split
    with pytest.raises(RuntimeError, match="shipped split"):
        o.check_split(rows, two)


def test_analyse_counts_a_small_synthetic_row_set():
    res = o.analyse(_rows(), draws=3, procs=1, pool=False)
    assert res["nominal"] == o.nominal_split()
    assert res["nominal"]["framing_flip"]["per_test_alpha"] == 0.0125
    assert res["nominal"]["order_wording"]["per_test_alpha"] == 0.025
    assert res["blocks"] == ["2000-2199", "3000-3199", "4000-4199"]
    want = {("pocket-bookkeeper.md", "framing_flip"): [2, 1, 0], ("pocket-bookkeeper.md", "order_wording"): [1, 1, 0],
            ("wifi-juicer.md", "framing_flip"): [1, 0, 1], ("wifi-juicer.md", "order_wording"): [2, 0, 0]}
    for (idea, c), ks in want.items():
        for b, k in zip(res["blocks"], ks):
            assert res["by_block"][f"{idea}|15|{b}"][c]["shipped"] == {"k": k, "n": 4}
            assert res["by_block"][f"{idea}|15|{b}"][c]["signflip"]["k"] == k  # all-or-nothing shifts: rules agree
        assert res["pooled"][f"{idea}|15"][c]["shipped"]["k"] == sum(ks)
        assert res["block_test"][f"{idea}|15|{c}"]["fails"] == ks
        assert res["block_test"][f"{idea}|15|{c}"]["p_exact"] == pytest.approx(o.exact_rx2_p(ks, [4, 4, 4]))
    lo, hi = res["pooled"]["pocket-bookkeeper.md|15"]["framing_flip"]["shipped"]["block_t"]
    half = o.t_quantile(0.975, 2) * 0.25 / math.sqrt(3)  # block rates 0.5, 0.25, 0: mean 0.25, sd 0.25
    assert (lo, hi) == (pytest.approx(max(0.0, 0.25 - half)), pytest.approx(0.25 + half))
    ov = res["block_test"]["pocket-bookkeeper.md|15|framing_flip"]["old_vs_rest"]
    assert (ov["old"], ov["rest"]) == ([2, 4], [1, 8])
    # failing tests by target, the probe counted once
    assert res["by_target"]["15"] == {"failing_tests": 7, "probe": 2, "top": 5, "framing-own": 2,
                                      "framing-competitor": 2, "order-wording": 3, "top|pocket-bookkeeper.md": 3,
                                      "top|wifi-juicer.md": 2}
    assert res["per_test"]["order-wording|probe|15"]["shipped"] == {"k": 1, "n": 12, "blocks": [1, 0, 0]}
    assert res["observed_per_test"]["framing-own|15"]["t"] == {"k": 2, "n": 36}
    assert res["dependence"]["pocket-bookkeeper.md|15|framing_flip"] == {"sum_of_test_failures": 3, "runs_failed": 3,
                                                                         "runs": 12}
    assert res["pool_free"]["per_test"]["order-wording|15"]["tests"] == 36
    assert res["pool_free"]["per_test"]["order-wording|15"]["shipped"]["n"] == 36 * 3
    assert res["power"]["honest|0.0|15"]["framing_flip"]["nominal"]["shipped"] == {"k": 5, "n": 24}
    assert res["probe_identical_across_ideas"] == {"seed_size_pairs": 12, "identical": 12}
    lines = o.render(res)
    lo, hi = o.wilson(3, 12)
    assert f"| pocket | 15 | 2 | 1 | 0 | 3/12 (25.0) | {100 * lo:.1f}-{100 * hi:.1f} |" in "\n".join(lines)
    assert "| 15 | 7 | 2 | 3 | 2 | 2 | 2 | 3 |" in lines
    assert max(len(line) for line in lines) <= 120


def test_render_rounds_once_from_the_raw_counts():
    assert o._pct({"k": 38, "n": 600}) == "38/600 (4.6-8.6)"  # Wilson lower bound 4.649%, not 4.7
    assert o._pct({"k": 58, "n": 600}) == "58/600 (7.6-12.3)"  # 7.552%, not 7.5
    assert o._share_ci({"k": 1, "n": 8}) == "12.50 (2.24-47.09)"


def test_percentile_level_is_where_the_shipped_interval_starts_to_leave_out_zero():
    rng = np.random.default_rng(4)
    for i in range(300):
        d = rng.choice([-1.17, -0.72, 0.0, 0.0, 0.0, 0.0, 0.72, 1.0, 1.17], int(rng.choice([15, 45, 81])))
        if np.all(d == d[0]):
            continue
        boots = o.boot_means(d, i)
        level = o.percentile_level(boots)
        for alpha in (0.0125, 0.025, 0.05, level * 0.999, level * 1.001):
            if 0 < alpha < 1:
                lo, hi = np.quantile(boots, [alpha / 2, 1 - alpha / 2])
                assert (level < alpha) == (not o.holds_zero(lo, hi))
    assert o.percentile_level(np.full(10, 0.3)) == 0.0
    assert o.percentile_level(np.zeros(10)) == math.inf


def test_judge_statistics_cut_like_the_verdicts():
    rng = np.random.default_rng(8)
    for i in range(60):
        d = rng.choice([-1.0, 0.0, 0.0, 0.0, 1.17], 45)
        v, s = o.judge(d, 0.025, i)
        assert v == o.verdicts(d, 0.025, i)
        for rule in o.STAT_RULES:
            assert bool(o.fails_at(rule, s[rule], o.nominal_cut(rule, 0.025, 45))) == (not v[rule])


@pytest.mark.parametrize("rule", o.STAT_RULES)
def test_calibrate_cut_fails_at_most_alpha_and_no_cut_fails_more_within_alpha(rule):
    rng = np.random.default_rng(11)
    for _ in range(50):
        stats = rng.choice(np.round(rng.random(40), 3), int(rng.integers(50, 400)))  # many ties
        alpha = float(rng.choice([0.0125, 0.025, 0.1]))
        cut = o.calibrate_cut(stats, rule, alpha)
        k = int(np.sum(o.fails_at(rule, stats, cut)))
        assert k <= alpha * stats.size + 1e-9
        better = [int(np.sum(o.fails_at(rule, stats, c))) for c in np.unique(np.r_[stats, 0.0, 2.0])]
        assert k == max(x for x in better if x <= alpha * stats.size + 1e-9)


def test_pool_free_test_applies_each_rule_to_each_sign_draw():
    d = np.r_[np.full(4, 1.17), np.full(3, -0.72), np.zeros(38)]
    res = o.pool_free_test((d, 0.0125, 77, 25, 5))
    assert res["mismatch"] == 0
    rng = np.random.default_rng(5)
    for j in range(25):
        s = np.abs(d) * (rng.integers(0, 2, d.size) * 2.0 - 1.0)
        v = o.verdicts(s, 0.0125, 77)
        for rule in ("shipped", "t", "bca"):
            assert res["fail"][rule][j] == (not v[rule])
        # the sign-flip p-value is a randomization p-value of this draw: near the exact one over all 2^7 signs
        nz = np.abs(d[d != 0])
        signs = np.array(np.meshgrid(*[[-1.0, 1.0]] * nz.size)).reshape(nz.size, -1).T
        exact = np.mean(np.abs(signs @ nz) >= abs(s.sum()) - 1e-9)
        assert res["stat"]["signflip"][j] == pytest.approx(exact, abs=0.02)
        assert res["fail"]["signflip"][j] == (res["stat"]["signflip"][j] <= 0.0125)
    zero = o.pool_free_test((np.zeros(15), 0.025, 1, 4, 2))
    assert not any(zero["fail"][r].any() for r in o.RULES)


def test_fast_exact_test_matches_full_enumeration():
    import itertools
    for ks, ns in (([1, 4, 0], [5, 6, 4]), ([2, 0, 3, 1], [4, 3, 5, 2]), ([8, 11, 11, 25, 9], [200] * 5)):
        if sum(ns) > 30:
            assert o.exact_rx2_p(ks, ns) == pytest.approx(0.00783, abs=5e-5)  # the reviewer's 0.008
            continue
        K = sum(ks)

        def lp(t):
            return sum(math.log(math.comb(n, k)) for k, n in zip(t, ns)) - math.log(math.comb(sum(ns), K))

        tables = [t for t in itertools.product(*[range(n + 1) for n in ns]) if sum(t) == K]
        want = sum(math.exp(lp(t)) for t in tables if lp(t) <= lp(ks) + 1e-9)
        assert o.exact_rx2_p(ks, ns) == pytest.approx(want)


def test_block_t_interval_takes_its_width_from_the_spread_between_blocks():
    m, lo, hi = o.block_t_interval([8, 11, 11, 25, 9], [200] * 5)
    r = np.array([8, 11, 11, 25, 9]) / 200
    half = 2.776445 * r.std(ddof=1) / math.sqrt(5)
    assert (m, lo, hi) == (pytest.approx(r.mean()), pytest.approx(r.mean() - half), pytest.approx(r.mean() + half))
    assert o.block_t_interval([0, 0, 0], [200] * 3) == (0.0, 0.0, 0.0)


def test_block_chi2_is_the_summed_pearson_chi_square_of_each_column():
    rng = np.random.default_rng(3)
    F = (rng.random((40, 5)) < 0.2).astype(int)
    F[:, 4] = 0  # a column that never fails carries no information and is left out
    labels = np.repeat(np.arange(4), 10)
    want = sum(o.chi2_rx2([int(F[labels == b, g].sum()) for b in range(4)], [10] * 4)[0] for g in range(4))
    assert o.block_chi2(F, labels, 4)[0] == pytest.approx(want)


def test_block_perm_test_keeps_linked_columns_linked():
    rng = np.random.default_rng(5)
    F = (rng.random((60, 3)) < 0.15).astype(int)
    labels = np.repeat(np.arange(3), 20)
    one = o.block_perm_test(F, labels, 3, perms=2000, seed=1)
    twice = o.block_perm_test(np.hstack([F, F]), labels, 3, perms=2000, seed=1)
    # a copy doubles the statistic and its df but adds no information: the shuffled p must not move
    assert twice["chi2"] == pytest.approx(2 * one["chi2"]) and twice["df"] == 2 * one["df"]
    assert twice["p_perm"] == one["p_perm"]
    assert twice["p_df"] != pytest.approx(one["p_df"])  # the chi-square law on the df treats the copy as new data
    blocky = np.zeros((60, 1), int)
    blocky[:8, 0] = 1  # every failure in block 0
    assert o.block_perm_test(blocky, labels, 3, perms=2000, seed=1)["p_perm"] < 0.01


def test_seed_matrices_take_each_seed_with_all_its_runs():
    rows = _rows()
    o.judge_rows(rows, procs=1)
    labels, mats = o.seed_matrices(rows, ["2000-2199", "3000-3199", "4000-4199"])
    assert labels.tolist() == [0] * 4 + [1] * 4 + [2] * 4
    F = mats["control|framing_flip|shipped"]  # columns: pocket at 15, wifi at 15
    assert F[:, 0].tolist() == [1, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0]
    assert F[:, 1].tolist() == [0, 1, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0]
    T = mats["test|order_wording|shipped"]  # the probe once, then each idea's top offer
    assert T.shape == (12, 3) and T[:, 0].tolist() == [0, 0, 1] + [0] * 9 and int(T.sum()) == 3
    odd = _rows()
    odd[-1] = _row("wifi-juicer.md", 4003, {("order-wording", PROBE)})  # the probe fails in one idea only
    o.judge_rows(odd, procs=1)
    with pytest.raises(ValueError, match="differs between runs"):
        o.seed_matrices(odd, ["2000-2199", "3000-3199", "4000-4199"])


def test_shift_sizes_count_the_probe_once():
    rows = _rows()  # 12 seeds x 2 ideas; the probe's 3 tests are the same in both ideas; 7 distinct tests fail
    o.judge_rows(rows, procs=1)
    sz = o.shift_sizes(rows)
    assert (sz["shifts"], sz["zero"]) == (12 * 9 * 15, 12 * 9 * 15 - 7 * 15)
    assert (sz["shifts_probe_per_idea"], sz["zero_probe_per_idea"]) == (12 * 12 * 15, 12 * 12 * 15 - 9 * 15)
    assert sz["nonzero_sizes"] == {"1.00": 7 * 15}


def test_block_perm_leaves_each_block_out_in_turn():
    rows = _rows()
    o.judge_rows(rows, procs=1)
    blocks = ["2000-2199", "3000-3199", "4000-4199"]
    res = o.block_perm(rows, blocks, perms=500)
    labels, mats = o.seed_matrices(rows, blocks)
    F = mats["control|framing_flip|shipped"]
    keep = labels != 1  # without 3000-3199: 2000 stays block 0, 4000 becomes block 1
    want = o.block_perm_test(F[keep], np.where(labels[keep] == 2, 1, 0), 2, perms=500)["p_perm"]
    assert res["control|framing_flip|shipped"]["without"]["3000-3199"] == want
    assert set(res["control|framing_flip|shipped"]["without"]) == set(blocks)


# --- added after the O22 verifier's mutation run: formulas the notes rely on ---


def test_t_interval_is_mean_plus_minus_t_times_the_sample_sd_over_root_n():
    # 1..5: mean 3, sample sd sqrt(10 / 4), so sd / sqrt(5) = sqrt(0.5); t(0.975, 4) = 2.776445 from a t table
    lo, hi = o.t_interval([1.0, 2.0, 3.0, 4.0, 5.0], 0.05)
    assert (lo, hi) == (pytest.approx(3 - 2.776445 * math.sqrt(0.5), abs=1e-5),
                        pytest.approx(3 + 2.776445 * math.sqrt(0.5), abs=1e-5))
    d = [1.17, 1.17, -0.72] + [0.0] * 8  # mock-like shifts, 11 personas: t(0.975, 10) = 2.228139
    m = sum(d) / 11
    se = math.sqrt(sum((x - m) ** 2 for x in d) / 10) / math.sqrt(11)
    lo, hi = o.t_interval(d, 0.05)
    assert (lo, hi) == (pytest.approx(m - 2.228139 * se, abs=1e-5), pytest.approx(m + 2.228139 * se, abs=1e-5))


def test_pool_free_sign_flip_p_counts_the_draw_itself():
    # p = (1 + flips with |sum| >= |draw sum|) / (N_FLIP + 1): a draw no flip can fall below has p exactly 1
    one = o.pool_free_test((np.r_[0.72, np.zeros(14)], 0.025, 3, 20, 4))
    assert one["stat"]["signflip"].tolist() == [1.0] * 20  # one nonzero shift: every flip ties the draw
    d = np.r_[1.0, 1.0, np.zeros(13)]
    res = o.pool_free_test((d, 0.025, 3, 40, 6))
    rng = np.random.default_rng(6)
    opposite = 0
    for j in range(40):
        s = np.abs(d) * (rng.integers(0, 2, d.size) * 2.0 - 1.0)
        p = res["stat"]["signflip"][j]
        if s.sum() == 0:  # opposite signs: |sum| 0, the smallest any flip can give
            opposite += 1
            assert p == 1.0
        else:  # one sign: |sum| 2, which half the flips reach
            assert 0.45 < p < 0.55
        assert res["fail"]["signflip"][j] == (p <= 0.025)
    assert 0 < opposite < 40


def test_pool_free_shipped_rule_cuts_the_bootstrap_at_alpha_over_two():
    d = np.r_[np.full(5, 1.17), np.full(4, -0.72), np.full(3, 1.0), np.zeros(3)]
    res = o.pool_free_test((d, 0.2, 77, 60, 8))  # a wide alpha, so some draws' attained level is in [alpha, 2 alpha)
    assert res["mismatch"] == 0
    rng = np.random.default_rng(8)
    window = 0
    for j in range(60):
        s = np.abs(d) * (rng.integers(0, 2, d.size) * 2.0 - 1.0)
        assert res["fail"]["shipped"][j] == (not o.holds_zero(*o.shipped_interval(s, 0.2, 77)))
        lo, hi = np.quantile(o.boot_means(s, 77), [0.2, 0.8])
        window += o.holds_zero(*o.shipped_interval(s, 0.2, 77)) != o.holds_zero(lo, hi)
    assert window > 0  # some draws hold 0 at [alpha / 2, 1 - alpha / 2] and not at [alpha, 1 - alpha]


def test_bca_counts_ties_at_the_estimate_as_half():
    # 500 bootstrap means below the estimate, 1,000 equal to it, 500 above: with ties counted half, z0 = 0; the
    # shifts are symmetric, so the acceleration is 0 too, and BCa is the percentile interval
    d = np.array([-1.0, 0.0, 1.0])
    boots = np.r_[np.linspace(-1.0, -0.01, 500), np.zeros(1000), np.linspace(0.01, 1.0, 500)]
    lo, hi = o._bca_from(d, boots, 0.05)
    want = np.quantile(boots, [0.025, 0.975])
    assert (lo, hi) == (pytest.approx(want[0]), pytest.approx(want[1]))
    assert lo < 0 < hi


def _pool_free_rows(runs=8, n=15):
    """One idea's honest runs whose tests are all 0 except the top offer's own framing and both order tests, which
    have 15 distinct shift sizes (so a share of sign draws fails, and the statistics rarely tie)."""
    rows = [_row("pocket-bookkeeper.md", 2000 + i, n=n) for i in range(runs)]
    sizes = [[i, 0.5 + 0.07 * i] for i in range(n)]
    for r in rows:
        for t in r["tests"]:
            if (t["check"], t["target"]) == ("framing-own", TOP) or t["check"] == "order-wording":
                t["nz"], t["shift"] = sizes, float(np.mean([v for _, v in sizes]))
    return rows


def test_pool_free_family_fails_a_run_draw_when_any_of_its_tests_fails():
    out = o.pool_free(_pool_free_rows(), o.nominal_split(), draws=100, procs=1)
    fam = out["family"]["framing_flip|pocket-bookkeeper.md|15"]
    one = out["by_target"]["framing-own|top|pocket-bookkeeper.md|15"]  # the control's only test that can fail
    for rule in o.RULES:
        assert fam[rule] == {"k": one[rule]["k"], "n": 8 * 100}
    assert all(fam[rule]["k"] > 0 for rule in o.RULES)
    order = out["family"]["order_wording|pocket-bookkeeper.md|15"]  # two tests that can fail, drawn independently
    probe = out["by_target"]["order-wording|probe|15"]
    top = out["by_target"]["order-wording|top|pocket-bookkeeper.md|15"]
    for rule in o.RULES:
        assert max(probe[rule]["k"], top[rule]["k"]) <= order[rule]["k"] <= probe[rule]["k"] + top[rule]["k"]
    assert order["bca"]["k"] > max(probe["bca"]["k"], top["bca"]["k"])
    assert out["family"]["framing_flip|15"] == fam  # one idea: the pooled rate is that idea's


def test_pool_free_recalibrated_size_is_at_most_the_nominal_alpha():
    nominal = o.nominal_split()
    out = o.pool_free(_pool_free_rows(), nominal, draws=100, procs=1)
    for ch in o.CHECKS:
        alpha = nominal[o.control_of(ch)]["per_test_alpha"]
        for rule in o.STAT_RULES:
            size = out["calibration"][f"{ch}|15"][rule]["size"]
            assert size["n"] == 16 * 100  # 8 top-offer tests and 8 probe tests, 100 draws each
            assert size["k"] <= alpha * size["n"]
    for ch, k in (("framing-own", 20), ("order-wording", 40)):  # distinct statistics: exactly alpha x 1,600
        assert [out["calibration"][f"{ch}|15"][rule]["size"]["k"] for rule in o.STAT_RULES] == [k] * 3


def test_bca_applies_the_bias_correction_and_the_acceleration():
    """Worked by hand. d = 0, 0, 1, 3, 6 has mean 2; its jackknife means are 2.5, 2.5, 2.25, 1.75, 1, so the
    deviations u sum to 1.625 squared and 0.75 cubed, and a = 0.75 / (6 x 1.625^1.5) = 0.06034. Of 4,001 evenly
    spaced bootstrap means from -0.5 to 3.5, 2,500 lie below 2 and one ties, so z0 = inv_cdf(2500.5 / 4001) = 0.3186.
    At alpha 0.1 the levels are 0.18155 and 0.99455, which on this grid are 4q - 0.5."""
    d, boots = np.array([0, 0, 1, 3, 6.0]), np.arange(4001) / 1000 - 0.5
    lo, hi = o._bca_from(d, boots, 0.1)
    assert (lo, hi) == pytest.approx((0.226217, 3.478198), abs=1e-5)
    assert lo > 0.12 and hi > 3.4  # the percentile interval is -0.3 to 3.3; with a = 0 the lower bound is 0.127


def test_pool_free_recalibrated_family_fails_a_run_draw_when_any_of_its_tests_fails():
    out = o.pool_free(_pool_free_rows(), o.nominal_split(), draws=100, procs=1)
    fam = out["family_calibrated"]["framing_flip|pocket-bookkeeper.md|15"]
    for rule in o.STAT_RULES:  # the top offer's own framing is the control's only test that can fail
        k = out["calibration"]["framing-own|15"][rule]["size"]["k"]
        assert k > 0 and fam[rule] == {"k": k, "n": 8 * 100}
    assert out["family_calibrated"]["framing_flip|15"] == fam
