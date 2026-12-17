#!/usr/bin/env python3
"""Secret scan: tokens, keys and assigned secrets in every tracked or new, not ignored, file [G-207].

Template from ambition-verify. Copy to scripts/check_secrets.py (or tools/), copy test_check_secrets.py next to
the repo's tests, and run the scan inside the Verify command so it blocks on failure.
Stdlib only, so it runs before any install. Rules: GitHub, OpenAI-style (the sk- prefix, which also covers the
Anthropic and OpenRouter prefixes), AWS, Slack and private keys; `api_key = <long value>` style assignments; and the
same tokens split across adjacent string literals. Three exemptions stop code that only reads a value from counting
as a secret: env reads (`key = process.env.X_KEY`, `import.meta.env.X`), unquoted field or config reads
(`self.config.<name>`, `this.tokenizer.x`) and unquoted method calls (`srv.token_path.read_text()`).
A quoted value, or an unquoted one rooted anywhere else that isn't a call, still counts.
Findings print path, line and rule, never the matched text.
This repo's layer on top of the template: it covers what the repo tracks (gateway.redact and tests/test_security.py
cover what a run writes); an Anthropic rule named on its own; `.hypothesis`, `runs` and `private` skipped; any value
followed by `(` is a call (`token = build_token_for_request(x)`), not a secret, widening the template's dotted rule;
and ALLOWED_LINES, the fake keys the tests plant, by line hash.
Usage: python3 scripts/check_secrets.py [--root .] [--json]   (exit 0 clean, 1 findings, 2 when a file can't be read)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Build output and dependency folders; add the repo's own (generated fixtures, vendored code) here.
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", "node_modules", ".next", "target", "dist",
             "out", ".hypothesis", "runs", "private"}
PLACEHOLDERS = {"changeme", "example", "example-value", "placeholder", "redacted", "replace-me", "set-me"}
RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("github_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{30,}")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{36,}")),
    ("anthropic_api_key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{24,}")),
    ("openai_api_key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{24,}")),
    ("aws_access_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{24,}")),
    ("private_key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
)
ASSIGNED = re.compile(
    r"(?i)\b(?:api[_-]?key|secret|token|password|passwd|credential)s?\b\s*[:=]\s*"
    r"([\"']?)(?!\$\{)([A-Za-z0-9_./+=-]{24,})"
)
# Exemption: an unquoted value that reads an env var, a field or a config object is code, not a secret.
# The value must start at one of these roots; a quoted value, or one rooted anywhere else, still counts.
CODE_REF = re.compile(r"(?:self|this|cls|os|process|import\.meta|config|settings|env|environ)(?:\.[A-Za-z_]\w*)+")
# Exemption: an unquoted dotted name followed by "(" is a method call (srv.token_path.read_text()), not a secret.
DOTTED = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+")
GLUE = re.compile(r"[\s+]*")
LITERAL = re.compile(r'"((?:\\.|[^"\\])*)"|\'((?:\\.|[^\'\\])*)\'')
# Fake keys that tests plant on purpose, by the SHA-256 (first 16 hex) of the stripped line, so an edit to the line
# (a real key pasted in its place) is scanned again. Add a line only for a fake value, with where it is and why.
ALLOWED_LINES = {
    "6c44b4fcf9eb8c44": "tests/test_dream.py: a fake Anthropic key the dream pass must redact",
    "cb8a4f5c9aa3e207": "tests/test_gateway.py: fake keys for test_redact_masks_known_secret_shapes",
    "4ccd49baaa0bf7f6": "tests/test_gateway.py: a fake key in a planted .env file",
    "ed1c7adf8a576c90": "tests/test_security.py: the fake AWS key the security tests plant",
}


def files(root: Path) -> list[Path]:
    """Tracked plus untracked-but-not-ignored files; outside a git checkout, every file under root."""
    try:
        out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                             cwd=root, capture_output=True, check=True).stdout.decode("utf-8", "replace")
        paths = [root / p for p in out.split("\0") if p]
    except (OSError, subprocess.CalledProcessError):
        paths = list(root.rglob("*"))
    return sorted(p for p in paths
                  if p.is_file() and not p.is_symlink() and not SKIP_DIRS.intersection(p.relative_to(root).parts))


def joined_literals(line: str) -> list[str]:
    """Each run of two or more string literals joined only by spaces or +, as one string.

    Catches "ghp_" "abc..." and 'sk-' + '...'.
    """
    runs, cur, end = [], [], None
    for m in LITERAL.finditer(line):
        if cur and not GLUE.fullmatch(line[end:m.start()]):
            if len(cur) > 1:
                runs.append("".join(cur))
            cur = []
        cur.append(m.group(1) if m.group(1) is not None else m.group(2))
        end = m.end()
    if len(cur) > 1:
        runs.append("".join(cur))
    return runs


def scan_line(line: str) -> list[str]:
    if hashlib.sha256(line.strip().encode()).hexdigest()[:16] in ALLOWED_LINES:
        return []
    hits = [rule for rule, rx in RULES if rx.search(line)]
    if not hits:
        for joined in joined_literals(line):
            hits = [rule for rule, rx in RULES if rx.search(joined)]
            if hits:
                break
    if not hits:
        for m in ASSIGNED.finditer(line):
            quote, raw = m.group(1), m.group(2)
            if not quote and CODE_REF.fullmatch(raw):
                continue
            if not quote and DOTTED.fullmatch(raw) and line[m.end():].lstrip().startswith("("):
                continue
            if line[m.end(2):m.end(2) + 1] == "(":  # repo layer: any call, dotted or not, is code
                continue
            value = raw.lower()
            if value not in PLACEHOLDERS and not value.startswith("example"):
                hits.append("assigned_secret")
                break
    return hits


def scan(root: Path) -> list[dict]:
    root = root.resolve()
    found = []
    for path in files(root):
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise OSError(f"cannot read {path.relative_to(root)}: {exc.strerror}") from exc
        if b"\0" in data:
            continue
        text = data.decode("utf-8", "replace")
        for n, line in enumerate(text.splitlines(), 1):
            for rule in scan_line(line):
                found.append({"file": path.relative_to(root).as_posix(), "line": n, "rule": rule})
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if not args.root.is_dir():
        print(f"secret scan: {args.root} is not a directory", file=sys.stderr)
        return 2
    try:
        hits = scan(args.root)
    except OSError as exc:
        print(f"secret scan: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(hits, indent=2))
    else:
        for h in hits:
            print(f"SECRET {h['file']}:{h['line']} [{h['rule']}]")
        print(f"secret scan: {'FAIL, ' + str(len(hits)) + ' finding(s)' if hits else 'PASS'}")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
