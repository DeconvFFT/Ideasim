# How Anthropic Merges 30,000 Code Changes a Day — Addy Osmani (Anthropic) with Manish Kapur (Sonar)

- Video: https://www.youtube.com/watch?v=AnsXWH2_EBU (AI Engineer)
- Transcript: https://ai.engineer/api/data/transcript?slug=youtube-f156355e599d3988254b&format=json
- Coverage: full transcript (00:12 to 18:40, about 90 caption segments) indexed. Every Osmani answer segment was read in full in 120-character slices. Some of Kapur's segments were read only in part. The fetch tool caps verbatim quotes, so quotes below are exact caption substrings, stitched across slices.
- Speaker attribution: the captions have no speaker labels. Speakers are assigned from turn-taking. Kapur (Sonar, host) asks the questions and presents the Sonar slides. Osmani answers. Attributions at 13:37 and 14:06 are less certain (marked "inferred").
- Caption doubts: 09:23 "Opus 5.5" (possibly a mis-caption of the model name); 05:23 "that can easily two to three by" (garbled, probably "2-3x").
- Format note: the talk is a fireside/panel chat (about 18 minutes), mostly about verification. It says little about research method or token efficiency.

## 1. Ambition / what to hand agents
- **Practice:** Picture a "lights-on" factory, where agents plan, build, check and ship, as the baseline you are moving toward. — "a lights-on factory is one where you have agents that are helping you, um, with planning, building, checking, and shipping code" [02:55, Osmani]
- **Practice:** Aim to move yourself up to intent. Humans should be pulled in only for exceptions. — "you as the person move down, um, further to thinking about intent and you're pulled in when they're really the greatest of exceptions" [03:25, Osmani] (caption splits "person" across slices)
- **Practice:** Let verification capacity, not model capability, decide how autonomous ("dark") you go. — "the more that the agents are able to generate verification and give you confidence, the more that you can get to that place where you go dark" [10:33, Osmani]
- **Practice:** Expect mostly-supervised work with autonomous pockets, not full autonomy for everything. — "I think we're gonna see a light factories with some dark corners." [15:03, Osmani]
- **Practice:** Treat code generation as solved and put effort into confidence instead. — "how do we enable you to ship code faster, um, with confidence? Confidence? And that confidence piece is very important." [04:23, Osmani]
- **Practice (co-speaker):** Grant autonomy only after independent automated verification has earned it. — "Verify everything. And autonomy is earned." [18:09, Kapur]

## 2. Hill climbing / feedback loops / metrics
- **Practice:** Build a fast correction loop. Run hooks on every edit so a PR gets fixed while it is still in flight. — "we have hooks that will then go and run on any edits. They will study the diffs" [06:43, Osmani]
- **Practice:** Optimize for how quickly the loop corrects a PR. — "us to get this loop in place where we're correcting the PR as quickly as possible." [07:13, Osmani]
- **Practice:** Have agents generate the checks too (tests, benchmarks, specs), because they now cost little to produce. — "Agents can now generate ways for you to check your code much more cheaply than ever before." [04:23, Osmani]
- **Practice:** A verifiable target is the biggest quality multiplier. — "if you are hoping to get the best quality output from your agents, you need to give your agents a way to verify that the work is correct." [04:53, Osmani]
- **Data point:** Anthropic's own scale. Roughly 3,000 PRs went into the claude.ai refresh, reported as about 3x the performance. Daily merges grew from about 2,500 in May to about 30,000. — "we kind of 3x'd the performance of it. That was accomplished by merging about 3,000 pull requests in a very short space of time" [06:13, Osmani]

## 3. Research & planning method
- **Practice:** Make "verify" concrete. Decide which kinds of test count before you ask for verification. — "if you tell people, "Yeah, just like verify the work," you know, their next question is, "What does that even mean?"" [09:23, Osmani]
- **Practice (leaders):** Map your current testing against the bar for agent self-merge, and close the gap. — "How are you already approaching things like testing? What is the gap between that and you getting to a place where you're very comfortable with the agents" [16:51, Osmani]
- (The talk gives no separate research or spec-writing method beyond this.)

