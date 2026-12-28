# Enforcers

| Rule | Enforcer | Proof it fails | Date |
|---|---|---|---|
| Nobody marks their own work: formal check first, then blind writer, test maker and scorers | `.claude/skills/session-playbook/hooks/blind-work.py`, run by the PreToolUse hook on sending and publishing | `tests/test_blind_work.py` (12 shortcuts caught); the rejected script of 2026-12-28 fails; a live send was blocked (`notes/evidence/2026-12-28-blind-work-gate.txt`) | 2026-12-28 |
