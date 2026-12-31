"""The sealed test is scored once, so an attempt that leaves the owner no result must not use that scoring up, and one
that left a result anyone could have read must.

Only the model is scripted. A full disk is played by a limit on the size of a file in a child process, a crash by a
child process that ends itself without a word."""
import json
import shutil
from pathlib import Path

import pytest

from ideasim import backtest as bt, disk, sim
from test_recording_file import _another_run, _child

SET = Path(__file__).resolve().parent.parent / "fixtures" / "backtest" / "synthetic-v1"
RESULTS = {"predictions.jsonl", "leakage.jsonl", "metrics.json", "metrics.md"}
CRASHED = 41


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


# --- from the opening of the sealed test to its scoring --------------------------------------------------------------

def _cfg(tmp: Path, n: int = 1, **kw) -> bt.BacktestConfig:
    """The n-th try at the sealed test of one small set. No swarm is asked, so a try takes a moment."""
    if not (sd := tmp / "set").exists():
        shutil.copytree(SET, sd)
    return bt.BacktestConfig(**{**dict(set_dir=sd, out_dir=tmp / f"try-{n}", split="test", backend_name="mock",
                                       predictors=("single_call", "base_rate"), selfcheck_worlds=0, paid=False,
                                       now=f"try {n}"), **kw})


def _ledger(tmp: Path) -> bt.Ledger:
    return bt.Ledger(tmp / "set" / bt.LEDGER_NAME)


def _lines(tmp: Path) -> list[str]:
    return [json.loads(x)["kind"] for x in _ledger(tmp).path.read_text().splitlines()]


def _left(tmp: Path, n: int = 1) -> set[str]:
    """What an attempt left in its folder besides what the run wrote before it opened the sealed test."""
    return {p.name for p in (tmp / f"try-{n}").iterdir()} - {"cost"}


def _the_next_try_is_the_first_scoring(tmp: Path) -> None:
    m = bt.evaluate(_cfg(tmp, 2), sim.MockSim())
    assert (m["sealed"]["attempt"], m["sealed"]["forced"], m["sealed"]["aborted_before"]) == (2, False, [1])
    assert _lines(tmp) == ["genesis", "opened", "aborted", "opened", "scored"]
    assert _left(tmp, 2) == RESULTS
    assert {p.name for p in (tmp / "set").iterdir()} == {p.name for p in SET.iterdir()}
    with pytest.raises(bt.SealedTestUsed):
        bt.evaluate(_cfg(tmp, 3), sim.MockSim())


@pytest.mark.parametrize("error", [OSError, KeyboardInterrupt])
@pytest.mark.parametrize("step, k", [("fsync", k) for k in range(5)] + [("replace", k) for k in range(4)])
def test_an_attempt_whose_results_cannot_be_written_leaves_nothing_and_does_not_count(tmp_path, step, k, error):
    """The files were written one by one in place, and the first of them used up the one scoring: a full disk left the
    owner predictions.jsonl, no metrics and no second try."""
    calls, writing = [], disk.Together.write

    def write(self, files):
        real = getattr(disk.os, step)

        def fails(*a):
            calls.append(a)
            if len(calls) > k:
                raise error(28, "No space left on device")
            return real(*a)

        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(disk.os, step, fails)
            writing(self, files)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(disk.Together, "write", write)
        with pytest.raises(error):
            bt.evaluate(_cfg(tmp_path), sim.MockSim())
    assert len(calls) == k + 1 and _left(tmp_path) == set()
    assert _lines(tmp_path) == ["genesis", "opened", "aborted"]
    _the_next_try_is_the_first_scoring(tmp_path)


FULL_DISK = """
import resource, sys
from pathlib import Path
from ideasim import backtest as bt, disk, sim
from test_sealed_scoring import _cfg, _ledger

tmp, write = Path(sys.argv[1]), disk.Together.write
def full(self, files):
    room = _ledger(tmp).path.stat().st_size + 500
    assert room < len(files["metrics.json"]), "the limit has to stop a results file and not the ledger"
    resource.setrlimit(resource.RLIMIT_FSIZE, (room, resource.RLIM_INFINITY))
    write(self, files)
disk.Together.write = full
try:
    bt.evaluate(_cfg(tmp), sim.MockSim())
except OSError as e:
    print(e)
"""


