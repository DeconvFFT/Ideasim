#!/usr/bin/env python3
"""PreToolUse hook for Bash: the owner rules that a check can decide. Exit 2 = block, reason on stderr.

Parses the command (quotes, newlines, ;, &&, ||, |) so text inside an echo or a commit message is not
mistaken for a command. Looks through wrappers (sudo, env, nice, timeout, xargs, bash -c, eval, ...). Blocks: force-push (--force, -f, -fu, --force-with-lease, +refspec),
git reset --hard, skipped hooks (--no-verify, commit -n, -c core.hooksPath), push --mirror, recursive force rm of /, /*, ~, $HOME, *, . or ..,
secret-looking tokens anywhere in the command line, and a git commit whose message carries a
co-author, Claude-Session or "Generated with" line (owner rule 1).
Asks the owner (permissionDecision "ask", exit 0) before: a push to main or master (or --all), gh pr
create, merge or ready, and gh api writes that open, merge or ready a pull request (owner rule 2).
This is a backstop for honest mistakes, not a sandbox: it does not expand variables, command
substitution or pipes into a shell, so settings.json permissions and the owner's review stay the
real gate.
"""
import json, os, re, shlex, subprocess, sys

SECRET = re.compile(r"(sk-ant-[A-Za-z0-9_-]{10,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"
                    r"|AKIA[0-9A-Z]{16}|xox[bap]-[A-Za-z0-9-]{10,}|sk_live_[A-Za-z0-9]{16,}|AIza[0-9A-Za-z_-]{35})")
SEPS = {";", "&&", "||", "|", "&", "\n", "(", ")"}
PUNCT = ";&|()\n"
WRAPPERS = {"sudo", "env", "time", "command", "nohup", "exec", "nice", "ionice", "timeout", "xargs", "stdbuf",
            "doas", "chrt", "taskset", "setsid", "unbuffer", "watch", "caffeinate"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
CHECKED = {"git", "gh", "rm"} | SHELLS | {"eval"}
GH_PR_GQL = re.compile(r"(?i)\b(mergePullRequest|createPullRequest|markPullRequestReadyForReview|enablePullRequestAutoMerge)\b")
ATTRIBUTION = re.compile(r"(?i)(co-authored-by\s*[:=]|claude-session\s*[:=]|generated with \[?claude)")
KEYWORDS = {"if", "then", "else", "elif", "fi", "do", "done", "while", "until", "for", "in", "case", "esac", "!", "{", "}", "time"}
HOOK_SUBS = {"commit", "push", "merge", "rebase", "am", "cherry-pick", "revert", "pull", "switch", "checkout", "worktree"}
HEREDOC = re.compile(r"<<-?[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1[^\n]*\n(.*?)(?:\n[ \t]*\2[ \t]*(?=\n|$)|\Z)", re.S)
MAIN_REF = re.compile(r"^\+?(?:[^:]*:)?(?:refs/heads/)?(main|master)$")
ASK = "ask"
DANGER_RM = {"/", "/*", "~", "~/", "~/*", "$HOME", "$HOME/", "$HOME/*", "${HOME}", "${HOME}/", "${HOME}/*", "*", ".", "..",
             "./", "../", "./*", "/.", "~/.", "$HOME/.", "${HOME}/."}


def is_prefix(arg, *full, minlen=4):
    """git accepts any unambiguous prefix of a long option (--forc, --har, --no-verif)."""
    o = arg.split("=", 1)[0]
    return o.startswith("--") and len(o) >= minlen and any(f.startswith(o) for f in full)


def simple_commands(cmd):
    lex = shlex.shlex(cmd, posix=True, punctuation_chars=PUNCT)
    lex.whitespace = " \t\r"  # a newline separates commands, as in a shell (inside quotes it stays text)
    lex.commenters = ""        # a comment is checked as words: a line hidden after '#' is not skipped
    lex.whitespace_split = True
    cur = []
    for tok in lex:
        if tok in SEPS or set(tok) <= set(PUNCT):
            if cur:
                yield cur
            cur = []
        else:
            cur.append(tok)
    if cur:
        yield cur


def strip_prefix(words):
    """Drop env assignments, then look through wrappers (sudo -u x, timeout 60, nice -n 5, xargs ...):
    after a wrapper, the command is the first later word that is a program this guard checks."""
    while words and (re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0]) or words[0] in KEYWORDS):
        words = words[1:]
    if words and words[0].rsplit("/", 1)[-1] in WRAPPERS:
        for i in range(1, len(words)):
            if words[i].rsplit("/", 1)[-1] in CHECKED:
                return strip_prefix(words[i:])
        return []
    return words


GIT_OPT_ARG = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env", "--super-prefix")


