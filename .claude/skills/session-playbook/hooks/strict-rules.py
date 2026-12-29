#!/usr/bin/env python3
"""Runs the owner's yes and no list (.claude/strict-rules.toml) before every action and at the end of every turn.

Exit 2 stops the action and tells the model which rule it broke. "ask" shows the owner a card. settings.json sets
onFailure to block, so a crash here stops the action too.

A shell command is read as commands: which program, in which folder, writing which files. Words inside a commit
message, a comment or a search are not mistaken for an action.

A rule committed in git stays in force until a commit changes it, and that commit asks the owner.

It reads what a call says, not what a script does once it is running, so blind-work.py and the picked.txt check run
again on whatever is about to be sent. It cannot judge whether a script is good.
"""

import fnmatch
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
LIST = ".claude/strict-rules.toml"
HOOKS = ".claude/skills/session-playbook/hooks/"
GUARDS = [
    ".claude/settings.json",
    ".claude/settings.local.json",
    HOOKS + "strict-rules.py",
    HOOKS + "blind-work.py",
    HOOKS + "guard-bash.py",
    HOOKS + "session-start-recall.sh",
    "tests/test_strict_rules.py",
    "tests/test_blind_work.py",
]
HOME = os.path.expanduser("~")
WRAPPERS = {
    "sudo",
    "env",
    "time",
    "timeout",
    "nohup",
    "nice",
    "exec",
    "command",
    "xargs",
    "stdbuf",
    "setsid",
    "uv",
    "uvx",
}
WRAPPERS |= {"npx", "bunx", "pnpm", "yarn", "npm", "if", "then", "else", "do", "while", "until", "!", "{", "for"}
READERS = {"grep", "rg", "egrep", "fgrep", "git", "echo", "printf", "ls", "find", "wc", "stat"}
FILM_DIR = re.compile(r"(?:film|video|demo|launch)\d*(?:[-_].*)?", re.I)
NOT_FILM = {"research", "notes", "docs", "src", "web", "node_modules", "sources", "evidence"}
WORK_WORD = re.compile(
    r"(?:^|[-_. ])(?:script|draft|story|screenplay|lines|vo|voiceover|tests?|rubric|scores?|scorecard|votes|judging|judges)"
    r"\d*(?=[-_. ]|$)",
    re.I,
)
SKIP = re.compile(
    r"^\s*(?:@\s*)?(?:pytestmark\s*=.*)?(?:pytest\.mark\.(?:skip|xfail)|pytest\.(?:skip|xfail|importorskip)\s*\(|"
    r"unittest\.(?:skip|expectedFailure)|(?:it|test|describe)\.skip\s*\(|x(?:it|describe|test)\s*\()",
    re.M,
)
HOSTS = (
    r"hn\.algolia\.com|news\.ycombinator\.com|(?:kickstarter|kicktraq|indiegogo|gamefound|x|twitter|instagram)\.com"
)
REFUSED_SITE = re.compile(
    r"(?:^|[/@\s'\"=(\[,])(?:(?:www|m|mobile|uk|api)\.)?(?:" + HOSTS + r")(?=[/:?#\s'\")\],]|$)", re.I
)
VIDEO = (".mp4", ".mov", ".webm", ".mkv", ".gif")
PAGE = (".html", ".tsx", ".jsx")
WRITES_SCRIPT = re.compile(
    r"\b(?:re)?(?:writ|draft|cut|compos)\w*\b[^.\n]{0,120}\b(?:film|video|demo|advert|trailer)\w*[^.\n]{0,30}\bscript\b"
    r"|\b(?:re)?(?:writ|draft|cut|compos)\w*\b[^.\n]{0,120}\bscript\b[^.\n]{0,60}\b(?:film|video|demo|advert|trailer)\b"
    r"|\binto (?:a|the) (?:\w+ )?script (?:of|for)\b[^.\n]{0,40}\b(?:film|video|demo|advert|trailer)\b"
    r"|\b(?:re)?writ\w*\b[^.\n]{0,60}\bscreenplay\b",
    re.I,
)
ASKS_FOR_RULE = re.compile(
    r"\b(?:add|put|mark|enforce|apply|include)\w*\b[^.?!\n]{0,90}"
    r"\b(?:rules?|deny ?list|allow ?list|claude\.md|agents? file)\b"
    r"|\bfrom now on\b[^.?!\n]*\b(?:never|always|don'?t|do not|must)\b"
    r"|\b(?:don'?t|do not|never|not) (?:let|want|do)\b[^.?!\n]*\b(?:again|to repeat)\b"
    r"|\bmake (?:that|this|it) (?:a |an )?(?:\w+ )?rule\b",
    re.I,
)
ONLY_ASKS = re.compile(r"\s*(?:did|do|does|have|has|is|are|was|were|where|what|which|how|when)\b", re.I)


