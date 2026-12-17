#!/usr/bin/env python3
"""Secret scan for this repo: tokens, keys and assigned secrets in every tracked or new (not ignored) file.

Stdlib only, so it runs without an install. It covers what the repo tracks; gateway.redact and tests/test_security.py
cover what a run writes. Rules: GitHub, Anthropic, OpenAI, AWS, Slack and private keys, `api_key = <long value>`
style assignments, and the same tokens split across adjacent string literals. Findings print path, line and rule,
never the matched text.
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
SKIP_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache", ".hypothesis", "node_modules", "runs", "private"}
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
    r"(?i)\b(?:api[_-]?key|secret|token|password|passwd|credential)s?\b\s*[:=]\s*[\"']?(?!\$\{)([A-Za-z0-9_./+=-]{24,})"
)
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
        paths = [p for p in root.rglob("*")]
    return sorted(p for p in paths
                  if p.is_file() and not p.is_symlink() and not SKIP_DIRS.intersection(p.relative_to(root).parts))


def joined_literals(line: str) -> list[str]:
    """Each run of two or more string literals joined only by spaces or +, as one string ("ghp_" "abc..." or
    'sk-' + '...')."""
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
            value = m.group(1).lower()
            if line[m.end(1):m.end(1) + 1] == "(":  # a call such as token = srv.token_path.read_text(), not a value
                continue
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
    for h in hits if not args.json else []:
        print(f"SECRET {h['file']}:{h['line']} [{h['rule']}]")
    if not args.json:
        print(f"secret scan: {'FAIL, ' + str(len(hits)) + ' finding(s)' if hits else 'PASS'}")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
