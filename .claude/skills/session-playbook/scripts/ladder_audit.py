#!/usr/bin/env python3
"""Audit a repo against poteto's inverse pyramid (reference/determinism-ladder.md) and ICM.

Usage: ladder_audit.py [REPO] [--json] [--baseline FILE] [--save-baseline FILE]
Reads files only and never installs or runs project code. The one write is --save-baseline FILE.
Exit 0 with a report, 2 on usage error.
Output: which layers have signals, the gaps, prose rules that could become checks, gardening counts
(lint suppressions, agent-facing prose bytes) with the change since --baseline, and the next cheapest
gate to propose (adding tools or CI still goes through the owner's ask-first rule).
"""
from __future__ import annotations

import fnmatch
import json
import os
import re
import stat
import sys

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "env", "__pycache__", "dist", "build", ".next",
             ".turbo", ".cache", "site-packages", ".mypy_cache", ".pytest_cache", ".ruff_cache", "coverage",
             "out", "target", ".tox", "vendor"}
MAX_FILES = 30000


def walk(root):
    files = []
    for d, dirs, fs in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
        for f in sorted(fs):
            files.append(os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/"))
            if len(files) >= MAX_FILES:
                return files, True
    return files, False


def read(root, rel, limit=400_000):
    path = os.path.join(root, rel)
    try:
        if not stat.S_ISREG(os.stat(path).st_mode):  # FIFOs, devices: never block on them
            return ""
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read(limit)
    except OSError:
        return ""


def load_json(root, rel):
    try:
        v = json.loads(read(root, rel))
    except (ValueError, RecursionError):
        return {}
    return v if isinstance(v, dict) else {}


def section(obj, key):
    v = obj.get(key)
    return v if isinstance(v, dict) else {}


def deps(root, files):
    names = set()
    for rel in files:
        base = rel.rsplit("/", 1)[-1]
        if base == "package.json" and "/node_modules/" not in rel:
            pj = load_json(root, rel)
            for k in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
                names.update(section(pj, k).keys())
        elif base == "pyproject.toml":
            names.update(pyproject_deps(read(root, rel)))
        elif fnmatch.fnmatch(base, "requirements*.txt") or base in ("setup.cfg", "Pipfile", "environment.yml"):
            for m in re.finditer(r"(?im)^[\s\"'\-]*([A-Za-z0-9_.\-]+)\s*(?:[<>=~!\[;,\"']|$)", read(root, rel)):
                names.add(m.group(1).lower())
    return {n.lower() for n in names}


REQ = re.compile(r"[\"']([A-Za-z0-9][A-Za-z0-9_.\-]*)\s*(?:\[[^\]]*\])?\s*(?:[<>=~!;@ ]|[\"'])")
POETRY_TABLE = re.compile(r"^\[tool\.poetry(\.group\.[^\]]+)?\.(dev-)?dependencies\]$")
ARRAY_TABLES = {"[project.optional-dependencies]", "[dependency-groups]", "[tool.pdm.dev-dependencies]"}
ARRAY_KEYS = {"[project]": {"dependencies"}, "[build-system]": {"requires"}, "[tool.uv]": {"dev-dependencies"}}


def _closes(fragment):
    return "]" in re.sub(r"\"[^\"]*\"|'[^']*'", "", fragment)


def pyproject_deps(txt):
    """Names from dependency arrays and poetry dependency tables only, so [tool.isort] profile = "black" is not a dep."""
    names, table, in_arr = set(), "", False
    for line in txt.splitlines():
        st = line.split("#", 1)[0].strip() if not in_arr else line
        if in_arr:
            names.update(m.group(1) for m in REQ.finditer(line))
            in_arr = not _closes(line.split("#", 1)[0])
            continue
        if st.startswith("["):
            table = st
            continue
        kv = re.match(r"([A-Za-z0-9][A-Za-z0-9_.\-]*)\s*=\s*(.*)", st)
        if not kv:
            continue
        key, rest = kv.group(1), kv.group(2)
        if POETRY_TABLE.match(table):
            if key.lower() != "python":
                names.add(key)
        elif rest.startswith("[") and (table in ARRAY_TABLES or key in ARRAY_KEYS.get(table, ())):
            names.update(m.group(1) for m in REQ.finditer(rest))
            in_arr = not _closes(rest[1:])
    return names


def scripts(root, files):
    out = {}
    for rel in files:
        if rel == "package.json" or rel.endswith("/package.json"):
            out.update({str(k): str(v) for k, v in section(load_json(root, rel), "scripts").items()})
    return out


def has(files, *patterns):
    return sorted({f for f in files for p in patterns if fnmatch.fnmatch(f, p) or fnmatch.fnmatch(f.rsplit("/", 1)[-1], p)})


def text_has(root, files, globs, regex):
    rx = re.compile(regex, re.I | re.M)
    for f in has(files, *globs):
        if rx.search(read(root, f)):
            return f
    return None


KIT_DIR = ".claude/skills/session-playbook/"
CODE_EXT = (".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".go", ".rs")
SUPPRESS = {
    "eslint-disable": re.compile(r"eslint-disable"),
    "ts-ignore": re.compile(r"@ts-ignore"),
    "ts-expect-error": re.compile(r"@ts-expect-error"),
    "type: ignore": re.compile(r"#\s*type:\s*ignore"),
    "noqa": re.compile(r"#\s*noqa\b", re.I),
    "pyright: ignore": re.compile(r"#\s*pyright:\s*ignore"),
    "biome-ignore": re.compile(r"biome-ignore"),
}


def prose_files(files):
    """Agent-facing text: guides, skills, agents, rules, ICM context files."""
    out = []
    for f in files:
        base = f.rsplit("/", 1)[-1]
        if base in ("CLAUDE.md", "AGENTS.md", "CONTEXT.md", "GEMINI.md", ".cursorrules") \
                or re.match(r"\.(claude|cursor)/(skills|agents|rules|commands)/.+\.(md|mdc)$", f):
            out.append(f)
    return out


def suppressions(root, files):
    counts = {k: 0 for k in SUPPRESS}
    for f in files:
        if f.endswith(CODE_EXT) and not f.startswith(KIT_DIR):
            txt = read(root, f)
            for k, rx in SUPPRESS.items():
                counts[k] += len(rx.findall(txt))
    return counts


def garden_delta(now, base):
    """Change in each gardening number since a saved baseline. Missing keys count as 0."""
    flat = lambda g: {**{f"suppress:{k}": v for k, v in g.get("suppressions", {}).items()},
                      **{k: g.get(k, 0) for k in ("prose_bytes", "kit_prose_bytes", "prose_rules")}}
    a, b = flat(now), flat(base if isinstance(base, dict) else {})
    out = {}
    for k in sorted(set(a) | set(b)):
        x, y = a.get(k, 0), b.get(k, 0)
        if isinstance(x, int) and isinstance(y, int) and x != y:
            out[k] = x - y
    return out


def audit(root):
    files, truncated = walk(root)
    d = deps(root, files)
    sc = scripts(root, files)
    own_files = [f for f in files if not f.startswith(KIT_DIR)]  # the installed kit's scripts are not the repo's language
    py = bool(has(own_files, "*.py"))
    ts = bool(has(own_files, "*.ts", "*.tsx", "*.js", "*.jsx", "*.mjs"))
    rs = bool(has(own_files, "Cargo.toml"))
    go = bool(has(own_files, "go.mod"))
    build_txt = "\n".join(read(root, f) for f in has(files, "Makefile", "justfile", "Cargo.toml", ".github/workflows/*.yml",
                                                      ".github/workflows/*.yaml", ".pre-commit-config.yaml"))
    sig = {}

    def add(rung, name, ok, evidence=""):
        sig.setdefault(rung, []).append({"signal": name, "found": bool(ok), "evidence": evidence or ""})

    # 1 codebase shape
    strict_ts = text_has(root, files, ["tsconfig*.json"], r'"strict"\s*:\s*true')
    strict_py = text_has(root, files, ["pyproject.toml", "mypy.ini", "setup.cfg", "pyrightconfig.json"],
                         r'(strict\s*=\s*true|typeCheckingMode"?\s*[:=]\s*"?strict|^\[mypy\][^\[]*strict)')
    if ts:
        add(1, "strict TypeScript", strict_ts, strict_ts)
    if py:
        add(1, "strict Python typing", strict_py, strict_py)
    cm = sorted(d & {"libcst", "jscodeshift", "ts-morph", "bowler", "comby"})
    add(1, "codemod tooling", cm, ",".join(cm))

    # 2 static analysis
    cfgs = has(files, "pyproject.toml", "setup.cfg", "tox.ini")
    tc = has(files, "tsconfig.json", "mypy.ini", "pyrightconfig.json", ".mypy.ini") or \
        [f for f in cfgs if re.search(r"^\[(tool\.)?(mypy|pyright)\]", read(root, f), re.M)] or sorted(d & {"mypy", "pyright", "typescript"}) or \
        (["rustc (cargo check)"] if rs else []) or (["go build"] if go else [])
    add(2, "type checker configured", tc, ",".join(tc[:3]))
    lint = has(files, ".eslintrc*", "eslint.config.*", "ruff.toml", ".ruff.toml", ".flake8", ".pylintrc", "biome.json", "biome.jsonc",
                ".golangci.yml", ".golangci.yaml", "clippy.toml", ".clippy.toml") or \
        [f for f in cfgs if re.search(r"^\[(tool\.)?(ruff|pylint|flake8)", read(root, f), re.M)] or sorted(d & {"ruff", "flake8", "pylint", "eslint", "@biomejs/biome"}) or \
        (["cargo clippy"] if rs and re.search(r"clippy|^\[(workspace\.)?lints", build_txt, re.M) else []) or \
        (["go vet"] if go and re.search(r"go vet|golangci", build_txt) else [])
    add(2, "linter configured", lint, ",".join(lint[:3]))
    fmt = has(files, ".prettierrc*", "prettier.config.*", "biome.json", "biome.jsonc", "rustfmt.toml", ".rustfmt.toml") or \
        sorted(d & {"black", "prettier", "ruff"}) or (["gofmt"] if go else [])
    add(2, "formatter", fmt, ",".join(fmt[:3]))
    bound = has(files, ".dependency-cruiser*", ".importlinter") or sorted(d & {"import-linter", "dependency-cruiser", "eslint-plugin-boundaries"})
    add(2, "import-boundary rules", bound, ",".join(bound[:3]))
    dead = has(files, "knip.json", "knip.config.*", ".knip.json") or sorted(d & {"knip", "vulture", "ts-prune"})
    add(2, "dead-code detection", dead, ",".join(dead[:3]))

    # 3 testing
    tests = sorted(set(has(own_files, "test_*.py", "*_test.py", "*.test.ts", "*.test.tsx", "*.test.js", "*.test.mjs", "*.spec.ts",
                           "*.spec.tsx", "*.spec.js", "*_test.go"))
                   | {f for f in own_files if re.search(r"(^|/)(tests?|__tests__)/([^/]+/)?[^/]*\.(py|ts|tsx|js|mjs|go|rs)$", f)}
                   | ({f for f in has(own_files, "*.rs") if re.search(r"#\[(tokio::)?test\]", read(root, f))} if rs else set()))
    add(3, "tests", tests, f"{len(tests)} files")
    e2e = has(files, "playwright.config.*", "cypress.config.*") or sorted(d & {"@playwright/test", "playwright", "cypress", "pytest-playwright"})
    add(3, "integration/e2e harness", e2e, ",".join(e2e[:2]))
    golden = [f for f in files if "/__snapshots__/" in "/" + f or re.search(r"(^|/)(golden|goldens|fixtures/expected)/", f)]
    add(3, "golden/snapshot tests", golden, f"{len(golden)} files")
    prop = sorted(d & {"hypothesis", "fast-check", "@fast-check/vitest", "jsverify"})
    add(3, "property-based tests", prop, ",".join(prop))
    mut = has(files, "stryker.conf*", "stryker.config.*", ".mutmut*") or sorted(d & {"mutmut", "cosmic-ray", "@stryker-mutator/core"})
    add(3, "mutation testing", mut, ",".join(mut[:2]))
    vskill = [f for f in files if re.fullmatch(r"\.claude/skills/verify-[^/]+/SKILL\.md", f)]
    add(3, "verify skill", vskill, ",".join(vskill[:2]))
    fmap = [f for f in files if re.fullmatch(r"\.claude/skills/verify-[^/]+/features/README\.md", f)]
    add(3, "feature map", fmap, ",".join(fmap[:2]))
    evid = [f for f in files if f.startswith("notes/evidence/")]
    add(3, "saved evidence", evid, f"{len(evid)} files")
    evals = [f for f in files if re.search(r"(^|/)evals?/", f)]
    add(3, "evals", evals, f"{len(evals)} files")

    # 5 formal (selective: only where a part needs it)
    formal = has(files, "*.tla", "*.lean", "lakefile.lean", "lakefile.toml", "*.dfy") + sorted(d & {"z3-solver", "z3", "icontract", "crosshair-tool"})
    add(5, "formal specs or solvers", formal, ",".join(formal[:3]))
    charts = [f for f in files if f.endswith(".mmd") and "state" in read(root, f, 2000)]
    add(5, "statecharts", charts, ",".join(charts[:3]))

    # 4 runtime
    rt = sorted(d & {"@opentelemetry/api", "opentelemetry-api", "opentelemetry-sdk", "@sentry/node", "@sentry/nextjs", "sentry-sdk",
                     "langfuse", "logfire", "@vercel/flags", "launchdarkly-node-server-sdk", "unleash-client", "posthog", "posthog-node"})
    add(4, "tracing, errors or flags", rt, ",".join(rt))

    # 6 feedback loop
    ci = has(files, ".github/workflows/*.yml", ".github/workflows/*.yaml", ".gitlab-ci.yml", ".circleci/config.yml", "azure-pipelines.yml")
    add(6, "CI gate", ci, ",".join(ci[:3]))
    pre = has(files, ".pre-commit-config.yaml", ".husky/*", "lefthook.yml", ".lefthook.yml")
    add(6, "pre-commit hooks", pre, ",".join(pre[:2]))
    verify_cmd = [k for k in sc if k in ("verify", "check", "ci", "validate")] + \
        [f for f in has(files, "Makefile", "justfile") if re.search(r"^(verify|check|ci)\s*:", read(root, f), re.M)] + \
        [f for f in files if re.fullmatch(r"(tools|scripts|bin)/verify(\.py|\.sh)?", f)]
    add(6, "one verify command", verify_cmd, ",".join(verify_cmd[:3]))
    claude_hooks = text_has(root, files, [".claude/settings.json"], r'"hooks"\s*:')
    add(6, "agent hooks", claude_hooks, claude_hooks)
    lock = has(files, "package-lock.json", "pnpm-lock.yaml", "yarn.lock", "uv.lock", "poetry.lock", "Pipfile.lock", "requirements*.lock",
               "Cargo.lock", "go.sum")
    add(6, "lockfile (reproducible installs)", lock, ",".join(lock[:2]))

    # 7 prose (agent-facing text: a cost, kept only for judgment no check can make)
    guide = has(files, "CLAUDE.md", "AGENTS.md")
    add(7, "agent guide", guide, ",".join(guide[:3]))
    skills = has(files, ".claude/skills/*/SKILL.md")
    add(7, "skills", skills, f"{len(skills)}")
    pfiles = prose_files(files)
    own = sum(os.path.getsize(os.path.join(root, f)) for f in pfiles if not f.startswith(KIT_DIR) and os.path.isfile(os.path.join(root, f)))
    kit = sum(os.path.getsize(os.path.join(root, f)) for f in pfiles if f.startswith(KIT_DIR) and os.path.isfile(os.path.join(root, f)))
    enforcers = has(files, "notes/enforcers.md")
    add(7, "rule-to-enforcer table", enforcers, ",".join(enforcers))

    # ICM
    icm = {
        "workspaces": sorted({f.split("/stages/")[0] for f in files if "/stages/" in f and f.endswith("CONTEXT.md")}),
        "conventions": has(files, "_core/CONVENTIONS.md"),
        "checker": has(files, "tools/icm-okf-check.py"),
    }

    # prose rules that might be checks
    prose = []
    rule_rx = re.compile(r"\b(never|always|must|do not|don't)\b", re.I)
    for f in guide:
        for i, line in enumerate(read(root, f).splitlines(), 1):
            s = line.strip()
            if s.startswith(("-", "*", "|", "1", "2", "3", "4", "5", "6", "7", "8", "9")) and rule_rx.search(s):
                prose.append({"file": f, "line": i, "text": s[:160]})

    garden = {"suppressions": suppressions(root, files), "prose_bytes": own, "kit_prose_bytes": kit,
              "prose_rules": len(prose)}

    # next gate
    order = [
        (2, "type checker configured", "Add a type check (pyright or mypy for Python, tsc --noEmit strict for TS) to the verify command"),
        (2, "linter configured", "Add a linter and formatter (ruff for Python, eslint and prettier for TS)"),
        (3, "tests", "Add an integration test for the main user path, run by the verify command"),
        (6, "one verify command", "Add one verify command (make verify or npm run verify) that runs typecheck, lint and tests"),
        (3, "verify skill", "Create .claude/skills/verify-<app>/ from templates/verify-skill (Launch, Doctor, Drive, Evidence, Cleanup, Helpers) and prove it end to end once"),
        (3, "feature map", "Add the feature map: features/README.md plus one file per top user-facing feature"),
        (6, "CI gate", "Run the verify command in CI on every push and pull request"),
        (3, "saved evidence", "Save the first end-to-end run's artifact under notes/evidence/"),
        (7, "rule-to-enforcer table", "Start notes/enforcers.md: each prose rule that a check now enforces, with proof the check fails"),
        (3, "property-based tests", "Add property-based tests (hypothesis or fast-check) for parsers and data transforms"),
        (3, "mutation testing", "Run mutation testing (mutmut or stryker) to see whether the tests catch bugs"),
        (2, "import-boundary rules", "Add import-boundary rules (import-linter or dependency-cruiser)"),
        (2, "dead-code detection", "Add dead-code detection (vulture or knip) and delete what it finds"),
    ]
    found = {(r, s["signal"]): s["found"] for r, ss in sig.items() for s in ss}
    nxt = next(({"rung": r, "signal": n, "proposal": p} for r, n, p in order if (r, n) in found and not found[(r, n)]), None)

    rungs = {}
    names = {1: "codebase shape", 2: "static analysis", 3: "empirical checks", 4: "runtime", 5: "formal (selective)", 6: "feedback loop", 7: "prose"}
    for r in range(1, 8):
        ss = sig.get(r, [])
        rungs[r] = {"name": names[r], "present": sum(s["found"] for s in ss), "of": len(ss), "signals": ss}
    return {"repo": os.path.abspath(root), "files_scanned": len(files), "truncated": truncated,
            "languages": [x for x, ok in (("python", py), ("js/ts", ts), ("rust", rs), ("go", go)) if ok],
            "rungs": rungs, "icm": icm, "prose_rules": prose[:40], "prose_rule_count": len(prose), "garden": garden, "next_gate": nxt}


def render(rep):
    out = [f"Ladder audit: {rep['repo']} ({rep['files_scanned']} files{', truncated' if rep['truncated'] else ''}; "
           f"{', '.join(rep['languages']) or 'no python, js/ts, rust or go'})"]
    for r, v in rep["rungs"].items():
        miss = [s["signal"] for s in v["signals"] if not s["found"]]
        have = [s["signal"] for s in v["signals"] if s["found"]]
        out.append(f"{r}. {v['name']}: {v['present']}/{v['of']}" + (f"  have: {', '.join(have)}" if have else "") + (f"  missing: {', '.join(miss)}" if miss else ""))
    icm = rep["icm"]
    out.append(f"ICM: {len(icm['workspaces'])} workspace(s); conventions {'yes' if icm['conventions'] else 'no'}; checker {'yes' if icm['checker'] else 'no'}")
    out.append(f"Prose rules that might become checks: {rep['prose_rule_count']}")
    g = rep["garden"]
    sup = ", ".join(f"{k} {v}" for k, v in g["suppressions"].items() if v) or "none"
    out.append(f"Garden: suppressions {sup}; agent-facing prose {g['prose_bytes']} bytes (+{g['kit_prose_bytes']} kit)")
    if "delta" in rep:
        dl = rep["delta"]
        out.append("Since baseline: " + (", ".join(f"{k} {v:+d}" for k, v in dl.items()) if dl else "no change"))
    n = rep["next_gate"]
    out.append(f"Next gate: {n['proposal']} (rung {n['rung']})" if n else "Next gate: none missing from the standard list")
    return "\n".join(out)


def main(argv):
    args, flags, opts = [], set(), {}
    it = iter(argv)
    for a in it:
        if a in ("--baseline", "--save-baseline"):
            v = next(it, None)
            if v is None or v.startswith("--"):
                print(__doc__, file=sys.stderr)
                return 2
            opts[a] = v
        elif a.startswith("--"):
            flags.add(a)
        else:
            args.append(a)
    if len(args) > 1 or flags - {"--json"}:
        print(__doc__, file=sys.stderr)
        return 2
    root = args[0] if args else "."
    if not os.path.isdir(root):
        print(f"not a directory: {root}", file=sys.stderr)
        return 2
    rep = audit(root)
    if "--baseline" in opts:
        p = opts["--baseline"]
        try:
            with open(p) as fh:
                base = json.load(fh)
        except (OSError, ValueError, RecursionError):
            print(f"baseline not readable: {p} (save one with --save-baseline)", file=sys.stderr)
            base = None
        if base is not None:
            rep["delta"] = garden_delta(rep["garden"], base)
    print(json.dumps(rep, indent=2) if "--json" in flags else render(rep))
    if "--save-baseline" in opts:
        with open(opts["--save-baseline"], "w") as fh:
            json.dump(rep["garden"], fh, indent=2, sort_keys=True)
            fh.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
