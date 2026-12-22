# Which skill to use, and how to run it

The routing table for every skill in this repo. Read it before you start a task, and again whenever you are stuck or unsure what to do next. `CLAUDE.md` and the owner rules in it beat every skill below.

## How to run a skill

| Kind | How |
|------|-----|
| Model-invoked (marked **M**) | Call the Skill tool with its name, or just do the work; Claude also loads it when the description fits. |
| User-invoked (marked **U**) | The owner can type `/name`. You can't call it through the Skill tool (it refuses skills with `disable-model-invocation: true`). Read `.claude/skills/<name>/SKILL.md` and follow it step by step instead. |
| pstack (marked **P**, Lauren Tan) | Read `.claude/pstack-overlay.md` once per session (its owner rules win), then read `.claude/pstack/skills/<name>/SKILL.md` and follow it. If `.claude/pstack/` isn't there yet, skip pstack and use the Matt skill on the same row. |
| Repo skills (marked **R**) | This repo's own skills in `.claude/skills/` (list at the end). For their topic they come first. |

Before you rely on what a skill does, read its SKILL.md. The one-line summaries here are for picking, not for doing.

## Start here: the main flow (idea to merged change)

1. Vague or new idea: **grill-with-docs** (U). It interviews and writes the glossary and decision records as it goes (where `docs/agents/domain.md` says).
2. A question that needs running code to answer (state model, logic, a UI): **prototype** (M).
3. More than one session of work: **to-spec** (U), then **to-tickets** (U). Tickets go to the tracker in `docs/agents/issue-tracker.md`.
4. Build: **implement** (U) per ticket, or **implement-spec** (U) for the whole spec with parallel subagents. Both drive **tdd** (M) and finish with **code-review** (M).
5. PR body: **pr** (M), filled into the repo's PR template.
6. After a session that went sideways: **retro** (U).

`ask-matt` (U) is Matt's own map of this flow. Read it when the table below doesn't settle a choice. For a task with more than one step, the **coordinator** agent (`.claude/agents/coordinator.md`) runs this whole loop for you.

## Routing table

| Situation | Skill | Kind |
|-----------|-------|------|
| Starting any build, fix, research or eval | the repo playbook first (`session-playbook` if present), then **ambition-verify** | R |
| The ask is vague, or it missed twice | **reframe** (P), then **grilling** (M) | P, M |
| Sharpen a plan or design with the owner | **grill-with-docs** (U) in a repo, **grill-me** (U) with no repo | U |
| Codebase or domain words are fuzzy or overloaded, or you need a decision record | **domain-modeling** (M), saved where `docs/agents/domain.md` says | M |
| You don't know what a visual, motion, sound or UI detail is called, or the feedback is vague ("make it feel better") | **vocabulary-board** (R, if installed): a visual glossary saved to `docs/vocabulary/` | R |
| Designing a module's interface or where a seam goes | **codebase-design** (M); data shape across a boundary: **architect** (P) | M, P |
| Survey the codebase for deepening opportunities | **improve-codebase-architecture** (U) | U |
| Something is broken, flaky, throwing or slow | **diagnosing-bugs** (M); for perf numbers also **benchmark-checklist** (P) | M, P |
| Build a behaviour test-first | **tdd** (M) | M |
| Review a branch or PR against its spec and the repo standards | **code-review** (M) | M |
| Facts, docs or API details you don't have | **research** (M): primary sources, cited file in the repo | M |
| "How does this work" / "why is it like this" | **how** / **why** (P) | P |
| A contested design choice with real options | **prototype** (M) for each option, or **interrogate** / **arena** (P) | M, P |
| Waits, retries, locks or state shared by several actors | **statechart** (P, or the repo skill of that name) | P, R |
| A big, foggy effort too large for one session | **wayfinder** (U) | U |
| Work that fits no playbook, or runs while the owner is away | **figure-it-out** (P), inside **poteto-mode** (P) | P |
| Two fixes on the same premise both failed | **principle-attack-the-premise** (P) | P |
| Before saying done | **self-check** (R) for the size of the check. Code: Verify command in `CLAUDE.md`, then **principle-prove-it-works** (P). Pages, charts, documents and messages: its fresh reviewer | R, P |
| You changed UI (a page, component, stylesheet, Streamlit or HTML view, or UI copy), you're about to say UI work is done, or you're reviewing a UI PR | **ui-smells** (R): scan, fresh-eyes audit against the smell guide, fix by deleting. Its hook already flags smells in each UI file you edit | R |
| Incoming issues or bug reports to sort | **triage** (U) | U |
| A step only a human can take (credentials, dashboards, secrets) | **wizard** (M) | M |
| A decision that needs someone else's input | **to-questionnaire** (U) | U |
| Hand work to a new session or directory | **handoff** (U) | U |
| Your last message didn't land with the owner | **wait-what** (U) | U |
| The owner wants to learn a topic | a repo tutor skill if there is one (such as `socratic-tutor`), else **teach** (U) | R, U |
| Writing or editing a skill, `CLAUDE.md` or agent docs | **writing-for-agents** (M) | M |
| Prose people will read (PR text, README, reports) | **humanize** (if installed; otherwise skip to unslop), then **unslop** (P) | R, P |
| Catch the owner up after a break / pick up old work | **ketchup**, **recall** (P) | P |

