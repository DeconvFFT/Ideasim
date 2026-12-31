#!/usr/bin/env python3
"""Install the ui-smells skill into a repo that uses the shared agent setup.

Usage: python3 install.py --repo PATH [--ignore GLOB ...] [--no-hook REASON] [--dry-run]

Copies the skill to .claude/skills/ui-smells/ (without the reel screenshots), adds the routing row
and Repo skills entry to the skill guide, the Prove step and Periodic UI audit section to the
coordinator, the ui-smells-advisor agent, the advisor line, the PostToolUse hook, and an optional
.ui-smells-ignore. Use --no-hook when the repo's own guardrails fix the hook list (the reason is
recorded in .ui-smells-ignore so check.py --repo accepts it). Safe to run twice: each edit is skipped if it is already there.
Exit 1 if a file it needs to edit is missing or has an unexpected shape.
"""
import argparse
import json
import os
import shutil
import sys

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = os.path.join(SKILL, "templates")
HOOK_CMD = 'python3 "${CLAUDE_PROJECT_DIR}/.claude/skills/ui-smells/scripts/scan.py" --hook'


def template_block(name, after_marker):
    text = open(os.path.join(T, name), encoding="utf-8").read()
    i = text.index(after_marker) + len(after_marker)
    return text[i:]


def first_existing(repo, rels):
    for r in rels:
        if os.path.isfile(os.path.join(repo, r)):
            return r
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--ignore", action="append", default=[], help="glob for .ui-smells-ignore")
    ap.add_argument("--no-hook", metavar="REASON", help="skip the PostToolUse hook and record why")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    repo = os.path.abspath(a.repo)
    done, errors = [], []

    def write(rel, text):
        if not a.dry_run:
            path = os.path.join(repo, rel)
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        done.append(rel)

    guide = first_existing(repo, ["docs/agents/skills.md", ".claude/agent-skills/skills.md"])
    # the ignore file sits at the root unless the repo keeps its agent files under .claude/
    ign_rel = ".ui-smells-ignore"
    if not os.path.isfile(os.path.join(repo, ign_rel)) and (guide or "").startswith(".claude/"):
        ign_rel = ".claude/ui-smells-ignore"
    ipath = os.path.join(repo, ign_rel)
    hook_off = bool(a.no_hook) or (os.path.isfile(ipath) and any(
        l.startswith("# hook off: ") for l in open(ipath, encoding="utf-8")))
    audit_rel = os.path.join(os.path.dirname(guide), "ui-smells-audit.md") if guide else "docs/agents/ui-smells-audit.md"

    def adapt(text):
        text = text.replace("docs/agents/ui-smells-audit.md", audit_rel)
        if hook_off:
            text = text.replace("The PostToolUse hook already reports smells per file as you edit; don't ignore its messages.",
                                "This repo has no ui-smells edit hook (reason in `" + ign_rel + "`), so run the scan yourself before saying done.")
            text = text.replace(" Its hook already flags smells in each UI file you edit", " This repo has no ui-smells edit hook, so run the scan yourself")
            text = text.replace(" with a scanner, a hook and a fresh-context review", " with a scanner and a fresh-context review")
        return text

    # 1. the skill itself
    dest = os.path.join(repo, ".claude", "skills", "ui-smells")
    if not a.dry_run:
        if os.path.isdir(dest):
            shutil.rmtree(dest)
        shutil.copytree(SKILL, dest, ignore=lambda d, names: [n for n in names if n == "__pycache__"
                        or (os.path.basename(d) == "proof" and n == "reel")])
    done.append(".claude/skills/ui-smells/")

    # 2. skill guide
    row_text = adapt(open(os.path.join(T, "skills-guide-row.md"), encoding="utf-8").read())
    row = next(l for l in row_text.splitlines() if l.startswith("| You changed UI"))
    entry = next(l for l in row_text.splitlines() if l.startswith("- `ui-smells`"))
    if not guide:
        errors.append("no skill guide (docs/agents/skills.md or .claude/agent-skills/skills.md)")
    else:
        g = open(os.path.join(repo, guide), encoding="utf-8").read()
        if "**ui-smells**" in g:
            g = "\n".join(row if l.startswith("| You changed UI") else l for l in g.splitlines()) + "\n"
        else:
            lines = g.splitlines()
            at = next((i for i, l in enumerate(lines) if l.startswith("| Before saying done")), None)
            if at is None:
                errors.append("%s: no 'Before saying done' row" % guide)
            else:
                lines.insert(at + 1, row)
                g = "\n".join(lines) + "\n"
        if "- `ui-smells`" in g:
            g = "\n".join(entry if l.startswith("- `ui-smells`") else l for l in g.splitlines()) + "\n"
        else:
            lines = g.splitlines()
            at = next((i for i, l in enumerate(lines) if l.strip() == "## Repo skills"), None)
            if at is None:
                errors.append("%s: no '## Repo skills' section" % guide)
            else:
                j = at + 1
                while j < len(lines) and (not lines[j].strip() or lines[j].startswith("- ")):
                    j += 1
                while j > at + 1 and not lines[j - 1].strip():
                    j -= 1
                lines.insert(j, entry)
                g = "\n".join(lines) + "\n"
        write(guide, g)

    # 3. coordinator
    coord = first_existing(repo, [".claude/agents/coordinator.md", "docs/agents/coordinator.md"])
    ct = adapt(open(os.path.join(T, "coordinator-lines.md"), encoding="utf-8").read())
    prove = next(l for l in ct.splitlines() if l.strip().startswith("If the change touched UI"))
    periodic = ct[ct.index("## Periodic UI audit"):].strip()
    if not coord:
        errors.append("no coordinator agent")
    else:
        c = open(os.path.join(repo, coord), encoding="utf-8").read()
        lines = c.splitlines()
        if "ui-smells audit first" in c:
            lines = [prove if "ui-smells audit first" in l else l for l in lines]
        else:
            at = next((i for i, l in enumerate(lines) if l.startswith("4. **Prove.**")), None)
            if at is None:
                errors.append("%s: no '4. **Prove.**' step" % coord)
            else:
                lines.insert(at + 1, prove)
        if "## Periodic UI audit" in c:
            i = lines.index("## Periodic UI audit")
            j = next((k for k in range(i + 1, len(lines)) if lines[k].startswith("## ")), len(lines))
            while j > i + 1 and not lines[j - 1].strip():
                j -= 1
            lines[i:j] = periodic.splitlines()
        else:
            at = next((i for i, l in enumerate(lines) if l.strip() == "## Getting better"), None)
            if at is None:
                lines += ["", periodic]
            else:
                lines[at:at] = periodic.splitlines() + [""]
        write(coord, "\n".join(lines) + "\n")

    # 4. the periodic advisor agent
    write(".claude/agents/ui-smells-advisor.md", adapt(open(os.path.join(T, "ui-smells-advisor.md"), encoding="utf-8").read()))

    # 5. advisor line, where an advisor exists
    adv = ".claude/agents/advisor.md"
    if os.path.isfile(os.path.join(repo, adv)):
        t = open(os.path.join(repo, adv), encoding="utf-8").read()
        line = next(l for l in open(os.path.join(T, "advisor-line.md"), encoding="utf-8").read().splitlines()
                    if l.startswith("If the plan or wave touched UI"))
        if "ui-smells audit ran" not in t:
            marker = "Flag anything that breaks an owner rule."
            t = t.replace(marker, marker + "\n\n" + line, 1) if marker in t else t.rstrip("\n") + "\n\n" + line + "\n"
            write(adv, t)

    # 6. PostToolUse hook
    sp = os.path.join(repo, ".claude", "settings.json")
    settings = {}
    if os.path.isfile(sp):
        try:
            settings = json.load(open(sp, encoding="utf-8"))
        except ValueError as e:
            errors.append(".claude/settings.json is not valid JSON: %s" % e)
            settings = None
    if hook_off:
        settings = None
    if settings is not None and HOOK_CMD not in json.dumps(settings).replace("\\\"", '"'):
        post = settings.setdefault("hooks", {}).setdefault("PostToolUse", [])
        post.append({"matcher": "Edit|Write|MultiEdit",
                     "hooks": [{"type": "command", "command": HOOK_CMD, "timeout": 10}]})
        write(".claude/settings.json", json.dumps(settings, indent=2) + "\n")

    # 7. ignore file
    if a.no_hook:
        a.ignore = ["# hook off: " + " ".join(a.no_hook.split())] + a.ignore
    if a.ignore:
        ip = ipath
        have = open(ip, encoding="utf-8").read().splitlines() if os.path.isfile(ip) else [
            "# Paths ui-smells never scans: things the person using the product never sees. One glob per line."]
        add = [g for g in a.ignore if g not in have]
        if add:
            write(ign_rel, "\n".join(have + add) + "\n")

    for d in done:
        print(("would write " if a.dry_run else "wrote ") + d)
    for e in errors:
        print("ERROR " + e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
