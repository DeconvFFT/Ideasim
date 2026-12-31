"""What has to hold before the one sealed, paid backtest on real ventures: each test here is a fault an independent
review found, which would have wasted that run or misled the owner about it.

Everything runs for real except the model: the scripted stand-in, wrapped where a test needs a failure."""
import json
import threading
from pathlib import Path

import pytest

from ideasim import backtest as bt, cli, disk, gateway as g, sim, stats
from test_cli import _bt_copy, _cli, _printed_path, _real_set
from test_crates_backtest_build import build, full

FROZEN = {bt.SPLIT_NAME, bt.MANIFEST_NAME, bt.LEDGER_NAME}
# Small enough to run in a second: one persona per segment, the lexical scorer, no controls and no self-check.
QUICK = ("--per-segment", "1", "--no-controls", "--scorer", "hashing", "--selfcheck-worlds", "0")


def _results(out: str) -> tuple[dict, str]:
    """metrics.json and metrics.md of the run whose printed text is `out`."""
    page = _printed_path(out, "metrics:")
    return json.loads(page.with_name("metrics.json").read_text()), page.read_text()


# ---------------------------------------------------------------- freezing a real set needs the split spelled out

def test_freezing_a_real_set_without_fractions_is_refused_and_leaves_it_unfrozen(tmp_path, capsys):
    """A freeze cannot be undone, and the default split put 21 and 21 items in a sealed test whose proposed size was
    42 and 42."""
    sd = _real_set(tmp_path / "real-v1")
    rc, out, err = _cli(capsys, "backtest", "freeze", sd, "--seed", "1")
    assert (rc, out) == (5, "") and "--fractions" in err and "nothing was frozen" in err
    assert not FROZEN & {p.name for p in sd.iterdir()}
    rc, out, err = _cli(capsys, "backtest", "freeze", sd, "--seed", "1", "--fractions", "0.2,0.2,0.6")
    assert rc == 0, err
    assert bt.load_frozen(sd).split["fractions"] == [0.2, 0.2, 0.6]


def test_a_synthetic_set_still_freezes_with_the_default_split(tmp_path, capsys):
    sd = _bt_copy(tmp_path)
    for name in FROZEN:
        (sd / name).unlink()
    rc, _, err = _cli(capsys, "backtest", "freeze", sd, "--seed", "1")
    assert rc == 0, err
    assert bt.load_frozen(sd).split["fractions"] == list(bt.DEFAULT_FRACTIONS)


def test_the_build_prints_a_freeze_command_that_leaves_the_split_to_the_owner(tmp_path, capsys):
    """The command in final.json is the one the owner copies. It names --fractions with nothing chosen, so it is
    refused until the owner has filled it in."""
    b, _, fin, _ = full(tmp_path)
    command = fin["freeze"]
    assert command == f"ideasim backtest freeze {b.out / 'set'} --seed 7 --fractions DEV,VALIDATION,TEST"
    assert "--fractions DEV,VALIDATION,TEST" in build.__doc__
    with pytest.raises(SystemExit) as stop:
        cli.main(command.split()[1:])
    assert stop.value.code == 2 and "--fractions" in capsys.readouterr().err


# ---------------------------------------------------------------- the results say who answered

@pytest.mark.parametrize("backend, name, says", [
    ("mock", "mock", "Backend: mock. A scripted stand-in answered, not a model"),
    ("claude-cli", "claude-cli", "Backend: claude-cli."),
    ("record:{tmp}/r.jsonl", "claude-cli+recording", "Backend: claude-cli+recording."),
])
def test_the_results_name_the_backend_next_to_the_panel(tmp_path, capsys, monkeypatch, backend, name, says):
    """A free rehearsal on the mock and a paid run used to leave the same results behind."""
    monkeypatch.setattr(g, "ClaudeCLIBackend", sim.MockSim)
    rc, out, err = _cli(capsys, "backtest", "evaluate", _bt_copy(tmp_path), *QUICK, "--split", "dev", "--predictors",
                        "hybrid,base_rate", "--backend", backend.format(tmp=tmp_path), "--spend-ok", "--out",
                        tmp_path / "out")
    assert rc == 0, err
    m, page = _results(out)
    assert m["backend"] == name
    lines = page.splitlines()
    k = next(i for i, x in enumerate(lines) if x.startswith("Panel: "))
    assert lines[k + 1] == "" and lines[k + 2].startswith(says)


# ---------------------------------------------------------------- who may answer, and which panel is asked

DEMO = Path(bt.DEFAULT_GROUNDING)
RUST = DEMO.with_name("rust_developer_population.csv")
GATE = ("--predictors", "hybrid,single_call,base_rate", "--selfcheck-worlds", "20", "--selfcheck-fpr-worlds", "1000")


