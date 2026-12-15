"""Integration of the finished slices: the pieces the owner uses for M4 (backtest) and M5 (dream review) working
together through `cli.main`, on the plain MockSim and real files, SQLite, loopback servers and the real egress guard.
Only the models are mocks (MockSim, ScriptedBackend-style stand-ins, and a loopback server whose answers come from
MockSim's worker)."""
import hashlib
import json
import re
from pathlib import Path

import pytest

from ideasim import backtest as bt, cli, gateway as g, sim

from test_cli import (BT_FIXTURE, IDEA, LOCAL_PIN, LocalModelServer, _bt_copy, _cli, _printed_path,  # noqa: F401
                      _real_set, assert_guarded, guard, models)

EVAL = ("--backend", "mock", "--per-segment", "2", "--no-controls", "--scorer", "hashing", "--seed", "3",
        "--selfcheck-worlds", "20", "--selfcheck-fpr-worlds", "200")


# --- I1: the plain MockSim answers the leakage probe, so `--backend mock` runs M4 end to end -------------------------

def test_mocksim_answers_the_leak_probe_without_claiming_to_know_any_outcome():
    item = bt.load_items(BT_FIXTURE / bt.ITEMS_NAME)[0]
    m = sim.MockSim()
    r = m(g.Request(role=bt.PROBE_ROLE, model="claude-opus-5-5", prompt=bt.probe_prompt(item),
                    system=bt.PROBE_SYSTEM))
    assert bt.parse_probe(r.text) == {"knows": False, "outcome": "unknown", "evidence": ""}
    assert r.input_tokens > 0 and r.output_tokens > 0


def test_backtest_probe_and_evaluate_run_end_to_end_on_the_plain_mock_backend(tmp_path, capsys, guard):
    """No `models` fixture: sim.MockSim exactly as `--backend mock` builds it."""
    sd = _real_set(tmp_path / "real-v1")
    rc, out, err = _cli(capsys, "backtest", "probe", sd, "--backend", "mock", "--out", tmp_path / "out")
    assert rc == 0, err
    assert "no model named an outcome correctly" in out
    rows = [json.loads(x) for x in _printed_path(out, "details:").read_text().splitlines()]
    assert len(rows) == 20 and not any(r["dropped"] for r in rows)
    assert all(a == {"knows": False, "outcome": "unknown", "evidence": ""}
               for r in rows for a in r["answers"].values())  # every answer parsed: none is None
    assert {m for r in rows for m in r["answers"]} == set(bt.default_probe_models())

    sd = _bt_copy(tmp_path / "bt")
    rc, out, err = _cli(capsys, "backtest", "evaluate", sd, *EVAL, "--out", tmp_path / "out")
    assert rc == 0, err
    assert out.startswith("M6 gate: CLOSED") and "synthetic" in out
    m = json.loads(_printed_path(out, "metrics:").with_name("metrics.json").read_text())
    assert m["split"] == "validation" and set(m["predictors"]) == set(bt.PREDICTORS)
    assert m["leakage"]["n_dropped"] == 0 and m["leakage"]["unparseable"] == 0
    assert m["leakage"]["n_probed"] == m["items"]["dev"] + m["items"]["scored"] > 0  # nothing dropped
    assert all(v["failures"] == 0 for v in m["predictors"].values())
    assert_guarded(guard, runs=2)


# --- I2: the once-only sealed scoring is not spent on a run whose gate cannot open ----------------------------------

from test_backtest import _flat_spy, _kinds, _real_cfg, _real_copy, real_frozen  # noqa: E402,F401

CLOSED_BY_CONSTRUCTION = [
    ({"selfcheck_worlds": 0}, "self-check"),
    ({"predictors": ("hybrid", "single_call")}, "base_rate"),
    ({"predictors": ("hybrid", "base_rate")}, "single_call"),
    ({"predictors": ("single_call", "base_rate", "random")}, "hybrid"),
    ({"selfcheck_worlds": 0, "force_reason": "a reason, but nothing was scored yet"}, "self-check"),
]


@pytest.mark.parametrize("change,needle", CLOSED_BY_CONSTRUCTION)
def test_a_first_sealed_scoring_whose_gate_is_closed_by_construction_is_refused_before_the_ledger_opens(
        real_frozen, tmp_path, change, needle):
    sd = _real_copy(real_frozen, tmp_path)
    spy = _flat_spy()
    with pytest.raises(bt.BacktestError, match=needle) as ei:
        bt.evaluate(_real_cfg(sd, tmp_path / "o", **change), spy)
    assert "closed by construction" in str(ei.value) and "not opened" in str(ei.value)
    assert spy.calls == [] and _kinds(sd) == [] and not (tmp_path / "o").exists()  # no spend, nothing burned


