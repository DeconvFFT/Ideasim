"""The controls must catch a large bias reliably and never fail the reference checks on an honest run.

Measured on the mock with per-call sampling noise (so identical re-runs differ, like a sampled model), across fixed
seeds and both fixture ideas (one near the top of the scale, one at the floor). The full curve over effect sizes is
in notes/control_power.json (scripts/control_power.py)."""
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
