# Matt Pocock — "Full Walkthrough: Workflow for AI Coding" (workshop, AI Engineer Europe 2026)

- Video: https://www.youtube.com/watch?v=-QFHIoCo-Ko
- Transcript: https://ai.engineer/api/data/transcript?slug=ai-coding-workflow&format=json
- Coverage: full transcript (~75k chars, 00:00:15 to 01:35:07), read via 7 targeted WebFetch passes. Timestamps are the start of the caption segment containing the quote (converted from startMs), so the words may fall a few seconds to a minute later. Quotes are verbatim as returned by WebFetch's extractor (capped ~125 chars), not character-checked against raw JSON.
- Caption doubts: "goright" (go right), "Claude.md" (CLAUDE.md), "John Amsterhout" (John Ousterhout), "specced to code" (likely "spec-to-code").
- Not in talk: hooks are never mentioned; he says "I'll explain why in a minute" about passing the last five commits but never does.

## Workflow steps in order

1. **Grill (human-in-the-loop alignment):** run a "grill me" skill, which uses a subagent to explore the repo, then questions you one at a time, each with a recommended answer, until you share an understanding. [00:16:17–00:18:34]
2. **Prototype if needed (esp. front end):** have it build throwaway prototypes, then feed what you learn back into the grilling. [01:00:53–01:03:32]
3. **Write a PRD (the "destination document"):** just ask "Write a PRD". It holds the problem, the solution, user stories, implementation decisions and testing decisions. He does not review it. [00:28:17–00:35:19]
4. **Break the PRD into issues (the "journey"):** independently grabbable vertical slices (tracer bullets) with blocking relationships, each marked AFK or human-in-the-loop, stored as local markdown files on a Kanban-style backlog. [00:39:23–00:51:58]
5. **Human leaves the loop ("night shift"):** run the implementer once (once.sh) and watch it, then run the AFK Ralph loop in a Docker sandbox. Each iteration gets the issues, the last five commits and a prompt: pick the next AFK task by priority, explore the repo, do it with TDD, run feedback loops, and print "no more tasks" when the backlog is done. [00:51:58–00:56:56]
6. **Automated review in a fresh context:** the reviewer gets coding standards pushed into its context. [01:04:58–01:06:05, 01:29:10]
7. **Human QA:** you apply your taste to the result. [01:12:19]
8. **Scale up (Sandcastle):** run the loop in parallel, one worktree and Docker sandbox per agent, then review the commits and have a merger agent combine the branches. He uses Sonnet to implement and Opus to review. [01:30:29–01:31:51]
9. **Maintain the codebase:** keep deep modules and run the "improve codebase architecture" skill. [01:16:52–01:22:14]

## 1. Ambition / what to hand agents / AFK loops
- **Practice:** Replace fixed multi-phase plans with a loop that runs until done (Ralph). — "This is a loop. We've just got phase one, phase two, phase three, phase four. Why don't we just have phase N?" [00:06:20]
- **Practice:** Split work into human-in-the-loop planning and AFK implementation. — "But planning, this alignment phase, has to be human-in-the-loop. Has to be." [00:26:53]
- **Practice:** Some tasks need no human at the keyboard. — "There are tasks where the human can be away from the keyboard, and it doesn't matter." [00:26:53]
- **Practice:** Mark backlog tickets AFK when an agent can take them alone. — "This is an AFK task. This is something we can just pass off to an agent to do its thing." [00:40:42]
- **Practice:** Day shift and night shift. — "This is the day shift for the human,right? Planning everything, getting all the stuff ready." / "once we kick it over to the night shift, the AI can just work AFK." [00:53:25]
- **Practice:** Implementer script: cat all issue markdown files into a variable, add the last five commits and the prompt, then run Claude Code with accept-edits permission mode. — "we grab all of the issues, which are inside markdown files, and we cap them into a local variable." [00:53:25]; "we just run Claude code with permission mode, accept edits," [00:54:41]
- **Practice:** Sandbox the AFK loop. — "And the crucial part here is we're running it in Docker sandbox as well." [00:54:41]
- **Practice:** Run the single-iteration (HITL) version repeatedly before going AFK. — "Running this again and again is essential because you're going to see what the agent does" [00:55:44]
- **Practice:** Give the loop an explicit stop token. — "If all AFK tasks are complete, output this no more tasks thing. And then the next thing, pick the next task." [00:55:44]
- **Practice:** Put task-priority order in the prompt. — "So it's prioritizing critical bug fixes, development infrastructure, then tracer bullets," / "then polishing quick wins, and refactors." [00:56:56]
- **Practice:** Start sequentially, with one agent. — "We're just going to run one coding agent at a time." [00:56:56]
- **Practice:** Parallelize through a Kanban backlog, not a sequential plan. — "a sequential plan can really only be picked up by one agent." [00:50:30]

