# Matt Pocock — "Fixing the PR Bottleneck" (AI Engineer)

- Video: https://www.youtube.com/watch?v=LlgiOCmFG_w
- Transcript: https://ai.engineer/api/data/transcript?slug=youtube-40c0a903db79223717ca&format=json
- Coverage: full transcript 00:01–22:14 (last segment), read via WebFetch in four passes (00–08, 08–15:30, 15:30–end, targeted re-checks). Timestamps are ~30s segment starts, not exact word times. Quotes are as returned by the fetch tool's extractor (verbatim requested); the tool refused a full raw dump, so a few segments were read only for selected quotes.
- Caption doubts: [07:22] "cannot fail using those modes" — likely "mocks"; [13:51] "codingstandards.md" may be a caption run-together of a file name (e.g. coding-standards.md).

## 1. Ambition / volume of agent work
- **Practice:** Expect agents and deterministic code, not only humans, to initiate work in a "software factory" — "Some of the initiation is gonna be done by agents." [01:01]
- **Practice:** Every accelerator needs matching brakes, or the output is unreviewable — "you're gonna end up with a ton of slop crappy PRs that you're not gonna be able to touch or review" [02:20]
- **Practice:** Raise shipped quality to reduce the human review load, rather than reviewing more — "if you raise the quality of the code that you're shipping, you're gonna end up doing less human review" [03:51]

## 2. Hill climbing / feedback loops
- **Practice:** Treat the process that produces code as the product to improve; review the system, not just the code — "you're not just reviewing the code, you're reviewing the system that creates it." [20:14]
- **Practice:** Turn every repeated review comment into an automated check or standard — "you never want to write the same comment twice, right?" [20:14]
- **Practice:** Run a retrospective skill over sessions/PRs that proposes new checks and standards — "it will suggest automated checks and coding standards to make the next one better." [20:44]
- **Practice:** In retros, add navigation pointers to agents.md where the agent struggled — "Can we provide a pointer inside agents.md to help it out next time?" [21:14]
- **Practice:** Two-pass loop instead of one-shotting — "Stop trying to one-shot good code." [15:53]; "implement, you make it work, and then code review, you actually make it good." [13:21]

## 3. Research & planning
- **Practice:** Run an architecture skill that finds module-deepening opportunities, then implement from its output — "it essentially gives you opportunities for deepening modules" [09:22]; "Essentially, it gives you a HTML document" [09:52]; "And then you can go ahead and implement that." [09:52]
- **Practice:** Give the team (and agents) a shared design vocabulary in a skill — "I have a little codebase design skill that defines what locality is, defines what leverage is, defines what a seam is." [10:22]

## 4. Verification and review of agent work
- **Practice:** Three layers of brakes: deterministic checks, automated review, human review — "Deterministic checks where we have linting and tests and type checking and code quality metrics" [02:50]; "Layered on top of that, we have automated review." [03:21]; "the third layer, the final layer is human review." [03:21]
- **Practice:** Use more, and more creative, deterministic checks — they're cheap — "automated checks are cheap." [03:51/04:21]; "you're probably not using enough of them or not being creative enough with your use" [04:21]
- **Practice:** Don't trust green CI alone — "Does a green CI mean that the code is ready for merge? No, it does not." [04:53]
- **Practice:** Reject tautological tests that restate the implementation — "tautological tests, a test that just reasserts the implementation" [05:23]; "they're extremely structure sensitive" [05:52]
- **Practice:** Reject structure-sensitive tests (e.g. reading source to assert order) — "It's too sensitive to the structure of my code base." [06:52]
- **Practice:** Reject tests that can't fail because collaborators are stubbed out — "There are also tests that literally cannot fail" [07:22]; "we're just stubbing it out with some fake methods." [07:22] (caption doubt: "modes"→"mocks")
- **Practice:** Design your way out of bad checks with deep modules behind simple interfaces; force agents through the interface — "you can actually design your way out of these bad checks" [08:22]; "your job here is to force the agent to use that little interface instead of reaching into the implementation" [08:52]
- **Practice:** Run the code reviewer in a sub-agent with its own context, loading a repo coding-standards file — "it reads a file inside the repository called coding standards, which you can write, you can customize" [12:21]; "it also crucially runs it in a sub-agent. So it's got its own context window" [12:51]
- **Practice:** Build your own automated review and standards; don't outsource — "So I would say don't outsource automated review. Build your own." [14:52]; "Build up your own coding standards over time. Share them across your team." [14:52]
- **Practice:** The reviewer should commit fixes by default, not just comment — "The reviewer should commit. It should make fixes." [15:22]; "but the default should be commits." [15:53]
- **Practice:** Human gate by reversibility: classify each PR as one-way or two-way door; review one-way doors hard, skip many two-way doors — "is it a one-way door or is it a two-way door?" [17:14]; "Review the hell out of that PR." [17:44]; "You really don't need to review every single two-way door." [22:14]
- **Practice:** PR description states blast radius — "we need to understand the blast radius of this PR." [18:14]
- **Practice:** PR description uses pseudocode and visuals to convey the why fast — "the best thing I've come up with is using pseudocode." [18:44]; "shows things to you in images and diagrams instead" [18:44]; "make understanding the why as fast as possible." [19:14]
- **Practice:** Human review also checks that automated checks aren't lying — "to make sure the automated checks aren't lying" [16:23]

## 5. Context / token efficiency, skills, hooks, CLAUDE.md, subagents
- **Practice:** Keep coding standards out of the implementer agent; it's already overloaded — "don't put coding standards in your implementer agents, okay?" [11:30]; "if you try to impose your coding standards on it as well, it's going to perform worse." [12:00]; "it needs some budget for actually debugging the thing" [12:00]
- **Practice:** Load standards only into the (underloaded) reviewer, not global scope — "while implementation is overloaded, review is actually underloaded" [12:51]; "when you have coding standards, you don't put them in global scope." [13:51]; "You put them in codingstandards.md, and that way just the code review agent does it." [13:51]
- **Practice:** Retro on tool token efficiency — "Are there different tools that we're using in the session that can, you know, could be made more token efficient?" [21:14]
- **Practice:** Prune bloated steering files and skills — "So are there bloated steering files?" [21:44]; "Are there bloated skills that contribute to these bad results?" [21:44]

## 6. Other: building agent systems well
- **Practice:** Deep modules and locality are good for agents too — "Both of those are very good in code bases, and good for agents too it turns out." [10:52]
- **Practice:** Treat the repo as a shared agent environment — "We're all building an environment for our agents to operate in together." [19:44]
- **Practice:** Borrow ideas freely — "steal all the best ideas that everyone's got" [16:52]
- Reference: skills at aihero.dev/skills [22:14] (not visited).

## SKILL.md rules (strictly from the talk)
1. Never load coding standards into the implementer agent; put them in a repo coding-standards file read only by the review sub-agent.
2. Run every change as implement (make it work) then a separate review sub-agent (make it good); never one-shot.
3. Have the reviewer commit fixes by default, not leave comments.
4. Treat green CI as insufficient: reject tautological, structure-sensitive and cannot-fail (fully stubbed) tests.
5. Prefer deep modules with simple interfaces and force agents to use the interface, not the implementation.
6. Classify every PR as one-way or two-way door, state its blast radius, explain it with pseudocode/diagrams; review one-way doors hardest.
7. Never write the same review comment twice: convert it into an automated check or coding standard.
8. Run retrospectives on sessions/PRs to add checks, standards, agents.md pointers, more token-efficient tools, and prune bloated steering files and skills.