# --- reading a shell command -------------------------------------------------------------------------------------


def tokens(command: str) -> list[tuple[str, str]]:
    """("word", text), ("op", ;), or ("to", >) in order. Comments go; heredoc bodies become ("body", text)."""
    out, word, i, open_docs = [], None, 0, []
    command = command.replace("\\\n", " ")

    def close():
        nonlocal word
        if word is not None:
            out.append(("word", word))
        word = None

    while i < len(command):
        c = command[i]
        if c == "\n":
            close()
            out.append(("op", ";"))
            i += 1
            for end in open_docs:
                m = re.compile(r"^[ \t]*" + re.escape(end) + r"[ \t]*$", re.M).search(command, i)
                stop = m.start() if m else len(command)
                out.append(("body", command[i:stop]))
                i = m.end() if m else len(command)
            open_docs = []
            continue
        if c in " \t\r":
            close()
        elif c == "#" and word is None:
            i = command.find("\n", i)
            if i < 0:
                break
            continue
        elif c in "'\"":
            end = i + 1
            while end < len(command) and command[end] != c:
                end += 2 if c == '"' and command[end] == "\\" else 1
            word = (word or "") + command[i + 1 : end]
            i = end
        elif c == "\\" and i + 1 < len(command):
            word = (word or "") + command[i + 1]
            i += 1
        elif command.startswith("$(", i) or c == "`":
            end = matching(command, i + 2) if c == "$" else command.find("`", i + 1)
            end = len(command) if end < 0 else end
            word = (word or "") + command[i : end + 1]
            i = end
        elif m := re.compile(r"<<-?\s*(['\"]?)([\w.-]+)\1").match(command, i):
            close()
            open_docs.append(m[2])
            i = m.end() - 1
        elif m := re.compile(r"(?:\d|&)?>>?(&\d|&-)?|<(?:<<)?").match(command, i):
            if word is None or c in "<>&":
                close()
                if ">" in m[0] and not m[1]:
                    out.append(("to", ">"))
                elif "<" in m[0]:
                    out.append(("from", "<"))
                i = m.end() - 1
            else:
                word += c
        elif c in ";|&()":
            close()
            out.append(("op", c))
        else:
            word = (word or "") + c
        i += 1
    close()
    return out


def matching(text: str, i: int) -> int:
    depth = 1
    while i < len(text):
        depth += (text[i] == "(") - (text[i] == ")")
        if not depth:
            return i
        i += 1
    return -1


class Command:
    """One program run: its words after any wrapper, the folder it runs in, what it writes and any code fed to it."""

    def __init__(self, args, writes, cwd, inside):
        self.args, self.cwd, self.inside, self.body = args, cwd, inside, ""
        self.prog = args[0].rsplit("/", 1)[-1] if args else ""
        self.writes = writes + self.written()

    def path(self, p: str) -> str:
        return os.path.normpath(os.path.join(self.cwd, re.sub(r"^~(?=/|$)|\$\{?HOME\}?", HOME, p)))

    def plain(self) -> list[str]:
        return [a for a in self.args[1:] if not a.startswith("-")]

    def written(self) -> list[str]:
        """The files and folders this program makes, changes or removes."""
        p, a, names = self.prog, self.args[1:], self.plain()
        if p in ("tee", "rm", "unlink", "touch", "mkdir", "truncate", "rmdir", "chmod"):
            return [self.path(x) for x in names]
        if p in ("sed", "perl") and any(re.match(r"-\w*i", x) for x in a):
            return [self.path(x) for x in (names if any(x in ("-e", "-f") for x in a) else names[1:])]
        if p in ("cp", "mv", "install", "ln", "rsync") and len(names) > 1:
            to = self.path(names[-1])
            into = names[-1].endswith("/") or os.path.isdir(to)
            made = [os.path.join(to, os.path.basename(x.rstrip("/"))) for x in names[:-1]] if into else [to]
            return made + ([self.path(x) for x in names[:-1]] if p == "mv" else [])
        if p == "git" and names[:1] and names[0] in ("mv", "rm"):
            return [self.path(x) for x in names[1:]]
        if p == "git" and names[:1] == ["clone"]:
            at = next((i for i, x in enumerate(names) if re.search(r"://|@.*:|/", x)), None)
            if at is not None:
                into = names[at + 1] if len(names) > at + 1 else os.path.basename(names[at]).removesuffix(".git")
                return [self.path(into)]
        if p in ("curl", "wget"):
            return [self.path(a[i + 1]) for i, x in enumerate(a[:-1]) if x in ("-o", "-O", "--output")]
        return []


