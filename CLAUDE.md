## Strict yes and no list
The owner's hard rules. `.claude/strict-rules.toml` holds them and a hook checks every action against it, so they are not left to the model's judgement. If one stops you, do what it says. Don't look for a way round it.

**No:**
- Never make a new skill when the owner asked for a rule.
- Never start an agent without naming Sonnet or Haiku for it.
- Never let the session that runs the job write the script, the tests or the scores. Separate agents do.
- Never make a video or a demo page before the owner has picked the idea. picked.txt must hold their exact message.
- Never speed up or slow down a recorded voice by machine. Record it again.
- Never skip a test to get a pass.
- Never fetch from Hacker News, Kickstarter, Kicktraq, Indiegogo, Gamefound, X or Instagram.
- Never read research/readers/mirofish-oasis.md. MiroFish is AGPL and this is a clean-room build.
- Never push to a branch that is not on the allow list.
- Never hand the work to the owner: no asking them to upload, find, record or supply anything. Find it, or say what was tried and try another way.
- Never write a word of a film script before its plan has passed the formal check. The plan is proved first, then the words.
- Never report a result on a script, film or demo without the evidence in the same reply: the formal check, the evals with their results, and what breaks without each part.
- Never end a turn in which the owner asked for a rule until it is written in the rules and its exact line is in the reply.

**Ask the owner first, on a card:**
- Spending on the owner's subscription needs their yes on a card, every time.
- Taking a line out of this list, or editing the hooks that enforce it, needs the owner's yes on a card.

**Yes, and nothing outside it:** agents on Sonnet or Haiku; pushes to `claude/*` branches; the skills already in the list; creative files that come with a passing `blind-receipt.json`.

