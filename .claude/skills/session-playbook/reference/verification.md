# Verification is the entrypoint

Source: poteto, "Verification is the entrypoint into the agentic loop", "The verification skill and the feature map", "Adversarial reviews mostly waste tokens next to empirical and formal verification", "Sprinkle empirical into your prompts", and pstack `create-verification-skill` / `maintain-verification-skill` (MIT). URLs in `sources.md`.

A repo needs a way for any agent to launch, drive and debug its app before it needs more skills. Without it, every session works this out again and "done" means a confident reply.

## The verify skill (`.claude/skills/verify-<app>/SKILL.md`)

Create it from `templates/verify-skill/SKILL.md`. Sections, as H2s, in this order:
- **Launch**: exact start command, readiness signal ("ready means usable, not just that a process answers"), teardown. Works from an empty data dir, migrations and seed data included. A CLI or TUI runs in its own PTY or tmux session per drive.
- **Doctor**: one read-only check: process, build or version, port owner, auth. Run before the first drive and after any failure.
- **Drive**: the harness recipe with real handles (ARIA labels, data attributes, routes, prompt strings), never coordinates.
- **Evidence**: what to capture and where. Default `notes/evidence/<date>-<feature>/`. Evidence must survive Cleanup.
- **Cleanup**: tear down only what this run started, by PID or session name, never by process name.
- **Helpers**: executable scripts, each with its invocation.

Refuse to drive a shared instance. Each agent that runs the app gets its own ports and data dir.

## The feature map (`.claude/skills/verify-<app>/features/`)

`features/README.md` lists every feature file as a link. One file per user-facing feature, from `templates/verify-skill/features/example-feature.md`, with exactly these H2s in order:
1. `Sub-features`
2. `How to get to it (user POV)`
3. `Driving it with <harness>` (name the harness, e.g. `Driving it with Playwright`)
4. `Gotchas`

Each file also has an `End state:` line naming what you observe when the feature works. Seed the map with the top 3 to 5 features.

`python3 <skill>/scripts/verify_skill_lint.py <repo>` checks the sections, the four H2s, the index, the end-state lines and that helpers are executable. It runs offline and changes nothing.

A generated skill that was never executed end to end is a draft. Prove it once, save the evidence, then call it done.

## Evidence rules

- Drive the real user path. No internal setters, test-only endpoints or seeded shortcuts past the step under test.
- Capture the action and the resulting state, and check side effects (files, DB rows, messages).
- Mocks only at a boundary production already isolates (owner rule 4: cloud and Claude API).
- Check what a dry-run mode really skips.
- Artifact by surface: UI screenshot or video, CLI transcript with exit code, API request and response body, job its output file or row.

## Match a reference

When the owner gives a screenshot, image, video frame or link to copy, that is the target. Replicate it exactly unless they say what to change.
1. Save the reference under `notes/evidence/reference/`. For a link, screenshot it at a fixed size (for example 1280x800).
2. Build, then screenshot the build at the same size and state.
3. Run `scripts/visual_diff.py REF.png BUILT.png --out notes/evidence/diff.png`. It prints the share of pixels that differ and the changed area, and exits 0 at or under `--max-diff` (default 2%), 1 above it, 2 on a size mismatch.
4. List each difference in words (spacing, type, colour, alignment, motion), fix the largest, repeat. Stop when it passes and a side by side look agrees, or say which differences remain and why.
5. A described look ("make it feel premium") gets a reference first: find 2 or 3 examples, ask which one, then match it.

Trial (D-18): the owner records a short video of using the app and points at problems. Turn it into a timestamped fix list, one line per issue, before touching code. A vision model reads the video where one is available.

## Keeping it true (gardening)

The map goes out of date fast. Run the maintain pass on events (PR merged) or daily at most often:
1. Index hygiene: every file listed, every link resolves.
2. One read-only agent per feature file explains the feature from source and flags drift with file paths.
3. Scan recent churn for surfaces with no feature file.
4. The coordinator alone drives every feature once (Doctor first).
5. Triage each issue: doc drift (fix the file), harness gap (fix the skill), product bug (report only, never edit product code in this pass).
6. Outcome: clean, changed (one branch of proven fixes, owner rules on PRs apply) or blocked (cause stated).

## Review

- The `judge` agent re-runs the verify command and reads the evidence. It never wrote the change.
- LLM code review is opt-in (`reviewer` agent). A finding counts once a runnable check confirms it. Same finding twice means build the check (`correct.md`).
- Review artifacts (video, screenshots, statecharts, checker output), not diffs. Sample PRs rather than reading every one.
- No adversarial debate on plans or specs before anything runs. Build a prototype and look at it.
- Add "prove empirically" to done-predicates and briefs.

## Verify swarm (release or large change)

One directed agent per feature file plus one or two chaos agents that use the app at random, each on its own instance. Findings: a regression from this change blocks it, an older bug becomes a ticket.