class Claude:
    """What the paid backend was asked. `bad` spoils one venture's calls of one role: (role, venture id, what comes
    back), an exception to raise or the text of a reply; `only` keeps that to the calls of one model."""

    def __init__(self):
        self.asked: list[g.Request] = []
        self.bad: tuple[str, str, Exception | str] | None = None
        self.only: str | None = None

    def spoilt(self, req: g.Request) -> bool:
        return (self.bad is not None and req.role == self.bad[0] and _room(self.bad[1]) in req.prompt
                and self.only in (None, req.model))


@pytest.fixture
def claude(monkeypatch) -> Claude:
    """The scripted stand-in, answering in the paid backend's place."""
    box = Claude()

    class StandIn(sim.MockSim):
        def __call__(self, req):
            box.asked.append(req)
            if not box.spoilt(req):
                return super().__call__(req)
            if isinstance(box.bad[2], Exception):
                raise box.bad[2]
            return g.Reply(box.bad[2], 100, 10)

    monkeypatch.setattr(g, "ClaudeCLIBackend", StandIn)
    return box


@pytest.fixture
def real(tmp_path) -> Path:
    """A frozen set of real-looking ventures: 8 dev items, 4 validation items, 8 in the sealed test. Each offer names a
    room of its own, so every prompt says which venture it is about."""
    sd = _real_set(tmp_path / "real-v1")
    rows = [json.loads(x) for x in (sd / bt.ITEMS_NAME).read_text().splitlines()]
    for r in rows:
        r["brief"] = r["brief"].replace("\nA tool: ", f"\nA tool for {_room(r['id'])} ")
    (sd / bt.ITEMS_NAME).write_text(bt.dump_items([bt.parse_item(r) for r in rows]))
    bt.freeze(sd, seed=1, fractions=(0.4, 0.2, 0.4))
    return sd


def _room(venture: str) -> str:
    return f"room {int(venture[2:])}:"


def _scorings(sd: Path) -> list:
    return [e["kind"] for e in bt.Ledger(sd / bt.LEDGER_NAME).entries()]


def _evaluate(capsys, sd: Path, *argv) -> tuple[int, str, str]:
    return _cli(capsys, "backtest", "evaluate", sd, *QUICK, "--spend-ok", "--out", sd.parent / "out", *argv)


def _bare_copy(tmp_path: Path, sidecar: str | None) -> Path:
    """The made-up table under another name, with this text as its sidecar, or none."""
    panel = tmp_path / "panel.csv"
    panel.write_bytes(DEMO.read_bytes())
    if sidecar is not None:
        panel.with_suffix(".meta.json").write_text(sidecar)
    return panel


def test_the_mock_never_scores_a_real_sets_sealed_test(capsys, real):
    """The sealed test is scored once. The rehearsal command with --split test used it up for nothing, and could print
    an open gate."""
    rc, out, err = _evaluate(capsys, real, *GATE, "--split", "test", "--backend", "mock", "--grounding", RUST)
    assert (rc, out) == (5, "") and "the mock" in err and "--split dev" in err
    assert _scorings(real) == [] and not (real.parent / "out").exists()


def test_a_script_that_does_not_name_its_backend_cannot_score_a_real_sets_sealed_test(tmp_path, claude, real):
    with pytest.raises(bt.BacktestError, match="backend_name"):
        bt.evaluate(bt.BacktestConfig(set_dir=real, out_dir=tmp_path / "o", split="test", grounding_path=RUST,
                                      scorer="hashing", per_segment=1, controls=False, selfcheck_worlds=20),
                    g.ClaudeCLIBackend())
    assert claude.asked == [] and _scorings(real) == [] and not (tmp_path / "o").exists()


@pytest.mark.parametrize("panel", ["made up", "unlabelled"])
def test_a_replay_on_the_sealed_test_refuses_a_made_up_or_unlabelled_panel(tmp_path, capsys, real, panel):
    """A replay costs nothing, but the one scoring is spent all the same."""
    (rec := tmp_path / "r.jsonl").write_text("")
    path = DEMO if panel == "made up" else _bare_copy(tmp_path, None)
    rc, _, err = _evaluate(capsys, real, *GATE, "--split", "test", "--backend", f"recorded:{rec}", "--grounding", path)
    assert rc == 5 and "--grounding" in err and "sealed test" in err
    assert _scorings(real) == [] and not (real.parent / "out").exists()