def test_once_the_sealed_test_is_spent_a_forced_rescore_is_not_refused_for_a_closed_gate(real_frozen, tmp_path):
    """A forced re-score cannot open the gate whatever its configuration, so there is nothing once-only to protect."""
    sd = _real_copy(real_frozen, tmp_path)
    first = bt.evaluate(_real_cfg(sd, tmp_path / "t1"), _flat_spy())
    assert first["m6_gate"] is True, first["gate"]["words"]
    forced = bt.evaluate(_real_cfg(sd, tmp_path / "t2", selfcheck_worlds=0, predictors=("hybrid", "base_rate"),
                                   force_reason="re-score with a smaller predictor set"), _flat_spy())
    assert forced["sealed"]["forced"] and forced["m6_gate"] is False
    assert _kinds(sd) == ["opened", "scored", "opened", "scored"]
    # The forced attempt records the head right after its own 'opened' line (ledger line 4), not the first attempt's.
    lines = (sd / bt.LEDGER_NAME).read_text().splitlines()
    head = hashlib.sha256(lines[3].encode()).hexdigest()
    assert json.loads(lines[3])["attempt"] == forced["sealed"]["attempt"] == 2
    assert forced["sealed"]["ledger_head"] == head == json.loads(lines[4])["prev"]
    assert head != first["sealed"]["ledger_head"] == hashlib.sha256(lines[1].encode()).hexdigest()
    assert json.loads((tmp_path / "t2" / "metrics.json").read_text())["sealed"]["ledger_head"] == head
    assert f"ledger head `{head[:16]}`" in (tmp_path / "t2" / "metrics.md").read_text()


def test_the_cli_refuses_a_sealed_scoring_with_the_selfcheck_off_before_any_model_call(tmp_path, capsys, guard,
                                                                                      models):
    sd = _real_set(tmp_path / "real-v1")
    bt.freeze(sd, seed=1, fractions=(0.4, 0.2, 0.4))
    rc, out, err = _cli(capsys, "backtest", "evaluate", sd, *EVAL[:-4], "--selfcheck-worlds", "0", "--split", "test",
                        "--predictors", "hybrid,single_call,base_rate", "--out", tmp_path / "out")
    assert rc == 5 and err.startswith("refused:") and "closed by construction" in err and out == ""
    assert models.calls == [] and _kinds(sd) == []
    assert not list((tmp_path / "out").rglob("real-v1-test*"))  # the output folder it took is given back, empty
    assert_guarded(guard)


@pytest.fixture(scope="module")
def sealed_open(real_frozen, tmp_path_factory):
    """One first scoring of a real set's sealed test that opens the gate, with the self-check's inputs recorded."""
    tmp = tmp_path_factory.mktemp("sealed")
    sd = _real_copy(real_frozen, tmp)
    seen: list = []
    real = bt.selfcheck

    def recording(*a, **kw):
        seen.append(kw.get("observed"))
        return real(*a, **kw)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(bt, "selfcheck", recording)
        m = bt.evaluate(_real_cfg(sd, tmp / "t1"), _flat_spy())
    assert m["m6_gate"] is True, m["gate"]["words"]
    return sd, tmp / "t1", m, seen


def test_metrics_record_the_ledger_head_that_the_scoring_chained_to(sealed_open):
    sd, out, m, _ = sealed_open
    lines = (sd / bt.LEDGER_NAME).read_text().splitlines()
    entries = [json.loads(x) for x in lines]
    assert [e["kind"] for e in entries] == ["genesis", "opened", "scored"]
    head = hashlib.sha256(lines[1].encode()).hexdigest()  # the ledger's head right after the attempt opened
    assert m["sealed"]["ledger_head"] == head == entries[2]["prev"]
    assert json.loads((out / "metrics.json").read_text())["sealed"]["ledger_head"] == head
    assert f"ledger head `{head[:16]}`" in (out / "metrics.md").read_text()
    assert entries[2]["metrics_sha256"] == hashlib.sha256((out / "metrics.json").read_bytes()).hexdigest()


