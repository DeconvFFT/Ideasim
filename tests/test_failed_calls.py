"""Model calls that fail: each one that was started is logged and counts against the cap, and a run of them stops.

The claude program is a stand-in shell script (no model is called), so the backend's own path runs for real: the child
process, its output, its timeout."""
import json
import os
import threading
from pathlib import Path

import pytest

from ideasim import cli, gateway as g, run as run_mod, sim
from test_local_backend import PIN, FakeOpenAI, _free_port, _routed

ROOT = Path(__file__).resolve().parent.parent
IDEA = ROOT / "fixtures" / "ideas" / "pocket-bookkeeper.md"
POP = ROOT / "fixtures" / "grounding" / "demo_population.csv"
OPUS = "claude-opus-5-5"


def _says(tin=1000, tout=100, error=False, **extra) -> str:
    """A shell step that prints one result of the claude program."""
    out = {"type": "result", "is_error": error, "result": "API Error: 529 overloaded" if error else "fine",
           "num_turns": 1, "usage": {"input_tokens": tin, "output_tokens": tout}, **extra}
    return f"echo '{json.dumps({k: v for k, v in out.items() if v is not None})}'"


ERROR = _says(100_000, 0, error=True)  # $0.40 on Opus 5.5
HANGS = "exec sleep 20"
GARBAGE = "echo 'Segmentation fault'"
DEEP = "head -c 200000 /dev/zero | tr '\\0' '['"  # nests past what Python's json reads


class Claude:
    """A stand-in claude program whose n-th call runs the n-th step (the last step repeats)."""

    def __init__(self, folder: Path, *steps: str, timeout=20):
        self.started = folder / "started"
        for i, step in enumerate(steps):
            (folder / f"step{i}").write_text(step + "\n")
        path = folder / "claude"
        path.write_text(f"#!/bin/sh\nD='{folder}'\necho x >> \"$D/started\"\nn=$(($(wc -l < \"$D/started\") - 1))\n"
                        f"[ -f \"$D/step$n\" ] || n={len(steps) - 1}\n. \"$D/step$n\"\n")
        path.chmod(0o755)
        self.backend = g.ClaudeCLIBackend(binary=str(path), timeout=timeout)

    def calls(self) -> int:
        return len(self.started.read_text().splitlines()) if self.started.exists() else 0


def _gw(tmp_path, *steps, usd=50.0, timeout=20, **kw):
    claude = Claude(tmp_path, *steps, timeout=timeout)
    return claude, g.Gateway(backend=claude.backend, budget=g.Budget(usd=usd), log_path=tmp_path / "cost.jsonl", **kw)


def _rows(tmp_path) -> list[dict]:
    p = tmp_path / "cost.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def _fail(gw, role="planner", n=1, prompt="p"):
    for _ in range(n):
        with pytest.raises(g.CallFailed):
            gw.call(role, prompt, system="s", run_id="r1")


# --- logged and counted ---------------------------------------------------------------------------------------------

def test_error_replies_are_logged_at_the_usage_they_report_and_stop_at_the_cap(tmp_path):
    claude, gw = _gw(tmp_path, ERROR, usd=1.0)
    _fail(gw, n=2)
    with pytest.raises(g.BudgetExceeded, match=r"\$1.00 would be exceeded"):
        gw.call("planner", "p", system="s")  # a third would make $1.20
    assert claude.calls() == 2 and gw.spent_usd == pytest.approx(0.80) and gw.total_usd() == pytest.approx(0.80)
    rows = _rows(tmp_path)
    assert [(r["role"], r["run_id"], r["failed"], r["input_tokens"], r["usd"]) for r in rows] == \
        [("planner", "r1", "error", 100_000, pytest.approx(0.40))] * 2
    assert all("cost_unknown" not in r and r["seconds"] >= 0 for r in rows)
    assert gw.by_role()["planner"]["calls"] == 2


@pytest.mark.parametrize("step,kind", [
    (HANGS, "timeout"), (GARBAGE, "unreadable"), ("exit 97", "unreadable"), ("echo '[1, 2]'", "unreadable"),
    ("printf '\\377\\376'", "unreadable"), (_says(usage=None), "unreadable"),
    (_says(usage={"input_tokens": "many"}), "unreadable"), (_says(-5), "unreadable"),
    (_says(error=True, usage=None), "error"), (DEEP, "unreadable"),
    (_says(usage={"input_tokens": 1e999}), "unreadable"),
    (_says(usage=None) + "; exit 3", "error"),
], ids=["hangs", "not-json", "dies", "not-an-object", "not-text", "no-usage", "bad-usage", "negative", "bare-error",
        "too-deep", "endless", "exit-code"])
