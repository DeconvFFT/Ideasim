"""The recording keeps every reply that was paid for: a write that fails, a stop in the middle of one and a second run
on the same file never cost it a reply it held.

No model is called. A full disk is played by a limit on the size of a file (RLIMIT_FSIZE) in a child process."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from ideasim import gateway as g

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
    with pytest.raises(g.RecordingError, match="no room.*Nothing was asked"):
        rec(_ask(1))
    room["free"] = 10**8
    assert rec(_ask(1)).text and len(asked) == 1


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
