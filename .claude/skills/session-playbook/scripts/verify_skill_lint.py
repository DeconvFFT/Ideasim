#!/usr/bin/env python3
"""Lint a repo's verify skill and feature map (reference/verification.md).

Usage: verify_skill_lint.py [REPO] [--json]
Checks every .claude/skills/verify-*/ in REPO. Reads files only and changes nothing.
Exit 0 when there are no errors, 1 when there is any error or no verify skill, 2 on usage error.

Errors: a template placeholder left in (FILL: or FILL-), a frontmatter name that is not the folder's name, missing SKILL.md frontmatter (name, description),
a missing, repeated, empty (headings alone count as empty) or out-of-order section (Launch, Doctor, Drive, Evidence, Cleanup, Helpers
as H2s), no features/README.md, a feature file (features/ and its subfolders) whose H2s are not
exactly Sub-features, How to get to it (user POV), Driving it with <harness>, Gotchas in that order
or that has an empty one, a feature file missing from the index, an index link that does not
resolve, a scripts/ path named in SKILL.md that does not exist, a file under scripts/ (any depth)
that is not executable (names starting with _ and data files aside).
Warnings: no line, outside code fences, starting "Proven end to end on YYYY-MM-DD" (the record of a real run).
"""
from __future__ import annotations

import json
import os
import re
import stat
import sys

