"""What has to hold before the one sealed, paid backtest on real ventures: each test here is a fault an independent
review found, which would have wasted that run or misled the owner about it.

Everything runs for real except the model: the scripted stand-in, wrapped where a test needs a failure."""
import pytest

from ideasim import backtest as bt, cli
from test_cli import _bt_copy, _cli, _real_set
from test_crates_backtest_build import build, full

FROZEN = {bt.SPLIT_NAME, bt.MANIFEST_NAME, bt.LEDGER_NAME}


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