def test_a_call_whose_cost_is_unknown_is_logged_as_such_and_charged_a_high_estimate(tmp_path, step, kind):
    claude, gw = _gw(tmp_path, step, timeout=2 if step == HANGS else 20)
    _fail(gw, prompt="p" * 3999)
    (row,) = _rows(tmp_path)
    assert (row["failed"], row["cost_unknown"]) == (kind, True) and claude.calls() == 1
    # Before any call has worked: each of the 4,000 prompt bytes a token at $4 a million, and the planner's whole
    # output cap of 32,000 tokens at $20 a million.
    assert row["usd"] == gw.spent_usd == pytest.approx((4_000 * 4 + 32_000 * 20) / 1e6)
    assert gw.spent_tokens == 36_000


def test_a_reply_from_a_program_that_exits_with_an_error_is_not_used(tmp_path):
    _, gw = _gw(tmp_path, _says(100_000, 0) + "; exit 3")
    _fail(gw)
    (row,) = _rows(tmp_path)
    assert (row["failed"], row["usd"]) == ("error", pytest.approx(0.40)) and "cost_unknown" not in row


def test_the_estimate_counts_bytes_because_one_character_can_be_several_tokens(tmp_path):
    _, gw = _gw(tmp_path, GARBAGE)
    _fail(gw, prompt="\u8ab0" * 333)  # 999 bytes, and the system prompt's one
    assert _rows(tmp_path)[0]["input_tokens"] == 1_000


def test_an_unknown_cost_is_charged_at_no_less_than_the_role_s_last_cost(tmp_path):
    _, gw = _gw(tmp_path, _says(300_000, 0), _says(0, 0, error=True), GARBAGE)
    gw.call("planner", "p", system="s")  # $1.20
    _fail(gw, n=2)  # an error that cost nothing says nothing about the next call, so $1.20 is still the last cost
    assert [r["usd"] for r in _rows(tmp_path)] == [pytest.approx(1.20), 0, pytest.approx(1.20)]


def test_a_cheap_last_call_does_not_make_a_hung_one_look_cheap(tmp_path):
    claude, gw = _gw(tmp_path, _says(10, 10), HANGS)
    gw.call("judge", "p", system="s")
    claude.backend.timeout = 1
    _fail(gw, "judge")
    assert _rows(tmp_path)[1]["usd"] >= 16_000 * 20 / 1e6  # it may have written up to its cap: $0.32, not $0.0002


def test_a_call_stopped_with_ctrl_c_is_logged_and_still_stops_the_run(tmp_path):
    def backend(req):
        raise KeyboardInterrupt
    gw = g.Gateway(backend=backend, budget=g.Budget(usd=5), log_path=tmp_path / "cost.jsonl")
    with pytest.raises(KeyboardInterrupt):
        gw.call("judge", "p", system="s")
    (row,) = _rows(tmp_path)
    assert (row["failed"], row["cost_unknown"]) == ("interrupted", True) and gw.spent_usd == row["usd"] > 0


def test_a_call_that_was_never_started_is_neither_logged_nor_charged_nor_a_failure(tmp_path):
    claude, gw = _gw(tmp_path, _says())
    for _ in range(5):
        with pytest.raises(g.GatewayError, match="no system prompt"):
            gw.call("planner", "p")
    replay = g.Gateway(backend=g.RecordedBackend(tmp_path / "none.jsonl"), log_path=tmp_path / "cost.jsonl")
    for _ in range(5):
        with pytest.raises(g.MissingRecording):
            replay.call("planner", "p", system="s")
    assert claude.calls() == 0 and _rows(tmp_path) == [] and gw.spent_usd == replay.spent_usd == 0
    assert gw.call("planner", "p", system="s") == "fine"


def test_the_log_of_a_failed_call_holds_none_of_the_error_s_text(tmp_path):
    _, gw = _gw(tmp_path, _says(error=True, result="API Error: could not read PERSONA WORDS"))
    _fail(gw, "worker")
    assert "PERSONA" not in (tmp_path / "cost.jsonl").read_text()


# --- replies that cannot be saved -----------------------------------------------------------------------------------

def test_nothing_is_asked_when_the_recording_cannot_be_written(tmp_path):
    (tmp_path / "a-file").write_text("")
    claude = Claude(tmp_path, _says())
    gw = g.Gateway(backend=g.RecordedBackend(tmp_path / "a-file" / "r.jsonl", fallback=claude.backend),
                   log_path=tmp_path / "cost.jsonl")
    with pytest.raises(g.GatewayError, match="cannot be written.*Nothing was asked"):
        gw.call("planner", "p", system="s")
    assert claude.calls() == 0 and _rows(tmp_path) == []