@pytest.mark.parametrize("sidecar", [None, "{}", '{"fidelity": " "}', '{"fidelity": null, "source": "a survey"}'])
def test_a_paid_run_on_real_ventures_refuses_a_panel_that_does_not_say_what_it_is(tmp_path, capsys, claude, real,
                                                                                  sidecar):
    """Copy the made-up table without its sidecar and nothing says it is made up any more: 224 paid calls went out."""
    rc, _, err = _evaluate(capsys, real, "--split", "dev", "--predictors", "hybrid,base_rate", "--backend",
                           "claude-cli", "--grounding", _bare_copy(tmp_path, sidecar))
    assert (rc, claude.asked) == (5, []) and "panel.meta.json" in err and "--grounding" in err
    assert not (real.parent / "out").exists()


def test_a_script_gets_the_same_panel_refusal_as_the_command(tmp_path, claude, real):
    """evaluate's own default panel is the made-up one, and a script that calls it never passed the command's check."""
    with pytest.raises(bt.BacktestError, match="made-up"):
        bt.evaluate(bt.BacktestConfig(set_dir=real, out_dir=tmp_path / "o", split="dev", scorer="hashing",
                                      per_segment=1, controls=False, selfcheck_worlds=0), g.ClaudeCLIBackend())
    assert claude.asked == [] and not (tmp_path / "o").exists()


def test_a_run_that_asks_no_panel_neither_checks_nor_names_one(tmp_path, capsys, claude, real):
    rc, out, err = _evaluate(capsys, real, "--split", "dev", "--predictors", "single_call,base_rate", "--backend",
                             "claude-cli", "--grounding", tmp_path / "no-such-table.csv")
    assert rc == 0 and claude.asked, err
    m, page = _results(out)
    assert m["panel"] is None and "\nPanel: none asked" in page


def test_every_item_is_asked_on_the_panel_the_results_name(tmp_path, capsys, monkeypatch, real):
    """The file changes under a run that is hours long. The results named the first table; 27 of 28 items were asked on
    the second."""
    panel = tmp_path / "panel.csv"

    def put(source: Path) -> None:
        for suffix in (".csv", ".meta.json"):
            panel.with_suffix(suffix).write_bytes(source.with_suffix(suffix).read_bytes())

    class Swaps(sim.MockSim):
        def __call__(self, req):
            if req.role == "planner":
                put(DEMO)
            return super().__call__(req)

    monkeypatch.setattr(g, "ClaudeCLIBackend", Swaps)
    put(RUST)
    rc, out, err = _evaluate(capsys, real, "--split", "dev", "--predictors", "hybrid,base_rate", "--backend",
                             "claude-cli", "--grounding", panel)
    assert rc == 0, err
    named = _results(out)[0]["panel"]["source"]
    reports = list((real.parent / "out").rglob("report.json"))
    assert len(reports) == 8 and "State of Rust" in named
    assert {json.loads(p.read_text())["grounding"]["source"] for p in reports} == {named}


def test_a_panel_that_changes_between_the_check_and_the_first_call_is_refused(tmp_path, claude, real, monkeypatch):
    panel, checks = tmp_path / "panel.csv", bt.preflight
    for suffix in (".csv", ".meta.json"):
        panel.with_suffix(suffix).write_bytes(RUST.with_suffix(suffix).read_bytes())

    def then_swapped(*args):
        found = checks(*args)
        panel.write_bytes(DEMO.read_bytes())
        return found

    monkeypatch.setattr(bt, "preflight", then_swapped)
    with pytest.raises(bt.BacktestError, match="changed while the backtest was starting"):
        bt.evaluate(bt.BacktestConfig(set_dir=real, out_dir=tmp_path / "o", split="dev", grounding_path=panel,
                                      selfcheck_worlds=0), g.ClaudeCLIBackend())
    assert claude.asked == []


@pytest.mark.parametrize("table, sidecar", [("name,region\nAna,EU\n", None), ("id,region\np1,EU\n", "not json"),
                                            ("id,region\np1,EU\n", '["a list"]')])
def test_a_panel_that_cannot_be_read_is_refused_by_name(tmp_path, capsys, claude, real, table, sidecar):
    panel = _bare_copy(tmp_path, sidecar)
    panel.write_text(table)
    rc, _, err = _evaluate(capsys, real, "--split", "dev", "--predictors", "hybrid,base_rate", "--backend",
                           "claude-cli", "--grounding", panel)
    assert (rc, claude.asked) == (5, []) and f"cannot read the panel {panel}" in err and "Traceback" not in err


# ---------------------------------------------------------------- one failed call must not spend the one scoring