def git_sub(words):
    """Subcommand, its args, and the -c settings given before it."""
    i, conf = 1, []
    while i < len(words) and words[i].startswith("-"):
        if words[i] == "-c" and i + 1 < len(words):
            conf.append(words[i + 1])
        elif words[i].startswith("--config-env"):
            conf.append(words[i])
        i += 2 if words[i] in GIT_OPT_ARG else 1
    return (words[i], words[i + 1:], conf) if i < len(words) else (None, [], conf)


def commit_skips_hooks(args):
    """commit -n is --no-verify. In a short cluster, a value flag (m, F, c, C, t, S, u) ends the cluster."""
    takes_value = False
    for a in args:
        if takes_value:  # the value of -m, -F, -c, -C, -t (a message may start with "-n")
            takes_value = False
            continue
        if a == "--":
            break
        if a.startswith("-") and not a.startswith("--"):
            for j, ch in enumerate(a[1:], 1):
                if ch == "n":
                    return True
                if ch in "mFcCtSu":
                    takes_value = j == len(a) - 1 and ch in "mFcCt"
                    break
        elif a in ("--message", "--file", "--template", "--trailer", "--reuse-message", "--reedit-message", "--author", "--date", "--fixup", "--squash"):
            takes_value = True
    return False


def commit_message_files(args):
    out, it = [], iter(range(len(args)))
    for i in it:
        a = args[i]
        if a in ("-F", "--file") and i + 1 < len(args):
            out.append(args[i + 1])
        elif a.startswith("--file="):
            out.append(a.split("=", 1)[1])
        elif a.startswith("-F") and len(a) > 2:
            out.append(a[2:])
    return [f for f in out if f != "-"]


def file_matches(path, rx):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return bool(rx.search(fh.read(200_000)))
    except OSError:
        return False


def file_has_attribution(path):
    return file_matches(path, ATTRIBUTION)


def current_branch(words):
    """The branch a bare `git push` would push from (git -C DIR is honoured). None if unknown."""
    cwd = None
    for i, w in enumerate(words[:-1]):
        if w == "-C":
            cwd = words[i + 1]
    try:
        p = subprocess.run(["git", "symbolic-ref", "--short", "-q", "HEAD"], cwd=cwd, capture_output=True, text=True, timeout=3)
        return p.stdout.strip() if p.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def gh_sub(words):
    """gh's global -R/--repo flag can come before the command."""
    out, i = [], 1
    while i < len(words) and len(out) < 2:  # skip flags before the command, and between `pr` and its verb
        if words[i] in ("-R", "--repo"):
            i += 2
        elif words[i].startswith("-"):
            i += 1
        else:
            out.append(words[i])
            i += 1
            if out == ["api"]:
                break
    return out + words[i:]


