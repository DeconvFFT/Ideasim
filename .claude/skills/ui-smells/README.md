# ui-smells

Find and remove the tells of AI-generated UI: eyebrow labels, fake "Live" badges, default purple gradients and glow blobs, emoji icons, hype copy, leaked build details.

- `SKILL.md`: when to run it and the audit steps (start here)
- `reference/smells.md`: the 13 smells with fixes and "fine when" cases, plus the String Audit
- `scripts/scan.py`: the scanner (41 checks, Python standard library)
- `scripts/check.py`: the Verify command
- `hooks/settings-snippet.json`: PostToolUse hook that flags smells in each edited UI file
- `templates/`: skill guide row, coordinator lines, advisor line, and the `ui-smells-advisor` agent
- `upstream/`: Taylor Finley's original guide (public domain)
- `SOURCE.md` and `proof/`: provenance, reel frames, real-repo baselines

Quick start, from a repo root with the skill in `.claude/skills/ui-smells/`:

```bash
python3 .claude/skills/ui-smells/scripts/scan.py                       # whole repo
python3 .claude/skills/ui-smells/scripts/scan.py --changed origin/HEAD # just this branch
```
