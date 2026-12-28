"""The owner's yes and no list: every rule stops its own bad examples, lets its good ones through, and stays put."""

import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HOOK = ".claude/skills/session-playbook/hooks/strict-rules.py"
LIST = ".claude/strict-rules.toml"
RULES = tomllib.loads((ROOT / LIST).read_text(encoding="utf-8"))["rule"]
BY_ID = {r["id"]: r for r in RULES}
EXAMPLES = [(r, kind, e) for r in RULES for kind in ("stops", "lets") for e in r[kind]]
WANTED = "Add a rule that says never paint the boat red"


def run(call: dict, root: Path = ROOT) -> subprocess.CompletedProcess:
    env = os.environ | {"TMPDIR": str(root)}
    return subprocess.run(
        [sys.executable, str(root / HOOK)],
        input=json.dumps(call),
        capture_output=True,
        text=True,
        timeout=30,
        env=env,
    )


def answer(call: dict, root: Path = ROOT) -> str:
    p = run(call, root)
    assert p.returncode in (0, 2), p.stderr
    return "no" if p.returncode == 2 else "ask" if '"ask"' in p.stdout else "yes"


def as_call(example: dict) -> dict:
    data = dict(example)
    call = {"tool_name": data.pop("tool"), "cwd": str(ROOT)}
    if "agent_id" in data:
        call["agent_id"] = data.pop("agent_id")
    return call | {"tool_input": data}


@pytest.mark.parametrize(
    ("rule", "kind", "example"), EXAMPLES, ids=[f"{r['id']}-{k}-{i}" for i, (r, k, _) in enumerate(EXAMPLES)]
)
def test_every_rule_stops_its_bad_examples_and_lets_its_good_ones_through(rule, kind, example):
    assert answer(as_call(example)) == (rule["answer"] if kind == "stops" else "yes")


def test_every_rule_is_written_in_claude_md_in_the_same_words():
    text = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    assert [r["id"] for r in RULES if r["says"] not in text] == []


def test_the_hook_runs_on_every_tool_and_at_the_end_of_every_turn_and_blocks_if_it_breaks():
    hooks = json.loads((ROOT / ".claude/settings.json").read_text())["hooks"]
    for event in ("PreToolUse", "Stop"):
        ours = [(g.get("matcher", "*"), h) for g in hooks[event] for h in g["hooks"] if "strict-rules.py" in str(h)]
        assert [m for m, _ in ours] == ["*"]
        assert ours[0][1]["onFailure"] == "block"


def bash(command: str) -> dict:
    return {"tool_name": "Bash", "tool_input": {"command": command}}


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    for f in (HOOK, LIST, "CLAUDE.md"):
        (root / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / f, root / f)
    (root / "tests").mkdir()
    (root / "tests/test_a.py").write_text("def test_a():\n    assert True\n")
    git = ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    dates = {"GIT_COMMITTER_DATE": "2026-12-28T10:00:00Z", "GIT_AUTHOR_DATE": "2026-12-28T10:00:00Z"}
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "x"]):
        subprocess.run(git + args, check=True, env=os.environ | dates)
    return root


@pytest.mark.parametrize(
    ("old", "new"),
    [('id = "clean-room"', 'id = "something-else"'), ('check = "clean-room"', 'tools = "Read"\ntext = "zebra"')],
)
def test_a_rule_taken_out_or_rewritten_still_holds_and_committing_that_asks_the_owner(repo, old, new):
    text = (repo / LIST).read_text()
    assert old in text
    (repo / LIST).write_text(text.replace(old, new))
    assert answer(as_call(BY_ID["clean-room"]["stops"][0]), repo) == "no"
    assert answer(bash("git commit -am x"), repo) == "ask"


def test_adding_a_model_to_the_allow_list_does_nothing_until_the_owner_agrees(repo):
    text = (repo / LIST).read_text()
    (repo / LIST).write_text(text.replace('["sonnet", "haiku"]', '["sonnet", "haiku", "opus"]'))
    assert answer({"tool_name": "Agent", "tool_input": {"model": "opus"}}, repo) == "no"
    assert answer(bash("git commit -am x"), repo) == "ask"


def test_adding_a_rule_is_free_and_it_holds_at_once(repo):
    more = """
[[rule]]
id = "n"
answer = "no"
says = "s"
owner = "o"
tools = "Bash"
text = "zebra"
stops = []
lets = []
"""
    (repo / LIST).write_text((repo / LIST).read_text() + more)
    assert answer(bash("git commit -am x"), repo) == "yes"
    assert answer(bash("paint zebra"), repo) == "no"


