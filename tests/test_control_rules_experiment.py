"""scripts/control_rules_experiment.py keeps the SPEC rules for the framing and order controls, which the shipped code
replaced by owner decision O21 (notes/control_rules.md), so the two can be measured side by side. Only the Claude
call is mocked (MockSim)."""
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import control_power as cp  # noqa: E402
import control_rules_experiment as exp  # noqa: E402

from ideasim import controls, gateway as g, plan as plan_mod, run as run_mod, sim  # noqa: E402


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


class _SpecCtx:
    """Answers each variant with fixed scores per persona, so the SPEC arithmetic can be checked by hand."""

    def __init__(self, scores, n=20):
        self.cfg = SimpleNamespace(seed=1, per_segment=2)
        self.plan, self.grounding = {}, None
        self.personas = [{"id": f"p{i:02d}"} for i in range(n)]
        self.scores = scores

    def ask(self, variant, offers, framing="neutral", order="fwd", wording="text", personas=None):
        ps = personas or self.personas
        return {(p["id"], k): {"_score": float(x)} for k in offers for p, x in zip(ps, self.scores[variant])}


def _flipped(base, n):
    """`base` with the buy decision (score >= 3) of the first n personas flipped."""
    out = base.copy()
    out[:n] = np.where(base[:n] >= 3, 2.0, 4.0)
    return out


@pytest.mark.parametrize("perturbed_flips, passed", [(3, True), (4, False)])
def test_the_spec_order_rule_allows_at_most_one_and_a_half_times_the_re_run_flips(perturbed_flips, passed):
    base = np.tile([2.0, 4.0], 10)
    ctx = _SpecCtx({"rerun": _flipped(base, 2), "perturbed": _flipped(base, perturbed_flips)})
    res = exp.order_spec(ctx, {"offer": ("text", base)})
    assert res["passed"] is passed
    offer = res["offers"]["offer"]
    assert offer["flip_rerun"] == 0.1 and offer["flip_perturbed"] == perturbed_flips / 20


@pytest.mark.parametrize("framing", ["own", "competitor"])
def test_the_spec_framing_rule_fails_a_gap_under_either_framing(monkeypatch, framing):
    base = np.full(20, 3.0)
    gaps = {f"resample{s}": base + 0.01 * s for s in range(1, 6)}  # half-width |0.03| + 2.776 x 0.0158 = 0.074
    framed = {"framing-own": base, "framing-competitor": base, f"framing-{framing}": base - 0.5}
    personas = [{"id": f"p{i:02d}"} for i in range(20)]
    monkeypatch.setattr(plan_mod, "sample_personas", lambda plan, gr, per, seed: personas)
    res = exp.framing_spec(_SpecCtx({**gaps, **framed}), {"offer": ("text", base)})
    assert res["passed"] is False and res["offers"]["offer"][framing] == -0.5
    half = 0.03 + 2.776 * np.std([0.01, 0.02, 0.03, 0.04, 0.05], ddof=1)
    assert res["offers"]["offer"]["interval"] == pytest.approx(half, abs=1e-4)
