#!/usr/bin/env python3
"""PreToolUse hook for Bash: block commands the owner never allows. Exit 2 = block, reason on stderr.

Parses the command (quotes, ;, &&, ||, |) so text inside an echo or a commit message is not
mistaken for a command. Blocks: force-push (--force, -f, -fu, --force-with-lease, +refspec),
git reset --hard, --no-verify on git, recursive force rm of /, /*, ~, $HOME, *, . or ..,
and secret-looking tokens anywhere in the command line.
"""
import json, re, shlex, sys

SECRET = re.compile(r"(sk-ant-[A-Za-z0-9_-]{10,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"
                    r"|AKIA[0-9A-Z]{16}|xox[bap]-[A-Za-z0-9-]{10,})")
SEPS = {";", "&&", "||", "|", "&", "\n", "(", ")"}
DANGER_RM = {"/", "/*", "~", "~/", "~/*", "$HOME", "$HOME/", "$HOME/*", "${HOME}", "*", ".", "..", "./", "../", "./*"}


def simple_commands(cmd):
    lex = shlex.shlex(cmd, posix=True, punctuation_chars=";&|()")
    lex.whitespace_split = True
    cur = []
    for tok in lex:
        if tok in SEPS or set(tok) <= set(";&|()"):
            if cur:
                yield cur
            cur = []
        else:
            cur.append(tok)
    if cur:
        yield cur


def strip_prefix(words):
    # Drop env assignments and wrappers like sudo, env, time, command, nohup.
    while words and (re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0]) or words[0] in ("sudo", "env", "time", "command", "nohup", "exec")):
        words = words[1:]
    return words


def git_sub(words):
    i = 1
    while i < len(words) and words[i].startswith("-"):
        i += 2 if words[i] in ("-C", "-c", "--git-dir", "--work-tree") else 1
    return (words[i], words[i + 1:]) if i < len(words) else (None, [])


def check(words):
    words = strip_prefix(words)
    if not words:
        return None
    prog = words[0].rsplit("/", 1)[-1]
    if prog == "git":
        sub, args = git_sub(words)
        if "--no-verify" in args:
            return "skipping hooks/gates (--no-verify) is not allowed"
        if sub == "push":
            for a in args:
                if a in ("--force", "-f") or a.startswith("--force-with-lease") or a.startswith("--force="):
                    return "force-push is never allowed; ask the owner"
                if re.match(r"^-[A-Za-z]*f[A-Za-z]*$", a):
                    return "force-push is never allowed; ask the owner"
                if a.startswith("+") and len(a) > 1:
                    return "a +refspec is a force-push; ask the owner"
        if sub == "reset" and "--hard" in args:
            return "git reset --hard can destroy work; use a branch or git stash"
    if prog == "rm":
        flags = "".join(a[1:] for a in words[1:] if a.startswith("-") and not a.startswith("--"))
        longs = {a for a in words[1:] if a.startswith("--")}
        rec = "r" in flags.lower() or "--recursive" in longs
        force = "f" in flags or "--force" in longs
        targets = [a for a in words[1:] if not a.startswith("-")]
        if rec and force and any(t in DANGER_RM for t in targets):
            return "broad recursive delete; name exact paths"
    return None


def main():
    try:
        cmd = json.load(sys.stdin).get("tool_input", {}).get("command", "") or ""
    except Exception:
        return 0
    if SECRET.search(cmd):
        print("Blocked by session-playbook guard: a secret-looking token is in the command line; "
              "read it from a file or a secret store", file=sys.stderr)
        return 2
    try:
        cmds = list(simple_commands(cmd))
    except ValueError:  # unbalanced quotes: check the raw words
        cmds = [cmd.split()]
    for words in cmds:
        why = check(words)
        if why:
            print(f"Blocked by session-playbook guard: {why}", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