## Matt's skills and pstack together

pstack's `poteto-mode` is the working style for rigorous work: its principles, subagent habits and proof rules apply the whole way through. Matt's skills are the tools for the steps inside it. Where both cover a step, use this split so two sessions make the same call:

- Shaping the work (interview, spec, tickets, the map of a big effort): Matt's grill-with-docs, to-spec, to-tickets, wayfinder.
- Test-first code: Matt's `tdd` (Skill tool). pstack's `tdd` only if Matt's isn't installed.
- Review and PR text: pstack's no-comments first, then Matt's code-review and pr.
- Settling a fork by running code: Matt's prototype (pstack's prototype playbook says the same thing).
- Investigation, perf, hill climbing, forensics, data shape, contested design, unattended runs: pstack (its playbooks, architect, interrogate, arena, figure-it-out).
- Teaching: `/teach` (Matt) runs a multi-session course on a topic; pstack's `teach` explains one change or subsystem.
- The pstack overlay's owner rules win over both.

## Two words that look alike

**domain-modeling vs vocabulary-board.** domain-modeling is for the words of the code and the business: entities, states, rules. They live in the glossary and decision records that `docs/agents/domain.md` names. vocabulary-board is for how things look, move or sound: easing, kerning, a drop shadow, a reverb tail. It makes an image grid plus a glossary in `docs/vocabulary/`. Code or business term: domain-modeling. Visual, motion or audio term: vocabulary-board.

## Skills that need the owner live

grill-me, grill-with-docs, grilling, teach, to-questionnaire and wait-what are interviews. When the owner is present, run them as written. When you are working on your own:

- Answer each question yourself from facts (code, docs, git history, notes). Facts are your job; never ask the owner for one.
- For each real decision, pick the recommended answer, write it and the reason down (decision log or the ticket), and carry on.
- Bring only the decisions that are the owner's to make (product direction, priorities, taste, and anything `CLAUDE.md` lists as ask-first) in one batched question with your recommended answer.

`setup-matt-pocock-skills` has already been run with defaults (local markdown tracker, default triage labels, single-context glossary). Rerun it only if the owner wants a different tracker, such as GitHub Issues.

## When you are stuck or unclear

Do these in order. Don't skip a step.

1. Re-read the ask in the owner's words, `docs/agents/north-star.md`, and the last 15 commits.
2. Search: the repo (`rg`), the glossary and decision records, the skill's own SKILL.md and its reference files, then official docs online.
3. Run the skill for that kind of stuck from the table (broken: diagnosing-bugs; vague: reframe or grilling; design question: prototype; missing facts: research; wrong words: domain-modeling or vocabulary-board; too big: wayfinder).
4. If two fixes on one premise failed, test the premise before a third fix.
5. Try the next approach. Reversible work goes ahead without asking; build a quick prototype instead of asking which option is better.
6. When the repo's stop rule fires (3 failed rounds on the same problem), stop. Write down what failed and the evidence, and bring the owner one batched question with your recommended answer.

Ask the owner only for decisions only they can make and for the actions `CLAUDE.md` lists as ask-first.

## Repo skills

- `self-check` (M): Check your own work before you hand it over, sized to what it is. `ambition-verify` and the Verify command still set the minimum for code.
- `ambition-verify` (M): How to aim high and prove it in this repo.
- `session-playbook` (M): Saumya's operating playbook for every Claude session.
- `vocabulary-board` (M): Create a standalone interactive image grid that teaches the vocabulary of a specific task, plus a glossary file agents can reuse.
- `ui-smells` (M): Audit UI for AI-generated design tells (eyebrows, fake Live badges, purple gradients, glow blobs, emoji icons, hype copy) with a scanner, a hook and a fresh-context review. The `ui-smells-advisor` agent runs it on a schedule.

Repo skills marked U are read by path (`.claude/skills/<name>/SKILL.md`), like Matt's user-invoked ones.