def test_evaluate_gives_the_selfcheck_the_scored_splits_own_predictions(sealed_open):
    sd, out, m, seen = sealed_open
    rows = [json.loads(x) for x in (out / "predictions.jsonl").read_text().splitlines()]
    ids = [i for i in bt.load_frozen(sd).split["test"] if i not in m["items"]["dropped_leakage"]]
    want = {k: [next(r["probability"] for r in rows if (r["predictor"], r["split"], r["id"]) == (k, "test", i))
                for i in ids] for k in ("hybrid",) + bt.GATE_BASELINES}
    assert len(seen) == 1 and {k: [float(x) for x in v] for k, v in seen[0].items()} == want
    fo = m["selfcheck"]["gate"]["false_open"]
    assert set(fo) == {"continuous", "two_levels", "three_levels", "observed_base_rate", "observed_single_call"}

    def levels(v):
        f = bt.level_freqs(v)
        return "continuous" if f is None else len(f)

    for k in bt.GATE_BASELINES:
        assert fo[f"observed_{k}"]["baseline_levels"] == levels(want[k])
        assert fo[f"observed_{k}"]["hybrid_levels"] == levels(want["hybrid"])


def test_a_selfcheck_with_no_false_positive_worlds_is_refused_before_any_model_call(tmp_path):
    sd = _bt_copy(tmp_path)
    spy = _flat_spy()
    from test_backtest import _cfg
    with pytest.raises(bt.BacktestError, match="selfcheck_fpr_worlds"):
        bt.evaluate(_cfg(sd, tmp_path / "o", selfcheck_worlds=20, selfcheck_fpr_worlds=0), spy)
    assert spy.calls == []


# --- I5 item 1: a library caller cannot keep persona answers from a --local run in memory ---------------------------
# (tests/test_local_backend.py::test_a_local_run_refuses_a_memory_store_through_the_library_too, its strict xfail
# marker now deleted, is the test; run.py refuses before anything is written or sent.)


# --- I5 item 3: `run --local` keeps persona text from the cloud judges, through cli.main ------------------------------

def test_run_local_with_controls_and_judges_on_withholds_every_persona_answer_from_the_cloud(tmp_path, capsys, guard,
                                                                                           models):
    """With the judges on, the full-lens judge reads persona answers and both judges read report.md's quotes. This
    fails if cli.py builds the RoutedGateway without private_roles={"worker"}: workers still run locally, but
    nothing scrubs their answers from the cloud judges' prompts."""
    srv = LocalModelServer()
    try:
        rc, out, err = _cli(capsys, "run", IDEA, "--backend", "mock", "--out", tmp_path, "--per-segment", "2",
                            "--local", f"{LOCAL_PIN}@{srv.url}")
    finally:
        srv.stop()
    assert rc in (0, 4), err
    run_dir = _printed_path(out, "report:").parent
    rep = json.loads((run_dir / "report.json").read_text())
    assert rep["judge"]["status"] != "not run" and srv.chats
    cloud = models.requests()
    assert {"judge", "judge_b"} <= {r.role for r in cloud} and "worker" not in {r.role for r in cloud}
    answers = {json.loads(x)["text"] for x in (run_dir / "answers.jsonl").read_text().splitlines()}
    answers = {a for a in answers if a.strip()}
    assert answers
    leaks = [(r.role, a) for r in cloud for a in answers
             if a in r.prompt or a in r.system or json.dumps(a) in r.prompt]
    assert leaks == []
    full_lens = next(r for r in cloud if r.role == "judge")
    assert g.PersonaTaint.MARK in full_lens.prompt
    assert rep["privacy"]["private_roles"] == ["worker"] and rep["privacy"]["withheld_spans"].get("judge", 0) > 0
    md = (run_dir / "report.md").read_text()
    assert f"Local mode: worker calls ran on {LOCAL_PIN} on this machine" in md and "redacted" in md
    assert_guarded(guard)


# --- I5 item 4: the three taint layers no prompt builder reaches today, each pinned -------------------------------

from test_local_backend import PIN, Cloud, FakeOpenAI  # noqa: E402


def _one_private_call(reply: str, prompt: str, system: str, then: str) -> str:
    """One worker call to a real loopback server that answers `reply`, then one judge call with `then`; returns
    what the cloud backend received for the judge."""
    srv = FakeOpenAI(brain=lambda req: g.Reply(reply, 10, 5))
    cloud = Cloud()
    try:
        gw = g.RoutedGateway(backend=cloud, budget=g.Budget(usd=5.0), private_roles={"worker"},
                             routes={"worker": [g.LocalBackend(srv.url, PIN)]})
        gw.call("worker", prompt, system=system)
        gw.call("judge", then)
    finally:
        srv.stop()
    assert [r.role for r in cloud.requests] == ["judge"] and len(srv.chats()) == 1
    return cloud.requests[0].prompt


def test_a_line_of_a_persona_system_prompt_is_withheld_from_a_cloud_role():
    profile = 'PROFILE_JSON: {"id": "nurses-07", "traits": {"shift": "nights", "income": "under 25k"}}'
    sent = _one_private_call('{"q_intent": "ok"}', "Would you pay for it?",
                             "You are a real person.\n" + profile + "\n", f"Audit this.\n{profile}\nEnd.")
    assert profile not in sent and "nurses-07" not in sent and g.PersonaTaint.MARK in sent