def test_a_broken_list_stops_everything(repo):
    (repo / LIST).write_text("not toml [")
    assert run(bash("ls"), repo).returncode != 0


def test_a_skip_or_a_deleted_test_cannot_be_committed_however_it_got_there(repo):
    assert answer(bash("git commit -am x"), repo) == "yes"
    marker = BY_ID["tests-are-not-skipped"]["stops"][0]["new_string"]
    (repo / "tests/test_a.py").write_text("import pytest\n\n" + marker + "\n")
    assert answer(bash("git commit -am x"), repo) == "no"
    (repo / "tests/test_a.py").unlink()
    assert answer(bash("git commit -am x"), repo) == "no"


def said(text: str, kind: str = "human", at: str = "2026-12-28T20:00:00.000Z") -> dict:
    return {
        "type": "user",
        "timestamp": at,
        "origin": {"kind": kind},
        "message": {"content": [{"type": "text", "text": text}]},
    }


def test_a_video_needs_the_owners_own_words(tmp_path):
    film = tmp_path / "film1"
    film.mkdir()
    log = tmp_path / "log.jsonl"
    log.write_text("\n".join(json.dumps(x) for x in (said("yes, the second idea"), said("go with idea 1", "task"))))
    call = {"tool_name": "SendUserFile", "tool_input": {"files": [f"{film}/out.mp4"]}, "transcript_path": str(log)}
    assert answer(call) == "no"
    (film / "picked.txt").write_text("go with idea 1")
    assert answer(call) == "no"
    (film / "picked.txt").write_text("yes, the second idea\n")
    assert answer(call) == "yes"


def finish(repo: Path, messages: list[dict], reply: str, since: str = "") -> str:
    log, memory = repo / "log.jsonl", repo / "strict-rules-s.json"
    log.write_text("\n".join(json.dumps(m) for m in messages))
    memory.write_text(json.dumps({"since": since}))
    call = {
        "hook_event_name": "Stop",
        "session_id": "s",
        "transcript_path": str(log),
        "last_assistant_message": reply,
    }
    return answer(call, repo)


def test_a_turn_cannot_end_until_the_rule_is_written_and_its_new_line_is_shown(repo):
    old = BY_ID["voices-are-not-stretched"]["says"]
    assert finish(repo, [said(WANTED)], "I'm doing it now.") == "no"
    line = "- Never paint the boat red, whatever the weather is like."
    (repo / "CLAUDE.md").write_text((repo / "CLAUDE.md").read_text() + line + "\n")
    assert finish(repo, [said(WANTED)], "Done, see the link.") == "no"
    assert finish(repo, [said(WANTED)], f"Done: {old}") == "no"
    assert finish(repo, [said(WANTED)], f"Done. The line:\n\n> **{line}**") == "yes"


def test_a_second_message_does_not_wipe_out_the_first(repo):
    later = said("and hurry up", at="2026-12-28T20:01:00Z")
    assert finish(repo, [said(WANTED), later], "I will.", since="2026-12-28T19:30:00Z") == "no"
    assert finish(repo, [said(WANTED), later], "I will.", since="2026-12-28T20:00:30Z") == "yes"


@pytest.mark.parametrize(
    "message",
    [
        "You can't just say I'm doing it now and ignore my message to add this to your rules strictly do it now",
        "Mark this behaviour as negative behaviour on your rules or agents file and "
        "make sure this does not happen again",
        "Why not add bad behaviours flagged in a strict deny list so it's always adhered to",
        "Never push on Fridays. Make that a rule.",
        "From now on never use opus. Don't let it happen again.",
    ],
)
def test_the_owners_ways_of_asking_for_a_rule_are_heard(repo, message):
    assert finish(repo, [said(message)], "OK.") == "no"


@pytest.mark.parametrize(
    "message",
    [
        "How is the film going?",
        "Did you make sure the tests pass under the new rules",
        "Can you write up which rule blocked you?",
        "Good job. Take this even further.",
        "Where is the rule now?",
    ],
)
def test_other_messages_end_normally(repo, message):
    assert finish(repo, [said(message)], "Yes.") == "yes"


def test_automated_messages_are_not_the_owner(repo):
    assert finish(repo, [said(WANTED, "task-notification")], "Noted.") == "yes"
