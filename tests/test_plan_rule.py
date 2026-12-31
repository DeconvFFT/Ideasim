"""A film script may be written only from a plan that the formal checker has passed since the plan last changed."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / ".claude/skills/session-playbook/hooks/strict-rules.py"


def ask_for_script(folder: Path) -> subprocess.CompletedProcess:
    ask = "Write the script of a short film from ${D}/plan."
    script = f"const D='{folder}'\nawait agent(`{ask}`, {{model:'sonnet'}})"
    raw = {"tool_name": "Workflow", "cwd": str(ROOT), "tool_input": {"script": script}}
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(raw),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def plan(folder: Path, verdict: str, checked_at: int) -> None:
    (folder / "plan/out").mkdir(parents=True)
    (folder / "plan/Script.tla").write_text("x")
    (folder / "plan/out/tlc.out").write_text(verdict)
    os.utime(folder / "plan/Script.tla", (100, 100))
    os.utime(folder / "plan/out/tlc.out", (checked_at, checked_at))


@pytest.mark.parametrize(
    ("verdict", "checked_at"),
    [
        ("Invariant NothingAssumed is violated", 200),
        ("Model checking completed. No error has been found.", 50),
    ],
    ids=["failed-the-check", "changed-after-the-check"],
)
def test_no_words_from_an_unproved_plan(tmp_path, verdict, checked_at):
    plan(tmp_path, verdict, checked_at)
    p = ask_for_script(tmp_path)
    assert p.returncode == 2
    assert "Never write a word of a film script" in p.stderr


def test_words_may_follow_a_proved_plan(tmp_path):
    plan(tmp_path, "Model checking completed. No error has been found.", 200)
    p = ask_for_script(tmp_path)
    assert (p.returncode, p.stderr) == (0, "")
