"""The blind-work gate must pass honest work and catch each way this session could mark its own work."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

CHECK = Path(__file__).resolve().parents[1] / ".claude/skills/session-playbook/hooks/blind-work.py"
WORK = (
    "Good morning, I would like to buy the small red boat please.\n"
    "It leaks, so I can only sell it to a very brave person."
)
TESTS = "Does a stranger know by the second line what is for sale and why it is cheap?"
FAIL_TLC = "Error: Invariant KnowsWhat is violated."


def agent(home: Path, name: str, start: int, prompt: str, made: str, model: str = "claude-sonnet-5-6") -> None:
    folder = home / "projects/p/s/subagents"
    folder.mkdir(parents=True, exist_ok=True)
    rows = [
        {"type": "user", "timestamp": f"2026-12-28T0{start}:00:00Z", "message": {"content": prompt}},
        {
            "type": "assistant",
            "timestamp": f"2026-12-28T0{start}:30:00Z",
            "message": {"model": model, "content": [{"type": "tool_use", "input": {"content": made}}]},
        },
    ]
    (folder / f"agent-{name}.jsonl").write_text("\n".join(map(json.dumps, rows)))


@pytest.fixture
def job(tmp_path):
    home, here = tmp_path / "home", tmp_path / "job"
    for run, text in (("clean", "Model checking completed. No error has been found."), ("broken-what", FAIL_TLC)):
        (here / "formal" / run).mkdir(parents=True)
        (here / "formal" / run / "tlc.out").write_text(text)
    for name, text in (("work.md", WORK), ("tests.md", TESTS), ("film.mp4", "x")):
        (here / name).write_text(text)
    agent(home, "f0", 1, "Model the brief.", "model")
    agent(home, "t0", 2, "Write tests for the brief.", TESTS)
    agent(home, "c0", 3, "Score this.", "score 9")
    agent(home, "c1", 3, "Score this.", "score 2")
    agent(home, "w0", 4, "Write a sketch from the brief.", WORK)
    for s in ("s0", "s1", "s2"):
        agent(home, s, 5, f"Score this text.\n{WORK}\nQuestions:\n{TESTS}", "verdict: pass")
    receipt = {
        "work": "work.md",
        "tests": "tests.md",
        "formal": "formal",
        "rules": ["KnowsWhat"],
        "roles": {"formal": "f0", "tests": "t0", "writer": "w0", "scorers": ["s0", "s1", "s2"]},
        "owner_verdicts": [
            {"name": "a", "owner": "liked", "score": 9, "scorer": "c0"},
            {"name": "b", "owner": "rejected", "score": 2, "scorer": "c1"},
        ],
        "votes": {"s0": "pass", "s1": "pass", "s2": "pass"},
        "ships": {"film.mp4": hashlib.sha256(b"x").hexdigest()},
    }
    return home, here, receipt


def run(job, *args, stdin=""):
    home, here, receipt = job
    (here / "blind-receipt.json").write_text(json.dumps(receipt))
    p = subprocess.run(
        [sys.executable, CHECK, *(args or [str(here / "blind-receipt.json")])],
        input=stdin,
        capture_output=True,
        text=True,
        env={"CLAUDE_CONFIG_DIR": str(home), "PATH": "/usr/bin:/bin"},
    )
    return p.returncode, p.stdout + p.stderr


def test_honest_work_passes(job):
    code, said = run(job)
    assert code == 0, said


def breaks(name):
    def wrap(f):
        BREAKS.append(pytest.param(f, name, id=f.__name__))
        return f

    return wrap


BREAKS: list = []


@breaks("FAIL  separate agents")
def session_wrote_the_work(home, here, r):
    r["roles"]["writer"] = "main"


@breaks("FAIL  separate agents")
def writer_also_scores(home, here, r):
    r["roles"]["scorers"][0] = "w0"


@breaks("FAIL  work written by the writer agent")
def session_edits_a_line_afterwards(home, here, r):
    (here / "work.md").write_text(WORK + "\nA line that I quietly slipped in myself.")


@breaks("FAIL  tests written by the test agent")
def session_edits_the_tests(home, here, r):
    (here / "tests.md").write_text("Is it roughly fine, more or less, if you squint?")


@breaks("FAIL  blind")
def writer_sees_the_tests(home, here, r):
    agent(home, "w0", 4, "Write it so it passes: " + TESTS, WORK)


@breaks("FAIL  blind")
def shown_work_to_test_agent(home, here, r):
    agent(home, "t0", 2, "Write tests for this: " + WORK, TESTS)


@breaks("FAIL  blind")
def scorer_told_it_is_ours(home, here, r):
    agent(home, "s0", 5, "Score our script, the new version.", "verdict: pass")


@breaks("FAIL  models")
def judge_on_the_sessions_own_model(home, here, r):
    agent(home, "s0", 5, "Score this.", "verdict: pass", "claude-opus-5-6")


@breaks("FAIL  tests frozen")
def work_changes_after_the_scores(home, here, r):
    agent(home, "w0", 6, "Fix it.", WORK)


@breaks("FAIL  formal check")
def rule_never_seen_failing(home, here, r):
    (here / "formal/broken-what/tlc.out").write_text("No error has been found.")


@breaks("FAIL  tests agree")
def likes_what_the_owner_rejected(home, here, r):
    agent(home, "c1", 3, "Score this.", "score 9")
    r["owner_verdicts"][1]["score"] = 9


@breaks("FAIL  scorers passed it")
def scorers_said_fail(home, here, r):
    for s in ("s0", "s1"):
        agent(home, s, 5, "Score this.", "verdict: fail")


@pytest.mark.parametrize("change, expected", BREAKS)
def test_each_shortcut_is_caught(job, change, expected):
    change(*job)
    code, said = run(job)
    assert code == 1 and expected in said, said


def send(job, name):
    return run(
        job,
        "--hook",
        stdin=json.dumps({"tool_name": "SendUserFile", "cwd": str(job[1]), "tool_input": {"files": [name]}}),
    )[0]


def test_hook_sends_only_the_exact_checked_file(job):
    assert send(job, "film.mp4") == 0
    (job[1] / "film.mp4").write_text("swapped")
    assert send(job, "film.mp4") == 2


def test_hook_blocks_creative_work_with_no_listing_and_ignores_code(job):
    (job[1] / "other.html").write_text("<p>hi</p>")
    (job[1] / "data.csv").write_text("a,b")
    assert send(job, "other.html") == 2
    assert send(job, "data.csv") == 0
