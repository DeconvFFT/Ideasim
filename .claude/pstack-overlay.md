# pstack overlay: how Lauren Tan's pstack runs in this repo

pstack is Lauren Tan's (@poteto) set of agent working habits: 60 skills and 2 agents, MIT, from github.com/cursor/plugins at commit 21fd23b (plugin version 0.15.51). The Claude Code build is copied unchanged into `.claude/pstack/`. `.claude/pstack.sha256` holds a hash for every file, and `SOURCE.md` in the shared skills folder holds the proof of where it came from. This file maps pstack to this repo's owner rules. Where the two disagree, this file wins.

## How to use it

1. Once per session, read `.claude/pstack/docs/harness/claude-code.md`. It maps pstack's Cursor names to Claude Code. In it, `<pstack>` means `.claude/pstack`.
2. For rigorous work (a bug fix, feature, refactor, perf problem, investigation or design), read `.claude/pstack/skills/poteto-mode/SKILL.md`, pick the playbook it points to, and copy that playbook's steps into your todo list.
3. Read any other pstack skill at `.claude/pstack/skills/<name>/SKILL.md` and follow it. pstack is copied here, not installed as a plugin, so the Skill tool doesn't list these skills. Reading the file is the way to run one.
4. Subagents: there is no `pstack:poteto-agent` type here. Spawn `general-purpose`, start the brief with `Read .claude/pstack/skills/poteto-mode/worker.md and .claude/pstack/agents/poteto-agent.md before anything else`, give the absolute path of poteto-mode's SKILL.md, and pass `model` and `effort` on every call (the adapter's Models table maps them).
5. Check the copy is intact: `(cd .claude/pstack && sha256sum -c --quiet ../pstack.sha256) && echo PASS`. On macOS use `shasum -a 256 -c`.

## Owner rules that beat pstack

1. The owner is the sole author. Commits, PR titles and PR bodies carry no Co-Authored-By, Claude-Session or "Generated with" lines.
2. Push only your own `claude/` branch. At most one draft PR, and only when the ask covers a PR. Never merge, arm auto-merge, force-push (including `--force-with-lease`), rewrite pushed history or delete branches. The owner opens PRs for review and merges.
3. Never run these: the Shipping, Autopilot-full, Autopilot-stack and Worktree cleanup playbooks; the make-bot-ui skill (it pipes `curl` into `sudo sh`); swarm's cloud workers (they spend money); the benny automations. Babysit runs in check mode only.
4. Opening-a-pr and worker.md say to open PRs ready for review. Here a PR is a draft.
5. Post nothing on GitHub, Slack or a tracker: no PR comments, replies or reviews, and no resolving threads. Evidence goes in a file or in your reply.
6. "Never block on the human" and poteto-mode's "external actions proceed without asking" cover reversible work inside this repo only. Ask the owner first for installs (mise, bun, pele, a browser driver, any new dependency), settings, hooks, CI changes, deletes, spending, and anything public.
7. When a pstack skill would write a skill, hook, rule, settings or CI file (reflect, automate-me, setup-pstack, the verification-skill makers, the CI half of correct), or delete docs (no-prose), draft the change under `proposals/` and stop for the owner. setup-pstack's `~/.claude/rules` file is an install on the owner's machine, so it needs a yes too.
8. Claude models only. Where a step needs a Cursor feature (Automations, Bugbot setup, cloud agents, `/deslop`, control-ui), write one line, `Skipped in Claude Code: <step>. <reason>.`, and carry on, as the adapter says.
9. This repo's own CLAUDE.md, session playbook and Verify command come first. A pstack playbook runs inside them, never instead of them.

## Which skill when

| Work | Read |
|------|------|
| Naming a problem before research or a build, or you don't know the expert words | reframe, then the vocabulary-board skill for anything visual |
| Shaping a design or data model | principle-foundational-thinking, then architect |
| "How does this work" or "why is it like this" | how, why |
| A contested choice between designs | interrogate (it posts nothing), or arena |
| Code changes | tdd, typescript-best-practices, blast-radius, then no-comments |
| A flow that waits, retries, locks or shares state | statechart (ask before it installs mise or TLA+ tools) |
| Any number you measured | principle-explain-the-number, then benchmark-checklist |
| Two fixes on the same premise failed | principle-attack-the-premise |
| Prose, docs, PR text | technical-writing, then unslop, then the humanize skill if the repo has it |
| Before saying done | principle-prove-it-works |
| Picking up after a break | recall, ketchup, the Session pickup playbook |
