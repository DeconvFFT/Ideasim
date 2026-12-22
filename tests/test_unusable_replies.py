"""How many of a prediction's persona replies could not be used is counted, shown and held to a limit.

A run scores an unusable reply like an answer that says nothing. In a backtest nobody opened the reports that flag it,
so a swarm whose personas mostly refused would have been scored, on the sealed test too. Only the model is scripted."""
import json

import pytest

from ideasim import backtest as bt, gateway as g, run as run_mod, sim
from test_backtest_readiness import GATE, RUST, _evaluate, _results, _room, _scorings, real  # noqa: F401 (a fixture)
from test_cli import _printed_path

GOOD = '{"q_intent": "I would buy it"}'
UNUSABLE = {  # what comes back, and the kind the run's own report counts it as
    "refused": g.Reply("I can't play this person.", 100, 10, "refusal"),
    "refused, with JSON": g.Reply(GOOD, 100, 10, "refusal"),
    "cut off": g.Reply('{"q_intent": "Yes, I', 100, 10, "max_tokens"),
    "cut off after its JSON": g.Reply(GOOD, 100, 10, "max_tokens"),
    "empty": g.Reply(" \n", 100, 0, "end_turn"),
    "not JSON": g.Reply("I would buy it.", 100, 10, "end_turn"),
    "nested too deep": g.Reply('{"a": ' + "[" * 200 + "]" * 200 + "}", 100, 10, "end_turn"),
    "no answer to the purchase question": g.Reply('{"q_objection": "The price."}', 100, 10, "end_turn"),
    "a blank answer to it": g.Reply('{"q_intent": " ", "q_objection": "The price."}', 100, 10, "end_turn"),
    "null for it": g.Reply('{"q_intent": null, "q_objection": "The price."}', 100, 10, "end_turn"),
}
PANEL = ("--per-segment", "16")  # these items reach one segment, so 16 personas each


class Model:
    """The scripted model in the paid backend's place. The first `n` persona questions about a venture get `reply`."""

    def __init__(self):
        self.asked: list[g.Request] = []
        self.spoilt: dict[str, tuple[int, g.Reply]] = {}
        self.only: str | None = None
        self._hit: dict[str, list[str]] = {}

    def answer(self, req: g.Request) -> g.Reply | None:
        for venture, (n, reply) in self.spoilt.items():
            if req.role == "worker" and self.only in (None, req.model) and _room(venture) in req.prompt:
                hit = self._hit.setdefault(venture, [])
                if req.key() not in hit and len(hit) < n:
                    hit.append(req.key())
                if req.key() in hit:
                    return reply
        return None


@pytest.fixture
def model(monkeypatch) -> Model:
    box = Model()

    class StandIn(sim.MockSim):
        def __call__(self, req):
            box.asked.append(req)
            return box.answer(req) or super().__call__(req)

    monkeypatch.setattr(g, "ClaudeCLIBackend", StandIn)
    return box


def _rows(out: str, predictor: str = "hybrid") -> dict[str, dict]:
    lines = _printed_path(out, "metrics:").with_name("predictions.jsonl").read_text().splitlines()
    return {r["id"]: r for r in map(json.loads, lines) if r["predictor"] == predictor}


def _counts(row: dict) -> tuple:
    return row["persona_replies_unusable"], row["persona_replies"], row["ok"]


@pytest.mark.parametrize("kind", UNUSABLE)
def test_each_unusable_reply_is_counted_once_and_shown(capsys, model, real, kind):
    """A cut-off reply is seldom whole JSON either: the run's report counts it under both kinds."""
    a, b = bt.load_frozen(real).split["dev"][:2]
    model.spoilt = {a: (1, UNUSABLE[kind])}
    rc, out, err = _evaluate(capsys, real, *PANEL, "--split", "dev", "--predictors", "hybrid,base_rate", "--grounding",
                             RUST, "--backend", "claude-cli")
    assert rc == 0, err
    rows, (m, page) = _rows(out), _results(out)
    assert _counts(rows[a]) == (1, 16, True) and _counts(rows[b]) == (0, 16, True)
    assert _counts(_rows(out, "base_rate")[a]) == (None, None, True)
    assert m["persona_replies"]["hybrid"] == {"asked": 128, "unusable": 1, "failed": [],
                                              "by_prediction": {a: {"unusable": 1, "asked": 16}}}
    assert f"hybrid: 1 of 128 persona replies could not be used: {a} (1 of 16)." in page


def test_a_run_without_unusable_replies_says_so(capsys, model, real):
    rc, out, err = _evaluate(capsys, real, *PANEL, "--split", "dev", "--predictors", "hybrid,base_rate", "--grounding",
                             RUST, "--backend", "claude-cli")
    assert rc == 0, err
    m, page = _results(out)
    assert m["persona_replies"]["hybrid"] == {"asked": 128, "unusable": 0, "by_prediction": {}, "failed": []}
    assert "hybrid: all 128 persona replies could be used." in page


