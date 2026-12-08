# Lance Martin — "Context Engineering for Agents" (Latent Space podcast, 2025-09-11)

- Video: https://www.youtube.com/watch?v=_IlTcWciEC4
- Transcript: https://rss.beehiiv.com/podcasts/transcriptions/01a16015-fe96-728e-aa0c-9dd730ac7d73.vtt
- Coverage: the whole VTT (00:00:00 to 00:57:18, 373 cues), read through 6 targeted WebFetch passes. The fetch tool would not return the raw transcript, so the quotes below are exact caption excerpts it extracted. They are not my own reading of every cue.
- Caption caveats: the VTT has **no speaker labels**. Lines are attributed to Lance Martin only where they are first-person accounts of his own work (Open Deep Research, his llms.txt tests, his memory setup), or where he is the guest answering. Timestamps are cue starts and may be off by one cue. Some quotes came back with two different times; both are given. The captions say "lm.text" (meaning llms.txt) and "Claw Code" (meaning Claude Code).
- Not in the recording: no discussion of formal verification, tracing or observability, LangSmith, write/select/compress/isolate as named terms, tool-count limits, or a scoping or research-brief phase. Lance's own list of themes is "offloading, reducing context, retrieval, context isolation" [00:32:36], plus caching.

## 1. Ambition / bitter lesson / removing structure
- **Practice:** Add the scaffolding you need today, and plan to remove it as models improve. — "We should be adding structure necessary to get things to work today" [00:48:30]
- **Practice:** Expect your own structure to become the bottleneck. — "you typically need to add some amount of structure to get the performance you want" [00:44:07] / "But over time, that structure can bottleneck your further progress." [00:44:12]
- **Practice:** Keep re-testing your assumptions, and be ready to rebuild from scratch. — "You have to be constantly reassessing your assumptions when you're building AI applications" [00:45:48]; "I had to rip out the entire system and rebuild it twice, rechecking my assumptions" [00:47:28]
- **Practice:** Build for the next model. A product that doesn't quite work yet can be the right bet. — "building products that explicitly don't quite work yet can be a good approach" [00:50:16]
- **Practice:** Favour giving users fairly direct access to the model over heavy scaffolding. — "give users unfettered access to the model without much scaffolding around it" [00:48:02]
- **Practice:** Build something, then give people an on-ramp to it. — "Build a thing, create an on-ramp for it." [00:56:50]

## 2. Hill climbing / evals
- **Practice:** Measure the agent against a public benchmark. Lance cites Deep Research Bench for Open Deep Research. — "according to Deep Research Bench, the best performing deep research agent" [00:08:01] (caption doubt: the same cue time was also returned for a summarization quote)
- **Practice:** Each architecture change (workflow, then agent, then one-shot writing) was one hill-climbing step, driven by re-checking results. — "rebuild it twice, rechecking my assumptions" [00:47:28]
- **Practice:** Track cost per run as a metric. The naive design used 500k tokens. — "was using five hundred thousand tokens." [00:03:30] / "It was like a dollar to two dollars per run." [00:03:40]
- (The recording says nothing about how evals were built or run.)

## 3. Research method (Open Deep Research design)
- **Practice:** v1 was a fixed workflow: split the problem into sections and run them in parallel. — "Decompose the problem into a set of sections and parallelize each one" [00:45:21]
- **Practice:** v2 dropped that structure in favour of an agent with tool calling, once tool calling became reliable. — "So then I moved to an agent, started to remove structure, allow for tool calling" [00:46:20]; "when tool calling got good within Anthropic and, you know, sometime mid last year" [00:55:38]
- **Practice:** Sub-agents gather research in parallel, but the report is written in one pass at the end, because sub-agents don't coordinate well. — "Subagents don't communicate effectively with one another." [00:46:36]; "So I ripped out the independent writing and did a one-shot writing at the end" [00:47:01]; "they do the writing in one shot at the end." [00:12:55]
- **Practice:** Research parallelises well because it is read-only. — "But with deep research, it's really only reading." [00:12:35]

