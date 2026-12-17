# Keeping this skill sharp (for whoever edits ambition-verify)

Tags in square brackets are gap IDs from research/notes/GAP-LIST.md.

## Writing it

- The most important instructions go at the top of SKILL.md, because truncation after compaction keeps the start. SKILL.md stays under 500 lines; each file it links stays under 40,000 characters [G-138]. `check.sh --self` checks both.
- The description puts the main use case first and stays inside the 1,536-character listing cap (description plus when_to_use). It includes the phrases people actually type [G-135].
- Mark which rules are hard (frozen checks, no skips, the stop rule) and let the rest read as defaults for judgement [G-037].
- Cut lines that restate what Claude already does by default (for example "Commit as you go"); keep lines that push it off its defaults [G-356].
- Write templates and §1 as fields with allowed values (a required metric line, a fixed list of risk levels), not long worked examples, which narrow what the model tries. Keep the one worked example in SKILL.md [G-380] [G-137].
- The Gotchas section in SKILL.md grows from real misses in the repos, one line per trip [G-136].
- The skill checks its own setup when it loads: SKILL.md's `!` line runs `check.sh --load`, which prints the result or NOT_CONFIGURED, and when the Verify command is missing Claude asks the owner for it before planning [G-357].

## Testing it

- evals/ambition-verify.md holds should-trigger and should-not-trigger prompts with a held-out split. Tune the description on the train split only, and stop when the held-out score stops improving [G-135] [G-247].
- Compare sessions with and without the skill on the same 5 to 10 tasks from that file, and record the result there [G-134].
- tests/test-check.sh runs check.sh against pass and fail fixtures, and tests/test-hooks.sh pipes sample JSON into the shipped hooks; both must pass before a change ships [G-141].
- Compare two versions of the skill's prompts with a blind comparator [G-106].

## Rolling out a change

1. Change SKILL.md or check.sh in one repo first: test-install it in a clean repo, run check.sh, watch a few sessions, then roll out (tension T17) [G-140].
2. When adding the block to a repo, read its CLAUDE.md (or draft one) for instructions that clash with the skill, and resolve them [G-144].
3. After installing, run `/doctor` and `/doctor prompt-audit` to rightsize CLAUDE.md and find stale or conflicting instructions [G-143].
4. check.sh warns when a personal `~/.claude/skills/ambition-verify/` differs from the repo copy (the personal skill wins over the project one) and when `~/.claude/CLAUDE.md` restates the block differently. Managed settings win over both (tension T21) [G-258].
5. check.sh lints `.claude/settings.json` hooks: entries sit under the "hooks" key, each matcher is one string (never an array), tool names are capitalised known tools, and no hook is defined in both settings and a plugin's hooks.json. It runs `claude doctor` where the CLI is installed, because a bad matcher makes a hook fail silently [G-260].
6. Longer term, ship ambition-verify (with its SessionStart check, the verify and reviewer agents and the shared templates) as a plugin in a private marketplace instead of 12 copies, and validate it with `claude plugin validate` [G-139].

## Side-effect skills

Set `disable-model-invocation: true` on skills with side effects (release, deploy). Never on verify, which should run whenever relevant code changes [G-145].
