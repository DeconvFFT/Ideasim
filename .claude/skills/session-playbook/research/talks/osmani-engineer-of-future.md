# Addy Osmani: "The engineer of the future is the person who is able to choose what is worth doing"
- Event: AI Engineer World's Fair 2026
- Video: https://www.youtube.com/watch?v=n97BCfyFIvw
- Talk page: https://ai.engineer/talks/n97BCfyFIvw-engineer-future-is-person-who-is-able
- Transcript: https://ai.engineer/api/data/transcript?slug=the-engineer-of-the-future-is-the-person-who-is-able-to-choose-what-is-worth-doing-addy-osmani&format=json
- Coverage: full 17:59 (last cue 1079580 ms). Transcript returned in one page (no offset). The WebFetch extractor would not dump the whole text, so it was read as a full timestamped outline plus 5 targeted quote passes. Quotes are as the extractor returned them, ≤25 words. Auto-caption fragments seen at 09:39 ("ac- and accountable"), 10:23 ("your s- team"), 10:38, 10:47, 11:36, 16:25 ("cer-certain"). None of them is quoted below.
- Note: this is a talk about the human role and accountability, not a hands-on Claude Code tutorial. It says nothing specific about skills, hooks, CLAUDE.md or subagent configuration.

## 1. Ambition / what to hand agents
- **Practice:** Your job is choosing what work is worth doing. Own the evidence, the understanding and the verdict on what agents produce. — "They're gonna own the evidence, they're gonna own the understanding, as well as the verdict" [00:54]
- **Practice:** Before delegating, classify the work by mode (prototype, build, sweep, grow, maintain) and set the quality bar for that mode. — "knowing which mode your product needs and what quality bar applies" [02:20]; modes: "things like prototype, build, sweep, grow, and maintain." [02:06]
- **Practice:** Ask what a human must be answerable for, then hand agents the execution inside policy. — "The agent can follow your runbook, but it can't inherit the consequences." [13:54]
- **Practice:** High agency means deciding explicitly when to delegate, when to inspect, when to stop and when to sign off. — "knowing when to delegate, when to inspect, when to stop, and when to put your name on the result." [14:18]
- **Practice:** Put the "should this exist" question ahead of "can we build it". — "Should this exist, and can we answer for it?" [17:48]

## 2. Hill climbing / feedback loops / metrics
- **Practice:** Build loops, not one-shot prompts. The system keeps prompting, checking and remembering, and decides the next step. — "We were designing systems that kept prompting, checking, and remembering, and deciding what happened next." [02:56]
- **Practice:** Put human judgment at the single highest-leverage checkpoint in the loop, not everywhere. — "The win is moving human judgments to the highest leverage checkpoint" [03:22]
- **Practice:** Treat clean code as a loop-efficiency lever: it cuts agent tokens and rework. — "clean code actually used fewer tokens and caused fewer revisits." [04:09]
- **Practice:** Where no metric exists yet, record your judgments as examples the team and the system can learn from. — "leaving behind examples that your team and the system can learn from." [08:06]; taste defined: "Taste is the ability to make high-quality, qualitative judgments where no objective metric exists yet." [07:06]
- **Practice:** Name the new work explicitly: loop design, evidence design and brownfield stewardship. — "our new work might be loop design, evidence design, and brownfield stewardship." [16:52]

## 3. Research & planning method
- **Practice:** Form your own view before accepting an AI answer, to avoid "cognitive surrender" (cites a Wharton study). — "So the failure mode is not using AI, but it's borrowed confidence." [11:36]
- **Practice:** Choose the mode and the bar first, then plan the work. (See section 1, [02:06] and [02:20].)
- (No step-by-step research or planning method beyond these points.)

## 4. Verification of agent work
- **Practice:** Make verification cheaper, clearer and harder to skip. Review capacity is the bottleneck ("distrust without bandwidth", paraphrase). — "safety comes from making verification cheaper, clearer, and harder for people to skip." [04:48]
- **Practice:** Move verification into harnesses, evals, static checks and model critique. — "Verification is moving into harnesses, evals, static checks, and model critique." [08:19]
- **Practice:** For long-running agent work, design review as a control system, not one glance at the end. — "review can't just be a glance at the end." [10:47]; "It has to become a whole control system." [11:04]
- **Practice:** Make agents return an evidence bundle sized to the work: diffs, tests, logs, rationale, traces, trajectories, screenshots. — "It returns diffs, tests, logs, rationale, traces, trajectories, screenshots, whatever the work itself requires." [15:33]
- **Practice:** The human verifies whether the evidence is enough, then approves, redirects or owns. — "We verify whether the evidence is enough, and we approve or redirect or own what reaches production." [15:48]
- **Practice:** Ship gate: someone must be able to explain and defend the change. Reading every line is not required. — "Explain it or don't ship it." [16:13]; "Someone has to understand the work well enough to defend it." [16:13]
- **Practice:** Assign ownership per area, like a code-owners file. — "Who's accountable for that part of your architecture and your code base?" [16:36]
- **Practice:** Record provenance for every change: which model touched it, what constraints guided it, what evidence was produced, what risk was accepted, and who owns it. — "did a model actually touch this file?" [05:18]; "What evidence was produced? What risk was accepted, and who owned the result?" [05:27]
- (The talk does not mention formal methods.)

## 5. Context / token efficiency, skills, hooks, CLAUDE.md, subagents/swarms
- **Practice:** Keep the codebase clean so agents use fewer tokens and need fewer revisits. — "clean code actually used fewer tokens and caused fewer revisits." [04:09]
- **Practice:** Do not just cut the agent count. Design your own attention as a system, because every loop adds decisions to route, merge, verify and integrate ("orchestration tax"). — "the fix is not necessarily fewer agents, but it's about designing your attention like a system." [12:15]; "Your cognitive bandwidth does not parallelize." [12:15]
- **Practice:** Be deliberate about where you enter the loop, what you take in and what you reuse. — "Like where you enter, what you acquire, what you reuse." [12:31]
- (Skills, hooks, CLAUDE.md and subagent configuration are not discussed.)

## 6. Other: building agent systems well
- **Practice:** Watch for cognitive debt, the gap between how much code exists and how much humans understand. — "Cognitive debt is the erosion of your understanding and memory around how to solve problems." [09:59]
- **Practice:** Invest in skills that decay slowly (judgment, taste, accountability) over speed and recall, which models overtake fast. — "Alpha is the gap between what you can do today and what current models can do." [06:22]
- **Practice:** Inner loop (execution) = agent capability. Outer loop (decide, verify, approve, own) = human agency. — "That inner loop is capability. The outer loop is agency." [15:21]
- **Practice:** Credibility is the durable asset, so put your signature only on work you can stand behind. — "But the half-life of a signature, your credibility, your expertise, is much longer." [13:26]

## SKILL.md rules (strictly from the talk)
1. Before delegating, name the mode (prototype/build/sweep/grow/maintain) and the quality bar that applies.
2. Require every agent run to return evidence sized to the work: diffs, tests, logs, rationale, traces, screenshots.
3. Push verification into harnesses, evals, static checks and model critique, and make it cheap and hard to skip.
4. For long-running agent work, review at checkpoints along the way (a control system), never one glance at the end.
5. Explain it or don't ship it: no merge unless someone can defend the change.
6. Record provenance per change: model, constraints, evidence, accepted risk, owner.
7. Scale agents only as far as your attention design (entry points, intake, reuse) can route and verify their output.
8. Form your own view before accepting an agent's answer, and avoid borrowed confidence.
