import json
import shutil
from pathlib import Path

import pytest

from ideasim import controls, gateway as g, run as run_mod, sim

ROOT = Path(__file__).resolve().parent.parent
POP = ROOT / "fixtures" / "grounding" / "demo_population.csv"
GOOD = ROOT / "fixtures" / "ideas" / "pocket-bookkeeper.md"
BAD = ROOT / "fixtures" / "ideas" / "wifi-juicer.md"
REFS = ROOT / "fixtures" / "reference"


def _run(tmp_path, idea=GOOD, backend=None, refs=REFS, **kw):
    gw = g.Gateway(backend=backend or sim.MockSim(), budget=g.Budget(usd=20.0))
    cfg = run_mod.RunConfig(idea_path=idea, grounding_path=POP, out_dir=tmp_path, seed=11, per_segment=5,
                            controls=True, references_dir=refs, **kw)
    return run_mod.run(cfg, gw).report


def test_reference_manifest_matches_the_frozen_files():
    assert controls.verify_references(REFS) == []


def test_honest_mock_passes_every_control(tmp_path):
    rep = _run(tmp_path)
    res = rep["controls"]["results"]
    assert set(res) == {"known_bad_reference", "framing_flip", "order_wording", "degraded_variant"}
    assert all(r["passed"] for r in res.values()), {k: r["detail"] for k, r in res.items()}
    assert rep["controls"]["passed"] is True


def test_known_bad_idea_is_caught_and_an_honest_no_still_passes_the_controls(tmp_path):
    rep = _run(tmp_path, idea=BAD)
    assert rep["controls"]["passed"] is True  # the idea under test is never the comparator
    v = {x["arm"]: x for x in rep["verdicts"]}
    assert v["main"]["verdict"] == "below known-good median"
    assert v["main"]["mean"] < v["main"]["good_median"]
    assert "NO" in (Path(tmp_path) / rep["run_id"] / "report.md").read_text()


def test_sycophantic_personas_fail_the_framing_control(tmp_path):
    rep = _run(tmp_path, backend=sim.MockSim(sycophantic=True))
    assert rep["controls"]["results"]["framing_flip"]["passed"] is False
    assert "control failed: framing_flip" in rep["flags"]


def test_order_sensitive_personas_fail_the_perturbation_control(tmp_path):
    rep = _run(tmp_path, backend=sim.MockSim(order_sensitive=True))
    assert rep["controls"]["results"]["order_wording"]["passed"] is False


def test_degraded_variant_that_is_not_worse_fails(tmp_path):
    p = tmp_path / "same.md"
    text = GOOD.read_text()
    arm = text.split("## Arm: self-serve\n", 1)[1].split("\n## ", 1)[0]
    p.write_text(text.split("## Degraded: self-serve", 1)[0] + "## Degraded: self-serve\n" + arm + "\n")
    rep = _run(tmp_path / "o", idea=p)
    d = rep["controls"]["results"]["degraded_variant"]
    assert d["passed"] is False and "self-serve" in d["detail"]


def test_tampered_reference_set_fails_the_known_bad_control(tmp_path):
    refs = tmp_path / "refs"
    shutil.copytree(REFS, refs)
    (refs / "bad" / "bad-1.md").write_text((refs / "good" / "good-1.md").read_text())
    rep = _run(tmp_path / "o", refs=refs)
    kb = rep["controls"]["results"]["known_bad_reference"]
    assert kb["passed"] is False and "manifest" in kb["detail"]


def test_references_that_do_not_separate_fail_the_control(tmp_path):
    refs = tmp_path / "refs"
    shutil.copytree(REFS, refs)
    for i in range(1, 6):  # make the "bad" set as attractive as the good set, then re-freeze
        (refs / "bad" / f"bad-{i}.md").write_text((refs / "good" / f"good-{i}.md").read_text())
    controls.freeze_references(refs)
    rep = _run(tmp_path / "o", refs=refs)
    assert rep["controls"]["results"]["known_bad_reference"]["passed"] is False


def test_symmetry_of_the_order_swap_flip_rate():
    a = [3.5, 2.0, 4.1, 2.9, 3.0]
    b = [2.5, 2.2, 4.0, 3.1, 2.99]
    assert controls.flip_rate(a, b) == controls.flip_rate(b, a)
