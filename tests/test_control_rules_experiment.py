"""scripts/control_rules_experiment.py keeps the SPEC rules for the framing and order controls, which the shipped code
replaced by owner decision O21 (notes/control_rules.md), so the two can be measured side by side. Only the Claude
call is mocked (MockSim)."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import control_power as cp  # noqa: E402
import control_rules_experiment as exp  # noqa: E402

from ideasim import controls, gateway as g, run as run_mod, sim  # noqa: E402


def _run(tmp_path, backend):
    gw = g.Gateway(backend=backend, budget=g.Budget(usd=20.0))
    cfg = run_mod.RunConfig(idea_path=ROOT / "fixtures" / "ideas" / "pocket-bookkeeper.md",
                            grounding_path=ROOT / "fixtures" / "grounding" / "demo_population.csv", out_dir=tmp_path,
                            seed=11, per_segment=5, controls=True, judge=False,
                            references_dir=ROOT / "fixtures" / "reference")
    return run_mod.run(cfg, gw).report["controls"]["results"]


def test_symmetry_of_the_order_swap_flip_rate():
    a = [3.5, 2.0, 4.1, 2.9, 3.0]
    b = [2.5, 2.2, 4.0, 3.1, 2.99]
    assert exp.flip_rate(a, b) == exp.flip_rate(b, a)


def test_the_spec_rules_are_swapped_in_for_the_run_and_the_shipped_ones_put_back(tmp_path):
    shipped = (controls.framing_flip, controls.order_wording)
    with exp.using("spec"):
        assert (controls.framing_flip, controls.order_wording) == (exp.framing_spec, exp.order_spec)
        res = _run(tmp_path, sim.MockSim())
    assert (controls.framing_flip, controls.order_wording) == shipped
    for o in res["framing_flip"]["offers"].values():
        assert set(o) == {"own", "competitor", "interval", "passed"}
    for o in res["order_wording"]["offers"].values():
        assert set(o) == {"flip_perturbed", "flip_rerun", "passed"}


def test_the_rules_are_put_back_when_the_run_raises():
    shipped = (controls.framing_flip, controls.order_wording)
    with pytest.raises(RuntimeError), exp.using("spec"):
        raise RuntimeError("stop")
    assert (controls.framing_flip, controls.order_wording) == shipped


@pytest.mark.parametrize("backend, control", [(sim.MockSim(sycophantic=True), "framing_flip"),
                                              (sim.MockSim(order_sensitive=True), "order_wording")])
def test_the_spec_rules_still_pass_an_honest_run_and_catch_a_strong_bias(tmp_path, backend, control):
    with exp.using("spec"):
        honest = _run(tmp_path / "honest", sim.MockSim())
        biased = _run(tmp_path / "biased", backend)
    assert all(r["passed"] for r in honest.values()), {k: r["detail"] for k, r in honest.items()}
    assert biased[control]["passed"] is False


def test_the_experiment_compares_spec_with_the_shipped_controls():
    assert {"spec", "shipped"} <= set(exp.RULES)
    job = ("honest", 0.0, 2000, "wifi-juicer.md", 0.15)
    r = exp.one(("shipped", *job))
    assert r["rule"] == "shipped" and r["passed"] == cp.one(job)["passed"]
    assert exp.one(("spec", *job))["rule"] == "spec"


def test_the_table_puts_each_rule_beside_the_others_per_condition():
    rows = [{"rule": rule, "idea": "a.md", "cond": "honest", "strength": 0.0, "seed": s,
             "passed": {c: not (rule == "spec" and c == "order_wording" and s == 0) for c in cp.CONTROLS}}
            for rule in exp.RULES for s in range(4)]
    table = exp.compare(rows)
    assert table["spec"]["a.md|honest|0.0"]["order_wording"] == 0.25
    assert table["shipped"]["a.md|honest|0.0"]["order_wording"] == 0.0
    head, line = exp.render(table)
    assert "framing spec" in head and "framing shipped" in head and "order spec" in head and "order shipped" in head
    assert line.startswith("a.md|honest|0.0") and "0.25" in line
