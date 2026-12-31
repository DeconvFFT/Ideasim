# Sources (read 2026-12-07, poteto re-read 2026-12-11)

Full notes with quotes live in the kit repo (session-setup), not in installed projects: `skill/session-playbook/research/people/`, `research/talks/`, `research/talks-inventory.md`, `research/poteto/`.
Quotes came through summarising fetches: near-verbatim, not checked character by character.

## Addy Osmani
- Loops: https://addyosmani.com/blog/practical-loop-engineering/ , https://addyosmani.com/blog/loop-engineering/ , https://addyosmani.com/blog/self-improving-agents/
- Specs and long runs: https://addyosmani.com/blog/good-spec/ , https://addyosmani.com/blog/long-running-agents/ , https://addyosmani.com/blog/brownfield-agentic-engineering/
- Orchestration: https://addyosmani.com/blog/code-agent-orchestra/ , https://addyosmani.com/blog/orchestration-tax/
- Review and quality: https://addyosmani.com/blog/agentic-code-review/ , https://addyosmani.com/blog/agentic-code-quality/ , https://addyosmani.com/blog/code-review-in-the-age-of-ai/
- Agent files and skills: https://addyosmani.com/blog/audit-your-agent-files/ , https://addyosmani.com/blog/agent-skills/
- Talks: https://ai.engineer/talks/n97BCfyFIvw-engineer-future-is-person-who-is-able ("explain it or don't ship it"), How Anthropic Merges 30,000 Code Changes a Day https://www.youtube.com/watch?v=AnsXWH2_EBU

## Lauren Tan (poteto), pstack (read 2026-12-11)
Full notes: `research/poteto/` in the kit repo (A trust and determinism, B verification and review, C bots and gardening, D prompting and intent, E talks and pstack).
Most posts were read through poteto.fyi, an unofficial compilation of poteto's X posts. X itself was closed to this environment (robots), so wording may differ from the originals, and the site's "key insight" lines are the compiler's, not poteto's. Reads were summarising fetches: near-verbatim, not checked character by character.
- Software factory: https://poteto.fyi/en/prompts/you-dont-need-a-software-factory-you-need-solid-software-engineering/ (X 2118613050462728659); "Stop using the term software factory" https://x.com/poteto/status/2130042446151045522 ; the 7-rung list https://x.com/poteto/status/2130046873268334977 (not opened); Dec 11 QR joke https://x.com/poteto/status/2131281895103385616 ; "Centralized software factories are planned economies" https://poteto.fyi/en/prompts/centralized-software-factories-are-planned-economies/
- Trust and determinism: https://poteto.fyi/en/prompts/the-inverse-pyramid-of-trusting-agents/ , https://poteto.fyi/en/prompts/your-codebase-is-memory/ , https://poteto.fyi/en/prompts/quick-fixes-considered-harmful/ , https://poteto.fyi/en/prompts/tibo-dog-encoding-constraints-into-file-paths-and-lint/ , https://poteto.fyi/en/prompts/yminskys-codebase-advice-for-agents/ , https://poteto.fyi/en/prompts/two-core-principles-attack-the-premise-test-behavior-not-implementation/
- Comments: https://poteto.fyi/en/prompts/ban-comments-and-weed-them-out-with-no-comments/
- Prose: https://poteto.fyi/en/prompts/start-with-nothing-and-let-rules-grow-out-of-failures/ , https://poteto.fyi/en/prompts/unstructured-text-in-your-codebase-is-a-liability/ , https://poteto.fyi/en/prompts/audit-all-unstructured-agent-facing-text-four-step-prompt/
- Verification and review: https://poteto.fyi/en/prompts/verification-is-the-entrypoint-into-the-agentic-loop/ , https://poteto.fyi/en/prompts/the-verification-skill-and-the-feature-map/ , https://poteto.fyi/en/prompts/cloud-agents-plus-a-verification-swarm/ , https://poteto.fyi/en/prompts/adversarial-reviews-mostly-waste-tokens-next-to-empirical-and-formal-ver/ , https://poteto.fyi/en/prompts/sprinkle-empirical-into-your-prompts/ , https://poteto.fyi/en/prompts/make-the-agent-name-the-principles-it-used/
- Formal: https://poteto.fyi/en/prompts/the-limits-of-formal-methods-and-how-to-layer-them/ , https://poteto.fyi/en/prompts/statechart-goes-stable/ , https://poteto.fyi/en/prompts/state-machine-modeling-plus-flow-chart-prompt/
- Intent: https://poteto.fyi/en/prompts/have-the-agent-restate-your-goal-in-its-own-words/ , https://poteto.fyi/en/prompts/prompts-should-feel-a-little-delusional/ , https://poteto.fyi/en/prompts/vocabulary-is-capability-you-can-only-ask-for-what-you-can-imagine/ , https://poteto.fyi/en/prompts/reframe-when-you-know-what-you-want-but-cant-say-it/ , https://poteto.fyi/en/prompts/dont-ask-whether-to-do-it-come-back-with-a-demo/ , https://poteto.fyi/en/prompts/distilling-an-implementation-into-a-prompt/
- Bots and gardening: https://poteto.fyi/en/prompts/a-guide-to-high-quality-bots-and-managing-a-bot-team/ , https://poteto.fyi/en/prompts/every-team-needs-a-gardener/ , https://poteto.fyi/en/prompts/samwise-the-gardener-bot-for-your-codebase/ , https://poteto.fyi/en/prompts/tibot-the-read-only-mention-monitor/ , https://poteto.fyi/en/prompts/why-volume-matters/
- Talk, All Code Is Slop (Except Mine), AIE CODE 2026: https://ai.engineer/api/code/reading-download/transcripts/lauren-tan.md
- pstack (MIT): https://github.com/cursor/plugins/blob/main/pstack/README.md ; skills read: correct, create-verification-skill, maintain-verification-skill, statechart, no-comments, recall, reframe. Hill climb playbook: https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/hillclimb.md (not read).

## btraut (X)
- Process audit prompt (X, 2026-12-10, read in the owner's Chrome 2026-12-11): https://x.com/btraut/status/2131111770874134908 -> `process-audit.md`, `agents/process-auditor.md`.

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

## ICM (Interpretable Context Methodology)
- Canonical text as used: DeconvFFT/aiengineerhq `_core/CONVENTIONS.md`, pin RinDig/Interpretable-Context-Methodology@02ba5d8 (MIT).
