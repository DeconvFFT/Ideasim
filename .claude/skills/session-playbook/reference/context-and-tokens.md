# Context and tokens

Write, select, compress, isolate.
- Write: plans, progress, lessons and large tool output go to files. Pass paths and short summaries.
- Select: load skills by phase (progressive disclosure). Search with grep/file reads before vector indexes. Keep the tool set small; push actions to scripts.
- Compress: summarise at tool-call boundaries into exhaustive bullet points of key facts. Keep raw history retrievable; compaction is lossy.
- Isolate: sub-agents for parallel reads and exploration; they return essentials only.

Cache
- Order: system -> tools -> CLAUDE.md/skills -> memory -> session state -> messages. Keep everything before session state byte-identical.
- Cache-hit rate is a metric. Adding or removing a tool breaks the cached prefix. Editing CLAUDE.md mid-session keeps the cache but the edit only loads after `/clear` or `/compact`.

Effort
- Set effort explicitly by task type (Opus 5.5 defaults to medium): low for routine sub-agents and chat, medium for most work, high or xhigh only where a measured gain shows. If work looks shallow, raise effort before adding instructions.
- Delete legacy scaffolding: "think step by step", "double check", forced scratchpads, contradictory rules. Re-audit at every model change.

Sessions
- One task per context. Clear between tasks after a pointer handoff. Plan around the model's real window (1M on current models) and say the real time and token limits in briefs; don't hand off on a token count that is far below it.
- Script-first: if a step repeats, write a tested script and call it. Models orchestrate; scripts do the rote work.
- Quiet tools: tests and builds print a short pass/fail summary; full logs go to a file.

Never trade a skipped source, test or verification for tokens. Cut waste, not rigour.
