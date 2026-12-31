#!/usr/bin/env python3
"""Scaffold an ICM workspace (reference/icm.md) from the vendored templates in templates/icm/.

Usage: icm_scaffold.py REPO WORKSPACE STAGE [STAGE ...] [--description TEXT] [--dry-run]
Names are lowercase-with-hyphens. Creates REPO/workspaces/WORKSPACE/ with CLAUDE.md, CONTEXT.md,
setup/questionnaire.md, shared/.gitkeep and stages/NN-STAGE/{CONTEXT.md,output/.gitkeep}.
Never overwrites: refuses if the workspace folder exists. Exit 0 ok, 1 refused, 2 usage.
Fill the [bracketed] parts, then run the repo's ICM check (tools/icm-okf-check.py --scaffold DIR) if it has one.
"""
from __future__ import annotations

import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TPL = os.path.join(HERE, "..", "templates", "icm")
NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def title(slug):
    return " ".join(w.capitalize() for w in slug.split("-"))


def tpl(name):
    with open(os.path.join(TPL, name), encoding="utf-8") as fh:
        return fh.read()


def plan(ws, stages, desc):
    dirs = [f"{i:02d}-{s}" for i, s in enumerate(stages, 1)]
    files = {}
    tree = "\n".join([f"{ws}/", "├── CLAUDE.md          (you are here)", "├── CONTEXT.md         (start here for task routing)",
                      "├── setup/             (onboarding questionnaire)", "├── stages/"]
                     + [f"│   {'└' if i == len(dirs) - 1 else '├'}── {d}/" for i, d in enumerate(dirs)]
                     + ["└── shared/            (cross-stage reference files)"])
    routing = "\n".join(f"| {title(s)} | `stages/{d}/CONTEXT.md` |" for s, d in zip(stages, dirs))
    load = "\n".join(f"| {title(s)} | `stages/{d}/CONTEXT.md` and the Inputs it lists | Other stages' files |" for s, d in zip(stages, dirs))
    files["CLAUDE.md"] = f"""# {title(ws)}

{desc}

## Folder Map

```
{tree}
```

## Triggers

| Keyword | Action |
|---------|--------|
| `setup` | Run onboarding questionnaire |
| `status` | Show pipeline completion for all stages |

## Routing

| Task | Go To |
|------|-------|
{routing}

## What to Load

| Task | Load These | Do NOT Load |
|------|-----------|-------------|
{load}

## Stage Handoffs

Each stage writes its output to its own `output/` folder. The next stage reads from there. If you edit an output file, the next stage picks up your edits.
"""
    task_rows = "\n".join(f"| {title(s)} | `stages/{d}/CONTEXT.md` | [What this stage does] |" for s, d in zip(stages, dirs))
    files["CONTEXT.md"] = f"""# {title(ws)}

{desc}

## Task Routing

| Task Type | Go To | Description |
|-----------|-------|-------------|
{task_rows}

## Shared Resources

| Resource | Location | Contains |
|----------|----------|----------|
| Shared files | `shared/` | [What cross-stage files live here] |
"""
    q = tpl("questionnaire-template.md")
    head, _, rest = q.partition("### Q1:")
    tail = rest[rest.index("---"):] if "---" in rest else ""
    files["setup/questionnaire.md"] = head + f"""### Q1: Who reads what this pipeline produces?
- Placeholder: `{{{{AUDIENCE}}}}`
- Files: `stages/{dirs[0]}/CONTEXT.md`
- Type: free text
- Default: The owner

""" + tail
    files["shared/.gitkeep"] = ""
    stage_t = tpl("stage-context-template.md")
    for i, (s, d) in enumerate(zip(stages, dirs)):
        body = stage_t.replace("# [Stage Name]", f"# {title(s)}", 1)
        if i == 0:
            body = body.replace("| Previous stage | `../0N-prev/output/artifact.md` | Full file | The artifact to work from |",
                                "| User | (the run brief, given at the start of the run) | Full brief | What this run is for |")
            body = body.replace("1. Read the input artifact from the previous stage", "1. Read the run brief")
        else:
            body = body.replace("`../0N-prev/output/artifact.md`", f"`../{dirs[i-1]}/output/[slug]-[artifact].md`")
        body = body.replace("| Reference | `references/example.md` | \"Relevant Section\" | What it provides |\n", "")
        cp = body.find("## Checkpoints")
        if cp != -1:
            body = body[:cp] + body[body.index("## Audit", cp):]
        if i == 0:
            body = body.replace("| Full brief | What this run is for |", "| Full brief | What this run is for; output is written for {{AUDIENCE}} |")
        files[f"stages/{d}/CONTEXT.md"] = body
        files[f"stages/{d}/output/.gitkeep"] = ""
    return files


MAX_STAGES = 12  # the workspace CONTEXT.md must stay small (ICM token and line limits)


def bad_description(d):
    """The checker wants one plain sentence: no newline, no em dash, no placeholder, no markdown lead."""
    if not d or "\n" in d or "\u2014" in d or "{{" in d or d[0] in "#|-*>`":
        return True
    return len(re.findall(r"[.!?](\s|$)", d)) > 1


def main(argv):
    desc = "[One sentence: what this workspace does.]"
    if "--description" in argv:
        i = argv.index("--description")
        if i + 1 >= len(argv):
            print(__doc__, file=sys.stderr); return 2
        desc = argv[i + 1].strip(); del argv[i:i + 2]
        if bad_description(desc):
            print("--description must be one plain sentence (no newline, em dash, {{ or markdown)", file=sys.stderr); return 2
    dry = "--dry-run" in argv
    argv = [a for a in argv if a != "--dry-run"]
    if len(argv) < 3 or any(a.startswith("--") for a in argv):
        print(__doc__, file=sys.stderr); return 2
    repo, ws, stages = argv[0], argv[1], argv[2:]
    bad = [n for n in [ws] + stages if not NAME.match(n)]
    if bad or len(set(stages)) != len(stages) or len(stages) > MAX_STAGES:
        print(f"names must be lowercase-with-hyphens and unique, at most {MAX_STAGES} stages: {bad or stages}", file=sys.stderr); return 2
    if not os.path.isdir(repo):
        print(f"not a directory: {repo}", file=sys.stderr); return 2
    root = os.path.join(repo, "workspaces", ws)
    if os.path.lexists(root):
        print(f"refused: {root} exists (never overwrites)", file=sys.stderr); return 1
    files = plan(ws, stages, desc)
    for rel in sorted(files):
        print(("would create " if dry else "create ") + os.path.join("workspaces", ws, rel))
    if dry:
        return 0
    parent = os.path.dirname(root)
    os.makedirs(parent, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix=f".{ws}.", dir=parent)  # build aside, then rename: no half-built workspace
    try:
        for rel, text in files.items():
            path = os.path.join(tmp, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        os.chmod(tmp, 0o755)
        os.rename(tmp, root)
    except OSError:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