SPOILT = {
    "a worker call that fails": ("worker", g.GatewayError("claude CLI error: overloaded"), "overloaded"),
    "a reply that holds no plan": ("planner", "I would rather not plan this.", "PlanError"),
    "a plan of the wrong shape": ("planner", '{"segments": ["Rust developers"], "questions": []}', "PlanError"),
    "segments that are only names": ("planner", json.dumps({"segments": ["Rust developers"], "questions": [
        {"id": "q1", "kind": "intent", "text": "Would you use it?"},
        {"id": "q2", "kind": "objection", "text": "What stops you?"}]}), "AttributeError"),
    "a single call with no number": ("baseline", "It could go either way.", "no probability"),
}


@pytest.mark.parametrize("fault", SPOILT)
def test_one_failed_prediction_stops_before_the_sealed_test_opens_and_a_rerun_pays_only_for_it(tmp_path, capsys,
                                                                                               claude, real, fault):
    """It used to be scored with the dev base rate in its place, which closes the gate, and the one scoring was gone:
    a plain rerun is refused and a forced one cannot open the gate."""
    role, reply, reason = SPOILT[fault]
    venture = bt.load_frozen(real).split["test"][0]
    claude.bad = (role, venture, reply)
    argv = (*GATE, "--split", "test", "--backend", f"record:{tmp_path / 'r.jsonl'}", "--grounding", RUST)
    rc, out, err = _evaluate(capsys, real, *argv)
    assert (rc, out) == (5, "") and _scorings(real) == [], err
    predictor = "single_call" if role == "baseline" else "hybrid"
    assert f"{predictor}, {venture}: " in err and reason in err and err.count("\n  ") == 1  # the one that failed
    assert "sealed test was not opened" in err and "--reask-unusable" in err and "pays only for what failed" in err

    answered = {q.key() for q in claude.asked if not claude.spoilt(q)}
    claude.bad, claude.asked = None, []
    rc, out, err = _evaluate(capsys, real, *argv, "--reask-unusable")
    assert rc == 0 and _scorings(real) == ["opened", "scored"], err
    assert all(v["failures"] == 0 for v in _results(out)[0]["predictors"].values())
    assert claude.asked and not answered & {q.key() for q in claude.asked}  # nothing already answered is paid for again


def test_a_failed_dev_prediction_of_the_hybrid_stops_the_sealed_run_too(tmp_path, capsys, claude, real):
    """The dev runs calibrate the hybrid's scores, and one that failed can be had for the price of itself."""
    venture = bt.load_frozen(real).split["dev"][0]
    claude.bad = ("worker", venture, g.GatewayError("claude CLI error: overloaded"))
    rc, _, err = _evaluate(capsys, real, *GATE, "--split", "test", "--backend", f"record:{tmp_path / 'r.jsonl'}",
                           "--grounding", RUST)
    assert rc == 5 and f"hybrid, {venture}: " in err and _scorings(real) == []


@pytest.mark.parametrize("backend, says", [("claude-cli", "kept no recording"), ("recorded:", "asks no model")])
def test_a_stopped_sealed_run_without_a_recording_to_add_to_says_what_a_rerun_costs(tmp_path, capsys, claude, real,
                                                                                    backend, says):
    claude.bad = ("baseline", bt.load_frozen(real).split["test"][0], "It could go either way.")
    argv = (*GATE, "--split", "test", "--grounding", RUST, "--backend")
    if backend == "recorded:":
        _evaluate(capsys, real, *argv, f"record:{tmp_path / 'r.jsonl'}")
        backend += str(tmp_path / "r.jsonl")
    rc, _, err = _evaluate(capsys, real, *argv, backend)
    assert rc == 5 and says in err and "record:" in err and _scorings(real) == []


def test_only_an_unusable_reply_is_asked_again_once_a_run_and_replays_stay_the_same(tmp_path, capsys, claude, real):
    """A planner reply that is no plan is in the recording like any other, so every rerun met it again."""
    rec, venture = tmp_path / "r.jsonl", bt.load_frozen(real).split["dev"][0]
    argv = ("--split", "dev", "--predictors", "hybrid,base_rate", "--grounding", RUST, "--backend")

    def run(*more) -> tuple[int, int, list[bytes]]:
        """Failed predictions, paid calls and the results' bytes of one run."""
        before = len(claude.asked)
        rc, out, err = _evaluate(capsys, real, *argv, *more)
        assert rc == 0, err
        d = _printed_path(out, "metrics:").parent
        results = [(d / f).read_bytes() for f in ("predictions.jsonl", "metrics.json", "metrics.md")]
        return json.loads(results[1])["cost"]["hybrid"]["failures"], len(claude.asked) - before, results

    claude.bad = ("planner", venture, "I would rather not plan this.")
    first = run(f"record:{rec}")
    assert first[0] == 1
    assert run(f"record:{rec}") == run(f"recorded:{rec}") == (1, 0, first[2])  # replayed, not asked again
    assert run(f"record:{rec}", "--reask-unusable")[:2] == (1, 1)  # still no plan: one new call, not a loop
    claude.bad = None
    held = rec.read_text()
    failed, paid, results = run(f"record:{rec}", "--reask-unusable")
    assert failed == 0 and paid == len(rec.read_text().splitlines()) - len(held.splitlines())
    assert rec.read_text().startswith(held)  # the unusable replies stay on record
    assert run(f"recorded:{rec}") == run(f"record:{rec}", "--reask-unusable") == (0, 0, results)


