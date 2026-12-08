# Lance Martin (Anthropic): "1,000 Claude Agents Formalized Fermat's Last Theorem" / "Exploring Claude's Frontier"
- Event: AI Engineer CODE 2026
- Video: https://www.youtube.com/watch?v=wrfbI5eyLAI
- Transcript read: https://ai.engineer/api/data/transcript?slug=youtube-b9e3768ed4478c8af35d&format=json (cue timestamps = offset from start of video)
- Coverage: whole talk, 00:12 to 18:24 (about 18.5 min), read cue by cue. One gap: about 2 seconds at 13:58 to 14:00.
- Structure: Part 1 (00:24 to 07:19) covers the 1,000-agent Lean formalization of Fermat's Last Theorem. Part 2 (07:20 to 18:24) covers memory and "dreaming".
- Caption doubts: the captions are auto-generated. "fable 52" / "Fable 2" / "Fable 5" are probably model names (unclear). "prove to me" / "proved to me" is the name of the domain-specific proof-orchestration platform (spelling unclear). "9999 helper agents" is said elsewhere as "all 999 of you". "Kirkard" is Kierkegaard. "CLB" is a continual-learning benchmark (exact name unclear). "open 55" is probably "Opus 5.5". "lran's tunnel" is an unclear name of a hard proof statement. "claw"/"cloud"/"quad" mean Claude.
- Scope note: the talk has NO explicit hill-climbing or metric-design section. Items under section 2 are the progress signals and eval setups he actually showed. Anything that applies them to software is labelled "(application, not from talk)".

## 1. Ambition / massive parallel agent swarms
- **Practice:** Raise the bar on both scale and autonomy at once. They went from a dozen agents with a custom harness and researcher help to 1,000 agents with neither. — "going from around a dozen to a thousand do this formalization with no domain specific harness... and with no human steering with respect to the solution" [02:30]
- **Practice:** Frame the run as a test of autonomy, with a clear go/no-go question. — "This is testing whether or not a large team of Fable 2 agents can autonomously develop this this formalization themselves." [02:51]
- **Practice:** Give every agent its own isolated sandbox with restricted network access. — "Each of the thousand agents has its own sandbox with restricted network access. Most of this is directed on safety and security." [03:06]
- **Practice:** Give the swarm only two shared primitives, Git and a SQL database. — "They can connect to two different things. Git and a SQL database. That's it." [03:13]
- **Practice:** Keep the prompt minimal: one lead, the rest helpers, awareness of Git and the DB, and the problem statement. — "it establishes one lead agent 9999 helper agents it gives them awareness of git and the database and the problem statement that's really it" [03:41] (caption says 9999; elsewhere "999")
- **Practice:** Let the lead build its own coordination schema rather than prescribing one. Within 5 minutes it created tables for announcements, role assignment, notes, subtasks and "landed" status. — "We didn't tell them to build these tables. These are the tables that the agent actually just kind of built." [04:13]
- **Practice:** Use distinct channels for distinct traffic: lead-only global announcements, per-worker assignments, peer notes, and a "land" table for committed work. — "Notes are where they communicate and share kind of progress. Land is where they kind of actually write the lean code" [04:52]
- **Practice:** Let agents reallocate themselves across subtasks as the work progresses, instead of using fixed assignments. — "the lead and the agents themselves kind of reallocate themselves and kind of reassign themselves to different parts of the problem as it progresses" [05:58]
- **Practice:** Expect and allow agents to invent their own abstractions on the hardest sub-problems. — "for particularly challenging parts of this proof they actually developed their own abstractions." [05:19]
- **Practice:** Scale: the run took about 30 hours and solved all of the proof's roughly 60 statements. — "This ran for around 30 hours" [05:15]; "there's 60 statements in this proof are all solved." [06:07]

## 2. Hill climbing / progress metrics (as shown; no explicit section)
- **Practice:** Track progress as a dependency task tree whose nodes move from in-progress to done over time. — "showing the different dependencies of the tasks within this tree and... over time how... the progress from like in progress to done" [05:29]
- **Practice:** Instrument and visualize reads and writes to shared coordination state to see how the swarm behaves. — "a visualization showing how the agents wrote to and read from these tables over the course of this run." [04:32]
- **Practice:** Track agent allocation across tasks over the run. — "the overall kind of allocation of the agents across these different tasks over the course of this run." [05:49]
- **Practice:** Run an A/B test of a capability (memory vs no memory) on a fixed sequential benchmark: 40 questions, a fresh session each, with only a memory dir carried over. — "It asks Claude... to solve 40 questions about a database. In between each question, it's a fresh session" [09:21]
- **Practice:** Use a minimal, constant instruction so gains are attributable to the model or system rather than the prompt. — "these experiments are done with no specific memory prompting. It just tells the agent the directory is available." [10:10]
- **Practice:** Build a held-out eval whose answers exist only in your corpus, then measure against a plain-search baseline (25 questions; search about 53%). — "we created kind of an email set of 25 questions about the company that can only be answered from this corpus." [15:56]
- **Practice:** Sweep compute and measure: more "dreaming" tokens gave a better wiki and better scores. — "as you add more dreaming compute, the wiki gets more and more useful." [16:41]
- **Practice:** Plot progress and regression trajectories to spot when a run gets stuck. — "Up is good. So basically up represents game progress and down represents kind of game regression." [14:51]

