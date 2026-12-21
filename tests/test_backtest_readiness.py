"""What has to hold before the one sealed, paid backtest on real ventures: each test here is a fault an independent
review found, which would have wasted that run or misled the owner about it.

Everything runs for real except the model: the scripted stand-in, wrapped where a test needs a failure."""
import json
from pathlib import Path

import pytest

from ideasim import backtest as bt, cli, gateway as g, sim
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