def code_writes(code: str, cwd: str) -> list[str]:
    """Files that a short Python program names as it writes them."""
    named = dict(re.findall(r"(\w+)\s*=\s*(?:(?:pathlib\.)?Path\()?['\"]([^'\"\n]+)['\"]", code))
    hits = re.findall(r"open\(\s*(?:['\"]([^'\"\n]+)['\"]|(\w+))\s*,\s*(?:mode\s*=\s*)?['\"][wax]", code)
    hits += re.findall(r"(?:Path\(\s*['\"]([^'\"\n]+)['\"]\s*\)|\b(\w+))\.write_(?:text|bytes)\(", code)
    hits += [("", v) for v in re.findall(r"\b(\w+)\.open\(\s*['\"][wax]", code)]
    hits += [("", v) for v in re.findall(r"\b(\w+)\.mkdir\(", code)]
    paths = [f"{named.get(v, '')}/{f}" for v, f in re.findall(r"\b(\w+)\s*/\s*['\"]([^'\"\n]+)['\"]\)\.write_", code)]
    paths += [lit or named.get(var, "") for lit, var in hits]
    return [os.path.normpath(os.path.join(cwd, os.path.expanduser(p))) for p in paths if p]


def code_runs(code: str, cwd: str) -> list[Command]:
    """Programs that a short Python program starts, with their arguments."""
    out = []
    for listed_args in re.findall(r"subprocess\.\w+\(\s*\[([^\]]*)\]", code):
        args = re.findall(r"['\"]([^'\"\n]*)['\"]", listed_args)
        out += [Command(args, [], cwd, code)] if args else []
    for line in re.findall(r"(?:os\.system|subprocess\.\w+)\(\s*(?:f|r)?(['\"])(.*?)\1", code):
        out += commands(line[1], cwd, 3)
    return out


def commands(text: str, cwd: str, depth: int = 0) -> list[Command]:
    out, args, writes, known, last, skip_next = [], [], [], {}, None, ""

    def value(w: str) -> str:
        return re.sub(r"\$\{?(\w+)\}?", lambda m: known.get(m[1], m[0]), w)

    def finish():
        nonlocal args, writes, cwd, last
        while args and re.match(r"\w+=", args[0]):
            name, v = args.pop(0).split("=", 1)
            known[name] = v
            for sub in re.findall(r"\$\((.*)\)|`([^`]*)`", v, re.S) if depth < 3 else []:
                out.extend(commands(sub[0] or sub[1], cwd, depth + 1))
        inner, wrapped = "", bool(args) and args[0].rsplit("/", 1)[-1] in WRAPPERS
        while args and (
            args[0].rsplit("/", 1)[-1] in WRAPPERS or (wrapped and re.match(r"-|[\d.]+[smhd]?$|\w+=", args[0]))
        ):
            if args.pop(0) in ("-u", "--unset", "-n", "-I") and args:
                args.pop(0)
        while len(args) > 1 and wrapped and args[0] in ("run", "exec", "dev", "test") and args[0] != "test":
            args.pop(0)
            while args and args[0].startswith("-"):
                args = args[2:] if args[0] in ("--extra", "--with", "--group", "--python", "-p") else args[1:]
        if args or writes:
            c = Command(
                args,
                [os.path.normpath(os.path.join(cwd, re.sub(r"^~(?=/)|\$\{?HOME\}?", HOME, w))) for w in writes],
                cwd,
                text,
            )
            if c.prog in ("bash", "sh", "zsh", "eval") and depth < 3:
                inner = (
                    " ".join(args[1:])
                    if c.prog == "eval"
                    else next((args[i + 1] for i, a in enumerate(args[:-1]) if re.match(r"-\w*c$", a)), "")
                )
            if c.prog.startswith(("python", "node")) and "-c" in args[:-1]:
                c.body = args[args.index("-c") + 1]
                c.writes += code_writes(c.body, cwd)
                out.extend(code_runs(c.body, cwd))
            out.append(c)
            last = c
            if inner:
                out.extend(commands(inner, cwd, depth + 1))
            if c.prog == "cd" and c.plain():
                cwd = c.path(c.plain()[0])
            if depth < 3:
                for a in args:
                    for sub in re.findall(r"\$\((.*)\)|`([^`]*)`", a, re.S):
                        out.extend(commands(sub[0] or sub[1], cwd, depth + 1))
        args, writes = [], []

    for kind, t in tokens(text):
        if kind == "word":
            t = value(t)
            if skip_next == ">":
                writes.append(t)
            elif skip_next != "<":
                args.append(t)
            skip_next = ""
        elif kind in ("to", "from"):
            skip_next = t
        elif kind == "body":
            if last is not None:
                last.body += t
                if last.prog.startswith(("python", "node")):
                    last.writes += code_writes(t, last.cwd)
                    out.extend(code_runs(t, last.cwd))
        else:
            finish()
            skip_next = ""
    finish()
    return out


# --- the call ----------------------------------------------------------------------------------------------------


