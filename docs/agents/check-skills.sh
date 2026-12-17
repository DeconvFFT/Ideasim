#!/usr/bin/env bash
# Checks that Matt Pocock's skills, the routing guide and the coordinator agent are installed and load.
# Run from the repo root: bash docs/agents/check-skills.sh   (ends with PASS or FAIL)
set -euo pipefail
MATT=".claude/skills" AGENT=".claude/agents/coordinator.md" GUIDE="docs/agents" PSTACK=".claude/pstack" python3 - "$@" <<'PY'
import hashlib, os, re, sys

MATT, AGENT, GUIDE, PSTACK = (os.environ[k] for k in ("MATT", "AGENT", "GUIDE", "PSTACK"))
USER = "ask-matt grill-with-docs triage improve-codebase-architecture setup-matt-pocock-skills to-spec to-tickets implement implement-spec wayfinder retro grill-me handoff teach to-questionnaire wait-what".split()
MODEL = "prototype diagnosing-bugs research tdd domain-modeling codebase-design code-review pr wizard grilling writing-for-agents".split()
PSTACK_NAMES = "reframe architect benchmark-checklist how why interrogate arena statechart figure-it-out poteto-mode principle-attack-the-premise principle-prove-it-works unslop ketchup recall no-comments tdd teach".split()
fails, warns = [], []

def front(path):
    text = open(path, encoding="utf-8").read()
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return None
    out, key = {}, None
    for line in m.group(1).splitlines():
        kv = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if kv:
            key, val = kv.group(1), kv.group(2).strip()
            out[key] = val.strip("\"'")
        elif key and line.startswith((" ", "\t")):
            out[key] = (out[key] + " " + line.strip()).strip()
    return out

# 1. Every skill is present, unchanged, and its frontmatter loads.
manifest = os.path.join(GUIDE, "mattpocock.sha256")
listed = set()
for line in open(manifest, encoding="utf-8"):
    digest, rel = line.rstrip("\n").split("  ", 1)
    listed.add(rel)
    p = os.path.join(MATT, rel)
    if not os.path.isfile(p):
        fails.append("missing file %s" % p)
    elif hashlib.sha256(open(p, "rb").read()).hexdigest() != digest:
        fails.append("changed file %s (sha256 differs from upstream 0cf239c)" % p)
for name in USER + MODEL:
    d = os.path.join(MATT, name)
    for root, _, files in os.walk(d):
        for f in files:
            rel = os.path.relpath(os.path.join(root, f), MATT)
            if rel not in listed and f != "LICENSE":
                fails.append("file not in the manifest: %s" % os.path.join(MATT, rel))
    fm = front(os.path.join(d, "SKILL.md")) if os.path.isfile(os.path.join(d, "SKILL.md")) else None
    if fm is None:
        fails.append("%s: no SKILL.md with frontmatter" % name)
        continue
    if fm.get("name") != name:
        fails.append("%s: frontmatter name is %r" % (name, fm.get("name")))
    desc = fm.get("description", "")
    if not desc or len(desc) > 1536:
        fails.append("%s: description is empty or over 1536 characters (%d)" % (name, len(desc)))
    user = fm.get("disable-model-invocation", "").lower() == "true"
    if user != (name in USER):
        fails.append("%s: should be %s-invoked" % (name, "user" if name in USER else "model"))

# 2. No two skills share a name, and the model-invoked descriptions fit the listing budget.
names, budget = {}, 0
for base in sorted({".claude/skills", MATT}):
    if not os.path.isdir(base):
        continue
    for d in sorted(os.listdir(base)):
        sk = os.path.join(base, d, "SKILL.md")
        if not os.path.isfile(sk):
            continue
        fm = front(sk) or {}
        n = fm.get("name", d)
        if n in names and names[n] != sk:
            fails.append("two skills named %s: %s and %s" % (n, names[n], sk))
        names[n] = sk
        if base == ".claude/skills" and fm.get("disable-model-invocation", "").lower() != "true":
            budget += len(fm.get("description", "")) + len(fm.get("when_to_use", ""))
if budget > 8000:
    warns.append("model-invoked skill descriptions total %d characters; Claude Code shortens them past about 1%% of the context window" % budget)

# 3. The coordinator agent and the guide docs exist and are filled in.
fm = front(AGENT) if os.path.isfile(AGENT) else None
if not fm or fm.get("name") != "coordinator" or not fm.get("description"):
    fails.append("coordinator agent missing or its frontmatter is wrong: %s" % AGENT)
for f in ("skills.md", "north-star.md", "issue-tracker.md", "triage-labels.md", "domain.md"):
    p = os.path.join(GUIDE, f)
    if not os.path.isfile(p):
        fails.append("missing %s" % p)
    elif "{{" in open(p, encoding="utf-8").read():
        fails.append("%s still has a {{placeholder}}" % p)
claude = open("CLAUDE.md", encoding="utf-8").read() if os.path.isfile("CLAUDE.md") else ""
if os.path.join(GUIDE, "skills.md") not in claude:
    fails.append("CLAUDE.md does not point to %s/skills.md" % GUIDE)

# 4. Every skill the routing table names exists.
table = open(os.path.join(GUIDE, "skills.md"), encoding="utf-8").read()
missing_p = []
for n in sorted(set(re.findall(r"\*\*([a-z0-9-]+)\*\*", table))):
    if n in USER + MODEL or n in ("coordinator", "humanize"):
        continue  # humanize is optional; the table says to skip to unslop
    if n in PSTACK_NAMES:
        if PSTACK and not os.path.isfile(os.path.join(PSTACK, "skills", n, "SKILL.md")):
            missing_p.append(n)
    elif n not in names and not os.path.isfile(os.path.join("skills", n, "SKILL.md")):
        warns.append("routing table names %s, which is not installed here (the table says what to use instead)" % n)
if missing_p:
    warns.append("pstack is not installed under %s yet: %d skills the table names are missing; sessions use the Matt skill on the same row" % (PSTACK, len(missing_p)))

for w in warns:
    print("WARN", w)
for f in fails:
    print("FAIL", f)
print("model-invoked description characters in .claude/skills: %d" % budget)
print("%d Matt Pocock skills (%d model-invoked, %d user-invoked), coordinator agent, %d guide docs" % (len(USER + MODEL), len(MODEL), len(USER), 5))
print("FAIL" if fails else "PASS")
sys.exit(1 if fails else 0)
PY
