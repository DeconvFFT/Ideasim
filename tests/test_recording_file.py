"""The recording keeps every reply that was paid for: a write that fails, a stop in the middle of one and a second run
on the same file never cost it a reply it held.

No model is called. A full disk is played by a limit on the size of a file (RLIMIT_FSIZE) in a child process."""
import argparse
import contextlib
import fcntl
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from ideasim import backtest as bt, cli, disk, gateway as g
from test_spend_lock import COMMANDS, SET, _argv, paid_calls, pp  # noqa: F401 (paid_calls is a fixture)

WORKER = g.PINNED["worker"]


def _ask(n) -> g.Request:
    return g.Request("worker", WORKER, f"question {n}", "a persona")


def _answer(req: g.Request) -> g.Reply:
    return g.Reply(json.dumps({"q_intent": f"answer to {req.prompt}"}), 100, 10)


def _recording(path: Path, *asked) -> g.RecordedBackend:
    rec = g.RecordedBackend(path, fallback=_answer)
    for n in asked:
        rec(_ask(n))
    return rec


def _held(path: Path, *asked) -> list[bool]:
    back = g.RecordedBackend(path)
    return [back.holds(_ask(n)) and back(_ask(n)).text == _answer(_ask(n)).text for n in asked]


# --- a write that fails, or stops half way ---------------------------------------------------------------------------

LIMITED = """
import resource, sys
from pathlib import Path
from ideasim import gateway as g
from test_recording_file import _ask, _recording

path = Path(sys.argv[1])
rec = _recording(path, 1)
whole = path.read_bytes()
resource.setrlimit(resource.RLIMIT_FSIZE, (len(whole) + 40, resource.RLIM_INFINITY))
try:
    rec(_ask(2))
except g.CallFailed as e:
    assert e.kind == "unsaved" and str(path) in str(e), e
else:
    sys.exit("the second reply was not refused")
assert path.read_bytes() == whole, path.read_bytes()
assert not rec.holds(_ask(2))
resource.setrlimit(resource.RLIMIT_FSIZE, (resource.RLIM_INFINITY, resource.RLIM_INFINITY))
"""


def _child(code: str, *argv, **kw) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(Path(__file__).parent), *sys.path])}
    return subprocess.run([sys.executable, "-c", code, *map(str, argv)], capture_output=True, text=True, env=env,
                          timeout=120, **kw)


def test_a_write_that_fails_leaves_the_recording_as_it_was(tmp_path):
    """The half line used to stay, and the next reply was glued to it: neither could be read, nor could the file."""
    path = tmp_path / "r.jsonl"
    done = _child(LIMITED, path)
    assert done.returncode == 0, done.stderr
    _recording(path, 3)
    assert _held(path, 1, 2, 3) == [True, False, True]


@pytest.mark.parametrize("fails", ["write", "fsync"])
def test_a_reply_that_did_not_reach_the_disk_is_not_saved(tmp_path, monkeypatch, fails):
    path = tmp_path / "r.jsonl"
    rec = _recording(path, 1)
    whole = path.read_bytes()

    def full(*a):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(g.os, fails, full)
    with pytest.raises(g.CallFailed, match="could not be saved.*No space left on device") as e:
        rec(_ask(2))
    monkeypatch.undo()
    assert e.value.kind == "unsaved" and path.read_bytes() == whole and not rec.holds(_ask(2))


def test_a_write_that_fails_takes_no_reply_of_another_thread_with_it(tmp_path, monkeypatch):
    """A failed write is cut off from where it began. What another thread had saved after it would go too."""
    path = tmp_path / "r.jsonl"
    rec, write = _recording(path, 1), os.write
    other = threading.Thread(target=rec.record, args=(_ask(3), _answer(_ask(3))))

    def half(fd, data):
        if b"question 2" not in data:
            return write(fd, data)
        write(fd, data[:40])
        other.start()
        other.join(0.5)  # it has to wait for this write to end, so it is still there after the half second
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(disk.os, "write", half)
    with pytest.raises(OSError, match="No space left on device"):
        rec.record(_ask(2), _answer(_ask(2)))
    other.join()
    assert _held(path, 1, 2, 3) == [True, False, True]


