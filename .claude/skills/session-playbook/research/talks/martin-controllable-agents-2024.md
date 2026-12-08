# Lance Martin — "Architecting and Testing Controllable Agents" (workshop)
- Event: AI Engineer World's Fair 2024
- Video: https://www.youtube.com/watch?v=ib-wTAvCZqg
- Transcript: https://ai.engineer/api/data/transcript?slug=architecting-and-testing-controllable-agents&format=json
- Coverage: about 0:00–76:00 read (2 WebFetch passes; no further offset offered). The transcript is cut off at ~76:00 in the final Q&A question. It is auto-generated, and the quotes came through WebFetch's summariser, so treat wording as near-verbatim. Times are converted from ms start offsets.
- Era note: LangChain/LangGraph-specific APIs are skipped, and only the patterns that still generalise are kept.

## 1. Agent vs workflow control trade-offs
- **Practice:** Define the axis. An agent is an LLM setting control flow. A chain is control flow fixed by the developer. — "agent is just one where the control flow is set by an LLM." [2:24]; "chains, developer-defined control flow. I set it ahead of time." [2:50]
- **Practice:** Fixed workflows trade flexibility for reliability, so aim for the middle: developer-defined graph, LLM decisions only at the edges. — "They are not flexible, but they're very reliable." [6:42]; "you can w- incorporate LLM-dictated decision-making in the edges of your graph." [8:38]
- **Practice:** Constrain control flow to get reliability, above all on weaker or local models. A free-form ReAct loop derails more easily. — "LangGraph allows you to significantly constrain the control flow of your app and get higher reliability." [21:55]; "ReAct agents kinda go off the rails much more easily." [22:08]
- **Practice:** Evidence from his own eval: the constrained graph ran reliably on a local 8B model and reached 80% with a 70B model, while the ReAct trajectories were poor even on GPT-4o. — "actually gets up to 80%." [20:36]; "The tool calling though, even here, is degraded." [21:45]; "you really can't run the ReAct agent locally with an eight billion model reliably." [67:26]
- **Practice:** Keep open-ended autonomy for genuinely open-ended tasks. — "for a very open-ended task, I do agree, maybe you do need" [13:39]
- **Practice:** Allowing cycles means you must cap iterations with a recursion or step limit. — "you set a recursion limit in your LangGraph config." [37:22]

## 2. Testing / evaluating agents (hill climbing)
- **Practice:** Build an eval loop to measure improvement over time. The moat is evals, guardrails and a data flywheel, not the model. — "the model is not the moat." [23:11]; "how are you measuring improvement of your app and ensuring it always gets better?" [~23:58–24:06]
- **Practice:** Start from a dataset of examples to test on. — "You have some datasets. That's some set of examples you wanna test on." [17:15]
- **Practice:** Evaluate on two axes: end-to-end answer correctness, and the trajectory (the tool-call sequence), because a right answer can hide a wasteful path. — "You don't care anything what's happening inside the end-to-end performance." [18:55]; "they can make some weird trajectory of tool calls that's highly inefficient, but still gets to the right answer." [19:14]
- **Practice:** Trajectory eval: list the expected step sequences, log each node's name as it runs, and compare. — "you can enumerate, here's the steps I expect to take through the cycle." [53:31]; "Each node in my graph, I just append this step name, right?" [54:47]; "I compare the tool calls that the thing did to these trajectories." [53:56]
- **Practice:** For long, open-ended agents, drop exact-trajectory matching and check for aberrant behaviour such as repeated tool calls. — "trajectory evaluation may not be appropriate." [26:56]; "is it repeating certain tool calls?" [27:44]; "Can you evaluate for clearly aberrant behaviors" [28:10]
- **Practice:** Use an LLM-as-judge to compare the output with a reference answer. — "You can actually have an LLM look at those two answers jointly and reason, is it correct?" [17:53]
- **Practice:** With no reference, grade the answer against the retrieved documents for groundedness. — "There's three different types of grading you can do that don't require a reference" [30:53]; "Compare your answer to the retrieved documents." [31:47]
- **Practice:** Keep judge criteria binary. 0–5 scales add cognitive load. — "Don't have some kind of arbitrary scale from zero to five with high cognitive load the LLM has to think about." [35:24]; "Yes/no. Very simple binary grading." [35:35]
- **Practice:** Use fast, cheap checks for in-app grading: a small fine-tuned or very fast model. — "Fine-tune a small, low capacity, extremely fast, and effectively very cheap to deploy model." [35:12]
- **Practice:** Keep an offline regression test set as well. In-app checks don't replace it. — "if you want to test for regressions, it's still very difficult to do otherwise." [49:13]
- **Practice:** Avoid multi-agent graders in production, since they add latency and complexity. — "I would not think about like a multi-agent system in a production setting doing any kind of grading." [51:08]

