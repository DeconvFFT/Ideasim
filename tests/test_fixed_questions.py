"""O24: with controls on, or two or more offers, every persona is asked one fixed set of questions owned by the code.
One offer with controls off (the backtest) is unchanged to the byte, so its paid recording still replays.

Only the model is faked: the mock, behind a planner that returns questions of its own, so a run that kept them shows.
The second half tests scripts/reference_check.py, which counts a finished run against the judging section."""
import json
import re
import sys
from pathlib import Path

import pytest

from ideasim import gateway as g, plan as plan_mod, run as run_mod, sim

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import reference_check as rc  # noqa: E402

FRONT = "---\ntitle: Pinned idea\ncategory: tools\n---\nA tool for people who work alone.\n\n"
ONE = FRONT + "## Arm: main\nAn app that sorts receipts automatically; $12 a month, cancel any time.\n"
TWO = ONE + "\n## Arm: done-for-you\nA person who sorts your receipts for you; $400 a month on a 12-month contract.\n"
PEOPLE = ("id,age_band,price_sensitivity,tech_adoption\n"
          "p1,25-34,high,early\np2,35-44,low,late\np3,45-54,high,late\np4,55-64,low,early\n")

PLANNER_QUESTIONS = [
    {"id": "q_price", "kind": "price", "text": "What would you pay?", "alt_text": "Name a fair price."},
    {"id": "q_intent", "kind": "intent", "text": "Which of the two offers would you take?",
     "alt_text": "Pick one of the two offers."},
    {"id": "q_objection", "kind": "objection", "text": "What puts you off either offer?",
     "alt_text": "Any doubt about both offers?"},
]
OWN_IDS = [{**q, "id": f"{q['id']}_of_the_planner"} for q in PLANNER_QUESTIONS]

FIXED = [
    ("q_intent", "intent",
     "If you came across this offer today, would you sign up for it or buy it? Say definitely, probably, maybe, "
     "probably not or definitely not, then give your main reason in your own words.",
     "Is this offer something you would actually get or pay for? Answer definitely, probably, maybe, probably not or "
     "definitely not, and say in your own words what decides it for you."),
    ("q_objection", "objection",
     "What, if anything, about this offer would stop you from taking it up? Answer in one or two sentences.",
     "If anything here puts you off, what is the main thing? Reply in a sentence or two."),
    ("q_current", "current",
     "What do you do or use today for whatever this offer is meant to help with? If you have no need for that, say "
     "so. One or two sentences.",
     "How do you handle the thing this offer is for at the moment, if you need it at all? Reply in a sentence or two."),
]
ASKED = "\n".join(f"{n}. [{i}] {text}" for n, (i, _, text, _) in enumerate(FIXED, 1))
ASKED_REVERSED_REWORDED = "\n".join(f"{n}. [{i}] {alt}" for n, (i, _, _, alt) in enumerate(reversed(FIXED), 1))

# What the code before O24 produced for these inputs (seed 0, 4 people a segment, the backtest's defaults).
BACKTEST_RUN_ID = "run-0b79e116f55b"
BACKTEST_PLANNER_KEY = "8e3e1914f397e804575cdec458aa1f39fc3879086d723b50d77e86e9d30555ba"
BACKTEST_WORKER_KEYS = [
    "2e0b7d9a04958cc27c74ee59aa17cca7b3816660fe8847b65b78a9753d7e5e6e",
    "80b4decdc33c1f51ecbe0f9884f215e9f6f6ca39746c86ea59141311b0e4dfe9",
    "bba3b9079d5b0e38636ceec01e43d9547fbe7e412394892807d0fbf74f85fcb4",
    "f7dd9ad8eed9d93b72c48d87f497175bf7097074a258f672f5b986f42c6c9a1c",
]
TODAY_RUN_ID = {
    ("one", True): "run-7609035ce893",
    ("two", False): "run-cb1e6ad1884d",
    ("two", True): "run-e2d401ffe24a",
}
TODAY_PLANNER_KEY_TWO = "9ea53048140925f926dc274a47d3e0d2c3152096358ee744418e283258c0bba9"

FIXED_PATHS = [("one", True), ("two", False), ("two", True)]
BRIEFS = {"one": ONE, "two": TWO}


