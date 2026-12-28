"""A reply that hands the work to the owner is refused at the end of the turn, and an honest report is let through."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / ".claude/skills/session-playbook/hooks/strict-rules.py"


def end_of_turn(reply: str, tmp: Path) -> subprocess.CompletedProcess:
    raw = {
        "hook_event_name": "Stop",
        "session_id": "t",
        "last_assistant_message": reply,
    }
    env = {"PATH": "/usr/bin:/bin", "TMPDIR": str(tmp)}
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(raw),
        capture_output=True,
        text=True,
        timeout=30,
        env=env,
    )


def test_the_reply_the_owner_refused_is_stopped(tmp_path):
    p = end_of_turn(
        "Can you upload two or three short videos where you like how the people talk?",
        tmp_path,
    )
    assert p.returncode == 2
    assert "Never hand the work to the owner" in p.stderr


def test_a_report_with_a_yes_or_no_question_is_let_through(tmp_path):
    p = end_of_turn(
        "I studied twelve conversations. Can I send you the script to read?", tmp_path
    )
    assert (p.returncode, p.stderr) == (0, "")