## 4. Verification
- **Practice:** Keep tool-call errors in the context so the agent can correct itself. Lance agrees with Manus here. — "for tool call errors, I actually like to keep them in personally." [00:29:18]; "Manus says keep it in and so you can learn from the mistakes." [00:27:53]
- **Practice:** Watch for context poisoning. A hallucination that enters the history stays there and spreads. — "that hallucination then is stuck in the history of the agent" [00:28:36] (Lance relaying Drew Breunig's "context poisoning" [00:28:22])
- **Practice:** Use human corrections as the check, and feed them back into instructions. See section 6 on memory.
- (No formal verification, test harness or tracing is discussed.)

## 5. Context engineering
- **Practice:** Context engineering means giving the model exactly what it needs for the next step. — "feeding an LM just the right context for the next step" [00:01:19] (Lance citing Karpathy)
- **Practice:** Long contexts hurt quality, so cap them. — "there's degradation of performance with respect to context length" [00:04:19]; "there's all these weird and idiosyncratic failure modes as context gets longer" [00:04:06]
- **Practice (offload):** Never feed full tool output straight back. Write it to disk or state and return a summary. — "Don't just naively send back the full context of each of your tool calls." [00:06:28]; "write those to disk, and you can write back a summary" [00:06:31]; "offloading is important, and you should probably do it" [00:09:43]
- **Practice (compress):** Prompt summaries for recall: exhaustive bullets of the key facts. — "I try to prompt the summarization model to give an exhaustive set of kind of bullet points" [00:08:12]
- **Practice (compress):** Compact or prune at tool-call boundaries, and be wary of irreversible pruning. — "at tool call boundaries is a pretty reasonable place to do some kind of compaction or pruning." [00:25:58]; "pruning comes with risk, particularly if it's irreversible" [00:27:02]; "You have to be careful about information loss." [00:27:42]
- **Practice (isolate):** Use multi-agent only when tasks parallelise cleanly, such as reading. For coding, avoid sub-agents that make conflicting decisions. — "use multi-agent in cases where there's very clear and easy parallelization of tasks." [00:12:10 / 00:12:23]; "Don't do sub-agents because each sub-agent implicitly makes decisions, and those decisions can conflict." [00:11:57] (Lance quoting Cognition's position)
- **Practice (retrieve):** Agentic search with simple tools like grep beats indexing as an 80/20. — "They just use agentic search, and that's a really good eighty/twenty." [00:16:33]; "I actually personally don't do vector store indexing." [00:19:10]
- **Practice (retrieve):** For docs, use an llms.txt with good descriptions plus a simple file-loader tool. Have a cheap LLM write the descriptions. — "Just that passed to the code agent with a simple tool just to grab files is extremely effective." [00:18:51]; "pass it to a cheap LLM to write a high-quality summary of each doc" [00:20:31]; "the descriptions in your lm.text matter a lot" [00:21:17]
- **Practice (tools):** Keep tools minimal and simple. — "just using simple tool calls, for example, using grep, to kind of poke around your files." [00:16:01]
- **Practice (prompts):** Store reusable prompts in MCP servers. — "storing prompts in MCP servers is actually pretty important" [00:23:05]
- **Practice (cache):** Cache for cost and latency. It does not fix context rot. — "caching reduces both latency and cost significantly." [00:33:12]; "caching doesn't solve the long context problem." [00:34:38]

## 6. Other agent-building practices
- **Practice:** Memory: reading is simple (Claude Code loads CLAUDE.md every time). Writing memories is the hard part. — "for reading memories, they just suck in your Claude MDs every time" [00:38:03]; "the writing of memories is tricky" [00:39:19]
- **Practice:** Pair memory with human-in-the-loop. Turn the user's edits into updated instructions. — "Memory pairs really well with human in the loop." [00:41:04]; "update the instructions based upon my edits." [00:41:54]
- **Practice:** Prefer low-level orchestration primitives over opaque agent abstractions, so you can tear things down. — "you might not know what's behind that abstraction." [00:52:55]; "I don't particularly like agent abstractions for the exact reason." [00:53:04]
- **Practice:** Long-running or ambient agents make context engineering unavoidable. — "if you have ambient agents, very long-running agents, you're gonna run into this kind of context engineering" [00:40:46]

## SKILL.md rules (strictly from the recording)
1. Never return raw tool output into context. Write it to a file and pass back a summary plus the path.
2. Summarize for recall: exhaustive bullet points of the key facts. Compact at tool-call boundaries, and avoid irreversible pruning.
3. Use parallel sub-agents only for read-only or cleanly separable work. Have one agent write the final output in a single pass.
4. Keep tool errors in context so the agent can self-correct. Watch for hallucinations that persist in the history.
5. Retrieve with agentic search (grep, file loaders) and an llms.txt with good LLM-written descriptions, before reaching for vector indexes.
6. Add only the structure today's model needs. Re-test assumptions with each new model and remove scaffolding that has become a bottleneck.
7. Turn human corrections into updated instructions or memory.
8. Use caching for cost and latency, not as a fix for long-context degradation.