@pytest.mark.parametrize("bad, asked, too_many", [(0, 10, False), (1, 10, False), (1, 9, True), (2, 20, False),
                                                  (3, 29, True), (3, 30, False), (7, 70, False), (0, 0, False)])
def test_the_limit_is_more_than_one_in_ten(bad, asked, too_many):
    assert bt.too_many_unusable(bad, asked) is too_many


@pytest.mark.parametrize("split", ["test", "dev"])
def test_a_prediction_with_more_than_one_in_ten_keeps_the_sealed_test_closed_and_a_rerun_pays_for_those_alone(
        tmp_path, capsys, model, real, split):
    venture = bt.load_frozen(real).split[split][0]
    model.spoilt = {venture: (2, UNUSABLE["refused"])}
    argv = (*PANEL, *GATE, "--split", "test", "--backend", f"record:{tmp_path / 'r.jsonl'}", "--grounding", RUST)
    rc, out, err = _evaluate(capsys, real, *argv)
    assert (rc, out) == (5, "") and _scorings(real) == []
    assert f"hybrid, {venture}: 2 of 16 persona replies could not be used" in err and "more than 1 in 10" in err
    assert "--reask-unusable" in err and err.count("\n  ") == 1

    model.spoilt, model.asked = {}, []
    rc, out, err = _evaluate(capsys, real, *argv, "--reask-unusable")
    assert rc == 0 and _scorings(real) == ["opened", "scored"], err
    assert {q.role for q in model.asked if _room(venture) in q.prompt and q.role == "worker"} == {"worker"}
    assert sum(q.role == "worker" for q in model.asked) == 2
    assert _counts(_rows(out)[venture]) == (0, 16, True)


def test_when_they_fail_the_dev_split_the_message_names_the_flag_that_asks_again(tmp_path, capsys, model, real):
    """The same command again replays the same refusals and stops at the same place."""
    model.spoilt = {venture: (2, UNUSABLE["refused"]) for venture in bt.load_frozen(real).split["dev"]}
    argv = (*PANEL, "--split", "dev", "--predictors", "hybrid,base_rate", "--grounding", RUST, "--backend",
            f"record:{tmp_path / 'r.jsonl'}")
    rc, _, err = _evaluate(capsys, real, *argv)
    assert rc == 5 and "too few successful dev runs" in err and "2 of 16 persona replies could not be used" in err
    assert "--reask-unusable" in err
    model.spoilt = {}
    assert _evaluate(capsys, real, *argv)[0] == 5 and _evaluate(capsys, real, *argv, "--reask-unusable")[0] == 0


def test_a_failed_prediction_is_scored_as_one_and_its_counts_are_kept(capsys, model, real):
    venture = bt.load_frozen(real).split["validation"][0]
    model.spoilt = {venture: (9, UNUSABLE["not JSON"])}
    rc, out, err = _evaluate(capsys, real, *PANEL, "--split", "validation", "--predictors", "hybrid,base_rate",
                             "--grounding", RUST, "--backend", "claude-cli")
    assert rc == 0, err
    row, (m, page) = _rows(out)[venture], _results(out)
    assert _counts(row) == (9, 16, False) and row["score"] is None and row["probability"] is None and row["run_id"]
    assert m["cost"]["hybrid"]["failures"] == 1 and m["persona_replies"]["hybrid"]["failed"] == [venture]
    assert f"{venture} (9 of 16, so it is a failed prediction)" in page


def test_the_good_replies_to_the_controls_do_not_save_a_prediction(tmp_path, model, real):
    """The controls are on by default and ask far more than the score does: 2 bad replies of 10 are 2 of about 235 when
    theirs are counted in."""
    venture = bt.load_frozen(real).split["dev"][0]
    model.spoilt = {venture: (2, UNUSABLE["refused"])}
    cfg = bt.BacktestConfig(set_dir=real, out_dir=tmp_path / "o", split="dev", predictors=("hybrid", "base_rate"),
                            grounding_path=RUST, per_segment=10, scorer="hashing", selfcheck_worlds=0)
    m = bt.evaluate(cfg, g.ClaudeCLIBackend())
    rows = [json.loads(x) for x in (cfg.out_dir / "predictions.jsonl").read_text().splitlines()]
    row = next(r for r in rows if (r["predictor"], r["id"]) == ("hybrid", venture))
    assert _counts(row) == (2, 10, False) and row["score"] is None
    assert m["persona_replies"]["hybrid"]["failed"] == [venture]
    assert sum(q.role == "worker" and _room(venture) in q.prompt for q in model.asked) > 20


