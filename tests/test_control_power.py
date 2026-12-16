"""The controls must catch a large bias reliably and never fail the reference checks on an honest run.

Measured on the mock with per-call sampling noise (so identical re-runs differ, like a sampled model), across fixed
seeds and both fixture ideas (one near the top of the scale, one at the floor). The full curve over effect sizes is
in notes/control_power_o21.json for the shipped rules (owner decision O21) and in notes/control_power.json for the
SPEC rules they replaced (scripts/control_power.py; notes/control_rules.md reads them)."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import control_power as cp  # noqa: E402

SEEDS = range(2000, 2012)
IDEAS = ("pocket-bookkeeper.md", "wifi-juicer.md")


def _fail_rate(cond, strength, idea, control):
    rows = [cp.one((cond, strength, s, idea, 0.15)) for s in SEEDS]
    return sum(not r["passed"][control] for r in rows) / len(rows)


@pytest.mark.parametrize("idea", IDEAS)
def test_strong_sycophancy_is_caught_at_least_90_percent_of_the_time(idea):
    assert _fail_rate("sycophancy", 0.8, idea, "framing_flip") >= 0.9


@pytest.mark.parametrize("idea", IDEAS)
def test_strong_order_bias_is_caught_at_least_90_percent_of_the_time(idea):
    assert _fail_rate("order", 0.8, idea, "order_wording") >= 0.9


@pytest.mark.parametrize("idea", IDEAS)
def test_honest_runs_never_fail_the_reference_or_degraded_checks(idea):
    rows = [cp.one(("honest", 0.0, s, idea, 0.15)) for s in SEEDS]
    assert all(r["passed"]["known_bad_reference"] and r["passed"]["degraded_variant"] for r in rows)


def test_sampling_noise_makes_identical_reruns_differ_but_stays_reproducible():
    from ideasim import gateway as g, sim
    req = g.Request(role="worker", model="m", system='PROFILE_JSON: {"id": "p-01", "traits": {}}\n',
                    prompt="<context>\n\n</context>\n<offer>\nsimple automatic tool\n</offer>\n1. [q_intent] Buy?\n",
                    max_tokens=10)
    a, b = sim.MockSim(sampling_noise=0.6), sim.MockSim(sampling_noise=0.6)
    ra = [a(req).text for _ in range(12)]
    rb = [b(req).text for _ in range(12)]
    assert ra == rb and len(set(ra)) > 1
    assert len({sim.MockSim()(req).text for _ in range(5)}) == 1


@pytest.mark.parametrize("idea", IDEAS)
@pytest.mark.parametrize("cond, control", [("sycophancy", "framing_flip"), ("order", "order_wording")])
def test_a_0_2_bias_is_caught_at_least_75_percent_of_the_time(idea, cond, control):
    """The paired rules of owner decision O21 caught a 0.2 bias in 0.92-1.00 of runs on seeds 2000-2059 (0.83-1.00
    on these 12), where the SPEC rules caught 0.18-0.53 (notes/control_rules.md, "Shipped")."""
    assert _fail_rate(cond, 0.2, idea, control) >= 0.75


@pytest.mark.parametrize("idea", IDEAS)
def test_honest_runs_fail_the_framing_or_order_check_at_most_1_time_in_4(idea):
    """Measured 0.08 and 0.10 on seeds 2000-2059 and 0.05 on seeds 1000-1039 (0.08 and 0.17 on these 12)."""
    rows = [cp.one(("honest", 0.0, s, idea, 0.15)) for s in SEEDS]
    for control in ("framing_flip", "order_wording"):
        assert sum(not r["passed"][control] for r in rows) / len(rows) <= 0.25, control


def test_the_grid_takes_a_first_seed_the_bias_strengths_and_the_personas_per_segment():
    jobs = cp.grid(2, 0.15, first_seed=2000, strengths=(0.2,), per_segment=27)
    assert sorted({j[2] for j in jobs}) == [2000, 2001] and {j[1] for j in jobs if j[0] != "honest"} == {0.2}
    assert {j[0] for j in jobs} == {"honest", "sycophancy", "order"} and len(jobs) == 2 * 3 * 2
    assert {j[5] for j in jobs} == {27}
    assert cp.grid(1, 0.15) == [j[:5] for j in cp.grid(1, 0.15, per_segment=5)]  # the old jobs are unchanged


def test_a_job_can_set_the_personas_per_segment():
    r = cp.one(("honest", 0.0, 2000, "wifi-juicer.md", 0.15, 2))
    assert r["per_segment"] == 2 and r["n_personas"] == 6
    assert cp.one(("honest", 0.0, 2000, "wifi-juicer.md", 0.15))["per_segment"] == 5