## 2. Hill climbing / feedback loops
- **Practice:** Feedback loops limit output quality, so improve them first when output is bad. — "if you're getting bad outputs from your AI, you often need to increase the quality of your feedback loops." [01:09:47]
- **Practice:** — "the quality of your feedback loops influences how good your AI can code" [01:09:47]
- **Practice:** Every task ends with feedback loops. — "So we explore the repo, use TDD to complete the task." / "And we then run some feedback loops." [00:56:56]
- **Practice:** Vertical slices give feedback early; horizontal layers delay it. — "AI loves to code horizontally. So it loves to code layer by layer." [00:43:08]; "You don't get feedback on your work until you've really started or completed phase three." [00:43:23]
- **Practice:** A testable codebase gives better loops. — "if our codebase is easy to test, then our feedback loops are going to be better" [01:15:46]
- **Practice:** Prototypes give early feedback. — "Give me three prototypes that I can click between in a throwaway route that I can decide which one looks best." [01:03:32]
- Note: types, lint and pre-commit hooks are not named specifically in the extracted segments.

## 3. Research & planning method
- **Practice:** Grill-me skill prompt. — "Interview me relentlessly about every aspect of this plan until we reach a shared understanding." [00:16:17]
- **Practice:** One question at a time, each with a recommended answer. — "For each question, provide your recommended answer." / "Ask the questions one at a time" [00:16:17]
- **Practice:** Use the grilling to learn the repo too. — "At this point, you can ask it, by the way, questions to deepen your understanding of the repo." [00:18:34]
- **Practice:** Aim for a shared design concept (Brooks). — "I needed to be on the same wavelength as the AI, as my agent." [00:17:23]
- **Practice:** Keep two documents: destination (PRD) and journey (issues). — "We need something to document the destination, and we need something to document the journey." [00:29:27]
- **Practice:** PRD sections. — "We've got some problem statements, the problem the user is facing, the solution to the problem, and a set of user stories." / "a list of implementation decisions that were made and a list of crucially testing decisions too." [00:31:56]
- **Practice:** Don't review the PRD; it only summarizes the agreed design. — "Yeah, I don't look at these. I don't look at these." / "what am I testing at this point?" [00:35:19]
- **Practice:** Issues skill prompt. — "break a PRD into independently grabbable issues using vertical slices, tracer bullets" [00:44:36]
- **Practice:** Reject proposed slices that are horizontal. — "That's just one slice there. And that to me feels like a horizontal slice." [00:45:34]
- **Practice:** Keep issues as local markdown files. — "Create them in local markdown files instead, referencing the local version." [00:51:58]
- **Practice:** On teams, PRDs and issues are shared and argued over. — "these assets are going to be shared and argued over, and you're going to have requests for comments on them." [01:01:51]
- **Practice:** Read the classic books. — "And these books, 20-year-old books, have already done that." [00:45:54]

## 4. Verification of agent work
- **Practice:** Use TDD. — "TDD, I found, is absolutely essential for getting the most out of agents." [01:06:05]
- **Practice:** Writing tests first stops the agent cheating. — "It tends to try to cheat at the tests because it's sort of doing it in layers." [01:07:27]
- **Practice:** Run an automated self-review before human QA. — "you should get it to review its own code before you then QA it." / "I found that that catches a ton of different bugs." [01:04:58]
- **Practice:** Review in a cleared context, because a reviewer in a full context is dumber than the implementer. — "if you clear the context, then you're essentially going to be able to just review in the smart zone" [01:06:05]
- **Practice:** Human QA applies taste. — "QA is how I then impose my opinions back onto the codebase, how I impose my taste." [01:12:19]
- **Practice:** Keep hold of the code; this is not vibe coding. — "You need to keep a handle on the code. You need to understand what's in it." [00:12:53]; "This is not a spec to code compiler." [01:34:10]
- **Practice:** In the parallel loop, review the commits each agent made. — "Then if it created some commits, we then review those commits." [01:30:29]

