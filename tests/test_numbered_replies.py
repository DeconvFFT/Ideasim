"""A persona may answer under the numbers its questions were printed with: exactly 1..n, or exactly q1..qn.

Which question a number means is read from the prompt that was sent, so a reversed list counts from the other end.
The shape of the reply alone decides. Only the model is scripted."""
import json
import re
from pathlib import Path

import pytest

from ideasim import backtest as bt, gateway as g, run as run_mod, sim
from test_backtest_readiness import RUST, _evaluate, _room, real  # noqa: F401 (a fixture)
from test_unusable_replies import PANEL, Model, _counts, _rows, model  # noqa: F401 (a fixture)

ROOT = Path(__file__).resolve().parent.parent
IDEA = ROOT / "fixtures" / "ideas" / "pocket-bookkeeper.md"
POP = ROOT / "fixtures" / "grounding" / "demo_population.csv"
IDS = ("q_price", "q_intent", "q_current")  # the intent question is not the first, so its number matters
STYLES = (pytest.param("{}", id="n"), pytest.param("q{}", id="qn"))


def _questions(ids) -> list[dict]:
    return [{"id": i, "kind": "intent" if i == "q_intent" or i == ids[0] == "q1" else "other",
             "text": f"Text of {i}?"} for i in ids]


def _printed(prompt: str) -> dict[int, str]:
    return {int(n): qid for n, qid in re.findall(r"^(\d+)\. \[(\w+)\]", prompt, re.M)}


def _numbered(prompt: str, style: str) -> dict[str, str]:
    """An answer under each printed number that names the question printed there, in an order of keys that says
    nothing."""
    return {style.format(n): f"answer to {qid}" for n, qid in sorted(_printed(prompt).items(), key=str, reverse=True)}


def _ask(tmp_path, reply, ids=IDS, order="fwd", stop="end_turn") -> tuple[dict, tuple[int, int]]:
    """One persona's answers through Context.ask, and the counts. reply: the text, or a function of the prompt."""
    def backend(req):
        return g.Reply(reply(req.prompt) if callable(reply) else reply, 100, 10, stop)

    cfg = run_mod.RunConfig(idea_path=IDEA, grounding_path=POP, out_dir=tmp_path / "o", scorer="hashing")
    ctx = run_mod.Context(cfg, g.Gateway(backend=backend, budget=g.Budget(usd=5.0)))
    ctx.plan = {"questions": _questions(ids)}
    out = ctx.ask("base", {"offer": "A thing."}, order=order, personas=[{"id": "p1", "traits": {}, "segment": "s"}])
    ans = out[("p1", "offer")]
    return {i: ans[i] for i in ids}, ctx.persona_replies["base"]


@pytest.mark.parametrize("order", ["fwd", "rev"])
@pytest.mark.parametrize("style", STYLES)
def test_each_numbered_answer_goes_to_the_question_printed_with_that_number(tmp_path, style, order):
    ans, counts = _ask(tmp_path, lambda p: json.dumps(_numbered(p, style)), order=order)
    assert ans == {i: f"answer to {i}" for i in IDS}
    assert counts == (1, 0)


@pytest.mark.parametrize("style", STYLES)
def test_from_ten_questions_on_the_numbers_are_still_read_as_numbers(tmp_path, style):
    ids = tuple(f"q_{c}" for c in "abcdefghi") + ("q_intent", "q_k")
    ans, counts = _ask(tmp_path, lambda p: json.dumps(_numbered(p, style)), ids=ids)
    assert ans == {i: f"answer to {i}" for i in ids}
    assert counts == (1, 0)


@pytest.mark.parametrize("style", STYLES)
def test_a_numbered_reply_in_a_code_fence_is_read_like_any_other(tmp_path, style):
    ans, counts = _ask(tmp_path, lambda p: f"```json\n{json.dumps(_numbered(p, style))}\n```")
    assert ans == {i: f"answer to {i}" for i in IDS}
    assert counts == (1, 0)


def test_what_a_numbered_answer_says_does_not_matter_and_the_others_may_be_blank(tmp_path):
    ans, counts = _ask(tmp_path, '{"1": "", "2": "I refuse to answer.", "3": null}')
    assert ans["q_intent"] == "I refuse to answer."
    assert counts == (1, 0)


