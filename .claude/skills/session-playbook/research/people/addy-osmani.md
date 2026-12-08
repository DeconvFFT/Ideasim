# Addy Osmani: research findings (agents, loops, specs, verification, context)

Collected 2026-12-07. Quotes are verbatim from the pages listed. Where a fetch summary had no exact wording, the finding is marked [paraphrase-unverified]. Affiliation note: ai.engineer says he left Google in 2026, and his 2026 AI Engineer talks list him as Anthropic, Member of Technical Staff.

## Sources
- The 70% Problem (agentic-engineering glossary, undated) — https://addyosmani.com/agentic-engineering/the-70-percent-problem/
- The future of agentic coding: conductors to orchestrators (2026-01-02) — https://addyosmani.com/blog/future-agentic-coding/
- Code Review in the Age of AI (2026-01-05) — https://addyosmani.com/blog/code-review-in-the-age-of-ai/
- How to write a good spec for AI agents (2026-01-13) — https://addyosmani.com/blog/good-spec/
- Self-Improving Coding Agents (2026-01-31) — https://addyosmani.com/blog/self-improving-agents/
- The Code Agent Orchestra (write-up of O'Reilly AI CodeCon talk, 2026-03-26) — https://addyosmani.com/blog/code-agent-orchestra/ ; deck https://talks.addy.ie/oreilly-codecon-march-2026/
- Long-running Agents (2026-04-28) — https://addyosmani.com/blog/long-running-agents/
- Agent Skills (2026-05-03) — https://addyosmani.com/blog/agent-skills/
- The Orchestration Tax (2026-05-24) — https://addyosmani.com/blog/orchestration-tax/
- Loop Engineering (2026-06-07) — https://addyosmani.com/blog/loop-engineering/
- Agentic Code Review (2026-06-15) — https://addyosmani.com/blog/agentic-code-review/
- Software Factories, Light and Dark (2026-07-20) — https://addyosmani.com/blog/software-factories/
- Agentic Code Quality (2026-08-08) — https://addyosmani.com/blog/agentic-code-quality/
- Practical Loop Engineering (2026-08-14) — https://addyosmani.com/blog/practical-loop-engineering/
- Audit your Agent files (2026-08-27) — https://addyosmani.com/blog/audit-your-agent-files/
- Brownfield Agentic Engineering (2026-09-14) — https://addyosmani.com/blog/brownfield-agentic-engineering/
- agent-skills repo CLAUDE.md — https://raw.githubusercontent.com/addyosmani/agent-skills/main/CLAUDE.md (repo: https://github.com/addyosmani/agent-skills)
- AI Engineer speaker page — https://www.ai.engineer/speakers/addy-osmani
- JSNation US 2024 talk page — https://gitnation.com/contents/the-ai-assisted-developer-workflow-build-faster-and-smarter-today

Not yet read (from his homepage list; likely relevant): Agentic Autonomy Levels (https://addyosmani.com/blog/agentic-autonomy-levels/), Agentic Skill Decay (https://addyosmani.com/blog/agentic-skill-decay/), Context Engineering deck (https://speakerdeck.com/addyosmani/context-engineering-making-every-token-count).

## 1. Being ambitious with coding agents (scope, 70%, orchestration, parallelism)
- **Practice:** Expect AI to cover most of a task fast. Plan for the last part (edge cases, integration, review) to take the most time. — "AI gets you 70% of the way fast. The remaining 30% is where experienced engineers earn their keep." (https://addyosmani.com/agentic-engineering/the-70-percent-problem/, undated)
- **Practice:** Budget for that final 30%. — "That last 30% takes longer than the first 70%" (same URL)
- **Practice:** Conductor means guiding one agent closely. Orchestrator means dispatching autonomous agents on whole multi-step tasks. — "An orchestrator deals with autonomous agents that can plan and execute multi-step coding tasks with minimal intervention." (https://addyosmani.com/blog/future-agentic-coding/, 2026-01-02)
- **Practice:** Delegate asynchronously. The human's job is coordination, quality control and integration. — "the human focuses on coordination, quality control, and integration of the agents’ outputs." (same URL)
- **Practice:** Prefer several focused agents to one long-running generalist. — "Three focused agents consistently outperform one generalist agent working three times as long." (https://addyosmani.com/blog/code-agent-orchestra/, 2026-03-26)
- **Practice:** Try subagents first, before agent teams. — "Subagents are the simplest multi-agent pattern and the one you should try first." (same URL)
- **Practice:** Give each agent its own file-ownership boundary. — "Each agent only sees the files it owns." (same URL)
- **Practice:** Cap parallelism at what you can review. — "The right number of paralell agents is how many you can actually code review properly." (https://addyosmani.com/blog/orchestration-tax/, 2026-05-24)
- **Practice:** Human attention is the real limit. — "your cognitive bandwidth doesn't parallelize." (same URL)
- **Practice:** Size autonomy to how cheaply and reliably you can verify the work. — "you can only hand a loop as much autonomy as you can cheaply and reliably verify" (https://addyosmani.com/blog/software-factories/, 2026-07-20)
- **Practice:** Long-running agents can work for hours or days if their state lives on disk. — "A long-running AI agent can keep making progress over hours, days, or weeks." (https://addyosmani.com/blog/long-running-agents/, 2026-04-28)
- **Practice:** Choose what is worth building. — "the bottleneck moves from whether it can be built to whether it should exist and whether someone can answer for it." (https://ai.engineer/talks/the-engineer-of-the-future-is-the-person-who-is-able-to-choose-what-is-worth-doing-addy-osmani, 2026)

## 2. Hill climbing / eval-driven loops
- **Practice:** A loop is a goal the agent works on until a written condition is true. — "A loop here can be thought of a recursive goal where you define a purpose and the AI iterates until complete." (https://addyosmani.com/blog/loop-engineering/, 2026-06-07)
- **Practice:** Make every turn improve a metric, and abort when it stalls. — "Each turn must improve at least one reported metric; abort if two consecutive turns show no improvement." (https://addyosmani.com/blog/practical-loop-engineering/, 2026-08-14)
- **Practice:** Use deterministic pass criteria. — "deterministic criteria, such as number of tests passed or clearing a certain score threshold, are so effective." (same URL)
- **Practice:** Cap attempts and detect when the loop is stuck. — "Give the same command a third time with no change from the second and it’s probably time to stop." (same URL)
- **Practice:** Ralph-style loop: small tasks, one per fresh agent, until done or a max iteration count. — "This repeats until all tasks are completed or a max iteration limit is hit." (https://addyosmani.com/blog/self-improving-agents/, 2026-01-31)
- **Practice:** Each task must fit one session and have binary pass/fail. — "Each task should be small enough to fit in one AI session and have unambiguous pass/fail criteria." (same URL)
- **Practice:** Start each iteration in a fresh context, with memory on disk (AGENTS.md learnings plus an append-only progress.txt). — "The key is that each iteration is isolated - the agent is spawned fresh each time." (same URL); "the model forgets everything between runs so the memory has to be on disk and not in the context." (https://addyosmani.com/blog/loop-engineering/, 2026-06-07)
- **Practice:** Write the done-condition before the loop starts, and checkpoint state. — "Write down the done-condition before the agent starts." / "checkpoint every N units of work" (https://addyosmani.com/blog/long-running-agents/, 2026-04-28)
- **Practice:** Run loops on a branch, never on main. — "Run the agent on a feature branch or fork, never on main directly." (https://addyosmani.com/blog/self-improving-agents/, 2026-01-31)
- **Practice:** Watch token cost, since subagents multiply it. — "Subagents do burn more tokens since each one does its own model and tool work" (https://addyosmani.com/blog/loop-engineering/, 2026-06-07)
- **Gap:** The pages read do not discuss reward hacking or overfitting to tests by name. The nearest point is the separate verifier (section 4).

## 3. Research, spec and planning before coding
- **Practice:** Work in plan mode first, then execute. — "Only then do you exit Plan Mode and let the agent execute." (https://addyosmani.com/blog/good-spec/, 2026-01-13)
- **Practice:** Put runnable commands, with flags, early in the spec. — "Put executable commands early - not just tool names, but full commands with flags" (same URL)
- **Practice:** Split work into units you can test alone. — "Each task should be something you can implement and test in isolation" (same URL)
- **Practice:** Put conformance criteria in the spec. — "Include conformance criteria in your spec's Success section" (same URL)
- **Practice:** Keep the spec alive as decisions change. — "Update the spec as you and the agent make decisions or discover new info." (same URL)
- **Practice:** Work on one sub-problem at a time. — "Focus the AI on one sub-problem at a time, get that done, then move on." (same URL)
- **Practice:** For risky work in an existing codebase, run a read-only comprehension pass that writes a memo. — "For yellow and red work, I like a separate read-only pass that produces a short comprehension memo" (https://addyosmani.com/blog/brownfield-agentic-engineering/, 2026-09-14)
- **Practice:** Write research to a durable artifact so the next agent doesn't redo it. — "If your agent’s exploration produces no durable artifact, the next agent pays for the same archaeology again." (same URL)
- **Practice:** Plan around touched files, invariants and how to reverse the change. — "Ask which files the plausible approaches touch, which invariants they preserve, and how you would reverse them." (same URL)
- **Practice:** Get the plan approved before code exists. — "plan approval catches bad architecture before code exists." (https://addyosmani.com/blog/code-agent-orchestra/, 2026-03-26)
- **Practice:** Define requirements precisely and work in bite-sized tasks. — "requirements need to be precisely defined if you want to get the outputs that you actually want." (https://gitnation.com/contents/the-ai-assisted-developer-workflow-build-faster-and-smarter-today, 2024-11-18)

## 4. Verification of agent work
- **Practice:** Verification, not generation, is the bottleneck. — "The bottleneck is no longer generation. It's verification." (https://addyosmani.com/blog/code-agent-orchestra/, 2026-03-26); "Verification, not generation, is the real constraint on a factory." (https://addyosmani.com/blog/software-factories/, 2026-07-20)
- **Practice:** Separate maker from checker. Never let the agent grade its own work. — "The model that wrote the code is way too nice grading its own homework." (https://addyosmani.com/blog/loop-engineering/, 2026-06-07); "not letting the agent that did the work decide the work is good." (https://addyosmani.com/blog/practical-loop-engineering/, 2026-08-14)
- **Practice:** Treat "done" as a claim to check. — "even then 'done' is a claim and not a proof." (https://addyosmani.com/blog/loop-engineering/, 2026-06-07)
- **Practice:** Use a judge agent to gate progress. — "a judge: an agent that decides whether the work is done before moving on" (https://addyosmani.com/blog/agentic-code-review/, 2026-06-15)
- **Practice:** Treat AI review as signal, not the final decision. Diversify reviewers. — "Treat every AI review as a sensor, not a verdict: data, not a decision." / "Four copies of one model is a single reviewer with a larger invoice" (same URL)
- **Practice:** Use mutation testing to check the tests themselves. — "coverage tells you a line ran, mutation testing tells you whether the test would notice if that line were wrong." (same URL)
- **Practice:** Back-pressure from compilers, tests, linters and architecture rules works as quality gates. — "Back-pressure can be implemented through many tools: compilers rejecting invalid code, tests failing." (https://addyosmani.com/blog/agentic-code-quality/, 2026-08-08)
- **Practice:** Every PR needs tests or a demo, and a human owns it. — "No PR goes up without either new tests or a demo of the change working." / "No matter how much AI contributed, a human must take responsibility." (https://addyosmani.com/blog/code-review-in-the-age-of-ai/, 2026-01-05)
- **Practice:** Don't call UI changes done on an edit alone. Check them in a browser. — "Never report a UI change as complete based on a successful edit alone." (https://addyosmani.com/blog/practical-loop-engineering/, 2026-08-14)
- **Practice:** Green tests can still miss the real path. Verify the new code is actually used. — "Tests can stay green while a replacement still calls the legacy implementation." (https://addyosmani.com/blog/brownfield-agentic-engineering/, 2026-09-14)
- **Practice:** Make verification cheap and hard to skip, and require that the work can be explained. — "Verification must become cheaper, clearer, and harder to skip." / "Explain it or don't ship it." (https://ai.engineer/talks/the-engineer-of-the-future-is-the-person-who-is-able-to-choose-what-is-worth-doing-addy-osmani, 2026)
- **Formal methods:** None of the pages read cover formal verification. Agentic Code Quality mentions only "property tests" in passing, and Agentic Code Review stops at mutation testing.

## 5. Context engineering, token efficiency, skills, hooks, AGENTS.md/CLAUDE.md
- **Practice:** Put only facts the model can't infer from the code in agent files. — "things the model can’t easily infer from the code" (https://addyosmani.com/blog/audit-your-agent-files/, 2026-08-27)
- **Practice:** Bloated agent files cost tokens every session. Keep them near 200 lines. — "Files generally do grow past the Anthropic guidance of 200 lines." / "wasting tokens on every session." (same URL)
- **Practice:** Enforce hard rules with tests, hooks or permissions, not prose. — "encode it in a test, hook, or permission rather than leaving it as prose" (same URL)
- **Practice:** Audit instructions regularly. — "ask each instruction to earn its place again." (same URL)
- **Practice:** Skills load progressively: only names and descriptions up front. Activate them by phase. — "Do not load all twenty skills into context at session start. Activate them based on the phase." (https://addyosmani.com/blog/agent-skills/, 2026-05-03)
- **Practice:** Write skills as process with exit criteria, not advice. — "Process over prose. Workflows over reference. Steps with exit criteria over essays without them." / "Every skill terminates in concrete evidence." (same URL)
- **Practice:** Add anti-rationalization tables. — "Anti-rationalization tables are pre-written rebuttals to lies the agent hasn't yet told." (same URL)
- **Practice:** Use a fixed SKILL.md shape: frontmatter name/description plus Overview, When to Use, Process, Common Rationalizations, Red Flags, Verification. Don't duplicate skills. — "Prefer extending an existing skill over adding a near-duplicate." (https://raw.githubusercontent.com/addyosmani/agent-skills/main/CLAUDE.md, undated). The repo's skill phases are Define, Plan, Build, Verify, Review and Ship, with commands /spec /plan /build /test /review /code-simplify /ship.
- **Practice:** Use the filesystem, not chat history, as memory. — "The agent itself is amnesiac, but the filesystem isn’t." (https://addyosmani.com/blog/long-running-agents/, 2026-04-28); "Chat history isn’t a great system of record, especially after compaction." (https://addyosmani.com/blog/brownfield-agentic-engineering/, 2026-09-14)
- **Practice:** Keep context small with bounded tasks. — "Small bounded tasks produce cleaner code with fewer hallucinations than one enormous prompt." (https://addyosmani.com/blog/code-agent-orchestra/, 2026-03-26)
- **Practice:** Route routine work to smaller models and judgment calls to the strongest one. [paraphrase-unverified] (https://addyosmani.com/blog/practical-loop-engineering/, 2026-08-14)

## 6. Talks (recorded)
| Title | Event | Date | Video | Written version |
|---|---|---|---|---|
| The engineer of the future is the person who is able to choose what is worth doing (homepage calls it "Don't Build Agents You Can't Answer For", closing keynote) | AI Engineer World's Fair 2026 | uploaded 2026-07-14 | https://www.youtube.com/watch?v=n97BCfyFIvw | Summary at https://ai.engineer/talks/the-engineer-of-the-future-is-the-person-who-is-able-to-choose-what-is-worth-doing-addy-osmani |
| How Anthropic Merges 30,000 Code Changes a Day (with Manish Kapur, Sonar) | AI Engineer (edition not stated) | not stated (2026) | https://www.youtube.com/watch?v=AnsXWH2_EBU | https://www.ai.engineer/talks/AnsXWH2_EBU-anthropic-merges-30-000-code-changes-day (paraphrased summary; the related ideas are in https://addyosmani.com/blog/software-factories/) |
| The Code Agent Orchestra: Patterns for Coordinating Agents in Real-World Software Workflows | O'Reilly AI CodeCon | 2026-03-26 | O'Reilly (no public video link found) | https://addyosmani.com/blog/code-agent-orchestra/ ; deck, PDF and demos at https://talks.addy.ie/oreilly-codecon-march-2026/ |
| Beyond Vibe Coding | unknown | unknown | https://www.youtube.com/watch?v=dHIppEqwi0g | O'Reilly book "Beyond Vibe Coding" |
| The AI-Assisted Developer Workflow: Build Faster and Smarter Today | JSNation US 2024 | 2024-11-18 | https://www.youtube.com/watch?v=SpKtpW9TGF0 ; https://player.vimeo.com/video/1032693025 | https://gitnation.com/contents/the-ai-assisted-developer-workflow-build-faster-and-smarter-today |
| Full talk playlist | — | — | https://www.youtube.com/playlist?list=PLVUliVBcvz1lKS9-rcPFFXkwGOj_YX_-5 | — |

Transcripts were not fetched, because youtube.com is blocked except for page metadata.

## Concrete rules for a coding-agent SKILL.md
1. Write the done-condition and conformance criteria into the spec before any code. (https://addyosmani.com/blog/long-running-agents/ ; https://addyosmani.com/blog/good-spec/)
2. Plan in read-only mode, write the plan or comprehension memo to a file, and get approval before executing. (https://addyosmani.com/blog/brownfield-agentic-engineering/ ; https://addyosmani.com/blog/code-agent-orchestra/)
3. Split work into tasks that fit one session and have binary pass/fail checks. (https://addyosmani.com/blog/self-improving-agents/)
4. In loops, require each turn to improve a reported metric. Abort after two turns with no improvement or a max iteration cap. (https://addyosmani.com/blog/practical-loop-engineering/)
5. Start each iteration in fresh context. Keep memory in AGENTS.md and an append-only progress file, never in chat history. (https://addyosmani.com/blog/self-improving-agents/ ; https://addyosmani.com/blog/loop-engineering/)
6. Never let the agent that did the work declare it done. Use a separate verifier or judge, ideally a different model. (https://addyosmani.com/blog/loop-engineering/ ; https://addyosmani.com/blog/agentic-code-review/)
7. Treat AI review output as signal, not a verdict. Back it with deterministic gates: compiler, tests, lint, mutation testing. (https://addyosmani.com/blog/agentic-code-review/ ; https://addyosmani.com/blog/agentic-code-quality/)
8. Don't report UI work complete without browser evidence. Don't report a migration complete until you show the new path is actually used. (https://addyosmani.com/blog/practical-loop-engineering/ ; https://addyosmani.com/blog/brownfield-agentic-engineering/)
9. Start with subagents. Give each agent its own files, and cap parallel agents at what can be properly reviewed. (https://addyosmani.com/blog/code-agent-orchestra/ ; https://addyosmani.com/blog/orchestration-tax/)
10. Keep CLAUDE.md/AGENTS.md to non-inferable facts, around 200 lines. Move hard rules into hooks, tests or permissions, and re-audit regularly. (https://addyosmani.com/blog/audit-your-agent-files/)
11. Load skills by phase, not all at once. Each skill is steps with an exit criterion, an anti-rationalization table and a Verification section. (https://addyosmani.com/blog/agent-skills/ ; https://raw.githubusercontent.com/addyosmani/agent-skills/main/CLAUDE.md)
12. Run loops on a branch or fork, never on main, and every PR needs tests or a demo plus a named human owner. (https://addyosmani.com/blog/self-improving-agents/ ; https://addyosmani.com/blog/code-review-in-the-age-of-ai/)