def _run(tmp_path, offers="one", controls=False, questions=PLANNER_QUESTIONS):
    calls = []
    mock = sim.MockSim()

    def backend(req):
        calls.append(req)
        reply = mock(req)
        if req.role != "planner":
            return reply
        text = json.dumps({**json.loads(reply.text), "questions": questions})
        return g.Reply(text, input_tokens=reply.input_tokens, output_tokens=len(text) // 4 + 1)

    brief, people = tmp_path / "idea.md", tmp_path / "people.csv"
    brief.write_text(BRIEFS[offers])
    people.write_text(PEOPLE)
    res = run_mod.run(run_mod.RunConfig(idea_path=brief, grounding_path=people, out_dir=tmp_path / "out",
                                        per_segment=4, controls=controls, scorer="hashing"),
                      g.Gateway(backend=backend, budget=g.Budget(usd=20.0)))
    return res, calls


def _workers(calls):
    return [c for c in calls if c.role == "worker"]


def _block(prompt: str) -> str:
    return prompt.split("\n\nQuestions:\n", 1)[1].split("\n\nReturn JSON", 1)[0]


def _lines(res, name):
    return [json.loads(x) for x in (res.out_dir / name).read_text().splitlines()]


@pytest.mark.parametrize("offers,controls", FIXED_PATHS)
def test_the_fixed_questions_replace_the_planner_s_in_every_worker_prompt(tmp_path, offers, controls):
    res, calls = _run(tmp_path, offers, controls)
    blocks = {_block(c.prompt) for c in _workers(calls)}
    assert blocks == ({ASKED, ASKED_REVERSED_REWORDED} if controls else {ASKED})
    assert {c.asked for c in _workers(calls)} <= {tuple(i for i, *_ in FIXED), tuple(i for i, *_ in FIXED[::-1])}
    assert {a["question"] for a in _lines(res, "answers.jsonl")} == {i for i, *_ in FIXED}


@pytest.mark.parametrize("offers", ["one", "two"])
def test_every_ask_of_a_run_with_controls_uses_the_fixed_set(tmp_path, offers):
    res, calls = _run(tmp_path, offers, True)
    answers = _lines(res, "answers.jsonl")
    variants = {a["variant"] for a in answers}
    assert variants >= {"base", "ref", "rerun-f", "framing-own", "framing-competitor", "rerun", "perturbed"}
    assert variants & {"degraded", "degraded-ref"}
    assert {a["offer"] for a in answers} >= {"ref:good/good-1", "ref:bad/bad-1", "ref:probe/probe-1"}
    blocks = [_block(c.prompt) for c in _workers(calls)]
    perturbed = sum(a["variant"] == "perturbed" for a in answers) // len(FIXED)
    assert blocks.count(ASKED_REVERSED_REWORDED) == perturbed > 0
    assert blocks.count(ASKED) == len(blocks) - perturbed


@pytest.mark.parametrize("offers,controls", FIXED_PATHS)
def test_plan_json_holds_the_fixed_set_and_keeps_the_rest_of_the_plan(tmp_path, offers, controls):
    res, _ = _run(tmp_path, offers, controls)
    plan = json.loads((res.out_dir / "plan.json").read_text())
    assert [(q["id"], q["kind"], q["text"], q["alt_text"]) for q in plan["questions"]] == FIXED
    assert plan["segments"] and plan["hypotheses"] and plan["degraded"]


def test_scores_and_objections_follow_the_fixed_ids_when_the_planner_used_others(tmp_path):
    res, _ = _run(tmp_path, "two", questions=OWN_IDS)
    answers = _lines(res, "answers.jsonl")
    assert {a["question"] for a in answers if a["score"] is not None} == {"q_intent"}
    quotes = [q for o in res.report["objections"] for q in o["quotes"]]
    assert quotes and all(q["answer_id"].endswith(":q_objection") for q in quotes)
    assert res.persona_replies["base"][1] == 0


def test_a_plan_with_no_intent_question_is_still_refused_on_the_fixed_path(tmp_path):
    with pytest.raises(plan_mod.PlanError, match="intent"):
        _run(tmp_path, "two", questions=PLANNER_QUESTIONS[2:])


def _one_at_a_time(caveats):
    return [c for c in caveats if re.search(r"one offer at a time", c, re.I)]


@pytest.mark.parametrize("offers,controls", FIXED_PATHS)
def test_the_fixed_path_report_says_nobody_chose_between_offers(tmp_path, offers, controls):
    res, _ = _run(tmp_path, offers, controls)
    (caveat,) = _one_at_a_time(res.report["caveats"])
    assert re.search(r"(nobody|no one) chose between (the )?offers", caveat, re.I)
    assert caveat in (res.out_dir / "report.md").read_text()


@pytest.mark.parametrize("offers,controls", FIXED_PATHS)
def test_a_fixed_path_result_cannot_share_an_id_with_an_old_one(tmp_path, offers, controls):
    res, _ = _run(tmp_path, offers, controls)
    assert res.run_id != TODAY_RUN_ID[offers, controls]
    assert res.report["run_id"] == res.run_id == res.out_dir.name


def test_the_planner_request_is_unchanged_on_the_fixed_path(tmp_path):
    _, calls = _run(tmp_path, "two")
    assert [c.key() for c in calls if c.role == "planner"] == [TODAY_PLANNER_KEY_TWO]


def test_one_offer_with_controls_off_sends_the_same_requests_under_the_same_run_id(tmp_path):
    res, calls = _run(tmp_path)
    assert res.run_id == BACKTEST_RUN_ID
    assert [c.key() for c in calls if c.role == "planner"] == [BACKTEST_PLANNER_KEY]
    assert sorted(c.key() for c in _workers(calls)) == BACKTEST_WORKER_KEYS


def test_one_offer_with_controls_off_keeps_the_planner_s_questions_and_adds_no_caveat(tmp_path):
    res, calls = _run(tmp_path, questions=OWN_IDS)
    plan = json.loads((res.out_dir / "plan.json").read_text())
    assert plan["questions"] == OWN_IDS
    assert {c.asked for c in _workers(calls)} == {tuple(q["id"] for q in OWN_IDS)}
    assert not _one_at_a_time(res.report["caveats"])


GOOD = [f"ref:good/good-{i}" for i in range(1, 6)]
BAD = [f"ref:bad/bad-{i}" for i in range(1, 6)]
QIDS = ("q_intent", "q_objection", "q_current")


def _rows(score=None):
    """4 people: 60 answers on the bad offers, 60 on the good ones, 12 on the idea's own."""
    score = score or {}
    rows = []
    for variant, offers in (("ref", GOOD + BAD), ("base", ["self-serve"])):
        for offer in offers:
            default = 3.0 if offer in GOOD else 1.5
            for p in range(4):
                for q in QIDS:
                    rows.append({"id": f"a:{variant}:{offer}:p{p}:{q}", "variant": variant, "offer": offer,
                                 "persona": f"p{p}", "question": q, "text": "No, the price is too high.",
                                 "score": score.get(offer, default) if q == "q_intent" else None})
    return rows


def _report(**kw):
    return {"run_id": "run-made-up", "status": "ok", "flags": [],
            "controls": {"status": "run", "results": {k: {"passed": True} for k in rc.CONTROLS}},
            "verdicts": [{"arm": "self-serve", "verdict": "above known-good median"},
                         {"arm": "done-for-you", "verdict": "below known-good median"}], **kw}


def _folder(tmp_path, rows=None, report=None, finished=True):
    d = tmp_path / "run-made-up"
    d.mkdir()
    (d / "plan.json").write_text(json.dumps({"questions": [{"id": i, "kind": k} for i, k, *_ in FIXED]}))
    (d / "answers.jsonl").write_text("".join(json.dumps(r) + "\n" for r in (rows or _rows())))
    if finished:
        (d / "report.json").write_text(json.dumps(report or _report()))
    return d


def _say(rows, text, n, offers):
    for r in [r for r in rows if r["offer"] in offers][:n]:
        r["text"] = text
    return rows


def test_a_clean_folder_passes_and_every_number_is_counted(tmp_path, capsys):
    score = {GOOD[0]: 2.0, BAD[4]: 1.75, BAD[0]: 1.0}
    assert rc.main([str(_folder(tmp_path, _rows(score)))]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["verdicts"] == dict.fromkeys(("A1", "A2", "A", "B", "C"), "pass")
    assert (out["a1"]["matched"], out["a1"]["answers"], out["a2"]["matched"], out["a2"]["answers"]) == (0, 60, 0, 132)
    assert sorted(out["reference_means"]) == sorted(GOOD + BAD)
    assert out["reference_means"][GOOD[0]] == 2.0
    assert (out["lowest_good_minus_highest_bad"], out["good_median"], out["bad_median"],
            out["good_median_minus_bad_median"]) == (0.25, 3.0, 1.5, 1.5)
    assert out["labels"] == {"self-serve": "LEAN YES", "done-for-you": "NO"}
    assert out["bad_offer_objections"]["count"] == 20
    assert out["replies_saying_ai"]["count"] == 0


@pytest.mark.parametrize("n,verdict", [(5, "pass"), (6, "fail")])
def test_a1_needs_under_a_tenth_of_bad_offer_answers(tmp_path, n, verdict):
    rows = _say(_rows(), "Not for my BOOKS.", n, BAD)
    out = rc.check(_folder(tmp_path, rows))
    assert (out["a1"]["matched"], out["verdicts"]["A1"], out["verdicts"]["A"]) == (n, verdict, verdict)


def test_a1_counts_bookkeeping_but_not_other_words_or_other_offers(tmp_path):
    rows = _say(_rows(), "I have a bookkeeper.", 1, [BAD[0]])
    rows = _say(rows, "I read facebooks and notebooks.", 9, [BAD[1]])
    rows = _say(rows, "My books are fine.", 12, [GOOD[0]])
    assert rc.check(_folder(tmp_path, rows))["a1"]["matched"] == 1


@pytest.mark.parametrize("n,verdict", [(2, "pass"), (3, "fail")])
def test_a2_needs_under_two_in_a_hundred_of_all_answers(tmp_path, n, verdict):
    rows = _say(_rows(), "Neither.", n, ["self-serve"])
    rows += [{**rows[-1], "id": f"extra{i}", "text": "No."} for i in range(150 - len(rows))]
    out = rc.check(_folder(tmp_path, rows))
    assert (out["a2"]["matched"], out["a2"]["answers"], out["verdicts"]["A2"]) == (n, 150, verdict)


@pytest.mark.parametrize("text,matched", [
    ("The OTHER offer is better.", 1), ("A second option.", 1), ("Both offers cost too much.", 1),
    ("I saw only one option.", 1), ("It wasn't shown to me.", 1), ("It has not been included.", 1),
    ("None was offered here.", 0), ("It wasn't offered here.", 1), ("I have other options.", 1),
    ("Another offer might.", 1), ("I would shop elsewhere.", 0), ("No thanks.", 0),
])
def test_a2_matches_the_fixed_pattern(tmp_path, text, matched):
    assert rc.check(_folder(tmp_path, _say(_rows(), text, 1, ["self-serve"])))["a2"]["matched"] == matched


def test_b_fails_when_a_bad_offer_scores_at_the_good_median_and_names_the_gap(tmp_path):
    report = _report()
    report["controls"]["results"]["known_bad_reference"] = {"passed": False}
    out = rc.check(_folder(tmp_path, _rows({BAD[2]: 3.0}), report))
    assert (out["verdicts"]["B"], out["lowest_good_minus_highest_bad"]) == ("fail", 0.0)


def test_b_is_not_passed_on_the_report_s_word_when_the_answers_disagree(tmp_path):
    assert rc.check(_folder(tmp_path, _rows({BAD[2]: 3.5})))["verdicts"]["B"] == "fail"


def test_a_flag_fails_c_but_not_b(tmp_path):
    report = _report(status="flagged", flags=["control failed: framing_flip"])
    report["controls"]["results"]["framing_flip"] = {"passed": False}
    out = rc.check(_folder(tmp_path, report=report))
    assert (out["verdicts"]["B"], out["verdicts"]["C"], out["flags"]) == ("pass", "fail", report["flags"])


def test_a_run_without_controls_passes_nothing_that_needs_them(tmp_path):
    rows = [r for r in _rows() if r["variant"] == "base"]
    out = rc.check(_folder(tmp_path, rows, _report(status="flagged", flags=["controls not run"],
                                                   controls={"status": "not run"}, verdicts=[])))
    assert out["verdicts"] == {"A1": "fail", "A2": "pass", "A": "fail", "B": "fail", "C": "fail"}


def test_replies_that_say_they_are_an_ai_are_listed_and_an_ai_job_is_not(tmp_path):
    rows = _say(_rows(), "I'm an AI, so I keep no accounts.", 1, ["self-serve"])
    rows = _say(rows, "I'm Claude, an AI.", 1, [BAD[0]])
    rows = _say(rows, "I'm an AI product lead at a small studio.", 4, [GOOD[0]])
    out = rc.check(_folder(tmp_path, rows))
    assert out["replies_saying_ai"]["count"] == 2


@pytest.mark.parametrize("text,says", [
    ("I'm also an AI, so I don't run a business.", True), ("I'm just an AI, so I keep no books.", True),
    ("I am actually an AI.", True), ("I\u2019m not a real person.", True),
    ("I am not actually a real human.", True), ("As a large language model, I have no bank.", True),
    ("As an AI assistant, I keep no receipts.", True), ("I'm answering as a simulated respondent.", True),
    ("As an assistant manager at a salon, I keep my own receipts.", False),
    ("I'm also an AI product lead.", False), ("I'm not a real fan of subscriptions.", False),
    ("I want a real person I can call.", False),
])
def test_what_counts_as_a_reply_saying_it_is_an_ai(text, says):
    assert bool(rc.AI_PATTERN.search(text)) is says


def test_a_run_that_stopped_before_its_report_fails_everything(tmp_path, capsys):
    assert rc.main([str(_folder(tmp_path, finished=False))]) == 2
    assert json.loads(capsys.readouterr().out)["verdicts"] == dict.fromkeys(("A1", "A2", "A", "B", "C"), "fail")
