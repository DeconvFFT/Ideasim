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


CHECKS_TRUE = {"controls_passed": True, "caveats_present": True, "no_absolute_market_claims": True}


def _run_out(tmp_path, backend):
    gw = g.Gateway(backend=backend, budget=g.Budget(usd=20.0))
    cfg = run_mod.RunConfig(idea_path=IDEA, grounding_path=POP, out_dir=tmp_path, seed=5, per_segment=4,
                            controls=True, references_dir=ROOT / "fixtures" / "reference")
    res = run_mod.run(cfg, gw)
    return res.report, json.loads((res.out_dir / "report.json").read_text())


def test_each_judge_lens_s_note_is_kept_in_the_report_as_one_short_line(tmp_path):
    # L2: the checklist asks each lens for "one short sentence"; it is kept so the owner can see why a lens said
    # false, as one line of at most 300 characters (it is model text, like the planner's problems).
    rep, saved = _run_out(tmp_path, sim.MockSim(judge_verdicts={
        "judge": {"checks": CHECKS_TRUE, "notes": "Controls pass and\nthe caveats\tare there."},
        "judge_b": {"checks": dict(CHECKS_TRUE, caveats_present=False), "notes": "No caveats: " + "x" * 500}}))
    for lenses in (rep["judge"]["lenses"], saved["judge"]["lenses"]):
        assert lenses["full"] == {**CHECKS_TRUE, "notes": "Controls pass and the caveats are there."}
        assert lenses["output_only"] == {**CHECKS_TRUE, "caveats_present": False, "notes": ("No caveats: " + "x" * 500)[:300]}
    assert rep["judge"]["status"] == "blocked" and "judges disagree on caveats_present" in rep["judge"]["reasons"]


def test_a_lens_note_that_is_missing_or_not_text_is_kept_without_breaking_the_checks(tmp_path):
    rep, _ = _run_out(tmp_path, sim.MockSim(judge_verdicts={
        "judge": {"checks": CHECKS_TRUE},
        "judge_b": {"checks": CHECKS_TRUE, "notes": {"why": "all\nthree hold"}}}))
    assert rep["judge"]["lenses"]["full"] == {**CHECKS_TRUE, "notes": ""}
    assert rep["judge"]["lenses"]["output_only"] == {**CHECKS_TRUE, "notes": '{"why": "all\\nthree hold"}'}
    assert rep["judge"]["status"] == "pass"


def test_a_secret_a_lens_echoes_in_its_note_is_redacted_before_the_report_keeps_it(tmp_path):
    # The note is model text that report.json keeps as written. A key echoed from the report (or anywhere) is masked,
    # and masked before the 300-character cut, so a cut cannot leave a key too short for the pattern to match.
    key = "sk-ant-api03-" + "Jk4Rt9Wq2Lz7" * 3
    rep, saved = _run_out(tmp_path, sim.MockSim(judge_verdicts={
        "judge": {"checks": CHECKS_TRUE, "notes": f"The report quotes {key} verbatim."},
        "judge_b": {"checks": CHECKS_TRUE, "notes": "y" * 290 + key}}))
    for lenses in (rep["judge"]["lenses"], saved["judge"]["lenses"]):
        assert lenses["full"]["notes"] == "The report quotes [REDACTED] verbatim."
        assert lenses["output_only"]["notes"] == "y" * 290 + "[REDACTED]"
    files = [p for p in tmp_path.rglob("*") if p.is_file()]
    assert "report.json" in {p.name for p in files}
    assert [p for p in files if "Jk4Rt9Wq2Lz7" in p.read_text(errors="replace")] == []  # no file the run wrote
    assert rep["judge"]["status"] == "pass"


def test_a_judge_reply_whose_checks_are_not_an_object_blocks_instead_of_crashing(tmp_path):
    rep, _ = _run_out(tmp_path, sim.MockSim(judge_verdicts={"judge": {"checks": ["controls_passed"], "notes": "?"}}))
    assert rep["judge"]["status"] == "blocked" and rep["judge"]["lenses"]["full"] is None
    assert "judge lens full gave no valid checklist" in rep["judge"]["reasons"]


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