def test_a_call_that_fails_again_is_all_a_rerun_asks_and_the_good_plan_before_it_is_kept(tmp_path, capsys, claude,
                                                                                         real):
    """The planner's reply was replayed just before the worker call failed, and it was not the one to ask again."""
    rec, venture = tmp_path / "r.jsonl", bt.load_frozen(real).split["dev"][0]
    claude.bad = ("worker", venture, g.GatewayError("claude CLI error: overloaded"))
    argv = ("--split", "dev", "--predictors", "hybrid,base_rate", "--grounding", RUST, "--backend", f"record:{rec}")
    assert _evaluate(capsys, real, *argv)[0] == 0
    held, claude.asked = rec.read_text(), []
    assert _evaluate(capsys, real, *argv, "--reask-unusable")[0] == 0
    assert {q.role for q in claude.asked} == {"worker"} and all(map(claude.spoilt, claude.asked))
    assert rec.read_text() == held


def test_a_persona_s_replayed_answer_is_never_the_one_to_ask_again(tmp_path):
    """Workers run at once, so one's answer can be replayed after another's call failed. It is not what failed the
    item."""
    recording = g.RecordedBackend(tmp_path / "r.jsonl", fallback=lambda req: g.Reply('{"q": "as asked"}', 100, 10))
    ask = {role: g.Request(role, g.PINNED[role], f"a {role} is asked") for role in g.PINNED}
    for req in ask.values():
        recording(req)
    again = {role: bt._Reask(recording) for role in ask}
    for role, backend in again.items():
        assert backend(ask[role]).replayed
    assert {role for role, backend in again.items() if backend.reject()} == {"planner", "baseline"}


def test_a_failed_all_opus_prediction_does_not_stop_the_sealed_run(tmp_path, capsys, claude, real):
    """The gate does not compare it. It is scored with the dev base rate and counted as a failure."""
    claude.bad = ("worker", bt.load_frozen(real).split["test"][0], g.GatewayError("claude CLI error: overloaded"))
    claude.only = g.PINNED["planner"]
    rc, out, err = _evaluate(capsys, real, *GATE, "--predictors", "hybrid,all_opus,single_call,base_rate", "--split",
                             "test", "--backend", f"record:{tmp_path / 'r.jsonl'}", "--grounding", RUST)
    assert rc == 0 and _scorings(real) == ["opened", "scored"], err
    assert {k: v["failures"] for k, v in _results(out)[0]["predictors"].items() if v["failures"]} == {"all_opus": 1}


@pytest.mark.parametrize("backend", ["mock", "claude-cli", "recorded:"])
def test_asking_again_needs_a_recording_that_can_ask(tmp_path, capsys, claude, real, backend):
    if backend == "recorded:":
        (rec := tmp_path / "r.jsonl").write_text("")
        backend += str(rec)
    rc, _, err = _evaluate(capsys, real, "--split", "dev", "--backend", backend, "--grounding", RUST,
                           "--reask-unusable")
    assert (rc, claude.asked) == (5, []) and "record:<file>" in err and not (real.parent / "out").exists()


def test_an_error_that_is_not_the_plans_fault_still_stops_the_run(tmp_path, claude, real, monkeypatch):
    """A plan of the wrong shape is a failed item. The same error anywhere else is a fault in the harness."""
    def broken(rc, gw):
        raise TypeError("a bug")

    monkeypatch.setattr(bt.run_mod, "run", broken)
    with pytest.raises(TypeError, match="a bug"):
        bt.evaluate(bt.BacktestConfig(set_dir=real, out_dir=tmp_path / "o", split="dev", grounding_path=RUST,
                                      scorer="hashing", selfcheck_worlds=0), g.ClaudeCLIBackend())


@pytest.mark.parametrize("fault, says", [("no room", "the disk has no room for the recording"),
                                         ("lost", "could not be saved")])
