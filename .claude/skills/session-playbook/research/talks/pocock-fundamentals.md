# Matt Pocock: "Software Fundamentals Matter More Than Ever" (AI Engineer Europe 2026)

- Video: https://www.youtube.com/watch?v=v4F1gFy-hqg
- Transcript: https://ai.engineer/api/data/transcript?slug=software-fundamentals-for-ai-coding&format=json
- Coverage: whole transcript, 00:14 to the close (last segment starts 17:35; the talk is about 18 minutes). The JSON was not truncated. I read it in full through WebFetch. The fetch tool would not dump the text verbatim, so each quote below was extracted by asking for exact wording.
- Timestamp caveat: the captions come in segments of about 60 seconds. Each [MM:SS] is the start of the segment that holds the quote, so the real moment can be up to about 1 minute later. Where two extraction passes put a topic in neighbouring segments, the item is marked (caption doubt: ±1 segment).

## 1. Ambition / what to hand agents
- **Practice:** Treat the agent as a tactical programmer. The human keeps the strategic, system-level thinking. — "You need someone thinking on the strategic level." [17:35]; "a kind of tactical programmer" [16:27]
- **Practice:** Delegate the implementation inside a module, but own the interface design yourself. — "Design the interface, delegate the implementation." [16:27]
- **Practice:** Don't regenerate code from a revised spec over and over ("specs-to-code"). It degrades the codebase. — "I kept running the compiler, kept running the compiler, and I would just end up with garbage." [01:27]
- **Practice:** Don't assume code is cheap. Bad code is now the costliest it has ever been, because AI does well only in good codebases. — "code is not cheap. In fact, bad code is the most expensive it's ever been." [03:35]; "AI in a good code base actually does really, really well." [03:35]
- **Practice:** Once a plan is aligned, hand it to an AFK (away-from-keyboard) agent. — "And then your AFK agent will then pick it up." [06:49]

## 2. Hill climbing / feedback loops
- **Practice:** Your speed limit is your feedback rate. Don't let the agent write more code than its feedback can check. — "The rate of feedback is your speed limit" [10:04]
- **Practice:** Watch for the agent "outrunning its headlights": a big burst of code, checked only afterwards. — "It will produce huge amounts of code and then think, oh, I should probably type check that, actually." [10:04]
- **Practice:** Make the agent test as it goes, in small, deliberate steps. — "which means that you should be testing as you go, taking small deliberate steps." [10:04]
- **Practice:** Give the agent feedback channels: static types, automated tests and browser access. — "We can use static types." [10:04]; "And you obviously also need automated tests." [10:04]; "you're not giving the LLM access to the browser so it can look around" [10:04]
- **Practice:** Use TDD (red, green, refactor) to force small steps. He names it skill three. — "You create a test first, you make that test pass, and then you refactor the code to make it nicer" [11:08]; "And so skill number three is TDD." [11:08]

## 3. Research & planning method
- **Practice:** Before planning, reach a shared "design concept" (Fred Brooks's term) with the AI. It can't be captured as a file. — "It's not an asset. It's not something you can put in a Markdown file." [04:41]; "no one knows exactly what they want" [04:41]
- **Practice:** Use a "Grill Me" skill. It makes the AI interview you relentlessly, as an adversary, until you understand each other. — "Interview me relentlessly about every aspect of this plan until we reach a shared understanding." [05:44]; "it turns the AI into a kind of adversary" [05:44]
- **Practice:** Prefer grilling to the default plan mode, which rushes to produce a document. Align first. — "Plan mode is extremely eager to create an asset." [06:49] (caption doubt: ±1 segment); "Whereas I think it's a lot nicer to reach a shared design concept first." [06:49]
- **Practice:** Turn the grilled understanding into a PRD. — "you can take that and turn it into a product requirements document" [05:44]
- **Practice:** In the PRD, name the module changes and their interfaces. — "So when I write a PRD, inside the PRD, I'm specific about the module changes and the interfaces inside those modules" [16:27]

## 4. Verification of agent work
- **Practice:** Use ease of change as the codebase-quality test. — "If you can't change a code base without causing bugs, then it's a bad code base." [02:31]
- **Practice:** Test and verify at the module interface. Treat the inside as a gray box. — "You test at the interface, you verify using that interface, and you're good to go." [14:14]; "as long as you have a testable boundary outside the module" [15:17]
- **Practice:** Design for testability. An easy-to-test codebase gives the LLM better feedback, which gives better code. — "Because you're able to give better feedback to the LLM, it produces better code." [11:08]

## 5. Context/token efficiency, codebase design, skills, CLAUDE.md, subagents
- **Practice:** Keep a "ubiquitous language" glossary (from DDD): a Markdown list of terms shared by you and the AI. — "It's essentially a Markdown file full of a list of terms that you and the AI have in common." [07:55]
- **Practice:** Generate that glossary with a skill that scans the codebase for terms. It cuts verbosity and improves planning. — "Basically, it just scans your code base, looks for terminology, and then creates a Markdown file." [08:57]; "it not only improves the planning, but it allows the AI to think in a less verbose way" [08:57]
- **Practice:** Check each glossary term against what it actually means. — "you really make sure that they're aligned with what it actually means" [07:55]
- **Practice:** Build a few large, deep modules with simple interfaces rather than many shallow ones. Agents struggle to navigate scattered tiny blobs. — "There should be relatively few large, deep modules with simple interfaces." [12:09]; "where you have a ton of different tiny little blobs that the AI has to walk through and navigate" [13:05]
- **Practice:** Run an "improve codebase architecture" skill to consolidate related code into deep modules. — "Improve code base architecture." [14:14] (caption doubt: the summary pass placed it at 13:05)
- **Practice:** Keep tight control over interfaces, or the AI may wreck the design. — "And these interfaces, you should probably have a lot of control over them and design them really well." [13:05]; "Otherwise, AI might mess up the design." [14:14]
- **Practice:** To cope with output volume and fatigue (failure mode six), review interfaces rather than implementations. — "I have found this has really saved my brain" [15:17]
- Not covered in the talk: CLAUDE.md, subagents and context-window management (I found no mention of them). His skills are published in the "Matt Pocock skills" GitHub repo. — "it's in the GitHub repo Matt Pocock skills." [17:35]

## 6. Other: building agent systems well
- **Practice:** Every day, invest in the system's design (Kent Beck), not only in features. — "Invest in the design of the system every day." [16:27]
- **Practice:** Frame problems as named failure modes, each with a fix (1: AI built the wrong thing → grill; 2: too verbose → shared language; feedback loops/TDD; shallow modules → deep modules; 6: can't keep up → gray-box modules). — "So the first one is that the AI didn't do what I wanted." [04:41]; "Now, failure mode number two is that the AI is just way too verbose." [06:49]
- **Practice:** Apply long-standing fundamentals (Ousterhout, Pragmatic Programmer, DDD, Brooks, Beck). These skills now matter more. — "software fundamentals matter now more than they actually ever have" [00:19]

## SKILL.md rules
1. Before planning, grill the user relentlessly until you share a design concept. Don't jump straight to a plan document.
2. Write the agreed design into a PRD that names each module change and its interface.
3. Keep a ubiquitous-language Markdown glossary of shared terms, generated from the codebase, and use those terms.
4. Work in small TDD steps (red, green, refactor). Never write more code than types, tests and browser checks can verify.
5. Prefer a few deep modules with simple interfaces. Consolidate shallow, scattered code.
6. Let the human design the interfaces. Delegate implementation, and test and verify at the interface boundary.
7. Invest in system design every day. Never regenerate code from specs without regard for the design.
