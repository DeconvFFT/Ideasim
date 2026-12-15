# Corrections become checks

Source: poteto, "Start with nothing and let rules grow out of failures", "tibo.dog: encoding constraints into file paths and lint", "Your codebase is memory", "Quick fixes considered harmful", and pstack `correct` (MIT). URLs in `sources.md`.

Every time the owner or a check corrects an agent, ask which check would have stopped the mistake. A correction kept only as prose gets ignored, over-applied, or used to justify a shortcut.

## Procedure

1. Collect: the correction in hand, or scan recent commits, reverts, review comments, `notes/lessons.md` and workaround comments for repeats. A class counts once it shows up twice, but a single costly mistake is enough to act.
2. Name the class in one line: what went wrong, where, and the root cause. Not the symptom.
3. Pick the highest layer that can enforce it, in this order:
   1. Architecture: make the wrong thing impossible (deep module, one entry point, delete the legacy API, illegal state unrepresentable, constraint in the file path).
   2. Types.
   3. Lint or CI with a message that says why and what to do instead.
   4. A test of behaviour.
   5. Prose (CLAUDE.md line or skill), only if none of the above can decide it, and only after `prose-audit.md`.
4. Prove it: run the new check against the real past mistake (check out the old commit or replay the diff) and show it fails. A check that never failed proves nothing.
5. Wire it into the repo's single verify command so every agent hits it.
6. Clean old cases before relying on the check. Exceptions need a reason, an expiry and the owner's yes.
7. Record it in `notes/enforcers.md`: rule | enforcer (file or command) | proof it fails | date.

## Rules

- Root-cause fix by default. Never ask for or deliver a "quick fix" or "smallest diff" unless the owner says so: agents copy bandaids.
- Adding a linter, CI job or hook to a repo is an install or settings change: ask first (owner rule 2), batched.
- Delete the prose line once the check exists.