@pytest.mark.parametrize("intent", ['""', '"  "', "null"])
@pytest.mark.parametrize("style", STYLES)
def test_a_numbered_reply_with_a_blank_intent_answer_is_unusable(tmp_path, style, intent):
    a, b, c = (style.format(n) for n in (1, 2, 3))
    assert _ask(tmp_path, f'{{"{a}": "x", "{b}": {intent}, "{c}": "y"}}')[1] == (1, 1)


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_a_numbered_reply_that_was_refused_or_cut_off_is_unusable(tmp_path, stop):
    assert _ask(tmp_path, '{"1": "x", "2": "y", "3": "z"}', stop=stop)[1] == (1, 1)


AMBIGUOUS = {
    "a number missing": {"1": "a", "2": "b"},
    "a q number missing": {"q1": "a", "q2": "b"},
    "one too many": {"1": "a", "2": "b", "3": "c", "4": "d"},
    "a q number too many": {"q1": "a", "q2": "b", "q3": "c", "q4": "d"},
    "a note beside the numbers": {"1": "a", "2": "b", "3": "c", "note": "d"},
    "counted from 0": {"0": "a", "1": "b", "2": "c"},
    "a gap": {"1": "a", "2": "b", "4": "c"},
    "both styles": {"1": "a", "q2": "b", "3": "c"},
    "a number in both styles": {"1": "a", "q1": "a", "2": "b", "3": "c"},
    "another spelling": {"Q1": "a", "Q2": "b", "Q3": "c"},
    "a leading zero": {"01": "a", "2": "b", "3": "c"},
    "dots": {"1.": "a", "2.": "b", "3.": "c"},
    "wrapped in an object": {"answers": {"1": "a", "2": "b", "3": "c"}},
    "nothing": {},
}


@pytest.mark.parametrize("case", AMBIGUOUS)
def test_an_ambiguous_reply_stays_unusable_and_nothing_is_moved(tmp_path, case):
    ans, counts = _ask(tmp_path, json.dumps(AMBIGUOUS[case]))
    assert ans == dict.fromkeys(IDS, "") and counts == (1, 1)


@pytest.mark.parametrize("text", ['{"1": "a", "2": "b", "3": "c", "2": "d"}',
                                  '{"q1": "a", "q2": "b", "q2": "d", "q3": "c"}'])
def test_a_repeated_number_stays_unusable(tmp_path, text):
    """A JSON parser keeps the last of the two, after which the keys look complete."""
    ans, counts = _ask(tmp_path, text)
    assert ans["q_price"] == ans["q_current"] == "" and counts == (1, 1)


@pytest.mark.parametrize("text", ["1. a\n2. b\n3. c", "{'1': 'a', '2': 'b', '3': 'c'}",
                                  '{"1": "a", "2": "b", "3": "c",}', '{"1": "a", "2": "b", "3": "c'])
def test_numbered_text_that_is_not_json_stays_unusable(tmp_path, text):
    ans, counts = _ask(tmp_path, text)
    assert ans == {"q_price": "", "q_intent": text, "q_current": ""} and counts == (1, 1)


@pytest.mark.parametrize("order", ["fwd", "rev"])
def test_ids_that_look_like_numbers_are_ids(tmp_path, order):
    ids = ("q1", "q2", "q3")
    ans, counts = _ask(tmp_path, '{"q1": "a", "q2": "b", "q3": "c"}', ids=ids, order=order)
    assert ans == {"q1": "a", "q2": "b", "q3": "c"} and counts == (1, 0)


def test_one_real_id_among_the_numbers_stops_any_remapping(tmp_path):
    ids = ("q_price", "q2", "q_intent")
    ans, counts = _ask(tmp_path, '{"q1": "a", "q2": "b", "q3": "c"}', ids=ids)
    assert ans == {"q_price": "", "q2": "b", "q_intent": ""} and counts == (1, 1)


@pytest.mark.parametrize("style", STYLES)
def test_a_real_id_beside_a_full_set_of_numbers_wins(tmp_path, style):
    reply = {**{style.format(n): "numbered" for n in (1, 2, 3)}, "q_intent": "by id"}
    ans, counts = _ask(tmp_path, json.dumps(reply))
    assert ans == {"q_price": "", "q_intent": "by id", "q_current": ""} and counts == (1, 0)


def _run(tmp_path, name: str, style: str | None):
    inner = sim.MockSim()

    def backend(req):
        reply = inner(req)
        if req.role != "worker" or style is None:
            return reply
        by_id = json.loads(reply.text)
        text = json.dumps({style.format(n): by_id[qid] for n, qid in _printed(req.prompt).items()})
        return g.Reply(text, reply.input_tokens, reply.output_tokens)

    cfg = run_mod.RunConfig(idea_path=IDEA, grounding_path=POP, out_dir=tmp_path / name, per_segment=4,
                            scorer="hashing")
    return run_mod.run(cfg, g.Gateway(backend=backend, budget=g.Budget(usd=50)))