## 3. Research & planning
- **Practice:** Put an explicit routing/planning node at the start of the graph, rather than letting the agent improvise the path. — "I personally like to do explicit routing as a node at the start of my graph" [59:41]; "This is kinda like the planning step." [56:52]
- **Practice:** In the research/RAG loop, grade retrieved docs for relevance before using them. — "why don't we reflect on the docs we retrieved and ask, are they actually relevant?" [9:09]
- **Practice:** Measure retrieval quality directly with precision and recall on the retrieved docs. — "You can actually look at your retrieved docs, measure precision and recall." [74:01]

## 4. Verification
- **Practice:** Generate, then test against unit tests, auto-generated or existing. On failure, feed the errors back and retry. — "check it against a number of unit tests, auto-generated or pre-existing." [11:49]; "if it fails unit tests, feed back those errors to LLM and try again." [11:59]
- **Practice:** Start with the cheapest deterministic check, such as an import check, and send its error text back. — "I very simply implemented a unit test for import checks." [12:24]; "Look, this isn't a real import. Try again." [47:12]
- **Practice:** Run unit tests inside the app at runtime, especially on structured output, because LLMs self-correct well from test feedback. — "simple unit tests like this can actually run in your app itself." [33:10]; "Because LLMs are so good at self-correcting, if you run unit testing in your application," [34:10]; "unit tests are fast and cheap to run" [34:22]
- **Practice:** Check the answer against its sources to catch hallucinations before returning it. — "you can actually reflect on the answer relative to the documents and catch hallucinations." [10:08]

## 5. Context / token efficiency
- **Practice:** Decouple what you index for retrieval from what you pass to the LLM: index small chunks or summaries, keep full docs in a store. — "Decoupling what you actually index for retrieval from what you pass to the LLM" [69:05]; "you can actually use like a doc store to store the full document." [70:05]
- **Practice:** Weigh the costs of full-document context. It burns tokens and makes retrieval harder to audit. — "it can be wasteful in terms of tokens to pass full documents through." [70:18]; "higher latency, higher token usage, can't audit retrieval" [71:51]
- **Practice:** Don't over-restrict chunk size. The trend is towards higher recall as context gets cheaper. — "you wanna avoid being overly restrictive with your chunk size." [70:34]; "a lot of people are moving towards higher recall because these LLMs are getting cheaper" [74:46]

## 6. Other generalisable points
- **Practice:** Non-determinism is the core problem that structure and tests are there to manage. — "LLM non-determinism. LLMs are not deterministic." [5:47]
- **Practice:** Learn the ideas (control flow, eval types, self-correction), not one framework's implementation. — "frankly, I think it's important just to understand the ideas rather than the implementation." [23:38]
- **Practice:** Bring self-correction and self-reflection into the running app itself. — "anything you can do here with terms of kind of agentic self-correction, self-reflection in your app itself." [24:38]

## SKILL.md rules (strictly from the talk)
1. Fix the control flow as a developer-defined graph, and let the LLM decide only at the edges. Use a free-form agent only for genuinely open-ended tasks.
2. Cap every loop with a recursion/step limit.
3. Eval every agent change on a dataset, on two axes: final-answer correctness (binary LLM-as-judge vs reference) and the tool-call trajectory vs the expected steps. For long open-ended runs, flag aberrations such as repeated calls instead.
4. Use only binary yes/no criteria for judges, never 0–5 scales.
5. Verify generated output with cheap deterministic tests (imports, execution, schema), and feed failures back to the model to retry.
6. Index small units and load full source context only when needed. Grade retrieved context for relevance and the answer for groundedness against it.