## 3. Research & planning / decomposition
- **Practice:** Decompose the goal into many independently checkable statements (about 60) and let the lead assign them. — "it also assigns workers these helpers different statements in this theorem as they proceed." [04:52]
- **Practice:** Keep an explicit subtask table and dependency tree as the plan of record. — "a subtask table, a table that indicates whether or not things are landed." [04:22]
- **Practice:** Earlier, a dozen agents struggled until they got a state-management platform. Project-state management is the bottleneck to solve (via a harness or via shared primitives). — "Very early on that team didn't work very effectively. We had to give it something called prove to me." [01:54]; "it helped the agents significantly manage the state of the project." [02:02]

## 4. Formal verification (Lean as the checker)
- **Practice:** Pick a target where every step can be machine-checked. A proof is a chain of logic that a system like Lean verifies. — "proofs are kind of long chains of logic and you actually can computationally check proofs using different systems... for example using lean." [01:07]
- **Practice:** Use the checker as the arbiter of correctness. — "lean allows you to computationally verify every step in a proof." [01:40]
- **Practice:** Only checked artifacts count as "landed". Agents write the Lean code into the land table. — "Land is where they kind of actually write the lean code uh as part of the proof." [04:59]
- **Practice:** Domain tooling can expose a queryable dependency graph to agents. (Caption may conflate "Lean" and the "prove to me" platform here.) — "it provides the agents with a graph that they can query... it as like a a very domain specific harness." [02:13]
- **Practice:** Pair the verifier with safety monitoring: real-time checks on every tool call, plus offline review every 10 minutes. — "we have real-time monitoring looking at every tool call for things like escapes. We also have offline monitoring looking at runs of all the agents every 10 minutes." [03:22]
- **(application, not from talk):** For software, the analogue of Lean is any mechanical gate: type-checker, tests, property tests, CI. Only gated work is marked "landed". The talk itself does not discuss software verification.

## 5. Context / token efficiency, memory, dreaming, shared state, subagents
- **Practice:** Give each agent its own context or sandbox. Share state only through external stores (Git, DB) rather than a shared context. — "Each have their own sandbox. They can connect to two different things. Git and a SQL database." [03:13]
- **Practice:** Separate fast in-task memory writes from offline consolidation. Writes made during a task are myopic. — "when they're writing to memory, they're writing kind of myopically. They're looking greedily within a session" [08:14]
- **Practice:** Memory must be globally coherent and non-redundant, not a log. — "memory needs to be something that's globally coherent and not redundant." [08:22]
- **Practice:** Split daily notes from long-term knowledge, like human sleep consolidation. — "there's this decomposition between daily memory and kind of long-term knowledge. And we found agents can benefit from the same decomposition." [08:53]
- **Practice:** Keep memory small and salient: strategic insights not derivable from current state. A bloated memory performed worse. — "It's really strategic insights, tactical knowledge, things you can't just get from game state very easily." [11:45]
- **Practice:** Good memories are verified statements or predictions, not raw experience. — "they're highly verified statements or predictions about kind of the state of the database or what may happen next" [10:42]
- **Practice:** Treat transcripts as the raw base layer, but don't rely on them alone: only a tiny fraction is salient. — "a very very small amount of information in transcripts is actually salient and matters." [13:17]
- **Practice:** Run "dreaming", an offline pass over transcripts and notes that re-represents them as wikis and promotes key memories into context preloaded in every session. — "build memory representations like wikis as an example actually promote certain memories to injected context and load it preemptively into every future session." [13:36]
- **Practice:** Use dreaming to find and fix poisoned memories. One wrong note trapped the agent in a loop. — "a poison memory was injected and it's stuck there. Dreaming can rescue that." [14:36]
- **Practice:** Combine a built wiki with raw search. Together they beat search alone. — "adding the wiki and the search tool together actually bumps further beyond just raw search." [17:03]
- **Practice:** Use dreaming to repair the wiki: fill placeholder pages and add an index. — "Dreaming can look over Claude's existing representation like for example a wiki and can fill in mistakes... It may creates an index" [17:50]
- **Practice:** With strong models, a bare "memory dir available" instruction suffices. Weaker models don't know when to read or write. — "sonnet doesn't um doesn't reliably know when to write to memory. It also doesn't really uh naturally read from memory." [09:59]

## 6. Other agent-system lessons
- **Practice:** Put your structure into safety and monitoring, not into domain scaffolding. — "we provide a lot of structure in terms of safety and monitoring but the agent team was able to accomplish this task with very simple primitives" [06:53]
- **Practice:** Re-test old scaffolding with each model generation. Capable agents now build the primitives they need. — "agents now are sufficiently advanced that they can actually build primitives that they need to solve hard problems." [04:07]
- **Practice:** Headline takeaway. — "agents can solve very long horizon problems without much scaffolding." [05:43]
- **Practice:** Use a lead broadcast to freeze shared state at completion. One note read: "total freeze of the origin effective now". — "total freeze of the origin effective now magnificent work all 999 of you." [06:26] (caption doubt on "origin")

## SKILL.md rules (strictly from the talk)
1. Give each parallel agent its own isolated sandbox and context. Coordinate only through shared external state (Git plus a database).
2. Use one lead and many helpers. Let the lead create and own coordination tables: announce, assign, notes, subtasks, landed.
3. Count work as done only when a mechanical checker (e.g. Lean) verifies it and it lands in the shared "landed" record.
4. Monitor every tool call in real time, and review all agent runs offline on a fixed interval (every 10 min).
5. Keep scaffolding minimal: a problem statement plus primitives. Let agents build their own abstractions and reallocate themselves.
6. Write memory sparingly, only salient, verified facts not derivable from current state. Avoid indiscriminate logs.
7. Run a periodic "dreaming" pass over transcripts and notes: fix wrong memories, fill gaps, build a wiki and index, and promote key facts into preloaded context.
8. Measure each capability against a baseline on a fixed eval: memory vs none, wiki plus search vs search, more vs less consolidation compute.
