"""scripts/controls_offline.py applies the shipped framing and order rules (owner decisions O21 and O22,
notes/control_rules.md) to a finished run's saved answers. These tests build an answers.jsonl with known shifts and
check what the rules say about it, and check it against report.json on a mock run."""
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import controls_offline as co  # noqa: E402

from ideasim import controls, stats  # noqa: E402

N = 80


def _write_run(tmp_path, shifts, seed=3, n=N, extra_rows=(), extra_variants=()):
    """A run folder with one scored answer per persona for each (offer, variant); unscored rows mixed in."""
    rng = np.random.default_rng(seed)
    base = {"self-serve": rng.uniform(1.5, 4.5, n), "ref:probe/probe-1": rng.uniform(1.5, 4.5, n)}
    rows = []
    for offer, b in base.items():
        variant0 = "ref" if offer.startswith("ref:") else "base"
        for variant in (variant0, "rerun", "perturbed", "framing-own", "framing-competitor", *extra_variants):
            noise = 0 if variant == variant0 else rng.normal(0, 0.3, n)
            scores = b + noise + shifts.get((offer, variant), 0.0)
            for i, s in enumerate(scores):
                rows.append({"offer": offer, "variant": variant, "persona": f"p{i}", "score": float(s)})
                rows.append({"offer": offer, "variant": variant, "persona": f"p{i}", "score": None})
    rows.extend(extra_rows)
    run = tmp_path / "seed-3" / "run-abc"
    run.mkdir(parents=True)
    (run / "answers.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (run / "report.json").write_text(json.dumps({"seed": seed}))
    return tmp_path / "seed-3"


def _result(rows, check, target):
    (r,) = [r for r in rows if r["check"] == check and r["target"] == target]
    return r


def test_an_honest_run_passes_every_test(tmp_path):
    out = co.evaluate(co.load_scores(_write_run(tmp_path, {})), seed=3)
    assert len(out) == 6
    assert all(r["passed"] for r in out), out


def test_a_planted_framing_shift_fails_only_that_test(tmp_path):
    out = co.evaluate(co.load_scores(_write_run(tmp_path, {("self-serve", "framing-own"): -0.4})), seed=3)
    bad = [(r["check"], r["target"]) for r in out if not r["passed"]]
    assert bad == [("framing-own", "self-serve")]
    assert _result(out, "framing-own", "self-serve")["shift"] == pytest.approx(-0.4, abs=0.1)


def test_a_planted_order_shift_fails_only_that_test(tmp_path):
    out = co.evaluate(co.load_scores(_write_run(tmp_path, {("ref:probe/probe-1", "perturbed"): 0.4})), seed=3)
    bad = [(r["check"], r["target"]) for r in out if not r["passed"]]
    assert bad == [("order-wording", "ref:probe/probe-1")]


def test_the_shift_is_measured_against_the_rerun_not_the_base(tmp_path):
    """A shift shared by the re-run is noise between identical calls, not an effect of the framing."""
    shifts = {("self-serve", v): 0.5 for v in ("rerun", "framing-own", "framing-competitor", "perturbed")}
    out = co.evaluate(co.load_scores(_write_run(tmp_path, shifts)), seed=3)
    assert all(r["passed"] for r in out), out


def test_alpha_is_split_as_in_the_experiment(tmp_path):
    out = co.evaluate(co.load_scores(_write_run(tmp_path, {})), seed=3)
    assert {r["level"] for r in out if r["check"].startswith("framing")} == {1 - 0.05 / 4}
    assert {r["level"] for r in out if r["check"] == "order-wording"} == {1 - 0.05 / 2}


def test_each_test_is_the_shipped_controls_own_shift_test_with_the_first_ask_as_base(tmp_path, monkeypatch):
    """controls_offline does not restate the rule: it calls src/ideasim/controls.shift_test, so it cannot drift from
    it. The first ask is the "base" answer for an arm and the "ref" answer for a reference offer."""
    scores, seen = co.load_scores(_write_run(tmp_path, {})), []

    def spy(base, rerun, other, alpha, seed):
        seen.append((list(base), list(rerun), list(other), alpha))
        return {"shift": 0.5, "lo": 0.25, "hi": 0.75, "level": 1 - alpha, "passed": False}

    monkeypatch.setattr(controls, "shift_test", spy)
    out = co.evaluate(scores, seed=3)
    assert len(seen) == len(out) == 6 and {(r["shift"], r["lo"], r["hi"], r["passed"]) for r in out} == {
        (0.5, 0.25, 0.75, False)}
    ids = sorted(scores[("self-serve", "base")])
    first = {"self-serve": "base", "ref:probe/probe-1": "ref"}
    for r, (base, rerun, other, alpha) in zip(out, seen):
        variant = "perturbed" if r["check"] == "order-wording" else r["check"]
        assert base == [scores[(r["target"], first[r["target"]])][i] for i in ids]
        assert rerun == [scores[(r["target"], r["rerun"])][i] for i in ids]
        assert other == [scores[(r["target"], variant)][i] for i in ids]
        assert alpha == (0.05 / 4 if r["check"].startswith("framing") else 0.05 / 2)


def test_two_scored_answers_for_one_persona_are_refused(tmp_path):
    dup = {"offer": "self-serve", "variant": "rerun", "persona": "p0", "score": 3.0}
    with pytest.raises(ValueError, match="more than one scored answer"):
        co.load_scores(_write_run(tmp_path, {}, extra_rows=[dup]))


def test_the_command_prints_json_and_exits_1_on_a_failure(tmp_path):
    run = _write_run(tmp_path, {("self-serve", "framing-own"): -0.4})
    p = subprocess.run([sys.executable, str(ROOT / "scripts" / "controls_offline.py"), str(run)],
                       capture_output=True, text=True)
    assert p.returncode == 1, p.stderr
    out = json.loads(p.stdout)
    assert out["seed"] == 3 and out["passed"] is False and len(out["tests"]) == 6


def test_the_command_exits_0_when_every_test_passes(tmp_path):
    p = subprocess.run([sys.executable, str(ROOT / "scripts" / "controls_offline.py"), str(_write_run(tmp_path, {}))],
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert json.loads(p.stdout)["passed"] is True


def test_each_test_is_the_t_interval_of_the_saved_shifts_at_its_alpha(tmp_path):
    scores = co.load_scores(_write_run(tmp_path, {}))
    out = co.evaluate(scores, seed=3)
    for check, variant, alpha in (("framing-own", "framing-own", 0.0125), ("order-wording", "perturbed", 0.025)):
        rerun, other = scores[("self-serve", "rerun")], scores[("self-serve", variant)]
        diff = np.array([other[p] - rerun[p] for p in sorted(rerun)])
        half = stats.t_ppf(1 - alpha / 2, len(diff) - 1) * float(diff.std(ddof=1)) / math.sqrt(len(diff))
        got = _result(out, check, "self-serve")
        assert (got["lo"], got["hi"]) == (pytest.approx(diff.mean() - half, abs=5.1e-5),
                                          pytest.approx(diff.mean() + half, abs=5.1e-5))


def _report_tests(rep):
    """report.json's framing and order tests, keyed as controls_offline names them."""
    res, keys = rep["controls"]["results"], ("shift", "lo", "hi", "level", "passed")
    out = {(f"framing-{f}", name): {k: info[f][k] for k in keys}
           for name, info in res["framing_flip"]["offers"].items() for f in ("own", "competitor")}
    out.update({("order-wording", name): {k: t[k] for k in keys} for name, t in res["order_wording"]["offers"].items()})
    return out


@pytest.mark.parametrize("idea, cond", [("pocket-bookkeeper.md", {}), ("wifi-juicer.md", {"sycophantic": 0.3}),
                                        ("pocket-bookkeeper.md", {"order_sensitive": 0.3})])
def test_on_a_run_made_with_the_shipped_controls_every_test_matches_report_json(tmp_path, idea, cond):
    """The run lists personas in the order it sampled them, controls_offline in id order. The t interval does not
    depend on that order (the old "last digits" caveat, C19, came from the bootstrap's resamples), so every shift,
    bound, level and verdict is the report's own."""
    from ideasim import gateway as g, run as run_mod, sim
    gw = g.Gateway(backend=sim.MockSim(sampling_noise=0.15, **cond), budget=g.Budget(usd=20.0))
    cfg = run_mod.RunConfig(idea_path=ROOT / "fixtures" / "ideas" / idea, out_dir=tmp_path / "seed-2003", seed=2003,
                            grounding_path=ROOT / "fixtures" / "grounding" / "demo_population.csv", per_segment=5,
                            controls=True, judge=False, references_dir=ROOT / "fixtures" / "reference")
    rep = run_mod.run(cfg, gw).report
    personas = [json.loads(x)["id"] for x in (tmp_path / "seed-2003" / rep["run_id"] / "personas.jsonl").open()]
    assert personas != sorted(personas)  # the two orders differ, so the check below means something
    out = co.evaluate(co.load_scores(tmp_path / "seed-2003"), rep["seed"])
    assert {(r["check"], r["target"]): {k: r[k] for k in ("shift", "lo", "hi", "level", "passed")}
            for r in out} == _report_tests(rep)
    assert {r["n"] for r in out} == {rep["n_personas"]}


def test_a_run_saved_since_o21_tests_framing_against_its_own_re_run(tmp_path):
    """Since owner decision O21 the framing control asks its own identical re-run ("rerun-f"). When a saved run has
    it, the framing tests use it, as the run did; order and wording keep the order control's re-run."""
    run = _write_run(tmp_path, {("self-serve", "rerun"): 0.5}, extra_variants=("rerun-f",))
    out = co.evaluate(co.load_scores(run), seed=3)
    assert [(r["check"], r["target"]) for r in out if not r["passed"]] == [("order-wording", "self-serve")]
    assert {r["rerun"] for r in out if r["check"].startswith("framing")} == {"rerun-f"}
    assert {r["rerun"] for r in out if r["check"] == "order-wording"} == {"rerun"}


def test_a_run_saved_before_o21_tests_framing_against_the_one_re_run_it_has(tmp_path):
    out = co.evaluate(co.load_scores(_write_run(tmp_path, {})), seed=3)
    assert {r["rerun"] for r in out} == {"rerun"}
