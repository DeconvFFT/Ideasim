# Lance Martin — "Claude for long-horizon tasks" (AI Engineer World's Fair 2026)

- Video: https://www.youtube.com/watch?v=9QebvrrY3KY
- Talk page: https://ai.engineer/talks/claude-for-long-horizon-tasks
- Transcript: https://ai.engineer/api/data/transcript?slug=claude-for-long-horizon-tasks&format=json
- Coverage: whole talk, 00:00 to ~25:00 (last segment starts ~24:58), including the Q&A (19:30–24:58). Read via WebFetch in five passes by time window. The fetch tool's extractor would not output the full transcript verbatim, so quotes are short excerpts it returned as exact; they were not checked character by character against the raw JSON. Timestamps are segment start times, so a quote may fall a few seconds after its timestamp.
- Caption doubts: "Claude Tag" (product name as captioned), "Mythos class models" (model name as captioned), "Parameter Golf" (named in the extractor's outline of 08:28, not in a returned quote), and "Po- Pokémon" (a stumble in the captions).

## 1. Ambition / long-horizon autonomy
- **Practice:** Design for async only once task horizons are long enough. At ~1 hour of autonomous work, async is a poor experience; longer horizons unlock it. — "In order to really unlock async, we needed longer task horizons, and so we're starting to see that now." [01:59]
- **Practice:** Expect one agent to orchestrate many execution environments ("hands"), not just one. — "Claude is increasingly capable of managing many hands." [04:36]
- **Practice:** Move from reactive to proactive agents. Configure async agents to raise things themselves from org-level context. — "you can configure it to tell you things when, like looking at this org-level context" [18:43]
- **Practice:** Build harnesses shared across an org, with their own identity and credentials rather than one user's. — "Its identity and credentials are not tied to a given user" [17:14]
- **Practice:** Allow a single harness to be steered by many people at once. — "the ability for a single harness to be steered by many, many different people kind of concurrently" [18:59]

## 2. Hill climbing / feedback loops / metrics
- **Practice:** Iterate in a loop until a stated outcome is met, rather than for a fixed number of steps. In his case study the loop took 20 iterations and met every criterion. — "I allow the model to continue to iterate until the outcome that I specify is, is satisfied" [09:04]
- **Practice:** Put the feedback signal into the environment so the model can self-correct. — "you're encoding the signal into the environment, so the model can self-correct when it receives feedback" [09:33]
- **Practice:** Use a single numeric target where you can (loss, lower is better) and plot it per iteration. — "what you see on the Y is basically you can think about it as loss, so lower is better" [08:45]
- **Practice:** Use frontier-capability models for these loops. — "the frontier capability models are extremely good with this pattern of kind of loops" [09:21]
- **Practice:** Run replicates before trusting a result. He confirmed a failure mode in 5 of 5 runs. — "Five out of five replicates with raw memory store fell down this trap." [14:50]

## 3. Research & planning method
- **Practice:** Treat ML-research-style tasks as a target loop with explicit experimental criteria. — "exactly twenty iterations and kind of met-- it kind of met all the experimental criteria" [09:04]
- **Practice:** Find failure modes empirically by running the agent many times on a long task and inspecting where it goes wrong. — "I played a lot of games of Pokémon with Claude to find this." [14:04]
- **Practice:** Validate any added machinery, such as offline memory consolidation, with your own evals before paying for it. — "evals are important in like your own context to confirm it's actually worth the offline compute." [24:45]

## 4. Verification of agent work
- **Practice:** Never let the same context both do the work and grade it. — "if that same context is being used to both do the work and grade, you can get lots of" [06:20] / "odd artifacts and confabulation and, and basically odd behavior." [06:42]
- **Practice:** Run verification in a separate context window. — "it's quite effective to separate verification into a separate context window." [06:55]
- **Practice:** Tune the verifier's context specifically for critique. — "the verifier context can be tuned very specifically for the critique or verification task." [07:11]
- **Practice:** Give the verifier a goal or rubric to check the build agent's output against. — "the verifier has some goal or rubric, and it's verifying the result or work of the build agent," [07:27]
- **Practice:** Define a measurable end state. Claude Code calls it "goal"; Managed Agents calls it "outcomes". — "So in Claude Code, you have goal. In Managed Agents, you have outcomes." [07:50] / "You're setting up a measurable end state in both cases." [07:50]
- **Practice:** Exit the loop only when the independent verifier says the outcome is met. — "you only exit the loop when this independent verifier has verified that it has the outcomes or outputs that you want." [08:09]
- **Practice:** Use an independent context to grade throughout the loop, not only at the end. — "You're using independent context to grade over the course of this loop." [08:01]

## 5. Context / token efficiency, memory, compaction, skills, subagents
- **Practice:** Decouple the "brain" (the harness) from the "hands" (execution containers). — "we kind of decouple what we call the brain, that's the harness, from the hands, the execution environments." [04:11]
- **Practice:** Keep the harness stateless and store the session as an append-only event log. — "the harness becomes a stateless process that talks to a session." [04:22] / "The session is an append-only event log and that can reach out to hands which are just containers." [04:22]
- **Practice:** Make containers disposable, since the log is backed up and losing a container is fine. — "it's completely fine because the session is always backed up and it's append-only log," [04:55]
- **Practice:** Keep credentials out of the sandbox, in a separate vault. — "They're stored in a separate vault." [05:08]
- **Practice:** Treat the session as an external context object the model queries. Compaction is lossy because you pick what to keep, whereas the log stays unaltered. — "The session becomes an external context object that the model interrogates" [05:20] / "when you're doing something like compaction, you're choosing some logic to retain some amount of context" [05:36] / "the context object is persistent and is unadulterated, so it's append-only" [05:49]
- **Practice:** Give the agent a memory directory and let it write memory as it works. Memory quality improves with model capability. — "When Sonnet 3.5 is given this access to a memory directory and it can write memory" [11:17] / "higher capacity models have a better sense of, like, what abstraction to save to memory that'll be useful later." [12:52]
- **Practice:** Add an offline "dreaming" pass that consolidates memory and fixes errors in it, since in-band mistakes otherwise persist. — "an offline or out-of-band process that we've used to consolidate and improve memory." [13:51] / "those mistakes get stuck in memory unless you have an offline process to kinda correct them." [15:54]
- **Practice:** Store memory as files, not in a database. Use simple primitives the model can program. — "bringing memory in file systems rather than bringing memory in database" [21:53] / "something that is highly programmable with simple primitives that the model can manipulate" [22:31]
- **Practice:** Let the model structure its own memory rather than imposing a schema. — "Let the model structure and maintain its own memory." [23:37] / "Don't give it a prescribed memory schema" [23:37] / "models can learn to manage their own memory much better than you can intuit these memory types" [22:58]
- No statements on skills files or subagents beyond the separate verifier context appeared in the windows read.

## 6. Building agent systems well (other)
- **Practice:** Choose the API layer to fit the job. Use the Messages API for custom harnesses, the Agent SDK to call Claude Code from code, and Managed Agents for harness plus deployment. — "So that's basically a way to programmatically call Claude Code, and that's, like, basically us giving you a harness." [02:34] / "which basically packages both the harness as well as all the managed deployment infrastructure for you." [02:47]
- **Practice:** Treat memory and prompt-injection resistance as first-class harness concerns. — "So memory is very important. Security is very important, so resistance to prompt injection." [21:06]
- **Practice:** Expect long-horizon performance to depend on architecture as much as on the model. — "a bunch of things need to come together in terms of like architecture" [21:18]

## SKILL.md rules (strictly from the talk)
1. Never grade work in the context that produced it; run a separate verifier context tuned for critique.
2. Before a long task, write a measurable end state (goal/outcome or rubric) and loop until the independent verifier confirms it.
3. Put the feedback signal into the environment, ideally one number such as loss, so the agent can self-correct each iteration.
4. Keep the full session as an append-only log outside the harness; treat compaction as lossy and keep sandboxes disposable with credentials in a separate vault.
5. Give agents a file-based memory directory with simple primitives, and let the model choose its own memory structure rather than a fixed schema.
6. Schedule an offline consolidation ("dreaming") pass over memory to fix wrong entries, and confirm with your own evals that it is worth the compute.
7. Run several replicates before you trust a failure mode or an improvement.
