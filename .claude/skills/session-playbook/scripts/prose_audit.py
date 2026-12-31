#!/usr/bin/env python3
"""Step 1 of the prose audit (reference/prose-audit.md): inventory agent-facing text.

Usage: prose_audit.py [REPO] [--json] [--plan] [--out FILE]
Lists every agent-facing text file (CLAUDE.md, AGENTS.md, CONTEXT.md, skills, agents, rules,
commands) with bytes, estimated tokens (bytes / 4), lines and rule-like lines, largest first.
Skill folders' research/ notes are skipped (agents read them only on purpose).
--plan prints the ablation plan to fill in (step 3). --out FILE writes the report as Markdown
(the only write). Exit 0, or 2 on usage error.
"""
from __future__ import annotations

import json
import os
import re
import stat
import sys

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".next", "research"}
GUIDES = {"CLAUDE.md", "AGENTS.md", "CONTEXT.md", "GEMINI.md", ".cursorrules", "CLAUDE.local.md"}
RULE = re.compile(r"\b(never|always|must|do not|don't|only|required?|forbidden|ask first)\b", re.I)
ENFORCEABLE_HINT = re.compile(r"\b(import|type|types|lint|format|test|tests|comment|comments|commit|branch|file name|path|"
                              r"directory|folder|dependency|dependencies|version|em dash|semicolon|line length|naming)\b", re.I)

PLAN = """# Prose ablation plan (fill in before any run)

Pre-registered: write and commit this file before the first run. Do not edit it after.

- Text under test: <files and bytes>
- Task set (frozen): <3 to 10 real past tasks with known good outcomes, ids or paths>
- Conditions:
  - A full: all text under test present
  - B domain-only: <which parts stay>
  - C minimal: owner rules only
- Replicates: 3 per condition per task, fresh session each, same model and effort: <model, effort>
- Rubric (binary criteria, scored by a separate judge who sees no condition labels): <criteria>
- Probe tests that run: <commands>
- Prune rule: drop the larger text set unless its median beats the smaller by at least <2> rubric points
- Leak check: from each transcript, list the files the agent opened. A run that read removed text another way is invalid.
- Result table: condition | task | replicate | score | probes | files opened | valid
- Decision and date: <filled after the runs>
"""


def walk(root):
    for d, dirs, fs in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
        for f in sorted(fs):
            yield os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/")


def is_agent_text(rel, skill_roots):
    base = rel.rsplit("/", 1)[-1]
    if base in GUIDES:
        return True
    if re.match(r"(.*/)?\.(claude|cursor)/(skills|agents|rules|commands)/.+\.(md|mdc)$", rel):
        return True
    return rel.endswith(".md") and any(rel.startswith(r + "/") or rel == r + "/SKILL.md" for r in skill_roots)


def read(path):
    try:
        if not stat.S_ISREG(os.stat(path).st_mode):
            return ""
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read(2_000_000)
    except OSError:
        return ""


def audit(root):
    files = list(walk(root))
    skill_roots = {f.rsplit("/", 1)[0] for f in files if f.endswith("/SKILL.md")}
    items = []
    for rel in files:
        if not is_agent_text(rel, skill_roots):
            continue
        text = read(os.path.join(root, rel))
        rules = []
        fence = False
        for i, line in enumerate(text.splitlines(), 1):
            if re.match(r"^\s*(```|~~~)", line):
                fence = not fence
                continue
            s = line.strip()
            if not fence and RULE.search(s):
                rules.append({"line": i, "text": s[:200], "maybe_enforceable": bool(ENFORCEABLE_HINT.search(s))})
        b = len(text.encode("utf-8"))
        items.append({"file": rel, "bytes": b, "tokens_est": (b + 3) // 4, "lines": text.count("\n") + (1 if text and not text.endswith("\n") else 0),
                      "rule_lines": len(rules), "maybe_enforceable": sum(r["maybe_enforceable"] for r in rules), "rules": rules})
    items.sort(key=lambda x: (-x["bytes"], x["file"]))
    total = sum(i["bytes"] for i in items)
    return {"repo": os.path.abspath(root), "files": len(items), "bytes": total, "tokens_est": (total + 3) // 4,
            "rule_lines": sum(i["rule_lines"] for i in items), "maybe_enforceable": sum(i["maybe_enforceable"] for i in items),
            "items": items}


def render(rep, md=False):
    out = []
    if md:
        out += [f"# Prose inventory: {rep['repo']}", "",
                f"{rep['files']} files, {rep['bytes']} bytes (about {rep['tokens_est']} tokens), {rep['rule_lines']} rule-like lines, "
                f"{rep['maybe_enforceable']} of them possibly enforceable by a check.", "",
                "Classify each rule line: restates code (delete), enforceable (convert with correct.md, then delete), judgment (keep, concise).", "",
                "| file | bytes | tokens | lines | rule lines | maybe enforceable | class | action |", "|---|---|---|---|---|---|---|---|"]
        out += [f"| {i['file']} | {i['bytes']} | {i['tokens_est']} | {i['lines']} | {i['rule_lines']} | {i['maybe_enforceable']} |  |  |" for i in rep["items"]]
        out += ["", "## Rule-like lines", ""]
        for i in rep["items"]:
            for r in i["rules"]:
                tag = " (maybe enforceable)" if r["maybe_enforceable"] else ""
                out.append(f"- {i['file']}:{r['line']}{tag}: {r['text'].replace('|', '/')}")
        return "\n".join(out) + "\n"
    out.append(f"Prose audit: {rep['repo']}: {rep['files']} files, {rep['bytes']} bytes (~{rep['tokens_est']} tokens), "
               f"{rep['rule_lines']} rule-like lines, {rep['maybe_enforceable']} maybe enforceable")
    for i in rep["items"]:
        out.append(f"{i['bytes']:>8}  {i['rule_lines']:>4} rules  {i['maybe_enforceable']:>3} enf  {i['file']}")
    return "\n".join(out)


def main(argv):
    args, flags, out = [], set(), None
    it = iter(argv)
    for a in it:
        if a == "--out":
            out = next(it, None)
            if out is None or out.startswith("--"):
                print(__doc__, file=sys.stderr)
                return 2
        elif a.startswith("--"):
            flags.add(a)
        else:
            args.append(a)
    if len(args) > 1 or flags - {"--json", "--plan"}:
        print(__doc__, file=sys.stderr)
        return 2
    if "--plan" in flags and not args:
        print(PLAN, end="")
        return 0
    root = args[0] if args else "."
    if not os.path.isdir(root):
        print(f"not a directory: {root}", file=sys.stderr)
        return 2
    rep = audit(root)
    print(json.dumps(rep, indent=2) if "--json" in flags else render(rep))
    if "--plan" in flags:
        print()
        print(PLAN, end="")
    if out:
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(render(rep, md=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
