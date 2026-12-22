"""Final draw within kind and the prevalence weights of frame section 4, as pure functions."""
import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from crates_backtest import final  # noqa: E402
from crates_backtest import rules_v2 as R  # noqa: E402

LIB, TOOL = R.KIND_LIB, R.KIND_TOOL


def order(names):
    return sorted(names, key=lambda n: hashlib.sha256(("20261216:" + n).encode()).hexdigest())


def test_each_kind_takes_the_smaller_class_size_from_both_classes_in_sha256_order():
    cases = {LIB: [f"c{i}" for i in range(10)], TOOL: [f"t{i}" for i in range(3)]}
    controls = {LIB: [f"x{i}" for i in range(7)], TOOL: [f"y{i}" for i in range(5)]}
    got = final.final_draw(cases, controls)
    assert got[LIB]["cases"] == order(cases[LIB])[:7] and got[LIB]["controls"] == order(controls[LIB])[:7]
    assert got[TOOL]["cases"] == order(cases[TOOL]) and got[TOOL]["controls"] == order(controls[TOOL])[:3]


@pytest.mark.parametrize("n, expect", [
    ({LIB: 80, TOOL: 20}, {LIB: 72, TOOL: 18}),
    ({LIB: 77, TOOL: 18}, {LIB: 73, TOOL: 17}),
    ({LIB: 60, TOOL: 30}, {LIB: 60, TOOL: 30}),
])
def test_more_than_90_cases_are_scaled_down_in_proportion_to_exactly_90(n, expect):
    cases = {k: [f"{k[:3]}c{i}" for i in range(v)] for k, v in n.items()}
    controls = {k: [f"{k[:3]}x{i}" for i in range(v + 5)] for k, v in n.items()}
    got = final.final_draw(cases, controls)
    assert {k: len(v["cases"]) for k, v in got.items()} == expect
    assert {k: len(v["controls"]) for k, v in got.items()} == expect


def test_wilson_interval_matches_a_hand_computed_value():
    lo, hi = final.wilson(10, 50)
    assert lo == pytest.approx(0.1124, abs=5e-4) and hi == pytest.approx(0.3304, abs=5e-4)
    assert final.wilson(0, 0) is None


def test_weights_follow_the_frame():
    rows = ([{"kind": LIB, "eligible": True, "y": 1}] * 10 + [{"kind": LIB, "eligible": True, "y": 0}] * 30
            + [{"kind": TOOL, "eligible": True, "y": 1}] * 2 + [{"kind": TOOL, "eligible": True, "y": 0}] * 18
            + [{"kind": TOOL, "eligible": False, "y": None}] * 7)
    w = final.weights(rows)
    assert w[LIB]["pi"] == 0.25 and w[TOOL]["pi"] == 0.1
    assert w[LIB]["share"] == pytest.approx(40 / 60) and w[TOOL]["share"] == pytest.approx(20 / 60)
    assert w[LIB]["w_case"] == pytest.approx(0.25 / 0.5 * 40 / 60)
    assert w[LIB]["w_control"] == pytest.approx(0.75 / 0.5 * 40 / 60)
    assert w[TOOL]["w_case"] == pytest.approx(0.1 / 0.5 * 20 / 60)
    assert w[TOOL]["eligible"] == 20 and w[TOOL]["successes"] == 2