def test_a_file_that_does_not_fit_on_the_disk_does_not_use_up_the_scoring(tmp_path):
    done = _child(FULL_DISK, tmp_path)
    assert done.returncode == 0 and "File too large" in done.stdout, done.stderr
    assert _left(tmp_path) == set() and _lines(tmp_path) == ["genesis", "opened", "aborted"]
    _the_next_try_is_the_first_scoring(tmp_path)


@pytest.mark.parametrize("begun", [False, True], ids=["while scoring", "while writing"])
def test_a_disk_so_full_that_the_ledger_cannot_take_the_abort_does_not_use_up_the_scoring(tmp_path, monkeypatch,
                                                                                           begun):
    def full(*a, **kw):
        monkeypatch.setattr(disk, "append", full)
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(disk.Together, "write", full) if begun else monkeypatch.setattr(bt, "score_predictors", full)
    with pytest.raises(OSError):
        bt.evaluate(_cfg(tmp_path), sim.MockSim())
    monkeypatch.undo()
    assert _lines(tmp_path) == ["genesis", "opened"] and _left(tmp_path) == set()
    assert _ledger(tmp_path).status()["scorings"] == [] and _ledger(tmp_path).status()["aborted"] == [1]
    _the_next_try_is_the_first_scoring(tmp_path)


CRASH = """
import os, sys
from pathlib import Path
from ideasim import backtest as bt, disk, sim
from test_sealed_scoring import CRASHED, RESULTS, _cfg

where = {"scoring": (bt, "score_predictors"), "writing": (disk.Together, "write"), "placing": (disk.os, "replace"),
         "flushing": (disk.Together, "write"), "closing": (bt.Ledger, "close_sealed")}[sys.argv[2]]
was, sync, flushed = getattr(*where), os.fsync, []
def half(fd):
    flushed.append(fd)
    if len(flushed) < len(RESULTS):
        return sync(fd)
    os.ftruncate(fd, os.fstat(fd).st_size // 2)
    os._exit(CRASHED)
def crash(*a, **kw):
    if sys.argv[2] == "placing" and not str(a[1]).endswith("metrics.json"):
        return was(*a)
    if sys.argv[2] == "flushing":
        disk.os.fsync = half
        return was(*a)
    os._exit(CRASHED)
setattr(*where, crash)
bt.evaluate(_cfg(Path(sys.argv[1])), sim.MockSim())
"""


def test_a_crash_before_anything_was_written_does_not_use_up_the_scoring(tmp_path):
    assert _child(CRASH, tmp_path, "scoring").returncode == CRASHED
    assert _lines(tmp_path) == ["genesis", "opened"] and _left(tmp_path) == set()
    _the_next_try_is_the_first_scoring(tmp_path)


@pytest.mark.parametrize("where, left", [("writing", set()), ("placing", None), ("closing", RESULTS)])
def test_a_crash_once_a_result_may_have_been_written_counts(tmp_path, where, left):
    """Nobody can tell afterwards whether a file was read and then deleted."""
    assert _child(CRASH, tmp_path, where).returncode == CRASHED
    assert _lines(tmp_path) == ["genesis", "opened"] and left in (None, _left(tmp_path))
    with pytest.raises(bt.SealedTestUsed, match="never finished"):
        bt.evaluate(_cfg(tmp_path, 2), sim.MockSim())


def test_no_result_has_its_name_while_one_is_only_half_on_the_disk(tmp_path):
    """Half a metrics.json under its own name would be read as the result."""
    assert _child(CRASH, tmp_path, "flushing").returncode == CRASHED
    assert _left(tmp_path) and not _left(tmp_path) & RESULTS
    with pytest.raises(bt.SealedTestUsed, match=r"never finished.*hidden files that end in \.part"):
        bt.evaluate(_cfg(tmp_path, 2), sim.MockSim())


