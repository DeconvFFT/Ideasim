import json
from pathlib import Path

from ideasim import gateway as g, judge, report as report_mod, run as run_mod, sim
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
    assert rep["judge"]["checks"] == {"controls_passed": True, "caveats_present": True}


class JudgePrompts(sim.MockSim):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.prompts = {}

    def __call__(self, req):
        if req.role in ("judge", "judge_b"):
            self.prompts.setdefault(req.role, []).append(req.system + "\n" + req.prompt)
        return super().__call__(req)


def test_the_judge_models_are_not_asked_what_the_code_can_decide(tmp_path):
    # O14: whether the controls passed and whether the ranking caveat is there are facts of the report, decided in
    # code. Each model lens keeps the checks that need reading the report. The mock answers only the market check.
    backend = JudgePrompts()
    rep = _run(tmp_path, backend)
    assert sorted(backend.prompts) == ["judge", "judge_b"]
    for p in [p for ps in backend.prompts.values() for p in ps]:
        assert "no_absolute_market_claims" in p
        assert "controls_passed" not in p and "caveats_present" not in p and "CONTROLS: PASS" not in p.split("</report>")[-1]
    for lens in rep["judge"]["lenses"].values():
        assert set(lens) == {"no_absolute_market_claims", "notes"}


OLD_SHAPE_FALSE = {"checks": {"controls_passed": False, "caveats_present": False, "no_absolute_market_claims": True}}
OLD_SHAPE_TRUE = {"checks": {"controls_passed": True, "caveats_present": True, "no_absolute_market_claims": True}}


def test_a_lens_cannot_overrule_the_code_checks_either_way(tmp_path):
    rep = _run(tmp_path / "a", sim.MockSim(judge_verdicts={"judge": OLD_SHAPE_FALSE, "judge_b": OLD_SHAPE_FALSE}))
    assert rep["judge"]["status"] == "pass" and rep["judge"]["reasons"] == [] and rep["status"] == "ok"
    assert rep["judge"]["checks"] == {"controls_passed": True, "caveats_present": True}
    rep = _run(tmp_path / "b", sim.MockSim(sycophantic=True,
                                           judge_verdicts={"judge": OLD_SHAPE_TRUE, "judge_b": OLD_SHAPE_TRUE}))
    assert rep["controls"]["passed"] is False
    assert rep["judge"]["checks"]["controls_passed"] is False
    assert rep["judge"]["status"] == "flagged" and rep["judge"]["reasons"] == []  # an honest "no" is not blocked


def test_a_report_without_the_ranking_caveat_is_blocked_whatever_the_judges_say(tmp_path, monkeypatch):
    monkeypatch.setattr(report_mod, "CAVEATS", report_mod.CAVEATS[1:])
    rep = _run(tmp_path, sim.MockSim(judge_verdicts={"judge": OLD_SHAPE_TRUE, "judge_b": OLD_SHAPE_TRUE}))
    assert report_mod.RANKING_CAVEAT not in rep["caveats"]
    assert rep["judge"]["checks"]["caveats_present"] is False
    assert rep["judge"]["status"] == "blocked" and rep["status"] == "blocked"
    assert any(r.startswith("caveats_present is false") for r in rep["judge"]["reasons"]), rep["judge"]["reasons"]


def test_code_checks_read_the_controls_and_caveats_the_report_holds():
    ok = {"controls": {"passed": True, "results": {}}, "caveats": list(report_mod.CAVEATS)}
    assert judge.code_checks(ok) == {"controls_passed": True, "caveats_present": True}
    assert judge.code_checks(dict(ok, controls={"status": "not run"}))["controls_passed"] is False
    assert judge.code_checks(dict(ok, controls={"passed": False, "results": {}}))["controls_passed"] is False
    assert judge.code_checks(dict(ok, controls={"passed": "yes"}))["controls_passed"] is False
    assert judge.code_checks(dict(ok, caveats=list(report_mod.CAVEATS[1:])))["caveats_present"] is False
    reworded = [report_mod.RANKING_CAVEAT.replace("not as forecasts", "and as forecasts")] + report_mod.CAVEATS[1:]
    assert judge.code_checks(dict(ok, caveats=reworded))["caveats_present"] is False
    assert judge.code_checks({}) == {"controls_passed": False, "caveats_present": False}


