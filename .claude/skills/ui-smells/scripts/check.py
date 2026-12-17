#!/usr/bin/env python3
"""Verify the ui-smells skill. Exit 0 only if every check passes.

  python3 scripts/check.py              check the skill folder itself
  python3 scripts/check.py --repo PATH  also check a repo's wiring (skill copy, guide row, hook, agents)

Checks:
 1. Recall: every `expect: <rule>` tag in tests/fixtures/slop* and the other tagged fixtures is found on its line.
 2. Coverage: every scanner rule has at least one tagged fixture.
 3. Precision: tests/fixtures/clean* produce zero findings (smells and hints), and a waiver silences its line.
 4. Hook: --hook prints valid PostToolUse JSON for a smelly file, prints nothing for a clean one, exits 0 on bad input.
 5. Speed: scanning the fixtures takes under 2 seconds.
 6. Frontmatter: SKILL.md has name and description; MANIFEST.sha256 matches every listed file.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
FIX = os.path.join(SKILL, "tests", "fixtures")
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import scan  # noqa: E402

fails = []


def check(ok, msg):
    print(("PASS " if ok else "FAIL ") + msg)
    if not ok:
        fails.append(msg)


def tagged():
    expected, file_expected, files = {}, {}, []
    for f in sorted(os.listdir(FIX)):
        path = os.path.join(FIX, f)
        files.append(path)
        with open(path, encoding="utf-8") as fh:
            for i, line in enumerate(fh, 1):
                m = re.search(r"expect-file:\s*([a-z0-9 -]+)", line)
                if m:
                    for rid in [t for t in m.group(1).split() if re.fullmatch(r"[a-z][a-z0-9-]*[a-z0-9]", t)]:
                        file_expected.setdefault(path, set()).add(rid)
                    continue
                m = re.search(r"expect:\s*([a-z0-9 -]+?)\s*(?:-->|\*/|\}|$)", line)
                if m:
                    for rid in [t for t in m.group(1).split() if re.fullmatch(r"[a-z][a-z0-9-]*[a-z0-9]", t)]:
                        expected.setdefault((path, i), set()).add(rid)
    return expected, file_expected, files


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", help="repo root to check wiring in")
    args = ap.parse_args()

    expected, file_expected, files = tagged()
    t0 = time.time()
    found = {}
    for path in files:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        found[path] = scan.scan_text(path, text)
    elapsed = time.time() - t0

    # 1. recall
    missed = []
    for (path, line), rids in expected.items():
        got = {f["rule"] for f in found[path] if f["line"] == line}
        missed += ["%s:%d %s" % (os.path.basename(path), line, r) for r in rids - got]
    for path, rids in file_expected.items():
        got = {f["rule"] for f in found[path]}
        missed += ["%s %s" % (os.path.basename(path), r) for r in rids - got]
    n_exp = sum(len(v) for v in expected.values()) + sum(len(v) for v in file_expected.values())
    check(not missed, "recall %d/%d tagged smells found%s" % (n_exp - len(missed), n_exp,
          (": missed " + ", ".join(missed)) if missed else ""))

    # 2. coverage
    covered = set().union(*expected.values(), *file_expected.values())
    uncovered = sorted(scan.RULE_IDS - covered)
    check(not uncovered, "coverage %d/%d rules have a tagged fixture%s" % (
        len(scan.RULE_IDS) - len(uncovered), len(scan.RULE_IDS),
        (": no fixture for " + ", ".join(uncovered)) if uncovered else ""))

    # 3. precision on clean fixtures
    noise = ["%s:%d %s" % (os.path.basename(f["file"]), f["line"], f["rule"])
             for p in files if os.path.basename(p).startswith("clean") for f in found[p]]
    check(not noise, "clean fixtures: %d findings%s" % (len(noise), (": " + ", ".join(noise)) if noise else ""))
    clean_html = os.path.join(FIX, "clean.html")
    with open(clean_html, encoding="utf-8") as fh:
        waived_line = next(i for i, ln in enumerate(fh, 1) if "ui-smells-ok:" in ln)
    check(not any(f["line"] == waived_line for f in found[clean_html]), "waiver silences its line")

    # 4. hook
    py = sys.executable
    def hook(payload):
        return subprocess.run([py, os.path.join(HERE, "scan.py"), "--hook"], input=payload,
                              capture_output=True, text=True, timeout=20)
    tmp = os.path.join(SKILL, ".hook-probe")
    os.makedirs(tmp, exist_ok=True)
    try:
        bad = os.path.join(tmp, "page.html")
        with open(bad, "w", encoding="utf-8") as fh:
            fh.write('<span class="badge">Live</span>\n<h1>Unleash your potential</h1>\n')
        r = hook(json.dumps({"tool_input": {"file_path": bad}, "cwd": tmp}))
        ok = r.returncode == 0
        try:
            ctx = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]
            ok = ok and "fake-status" in ctx and "buzzword" in ctx
        except (ValueError, KeyError):
            ok = False
        check(ok, "hook reports smells in an edited file as PostToolUse additionalContext")
        good = os.path.join(tmp, "ok.html")
        with open(good, "w", encoding="utf-8") as fh:
            fh.write("<h1>Invoices</h1>\n")
        r = hook(json.dumps({"tool_input": {"file_path": good}, "cwd": tmp}))
        check(r.returncode == 0 and not r.stdout.strip(), "hook is silent on a clean file")
        r = hook("not json")
        check(r.returncode == 0 and not r.stdout.strip(), "hook fails open on bad input")
    finally:
        for f in os.listdir(tmp):
            os.remove(os.path.join(tmp, f))
        os.rmdir(tmp)

    # 4b. path rules: vendored UI primitives get no hints; Rust files count only with a markup macro
    vend = scan.scan_text("src/components/ui/button.tsx", '<button className="transition-all rounded-2xl">Go</button>')
    check(not vend, "vendored components/ui hints are skipped")
    check(not scan.is_ui_file("lib.rs", 'fn main() { println!("<div>"); }') and scan.is_ui_file("app.rs", 'view! { <div>"x"</div> }'),
          "Rust files count as UI only with a view!/html!/rsx! macro")

    # 5. speed
    check(elapsed < 2.0, "fixture scan took %.2fs (limit 2s)" % elapsed)

    # 6. frontmatter + manifest
    with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as fh:
        head = fh.read().split("---")
    fm = head[1] if len(head) > 2 else ""
    check(re.search(r"^name:\s*ui-smells\s*$", fm, re.M) and re.search(r"^description:\s*\S", fm, re.M),
          "SKILL.md frontmatter has name and description")
    man = os.path.join(SKILL, "MANIFEST.sha256")
    bad = []
    if os.path.isfile(man):
        with open(man, encoding="utf-8") as fh:
            for ln in fh:
                if not ln.strip():
                    continue
                digest, rel = ln.split(None, 1)
                rel = rel.strip().lstrip("*")
                p = os.path.join(SKILL, rel)
                if not os.path.isfile(p):
                    bad.append(rel + " missing")
                    continue
                with open(p, "rb") as f:
                    if hashlib.sha256(f.read()).hexdigest() != digest:
                        bad.append(rel + " changed")
    else:
        bad.append("MANIFEST.sha256 missing")
    check(not bad, "MANIFEST.sha256 matches%s" % ((": " + ", ".join(bad)) if bad else ""))

    if args.repo:
        repo = os.path.abspath(args.repo)
        def has(rel, pattern):
            p = os.path.join(repo, rel)
            if not os.path.isfile(p):
                return False
            with open(p, encoding="utf-8") as fh:
                return re.search(pattern, fh.read()) is not None
        check(os.path.isfile(os.path.join(repo, ".claude/skills/ui-smells/SKILL.md")), "repo: skill copied to .claude/skills/ui-smells/")
        guide = next((g for g in ("docs/agents/skills.md", ".claude/agent-skills/skills.md") if os.path.isfile(os.path.join(repo, g))), None)
        check(guide is not None and has(guide, r"ui-smells"), "repo: skill guide lists ui-smells")
        hook_off = any(has(f, r"(?m)^# hook off: \S") for f in (".ui-smells-ignore", ".claude/ui-smells-ignore"))
        check(has(".claude/settings.json", r"ui-smells/scripts/scan\.py\S{0,3} --hook") or hook_off,
              "repo: PostToolUse hook wired in .claude/settings.json" + (" (off on purpose, reason in the ignore file)" if hook_off else ""))
        coord = next((c for c in (".claude/agents/coordinator.md", "docs/agents/coordinator.md") if os.path.isfile(os.path.join(repo, c))), None)
        check(coord is not None and has(coord, r"ui-smells"), "repo: coordinator tells agents when to run ui-smells")
        check(has(".claude/agents/ui-smells-advisor.md", r"model:\s*claude-fable-5-2"), "repo: ui-smells-advisor agent on Fable 5.2")
        audit = os.path.join(os.path.dirname(guide), "ui-smells-audit.md") if guide else "docs/agents/ui-smells-audit.md"
        check(has(audit, r"VERDICT|Top fixes|UI smells audit"), "repo: first audit saved in %s, beside the skill guide" % audit)
        r = subprocess.run([sys.executable, os.path.join(repo, ".claude/skills/ui-smells/scripts/scan.py"), "--root", repo, repo],
                           capture_output=True, text=True, timeout=60)
        check(r.returncode == 0 and "ui-smells" in r.stdout, "repo: the installed scanner runs on the whole repo")
        try:
            with open(os.path.join(repo, ".claude/settings.json"), encoding="utf-8") as fh:
                json.load(fh)
            check(True, "repo: .claude/settings.json is valid JSON")
        except (OSError, ValueError) as e:
            check(False, "repo: .claude/settings.json is valid JSON (%s)" % e)

    print("\n%s: %d failed" % ("ui-smells check", len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
