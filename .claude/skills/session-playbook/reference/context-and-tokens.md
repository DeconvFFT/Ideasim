# Context and tokens

Write, select, compress, isolate.
- Write: plans, progress, lessons and large tool output go to files. Pass paths and short summaries.
- Select: load skills by phase (progressive disclosure). Search with grep/file reads before vector indexes. Keep the tool set small; push actions to scripts.
- Compress: summarise at tool-call boundaries into exhaustive bullet points of key facts. Keep raw history retrievable; compaction is lossy.
- Isolate: sub-agents for parallel reads and exploration; they return essentials only.

Cache
- Order: system -> tools -> CLAUDE.md/skills -> memory -> session state -> messages. Keep everything before session state byte-identical.
- Cache-hit rate is a metric. Don't edit CLAUDE.md mid-session unless needed.

Effort
- Strongest model at low effort first; raise effort only when an eval shows a gain.
- Delete legacy scaffolding: "think step by step", "double check", forced scratchpads, contradictory rules. Re-audit at every model change.

Sessions
- One task per context. Clear between tasks after a pointer handoff. Stay out of the "dumb zone" (roughly past 100-150K tokens).
- Script-first: if a step repeats, write a tested script and call it. Models orchestrate; scripts do the rote work.
- Quiet tools: tests and builds print a short pass/fail summary; full logs go to a file.

Never trade a skipped source, test or verification for tokens. Cut waste, not rigour.