class Call:
    def __init__(self, raw: dict):
        self.raw, self.tool, self.data = raw, raw.get("tool_name", ""), raw.get("tool_input") or {}
        self.cwd = raw.get("cwd") or str(ROOT)
        if "desktop-commander" in self.tool:  # a second shell and file tool gets the same rules
            kind = self.tool.rsplit("__", 1)[-1]
            same = {
                "start_process": "Bash",
                "interact_with_process": "Bash",
                "write_file": "Write",
                "edit_block": "Edit",
            }
            self.tool = same.get(kind, "Read" if kind.startswith("read") else self.tool)
            self.data = {"file_path": self.data.get("path", ""), "command": self.data.get("input", "")} | self.data
        self.target = str(self.data.get("file_path") or self.data.get("notebook_path") or "")
        if self.target:
            self.target = os.path.normpath(os.path.join(self.cwd, os.path.expanduser(self.target)))
        self.edits = self.tool in ("Write", "Edit", "NotebookEdit", "MultiEdit")
        self.new = "\n".join(str(v) for k, v in self.data.items() if k in ("content", "new_string", "new_source"))
        self.commands = commands(self.data.get("command", ""), self.cwd) if self.tool in ("Bash", "Monitor") else []
        self.writes = [self.target] if self.edits else [w for c in self.commands for w in c.writes]


def new_skill(call: Call, allow: dict) -> str:
    for w in call.writes:
        m = re.search(r"^(.*)/\.(?:claude|agents)/skills/([^/]+)(/.*)?$", w)
        if m and m[1] not in (HOME, "/root") and m[2] not in allow["skills"] and (m[3] or not Path(m[2]).suffix):
            return f"{m[2]} is not on the skills allow list."
    return ""


def bare_script(script: str) -> str:
    """The workflow without comments, and with the text inside quotes blanked, except the value of a model."""
    out, i = "", 0
    while i < len(script):
        if script.startswith("//", i) and not out.endswith(":"):
            i = script.find("\n", i) if "\n" in script[i:] else len(script)
        elif script.startswith("/*", i):
            i = script.find("*/", i) + 2 if "*/" in script[i:] else len(script)
        elif script[i] in "'\"`":
            quote, start = script[i], i
            i += 1
            while i < len(script) and script[i] != quote:
                i += 2 if script[i] == "\\" else 1
            i += 1
            keep = re.search(r"\bmodel\s*:\s*$", out) or re.search(r"\bconst\s+\w+\s*=\s*$", out)
            out += script[start:i] if keep else "''"
        else:
            out += script[i]
            i += 1
    return out


def listed(model: str, allow: dict) -> bool:
    return model in allow["models"] or any(model.startswith(f"claude-{m}-") for m in allow["models"])


def bad_model(call: Call, allow: dict) -> str:
    if call.tool in ("Agent", "Task") or call.tool.endswith("__create_session"):
        if str(call.data.get("subagent_type")).lower() == "fork":
            return "a fork always runs on this session's own model."
        model = call.data.get("model") or ""
        return "" if listed(model, allow) else f"model is {model or 'not named'}."
    if call.tool.endswith(("__create_trigger", "__update_trigger")) and call.data.get("model"):
        return "" if listed(call.data["model"], allow) else f"model is {call.data['model']}."
    if call.tool != "Workflow":
        return ""
    raw = (
        Path(call.data["scriptPath"]).read_text(encoding="utf-8")
        if call.data.get("scriptPath")
        else call.data.get("script")
    )
    script = bare_script(raw or "")
    constants = dict(re.findall(r"\bconst\s+(\w+)\s*=\s*['\"]([\w.-]+)['\"]", script))
    shared = {
        k: "model:" + v for k, v in re.findall(r"\bconst\s+(\w+)\s*=\s*\{\s*model\s*:\s*(['\"][\w.-]+['\"])", script)
    }
    calls = [m.end() for m in re.finditer(r"(?<![\w.])agent\s*\(", script)]
    if not calls:
        return "no agent call with a named model can be seen in this workflow."
    if len(re.findall(r"(?<![\w.$])agent\b(?!\s*[:(])", script)):
        return "agent is used under another name, so its model cannot be seen. Call agent(...) directly."
    for start in calls:
        text, depth, i, level = "", 1, start, 0
        while i < len(script) and depth:
            c = script[i]
            depth += (c == "(") - (c == ")")
            level += (c == "{") - (c == "}")
            text += c if level <= 1 else " "
            i += 1
        text += " ".join(shared.get(v, "") for v in re.findall(r"\b\w+\b", text))
        named = re.findall(r"\bmodel\s*:\s*(?:['\"]([\w.-]+)['\"]|(\w+))", text)
        models = [lit or constants.get(var, "") for lit, var in named]
        if not models or not all(listed(m, allow) for m in models):
            return f"an agent call has model {', '.join(models) or 'not named'}. Write model:'sonnet' or 'haiku' in each call."
    return ""


