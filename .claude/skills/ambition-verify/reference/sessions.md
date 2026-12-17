# Sessions, parallel work and unattended runs (detail for SKILL.md §10)

Tags in square brackets are gap IDs from research/notes/GAP-LIST.md.

## One session

- Name every session after its repo and task so it can be resumed and addressed [G-152].
- On long tasks keep NOTES.md (templates/NOTES.md: goal, status, decisions with their why, approaches tried) and edit it often, so it comes back after compaction [G-183]. Each progress entry is a fact that was checked before moving on, with its evidence [G-242].
- Watch context fill with `/context`. Past about 75%, wrap up and hand over [G-161].
- If a detour is too long to undo, or two corrections failed, discard it, write down what you learned, and restart clean [G-162].
- Commit and push work in progress on long or cloud tasks, before deleting a session or rewinding, and before reviewing a cloud diff [G-149]. Commit before running `/code-review --fix` in the background, since `/rewind` may not catch its edits [G-350].
- Mark low-confidence output with a `TODO(<task>): <reason>` tag for the next pass [G-164].
- Split a large effort into PRs by kind (fixes, simplifications, follow-ups); gaps review finds in the first fixes go into follow-up PRs [G-360].
- The end-of-job report says where the work is (path, branch, PR) and pastes the Verify summary lines [G-154]. Notify the owner (a Notification hook or a push) when evidence is ready or a decision is needed [G-196].

## Delegating

- Subagents don't inherit this skill. Restate the must-follow rules (frozen checks, Verify, the stop rule, untrusted input) in every delegation and spawn prompt [G-146].
- A check handed to a subagent must finish inside that subagent's run. A Bash command that hits its timeout moves to the background, and a background command owned by a foreground subagent ends when the subagent does, so a subagent that reports before its check finished has reported no result. Say so in the prompt, and count a missing result as a fail [G-326].
- Treat thread and subagent reports as claims to check [G-154].
- Send noisy work (test runs, logs, big reads) to subagents that return only a summary or the failures [G-159].
- Model allocation: smaller models for high-volume mechanical stages and simple subagents, the largest for hard judgement [G-165].
- When fan-out agents do too little per unit, tell them bluntly to do the whole unit and say which later check will catch mistakes [G-376].
- When work is split across agents or sessions, give each one the shared goal, and check that its own metric can't be met by working against that goal or another session's work [G-384].

## Parallel work

- Pick the mechanism with the docs' three questions: who coordinates the work, whether the workers need to talk to each other, and whether they edit the same files. Then choose: a subagent; `/batch` for 5 to 30 mechanical units; separate sessions; cloud threads; agent teams only for discussion-heavy work [G-160].
- Attended sessions stay at four or five at most, each named for its task, because attention is the limit, not compute. More work goes to unattended routines or queued tasks [G-392].
- Size fan-out to quota and token budget before launching, and cap concurrent subagents; ten sessions cost about 10x the quota [G-166].
- One worktree per parallel task: `.claude/worktrees/` in .gitignore, `.worktreeinclude` for dev secrets, worktree setup as one command in CLAUDE.md, symlinked node_modules, a baseRef of head when needed, copy gitignored files out before removing a worktree, and clean up leftovers [G-147]. Each worktree gets its own dev port (servers read PORT, never hard-coded) and its own database [G-148].
- Merge parallel branches in a set order and say which PRs must merge first. The session that lands a shared change tells the dependent sessions to rebase [G-150].
- If main is broken, wait for the fix and rebase. Don't patch around it in every branch [G-151].
- When several threads come back having guessed or stalled, the cause is usually one gap in the setup. Ask: "For every open thread, list what you asked it to do, what it assumed or couldn't reach, and what it's waiting on." Resolve the threads that started from a wrong assumption, fix the gap once in the instructions or environment, and send one thread before resending the rest [G-155].

## Cloud sessions

- Repository hooks load in single-repository cloud sessions. Multi-repo Project threads skip repo hooks and can skip skills, so must-follow rules also live in CLAUDE.md, the config is committed under `.claude/`, and the skill is enabled on the account (contradiction C13) [G-128] [G-157].
- Every repo used from cloud sessions has a setup script (under about 5 minutes) or a SessionStart hook gated on CLAUDE_CODE_REMOTE that makes Verify runnable there; confirm Verify runs in a cloud session once [G-065].
- Project instructions follow templates/project-instructions.md [G-156].
- Tasks that need local-only resources (a local database, a device, a private network) run as Remote Control threads and request a push when Verify finishes [G-158].

## Unattended runs

- Before any unattended run, answer five questions: what done is, how it's checked, what it may touch, when it stops (a turn or spend cap), and who signs off [G-039].
- Grant near-unrestricted autonomy only when all five hold: not mission-critical; stand-alone; deterministic and sandboxed (no file or internet access, no run-time model calls); not replacing a skill the owner wants to keep; not duplicating others' work. Otherwise keep the normal checks [G-284].
- A run that ends with text but no Verify output is a report, not done. Keep its parts in a checklist; when items are open and no blocker is stated, send one continuation naming them; stop after two or three automatic continuations and bring the evidence to the owner. Never mark done while a background command or subagent it started is still running, and never let a time budget drop the Verify step [G-266].
- Plan long `/goal` or unattended runs for automatic continue stopping after three usage-limit continuations and on any permission prompt, and keep the notes current enough that a fresh session can resume [G-307].
- For batch work, done means the output exists on disk. Rebuild the queue from disk and resume instead of restarting [G-163].
- Run a local PR watch or steward only where everyone who can land on the base branch, or comment on the PR, is trusted: the watch merges the base and runs its commands on your machine [G-351].

## Routines

- A prompt you send more than twice belongs in a skill or a scheduled routine.
- Patrol routines follow templates/patrol-routine.md: a self-contained prompt naming Verify, the evidence format, the PR template and the stop clause, ending "Otherwise stop", with time guardrails and a minimum scope. When its PR is unmergeable, add what Claude lacked [G-167]. Variants in that file: docs drift (daily, at most one PR) [G-393], the IMPOSSIBLE.md rerun when a new model ships [G-042], the weekly revert and kill summary [G-198], and the metric regression check [G-195].
- Unattended fixers carry this skill's rules through templates/steward-SKILL.md [G-111].
