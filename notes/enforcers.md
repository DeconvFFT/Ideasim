# Enforcers

| Rule | Enforcer | Proof it fails | Date |
|---|---|---|---|
| Nobody marks their own work: formal check first, then blind writer, test maker and scorers | `.claude/skills/session-playbook/hooks/blind-work.py`, run by the PreToolUse hook on sending and publishing | `tests/test_blind_work.py` (12 shortcuts caught); the rejected script of 2026-12-28 fails; a live send was blocked (`notes/evidence/2026-12-28-blind-work-gate.txt`) | 2026-12-28 |
| The owner's strict yes and no list (12 rules) | `.claude/strict-rules.toml`, checked by `.claude/skills/session-playbook/hooks/strict-rules.py` before every action and at the end of every turn; `permissions.deny` in `.claude/settings.json` | `tests/test_strict_rules.py` (every rule stops its bad examples and lets good ones through); six live break attempts refused (`notes/evidence/2026-12-28-strict-rules.txt`) | 2026-12-28 |