@pytest.mark.parametrize("role, after", [("planner", 7), ("worker", 8), ("baseline", 1), (bt.PROBE_ROLE, 5)])
def test_a_recording_that_cannot_be_written_ends_the_backtest_at_once(tmp_path, capsys, claude, real, fault, says,
                                                                      role, after):
    """It went on to every other item, and in the end said that too few dev runs had come through."""
    rec, append = tmp_path / "r.jsonl", disk.append

    def full() -> bool:
        return sum(q.role == role for q in claude.asked) >= after

    def fails(fd, data):
        if fault == "lost" and full():
            raise OSError(28, "No space left on device")
        append(fd, data)

    argv = (*GATE, "--split", "test", "--grounding", RUST, "--backend", f"record:{rec}")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(disk, "append", fails)
        mp.setattr(disk, "has_room", lambda folder: not (fault == "no room" and full()))
        rc, out, err = _evaluate(capsys, real, *argv)
    assert rc == 5 and err.startswith("stopped: ") and says in err and str(rec) in err, err
    assert out == "" and _scorings(real) == []
    in_flight = 7 if role == "worker" else 0  # run.RunConfig.max_workers at once: the others' calls were out already
    assert sum(q.role == role for q in claude.asked) <= after + in_flight
    saved, claude.asked = {json.loads(x)["key"] for x in rec.read_text().splitlines()}, []
    rc, out, err = _evaluate(capsys, real, *argv)
    assert rc == 0 and claude.asked and not saved & {q.key() for q in claude.asked}, err


def test_when_too_few_dev_runs_come_through_the_message_says_what_stopped_them(capsys, claude, real):
    claude.bad, claude.spoilt = ("planner", "", "I would rather not plan this."), lambda req: req.role == "planner"
    rc, _, err = _evaluate(capsys, real, "--split", "dev", "--predictors", "hybrid,base_rate", "--grounding", RUST,
                           "--backend", "claude-cli")
    assert rc == 5 and "too few successful dev runs" in err and "reply is not JSON" in err
    assert err.count("\n") <= 5


# ---------------------------------------------------------------- the dollar cap counts money, not replays

def test_a_recorded_run_replays_under_any_cap_and_still_says_what_an_item_costs_to_ask(tmp_path, capsys, claude, real):
    """Every validation or test command replays the dev split and the leak probe first. A $15 cap on about $14 of new
    calls stopped the run, because the replayed ones were counted at their old price."""
    argv = ("--split", "dev", "--predictors", "hybrid,single_call,base_rate", "--grounding", RUST, "--backend")
    rc, out, err = _evaluate(capsys, real, *argv, f"record:{tmp_path / 'r.jsonl'}")
    assert rc == 0, err
    asked, (m, _) = len(claude.asked), _results(out)
    price = m["cost"]["hybrid"]["usd_total"]
    cap = price / m["cost"]["hybrid"]["runs"] / 100  # a hundredth of what one item costs to ask
    rc, out, err = _evaluate(capsys, real, *argv, f"record:{tmp_path / 'r.jsonl'}", "--budget-usd-total", cap)
    assert rc == 0 and len(claude.asked) == asked, err
    assert _results(out)[0]["cost"] == m["cost"] and price > 0


def test_the_cap_still_stops_new_calls_after_any_number_of_replays():
    held = [True] * 5 + [False] * 5

    def reply(req):  # 5M cached input tokens: $1.00 on the planner's model
        return g.Reply("x", 5_000_000, 0, cache_read_tokens=5_000_000, replayed=held.pop(0))

    spend = bt._Spend(1.5)
    gw = spend.gateway(reply, 100.0, None)
    for _ in range(6):
        gw.call("planner", "p", system="s")
    assert spend.spent() == pytest.approx(1.0) and gw.total_usd() == pytest.approx(6.0)
    with pytest.raises(g.BudgetExceeded, match="backtest budget"):
        gw.call("planner", "p", system="s")
    assert len(held) == 4  # the seventh call was never made


def test_replays_go_through_when_the_cap_has_no_room_for_a_new_call(tmp_path, capsys, claude, real):
    """A rerun that had paid for the one failed call, and had only saved replies left, stopped as over its budget."""
    argv = ("--split", "dev", "--predictors", "hybrid,single_call,base_rate", "--grounding", RUST, "--backend",
            f"record:{tmp_path / 'r.jsonl'}")
    claude.bad = ("planner", bt.load_frozen(real).split["dev"][0], "I would rather not plan this.")
    assert _evaluate(capsys, real, *argv)[0] == 0
    claude.bad, claude.asked = None, []
    rc, out, err = _evaluate(capsys, real, *argv, "--reask-unusable")
    assert rc == 0, err
    new = claude.asked
    paid = sum(json.loads(x)["usd"] for x in (_printed_path(out, "metrics:").parent / "cost" / "hybrid.jsonl")
               .read_text().splitlines() if "replayed" not in json.loads(x))
    (tmp_path / "r.jsonl").write_text("".join((tmp_path / "r.jsonl").read_text().splitlines(True)[:-len(new)]))
    rc, _, err = _evaluate(capsys, real, *argv, "--reask-unusable", "--budget-usd-total", paid * 1.001)
    assert rc == 0, err