def test_a_paid_reply_that_could_not_be_saved_is_logged_and_charged(tmp_path, monkeypatch):
    """The disk fills up between the check and the write."""
    def full(*a):
        raise OSError(28, "No space left on device")

    rec = g.RecordedBackend(tmp_path / "r.jsonl", fallback=Claude(tmp_path, _says(100_000, 0)).backend)
    monkeypatch.setattr(rec, "record", full)
    gw = g.Gateway(backend=rec, log_path=tmp_path / "cost.jsonl")
    _fail(gw)
    (row,) = _rows(tmp_path)
    assert (row["failed"], row["usd"], gw.spent_usd) == ("unsaved", pytest.approx(0.40), pytest.approx(0.40))


# --- a run of failures stops the run --------------------------------------------------------------------------------

def test_three_failures_in_a_row_stop_the_run_and_say_what_to_do(tmp_path):
    claude, gw = _gw(tmp_path, _says(5, 5, error=True))
    _fail(gw, n=2)
    with pytest.raises(g.RepeatedFailures, match="3 planner calls in a row failed.*529 overloaded.*run the command"):
        gw.call("planner", "p", system="s")
    for role in ("planner", "judge"):  # stopped: no role calls again
        with pytest.raises(g.RepeatedFailures):
            gw.call(role, "p", system="s")
    assert claude.calls() == 3 == len(_rows(tmp_path))
    assert issubclass(g.RepeatedFailures, g.BudgetExceeded)  # the stop a backtest obeys instead of trying the next item


def test_a_reply_from_the_model_ends_the_run_of_failures(tmp_path):
    bad = _says(5, 5, error=True)
    claude, gw = _gw(tmp_path, bad, bad, _says(), bad, bad, _says())
    for _ in range(2):
        _fail(gw, n=2)
        assert gw.call("planner", "p", system="s") == "fine"
    assert claude.calls() == 6


def test_a_replayed_reply_does_not_end_the_run_of_failures(tmp_path):
    claude = Claude(tmp_path, _says(5, 5, error=True))
    rec = g.RecordedBackend(tmp_path / "rec.jsonl", fallback=claude.backend)
    gw = g.Gateway(backend=rec, budget=g.Budget(usd=5))
    rec.record(g.Request("planner", OPUS, "old", "s", effort="medium"), g.Reply("recorded", 1, 1))
    _fail(gw, n=2, prompt="new")
    assert gw.call("planner", "old", system="s") == "recorded"  # it says nothing about whether the model answers now
    with pytest.raises(g.RepeatedFailures):
        gw.call("planner", "new", system="s")


def test_one_role_that_always_fails_stops_the_run_though_the_others_work():
    def backend(req):
        if req.role == "judge":
            raise g.CallFailed("the judge's prompt is refused", "error")
        return g.Reply("ok", 1, 1)
    gw = g.Gateway(backend=backend, budget=g.Budget(usd=50))
    for _ in range(2):
        gw.call("planner", "p", system="s")
        _fail(gw, "judge")
    gw.call("planner", "p", system="s")
    with pytest.raises(g.RepeatedFailures, match="3 judge calls"):
        gw.call("judge", "p", system="s")


def test_gateways_that_share_their_failures_stop_together():
    """A backtest opens a gateway per item, so an outage is one failure in each of them."""
    def backend(req):
        raise g.CallFailed("overloaded", "error")
    shared = g.Failures()
    gws = [g.Gateway(backend=backend, budget=g.Budget(usd=50), failures=shared) for _ in range(4)]
    _fail(gws[0])
    _fail(gws[1])
    with pytest.raises(g.RepeatedFailures):
        gws[2].call("planner", "p", system="s")
    with pytest.raises(g.RepeatedFailures):
        gws[3].call("planner", "p", system="s")
    with pytest.raises(g.RepeatedFailures):
        shared.check()  # what a caller asks before a step that must not follow failed calls
    _fail(g.Gateway(backend=backend, budget=g.Budget(usd=50)))  # a gateway of its own starts from none


def test_a_swarm_whose_workers_all_fail_stops_instead_of_paying_for_every_worker(tmp_path):
    inner, lock, workers = sim.MockSim(), threading.Lock(), []

    def backend(req):
        if req.role != "worker":
            return inner(req)
        with lock:
            workers.append(req)
        raise g.CallFailed("claude CLI timed out", "timeout")

    gw = g.Gateway(backend=backend, budget=g.Budget(usd=50), log_path=tmp_path / "cost.jsonl")
    cfg = run_mod.RunConfig(idea_path=IDEA, grounding_path=POP, out_dir=tmp_path / "out", seed=5, per_segment=4,
                            scorer="hashing")
    with pytest.raises(g.GatewayError):
        run_mod.run(cfg, gw)
    personas = len(next((tmp_path / "out").glob("*/personas.jsonl")).read_text().splitlines())
    assert 3 <= len(workers) <= 3 + cfg.max_workers < personas  # the calls already in flight finish
    rows = _rows(tmp_path)
    assert sum(r["role"] == "worker" for r in rows) == len(workers)
    assert gw.spent_usd == pytest.approx(sum(r["usd"] for r in rows))


