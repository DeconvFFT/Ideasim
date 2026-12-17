# Review (detail for SKILL.md §5)

Tags in square brackets are gap IDs from research/notes/GAP-LIST.md.

## Who reviews

- One reviewer with fresh context reads the diff for a normal PR. Many agents only (a) as behaviour testers driving the running app after the diff review [G-100], (b) for sweeps, migrations or big batches, or (c) when every finding is then verified or disproved (tension T1).
- The reviewer gets REVIEW.md, earlier-round findings, past failures, the committed plan and an optional one-line focus note naming the risk area [G-104]. It gets no author narrative or self-assessment (tension T6).
- Commit the read-only reviewer and disprover as `.claude/agents/disprover.md` (tools Read, Grep, Glob; preloads REVIEW.md), from templates/agents/disprover.md, and review PRs in an isolated checkout [G-109]. Pin its exact model ID so verdicts stay comparable; rescore it when the pin moves [G-382].
- For long multi-step tasks, the advisor (`/advisor opus`) helps choose an approach: before committing to one, when an error keeps coming back, and before calling the task done. It counts only when an Advising line shows in the transcript, and it doesn't replace the fresh-context reviewer, which judges the diff (tension T22) [G-259].
- For subjective quality (design, API shape), a rubric-driven verifier may grade it [G-105]. To compare two versions of a prompt, skill or output, use a blind comparator [G-106].

## What a finding looks like

- Use the REVIEW.md template (templates/REVIEW.md) at the root of the default branch: what counts as a failure, what Important means, the nit cap, paths to skip, file:line evidence, what not to report. Nit caps and exclusions live there [G-088].
- Tag each finding Important, Nit or Pre-existing, read the diff with the code around it, and rank by severity [G-091]. Pre-existing findings are reported but don't block; important adjacent bugs get their own task (tension T15).
- Each finding has a stable ID, a "Why this was flagged" section and a Verification line naming the file:line that was checked [G-331].
- Flag real failure paths, not hypothetical ones. A finding that adds complexity must name the failure it prevents [G-102] (tension T10).
- Verify each finding before reporting it: reproduce it with a failing test or command, or send it to a fresh agent told to disprove it. Drop what can't be confirmed [G-096].
- The reviewer flags CLAUDE.md lines the change makes stale or that the code now breaks [G-366].

## Depth and risk

- Three risk tiers, each with its action: low, merge on green; feel or UX, a person tries it; data format or public contract, a person reads the code. Tie-break to the higher tier; high risk needs a human reviewer [G-094]. Start the tiers strict and loosen one only with evidence (reverts, review precision) [G-369].
- A change that sets a pattern other code will follow (a new abstraction, a first use of a library) gets a person reading or checking its evidence, whatever its tier [G-358].
- Scale depth to the change: a light pass for trivial diffs, deeper passes or higher effort for data, auth, money, deploys or checks [G-095].
- When a change can't be shown low-risk, change the design to shrink the risky surface [G-107].
- If you can't say what the checks would miss, ask for a real review instead of a quick approval [G-098].
- The human reviewer checks intent and the named core constraints, not every line [G-103]. When reviewing with `/diff`, expand the hidden test and generated files and read the Current view; turn views miss edits made through shell commands [G-306].
- After each turn that edits files, step through each edit (file, before, after) against the intent [G-101].

## Convergence

- After round one, re-review only new changes, don't reopen closed findings, re-request review after new pushes, and answer findings on the PR. Each finding gets one answer (tension T16) [G-090].
- A fresh-context review that was cut short (API error, partial output marked incomplete, empty result) is not a pass: rerun it before answering findings [G-318].
- After opening a PR, keep watching it and feed CI failures and review comments back until it is green [G-108].
- Raise a change of direction early in the thread [G-099]. Redesign requests (new API, bigger scope) and unresolved security issues go to the owner at once, without waiting for the 3-round stop [G-352].
- When an earlier claim in the thread or PR turns out wrong, post the correction in the same place as soon as you find it [G-359].
- Act on PR comments only from the owner and named, trusted bots. An author filter is a convenience, not a security boundary, because comments can lead Claude to run commands and push [G-301].

## Who merges

- The person who prompted the change owns it. An agent never approves or merges its own PR; a person merges unless the owner says otherwise; turn off auto-merge (or auto-complete) on watched PRs, since resolving a thread can bring a merge about [G-092].
- Always-a-person paths (auth, billing, CI, release workflows, installers) go through CODEOWNERS and branch protection [G-093]. Branch protection requires conversation resolution, so a PR with an unanswered review thread can't merge [G-239], and dismisses stale approvals when new commits land, so an approval covers one commit [G-367]. See README.md, "Protect main".

## Reviewer quality

- Code owners write the checks for their code and tune them until they flag what the owner would. Each check and REVIEW.md rule carries an owner and a one-line why [G-246].
- Build a reviewer eval from past incidents and reverts, and rescore when prompts, tools or the model change [G-097]. Tune recall only up to the point where the next gain would overfit the eval: hold out a split and stop when the held-out score stops improving [G-247].
- When the same finding repeats, change the rule or prompt and regenerate instead of hand-patching [G-131].
- After every manual nudge or failed run, ask "What was Claude missing?" and add the answer to the prompt or setup so the next run needs no nudge [G-241].
