# Matt Pocock: agent-engineering practices (primary sources)

Researched 2026-12-07. Quotes are verbatim from the source text as fetched. Caveat: quotes from ai.engineer talk pages are the site's own captions/summaries of the talk (not a transcript), so treat them as close paraphrase of what he said; quotes from github.com/mattpocock/skills and aihero.dev are his own written words.

## Sources
- S1 "11 Tips For AI Coding With Ralph Wiggum", aihero.dev, updated 2026-01-08 — https://www.aihero.dev/tips-for-ai-coding-with-ralph-wiggum
- S2 "Getting started with Ralph", aihero.dev, updated 2026-01-08 — https://www.aihero.dev/getting-started-with-ralph
- S3 "Smart zone", AI Coding Dictionary, aihero.dev (undated) — https://www.aihero.dev/ai-coding-dictionary/smart-zone
- S4 Skills index + changelog (v1 2026-06-18 … v1.3 2026-10-05), aihero.dev — https://www.aihero.dev/skills
- S5 Skills repo README "Skills For Real Engineers" — https://github.com/mattpocock/skills (read 2026-12-07)
- S6 SKILL.md files in that repo (read 2026-12-07), paths under https://github.com/mattpocock/skills/blob/main/skills/ : engineering/tdd, implement, implement-spec, research, code-review, to-tickets, retro, diagnosing-bugs, wayfinder, setup-matt-pocock-skills; productivity/grilling, grill-me, handoff, writing-for-agents
- S7 Sandcastle "Why Sandcastle" — https://github.com/mattpocock/sandcastle (docs/guide/why-sandcastle.md; published at aihero.dev/sandcastle)
- S8 AI Engineer talk pages (see section 6)
- S9 Pragmatic Engineer podcast "AI Skills with Matt Pocock", 2026-09-17 — https://newsletter.pragmaticengineer.com/p/ai-skills-with-matt-pocock (episode summary by Gergely Orosz; not Matt's own text)
- S10 AI Hero workshop page "Feedback loops" (June 2026 cohort) — https://www.aihero.dev/workshops/feedback-loops~htuha

## 1. Being ambitious with coding agents (AFK, Ralph loops, task size, parallelism)
- **Practice:** Ralph = run the same prompt in a loop and let the agent pick the next task — "the agent chooses the task, not you" (S1, 2026-01-08)
- **Practice:** Distinguish HITL (watch/steer, like pair programming) from AFK (unsupervised); cap AFK runs — "always cap your iterations." (S1, 2026-01-08); loop arg "Caps the loop to prevent runaway costs." (S2)
- **Practice:** One task per iteration, commit each — prompt says "ONLY DO ONE TASK AT A TIME." which "Forces small, incremental commits." (S2, 2026-01-08)
- **Practice:** Explicit completion signal the script checks: output "<promise>COMPLETE</promise>" when the PRD is done (S2)
- **Practice:** Define done before running — "you need to define what 'done' looks like" (S1)
- **Practice:** Keep AFK work items small — "For AFK Ralph, keep PRD items small." / "Never outrun your headlights." (S1)
- **Practice:** Do risky/unknown work first, HITL for early architecture — "nail down the hard stuff first." (S1)
- **Practice:** Sandbox AFK agents (Docker) — "essential insurance against runaway agents." (S1); Sandcastle exists so an agent is "safe to leave alone… Run several agents in parallel, each on its own piece of work. Chain agents into a pipeline" (S7)
- **Practice:** Ambition costs tokens — "In AI coding, you have to pay to play." (S1)
- **Practice:** Label each ticket AFK or HITL; only AFK ones go to the loop — "tasks suitable for unattended execution are identified as AFK" (S8 workflow talk, AIE Europe 2026)
- **Practice:** Parallelize via task graph: tickets have blocking edges, so there is "a **frontier** of tickets which are ready to be grabbed"; run "a fresh **implementer subagent** for each ticket, each in its own worktree" in the background "for maximum concurrency" (S6 implement-spec)
- **Practice:** For work bigger than one session, plan as a map of decision tickets ("wayfinder"), each ticket "either **HITL**… or **AFK**"; research tickets are AFK subagents (S6 wayfinder)
- **Practice:** Move to cloud agents that "run when he closes his laptop" (S9 summary, 2026-09-17) [summary by interviewer]
- **Practice:** Human keeps strategy — "AI can act as a capable tactical programmer, but the human must retain strategic ownership of the system." (S8 fundamentals talk caption)

