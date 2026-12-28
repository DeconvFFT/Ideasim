#!/usr/bin/env python3
"""Stop this session from marking its own work.

blind-work.py RECEIPT.json   check one piece of work and print PASS or FAIL per rule (exit 0 or 1)
blind-work.py --hook         PreToolUse hook: refuse to send or publish creative work with no passing receipt (exit 2)

It reads the agents' own transcripts, which the orchestrating session does not write, instead of trusting the receipt.
The receipt sits next to the work as blind-receipt.json. Agent ids are the names of the transcript files. Its fields:
  work, tests, brief   file names; everyone may read the brief
  formal, rules        folder with clean/tlc.out and broken-<rule>/ copies, and the names of the rules checked
  roles                agent ids for formal, tests, writer, scorers and editor
  owner_verdicts       list of name, owner ("liked" or "rejected"), score, scorer
  votes                scorer id to "pass" or "fail"
  ships                file name to sha256 of each file that will be sent

It cannot hear, cannot tell whether a line is good, and does not see text typed straight into a chat reply.
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import sys
from pathlib import Path

PROJECTS = Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude")) / "projects"
RECEIPT = "blind-receipt.json"
CREATIVE = {".html", ".mp4", ".mov", ".webm", ".gif", ".m4a", ".mp3", ".wav", ".pdf", ".docx", ".pptx", ".fountain"}
CREATIVE_NAME = re.compile(r"script|story|film|demo|screenplay|storyboard", re.I)
TEXT = {".md", ".txt", ".html", ".fountain"}
HINT = re.compile(
    r"\b(?:i|we) (?:wrote|made|created)\b|\b(?:my|our) (?:script|film|draft|version)\b|\bprevious(?:ly)? (?:version|scored)\b"
    r"|\bnew(?:er|est)? version\b|\bimproved\b|\bv\d+\b|\bfinal[-_ ](?:version|script|draft)\b|\bround[-_ ]?\d+\b|\bowner\b",
    re.I,
)
SEND_TOOLS = re.compile(r"SendUserFile|publish_files|publish_version|edit_version")


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9$%']+", html.unescape(text).lower().replace("\u2019", "'"))


def runs(text: str, n: int = 8) -> set[tuple[str, ...]]:
    w = words(text)
    return {tuple(w[i : i + n]) for i in range(len(w) - n + 1)}


def strings(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in strings(v)]
    return []


class Agent:
    """What one agent was told, what it produced, on which model and when, from its transcript."""

    def __init__(self, agent_id: str) -> None:
        found = (
            sorted(PROJECTS.glob(f"*/*/subagents/**/agent-{agent_id}.jsonl"))
            if re.fullmatch(r"\w+", agent_id)
            else []
        )
        if not found:
            raise LookupError(agent_id)
        self.prompt, seen, made, self.models, times = "", [], [], set(), []
        for line in found[0].read_text().splitlines():
            row = json.loads(line)
            if row.get("timestamp"):
                times.append(row["timestamp"])
            message = row.get("message") or {}
            content = message.get("content")
            if row.get("type") == "assistant":
                self.models.add(message.get("model", ""))
                made += [
                    s
                    for b in content or []
                    if b.get("type") in {"text", "tool_use"}
                    for s in strings(b.get("text") or b.get("input"))
                ]
            elif row.get("type") == "user":
                self.prompt = self.prompt or " ".join(strings(content))
                seen += strings(content)
        self.seen, self.made = "\n".join(seen), "\n".join(made)
        self.start, self.end = min(times), max(times)


def tlc_outputs(folder: Path) -> tuple[str, list[str]]:
    clean = folder / "clean" / "tlc.out"
    return clean.read_text() if clean.exists() else "", [
        p.read_text() for p in sorted(folder.glob("broken*/**/tlc.out"))
    ]


def check(receipt: Path) -> list[tuple[str, str]]:
    """Return (rule, problem) pairs; an empty problem means the rule holds."""
    r, here = json.loads(receipt.read_text()), receipt.parent
    out: list[tuple[str, str]] = []
    roles = {k: [v] if isinstance(v, str) else list(v) for k, v in r.get("roles", {}).items()}
    agents: dict[str, list[Agent]] = {}
    missing = []
    for role in ("formal", "tests", "writer", "scorers"):
        agents[role] = []
        for i in roles.get(role, []):
            try:
                agents[role].append(Agent(i))
            except LookupError:
                missing.append(f"{role} '{i}' is not an agent")
        if not roles.get(role):
            missing.append(f"nobody but this session did '{role}'")
    ids = [i for v in roles.values() for i in v]
    twice = {i for i in ids if ids.count(i) > 1}
    out.append(("separate agents", "; ".join(missing + [f"{i} has two jobs" for i in twice])))

    def read(key: str) -> str:
        p = here / r.get(key, "")
        return p.read_text() if r.get(key) and p.exists() else ""

    work, tests, brief = read("work"), read("tests"), read("brief")
    for role, label, text in (
        ("writer", "work written by the writer agent", work),
        ("tests", "tests written by the test agent", tests),
    ):
        lines = [ln for ln in text.splitlines() if len(words(ln)) >= 4]
        made = " ".join(w for a in agents[role] for w in words(a.made.replace("\\n", " ")))
        lost = [ln for ln in lines if " ".join(words(ln)) not in made]
        out.append(
            (
                label,
                "no text to check"
                if not lines
                else f"{len(lost)} of {len(lines)} lines did not come from that agent, such as: {lost[0][:80]}"
                if lost
                else "",
            )
        )

    shared = runs(brief)
    leaks = []
    for role, other, text in (("writer", "tests", tests), ("tests", "work", work)):
        for a in agents[role]:
            hit = (runs(a.seen) & runs(text)) - shared
            if hit:
                leaks.append(f"the {role} agent was shown the {other}: '{' '.join(sorted(hit)[0])}'")
    known = runs(work) | runs(tests) | shared
    for a in agents["scorers"]:
        for m in HINT.finditer(a.prompt):
            around = runs(a.prompt[max(0, m.start() - 90) : m.end() + 90])
            if not around & known:
                leaks.append(f"a scorer was told where the work came from: '{m.group(0)}'")
                break
    if not all(agents[k] for k in ("tests", "writer", "scorers")):
        leaks.append("cannot tell: a role is missing")
    out.append(("blind", "; ".join(leaks[:4])))

    wrong = sorted(
        {
            f"{role} ran on {m}"
            for role, v in agents.items()
            for a in v
            for m in a.models
            if m and "sonnet" not in m and m != "<synthetic>"
        }
    )
    out.append(("models", "; ".join(wrong) if any(agents.values()) else "no agent to check"))

    late = ""
    if agents["tests"] and agents["scorers"] and agents["writer"]:
        if max(a.end for a in agents["tests"]) > min(a.start for a in agents["scorers"]):
            late = "the tests were still changing after scoring began"
        elif max(a.end for a in agents["writer"]) > min(a.start for a in agents["scorers"]):
            late = "the work changed after the final scoring began"
    else:
        late = "cannot tell: a role is missing"
    out.append(("tests frozen, final scores fresh", late))

    clean, broken = tlc_outputs(here / r.get("formal", "formal"))
    problem = ""
    if "No error has been found" not in clean:
        problem = "no formal check passed (formal/clean/tlc.out)"
    else:
        rules = set(r.get("rules", []))
        caught = {n for t in broken for n in re.findall(r"Invariant (\w+) is violated", t)}
        if not rules or rules - caught:
            problem = f"never seen failing on a broken copy: {', '.join(sorted(rules - caught)) or 'no rules listed'}"
    out.append(("formal check, seen failing first", problem))

    said = {i: a.made for i, a in zip(roles.get("scorers", []), agents["scorers"])}
    past = r.get("owner_verdicts", [])
    liked = [p["score"] for p in past if p["owner"] == "liked"]
    rejected = [p["score"] for p in past if p["owner"] == "rejected"]
    unbacked = []
    for p in past:
        try:
            unbacked += [] if str(p["score"]) in Agent(p["scorer"]).made else [p["name"]]
        except LookupError:
            unbacked.append(p["name"])
    if not liked or not rejected:
        problem = "the tests were never tried on work the owner liked and work the owner rejected"
    elif unbacked:
        problem = f"no scorer gave that score: {', '.join(unbacked)}"
    else:
        problem = "" if min(liked) > max(rejected) else "the tests rate rejected work as high as liked work"
    out.append(("tests agree with the owner's past verdicts", problem))

    votes = r.get("votes", {})
    false = [i for i, v in votes.items() if not re.search(rf"\b{re.escape(v)}\b", said.get(i, ""), re.I)]
    passed = sum(v.lower() == "pass" for v in votes.values())
    out.append(
        (
            "scorers passed it",
            f"votes not found in the scorers' answers: {false}"
            if false or not votes or set(votes) != set(said)
            else ""
            if passed * 2 > len(votes)
            else f"only {passed} of {len(votes)} passed it",
        )
    )
    return out


def gate(path: Path) -> str:
    """Why this file may not be sent, or an empty string."""
    if path.suffix.lower() not in CREATIVE and not (
        path.suffix.lower() in TEXT | {".png", ".jpg"} and CREATIVE_NAME.search(path.name)
    ):
        return ""
    receipt = next((d / RECEIPT for d in list(path.resolve().parents)[:4] if (d / RECEIPT).exists()), None)
    if receipt is None:
        return f"{path.name}: no {RECEIPT}, so nothing shows that separate blind agents wrote, tested and scored it."
    ships = json.loads(receipt.read_text()).get("ships", {})
    if not path.exists() or ships.get(path.name) != hashlib.sha256(path.read_bytes()).hexdigest():
        return f"{path.name}: this exact file is not listed in {receipt}."
    bad = [f"{rule}: {why}" for rule, why in check(receipt) if why]
    return f"{path.name}: " + " | ".join(bad) if bad else ""


def hook() -> int:
    call = json.load(sys.stdin)
    if not SEND_TOOLS.search(call.get("tool_name", "")):
        return 0
    data = call.get("tool_input", {})
    if "publish_version" in call["tool_name"] or "edit_version" in call["tool_name"]:
        why = ["publish pages from a file with publish_files, so its receipt can be checked."]
    else:
        files = [f.get("path", "") if isinstance(f, dict) else f for f in data.get("files", [])]
        why = [w for f in files if f and (w := gate(Path(call.get("cwd", ".")) / f))]
    if why:
        print(
            "Blocked by the blind-work rule in CLAUDE.md. "
            + "\n".join(why)
            + "\nThe rule: CLAUDE.md, \"marking my own work\".",
            file=sys.stderr,
        )
        return 2
    return 0


def main() -> int:
    if sys.argv[1:] == ["--hook"]:
        return hook()
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    results = check(Path(sys.argv[1]))
    for rule, why in results:
        print(f"{'FAIL' if why else 'PASS'}  {rule}{': ' + why if why else ''}")
    return int(any(why for _, why in results))


if __name__ == "__main__":
    sys.exit(main())