def in_film(path: str) -> bool:
    parts = Path(path).parts[:-1]
    at = next((i for i, p in enumerate(parts) if FILM_DIR.fullmatch(p)), None)
    return at is not None and not NOT_FILM & set(parts[at:])


def creative_write(call: Call, allow: dict) -> str:
    moves = {w for c in call.commands if c.prog in ("cp", "mv", "rm", "rsync", "mkdir") for w in c.written()}
    for w in call.writes:
        p = Path(w)
        text = p.suffix.lower() in (".md", ".txt", ".json", ".html", ".fountain", ".csv")
        if w not in moves and text and in_film(w) and WORK_WORD.search(p.stem):
            return f"{w} is the work, its tests or its scores."
    return ""


def pick_missing(files: list[str], call: Call) -> str:
    said = {" ".join(owner_text(e).split()) for e in entries(call.raw.get("transcript_path", ""))} - {""}
    for f in files:
        note = next((d / "picked.txt" for d in list(Path(f).parents)[:5] if (d / "picked.txt").exists()), None)
        if note is None:
            return f"{f} has no picked.txt beside it."
        if " ".join(note.read_text(encoding="utf-8").split()) not in said:
            return f"{note} is not word for word a message the owner sent."
    return ""


def not_picked(call: Call, allow: dict) -> str:
    """Working copies in a temp folder are free. Nothing is sent, and nothing lands in a film folder, without a pick."""
    made = [w for w in call.writes if w.endswith(PAGE) and in_film(w)]
    for c in call.commands:
        if c.prog in ("ffmpeg", "cinetic", "remotion"):
            named = [
                a for i, a in enumerate(c.args) if a.lower().endswith(VIDEO) and c.args[i - 1] not in ("-i", "-f")
            ]
            if c.prog == "remotion" and "render" in c.args and not named:
                made.append(c.path("out/video.mp4"))
            made += [p for p in map(c.path, named) if not p.startswith(("/tmp/", "/dev/shm/"))]
    if call.tool == "SendUserFile" or call.tool.endswith("__publish_files"):
        files = [f.get("path", "") if isinstance(f, dict) else f for f in call.data.get("files", [])]
        made += [os.path.join(call.cwd, f) for f in files if str(f).lower().endswith(VIDEO + (".html",))]
    return pick_missing(made, call) if made else ""


def stretched(call: Call, allow: dict) -> str:
    code = re.compile(r"\btime_stretch\b|\bpyrubberband\b|\bspeedup\s*\(|atempo\s*=|asetrate\s*=")
    if call.edits and call.target.endswith((".py", ".sh", ".js", ".mjs", ".ts")) and (m := code.search(call.new)):
        return f"{m[0].strip()} changes the speed of a recording."
    for c in call.commands:
        a = c.args
        if (
            (c.prog == "rubberband" and any(re.match(r"-[tTDd]|--(?:time|tempo|duration)", x) for x in a))
            or (c.prog in ("sox", "play") and {"tempo", "speed", "stretch"} & set(a))
            or (c.prog == "ffmpeg" and any(re.search(r"atempo|asetrate|rubberband", x) for x in a))
            or (c.prog.startswith(("python", "node")) and code.search(c.body))
        ):
            return f"this {c.prog} command changes the speed of a recording."
    return ""


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=10).stdout


def commits(call: Call) -> bool:
    return any(c.prog == "git" and "commit" in c.plain()[:2] for c in call.commands)


def skipped(call: Call, allow: dict) -> str:
    is_test = re.search(r"/(?:tests?|__tests__)/|/test_\w+\.py$|\.(?:test|spec)\.\w+$", call.target)
    left_out = re.search(r"collect_ignore\w*\s*=|--deselect\b|--ignore=\S*test", call.new)
    if (
        call.edits
        and left_out
        and re.search(r"/(?:conftest\.py|pyproject\.toml|pytest\.ini|setup\.cfg)$", call.target)
    ):
        return f"{left_out[0]} leaves tests out."
    if call.edits and is_test and (m := SKIP.search(call.new)):
        return f"{m[0].strip()} is a skip."
    if commits(call):
        added = [
            x[1:] for x in git("diff", "HEAD", "--", "tests").splitlines() if x.startswith("+") and x[1:3] != "++"
        ]
        if hit := next((x for x in added if SKIP.search(x)), ""):
            return f"this commit adds: {hit.strip()}"
        if gone := git("diff", "HEAD", "-M", "--name-only", "--diff-filter=D", "--", "tests").split():
            return f"this commit deletes {', '.join(gone)}."
    return ""