def test_a_whole_worker_prompt_is_withheld_but_its_parts_are_the_clouds_own_text():
    offer = "A shared ledger for night-shift nurses, five dollars a month"
    prompt = f"Here is an offer.\n<offer>\n{offer}\n</offer>\n\nQuestions:\n1. [q_intent] Would you pay for it?"
    sent = _one_private_call('{"q_intent": "ok"}', prompt, "PROFILE_JSON: {}",
                             f"Pasted worker prompt:\n{prompt}\nThe offer alone: {offer}")
    assert prompt not in sent and g.PersonaTaint.MARK in sent
    assert f"The offer alone: {offer}" in sent  # the planner's offer is not persona text


def test_a_short_answer_quoted_as_json_without_ascii_escapes_is_withheld():
    value = 'Naïve "no"'  # under 16 characters, so only its quoted forms identify it
    assert json.dumps(value, ensure_ascii=False) not in {'"' + value + '"', json.dumps(value)}
    sent = _one_private_call(json.dumps({"q_intent": value}), "Would you pay for it?", "PROFILE_JSON: {}",
                             "answers:\n" + json.dumps({"persona": "p1", "text": value}, ensure_ascii=False))
    assert json.dumps(value, ensure_ascii=False) not in sent and "Naïve" not in sent
    assert json.dumps(g.PersonaTaint.MARK) in sent


# --- I5 item 5: an unexpected error never exits 1, which means "the answer is no" -------------------------------------

def test_an_unexpected_error_exits_with_its_own_code_not_the_closed_gate_code(tmp_path, capsys, guard, monkeypatch):
    def broken(*a, **kw):
        raise KeyError("leak_probe")

    sd = _bt_copy(tmp_path)
    monkeypatch.setattr(bt, "evaluate", broken)
    rc, out, err = _cli(capsys, "backtest", "evaluate", sd, *EVAL, "--out", tmp_path / "out")
    assert rc == cli.EXIT_UNEXPECTED and rc not in (0, 1, 2, 3, 4, 5)
    assert "Traceback" in err and "KeyError" in err and err.strip().splitlines()[-1].startswith("error:")
    monkeypatch.setattr(bt, "selfcheck", broken)
    rc, _, err = _cli(capsys, "backtest", "selfcheck", "--worlds", "1")
    assert rc == cli.EXIT_UNEXPECTED
    from ideasim import run as run_mod
    monkeypatch.setattr(run_mod, "run", broken)
    rc, _, err = _cli(capsys, "run", IDEA, "--backend", "mock", "--out", tmp_path / "r")
    assert rc == cli.EXIT_UNEXPECTED and "error:" in err
    assert_guarded(guard, runs=3)


# --- harness-audit wiring: effort per role from the command line (for the M1 effort sweep) -------------------------

def test_effort_can_be_set_per_role_from_the_command_line_for_runs_and_backtests(tmp_path, capsys, guard, models):
    def efforts() -> dict[str, set]:
        out: dict[str, set] = {}
        for r in models.requests():
            out.setdefault(r.role, set()).add(r.effort)
        return out

    rc, _, err = _cli(capsys, "run", IDEA, "--backend", "mock", "--out", tmp_path / "r", "--per-segment", "2",
                      "--no-controls", "--effort", "worker=low", "--effort", "planner=high")
    assert rc == 0, err
    e = efforts()
    assert e["worker"] == {"low"} and e["planner"] == {"high"}
    assert e["writer"] == {g.MODEL_EFFORT[g.PINNED["writer"]]}  # roles not named keep their model's default
    models.calls.clear()
    sd = _bt_copy(tmp_path / "bt")
    rc, out, err = _cli(capsys, "backtest", "evaluate", sd, *EVAL, "--predictors", "hybrid,single_call,base_rate",
                        "--effort", "worker=low", "--effort", "baseline=high", "--out", tmp_path / "out")
    assert rc == 0, err
    e = efforts()
    assert e["worker"] == {"low"} and e["baseline"] == {"high"}
    assert e["planner"] == {g.MODEL_EFFORT[g.PINNED["planner"]]}
    m = json.loads(_printed_path(out, "metrics:").with_name("metrics.json").read_text())
    assert m["efforts"] == {"baseline": "high", "worker": "low"}
    for bad in ("worker=extreme", "nobody=low", "worker"):
        with pytest.raises(SystemExit):
            cli.main(["run", str(IDEA), "--backend", "mock", "--out", str(tmp_path / "x"), "--effort", bad])
    assert_guarded(guard, runs=2)
