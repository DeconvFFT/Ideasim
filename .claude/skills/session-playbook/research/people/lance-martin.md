# Lance Martin: research findings (compiled 2026-12-07)

Current role: Member of Technical Staff at Anthropic, working on Claude Managed Agents (per ai.engineer speaker page, https://www.ai.engineer/speakers/lance-martin). Formerly LangChain.

Source-quality legend: [P] = primary (his own blog/post or his own guide); [T] = AI Engineer talk page "Read the talk" summary (article-style, not verbatim transcript); [S] = secondary write-up of his talk (quotes are the write-up's words, not necessarily his); [paraphrase-unverified] = no verbatim text available.
Note: WebFetch returns model-extracted text; quotes below are as returned by the fetch, not checked character-by-character against the page.

## Sources
- [P] Automating eval design and hillclimbing with Claude (claude.dev, 2026-09-28): https://claude.dev/blog/automating-eval-design-and-hillclimbing/
- [P] Agent design patterns (2026-01-09): https://rlancemartin.github.io/2026/01/09/agent_design/
- [P] Claude Diary (2025-12-01): https://rlancemartin.github.io/2025/12/01/claude_diary/
- [P] Context Engineering in Manus (2025-10-15): https://rlancemartin.github.io/2025/10/15/manus/
- [P] Learning the Bitter Lesson (2025-07-30): https://rlancemartin.github.io/2025/07/30/bitter_lesson
- [P] Context Engineering for Agents (2025-06-23): https://rlancemartin.github.io/2025/06/23/context_engineering
- [P] The state of AI agents (2025-06-10): https://rlancemartin.github.io/2025/06/10/aie/
- [P] Vibe code benchmark (2025-04-03): https://rlancemartin.github.io/2025/04/03/vibe-code/
- [P, team byline] Open Deep Research (LangChain Team, 2025-07-16; Lance led the project): https://www.langchain.com/blog/open-deep-research
- [T] Claude for long-horizon tasks (AIE World's Fair 2026): https://ai.engineer/talks/claude-for-long-horizon-tasks and https://ai.engineer/talks/9QebvrrY3KY-claude-long-horizon-tasks
- [S] Old-prompts talk write-ups: https://www.developersdigest.tech/blog/lance-martin-old-prompts-making-claude-worse-ai-engineer-2026 ; https://www.sean-weldon.com/blog/2026-11-08-your-old-prompts-are-making-claude-worse-lance-martin-anthropic
- [S] Fermat talk write-ups: https://www.developersdigest.tech/blog/lance-martin-1000-claude-agents-fermat-memory-ai-engineer-2026 ; https://openclawdatabase.com/news/videos/2026-11-28-lance-martin-1000-claude-agents-git-sql-coordination-memory-dreaming/
- [S] Latent Space podcast summary (ZenML): https://www.zenml.io/llmops-database/context-engineering-and-agent-development-at-scale-building-open-deep-research
- [P-ish, transcript] Chroma interview (2026-01-16): https://www.trychroma.com/interviews/lance-martin-context-engineering-ep-3
- Context (not authored by him): Anthropic FLT post https://www.anthropic.com/news/formalizing-fermats-last-theorem ; Managed Agents launch https://claude.com/resources/articles/new-in-claude-managed-agents ; The Neuron explainer https://www.theneuron.ai/explainer-articles/anthropic-built-a-better-way-to-improve-ai-agents-without-fooling-yourself/

## 1. Being ambitious with agents (let the model do more, remove structure, long horizons)
- **Practice:** Expect structure you add today to become a bottleneck; remove it as models improve. — "Remove them later, because these shortcuts will bottleneck further improvement." (Chung, quoted approvingly; https://rlancemartin.github.io/2025/07/30/bitter_lesson, 2025-07-30)
- **Practice:** Audit yourself for leftover structure. — teams often "fail to remove all the structure we add as we update our methods." (same URL, 2025-07-30)
- **Practice:** Build slightly ahead of the model; it will catch up. — cites Kaplan: "build things that don't quite work" (same URL, 2025-07-30)
- **Practice:** Prefer low-level, easily reconfigured building blocks over heavy agent abstractions that make structure hard to remove. [paraphrase of same URL]
- **Practice:** Keep harnesses lean/unopinionated. — "Simple, unopinionated designs often adapt better to model improvements." (https://rlancemartin.github.io/2025/10/15/manus/, 2025-10-15)
- **Practice:** Be willing to rebuild. — "don't be afraid to re-build your agent as models improve." (same URL, 2025-10-15); Manus rebuilt 5 times; Open Deep Research rebuilt twice (ZenML summary).
- **Practice:** Scaffolding will be absorbed by models. — "LLMs can learn to perform their own context management" (https://rlancemartin.github.io/2026/01/09/agent_design/, 2026-01-09)
- **Practice:** For long-running work, loop agents against a plan with progress in files/git (Ralph loop). — "a loop that runs agents repeatedly until a plan is satisfied" (agent_design, 2026-01-09)
- **Practice:** Let the model structure its own memory rather than prescribing schemas. — "Let the model structure and maintain its memory" [T] (https://ai.engineer/talks/claude-for-long-horizon-tasks, AIE WF 2026)
- **Practice:** Durable sessions: separate harness ("brain"), session log, and containers ("hands"). — "The session must outlive the process doing the work" [T] (same URL)
- **Practice:** Give many agents only the problem + shared primitives (git, SQL DB) and let them self-organize, when a hard verifier exists. — in the Fermat run the 1,000 agents got the problem plus Git/SQL and the lead created its own coordination tables within ~5 minutes; "agents are now good enough to build the primitives they need." [S] (https://www.developersdigest.tech/blog/lance-martin-1000-claude-agents-fermat-memory-ai-engineer-2026, 2026-11-27)
- **Practice:** Strip old prompt "debt" (step-by-step forcing, scratchpad rituals, "double-check" lines, thoroughness boosters, contradictory rules) for frontier models. [S] (developersdigest old-prompts write-up, 2026-11-27) — also confirmed in his primary hillclimb post: the cost run removed "mandatory tool-call rituals, a scratchpad step, and contradictory rules." (https://claude.dev/blog/automating-eval-design-and-hillclimbing/, 2026-09-28)
- **Practice:** Try the strongest model at low effort before escalating. — stronger model can be "more token efficient and therefore cheaper than a weaker model at high effort" [S] (sean-weldon write-up, 2026-11-08)

## 2. Hill climbing / eval-driven development
- **Practice:** Loop = real tasks → reliable grader → baseline → one change → test → keep or revert. — "Real tasks → reliable grader → baseline → one change → test it → keep or revert." (summary of his guide in The Neuron, 2026-09-29; primary: https://claude.dev/blog/automating-eval-design-and-hillclimbing/)
- **Practice:** Eval should scale with capability. — "More capable models and higher effort levels typically should perform better on an evaluation. If they don't, ambiguous tasks or a miscalibrated grader often are hobbling performance." (claude.dev, 2026-09-28)
- **Practice:** Keep headroom. — "The most capable model at the highest effort should be well below 100% on the evaluation." (claude.dev, 2026-09-28)
- **Practice:** Task quality bar. — "A good task is one where two domain experts would reach the same verdict." (claude.dev, 2026-09-28)
- **Practice:** Pick hard cases deliberately. — "a useful test is to be able to say why a task is hard before you include it." (claude.dev, 2026-09-28)
- **Practice:** Source tasks: production transcripts > bug reports/tickets > 5-10 hand-written > synthesized from codebase. [paraphrase of claude.dev, 2026-09-28]
- **Practice:** Check noise first. — noise should be "smaller than the smallest improvement you'd act on." (claude.dev, 2026-09-28)
- **Practice:** Random train/test split; one root-cause patch per round. — Claude "reads the previous round's train transcripts and proposes one change as a patch." (claude.dev, 2026-09-28)
- **Practice:** Fix root causes, not wording — fixing "the failing behavior at its root (e.g., rewrites the section that causes it or adds a missing rule) rather than rewording a line." (claude.dev, 2026-09-28)
- **Practice:** Keep/revert rules: train up + test flat → revert ("Claude suspects overfitting and reverts the patch."); any regression → revert; both up → "it keeps the patch." (claude.dev, 2026-09-28)
- **Practice:** On 2-3 flat rounds, sort remaining failures by root cause; only legitimate failures re-enter the loop. — "Only legitimate failures are included in more hillclimbing rounds." (claude.dev, 2026-09-28)
- **Practice:** Don't merge noise. — if the gain is within noise, "it says so and recommends against merging." (claude.dev, 2026-09-28)
- **Practice:** Anti-leak. — "it should never paste the failure content into the prompt." / "Keep the answers structurally out of the model's reach." (claude.dev, 2026-09-28)
- **Practice:** Saturated eval? Hill-climb on cost at parity. — "even if an evaluation is saturated, you can ask Claude to find ways to reduce cost while keeping performance at parity." (claude.dev, 2026-09-28). Result: 74.4% @4.6¢ → 98.9% @~1¢ train; held-out 78.6% → 90.5%.
- **Practice:** Harness check: test across model strengths. — "If performance doesn't improve with stronger models, your harness may be hobbling the agent." (manus post, 2025-10-15)
- **Practice:** Tooling: `/claude-api build-eval` and `/claude-api hillclimb` (claude-api skill shipped in Claude Code). (claude.dev, 2026-09-28)
- **Practice (earlier):** Build small custom benchmarks per question (5 tasks, multi-metric: import/run/LLM quality/deploy). — "optimized `llms.txt` > vector database > `llms.txt` > context stuffing." (https://rlancemartin.github.io/2025/04/03/vibe-code/, 2025-04-03)

## 3. Doing research optimally (Open Deep Research)
- **Practice:** Three phases: scope → research → write. — "Open deep research uses an agent to conduct research as part of a three step process" (https://www.langchain.com/blog/open-deep-research, 2025-07-16)
- **Practice:** Scope first: clarify, then condense into a brief. — "we translate it into a comprehensive, yet focused research brief." (same)
- **Practice:** Supervisor delegates to isolated sub-researchers. — "The supervisor has a simple job: delegate research tasks to an appropriate number of sub-agents." / "delegates to sub-agents with isolated context windows." (same)
- **Practice:** Scale depth to the request. — supervisor "selectively spawning sub-agents to tune the level of research depth" (same)
- **Practice:** Sub-agents clean/compress findings before returning (extra LLM call). [paraphrase, same]
- **Practice:** Write the report once, single agent, from gathered context. — "produces an output in one-shot, steered by the brief." (same); parallel section-writing gave disjoint reports (bitter_lesson, 2025-07-30)
- **Practice:** Multi-agent only for parallelizable reads. — "Only use multi-agent for easily parallelized tasks" (same); "Multi-agents are hard to coordinate, and can perform poorly if writing sections of the report in parallel." (same)
- **Practice:** Isolation helps multi-subtopic requests. — "single agent response quality suffers if the request has multiple sub-topics." (same)
- **Practice:** Budget awareness. — multi-agent "used 15x more tokens than a typical chat application!" (Anthropic figure cited, same)
- **Result:** "43.5 on deep research bench (top 10)" (bitter_lesson, 2025-07-30)

## 4. Verification of agent work
- **Practice:** Use an independent verifier in its own context, grading against a goal/rubric, and make passing verification the stop condition. — "A verifier receives the result and a goal or rubric in an independent context." / "make successful verification the completion condition." [T] (https://ai.engineer/talks/9QebvrrY3KY-claude-long-horizon-tasks, AIE WF 2026)
- **Practice:** Product primitives: `goal` in Claude Code and `outcomes` in Managed Agents. [T] (same). Launch post: "A separate grader evaluates the output against your criteria in its own context window." (https://claude.com/resources/articles/new-in-claude-managed-agents, 2026-05-19; unbylined)
- **Practice:** Prefer programmatic graders (exact match, schema, tests); LLM judge only for open-ended output, with rubric "written as checkable claims (not a 1-to-5 scale)"; judge "should not be the model you are testing"; blind/random order vs baseline. (claude.dev, 2026-09-28)
- **Practice:** Verify the grader: run it twice on same output; "read a sample of scored transcripts." (claude.dev, 2026-09-28)
- **Practice:** Stop hooks to "verify work after each iteration" (Claude Code pattern; agent_design, 2026-01-09)
- **Practice (formal verification):** Lean as a hard oracle enabled emergent coordination of ~1,000 agents; tasks without a hard verifier may not self-organize as cleanly. [S, paraphrase] (developersdigest Fermat write-up, 2026-11-27). Anthropic's post (not his): "Proof assistants like Lean verify the logic of a proof algorithmically"; a DAG of theorem statements as shared state let agents work in parallel (https://www.anthropic.com/news/formalizing-fermats-last-theorem, 2026-09-04).
- **Practice:** Monitor every tool call live and review runs offline every 10 min at scale. [S, paraphrase] (openclawdatabase, 2026-11-28)
- **Practice:** Memory must be repairable ("dreaming" = offline revision); judge rewrites by downstream gain. — "Raw memory can make an error repeatable." / "Measure whether that improvement is worth the offline compute used to produce it." [T] (ai.engineer long-horizon page)
- **Note:** For frontier models, drop "double-check your work" prompt rituals — the model verifies on its own; put verification in external graders instead. [S] (developersdigest old-prompts, 2026-11-27)

## 5. Context engineering & token efficiency
- **Practice:** Four levers: write, select, compress, isolate. — "Writing context means saving it outside the context window" / "Compressing context involves retaining only the tokens required to perform a task." / "Isolating context involves splitting it up" (https://rlancemartin.github.io/2025/06/23/context_engineering, 2025-06-23)
- **Practice:** Persist plans to memory/files to survive truncation. — "saving its plan to Memory to persist the context." (same)
- **Practice:** Watch failure modes: poisoning, distraction, confusion, clash (Breunig, cited). (same)
- **Practice:** Context rot is real. — "models get worse as context grows" (agent_design, 2026-01-09); degrades in "weird and idiosyncratic ways" [S] (ZenML)
- **Practice:** Give the agent a computer; few atomic tools; push actions to bash/code. — "Many popular general purpose agents use a surprisingly small number of tools." (agent_design, 2026-01-09); "Manus offloads most actions to the sandbox layer." (manus, 2025-10-15)
- **Practice:** Progressive disclosure via skills (frontmatter first, full SKILL.md on demand). — "shows only essential information upfront and reveals more details only as the user needs them." (agent_design, 2026-01-09)
- **Practice:** Offload old tool results to files; compaction (reference swap) before summarization; summarize with fixed schema. — Manus "writes old tool results to files" (agent_design); "Manus applies summarization to the trajectory." (manus)
- **Practice:** Search files with glob/grep rather than vector index. [paraphrase, manus post]
- **Practice:** Sub-agents are for context isolation, not role-play. — "the primary goal of sub-agents in Manus is to isolate context." (manus, 2025-10-15); simple tasks: pass only instructions, get only output back.
- **Practice:** Be wary of irreversible pruning; keep raw content recoverable; leave tool errors in context so the agent can self-correct. [S, ZenML]; "Compaction changes the working context, but the original events stay retrievable" [T paraphrase]
- **Practice:** Caching is mandatory. — "Agents can become cost prohibitive without prompt caching." (agent_design); order prompt stable→volatile because "the cache is a strict prefix match"; up to 72% cost cut [S] (developersdigest old-prompts)
- **Practice:** Continual learning loop: `/diary` per session, periodic manual `/reflect` that writes one-line bullets to ~/.claude/CLAUDE.md; PreCompact hook can auto-create diary entries. — "I kept reflection manual because it updates CLAUDE.md directly." (https://rlancemartin.github.io/2025/12/01/claude_diary/, 2025-12-01)
- **Practice:** Docs for coding agents: optimized llms.txt (good per-URL descriptions) + fetch tool beat vector DB and context stuffing. — "Context stuffing is the simplest approach, but shows the most errors." (vibe-code, 2025-04-03)

## 6. Talks / podcasts (recorded)
| Title | Event | Date | URL | Written version |
|---|---|---|---|---|
| Architecting and Testing Controllable Agents (workshop, 2h22m) | AI Engineer World's Fair 2024 | 2024 (June, WF 2024) | https://www.youtube.com/watch?v=ib-wTAvCZqg | none found |
| Context Engineering for Agents (podcast) | Latent Space | 2025-09-11 page date | https://www.youtube.com/watch?v=_IlTcWciEC4 ; https://www.latent.space/p/context-engineering-for-agents-lance | blog 2025-06-23 context_engineering |
| Lance Martin on the Current State of Agents (interview ep. 3) | Chroma | 2026-01-16 | https://www.trychroma.com/interviews/lance-martin-context-engineering-ep-3 | transcript on page |
| Claude for long-horizon tasks (25m) | AI Engineer World's Fair 2026 | mid-2026 (exact date not on page; podwise listing 2026-07-22) | https://www.youtube.com/watch?v=9QebvrrY3KY | https://ai.engineer/talks/claude-for-long-horizon-tasks |
| Your Old Prompts Are Making Claude Worse (64m) | AI Engineer 2026 (event not named on speaker page) | ~Nov 2026 (write-ups dated 2026-11-08/27) | https://www.youtube.com/watch?v=ys6YQ2yfBpM | closest primary: claude.dev hillclimb post 2026-09-28 |
| 1,000 Claude Agents Formalized Fermat's Last Theorem (19m) | AI Engineer Code Summit 2026 | ~Nov 2026 (write-ups 2026-11-27/28/30) | https://www.youtube.com/watch?v=wrfbI5eyLAI | none by him; Anthropic post 2026-09-04 |
| Other podcast appearances surfaced by search (not opened): Forward Deployed ep. 1 "The Bitter Lesson" & ep. 3 "Context Engineering"; High Signal ep. 28 (https://highsignal.fireside.fm/28); Delphina "From Context Engineering to AI Agent Harnesses" (https://delphina.ai/podcast/context-engineering-to-ai-agent-harnesses-the-new-software-discipline); Hugo Bowne-Anderson "AI Agent Harness, 3 Principles for Context Engineering" (https://hugobowne.substack.com/p/ai-agent-harness-3-principles-for) | — | unverified | — | — |
Note: ai.engineer speaker page has a "Load more" control; list may be incomplete. YouTube itself was not fetchable (blocked).

## Concrete rules for a coding-agent SKILL.md
1. Before hill-climbing, health-check the eval: stronger model/effort must score higher, best model well below 100%, noise below the smallest gain you'd act on. (https://claude.dev/blog/automating-eval-design-and-hillclimbing/)
2. Split the eval randomly into train/held-out; change one root-cause patch per round; keep only if both improve, revert on any regression or train-up/test-flat. (https://claude.dev/blog/automating-eval-design-and-hillclimbing/)
3. Never paste failing transcripts or answers into the prompt; keep answers structurally out of the agent's reach. (https://claude.dev/blog/automating-eval-design-and-hillclimbing/)
4. Prefer code graders; if using an LLM judge, use a different model, checkable-claim rubrics, blind ordering, and run it twice to check stability. (https://claude.dev/blog/automating-eval-design-and-hillclimbing/)
5. End long-horizon work on an independent verifier's pass (separate context, explicit rubric/goal), not on the worker's own say-so. (https://ai.engineer/talks/claude-for-long-horizon-tasks)
6. Research = scope (clarify → brief) → parallel isolated sub-researchers that return compressed findings → one-shot write by a single agent. (https://www.langchain.com/blog/open-deep-research)
7. Use sub-agents to isolate context for parallelizable reads; never parallelize the writing of one coherent artifact. (https://www.langchain.com/blog/open-deep-research ; https://rlancemartin.github.io/2025/10/15/manus/)
8. Offload plans and large tool outputs to files; compact to references before summarizing; keep raw history retrievable. (https://rlancemartin.github.io/2025/10/15/manus/ ; https://rlancemartin.github.io/2025/06/23/context_engineering)
9. Keep the tool set small; push actions to bash/code; load skills by progressive disclosure. (https://rlancemartin.github.io/2026/01/09/agent_design/)
10. Order prompts stable→volatile for prompt-cache prefix hits; treat cache hit rate as a key metric. (https://rlancemartin.github.io/2026/01/09/agent_design/)
11. Delete old prompt scaffolding (forced step-by-step, scratchpad rituals, "double-check" lines, contradictory rules) and re-test whenever the model changes. (https://claude.dev/blog/automating-eval-design-and-hillclimbing/ ; https://rlancemartin.github.io/2025/07/30/bitter_lesson)
12. Capture lessons per session and reflect them into one-line CLAUDE.md bullets, with human review before writing. (https://rlancemartin.github.io/2025/12/01/claude_diary/)