def refused_site(call: Call, allow: dict) -> str:
    text = [json.dumps(v) for k, v in call.data.items() if k in ("url", "urls", "allowed_domains")]
    text += [
        " ".join(c.args) + "\n" + (c.body if c.prog != "cat" else "") for c in call.commands if c.prog not in READERS
    ]
    hit = next((m for t in text if (m := REFUSED_SITE.search(t))), None)
    return f"{hit[0].strip(' /@=(,')} was refused by the owner." if hit else ""


def clean_room(call: Call, allow: dict) -> str:
    name = "mirofish-oasis"
    if call.tool in ("Read", "Grep", "Glob") and name in json.dumps(
        {k: v for k, v in call.data.items() if k != "pattern"}
    ):
        return "that is the file."
    folder = re.compile(r"(?:^|/)research(?:/readers)?/?$")
    if (
        call.tool == "Grep"
        and folder.search(str(call.data.get("path", "")))
        and "!" not in str(call.data.get("glob", ""))
    ):
        return "that search reads the file too. Leave it out with glob '!mirofish*'."
    for c in call.commands:
        search = c.prog in READERS and c.prog != "git"
        for a in c.plain()[1:] if search else c.plain():
            if c.prog == "git" and not (c.plain()[:1] == ["show"] and ":" in a):
                continue
            last = a.rsplit("/", 1)[-1]
            globbed = "*" in last and "research" in a and fnmatch.fnmatch(name + ".md", last)
            if (
                search
                and folder.search(a)
                and c.prog in ("grep", "rg", "egrep")
                and "mirofish" not in " ".join(c.args)
            ):
                return "that search reads the file too. Leave it out with --exclude='mirofish*'."
            if (name in a and c.prog not in ("ls", "find", "stat")) or globbed:
                return "that reads the file."
        sweeps = re.search(r"glob\(\s*['\"][^'\"]*research/[^'\"]*\*", c.body)
        if c.prog.startswith("python") and (name in c.body or sweeps) and re.search(r"open\(|read_text", c.body):
            return "that reads the file."
    return ""


def bad_push(call: Call, allow: dict) -> str:
    if call.tool.endswith(("push_files", "create_or_update_file", "__delete_file")) and "github" in call.tool.lower():
        branch = str(call.data.get("branch", ""))
        return (
            "" if any(fnmatch.fnmatch(branch, b) for b in allow["branches"]) else f"{branch or 'main'} is not listed."
        )
    switched = ""
    for c in call.commands:
        if c.prog != "git":
            continue
        a, dir_ = c.args[1:], c.cwd
        while a and a[0].startswith("-"):
            if a[0] == "-C":
                dir_ = c.path(a[1])
            a = a[2:] if a[0] in ("-C", "-c", "--git-dir", "--work-tree") else a[1:]
        if a[:1] and a[0] in ("checkout", "switch") and len(a) > 1 and "--" not in a:
            switched = next((x for x in a[1:] if not x.startswith("-")), "")
        if a[:1] != ["push"]:
            continue
        refs, i = [], 1
        while i < len(a):
            if a[i] in ("--tags", "--all", "--mirror", "--delete", "-d", "--prune"):
                return f"{a[i]} pushes or deletes more than one listed branch."
            i += 2 if a[i] in ("-o", "--push-option", "--receive-pack", "--exec") else 1
            if i <= len(a) and not a[i - 1].startswith("-") and a[i - 2] not in ("-o", "--push-option"):
                refs.append(a[i - 1])
        p = subprocess.run(
            ["git", "branch", "--show-current"],
            cwd=dir_ if os.path.isdir(dir_) else ROOT,
            capture_output=True,
            text=True,
        )
        here = switched or p.stdout.strip()
        for r in refs[1:] or [here]:
            branch = r.split(":")[-1].removeprefix("+").removeprefix("refs/heads/")
            branch = (
                here if branch in ("HEAD", "@") or "--show-current" in branch or "--abbrev-ref" in branch else branch
            )
            if not any(fnmatch.fnmatch(branch, b) for b in allow["branches"]):
                return f"{branch or 'an unknown branch'} is not on the branches allow list."
    return ""


def spends(call: Call, allow: dict) -> str:
    for c in call.commands:
        if c.prog == "claude" and {"-p", "--print"} & set(c.args):
            return "claude -p runs a paid model call."
        if "--spend-ok" in c.args and c.prog not in READERS:
            return "--spend-ok lets this run spend."
    return ""