SECTIONS = ["Launch", "Doctor", "Drive", "Evidence", "Cleanup", "Helpers"]
FEATURE_H2 = [r"Sub-features", r"How to get to it \(user POV\)", r"Driving it with \S.*", r"Gotchas"]
DATA_EXT = (".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".csv", ".pyc")
FEATURE_NAMES = ["Sub-features", "How to get to it (user POV)", "Driving it with <harness>", "Gotchas"]
PLACEHOLDER = re.compile(r"\bFILL[:-]")
PROVEN = re.compile(r"(?im)^\W*proven end to end on \d{4}-\d{2}-\d{2}")
HEADING = re.compile(r"^(#{1,6})[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$")
LINK = re.compile(r"\]\(\s*<?\s*([^)>#\s]+?\.md)\s*>?(?:#[^)]*)?\s*\)|^\s*\[[^\]]+\]:\s*<?([^\s>#]+?\.md)>?", re.M)


def read(path):
    try:
        if not stat.S_ISREG(os.stat(path).st_mode):
            return None
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read(1_000_000)
    except OSError:
        return None


def blocks(text):
    """[(level, title, body)] for headings outside fenced code; body runs to the next heading of any level <= 2."""
    out, fence = [], False
    for line in text.splitlines():
        if re.match(r"^\s*(```|~~~)", line):
            fence = not fence
        m = None if fence else HEADING.match(line)
        if m and len(m.group(1)) <= 2:
            out.append([len(m.group(1)), re.sub(r"\s+", " ", m.group(2)).strip(), []])
        elif out:
            out[-1][2].append(line)
    return [(lv, t, "\n".join(l for l in b if not HEADING.match(l)).strip()) for lv, t, b in out]


def unfenced(text):
    out, fence = [], False
    for line in text.splitlines():
        if re.match(r"^\s*(```|~~~)", line):
            fence = not fence
            continue
        if not fence:
            out.append(line)
    return "\n".join(out)


def h2s(text):
    return [t for lv, t, _ in blocks(text) if lv == 2]


def section_body(text, title):
    return next((b for lv, t, b in blocks(text) if lv == 2 and t == title), "")


def frontmatter(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}
    fm, key = {}, None
    for line in m.group(1).splitlines():
        kv = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
        if kv:
            key = kv.group(1)
            val = kv.group(2).strip()
            fm[key] = "" if val in (">", "|", ">-", "|-", ">+", "|+") else val.strip("\"'")
        elif key and line.startswith((" ", "\t")) and line.strip():  # a YAML block or folded value
            fm[key] = (fm[key] + " " + line.strip()).strip()
    return fm


def placeholders(d, rel):
    errs = []
    for dp, dn, fs in os.walk(d):
        for f in sorted(fs):
            if not f.endswith(".md"):
                continue
            text = read(os.path.join(dp, f)) or ""
            for i, line in enumerate(text.splitlines(), 1):
                if PLACEHOLDER.search(line):
                    errs.append(f"{rel}/{os.path.relpath(os.path.join(dp, f), d)}:{i}: template placeholder left in: {line.strip()[:80]}")
                    break
    return errs


def lint_skill(d, rel):
    errs, warns = [], []
    skill = read(os.path.join(d, "SKILL.md"))
    if skill is None:
        return [f"{rel}/SKILL.md: missing"], warns
    fm = frontmatter(skill)
    for key in ("name", "description"):
        if not fm.get(key):
            errs.append(f"{rel}/SKILL.md: frontmatter has no {key}")
    if fm.get("name") and fm["name"] != os.path.basename(d.rstrip(os.sep)):
        errs.append(f"{rel}/SKILL.md: name '{fm['name']}' is not the folder name '{os.path.basename(d.rstrip(os.sep))}'")
    for ref in sorted(set(re.findall(r"(?<![\w/.-])(scripts/[A-Za-z0-9_][\w./-]*[A-Za-z0-9_])", unfenced(skill)))):
        if not os.path.exists(os.path.join(d, ref)) and "FILL" not in ref:
            errs.append(f"{rel}/SKILL.md: names {ref}, which does not exist")
    errs += placeholders(d, rel)
    heads = h2s(skill)
    pos = []
    for s in SECTIONS:
        if heads.count(s) > 1:
            errs.append(f"{rel}/SKILL.md: '## {s}' appears {heads.count(s)} times")
        if s in heads:
            pos.append(heads.index(s))
        else:
            errs.append(f"{rel}/SKILL.md: no '## {s}' section")
    if len(pos) == len(SECTIONS) and pos != sorted(pos):
        errs.append(f"{rel}/SKILL.md: sections out of order (want {', '.join(SECTIONS)})")
    for s in SECTIONS:
        if s in heads and not section_body(skill, s):
            errs.append(f"{rel}/SKILL.md: '## {s}' is empty")
    if not PROVEN.search(unfenced(skill)):
        warns.append(f"{rel}/SKILL.md: no line starting 'Proven end to end on YYYY-MM-DD'; until a real run is recorded the skill is a draft")

    fdir = os.path.join(d, "features")
    index = read(os.path.join(fdir, "README.md"))
    if index is None:
        errs.append(f"{rel}/features/README.md: missing (the feature map index)")
        feats = []
    else:
        feats = sorted(os.path.relpath(os.path.join(dp, f), fdir).replace(os.sep, "/")
                       for dp, dn, fs in os.walk(fdir) for f in fs if f.endswith(".md") and f != "README.md")  # READMEs are indexes
        if not feats:
            errs.append(f"{rel}/features: no feature files")
        links = set()
        for m in LINK.finditer(index):
            raw = m.group(1) or m.group(2)
            if re.match(r"^[a-z]+://", raw):
                continue
            target = os.path.normpath(os.path.join(fdir, raw))
            if not os.path.isfile(target):
                errs.append(f"{rel}/features/README.md: link {raw} does not resolve")
            else:
                links.add(os.path.relpath(target, fdir).replace(os.sep, "/"))
        for f in feats:
            if f not in links:
                errs.append(f"{rel}/features/README.md: {f} is not linked from the index")
    for f in feats:
        text = read(os.path.join(fdir, f)) or ""
        heads = h2s(text)
        ok = len(heads) == len(FEATURE_H2) and all(re.fullmatch(p, h) for p, h in zip(FEATURE_H2, heads))
        if not ok:
            errs.append(f"{rel}/features/{f}: H2s are {heads}, want exactly {FEATURE_NAMES} in that order")
        else:
            for lv, t, body in blocks(text):
                if lv == 2 and not body:
                    errs.append(f"{rel}/features/{f}: '## {t}' is empty")

    sdir = os.path.join(d, "scripts")
    for dp, dn, fs in os.walk(sdir):
        dn[:] = [x for x in dn if not x.startswith((".", "_"))]
        for f in sorted(fs):
            p = os.path.join(dp, f)
            if os.path.isfile(p) and not f.startswith((".", "_")) and not f.endswith(DATA_EXT) and not os.access(p, os.X_OK):
                errs.append(f"{rel}/{os.path.relpath(p, d)}: not executable")
    return errs, warns


def lint(root):
    base = os.path.join(root, ".claude", "skills")
    found = sorted(n for n in (os.listdir(base) if os.path.isdir(base) else []) if n.startswith("verify-")
                   and os.path.isdir(os.path.join(base, n)))
    rep = {"repo": os.path.abspath(root), "skills": [], "errors": [], "warnings": []}
    if not found:
        rep["errors"].append("no .claude/skills/verify-<app>/ (create one from templates/verify-skill)")
    for n in found:
        e, w = lint_skill(os.path.join(base, n), f".claude/skills/{n}")
        rep["skills"].append(n)
        rep["errors"] += e
        rep["warnings"] += w
    return rep


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    flags = {a for a in argv if a.startswith("--")}
    if len(args) > 1 or flags - {"--json"}:
        print(__doc__, file=sys.stderr)
        return 2
    root = args[0] if args else "."
    if not os.path.isdir(root):
        print(f"not a directory: {root}", file=sys.stderr)
        return 2
    rep = lint(root)
    if "--json" in flags:
        print(json.dumps(rep, indent=2))
    else:
        for e in rep["errors"]:
            print(f"ERROR {e}")
        for w in rep["warnings"]:
            print(f"WARN  {w}")
        print(f"verify-skill-lint: {len(rep['errors'])} errors, {len(rep['warnings'])} warnings ({', '.join(rep['skills']) or 'no verify skill'})")
    return 1 if rep["errors"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