## 2. Hill climbing / feedback loops
- **Practice:** Feedback rate is the speed limit; README quotes Pragmatic Programmer — "Always take small, deliberate steps. The rate of feedback is your speed limit. Never take on a task that's too big." (S5)
- **Practice:** Without feedback the agent is blind — "Without feedback on how the code it produces actually runs, the agent will be flying blind." Fix: "static types, browser access, and automated tests." (S5)
- **Practice:** Gate commits on checks — "The best setup blocks commits unless everything passes." (S1)
- **Practice:** Each Ralph iteration runs "Run your tests and type checks." (S2)
- **Practice:** Red-green loop, one vertical slice per cycle — "**Red before green.** Write the failing test first, then only enough code to pass it." / "One seam, one test, one minimal implementation per cycle." (S6 tdd)
- **Practice:** Avoid horizontal slicing (all tests first) — "Bulk tests verify _imagined_ behavior"; each test is "a **tracer bullet** that responds to what the last cycle taught you." (S6 tdd)
- **Practice:** Debugging = build a loop that goes red first — "Build the right feedback loop, and the bug is 90% fixed." (S6 diagnosing-bugs)
- **Practice:** Loop variants beyond features — coverage, duplication, linting, entropy loops (S1) [paraphrase of list]
- **Practice:** Turn repeated mistakes into deterministic checks — a mechanical violation "gets a deterministic check, full stop… Default to building the check over writing the rule." (S6 retro)
- **Practice:** A repo without guardrails is itself a defect — "a repo with no **guardrail** (no pre-commit hook and no CI job running its lint/typecheck/test command) is itself a finding" (S6 retro)
- **Practice:** "Code may be cheaper now, but unchecked code is still expensive." (S10, June 2026)

## 3. Research / planning before coding
- **Practice:** Grill first, every time — misalignment is the top failure; grill skills "help you align with the agent before you get started… Use them _every_ time you want to make a change." (S5)
- **Practice:** Grilling mechanics: map a design tree, ask the whole frontier per round with a recommended answer — "number each question and give your recommended answer." (S6 grilling)
- **Practice:** Agent finds facts, human makes decisions — "Finding _facts_ is your job, never the user's… dispatch a sub-agent with a fresh context window to find it" (S6 grilling)
- **Practice:** Don't act until shared understanding is confirmed — "Do not act on it until the user confirms you have reached a shared understanding." (S6 grilling)
- **Practice:** Pipeline: grill -> PRD/spec -> tickets -> implement. PRD "captures the destination: the problem, proposed solution, user stories, implementation decisions"; issues are "independently actionable issues with explicit blocking relationships" (S8 workflow talk caption)
- **Practice:** PRD as living tracker — "a living TODO list rather than a waterfall document." Progress file "short-circuits that exploration." (S1)
- **Practice:** Tickets are vertical slices sized for one context — "Each slice is sized to fit in a single fresh context window"; "Any prefactoring should be done first" (S6 to-tickets)
- **Practice:** Shared domain language (GLOSSARY.md, formerly CONTEXT.md) + ADRs cut tokens — agents "use 20 words where 1 will do"; agent "spends fewer tokens on thinking" (S5)
- **Practice:** Research via a background agent with fresh context, primary sources only — "Follow every claim back to the source that owns it." Write findings to one cited Markdown file (S6 research)
- **Practice:** Answer design questions with throwaway prototypes ("code you then delete") (S4)