@pytest.mark.parametrize("style", STYLES)
def test_a_whole_run_answered_by_number_gives_the_results_of_one_answered_by_id(tmp_path, style):
    """The controls ask in reverse order too."""
    by_id, numbered = _run(tmp_path, "id", None), _run(tmp_path, "number", style)
    assert numbered.persona_replies == by_id.persona_replies
    assert all(bad == 0 for _, bad in numbered.persona_replies.values())
    assert (numbered.out_dir / "answers.jsonl").read_bytes() == (by_id.out_dir / "answers.jsonl").read_bytes()
    assert numbered.report["arms"] == by_id.report["arms"]
    assert numbered.report["controls"] == by_id.report["controls"]


@pytest.mark.parametrize("text, usable", [
    ('{"1": "I would buy it", "2": "Price.", "3": "Nothing."}', True),
    ('{"q1": "I would buy it", "q2": "Price.", "q3": "Nothing."}', True),
    ('{"1": "I would buy it", "2": "Price."}', False),
    ('{"1": " ", "2": "Price.", "3": "Nothing."}', False),
    ('{"1": "I would buy it", "q2": "Price.", "3": "Nothing."}', False),
], ids=["n", "qn", "a-number-missing", "blank-intent", "mixed"])
def test_a_recorded_numbered_reply_is_asked_again_exactly_when_a_run_cannot_use_it(tmp_path, text, usable):
    recording = g.RecordedBackend(tmp_path / "r.jsonl", fallback=lambda req: g.Reply(text, 100, 10))
    idea = tmp_path / "idea.md"
    idea.write_text(bt.load_items(bt.ROOT / "fixtures/backtest/synthetic-v1" / bt.ITEMS_NAME)[0].brief)
    workers, inner = [], sim.MockSim()

    def backend(req):
        if req.role != "worker":
            return inner(req)
        workers.append(req)
        return recording(req)

    cfg = run_mod.RunConfig(idea_path=idea, grounding_path=bt.DEFAULT_GROUNDING, out_dir=tmp_path / "o", per_segment=1,
                            scorer="hashing", controls=False)
    asked, bad = run_mod.run(cfg, g.Gateway(backend=backend, budget=g.Budget(usd=50))).persona_replies["base"]
    again = bt._Reask(recording)
    assert asked == len(workers) and bad == (0 if usable else asked)
    assert [again.holds(q) for q in workers] == [usable] * asked
    assert [again(q).replayed for q in workers] == [usable] * asked


def test_the_backtest_counts_a_recorded_numbered_reply_as_usable_and_pays_nothing_to_ask_again(tmp_path, capsys,
                                                                                               model, real):
    a = bt.load_frozen(real).split["dev"][0]
    model.spoilt = {a: (1, g.Reply('{"1": "I would buy it", "2": "Price.", "3": "Nothing."}', 100, 10, "end_turn"))}
    argv = (*PANEL, "--split", "dev", "--predictors", "hybrid,base_rate", "--grounding", RUST, "--backend",
            f"record:{tmp_path / 'r.jsonl'}")
    rc, _, err = _evaluate(capsys, real, *argv)
    assert rc == 0, err
    assert any(q.role == "worker" and _room(a) in q.prompt for q in model.asked)
    model.asked = []
    rc, out, err = _evaluate(capsys, real, *argv, "--reask-unusable")
    assert rc == 0, err
    assert _counts(_rows(out)[a]) == (0, 16, True) and model.asked == []


PROMPT = """Here is an offer.
<offer>
A thing.
</offer>

Questions:
{}

Return JSON with one key per question id and your answer, in your own words, as the value."""


@pytest.mark.parametrize("order, lines, key", [
    ("fwd", "1. [q_price] Text of q_price?\n2. [q_intent] Text of q_intent?\n3. [q_current] Text of q_current?",
     "156e086bd355ca738bfa614d8e32f624eb391d54c3ad18cadeb13ec7a3239b9c"),
    ("rev", "1. [q_current] Text of q_current?\n2. [q_intent] Text of q_intent?\n3. [q_price] Text of q_price?",
     "f252068ab63e3565a4fbb282963d0775cf836ceab003528a5a5e3e35171f5405"),
])
def test_the_prompt_and_the_key_a_recording_is_replayed_by_do_not_change(order, lines, key):
    prompt = run_mod.worker_prompt("A thing.", _questions(IDS), order=order)
    assert prompt == PROMPT.format(lines)
    req = g.Request(role="worker", model="m", prompt=prompt, system="s", max_tokens=100, needs="q_intent")
    assert req.key() == key
