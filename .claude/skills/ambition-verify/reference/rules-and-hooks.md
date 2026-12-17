# Rules, hooks and gates (detail for SKILL.md §3 frozen checks and §7)

Tags in square brackets are gap IDs from research/notes/GAP-LIST.md.

## Where a rule lives

| Kind of rule | Where it goes | Why |
|---|---|---|
| Must never happen | A deny rule in `.claude/settings.json`, or an exit-2 hook | Compaction loses rules held in conversation or prose [G-202] |
| Must always happen | CI, branch protection or a deny rule; CLAUDE.md and the skill only explain it | CLAUDE.md isn't enforced configuration (tension T12) [G-186] |
| Must survive compaction, and its why | Project-root CLAUDE.md, never path-scoped rules or a nested CLAUDE.md [G-184] | The root file is reloaded |
| Owner decisions and their reasons | CLAUDE.md or project memory, where every new session reads them [G-187] | Memory supplements written rules, never replaces them (tension T19) |

- An ignored CLAUDE.md line escalates to a hook, deny rule or CI, never to IMPORTANT or capitals [G-186].
- Keep CLAUDE.md to what Claude can't find on its own, written as commands it can check, under 200 lines [G-185].
- Survive compaction: CLAUDE.md carries a `# Compact instructions` section (templates/CLAUDE-block.md), and locally a SessionStart hook with matcher `compact` re-injects the bar, metric, kill line, Verify command and 3-round stop (templates/hooks/compact-reinject.sh) [G-120].

## Misses become checks

- First miss: one line in CLAUDE.md. Second miss (the owner corrects the same thing twice): it becomes a lint rule, test or script, and the CLAUDE.md line stays only where no check can express the rule (tensions T4, T20).
- A bug that got through gets the check that would have caught it, shown failing on the old code.
- A pattern becomes a standing rule only if it is readable from a diff, was seen in 2 or more PRs, survived an adversarial attempt to disprove it, and lands in a PR a person approved. Route repeats with the table in RELIABILITY.md (templates/RELIABILITY.md) [G-129].
- Keep a list of outcome misses (incidents, reverts, fix-forwards) with the change that caused each, in RELIABILITY.md, and mine `/insights` for repeated friction [G-130].
- Write a new check in plain English first. For a new skill, run it once on a fresh task and confirm it fires [G-133].
- Prune with evidence: the usage log or check history decides that a rule hasn't fired; test a rule with and without it; delete hooks that only encode preferences [G-132].
- When a check or deny rule blocks legitimate work, add the narrowest exception and say why, or do the step yourself. Never loosen the rule [G-126].

## Frozen checks

A change never edits the check that judges it.

- Frozen files are tests, lint rules, CI files, verify scripts, and every rule file: CLAUDE.md, REVIEW.md, CODEOWNERS, `.claude/` (settings, skills, agents, hooks), `.github/`, git hooks and MCP config. A PR that edits any of them lists them under "Checks this PR edits" as dependency changes [G-116]. `check.sh --diff <base>` finds them.
- The always-on guard is the settings.json PreToolUse hook on `Write|Edit|MultiEdit` (templates/hooks/frozen-checks.sh) plus Edit deny rules for paths no tool may change. A hook in a skill's frontmatter loads only after the skill is invoked, so it adds to the settings hook rather than replacing it [G-115].
- The verify skill learns between tasks, not during one: a fix to it goes in its own PR or under "Checks this PR edits", and the change under test is judged by the skill as it stood (tension T24) [G-390].
- Hooks are a second layer. Hard blocks belong in deny rules, and CI with branch protection is the backstop (tension T11).

## Writing hooks that fail closed

A hook that errors is skipped and the action goes ahead, unless you make it fail closed [G-262] [G-123]:

- Command type, deterministic, scripts under `.claude/hooks/`, reading `cwd` and paths from the JSON on stdin.
- To block, exit 2 (stderr goes to Claude) or exit 0 with deny JSON. Never exit 1: Claude Code treats exit 1 as a non-blocking error and the tool call runs.
- Set `"onFailure": "block"` on PreToolUse guards so a missing script or timeout blocks instead of passing. It has no effect on Stop hooks.
- If the hook can't parse its input, deny. Write deny text Claude can act on.
- Cover Bash rewrites (`sed -i`, `>` redirects, `tee`) and skill shell commands, not only Edit and Write.
- Test by piping sample JSON into the script and checking the exit code (`tests/test-hooks.sh` does this for the shipped hooks).
- If a hook shows in `/hooks` but doesn't fire, watch it with `claude --debug`.
- Text matching is a reminder, not a wall: keep the real block in CI or branch protection.

## Optional local hooks (templates/claude/settings.json)

- **Verify on Stop** (templates/hooks/verify-on-stop.sh): runs Verify when Claude tries to finish and blocks on failure. Claude Code ends the turn after 8 consecutive Stop-hook continuations (CLAUDE_CODE_STOP_HOOK_BLOCK_CAP), so the hook also checks `stop_hook_active` and gives up cleanly instead of looping [G-117].
- **Formatter or linter** on PostToolUse `Edit|Write`, where the repo has one [G-121].
- **Skill-use log** on PreToolUse with matcher `Skill` (templates/hooks/skill-usage-log.sh), so you can see whether ambition-verify triggers; local sessions only [G-127].
- Never put `check.sh --run` in a SessionStart hook. Command hooks are cancelled at their timeout (600 s by default; an older article's 60 s is overruled, contradiction C3), and a full Verify can take longer [G-122]. SessionStart runs `check.sh` without `--run`.

## Commit stamp and gate

- Every commit carries a trailer saying how it was verified: `Verified-by: <command> exit=<code>` or `Verified-by: none (<reason>)`. templates/hooks/commit-msg is a git hook with three modes set by AMBITION_VERIFY_GATE: `off`, `observe` (logs commits that would have been blocked) and `enforce` (rejects a commit with no trailer) [G-118].
- Any new gate runs in observe mode first, for 1 to 2 weeks, compared with what a person would have decided, before it enforces [G-119].

## Confirming the rules loaded

check.sh proves the files exist, not that a session loaded them. After installing or changing the setup, confirm at runtime with `/context`, `/status`, or an InstructionsLoaded hook [G-124].

## In CI

Run `check.sh --ci` and `check.sh --diff origin/<default>` in CI. CI mode fails closed: a missing piece is a FAIL, and "Verify: none yet" is a WARN that still exits 0. Add post-merge checks, and run the verify skill in CI once the local chain is stable [G-125]. If `git diff` fails (bad base, shallow clone), `--diff` reports FAIL rather than "no checks edited" [G-319], and names the fix: `git remote set-head origin <default-branch>` (or `--auto` after `git fetch origin`) when origin/HEAD is missing, `git fetch --unshallow origin` when the merge base needs history [G-320]. `--diff` also flags any weaker-isolation sandbox key added to a committed settings file (filesystem.disabled, allowNestedUserNamespaces, allowAppleEvents, enableWeakerNestedSandbox, enableWeakerNetworkIsolation) [G-313].