## 4. Verification of agent work
- **Practice:** Don't trust unverified output — "Great programmers don't trust their own code." (S1)
- **Practice:** Review in a fresh context, not the implementing session — "Automated review belongs in the implementation pipeline, but it should happen in a fresh context" (S8 workflow talk caption)
- **Practice:** Two-axis review as parallel isolated subagents: Standards and Spec, "run as **parallel sub-agents** so they don't pollute each other's context"; don't merge/rerank the axes (S6 code-review)
- **Practice:** Spec axis checks missing requirements, scope creep, wrong implementations, quoting the spec line each time (S6 code-review)
- **Practice:** Green CI is not proof — "It does not establish that the change is ready to merge." (S8 PR bottleneck caption, AIE Code 2025)
- **Practice:** Beware weak tests: tautological assertions ("passes by construction"), implementation-coupled mocks (S6 tdd); tests asserting constants or stubs hiding failures (S8 PR bottleneck)
- **Practice:** Review effort scales with reversibility/blast radius — "every one-way door receive review, while every two-way door need not." (S8 PR bottleneck caption)
- **Practice:** Reviewer agents should fix, not just comment — "A reviewer should reduce work, not generate comments"; "never write the same review comment twice." (S8 PR bottleneck caption)
- **Practice:** PR body must carry before/after evidence and a merge-danger call (one-/two-way door, blast radius) (S5 README, pr skill)
- **Practice:** Implement loop: "Run typechecking regularly, single test files regularly, and the full test suite once at the end." then code-review and commit fixes (S6 implement)
- **Practice:** Evolving view: less dogmatic on TDD for agents; now has agents "produce proof that their code works," with or without TDD (S9 summary, 2026-09-17) [interviewer's summary]

## 5. Context engineering, token efficiency, skills/CLAUDE.md conventions
- **Practice:** Smart zone vs dumb zone — "On frontier models, the dumb zone commonly begins around 125K-150K tokens"; "Clear or compact when the session bloats; don't push through." (S3); talk cites ~100K personal threshold (S8 workflow talk) 
- **Practice:** One task per session — "Doing one task per session gives each task the sharpest part of the session." (S3); "the longer you go, the stupider the output" (S1)
- **Practice:** Handoff docs instead of long sessions: start with timestamp, tell next agent to re-check state, "Do not duplicate content already captured in other artifacts… Reference them by path or URL instead." (S6 handoff)
- **Practice:** Orchestrator delegates all hands-on work to fresh-context subagents; communicate via **context pointers** — "Communication to and from subagents should be sparse." (S6 implement-spec)
- **Practice:** Exploration subagent writes notes to a shared dir so implementers don't re-explore (S6 implement-spec)
- **Practice:** CLAUDE.md/AGENTS.md "should be used incredibly sparingly, usually only for **navigation pointers** to other files." (S6 retro)
- **Practice:** Every always-loaded line costs — "Every model-visible skill adds another description to the context, consuming tokens on requests." (S8 skills talk caption); "Every word of an always-loaded pointer costs on every turn" (S6 writing-for-agents)
- **Practice:** Split skills into user-invoked (orchestrators, `disable-model-invocation: true`) and model-invoked (reusable discipline); "A user-invoked skill may invoke model-invoked skills, but never another user-invoked one." (S5)
- **Practice:** Progressive disclosure: "inline what every branch needs, and push behind a pointer what only some branches reach." (S6 writing-for-agents)
- **Practice:** Every step needs a checkable, exhaustive completion criterion — "The strongest criteria are both checkable and exhaustive."; vague bounds invite "premature completion" (S6 writing-for-agents)
- **Practice:** Use leading words (pretrained concepts like _tracer bullets_, _red_, _tight_) instead of sentences; state the positive, avoid negation ("Prompt the **positive**") (S6 writing-for-agents)
- **Practice:** Prune: deletion test for no-ops — "an instruction the model already obeys by default pays load to say nothing"; don't cache what the environment already says (package.json, --help); fight "sediment" (S6 writing-for-agents; S8 skills talk)
- **Practice:** Skill quality rubric: trigger, structure, steering, pruning; verify steering by checking whether the term "actually appears in the agent's work and changes the resulting plan" (S8 skills talk caption)
- **Practice:** Tell the agent what quality bar the repo is — "Agents amplify what they see." (S1); deep modules (simple interface, lots behind it) are easier for agents to navigate and test (S5, S8 fundamentals)
- **Practice:** Post-session retro improves the environment (navigation, checks, standards, steering files), most severe first (S6 retro)
- **Hooks:** Only hook guidance found: pre-commit hooks / git hooks blocking commits on failing checks (S1, S6 retro, S10); Sandcastle has its own run hooks doc (S7). No Claude Code-specific hooks config from him found. [gap]

## 6. Talks (recorded)
| Title | Event | Date | URL |
|---|---|---|---|
| Fixing the PR Bottleneck | AI Engineer Code 2025 | 2025 (exact date not shown) | https://www.youtube.com/watch?v=LlgiOCmFG_w (page: https://ai.engineer/talks/LlgiOCmFG_w-fixing-pr-bottleneck) |
| Full Walkthrough: Workflow for AI Coding (workshop, ~1:36) | AI Engineer Europe 2026 | uploaded 2026-04-24 | https://www.youtube.com/watch?v=-QFHIoCo-Ko (page: https://ai.engineer/talks/-QFHIoCo-Ko-ai-coding-workflow) |
| "Software Fundamentals Matter More Than Ever" | AI Engineer Europe 2026 | 2026 (exact date not shown) | https://www.youtube.com/watch?v=v4F1gFy-hqg (page: https://ai.engineer/talks/v4F1gFy-hqg-software-fundamentals-for-ai-coding) |
| Building Great Agent Skills: The Missing Manual | AI Engineer World's Fair 2026 | 2026 (exact date not shown) | https://www.youtube.com/watch?v=UNzCG3lw6O0 (page: https://ai.engineer/talks/UNzCG3lw6O0-building-great-agent-skills) |
| AI Skills with Matt Pocock (podcast) | The Pragmatic Engineer | 2026-09-17 | https://youtu.be/4DhcSPkEbwI (page: https://newsletter.pragmaticengineer.com/p/ai-skills-with-matt-pocock) |

Written equivalents: the skills repo README (S5) mirrors the "Software Fundamentals" talk's four failure modes; S1/S2 mirror Ralph content; ai.engineer talk pages carry captioned summaries. Not attributable to him: "Ralph Loops: Build Dumb AI Loops That Ship" (AIE Europe 2026) is by Chris Parsons.

## Gaps / not found
- gh API access to mattpocock repos was blocked in this session; SKILL.md files were read via raw.githubusercontent.com.
- No formal-verification material (proof assistants, model checking) from him; his "verification" = types, tests, fresh-context review, proof-of-work evidence in PRs.
- Exact dates for 3 AIE talks not shown on pages; YouTube fetched once only (-QFHIoCo-Ko).

## Concrete rules for a coding-agent SKILL.md
1. Grill the user over a design tree before acting; ask the whole frontier each round with a recommended answer; look up facts yourself. (https://github.com/mattpocock/skills/blob/main/skills/productivity/grilling/SKILL.md)
2. Turn the agreed plan into a spec, then vertical-slice tickets with blocking edges, each sized to one fresh context window. (https://github.com/mattpocock/skills/blob/main/skills/engineering/to-tickets/SKILL.md)
3. Label every ticket AFK or HITL; send only AFK tickets to unattended loops, in a sandbox, with an iteration cap. (https://www.aihero.dev/tips-for-ai-coding-with-ralph-wiggum ; https://ai.engineer/talks/-QFHIoCo-Ko-ai-coding-workflow)
4. Do one task per iteration/session, commit it, and emit an explicit completion signal. (https://www.aihero.dev/getting-started-with-ralph)
5. Work red-green in vertical slices at agreed seams: one failing test, minimal code, repeat. (https://github.com/mattpocock/skills/blob/main/skills/engineering/tdd/SKILL.md)
6. Block commits unless typecheck, tests and lint pass; run typecheck and single tests often, the full suite at the end. (https://www.aihero.dev/tips-for-ai-coding-with-ralph-wiggum ; https://github.com/mattpocock/skills/blob/main/skills/engineering/implement/SKILL.md)
7. Orchestrate; delegate hands-on work to fresh-context subagents in their own worktrees, running the ready frontier in parallel, and talk to them through sparse context pointers. (https://github.com/mattpocock/skills/blob/main/skills/engineering/implement-spec/SKILL.md)
8. Review in fresh context with two parallel isolated reviewers, Standards and Spec; do not merge their findings. (https://github.com/mattpocock/skills/blob/main/skills/engineering/code-review/SKILL.md)
9. Clear or hand off before the dumb zone (~100-150K tokens); write handoffs that point to artifacts instead of copying them. (https://www.aihero.dev/ai-coding-dictionary/smart-zone ; https://github.com/mattpocock/skills/blob/main/skills/productivity/handoff/SKILL.md)
10. Keep CLAUDE.md to navigation pointers; push branch-only material behind pointers; delete any line that fails the no-op test. (https://github.com/mattpocock/skills/blob/main/skills/engineering/retro/SKILL.md ; https://github.com/mattpocock/skills/blob/main/skills/productivity/writing-for-agents/SKILL.md)
11. When the same mistake recurs, build a deterministic check (lint rule, pre-commit hook, CI job) instead of adding a prose rule. (https://github.com/mattpocock/skills/blob/main/skills/engineering/retro/SKILL.md)
12. Keep a GLOSSARY.md of domain terms and use them in code, tickets and prompts to cut tokens. (https://github.com/mattpocock/skills)