def check(words, depth=0):
    if any(re.match(r"(?i)^GIT_CONFIG_\w*=.*core\.hookspath", w) for w in words if "=" in w and not w.startswith("-")):
        return "skipping hooks/gates (core.hooksPath via GIT_CONFIG_*) is not allowed"
    words = strip_prefix(words)
    if not words:
        return None
    prog = words[0].rsplit("/", 1)[-1]
    if depth < 3 and (prog in SHELLS or prog == "eval"):
        if prog == "eval":
            inner = " ".join(words[1:])
        else:
            c = [i for i, a in enumerate(words[1:], 1) if re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", a)]
            j = c[0] + 1 if c else len(words)
            while j < len(words) and words[j] == "--":
                j += 1
            inner = words[j] if j < len(words) else ""
        return check_line(inner, depth + 1) if inner else None
    if prog == "git":
        sub, args, conf = git_sub(words)
        for c in conf:  # git -c alias.x='push --force' x
            m = re.match(r"(?i)alias\.([^=]+)=(.*)", c)
            if m and sub == m.group(1):
                v = m.group(2)
                why = check_line(v[1:] if v.startswith("!") else "git " + v + " " + " ".join(shlex.quote(a) for a in args), depth + 1)
                if why:
                    return why
        if (sub in HOOK_SUBS and any(a == "--no-verify" or is_prefix(a, "--no-verify", minlen=6) for a in args)) or \
                any(re.match(r"(?i)core\.hookspath", c) for c in conf) or (sub == "commit" and commit_skips_hooks(args)):
            return "skipping hooks/gates (--no-verify, commit -n, core.hooksPath) is not allowed"
        if sub == "push":
            for a in args:
                if a in ("--force", "-f") or is_prefix(a, "--force", "--force-with-lease", "--force-if-includes", minlen=5):
                    return "force-push is never allowed; ask the owner"
                if re.match(r"^-[A-Za-z]*f[A-Za-z]*$", a):
                    return "force-push is never allowed; ask the owner"
                if a.startswith("+") and len(a) > 1:
                    return "a +refspec is a force-push; ask the owner"
                if is_prefix(a, "--mirror", minlen=4):
                    return "push --mirror force-updates and deletes remote refs; ask the owner"
        if sub == "reset" and any(is_prefix(a, "--hard", minlen=4) for a in args):
            return "git reset --hard can destroy work; use a branch or git stash"
        if sub == "commit" and (any(ATTRIBUTION.search(a) for a in args) or
                                any(file_has_attribution(f) for f in commit_message_files(args))):
            return "the owner is sole author: drop Co-Authored-By, Claude-Session and Generated-with lines"
        if sub == "push":
            pos, skip = [], False
            for i, a in enumerate(args):
                if skip:
                    skip = False
                elif a in ("--repo", "-o", "--push-option", "--receive-pack", "--exec"):
                    skip = True
                elif not a.startswith("-"):
                    pos.append(a)
            named_remote = any(a == "--repo" or a.startswith("--repo=") for a in args)
            refs = pos if named_remote else pos[1:]
            if "--all" in args or "--branches" in args or any(MAIN_REF.match(r) for r in refs):
                return (ASK, "pushing to main or master needs the owner's word; push a branch instead")
            if (not refs or refs == ["HEAD"]) and current_branch(words) in ("main", "master"):
                return (ASK, "this push would go from main or master; push a branch instead")
    if prog == "gh":
        g = gh_sub(words)
        if len(g) > 1 and g[0] == "pr" and g[1] in ("create", "new", "merge", "ready"):
            return (ASK, f"gh pr {g[1]} needs the owner's word")
        gql_files = [a.split("=@", 1)[1] for a in words if "=@" in a]
        if len(g) > 1 and g[0] == "api" and (any(GH_PR_GQL.search(a) for a in g[1:]) or
                                             any(file_matches(f, GH_PR_GQL) for f in gql_files)):
            return (ASK, "opening, merging or readying a pull request needs the owner's word")
        if len(g) > 1 and g[0] == "api":
            rest = g[1:]
            writes = any(a in ("-f", "-F", "--field", "--raw-field", "--input") for a in rest) or \
                any(a in ("-X", "--method") and i + 1 < len(rest) and rest[i + 1].upper() in ("POST", "PUT", "PATCH") for i, a in enumerate(rest)) or \
                any(re.match(r"(?i)^(-X|--method=)(POST|PUT|PATCH)$", a) for a in rest)
            if writes and any(re.search(r"/pulls(/\d+(/merge|/reviews)?)?/?$|/ccr/ready_for_review$|/ccr/auto_merge$", a) for a in rest):
                return (ASK, "opening, merging or readying a pull request needs the owner's word")
    if prog == "rm":
        flags = "".join(a[1:] for a in words[1:] if a.startswith("-") and not a.startswith("--"))
        longs = {a for a in words[1:] if a.startswith("--")}
        rec = "r" in flags.lower() or "--recursive" in longs
        force = "f" in flags or "--force" in longs
        targets = [a for a in words[1:] if not a.startswith("-")]
        if rec and force and any(re.sub(r"/{2,}", "/", t) in DANGER_RM for t in targets):
            return "broad recursive delete; name exact paths"
    return None


def check_line(cmd, depth=0):
    """None, a block reason, or (ASK, reason) for a whole command line."""
    bodies = [m.group(3) for m in HEREDOC.finditer(cmd)]
    cmd = HEREDOC.sub(lambda m: m.group(0).split("\n", 1)[0] + "\n", cmd)  # here-doc text is data, not commands
    try:
        cmds = list(simple_commands(cmd))
    except ValueError:  # unbalanced quotes: check each piece of the raw line, so nothing after the quote is skipped
        cmds = [p.split() for p in re.split(r"[;\n&|()]+", cmd)]
    if ATTRIBUTION.search("\n".join(bodies) + cmd) and any(
            (strip_prefix(w)[:1] and strip_prefix(w)[0].rsplit("/", 1)[-1] == "git" and git_sub(strip_prefix(w))[0] == "commit")
            for w in cmds):
        return "the owner is sole author: drop Co-Authored-By, Claude-Session and Generated-with lines"
    asks = []
    for words in cmds:
        why = check(words, depth)
        if isinstance(why, tuple):
            asks.append(why[1])
        elif why:
            return why
    return (ASK, "; ".join(asks)) if asks else None


def main():
    try:
        cmd = json.load(sys.stdin).get("tool_input", {}).get("command", "") or ""
    except Exception:
        # Fail closed: a guard that cannot read its input must not wave the command through.
        print("Blocked by session-playbook guard: could not read the hook input", file=sys.stderr)
        return 2
    if SECRET.search(cmd):
        print("Blocked by session-playbook guard: a secret-looking token is in the command line; "
              "read it from a file or a secret store", file=sys.stderr)
        return 2
    why = check_line(cmd)
    if isinstance(why, tuple):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask",
                                                 "permissionDecisionReason": "session-playbook: " + why[1]}}))
    elif why:
        print(f"Blocked by session-playbook guard: {why}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
