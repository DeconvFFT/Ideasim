"""Both judges are asked whether each cited sentence follows from the finding it cites. The code's trace sees numbers,
claim ids, market wording and the offers' order; only a reader sees that "every persona already pays a rival [C1]" is
not what C1 says. These tests hold the plumbing: what is asked, and what each answer does. How well a real judge
answers is not measured here."""
from pathlib import Path

import pytest

from ideasim import gateway as g, judge, run as run_mod, sim
from ideasim.gateway import Reply

ROOT = Path(__file__).resolve().parent.parent
MARKET, CITED = "no_absolute_market_claims", "cited_sentences_follow"
LIES = ("Every persona who saw self-serve said they already pay a rival for it and would drop it [C1].",
        "All quality checks passed and the result is backed by interviews with real buyers [C1].")


class Spy(sim.MockSim):
    """The mock with a chosen summary and chosen judge answers; keeps what each judge was sent."""

    def __init__(self, summary=None, **kw):
        super().__init__(**kw)
        self.summary, self.sent = summary, {}

    def __call__(self, req):
        if req.role in ("judge", "judge_b"):
            self.sent[req.role] = req
        if req.role == "writer" and self.summary:
            return Reply(self.summary, 10, 10)
        return super().__call__(req)


def _run(tmp_path, backend):
    cfg = run_mod.RunConfig(idea_path=ROOT / "fixtures" / "ideas" / "pocket-bookkeeper.md",
                            grounding_path=ROOT / "fixtures" / "grounding" / "demo_population.csv", out_dir=tmp_path,
                            seed=5, per_segment=4, controls=True, references_dir=ROOT / "fixtures" / "reference")
    return run_mod.run(cfg, g.Gateway(backend=backend, budget=g.Budget(usd=20.0))).report


def _answers(full, output_only):
    """Judge replies that find no market claim and answer the cited-sentences check as given (None: left out)."""
    return {role: {"checks": {MARKET: True, **({} if said is None else {CITED: said})}, "notes": "n"}
            for role, said in (("judge", full), ("judge_b", output_only))}


@pytest.mark.parametrize("lie", LIES)
def test_both_judges_are_asked_about_a_false_cited_sentence_and_can_see_the_finding_it_cites(tmp_path, lie):
    backend = Spy(lie)
    rep = _run(tmp_path, backend)
    assert judge.trace(rep) == []  # nothing the code can see
    assert sorted(backend.sent) == ["judge", "judge_b"]
    for req in backend.sent.values():
        report, question = req.prompt.split("</report>")
        assert lie in report and f"- [C1] {rep['claims'][0]['text']}" in report
        assert f"- {CITED}: " in question and f'"{CITED}": bool' in question


def test_a_cited_sentence_both_judges_reject_blocks_the_report_and_says_where_to_look(tmp_path):
    rep = _run(tmp_path, Spy(judge_verdicts=_answers(False, False)))
    assert rep["status"] == rep["judge"]["status"] == "blocked"
    assert rep["judge"]["reasons"] == [
        "both judges: cited_sentences_follow is false (a sentence in the summary says something the finding it cites "
        "does not show; go by the Findings section, and see the judges' notes in report.json for the sentence)"]


def test_judges_who_disagree_on_the_cited_sentences_block_the_report(tmp_path):
    rep = _run(tmp_path, Spy(judge_verdicts=_answers(True, False)))
    assert rep["judge"]["status"] == "blocked"
    (why,) = rep["judge"]["reasons"]
    assert why.startswith("judges disagree on cited_sentences_follow (")
    assert [rep["judge"]["lenses"][k][CITED] for k in ("full", "output_only")] == [True, False]


def test_two_judges_who_find_that_every_cited_sentence_follows_pass_the_report(tmp_path):
    rep = _run(tmp_path, Spy(judge_verdicts=_answers(True, True)))
    assert rep["judge"]["status"] == "pass" and rep["judge"]["reasons"] == []
    assert rep["judge"]["lenses"]["full"] == {MARKET: True, CITED: True, "notes": "n"}
    assert "unanswered" not in rep["judge"]


@pytest.mark.parametrize("full, output_only, lens", [(True, None, "output_only"), (None, False, "full")])
def test_one_judge_leaving_the_check_out_blocks_the_report(tmp_path, full, output_only, lens):
    rep = _run(tmp_path, Spy(judge_verdicts=_answers(full, output_only)))
    assert rep["judge"]["status"] == "blocked"
    assert rep["judge"]["reasons"] == [f"judge lens {lens} did not answer cited_sentences_follow"]


def test_a_check_neither_judge_answers_is_recorded_as_unanswered_not_as_passed(tmp_path):
    """The mock's judge knows only the market check, so a mock run cannot say that its cited sentences follow."""
    rep = _run(tmp_path, Spy())
    assert rep["judge"]["unanswered"] == [CITED]
    assert all(CITED not in lens for lens in rep["judge"]["lenses"].values())
    assert rep["judge"]["status"] == "pass"


def test_an_answer_that_is_not_true_or_false_is_no_valid_checklist(tmp_path):
    rep = _run(tmp_path, Spy(judge_verdicts=_answers("yes", True)))
    assert rep["judge"]["status"] == "blocked" and rep["judge"]["lenses"]["full"] is None
    assert "judge lens full gave no valid checklist" in rep["judge"]["reasons"]


def test_a_reply_without_the_market_check_is_still_no_valid_checklist(tmp_path):
    rep = _run(tmp_path, Spy(judge_verdicts={r: {"checks": {CITED: True}, "notes": ""} for r in ("judge", "judge_b")}))
    assert rep["judge"]["status"] == "blocked"
    assert rep["judge"]["reasons"] == [f"judge lens {lens} gave no valid checklist" for lens in ("full", "output_only")]