def test_after_a_reply_that_could_not_be_saved_nothing_more_is_asked(tmp_path, monkeypatch):
    """Eight personas are asked at once. The others went on asking, and paying, for replies with no place to go."""
    asked = []
    rec = g.RecordedBackend(tmp_path / "r.jsonl", fallback=lambda req: asked.append(req) or _answer(req))
    rec(_ask(1))
    monkeypatch.setattr(g.os, "write", lambda *a: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    with pytest.raises(g.CallFailed):
        rec(_ask(2))
    monkeypatch.undo()
    with pytest.raises(g.RecordingError, match="Nothing was asked"):
        rec(_ask(3))
    assert len(asked) == 2 and rec(_ask(1)).replayed


def test_a_disk_with_no_room_is_noticed_before_a_call_is_paid_for(tmp_path, monkeypatch):
    asked = []
    rec = g.RecordedBackend(tmp_path / "r.jsonl", fallback=lambda req: asked.append(req) or _answer(req))
    real = os.statvfs(tmp_path)
    room = {"free": 0}
    monkeypatch.setattr(g.os, "statvfs", lambda p: os.statvfs_result(
        [real.f_bsize, 4096, 10**9, room["free"], room["free"], *list(real)[5:]]))
    with pytest.raises(g.RecordingError, match="no room.*less than 10 MB.*Nothing was asked"):
        rec(_ask(1))
    room["free"] = 10**8
    assert rec(_ask(1)).text and len(asked) == 1


def test_room_is_looked_for_on_the_disk_that_holds_the_recording_and_not_the_link_to_it(tmp_path, monkeypatch):
    """On a small disk behind a link 21 calls were paid for, and the last reply was lost."""
    full = tmp_path.resolve() / "full"
    full.mkdir()
    (tmp_path / "r.jsonl").symlink_to(full / "r.jsonl")
    monkeypatch.setattr(disk, "has_room", lambda folder: Path(folder) != full)
    with pytest.raises(g.RecordingError, match="no room.*Nothing was asked"):
        _recording(tmp_path / "r.jsonl", 1)


def test_a_last_line_with_no_newline_is_dropped_and_cut_only_when_a_reply_is_added(tmp_path):
    """A run killed while it saved a reply leaves half a line. Every later run used to stop on it."""
    path = tmp_path / "r.jsonl"
    _recording(path, 1, 2)
    whole = path.read_bytes()
    line = whole.splitlines(True)[1]
    for torn in (line[:40], line[:-1], b"\0" * 30):  # cut short, short of its newline alone, or never filled in
        path.write_bytes(whole[:-len(line)] + torn)
        before = path.read_bytes()
        assert _held(path, 1, 2) == [True, False]
        rec = g.RecordedBackend(path, fallback=_answer)
        rec(_ask(1))
        assert path.read_bytes() == before  # loading and replaying change nothing
        rec(_ask(2))
        assert path.read_bytes() == whole


@pytest.mark.parametrize("bad", ['{"key": "abc", "ro{"key": "def", "role": "worker"}', "[1, 2]", '"text"',
                                 '{"role": "worker"}', '{"key": "abc", "text": 5}', "\0\0\0", '{"key": "\xff"}'])
def test_any_other_bad_line_is_named_by_file_and_number(tmp_path, bad):
    path = tmp_path / "r.jsonl"
    _recording(path, 1, 2)
    first, second = path.read_bytes().splitlines(True)
    path.write_bytes(first + bad.encode("latin-1") + b"\n" + second)
    with pytest.raises(g.RecordingError) as e:
        g.RecordedBackend(path)
    assert str(path) in str(e.value) and "line 2" in str(e.value)
    assert path.read_bytes() == first + bad.encode("latin-1") + b"\n" + second


def test_blank_lines_and_rows_from_before_cache_classes_still_replay(tmp_path):
    path = tmp_path / "r.jsonl"
    path.write_text("\n" + json.dumps({"key": _ask(1).key(), "text": "old", "input_tokens": 5, "output_tokens": 1})
                    + "\n\n")
    assert g.RecordedBackend(path)(_ask(1)) == g.Reply("old", 5, 1, replayed=True)


# --- one run at a time -----------------------------------------------------------------------------------------------

@contextlib.contextmanager
def _another_run(path: Path):
    """Another process that has the recording, until the block ends."""
    code = ("import fcntl, sys; f = open(sys.argv[1], 'a'); fcntl.flock(f, fcntl.LOCK_EX); print('has it', flush=True);"
            " sys.stdin.read()")
    with subprocess.Popen([sys.executable, "-c", code, str(path)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True) as p:
        assert p.stdout.readline() == "has it\n"
        try:
            yield
        finally:
            p.stdin.close()


def _free(path: Path) -> bool:
    """Whether another run could have the recording now. A second open of a file locks against the first one, in one
    process too."""
    if not path.exists():
        return True
    with path.open("a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        return True


def test_a_reply_is_not_asked_for_while_another_run_has_the_recording(tmp_path):
    path, asked = tmp_path / "r.jsonl", []
    rec = g.RecordedBackend(path, fallback=lambda req: asked.append(req) or _answer(req))
    rec(_ask(1))
    with _another_run(path):
        with pytest.raises(g.RecordingError, match="another run is adding to the recording.*Nothing was asked"):
            rec(_ask(2))
        assert rec(_ask(1)).replayed and g.RecordedBackend(path)(_ask(1)).replayed  # a replay needs no lock
    assert len(asked) == 1 and rec(_ask(2)).text and len(asked) == 2


def test_what_the_other_run_paid_for_is_replayed_once_it_has_ended(tmp_path):
    late = g.RecordedBackend(tmp_path / "r.jsonl", fallback=lambda req: pytest.fail("paid for twice"))
    _recording(tmp_path / "r.jsonl", 1)
    assert late(_ask(1)).replayed


def test_one_process_may_open_a_recording_twice(tmp_path):
    path = tmp_path / "r.jsonl"
    a, b = _recording(path), _recording(path)
    with a.hold(), b.hold():
        a(_ask(1)), b(_ask(2)), a(_ask(3))
        assert b(_ask(1)).replayed and a(_ask(2)).replayed
    assert _held(path, 1, 2, 3) == [True] * 3 and _free(path)


def test_a_recording_that_is_moved_away_during_a_run_takes_no_more_replies(tmp_path):
    path, asked = tmp_path / "r.jsonl", []
    rec = g.RecordedBackend(path, fallback=lambda req: asked.append(req) or _answer(req))
    with rec.hold():
        rec(_ask(1))
        path.rename(tmp_path / "moved.jsonl")
        with pytest.raises(g.RecordingError, match="moved or replaced.*Nothing was asked"):
            rec(_ask(2))
    assert len(asked) == 1


def _takes_a_backend() -> set[str]:
    """The commands with a --backend, by their last word."""
    found, todo = set(), [("", cli.build_parser())]
    while todo:
        name, parser = todo.pop()
        for a in parser._actions:
            if isinstance(a, argparse._SubParsersAction):
                todo += list(a.choices.items())
            elif "--backend" in a.option_strings:
                found.add(name)
    return found


def test_the_commands_below_are_all_that_take_a_recording():
    assert _takes_a_backend() == set(COMMANDS)


@pytest.mark.parametrize("command", COMMANDS)
def test_a_second_run_on_one_recording_is_refused_before_it_asks_anything(tmp_path, capsys, paid_calls, command):
    """Two runs at once paid for 34 answers twice, and each went on without what the other had saved."""
    argv = _argv(tmp_path, command, "--backend", "record:RECORDING", "--spend-ok")
    (tmp_path / "mem").mkdir()
    with _another_run(tmp_path / "rec.jsonl"):
        assert cli.main(argv) == 5
        out, err = capsys.readouterr()
        assert "another run is adding to the recording" in err and "Nothing was asked" in err and "Traceback" not in err
        assert paid_calls == [] and not (tmp_path / "out").exists() and out == ""
    assert cli.main(argv) == 0, capsys.readouterr().err


def test_the_planner_probe_is_refused_too(tmp_path, capsys, paid_calls):
    out = tmp_path / "o20"
    out.mkdir()
    with _another_run(out / "planner.rec.jsonl"):
        assert pp.main([str(out), "--seeds", "0", "--spend-ok"]) == 5
    assert paid_calls == [] and "another run is adding to the recording" in capsys.readouterr().err
    assert pp.main([str(out), "--seeds", "0", "--spend-ok"]) == 1 and paid_calls  # the mock planner names no blocker
    assert _free(out / "planner.rec.jsonl")


@pytest.mark.parametrize("ends", ["well", "refused", "stopped", "broken"])
def test_the_recording_is_held_for_the_whole_command_and_let_go_however_it_ends(tmp_path, capsys, monkeypatch,
                                                                                 paid_calls, ends):
    path, during = tmp_path / "rec.jsonl", []

    def evaluate(cfg, backend):
        during.append(_free(path))
        if ends == "well":
            return real(cfg, backend)
        raise {"refused": bt.BacktestError, "stopped": g.BudgetExceeded, "broken": ZeroDivisionError}[ends]("so")

    real = bt.evaluate
    monkeypatch.setattr(bt, "evaluate", evaluate)
    rc = cli.main(_argv(tmp_path, "evaluate", "--backend", "record:RECORDING", "--spend-ok"))
    assert rc == {"well": 0, "refused": 5, "stopped": 3, "broken": cli.EXIT_UNEXPECTED}[ends], capsys.readouterr().err
    assert during == [False] and _free(path) and path.exists() == (ends == "well")


def test_a_run_that_is_killed_lets_go_of_the_recording(tmp_path):
    path = tmp_path / "r.jsonl"
    code = ("import os, sys; from ideasim import gateway as g\nwith g.RecordedBackend(sys.argv[1]).hold(): "
            "os.kill(os.getpid(), 9)")
    assert _child(code, path).returncode == -9
    _recording(path, 1)
    assert _held(path, 1) == [True]


def test_a_script_that_calls_evaluate_holds_the_recording_from_start_to_end(tmp_path):
    """The command is not the only way in, and between two calls the file would be free."""
    path, during = tmp_path / "r.jsonl", []
    rec = g.RecordedBackend(path, fallback=g.ScriptedBackend(lambda req: g.Reply('{"probability": 0.5}', 1, 1)))
    cfg = bt.BacktestConfig(set_dir=SET, out_dir=tmp_path / "o", split="dev", predictors=("base_rate",),
                            selfcheck_worlds=0)
    real = bt._probe

    def probe(*a):
        during.append(_free(path))
        rows = real(*a)
        during.append(_free(path))
        return rows

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(bt, "_probe", probe)
        bt.evaluate(cfg, rec)
        bt.leakage_probe(bt.load_items(SET / bt.ITEMS_NAME)[:2], rec)
    assert during == [False] * 4 and _free(path)


def test_a_new_file_whose_folder_cannot_be_flushed_is_let_go(tmp_path):
    """The lock stayed with the failed attempt, so the next one was told that another run had the file."""
    def broken(folder):
        raise OSError(5, "Input/output error")

    rec = g.RecordedBackend(tmp_path / "r.jsonl", fallback=_answer)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(disk, "sync_folder", broken)
        with pytest.raises(g.RecordingError, match="cannot be written.*Nothing was asked"):
            rec(_ask(1))
    assert not rec.path.exists()
    assert rec(_ask(1)).text == rec(_ask(1)).text and len(rec.path.read_text().splitlines()) == 1