def loosens(call: Call, allow: dict) -> str:
    homes = [ROOT, Path(call.cwd), *Path(call.cwd).parents]
    for w in call.writes:
        for g in GUARDS:
            above = any(str(h / g).startswith(w.rstrip("/") + "/") for h in homes)
            if (
                w.endswith("/" + g)
                or above
                or ("*" in w and fnmatch.fnmatch("/" + g, "*/" + w.split("/.claude/")[-1]))
            ):
                made_only = (
                    all(c.prog in ("mkdir", "touch") for c in call.commands if w in c.writes) and call.commands
                )
                if not made_only:
                    return f"{g} enforces the rules."
    if commits(call) and (lost := loosened()):
        return "this commit takes out or loosens: " + ", ".join(lost) + "."
    for c in call.commands:
        words = c.plain()
        if c.prog == "git" and words[:1] and words[0] in ("checkout", "restore", "stash", "clean", "reset"):
            covers = any((ROOT / g).is_relative_to(ROOT / w.strip("/")) for w in words[1:] for g in GUARDS)
            whole = covers or words[0] in ("stash", "clean", "restore") or "." in words or "--hard" in c.args
            if (
                whole
                and words[1:2] not in (["list"], ["show"], ["pop"])
                and git("status", "--porcelain", "--", LIST, *GUARDS)
            ):
                return "this throws away rule changes that are not committed yet."
    return ""


def unproved(call: Call, allow: dict) -> str:
    """An agent told to write a film script must be pointed at a plan that the formal checker has already passed."""
    if call.tool not in ("Agent", "Task", "Workflow", "SendMessage") and not call.tool.endswith("__create_session"):
        return ""
    text = "\n".join(str(v) for k, v in call.data.items() if k in ("prompt", "script", "message"))
    if call.data.get("scriptPath"):
        text += "\n" + Path(call.data["scriptPath"]).read_text(encoding="utf-8")
    if not WRITES_SCRIPT.search(text):
        return ""
    for name, value in re.findall(r"\b(\w+)\s*=\s*['\"`](/[^'\"`\n]+)['\"`]", text):
        text = text.replace("${" + name + "}", value)
    for path in {p.rstrip("./") for p in re.findall(r"/[\w./-]+", text)}:
        folder = Path(path) if not path.endswith(".tla") else Path(path).parent
        plan, runs = folder / "Script.tla", list(folder.glob("out*/tlc.out")) if folder.name == "plan" else []
        if not runs or not plan.exists():
            continue
        last = max(runs, key=lambda r: r.stat().st_mtime)
        if last.stat().st_mtime >= plan.stat().st_mtime and "No error has been found" in last.read_text("utf-8"):
            return ""
    return "it names no plan/ folder whose Script.tla has passed the formal check since it was last changed."


# --- the list ----------------------------------------------------------------------------------------------------


def committed() -> dict | None:
    text = git("show", f"HEAD:{LIST}")
    return tomllib.loads(text) if text else None


def body(rule: dict) -> dict:
    return {k: v for k, v in rule.items() if k not in ("says", "owner", "stops", "lets")}


def load() -> tuple[dict, list[dict]]:
    """The list on disk, plus any committed rule it dropped or changed. An allow entry counts once committed."""
    now = tomllib.loads((ROOT / LIST).read_text(encoding="utf-8"))
    old = committed()
    if old is None:
        return now["allow"], now["rule"]
    allow = {k: [v for v in now["allow"].get(k, []) if v in old["allow"][k]] for k in old["allow"]}
    same = [body(r) for r in now["rule"]]
    return allow, now["rule"] + [r for r in old["rule"] if body(r) not in same]


