"""No command reaches the real model unless the owner said --spend-ok.

An agent once ran `--backend record:<file>`, reading it as a replay, and 110 calls went to the owner's Claude
subscription before anyone noticed. claude-cli is the default backend, so leaving --backend out did the same. The
Claude call is the only thing mocked here: a stand-in counts how often each command would have made it."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from ideasim import cli, gateway as g, sim

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import model_check as mc  # noqa: E402
import planner_probe as pp  # noqa: E402

IDEA = ROOT / "fixtures" / "ideas" / "pocket-bookkeeper.md"
SET = ROOT / "fixtures" / "backtest" / "synthetic-v1"
COMMANDS = {
    "run": ["run", str(IDEA), "--no-controls", "--per-segment", "1"],
    "dream": ["dream", "--memory", "MEMORY", "--now", "2026-12-21T00:00:00Z", "--force"],
    "probe": ["backtest", "probe", str(SET)],
    "evaluate": ["backtest", "evaluate", str(SET), "--split", "dev", "--per-segment", "1", "--no-controls", "--scorer",
                 "hashing", "--selfcheck-worlds", "0", "--predictors", "single_call,base_rate"],
}
PAID = {"no --backend": [], "claude-cli": ["--backend", "claude-cli"], "record": ["--backend", "record:RECORDING"]}


@pytest.fixture
def paid_calls(monkeypatch) -> list:
    """Every request that would have gone to the real model."""
    calls: list = []

    class StandIn(sim.MockSim):
        def __call__(self, req):
            calls.append(req)
            return super().__call__(req)

    monkeypatch.setattr(g, "ClaudeCLIBackend", StandIn)
    return calls


def _argv(tmp_path: Path, command: str, *extra) -> list[str]:
    argv = [*COMMANDS[command], *extra, "--out", str(tmp_path / "out")]
    return [a.replace("RECORDING", str(tmp_path / "rec.jsonl")).replace("MEMORY", str(tmp_path / "mem")) for a in argv]


@pytest.mark.parametrize("backend", PAID)
@pytest.mark.parametrize("command", COMMANDS)
def test_a_paid_backend_is_refused_before_any_call_or_folder_unless_spending_was_allowed(tmp_path, capsys, paid_calls,
                                                                                        command, backend):
    rc = cli.main(_argv(tmp_path, command, *PAID[backend]))
    err = capsys.readouterr().err
    assert paid_calls == [] and rc == 2, err
    assert list(tmp_path.iterdir()) == []  # no output folder, no memory store, no recording
    assert err.startswith("refused:") and "Claude subscription" in err and "Traceback" not in err
    assert "--backend mock" in err and "--spend-ok" in err


@pytest.mark.parametrize("backend", PAID)
def test_spend_ok_lets_a_paid_backend_run(tmp_path, paid_calls, backend):
    assert cli.main(_argv(tmp_path, "evaluate", *PAID[backend], "--spend-ok")) == 0
    assert paid_calls


def test_a_replay_and_the_mock_never_need_the_flag(tmp_path, paid_calls):
    assert cli.main(_argv(tmp_path, "evaluate", "--backend", "mock")) == 0
    assert cli.main(_argv(tmp_path, "evaluate", "--backend", "record:RECORDING", "--spend-ok")) == 0
    n = len(paid_calls)
    assert cli.main(_argv(tmp_path, "evaluate", "--backend", "recorded:RECORDING")) == 0
    assert len(paid_calls) == n > 0


def test_a_script_that_asks_for_a_paid_backend_meets_the_same_refusal(tmp_path):
    for spec in ("claude-cli", f"record:{tmp_path / 'rec.jsonl'}"):
        with pytest.raises(cli.SpendRefused, match="--spend-ok"):
            cli.make_backend(spec)
        assert cli.make_backend(spec, spend_ok=True)


def test_the_planner_probe_needs_the_flag_too(tmp_path, capsys, paid_calls):
    out = tmp_path / "o20"
    assert pp.main([str(out), "--seeds", "0"]) == 2  # its default backend records real calls
    assert paid_calls == [] and not out.exists() and "--spend-ok" in capsys.readouterr().err
    assert pp.main([str(out), "--seeds", "0", "--spend-ok"]) == 1  # the mock planner names no blocker
    assert len(paid_calls) == 2


def test_the_model_check_needs_the_flag_too_and_hands_it_to_each_run(tmp_path, capsys, monkeypatch):
    started: list = []
    done = subprocess.CompletedProcess([], 0)
    monkeypatch.setattr(mc.subprocess, "run", lambda cmd, **kw: started.append(cmd) or done)
    assert mc.main(["run", str(tmp_path / "mc"), "--seeds", "0"]) == 2
    assert started == [] and not (tmp_path / "mc").exists() and "--spend-ok" in capsys.readouterr().err
    mc.main(["run", str(tmp_path / "mc"), "--seeds", "0", "1", "--spend-ok"])
    mc.main(["run", str(tmp_path / "free"), "--seeds", "0", "--backend", "mock"])
    assert ["--spend-ok" in cmd for cmd in started] == [True, True, False]
    assert json.loads((tmp_path / "mc" / "seed-0" / mc.RECORD).read_text())["exit"] == 0