## 5. Context / token efficiency, skills, CLAUDE.md, subagents
- **Practice:** Stay in the smart zone, roughly 100K tokens. — "So I consider that it is about 100K at the moment is the smart zone." [00:37:44]
- **Practice:** Size tasks to fit it. — "we kind of want to size our tasks in a way that sticks within the smart zone." [00:04:09]
- **Practice:** Show token usage in the status line. — "you need to know exactly how many tokens you're using so that you know how close you are to the dumb zone." [00:09:32]
- **Practice:** Clear rather than compact (Memento). — "I much prefer my AI to behave like the guy from Memento because this state is always the same." [00:10:36]
- **Practice:** Keep the system prompt minimal. — "You want this to be as small as possible." [00:07:21]
- **Practice:** Delegate exploration to subagents, which return only the essentials. — "drip-feeds the important stuff back up to the orchestrator agent" / "even though the sub-agent burned a ton of tokens, I haven't actually increased my token usage that much." [00:17:23]
- **Practice:** Push vs pull. — "Push is where you push instructions to the LLM." / "Pull is where you give the agent an opportunity to pull more information." [01:27:52]
- **Practice:** Skills are pull: a repo file with a description header. — "So a skill is something that can sit in the repo, and it has a little description header" [01:27:52]
- **Practice:** Push coding standards to the reviewer and let the implementer pull them. — "is that in the reviewer, I would push the coding standards." / "In the implementer, I would allow it to pull." [01:29:10]
- **Practice:** CLAUDE.md is always-on push, so keep it small (his example: "talk like a pirate"). — "if you put something in Claude.md, talk like a pirate," [01:27:52] (caption: CLAUDE.md)
- **Practice:** Delete stale docs (doc rot). — "I tend to not keep it around. I tend to get rid of it." [01:24:28]

## 6. Building agent systems well
- **Practice:** Codebase quality sets agent quality. — "bad codebases make bad agents" [00:36:35]
- **Practice:** Use deep modules: small interfaces over big implementations. — "modules that have a little interface on there that expose a small, simple interface" [01:16:52]
- **Practice:** Design the interface yourself and delegate the implementation. — "What I think you should do is design the interface for these modules, but then delegate the implementation." [01:19:43]
- **Practice:** Run an "improve codebase architecture" skill on the repo. — "just try running this skill on your repo and see what happens." [01:22:14]
- **Practice:** Run parallel loops with a worktree and Docker sandbox per agent (Sandcastle). — "So you have a run function that creates a work tree, sandboxes it in a Docker container," [01:30:29]
- **Practice:** Use a merger agent for the parallel branches. — "we pass those into a merger agent, which takes in a merge prompt, takes in the branches that were created" [01:31:51]
- **Practice:** Use a cheaper model to implement and a stronger one to review. — "I'm actually using Sonnet for implementation and Opus for reviewing" [01:31:51]

## SKILL.md rules (strictly from the talk)
1. Keep every task under about 100K tokens; clear context between tasks instead of compacting.
2. Grill before you build: ask one question at a time, each with a recommended answer, until you share an understanding.
3. Write a PRD (problem, solution, user stories, implementation decisions, testing decisions), then split it into vertical-slice issues tagged AFK or HITL.
4. Run one HITL iteration of the loop and watch it before running the AFK loop in a sandbox with a "no more tasks" stop signal.
5. Use TDD: write a failing test first, then run the feedback loops on every task.
6. When output is bad, improve the feedback loops before anything else.
7. Review in a fresh context with coding standards pushed in; let implementers pull standards via skills.
8. Keep the system prompt and CLAUDE.md minimal; put detail in skills the agent can pull.
9. Delegate exploration to subagents that report back only the essentials.
10. Design module interfaces yourself, delegate the implementation, and delete stale docs.