def loosened() -> list[str]:
    old = committed()
    if old is None:
        return []
    try:
        now = tomllib.loads((ROOT / LIST).read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return ["the whole list"]
    rules = {r["id"]: body(r) for r in now.get("rule", [])}
    out = [f"rule {r['id']}" for r in old["rule"] if rules.get(r["id"]) != body(r)]
    for k, v in now.get("allow", {}).items():
        out += [f"allowing {k} {x}" for x in v if x not in old["allow"].get(k, [])]
    return out


CHECKS = {
    "skill": new_skill,
    "models": bad_model,
    "creative-write": creative_write,
    "picked": not_picked,
    "stretch": stretched,
    "skip": skipped,
    "sites": refused_site,
    "clean-room": clean_room,
    "push": bad_push,
    "spend": spends,
    "loosen": loosens,
    "proved": unproved,
}


def matches(call: Call, rule: dict) -> str:
    """A rule that needs no code: tools, and a text or path to refuse. For Bash, the words of what is run."""
    if not re.fullmatch(rule["tools"], call.tool) or call.target.endswith(LIST):
        return ""
    if "path" in rule and not any(re.search(rule["path"], w) for w in call.writes + [call.target]):
        return ""
    if "text" not in rule:
        return "that path is on the no list."
    if call.commands:
        text = "\n".join(" ".join(c.args) for c in call.commands if c.prog not in READERS)
    else:
        text = call.new or json.dumps({k: v for k, v in call.data.items() if k != "old_string"}, ensure_ascii=False)
    hit = re.search(rule["text"], text)
    return f'"{hit[0].strip()}" is on the no list.' if hit else ""


def broken(call: Call, allow: dict, rule: dict) -> str:
    if rule.get("who") == "session" and call.raw.get("agent_id"):
        return ""
    if rule.get("check") == "stop":
        return ""
    return CHECKS[rule["check"]](call, allow) if "check" in rule else matches(call, rule)


def before(raw: dict) -> int:
    allow, rules = load()
    call, asks = Call(raw), []
    for rule in rules:
        if why := broken(call, allow, rule):
            if rule["answer"] == "no":
                print(f"NO: {rule['says']}\n{why}\nRule {rule['id']} in {LIST}.", file=sys.stderr)
                return 2
            asks.append(f"{rule['says']} {why}")
    if asks:
        out = {"hookEventName": "PreToolUse", "permissionDecision": "ask", "permissionDecisionReason": " ".join(asks)}
        print(json.dumps({"hookSpecificOutput": out}))
    return 0


# --- the end of a turn -------------------------------------------------------------------------------------------


def entries(transcript: str) -> list[dict]:
    out = []
    path = Path(transcript).expanduser() if transcript else None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines() if path and path.exists() else []:
        try:
            out.append(json.loads(line, strict=False))
        except ValueError:
            continue
    return out


def owner_text(entry: dict) -> str:
    """What the owner typed in this entry. Automated events are not from a human and return nothing."""
    note = entry.get("attachment") or {}
    if entry.get("type") == "user" and (entry.get("origin") or {}).get("kind") == "human":
        content = (entry.get("message") or {}).get("content")
    elif note.get("type") == "queued_command" and (note.get("origin") or {}).get("kind") == "human":
        content = note.get("prompt")
    else:
        return ""
    if isinstance(content, str):
        return content.strip()
    return "\n".join(b.get("text", "") for b in content or [] if b.get("type") == "text").strip()


def asks_for_rule(text: str) -> bool:
    return any(ASKS_FOR_RULE.search(s) and not ONLY_ASKS.match(s) for s in re.split(r"(?<=[.?!])\s+|\n", text))


def plain(text: str) -> str:
    return " ".join(re.sub(r"[*`>|]|^\s*[-\d.]+\s", "", text, flags=re.M).split())


def rule_lines(text: str) -> set[str]:
    return {plain(m[1] if (m := re.match(r'says = "(.*)"$', x)) else x) for x in text.splitlines()}


def rule_owed(raw: dict, since: str) -> str:
    """If the owner asked for a rule since the last finished turn: is a new line written, and is it in the reply?"""
    log = entries(raw.get("transcript_path", ""))
    if not since:
        first = max((i for i, e in enumerate(log) if e.get("type") == "user" and owner_text(e)), default=len(log))
        log = log[first:]
    asked = [e for e in log if e.get("timestamp", "") > since and asks_for_rule(owner_text(e))]
    if not asked:
        return ""
    at = asked[0]["timestamp"]
    commit = git("rev-list", "-1", f"--before={at}", "HEAD").strip()
    new = set()
    for f in ("CLAUDE.md", LIST):
        old = git("show", f"{commit}:{f}") if commit else ""
        new |= rule_lines((ROOT / f).read_text(encoding="utf-8")) - rule_lines(old)
    new = {x for x in new if len(x) >= 25}
    if not new:
        return "The owner asked for a rule and no new line is in CLAUDE.md or the strict list."
    if not any(x in plain(raw.get("last_assistant_message") or "") for x in new):
        return "The owner asked for a rule. Put its new line, copied from the file, in the reply."
    return ""


def end(raw: dict) -> int:
    memory = Path(tempfile.gettempdir()) / f"strict-rules-{raw.get('session_id', 'x')}.json"
    state = json.loads(memory.read_text()) if memory.exists() else {}
    said, rule_id = Call({"tool_name": "Reply", "tool_input": {"text": raw.get("last_assistant_message") or ""}}), ""
    allow, rules = load()
    if why := rule_owed(raw, state.get("since", "")):
        rule_id = "a-rule-asked-for-is-added-and-shown"
    for rule in rules if not why else []:
        if "tools" in rule and (hit := matches(said, rule)):
            why, rule_id = f"{rule['says']} {hit}", rule["id"]
            break
    tries = state.get("tries", 0) + 1 if raw.get("stop_hook_active") else 1
    if why and tries <= 3:  # a reply that cannot meet the rule must not hold the session for ever
        memory.write_text(json.dumps(state | {"tries": tries}))
        print(f"NO: {why}\nRule {rule_id} in {LIST}.", file=sys.stderr)
        return 2
    now = datetime.now(UTC)
    memory.write_text(json.dumps({"since": now.strftime("%Y-%m-%dT%H:%M:%S.%fZ")}))
    return 0


def main() -> int:
    raw = json.load(sys.stdin)
    return end(raw) if raw.get("hook_event_name") == "Stop" else before(raw)


if __name__ == "__main__":
    sys.exit(main())