OVERLOADED = g.CallFailed("claude CLI error: overloaded", "error", g.billing_classes(g.Reply("", 100_000, 0)))  # $0.40


def test_failed_calls_count_against_the_backtest_s_cap():
    def fails(req):
        raise OVERLOADED

    spend = bt._Spend(1.0)
    for _ in range(2):  # a gateway per item, as evaluate opens them
        with pytest.raises(g.CallFailed):
            spend.gateway(fails, 100.0, None).call("planner", "p", system="s")
    assert spend.spent() == pytest.approx(0.80)
    with pytest.raises(g.BudgetExceeded, match=r"backtest budget \$1\.00"):  # a third would make $1.20
        spend.gateway(fails, 100.0, None).call("planner", "p", system="s")


def test_an_outage_stops_the_backtest_after_three_calls_and_not_one_item_at_a_time(tmp_path, capsys, claude, real,
                                                                                   monkeypatch):
    inner = g.ClaudeCLIBackend

    class Down(inner):
        def __call__(self, req):
            reply = super().__call__(req)
            if req.role == "baseline":
                raise OVERLOADED
            return reply

    monkeypatch.setattr(g, "ClaudeCLIBackend", Down)
    rc, _, err = _evaluate(capsys, real, "--split", "dev", "--predictors", "single_call,base_rate", "--backend",
                           "claude-cli")
    assert rc == 3 and "3 baseline calls in a row failed" in err
    assert sum(q.role == "baseline" for q in claude.asked) == 3


def test_an_outage_in_the_last_item_keeps_the_sealed_test_closed(tmp_path, claude, real, monkeypatch):
    """The gate does not compare all_opus, so its failed item alone would let the scoring go on. The single calls come
    after it, and they are refused."""
    last, under_way, enough = bt.load_frozen(real).split["test"][-1], [], threading.Event()
    inner = g.ClaudeCLIBackend

    class Down(inner):
        def __call__(self, req):
            if req.role == "worker" and req.model == g.PINNED["planner"] and _room(last) in req.prompt:
                under_way.append(req)  # three of them, before the first one's failure ends the item
                if len(under_way) >= g.MAX_FAILURES:
                    enough.set()
                assert enough.wait(30)
                raise OVERLOADED
            return super().__call__(req)

    monkeypatch.setattr(g, "ClaudeCLIBackend", Down)
    cfg = bt.BacktestConfig(set_dir=real, out_dir=tmp_path / "o", split="test", grounding_path=RUST, per_segment=4,
                            controls=False, scorer="hashing", backend_name="claude-cli", selfcheck_worlds=20,
                            selfcheck_fpr_worlds=1000)
    with pytest.raises(g.BudgetExceeded, match="calls in a row failed"):
        bt.evaluate(cfg, g.ClaudeCLIBackend())
    assert _scorings(real) == []


def test_the_probe_replays_under_any_cap_too(tmp_path, capsys, claude, real):
    argv = ("backtest", "probe", real, "--backend", f"record:{tmp_path / 'r.jsonl'}", "--spend-ok", "--out",
            tmp_path / "out")
    assert _cli(capsys, *argv)[0] == 0
    asked = len(claude.asked)
    rc, _, err = _cli(capsys, *argv, "--budget-usd", "0.000001")
    assert rc == 0 and len(claude.asked) == asked, err


# ---------------------------------------------------------------- calibration cannot turn the swarm's order round

def _ranked(tmp_path: Path, dev_agrees: bool) -> Path:
    """A frozen real-looking set on which the swarm ranks the validation split perfectly. On dev it ranks as well, or
    exactly the wrong way: the good and the bad offers have changed places there."""
    sd = _real_set(tmp_path / "real-v1")
    rows = [json.loads(x) for x in (sd / bt.ITEMS_NAME).read_text().splitlines()]
    fractions = (0.4, 0.4, 0.2)
    dev = bt.split_ids([bt.parse_item(r) for r in rows], 1, fractions)["dev"]
    briefs = {r["outcome"]: r["brief"].split("## Arm: main")[1] for r in rows}
    for r in rows:
        if r["id"] in dev and not dev_agrees:
            r["brief"] = r["brief"].split("## Arm: main")[0] + "## Arm: main" + briefs[1 - r["outcome"]]
    (sd / bt.ITEMS_NAME).write_text(bt.dump_items([bt.parse_item(r) for r in rows]))
    bt.freeze(sd, seed=1, fractions=fractions)
    return sd