# --- what a wrapper around the backend needs, to keep a cap of its own ----------------------------------------------

def test_a_failed_call_tells_a_wrapper_what_it_cost(tmp_path):
    req = g.Request("planner", OPUS, "p" * 999, "s", max_tokens=2_000)
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    with pytest.raises(g.CallFailed) as known:
        Claude(tmp_path / "a", ERROR).backend(req)
    assert known.value.usage["input_tokens"] == 100_000
    assert g.failed_cost(req, known.value, last_usd=9.0) == (known.value.usage, pytest.approx(0.40))
    with pytest.raises(g.CallFailed) as unknown:
        Claude(tmp_path / "b", GARBAGE).backend(req)
    assert unknown.value.usage is None
    usage, usd = g.failed_cost(req, unknown.value)
    assert (usage["input_tokens"], usage["output_tokens"], usd) == (1_000, 2_000, pytest.approx(0.044))
    assert g.failed_cost(req, unknown.value, last_usd=0.5)[1] == pytest.approx(0.5)


# --- --local workers and the routed gateway -------------------------------------------------------------------------

def test_a_routed_gateway_logs_and_counts_a_failed_cloud_call_and_a_failed_local_one(tmp_path):
    server, claude = FakeOpenAI(), Claude(tmp_path, ERROR)
    try:
        gw = _routed(server, claude.backend, tmp_path)
        _fail(gw)
        server.mode.update(status=500)
        _fail(gw, "worker")
        server.mode.clear()
        server.mode["garbage"] = True
        _fail(gw, "worker")
    finally:
        server.stop()
    cloud, *local = _rows(tmp_path)
    assert (cloud["role"], cloud["failed"], cloud["local"], cloud["usd"]) == ("planner", "error", False,
                                                                              pytest.approx(0.40))
    assert [(r["role"], r["model"], r["failed"], r["local"], r["usd"]) for r in local] == \
        [("worker", PIN, "error", True, 0.0), ("worker", PIN, "unreadable", True, 0.0)]
    assert all(r["cost_unknown"] and r["endpoint"] == f"127.0.0.1:{server.port}" for r in local)
    assert gw.spent_usd == pytest.approx(0.40) and gw.by_role()["worker"]["models"][PIN]["calls"] == 2
    assert gw.spent_tokens == 100_000 + 2 * (len("ps") + 8_192)  # a local call still uses the token budget


def test_a_local_server_that_hangs_was_called_and_one_that_is_down_was_not(tmp_path):
    server = FakeOpenAI()
    try:
        gw = g.RoutedGateway(backend=sim.MockSim(), log_path=tmp_path / "cost.jsonl",
                             routes={"worker": g.LocalBackend(server.url, PIN, timeout=2)})
        server.mode["sleep"] = 10
        _fail(gw, "worker")
    finally:
        server.stop()
    assert [r["failed"] for r in _rows(tmp_path)] == ["timeout"]
    down = g.RoutedGateway(backend=sim.MockSim(), log_path=tmp_path / "down.jsonl", routes={
        "worker": g.LocalBackend(f"http://127.0.0.1:{_free_port()}/v1", PIN)})
    for _ in range(5):
        with pytest.raises(g.GatewayError, match="unreachable") as e:
            down.call("worker", "p", system="s")
        assert not isinstance(e.value, (g.CallFailed, g.BudgetExceeded))
    assert not (tmp_path / "down.jsonl").exists()


# --- the owner's command --------------------------------------------------------------------------------------------

def test_the_owner_s_run_that_fails_at_the_first_call_leaves_that_call_in_its_cost_log(tmp_path, monkeypatch, capsys):
    program = tmp_path / "bin"
    program.mkdir()
    claude = Claude(program, ERROR)
    monkeypatch.setenv("PATH", f"{program}{os.pathsep}{os.environ['PATH']}")
    rc = cli.main(["run", str(IDEA), "--backend", "claude-cli", "--spend-ok", "--out", str(tmp_path / "out"),
                   "--budget-usd", "1"])
    err = capsys.readouterr().err
    assert rc == 5 and "stopped: claude CLI error: API Error: 529 overloaded" in err and claude.calls() == 1
    (row,) = _rows(tmp_path / "out")
    assert (row["role"], row["failed"], row["usd"]) == ("planner", "error", pytest.approx(0.40))