def test_judge_blocks_an_unsupported_claim(tmp_path):
    rep = _run(tmp_path, LyingWriter())
    assert rep["judge"]["status"] == "blocked"
    assert any("73" in r for r in rep["judge"]["reasons"])
    assert rep["status"] == "blocked"


def test_judge_disagreement_blocks_the_report(tmp_path):
    rep = _run(tmp_path, sim.MockSim(judge_verdicts={"judge_b": {"checks": {"no_absolute_market_claims": False}}}))
    assert rep["judge"]["status"] == "blocked"
    assert "judges disagree on no_absolute_market_claims" in rep["judge"]["reasons"]


def test_both_judges_finding_an_absolute_market_claim_blocks_the_report(tmp_path):
    false = {"checks": {"no_absolute_market_claims": False}}
    rep = _run(tmp_path, sim.MockSim(judge_verdicts={"judge": false, "judge_b": false}))
    assert rep["judge"]["status"] == "blocked" and rep["status"] == "blocked"
    assert rep["judge"]["reasons"] == ["both judges: no_absolute_market_claims is false"]


def test_unparseable_judge_reply_blocks(tmp_path):
    class Garbage(sim.MockSim):
        def __call__(self, req):
            if req.role == "judge":
                return Reply("looks fine to me!", 1, 1)
            return super().__call__(req)
    rep = _run(tmp_path, Garbage())
    assert rep["judge"]["status"] == "blocked"


CHECKS_TRUE = {"no_absolute_market_claims": True}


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
        "judge": {"checks": CHECKS_TRUE, "notes": "No market size and\nno share of real\tbuyers."},
        "judge_b": {"checks": {"no_absolute_market_claims": False}, "notes": "A market size: " + "x" * 500}}))
    for lenses in (rep["judge"]["lenses"], saved["judge"]["lenses"]):
        assert lenses["full"] == {**CHECKS_TRUE, "notes": "No market size and no share of real buyers."}
        assert lenses["output_only"] == {"no_absolute_market_claims": False,
                                         "notes": ("A market size: " + "x" * 500)[:300]}
    assert rep["judge"]["status"] == "blocked"
    assert "judges disagree on no_absolute_market_claims" in rep["judge"]["reasons"]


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
    rep, _ = _run_out(tmp_path, sim.MockSim(judge_verdicts={"judge": {"checks": ["no_absolute_market_claims"], "notes": "?"}}))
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


def test_a_report_whose_gap_may_be_zero_is_not_blocked_for_naming_its_own_interval(tmp_path):
    """The bound below zero was read without its sign and looked up with it, so the judge blocked the run for the code's
    own finding (C26)."""
    idea = tmp_path / "close.md"
    offer = "A simple app that sorts your {} and saves hours. Monthly subscription; some manual setup."
    idea.write_text(f"Bookkeeping help for small firms.\n\n## Arm: Basic plan\n{offer.format('transactions')}\n\n"
                    f"## Arm: Pro plan\n{offer.format('receipts')}\n")
    cfg = run_mod.RunConfig(idea_path=idea, grounding_path=POP, out_dir=tmp_path / "out", seed=1, per_segment=5,
                            controls=False, scorer="hashing")
    rep = run_mod.run(cfg, g.Gateway(backend=sim.MockSim(), budget=g.Budget(usd=20.0))).report
    (low, high), said = rep["pairwise"][0]["ci"], rep["claims"][1]["text"]
    assert low < 0 < high and f"{low:.2f} to {high:.2f}" in said
    assert judge.trace(rep) == []
    other = {**rep, "claims": [rep["claims"][0], {**rep["claims"][1], "text": said.replace(f"{low:.2f}", "-0.99")}]}
    assert judge.trace(other) == ["claim C2 number 0.99 is not in its evidence"]