@pytest.mark.parametrize("dev_agrees", [True, False])
def test_a_dev_split_ranked_the_wrong_way_moves_brier_but_not_auroc_or_spearman(tmp_path, capsys, dev_agrees):
    """Platt's slope is fitted on dev. When dev goes the other way it is negative, and ranking by the calibrated
    probability reported a swarm that ranks at AUROC 0.85 as 0.15."""
    sd = _ranked(tmp_path, dev_agrees)
    rc, out, err = _evaluate(capsys, sd, "--split", "validation", "--predictors", "hybrid,single_call,base_rate",
                             "--backend", "mock", "--grounding", RUST, "--selfcheck-worlds", "20",
                             "--selfcheck-fpr-worlds", "200")
    assert rc == 0, err
    m, page = _results(out)
    rows = [json.loads(x) for x in _printed_path(out, "metrics:").with_name("predictions.jsonl").read_text()
            .splitlines()]
    rows = [r for r in rows if r["predictor"] == "hybrid" and r["split"] == "validation"]
    score, y, p = ([r[k] for r in rows] for k in ("score", "outcome", "probability"))
    assert (m["calibration"]["hybrid"]["slope"] > 0) is dev_agrees
    got = {k: v["value"] for k, v in m["predictors"]["hybrid"].items() if k in bt.METRICS}
    assert got["auroc"] == stats.auroc(score, y) == 1.0
    assert got["spearman"] == pytest.approx(stats.spearman(score, y), abs=1e-6)
    assert got["brier"] == pytest.approx(sum((a - b) ** 2 for a, b in zip(p, y)) / len(y), abs=1e-6)
    assert (got["brier"] > 0.5) is not dev_agrees  # still the calibrated probability, however wrong it is
    for base in ("single_call", "base_rate"):
        for metric in ("auroc", "spearman"):
            ahead = got[metric] - m["predictors"][base][metric]["value"]
            assert m["comparisons"][base][metric]["diff"] == pytest.approx(ahead, abs=2e-6)
    assert ("hybrid: on the dev split higher swarm scores went with failure" in page) is not dev_agrees


def test_every_comparison_orders_a_swarm_by_its_own_scores_and_brier_by_its_probabilities():
    y = [0, 0, 0, 1, 1, 1]
    turned = {"hybrid": [.9, .8, .7, .3, .2, .1], "all_opus": [.9, .8, .2, .7, .3, .1]}  # what a negative slope gives
    ranks = {k: [1 - p for p in v] for k, v in turned.items()}
    got = bt.score_predictors(turned, y, n_boot=200, ranks=ranks)["comparisons"]["all_opus"]
    for metric in ("auroc", "spearman"):
        ahead = getattr(stats, metric)
        assert got[metric]["diff"] == pytest.approx(ahead(ranks["hybrid"], y) - ahead(ranks["all_opus"], y), abs=1e-6)
    loss = {k: sum((p - o) ** 2 for p, o in zip(v, y)) / len(y) for k, v in turned.items()}
    assert got["brier"]["diff"] == pytest.approx(loss["all_opus"] - loss["hybrid"], abs=1e-6)


# ---------------------------------------------------------------- the table the owner reads keeps its intervals

def test_the_table_shows_the_interval_of_every_metric_of_the_plan_s_five_predictors(tmp_path, capsys):
    """metrics.json was tested and the table was not: with every interval gone from it, or with the single call dropped
    from the harness's own list of predictors, no test failed. The five are written out here for that reason."""
    rc, out, err = _cli(capsys, "backtest", "evaluate", _bt_copy(tmp_path), *QUICK, "--backend", "mock", "--out",
                        tmp_path / "out")
    assert rc == 0, err
    m, page = _results(out)
    table = page.split("## Metrics (95% CIs)")[1].split("\n## ")[0]
    rows = {c[0].strip(): c[1:] for x in table.splitlines() if x.startswith("| ") and (c := x.strip("|").split("|"))}
    five = {"hybrid", "all_opus", "single_call", "base_rate", "random"}
    assert set(m["predictors"]) == set(rows) - {"Predictor"} == five
    for name, metrics in m["predictors"].items():
        for metric, digits, cell in zip(bt.METRICS, (2, 3, 2), rows[name]):
            lo, hi = metrics[metric]["ci"]
            shown = f"{metrics[metric]['value']:.{digits}f} ({lo:.{digits}f} to {hi:.{digits}f})"
            assert cell.strip().rstrip("*") == shown, f"{name} {metric}"
