# Sources (read 2026-12-07)

Full notes with quotes: `../research/people/*.md`, `../research/talks/*.md`, `../research/talks-inventory.md`.
Quotes came through summarising fetches: near-verbatim, not checked character by character.

## Addy Osmani
- Loops: https://addyosmani.com/blog/practical-loop-engineering/ , https://addyosmani.com/blog/loop-engineering/ , https://addyosmani.com/blog/self-improving-agents/
- Specs and long runs: https://addyosmani.com/blog/good-spec/ , https://addyosmani.com/blog/long-running-agents/ , https://addyosmani.com/blog/brownfield-agentic-engineering/
- Orchestration: https://addyosmani.com/blog/code-agent-orchestra/ , https://addyosmani.com/blog/orchestration-tax/
- Review and quality: https://addyosmani.com/blog/agentic-code-review/ , https://addyosmani.com/blog/agentic-code-quality/ , https://addyosmani.com/blog/code-review-in-the-age-of-ai/
- Agent files and skills: https://addyosmani.com/blog/audit-your-agent-files/ , https://addyosmani.com/blog/agent-skills/
- Talks: https://ai.engineer/talks/n97BCfyFIvw-engineer-future-is-person-who-is-able ("explain it or don't ship it"), How Anthropic Merges 30,000 Code Changes a Day https://www.youtube.com/watch?v=AnsXWH2_EBU

## Lauren Tan (poteto), pstack
- https://github.com/cursor/plugins/blob/main/pstack/README.md
- Hill climb playbook: https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/hillclimb.md
- Formal verification: https://github.com/cursor/plugins/blob/main/pstack/skills/create-formal-verification-skill/SKILL.md
- Swarm: https://github.com/cursor/plugins/blob/main/pstack/skills/swarm/SKILL.md
- Context window: https://github.com/cursor/plugins/blob/main/pstack/skills/principle-guard-the-context-window/SKILL.md
- Talk, All Code Is Slop (Except Mine), AIE CODE 2026: https://ai.engineer/api/code/reading-download/transcripts/lauren-tan.md

## Matt Pocock
- Skills repo: https://github.com/mattpocock/skills (grilling, to-tickets, tdd, implement, implement-spec, code-review, handoff, retro, writing-for-agents)
- Ralph loops: https://www.aihero.dev/getting-started-with-ralph , https://www.aihero.dev/tips-for-ai-coding-with-ralph-wiggum ; smart zone: https://www.aihero.dev/ai-coding-dictionary/smart-zone
- Talks: Full Walkthrough https://www.youtube.com/watch?v=-QFHIoCo-Ko ; Software Fundamentals https://www.youtube.com/watch?v=v4F1gFy-hqg ; Building Great Agent Skills https://www.youtube.com/watch?v=UNzCG3lw6O0 ; Fixing the PR Bottleneck https://www.youtube.com/watch?v=LlgiOCmFG_w

## Lance Martin
- Eval design and hill climbing: https://claude.dev/blog/automating-eval-design-and-hillclimbing/
- Context engineering: https://rlancemartin.github.io/2025/06/23/context_engineering , https://rlancemartin.github.io/2025/10/15/manus/ , https://rlancemartin.github.io/2026/01/09/agent_design/
- Bitter lesson: https://rlancemartin.github.io/2025/07/30/bitter_lesson ; Claude diary: https://rlancemartin.github.io/2025/12/01/claude_diary/
- Open deep research: https://www.langchain.com/blog/open-deep-research
- Talks: Claude for long-horizon tasks https://ai.engineer/talks/claude-for-long-horizon-tasks ; Your Old Prompts Are Making Claude Worse https://www.youtube.com/watch?v=ys6YQ2yfBpM ; 1,000 agents formalised Fermat (Lean) https://www.youtube.com/watch?v=wrfbI5eyLAI ; Controllable Agents 2024 https://www.youtube.com/watch?v=ib-wTAvCZqg ; Latent Space, Context Engineering https://www.youtube.com/watch?v=_IlTcWciEC4

## Saumya's own systems (merged in)
- easerdr (branch claude/research-inbox-app): orchestrator + implementer/senior-implementer/reviewer/advisor/strict-judge/research-reader/quote-checker, recall/quiet-tests/append-only/red-test-lock hooks, script-first, dream, eval-skill, council-run, retro, ambition skills.
- aiengineerhq: pstack overlay R1-R12, research protocol (Haiku fan-out, critics, debate, Opus advisor, budget rule with the 200-agent cap, canary first, model pinned on every agent), verify.py, quote-check.py, token-meter.py. The playbook's model defaults, canary and agent caps come from here, not from the four authors.
- job-search: scripts do the repeat work; a model run reads profile-notes.md, not old threads.
