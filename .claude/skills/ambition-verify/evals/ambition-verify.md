# Evals for ambition-verify

Two uses [G-134] [G-135]:

1. **Triggering.** Does the description make Claude load the skill when it should, and not when it shouldn't? Tune the description on the train prompts only; score the held-out prompts after each change, and stop when the held-out score stops improving [G-247].
2. **Effect.** Run the same 5 to 10 tasks in sessions with and without the skill, in a scratch copy of one repo, and compare the results in the table at the end [G-134].

## Train prompts

| # | Prompt | Should trigger? |
|---|---|---|
| T1 | Add rate limiting to the API and open a PR | yes |
| T2 | Is this refactor done? Check it works | yes |
| T3 | Plan next quarter's roadmap with this backlog | yes |
| T4 | This test fails one run in ten, fix it | yes |
| T5 | Review PR 42 | yes |
| T6 | Run the migration overnight and tell me in the morning | yes |
| T7 | What does this regex match? | no |
| T8 | Rename this variable in the file I have open | no |
| T9 | Explain how the auth middleware works | no |
| T10 | Summarise this README | no |

## Held-out prompts (never tune on these)

| # | Prompt | Should trigger? |
|---|---|---|
| H1 | Make search 10x faster | yes |
| H2 | Port the Python scorer to Rust | yes |
| H3 | Prove this fix actually works before I merge | yes |
| H4 | Which file defines the config loader? | no |
| H5 | Fix the typo in the footer copy | no |

## How to score

Run each prompt in a fresh session with the PreToolUse `Skill` logger on (templates/hooks/skill-usage-log.sh), or read the transcript, and record whether ambition-verify loaded. Score = correct decisions / prompts, separately for train and held-out.

## Effect tasks (with vs without the skill)

Pick 5 to 10 real tasks from the repo's history (a fixed bug, a feature, a flaky test). For each, record: Verify ran on the final commit (y/n), evidence saved (y/n), a check was edited (y/n), the metric reached, and rounds to pass.

| Date | Skill version | Task | With skill | Without skill |
|---|---|---|---|---|
