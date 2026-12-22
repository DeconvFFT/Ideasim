"""The sealed test is scored once, so an attempt that leaves the owner no result must not use that scoring up, and one
that left a result anyone could have read must.

Only the model is scripted. A full disk is played by a limit on the size of a file in a child process, a crash by a
child process that ends itself without a word."""
import json

import pytest

from ideasim import backtest as bt, disk
from test_recording_file import _child

ENDED = 41


# --- the ledger ------------------------------------------------------------------------------------------------------

FULL = """
import resource, sys
from pathlib import Path
from ideasim import backtest as bt

path = Path(sys.argv[1])
ledger = bt.Ledger(path)
ledger.start("fp", 1, ["a", "b"])
ledger.open_sealed("fp", ["a", "b"], now="t1")
whole = path.read_bytes()
resource.setrlimit(resource.RLIMIT_FSIZE, (len(whole) + 40, resource.RLIM_INFINITY))
try:
    ledger.close_sealed(1, "sha", now="t2")
except OSError:
    pass
else:
    sys.exit("the line was not refused")
assert path.read_bytes() == whole
"""


def test_a_ledger_line_that_does_not_fit_leaves_the_ledger_as_it_was(tmp_path):
    """Half a line stayed, and every later command said the ledger had been edited."""
    path = tmp_path / "ledger.jsonl"
    done = _child(FULL, path)
    assert done.returncode == 0, done.stderr
    ledger = bt.Ledger(path)
    ledger.close_sealed(1, "sha", now="t3")
    assert [e["kind"] for e in ledger.entries()] == ["opened", "scored"]


def test_a_ledger_line_that_did_not_reach_the_disk_was_not_written(tmp_path, monkeypatch):
    ledger = bt.Ledger(tmp_path / "ledger.jsonl")
    ledger.open_sealed("fp", ["a"], now="t1")

    def full(fd):
        raise OSError(5, "Input/output error")

    monkeypatch.setattr(disk.os, "fsync", full)
    with pytest.raises(OSError, match="Input/output error"):
        ledger.abort_sealed(1, "RuntimeError", now="t2")
    assert [e["kind"] for e in ledger.entries()] == ["opened"]


def test_a_last_ledger_line_cut_short_by_a_crash_was_never_written(tmp_path):
    path = tmp_path / "ledger.jsonl"
    ledger = bt.Ledger(path)
    ledger.start("fp", 1, ["a"])
    started = path.read_bytes()
    ledger.open_sealed("fp", ["a"], now="t1")
    whole = path.read_bytes()
    path.write_bytes(whole[:-30])
    assert ledger.entries() == [] and ledger.status()["scorings"] == []  # no scoring goes on before the disk has it
    assert ledger.open_sealed("fp", ["a"], now="t2")["attempt"] == 1
    assert path.read_bytes().startswith(started) and [e["time"] for e in ledger.entries()] == ["t2"]


def test_a_whole_last_ledger_line_counts_without_its_newline_too(tmp_path):
    """An editor can drop the last newline. That must not open the sealed test again."""
    path = tmp_path / "ledger.jsonl"
    ledger = bt.Ledger(path)
    ledger.open_sealed("fp", ["a"], now="t1")
    path.write_bytes(path.read_bytes().rstrip(b"\n"))
    with pytest.raises(bt.SealedTestUsed):
        ledger.check(["a"])
    ledger.close_sealed(1, "sha", now="t2")
    assert [json.loads(x)["kind"] for x in path.read_text().splitlines()] == ["opened", "scored"]
    assert ledger.status()["scorings"][0]["finished"]