When the owner flags a behaviour, add it to that file as a new `[[rule]]` in the same turn, with an example it must stop, and put its line here.
<!-- agent-skills:begin (Matt Pocock's skills, MIT, mattpocock/skills at 0cf239c, plus a coordinator agent) -->
## Agent skills
- Pick skills from `docs/agents/skills.md` (Matt Pocock's, pstack, this repo's). For skills the Skill tool won't run, read `.claude/skills/<name>/SKILL.md` and follow it. Stuck or unclear: follow its "When you are stuck or unclear" steps before asking.
- For any task with more than one step, or a vague ask, delegate to the `coordinator` agent (or follow `.claude/agents/coordinator.md` yourself). It keeps work on track to `docs/agents/north-star.md`.
- Issue tracker: local markdown in `.scratch/`. See `docs/agents/issue-tracker.md`.
- Triage labels: the five defaults. See `docs/agents/triage-labels.md`.
- Domain docs: single-context, `GLOSSARY.md` and `docs/adr/`. See `docs/agents/domain.md`.
- Before you hand over any work, follow `.claude/skills/self-check/SKILL.md`: one look for a small fix, the Verify command for code, a fresh reviewer for anything people will see.
- Check the install: `bash docs/agents/check-skills.sh` ends with PASS.
<!-- agent-skills:end -->

<!-- session-playbook:begin (managed by session-setup; edit the skill, not this block) -->
## Never again: building before researching
On December 22, 2026 the owner rejected three demos in a row: a new film, a 3D town and a web page. None started from proper research on what real firms do, and the owner was never shown the idea before it was built. The owner marked this as negative behaviour. For anything creative, visual, product or vague (a demo, video, page, name, feature idea), in this order:
1. **Research first, with a swarm.** Send parallel research agents to find what real firms do for this exact thing and what ideas exist. Open the real examples (watch the video, use the product). If they can't be opened, say so and fix that first.
2. **Bring 2 or 3 ideas before building.** Say each in a line or two, name the real example it comes from, and recommend one. Build nothing until the owner picks. This beats "prototype instead of asking" and "never block on the owner".
3. **Build only what was picked.** Don't change the kind of thing (video, page, game) without asking.
4. **One "this isn't it" means stop.** Write back what the owner wanted next to what you built, then go back to step 1. Never answer a rejection with another new concept.
## Never again: marking my own work
On December 28, 2026 the owner rejected a film script: "too robotic with no coherence at all". The same session had written the script, written the tests, written the judges' instructions, changed a line after seeing the scores, and then reported the scores as proof. No formal check was used. The owner marked this as behaviour that must not repeat. For any script, film, page, demo, copy or eval, in this order:
1. **Shift left with a formal check.** Before anyone writes it, model it with pstack's `statechart` skill (`.claude/pstack/skills/statechart/SKILL.md`): what the viewer knows at each step, and the rules that must hold. Show each rule failing on a broken copy, then passing.
2. **Four separate blind agents.** One writes the tests and never sees the work. One writes the work and never sees the tests or the scores. Others score it, and are never told who made it, which version it is or what result is hoped for. The orchestrating session writes none of the three. It passes files along.
3. **Models.** Use Sonnet workers for writing and judging, Haiku workers for simple viewer and checking jobs. Name the model on every agent.
4. **Tests are frozen before the first draft is scored.** A writer hears only "not good enough" and a plain reason from a separate editor agent, never a test or a score. Final scores come from tests and scorers not used before.
5. **Scores are not proof that it sounds human.** Check the tests against the owner's past verdicts first. If they would have passed work the owner rejected, the tests are wrong: fix those first, and say so.
   Give every blind writer and judge the owner's taste first: the pieces they approved and rejected, with their own words about each, and research on what really looks and sounds good. A judge counts only after it calls held-out past verdicts the way the owner did.
6. **Say who made what.** Every hand-over names who wrote it, who wrote the tests, who scored it, and what was not checked.
A hook (`.claude/skills/session-playbook/hooks/blind-work.py`) reads the agents' transcripts and refuses to send creative files that break this rule. It is also owner rule 8 in the session playbook, which loads at every session start.
## How to work here
- Every answer to the owner uses the `caveman` and `i-have-adhd` skills, in every session, until the owner says stop. Read both before the first reply. If `~/.claude/skills/` lacks them, copy the one `SKILL.md` each from `JuliusBrussee/caveman` and `ayghri/i-have-adhd` on GitHub. Owner, December 31, 2026: "Always run caveman and ihaveadhd skills when answering me keep them handy".
- Owner: Saumya. A SessionStart hook injects the `session-playbook` core. Load the full skill before planning any build, research, hill climb, eval or formal work.
- Owner is sole author. Ask first (one batched question): PR, push or merge to main, installs, settings or CI, deletes, spend, anything public. The Bash guard enforces the parts a check can decide.
- Before work: restate the goal and problem in your own words plus a done-predicate that ends "proved empirically". Prototype instead of asking on reversible choices.
- Checks before prose: each correction becomes the highest check that would have caught it (architecture, types, lint, test). Run `ladder_audit.py` (in the skill) for the next gate.
- Done = the verify command passes and an artifact from the real user path is saved. The `verify-<app>` skill and its feature map say how to drive the app.
- Multi-stage pipelines are ICM workspaces (`icm_scaffold.py`). Live state: `notes/progress.md`, `notes/lessons.md`.
<!-- session-playbook:end -->

<!-- ambition-verify:begin (from Addy Osmani's and Felix Rieseberg's posts, Dec 2026; the full method is the ambition-verify skill) -->
## Ambition and proof
- Verify: `uv run --extra dev pytest -q`. Run it before you call anything done.
- Session-start check: `bash .claude/skills/ambition-verify/check.sh` (add `--run` to run Verify and save evidence, `--diff <base>` to list checks this branch edits).
- Set the bar before you build: the 10x version of the ask, the metric that shows it, a kill date, and what must not change. For a big ask, divide the estimate by 30 and sort what's in the way into real constraints, inherited habits and missing checks. Load the `ambition-verify` skill for the full method.
- Before acting, ask what a top expert would do and what the rawest source is, then do that.
- Proof is a command that ran, not a confident reply. A change never edits the test or check that judges it; if one must change, name it in the PR and land it on its own.
- After 3 failed rounds on the same problem (fixes or reviews), stop and bring the owner the evidence.
- No skips, sleeps or retries to quiet a flaky test: fix the cause, or delete the test and say why.
- A miss becomes a check: when a bug gets through or the owner corrects the same thing twice, add the test, lint or script that would have caught it. A task the model can't do yet goes in `IMPOSSIBLE.md` with the prompt and the failing check, to rerun on the next model.
- PRs fill in `.github/pull_request_template.md` (Testing, Verified by, Risk, How to revert). After compaction, reread this file before you continue.
<!-- ambition-verify:end -->

<!-- vocabulary-board:begin (from Olaf Bobryk's olafBobryk/skills, MIT, Dec 2026; the full method is the vocabulary-board skill) -->
- When a request about how something looks, moves or sounds is vague, or the user doesn't know what a part is called, load the `vocabulary-board` skill (.claude/skills/vocabulary-board/SKILL.md). It turns the task into an offline visual board of named parts plus a request for each. Save boards and glossaries in `docs/vocabulary/`. Codebase and domain terms go in a root GLOSSARY.md instead (the `domain-modeling` skill, if present).
- Verify the install: `node .claude/skills/vocabulary-board/scripts/check-board.mjs .claude/skills/vocabulary-board/examples/form-controls-board.html` ends with PASS.
<!-- vocabulary-board:end -->
<!-- pstack:begin (Lauren Tan's pstack, MIT, cursor/plugins at 21fd23b, copied unchanged into .claude/pstack/) -->
- For rigorous work (bug fix, feature, refactor, perf, investigation, design), read `.claude/pstack-overlay.md`, then follow pstack's `poteto-mode` (`.claude/pstack/skills/poteto-mode/SKILL.md`). The overlay's owner rules win over any pstack line.
- Verify the install: `(cd .claude/pstack && sha256sum -c --quiet ../pstack.sha256) && echo PASS` prints PASS.
<!-- pstack:end -->