@pytest.mark.parametrize("again", ["_append", "abort_sealed", "_drop_slip"])
def test_a_forced_try_that_is_stopped_does_not_clear_an_earlier_one_that_left_results(tmp_path, monkeypatch, again):
    """The first try's slip became the second's when the second was stopped while it scored. A second stop, before its
    line was in the ledger or before the slips were gone, left the first as one that had written nothing, and the
    sealed test open. A slip whose own line never got into the ledger must not clear it either."""
    assert _child(CRASH, tmp_path, "closing").returncode == CRASHED

    def stop(*a, **kw):
        raise KeyboardInterrupt

    with monkeypatch.context() as mp:
        mp.setattr(bt, "score_predictors", stop)
        mp.setattr(bt.Ledger, again, stop)
        with pytest.raises(KeyboardInterrupt):
            bt.evaluate(_cfg(tmp_path, 2, force_reason="the first try was killed"), sim.MockSim())
    assert _left(tmp_path) == RESULTS and [s["attempt"] for s in _ledger(tmp_path).status()["scorings"]] == [1]
    with pytest.raises(bt.SealedTestUsed, match="attempt 1,"):
        bt.evaluate(_cfg(tmp_path, 3), sim.MockSim())


def test_a_result_that_cannot_be_taken_away_again_counts(tmp_path):
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(disk.Together, "remove", lambda self: (_ for _ in ()).throw(OSError(5, "Input/output error")))
        mp.setattr(disk, "sync_folder", lambda d: (_ for _ in ()).throw(OSError(5, "Input/output error"))
                   if d == tmp_path / "try-1" else None)
        with pytest.raises(OSError):
            bt.evaluate(_cfg(tmp_path), sim.MockSim())
    assert _left(tmp_path) == RESULTS
    with pytest.raises(bt.SealedTestUsed, match="never finished"):
        bt.evaluate(_cfg(tmp_path, 2), sim.MockSim())


def test_the_results_are_on_the_disk_before_the_ledger_says_scored(tmp_path, monkeypatch):
    steps = []

    def noted(name, says):
        real = getattr(disk, name) if hasattr(disk, name) else getattr(disk.os, name)
        where = disk if hasattr(disk, name) else disk.os
        monkeypatch.setattr(where, name, lambda *a: (steps.append(says(*a)), real(*a))[1])

    noted("append", lambda fd, line: json.loads(line)["kind"])
    noted("replace", lambda src, dst: Path(dst).name)
    noted("sync_folder", lambda d: Path(d).name)
    bt.evaluate(_cfg(tmp_path), sim.MockSim())
    opened = steps.index("opened")
    after = steps[opened:]
    assert steps[opened - 1] == "set" and after.index("set") < min(map(after.index, RESULTS))  # the slip's two steps
    assert RESULTS <= set(after[:after.index("try-1")]) and after.index("try-1") < after.index("scored")


def test_no_room_for_the_results_is_noticed_before_the_sealed_test_opens(tmp_path, monkeypatch):
    monkeypatch.setattr(disk, "has_room", lambda folder: False)
    with pytest.raises(bt.BacktestError, match="sealed test was not opened.*no room.*less than 10 MB"):
        bt.evaluate(_cfg(tmp_path), sim.MockSim())
    assert _lines(tmp_path) == ["genesis"]


def test_a_second_run_on_the_sealed_test_is_refused_before_it_asks_anything(tmp_path):
    """Without this, a run could take the attempt of one that is still at work for one that had crashed."""
    cfg, asked = _cfg(tmp_path), []
    with _another_run(_ledger(tmp_path).path):
        with pytest.raises(bt.BacktestError, match="another run.*Nothing was asked"):
            bt.evaluate(cfg, asked.append)
    assert asked == [] and _lines(tmp_path) == ["genesis"] and not cfg.out_dir.exists()
    assert bt.evaluate(cfg, sim.MockSim())["sealed"]["attempt"] == 1


def test_a_run_on_another_split_leaves_nothing_half_written_either(tmp_path, monkeypatch):
    def full(src, dst):
        raise OSError(28, "No space left on device")

    cfg = _cfg(tmp_path, split="dev")
    monkeypatch.setattr(disk.os, "replace", full)
    with pytest.raises(OSError):
        bt.evaluate(cfg, sim.MockSim())
    assert _left(tmp_path) == set() and _lines(tmp_path) == ["genesis"]
