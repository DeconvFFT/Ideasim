import json
from pathlib import Path

from ideasim import gateway as g, judge, run as run_mod, sim
from ideasim.gateway import Reply

ROOT = Path(__file__).resolve().parent.parent
POP = ROOT / "fixtures" / "grounding" / "demo_population.csv"
IDEA = ROOT / "fixtures" / "ideas" / "pocket-bookkeeper.md"


class LyingWriter(sim.MockSim):
    def __call__(self, req):
        if req.role == "writer":
            return Reply("73% of people will buy self-serve, a $4B market [C1].", 10, 10)
        return super().__call__(req)


def _run(tmp_path, backend):
    gw = g.Gateway(backend=backend, budget=g.Budget(usd=20.0))
    cfg = run_mod.RunConfig(idea_path=IDEA, grounding_path=POP, out_dir=tmp_path, seed=5, per_segment=4,
                            controls=True, references_dir=ROOT / "fixtures" / "reference")
    return run_mod.run(cfg, gw).report


def test_honest_report_passes_the_judge(tmp_path):
    rep = _run(tmp_path, sim.MockSim())
    assert rep["judge"]["status"] == "pass", rep["judge"]
    assert rep["status"] == "ok"
    assert set(rep["judge"]["lenses"]) == {"full", "output_only"}


def test_judge_blocks_an_unsupported_claim(tmp_path):
    rep = _run(tmp_path, LyingWriter())
    assert rep["judge"]["status"] == "blocked"
    assert any("73" in r for r in rep["judge"]["reasons"])
    assert rep["status"] == "blocked"


def test_judge_disagreement_blocks_the_report(tmp_path):
    rep = _run(tmp_path, sim.MockSim(judge_verdicts={"judge_b": {"checks": {
        "controls_passed": True, "caveats_present": False, "no_absolute_market_claims": True}}}))
    assert rep["judge"]["status"] == "blocked"
    assert any("disagree" in r for r in rep["judge"]["reasons"])


def test_unparseable_judge_reply_blocks(tmp_path):
    class Garbage(sim.MockSim):
        def __call__(self, req):
            if req.role == "judge":
                return Reply("looks fine to me!", 1, 1)
            return super().__call__(req)
    rep = _run(tmp_path, Garbage())
    assert rep["judge"]["status"] == "blocked"


def test_tracing_unit_checks():
    rep = {"arms": [{"arm": "a", "mean": 3.5, "ci": [3.1, 3.9]}], "pairwise": [],
           "claims": [{"id": "C1", "text": "a mean 3.50 (95% CI 3.10 to 3.90).", "evidence": ["arms.a"]}],
           "summary": "a leads with 3.50 [C1]."}
    assert judge.trace(rep) == []
    bad = dict(rep, summary="a leads with 4.20 [C1].")
    assert any("4.20" in r for r in judge.trace(bad))
    ghost = dict(rep, summary="a leads [C9].")
    assert any("C9" in r for r in judge.trace(ghost))
    nocite = dict(rep, summary="a leads.")
    assert judge.trace(nocite)
    badref = dict(rep, claims=[{"id": "C1", "text": "a mean 3.50", "evidence": ["arms.zzz"]}])
    assert any("zzz" in r for r in judge.trace(badref))
    wrongnum = dict(rep, claims=[{"id": "C1", "text": "a mean 3.70", "evidence": ["arms.a"]}], summary="x [C1]")
    assert any("3.70" in r for r in judge.trace(wrongnum))