## 4. Verification of agent work (tests, reviewers, gates)
- **Practice:** Claude does the first-pass review on every PR, before any human looks. — "our workflow for being able to get verification and code review in place is that we first of all have Claude do a first-pass review." [06:13, Osmani]
- **Practice:** Give the reviewing agent a way to use the product as a real user would (end-to-end tests, a browser, tools, lint). — "making sure that it has a way to actually try the experience out, similar to a real user. So that can mean end-to-end tests" [06:43, Osmani]
- **Practice:** Run every check needed to build confidence, not just unit tests. — "running any tools, doing any linting, doing any other checks that are necessary to build up that confidence." [06:43, Osmani]
- **Practice:** Automate code review as much as possible. Anthropic uses its own code review product. — "We have, um, code review product ... the idea there is we're trying to automate code review, um, as much as possible." [07:13, Osmani]
- **Practice:** Humans check the agent's evidence, not every line of the diff. — "And then people are responsible for checking on the agent's evidence." [07:39, Osmani]
- **Practice:** For UI work, require browser tests, plus video or screenshots of the agent clicking through, per form factor. — "I wanna make sure that it's tested in the browser, maybe generated me a video of that experience where it's been clicking around" [07:39, Osmani]
- **Practice:** Make maximum verification evidence the agent's deliverable. — "you wanna get to a place where the agent's giving you as much verification evidence as possible." [08:09, Osmani]
- **Practice:** Use end-to-end, property-based and visual tests as the gates that allow automatic merge. — "end-to-end tests, property tests, any visual verification tests, things that can help us just get that confidence to merge those changes in automatically." [09:48, Osmani]
- **Practice:** Merge gate: merge only when the risk has been mitigated as far as possible. — "You have full confidence nothing's gonna go wrong or that you've mitigated that- ... as much as possible." [17:35, Osmani]
- **Practice (co-speaker):** Verify in every loop: the agent loop, the CI loop and maintenance. — "In each and every loop, it is important to verify the output" [12:00, Kapur]
- **Practice (co-speaker):** Use layered verification. Layer 1 is deterministic static analysis (bugs, security). Layer 2 is agentic review (logic and intent). Layer 3 is supply chain (malware, malicious packages). — "then there's a second layer where agentic review happens, where agents are used to like, uh, Addy was talking about, agents review" [12:30, Kapur]
- **Practice:** No formal-methods content in this talk. The strongest checks named are property tests.

## 5. Context / skills / hooks / CLAUDE.md / subagents
- **Practice:** Write team best practice and taste into CLAUDE.md or AGENTS.md so the reviewing agent can consult it. — "codify what you consider best practice and taste in your team's, like CLAUDE.md, AGENTS.md, anywhere where the agent can then consult during code review." [07:39, Osmani] (sentence starts at the end of 07:13)
- **Practice:** Use edit-triggered hooks that study diffs (see section 2). — "we have hooks that will then go and run on any edits." [06:43, Osmani]
- (Nothing on token efficiency, subagents or swarms specifically.)

## 6. Other: building agent systems well
- **Practice:** Govern agent fleets on three axes: control, permissions and sandbox. — "How do we think about control? How do we think about permissions? And how do we think about the sandbox?" [14:06, Osmani (inferred)]
- **Practice:** Give agents an identity and telemetry so you can see what they are doing. — "enterprises think about concerns like, uh, you know, agent identity and telemetry and being able to track what's actually" [13:37, Osmani (inferred)]
- **Practice:** Label agent-written code in PRs for accountability and auditability. The human owner stays accountable. — "I personally think it should." [15:26, Osmani]; "because we are, at the end of the day, still accountable for it." [16:24, Kapur]
- **Practice (juniors):** Build fluency in the different kinds of test. — "getting more experience in the different flavors of tests, whether it's like end-to-end tests, property tests, et cetera." [16:51, Osmani]

## SKILL.md rules (strictly from the talk)
1. Give every agent task a way to verify its own work before it starts. No verifiable check, no delegation.
2. Have an agent do a first-pass review of every change before a human reads it.
3. Make the agent try the change as a real user would (end-to-end tests, a browser run, lint, tools), and return the evidence (logs, screenshots, video).
4. Humans review the agent's verification evidence, not every line of the diff.
5. Write team standards and taste into CLAUDE.md or AGENTS.md so review agents enforce them.
6. Run hooks on every edit that inspect the diff, so mistakes are corrected while the PR is in flight.
7. Increase autonomy only as far as end-to-end, property and visual tests justify. Merge only when the risk is mitigated.
8. Label agent-authored changes. A named human owns each merge.
