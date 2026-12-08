# poteto (Lauren Tan): research notes

Identity check: GitHub profile github.com/poteto ("lauren poteto") bio: "Software Engineer @xai-org & @react compiler core team"; orgs @reactjs, @anysphere (Cursor), @xai-org; pins cursor/plugins (https://github.com/poteto, fetched 2026-12-07). pstack README credits poteto (x.com/poteto), who has worked "at Meta, Netflix, and Cursor" and is on the React Compiler core team. Maven lists her as "Member of Technical Staff at Cursor" (Aug 2026). By Nov 2026 she works on Grok Bot at SpaceXSI/xAI (per Teamday write-up of her AI Engineer talk; secondary).

Access notes: the GitHub API was blocked for this session (repo not enabled); raw/blob curl returned 403. All pstack content below was read through WebFetch of github.com blob pages. Those pages return a summary with short verbatim fragments. Quotes are those fragments. YouTube was rate-limited twice and was not read.

## Sources
Primary (her own repo/pages):
- P1 pstack README: https://github.com/cursor/plugins/blob/main/pstack/README.md
- P2 poteto-mode SKILL.md: https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/SKILL.md
- P3 Guide ch.7 "Run work while you sleep": https://github.com/cursor/plugins/blob/main/pstack/docs/guide/07-overnight.md
- P4 Guide ch.6 "Verify and ship": https://github.com/cursor/plugins/blob/main/pstack/docs/guide/06-verify-and-ship.md
- P5 hillclimb playbook: https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/hillclimb.md
- P6 autonomous-run playbook: https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/autonomous-run.md
- P7 create-formal-verification-skill: https://github.com/cursor/plugins/blob/main/pstack/skills/create-formal-verification-skill/SKILL.md
- P8 principle guard-the-context-window: https://github.com/cursor/plugins/blob/main/pstack/skills/principle-guard-the-context-window/SKILL.md
- P9 swarm SKILL.md: https://github.com/cursor/plugins/blob/main/pstack/skills/swarm/SKILL.md
- P10 Claude Code harness mapping: https://github.com/cursor/plugins/blob/main/pstack/docs/harness/claude-code.md
- P11 Guide ch.3 "Understand the code": https://github.com/cursor/plugins/blob/main/pstack/docs/guide/03-understand.md
- P12 Guide ch.9 "Make it yours": https://github.com/cursor/plugins/blob/main/pstack/docs/guide/09-make-it-yours.md
- P13 Guide index: https://github.com/cursor/plugins/blob/main/pstack/docs/guide/README.md
- P14 GitHub profile: https://github.com/poteto
Secondary (write-ups/transcripts of her talks; speaker labels or wording not verified against video):
- S1 Teamday write-up, AI Engineer talk "11,000 Agent PRs a Month, 0.5% Reverted": https://www.teamday.ai/ai/lauren-tan-spacexsi-grok-bot-11000-agent-prs-lint-rules
- S2 SozAI transcript "Lauren Tan Reveals How 30+ AI Agents Ship PRs While You Sleep": https://sozai.app/transcript/lauren-tan-30-ai-agents-ship-prs/
- S3 SozAI transcript "SpaceX AI Engineer Lauren Tan: Part 1": https://sozai.app/transcript/spacex-ai-engineer-lauren-tan-part-1/
- S4 Redreamality analysis "Trust First, Then Parallel": https://redreamality.com/blog/lauren-tan-poteto-trust-before-parallel/
- S5 Maven lesson page: https://maven.com/p/e23d9c/how-cursor-turned-ai-agents-into-better-engineers
- S6 Teamday person page: https://www.teamday.ai/ai/people/lauren-tan

## 1. Being ambitious (task size, long runs, parallel agents)
- **Practice:** Earn trust in one agent first, then parallelize ("fearless parallelism"): run several agents, each started with poteto-mode. — "fearless parallelism" (P1, fetched 2026-11)
- **Practice:** Long unattended runs are the goal; poteto-mode plus /loop lets the agent run "for many hours without sacrificing rigor" (P1)
- **Practice:** Don't automate an untrusted loop. — "A loop you don't trust just produces unchecked work faster, and the mess compounds with every iteration." (P3)
- **Practice:** Gate autonomy on preconditions (done by hand once, right tools, stages prove work, failures turned into checks). — "Make the loop autonomous only after all four hold. Until then, run it while you watch." (P3)
- **Practice:** Coordinator does not code; it directs subagents. — "The coordinator doesn't write code. It directs subagents, which run in the cloud by default." (P3)
- **Practice:** One owner agent per PR; nobody merges on its own verdict. — "Each PR gets one owner agent that carries it from build through merge, and no owner merges on its own verdict." (P3)
- **Practice:** Never block on the human; proceed and let them correct. — "Proceed, present the result, let the human course-correct." (P2); principle never-block-on-the-human (P1)
- **Practice:** Ambition is measured in quality, not lines: write less, better code. — "if you want to go fast, go deep first." (P1)
- **Practice (talk):** Throughput comes from investing in the environment. — "the new job of the engineer is really to to spend time on the environment." (S2, transcript; attribution via page title); "My agents now work 24/7." (S2). Teamday reports ~3,000 PRs/month personally and ~11,000 PRs/month team-wide with ~0.5% reverts [paraphrase-unverified, S1]
- **Practice (talk):** "Throughput comes from trust, not from opening more agents." (S4, analyst's wording of her point, not a verified direct quote)

## 2. Hill climbing / eval-driven loops
- **Practice:** Fix metric, direction and stop predicate before starting. — "fix one metric, the direction that counts as better, and a checkable stop predicate" (P5)
- **Practice:** Single repeatable harness command; confirm it discriminates easy vs hard, then freeze it. — "one repeatable command emits the metric" (P5)
- **Practice:** Baseline + green regression gate before any change. — "Record the baseline metric and a green run of the regression gate" (P5)
- **Practice:** Keep/revert strictly. — "Accept only when the metric moves past noise and the gate stays green. Otherwise revert the change in full." (P5); "one change, one measurement, keep or revert" (P5)
- **Practice:** Log every attempt in a gitignored decision log, read before each attempt. — "Log the row either way, kept or reverted." (P5)
- **Practice:** Ground each hypothesis in a concrete mechanism from an architecture model; one hypothesis per iteration; commit accepted fixes separately [from P5 step list]
- **Practice:** Plateau handling. — "On a stall, several rejects in a row, pivot category, combine near-misses" (P5); "A plateau means pivot, not stop, and the finish condition never quietly relaxes to declare victory." (P3)
- **Practice:** Durations are not goals. — "a duration is not a finish condition." (P3)
- **Practice:** Evals for skills: run same task per variant, blind candidates, single judge, then read outputs yourself. — "Read every output yourself before accepting the verdict." (P12); talk: "Eval unit test your skills basically." / "you can sort of hill climb them" (S3)

## 3. Research before building
- **Practice:** Investigate before editing; ask for findings, not fixes. — "Editing code you don't understand is how subtle regressions ship, and that's as true for the agent as for you." (P11)
- **Practice:** /how fans out several read-only explorers in parallel for big subsystems; /why starts from source control then queries every evidence source MCPs expose, reporting null results (P11). — "starts from source control, then queries whatever evidence categories your MCPs expose" (P11)
- **Practice:** Separate evidence from inference. — "The report cites everything, separates direct evidence from inference, and says "appears to" when the record is thin." (P11)
- **Practice:** Planning is not default; code is the spec, but /architect settles types and module structure first, and arena races design candidates. — "the best spec is code" (P1)
- **Practice (talk):** "stop hallucinating actually go and search up look up the code" (S3)

## 4. Verification of agent work
- **Practice:** Verify the real artifact. — "Verify against the real artifact, not a proxy or "it compiles"." (P2, principle prove-it-works)
- **Practice:** Small verifiable units. — "Break work into small units that each end in a check, verify each before the next, and order delivery so the sequence proves itself." (P2)
- **Practice:** Define done in the first prompt; evidence over prose. — "A confident reply without evidence is a warning sign." (P4); "An artifact beats a plausible explanation" (P4)
- **Practice:** Separate author and judge. — "The agent that judges a change is never the one that wrote it." (P4); /interrogate uses cross-family model reviewers (P1)
- **Practice:** Generate a project-local verify-<app> skill (Launch, Doctor, Drive, Evidence, Cleanup + feature map) and maintain it (P4)
- **Practice:** Formal verification: pick strongest property, cheapest tool (TLA+ default model checker; code-level verifier; proof assistant/SMT when needed; property-based testing fallback). — "Choose the strongest such target in the repo, not the one that is easiest to verify." (P7)
- **Practice:** Prove checks can fail via fault injection. — "Show each property failing on a broken variant of the code it guards, such as a removed check or a reordered step." (P7); "a check you've never seen fail proves nothing" (P4)
- **Practice:** Never weaken to pass; scope claims. — "Do not weaken the property or the model until it passes" (P7); "A pass covers the model or the bound, not the whole system." (P7)
- **Practice:** Benchmark-checklist vets speedups → faster/slower/no difference/inconclusive (P4); principle explain-the-number (P1)
- **Practice:** Babysit never merges. — "Babysit stops at merge-ready. It never merges, even with everything green" (P4)
- **Practice (talk):** "the most important skill you should have in your toolbox when you work with agents is verification." (S3); formal methods (TLA+, Lean) "certainly not a silver bullet" (S1, quoted in write-up)

## 5. Context engineering, token efficiency, skills/hooks/CLAUDE.md
- **Practice:** Route bulk to subagents. — "Route bulk to subagents; keep summaries in the main thread, not raw payloads." (P8)
- **Practice:** Read only what's needed; inline frequently used content. — "If a file isn't needed for the current task, skip it." / "Keep frequently used content inline." (P8)
- **Practice:** Background subagents with file pointers instead of inlined context; own their output. — "You own every subagent's work. Review the diff and write your own summary, don't pass through what it said." (P2)
- **Practice:** Self-contained worker briefs. — "Every brief stands alone. Include the goal, scope, exact slice or race arm, how to verify, and what to report." (P9); "Give each worker its own writable output when it writes." (P9); "A gap does not count as a pass." (P9)
- **Practice:** Declare race selection rule before spawning; respawn once on missing evidence (P9)
- **Practice:** Router skill: match task → playbook, copy steps verbatim into todolist. — "Open a todolist whose first items are the matched playbook's steps, copied in verbatim, before any task-specific todos." (P2)
- **Practice:** Encode lessons in structure; prose rules last. /correct order: architecture → types/lint/CI → tests → written rules. — "Make the mistake impossible with architecture or a better data structure." (P12); "A class counts once it has happened twice." (P12)
- **Practice (talk):** prefer deterministic checks to more rules: "think about how you can make that a deterministic check" (S1); bans ~99% of code comments, enforced by lint [paraphrase-unverified, S1]; "agents love shortcuts, so make the shortcut the correct path" (S4, analyst wording)
- **Practice:** /reflect mines a session with parallel reviewers, proposes skill edits only on approval; /automate-me mines transcripts into a personal mode skill (P12)
- **Practice (Claude Code):** Skills live in .claude/skills or ~/.claude/skills; CLAUDE.md (or AGENTS.md) is the rules file; readonly subagent → Explore; "Subagents run in the background by default and notify you when they finish." (P10); "Never put its role lines in `CLAUDE.md` or `AGENTS.md`." (P10)
- **Practice:** Resume-safe runs: pause-safely playbook writes a resume note; "Saying "keep going" never triggers a pause." (P3)

## 6. Talks / recorded sessions
- AI Engineer talk, "11,000 Agent PRs a Month, 0.5% Reverted" (title per Teamday), AI Engineer YouTube channel, video ID O_zcc6Xl12g, dated 2026-11-14 per S1: https://www.youtube.com/watch?v=O_zcc6Xl12g (not fetched: rate-limited twice). Write-ups: S1, S6.
- Livestream (planned for Cursor Compile London, delivered as Grok Bot livestream), ~38 min, X post 2026-09-21: https://x.com/poteto/status/2102050467505430555 (per S4; not fetched). Analyzed in S4.
- Maven free live lesson "How Cursor Turned AI Agents Into Better Engineers" (with Colin Matthews), 2026-08-12, Zoom: S5.
- Y Combinator Lightcone podcast "Roman Ugarte and Lauren Tan on Grok Bot's AI Coworkers", Nov 2026 (per S6; write-up https://www.teamday.ai/ai/roman-ugarte-lauren-tan-grok-bot-ai-coworkers-trust-ladder; original URL not found).
- Transcripts of uncertain source video: S2, S3 (SozAI; no channel/date/YouTube URL given).
- Written versions: the pstack guide (P13) is the closest written form of her method.

## Concrete rules for a coding-agent SKILL.md
1. Route every task to a named playbook and copy its steps verbatim into the todo list before task-specific items. (P2)
2. State "done" as a checkable predicate before the first iteration; never relax it, and never use a duration as the goal. (P6, P3)
3. Hill-climb with one frozen harness command, a recorded baseline and green regression gate; one change per iteration; keep only past-noise wins, else revert fully; log every attempt. (P5)
4. On a plateau, pivot hypothesis category or combine near-misses; do not stop. (P5, P3)
5. Investigate before editing: fan out read-only explorers, cite evidence, separate evidence from inference, report null results. (P11)
6. Verify against the real artifact in small units; "it compiles" and a confident reply are not evidence. (P2, P4)
7. The judging agent is never the authoring agent; no agent merges on its own verdict. (P4, P3)
8. For high-cost invariants, add formal/property checks, show each one failing on a broken variant, never weaken it to pass, and state its bound. (P7)
9. Send bulk work to subagents with standalone briefs (goal, scope, verify method, report format, own output path); keep only summaries in the main thread; a gap is not a pass. (P8, P9)
10. Own subagent output: review diffs and write your own summary. (P2)
11. When a mistake recurs twice, encode the fix as architecture, then types/lint/CI, then tests, and only last as a prose rule. (P12)
12. Make loops autonomous only after you have run them by hand and every stage proves its work; until then, watch. (P3)