def test_only_the_replies_the_score_is_made_of_are_counted(tmp_path, model):
    """With the controls on a run asks its personas several times over. Good replies to those do not make up for bad
    ones in the score, nor the other way round."""
    idea = tmp_path / "idea.md"
    idea.write_text(bt.load_items(bt.ROOT / "fixtures/backtest/synthetic-v1" / bt.ITEMS_NAME)[0].brief)
    seen = []

    def backend(req):
        if req.role != "worker":
            return inner(req)
        seen.append(req)
        return UNUSABLE["not JSON"] if len(seen) <= 3 or len(seen) > 40 else inner(req)

    inner = sim.MockSim()
    cfg = run_mod.RunConfig(idea_path=idea, grounding_path=bt.DEFAULT_GROUNDING, out_dir=tmp_path / "o", per_segment=4,
                            scorer="hashing", max_workers=1)
    res = run_mod.run(cfg, g.Gateway(backend=backend, budget=g.Budget(usd=50)))
    base = [r for r in map(json.loads, (res.out_dir / "answers.jsonl").read_text().splitlines())
            if r["variant"] == "base"]
    assert res.persona_replies["base"] == (len({(r["persona"], r["offer"]) for r in base}), 3)
    assert sum(bad for _, bad in res.persona_replies.values()) > 3


# --- asking again ----------------------------------------------------------------------------------------------------

def test_an_unusable_persona_reply_is_asked_for_again_once_a_run_and_a_usable_one_never(tmp_path, capsys, model, real):
    rec, (a, b) = tmp_path / "r.jsonl", bt.load_frozen(real).split["dev"][:2]
    argv = (*PANEL, "--split", "dev", "--predictors", "hybrid,base_rate", "--grounding", RUST, "--backend",
            f"record:{rec}")

    def run(*more) -> tuple[int, int, bytes]:
        """Unusable replies, paid calls and predictions.jsonl of one run."""
        model.asked = []
        rc, out, err = _evaluate(capsys, real, *argv, *more)
        assert rc == 0, err
        d = _printed_path(out, "metrics:").parent
        return (json.loads((d / "metrics.json").read_text())["persona_replies"]["hybrid"]["unusable"],
                len(model.asked), (d / "predictions.jsonl").read_bytes())

    model.spoilt = {a: (1, UNUSABLE["refused"]), b: (1, UNUSABLE["not JSON"])}
    first = run()
    assert first[0] == 2 and run() == (2, 0, first[2])  # without the flag it is replayed as it is
    assert run("--reask-unusable") == (2, 2, first[2])  # still unusable: two new calls, not a loop
    model.spoilt = {}
    held = rec.read_text()
    bad, paid, results = run("--reask-unusable")
    assert (bad, paid) == (0, 2) and rec.read_text().startswith(held)
    assert run("--reask-unusable") == run() == (0, 0, results)


def test_asking_again_for_a_persona_reply_costs_money_and_the_cap_sees_it(tmp_path, capsys, model, real):
    a = bt.load_frozen(real).split["dev"][0]
    argv = (*PANEL, "--split", "dev", "--predictors", "hybrid,base_rate", "--grounding", RUST, "--backend",
            f"record:{tmp_path / 'r.jsonl'}")
    model.spoilt = {a: (1, UNUSABLE["empty"])}
    assert _evaluate(capsys, real, *argv)[0] == 0
    model.asked = []
    rc, _, err = _evaluate(capsys, real, *argv, "--reask-unusable", "--budget-usd-total", "0")
    assert rc == 3 and "backtest budget" in err and model.asked == []
    assert _evaluate(capsys, real, *argv, "--budget-usd-total", "0")[0] == 0  # a plain replay still costs nothing


@pytest.mark.parametrize("text, stop", [(r.text, r.stop) for r in UNUSABLE.values()] + [
    (GOOD, "end_turn"), (GOOD, ""), (f"```json\n{GOOD}\n```", "end_turn"), ("{}", "end_turn"),
    ('{"q_intent": "no comment, I refuse"}', "end_turn"), ('Sure! {"q_intent": ""} Bye.', "stop_sequence"),
    ('{"q_intent": "a", }', "end_turn"), ('{"q_intent": "\\ud83d"}', "end_turn")])
def test_what_is_asked_again_is_exactly_what_a_run_counts(tmp_path, text, stop):
    """By its shape alone: what a usable answer says is never a reason to ask again."""
    recording = g.RecordedBackend(tmp_path / "r.jsonl", fallback=lambda req: g.Reply(text, 100, 10, stop))
    idea = tmp_path / "idea.md"
    idea.write_text(bt.load_items(bt.ROOT / "fixtures/backtest/synthetic-v1" / bt.ITEMS_NAME)[0].brief)
    workers, inner = [], sim.MockSim()

    def backend(req):
        workers.append(req) if req.role == "worker" else None
        return recording(req) if req.role == "worker" else inner(req)

    cfg = run_mod.RunConfig(idea_path=idea, grounding_path=bt.DEFAULT_GROUNDING, out_dir=tmp_path / "o", per_segment=1,
                            scorer="hashing", controls=False)
    asked, bad = run_mod.run(cfg, g.Gateway(backend=backend, budget=g.Budget(usd=50))).persona_replies["base"]
    again = bt._Reask(recording)
    assert asked == len(workers) and bad in (0, asked)
    assert [not again.holds(q) for q in workers] == [bool(bad)] * asked
    assert [not again(q).replayed for q in workers] == [bool(bad)] * asked
    assert all(again.holds(q) and again(q).replayed for q in workers)  # once a run
