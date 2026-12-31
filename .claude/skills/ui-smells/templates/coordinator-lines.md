Add to step 4 (Prove) of the loop:

   If the change touched UI (pages, components, styles, Streamlit or HTML views, UI copy), run the ui-smells audit first: read `.claude/skills/ui-smells/SKILL.md` and do steps 1 to 5 on `--changed origin/HEAD`. Fix or waive every candidate before the Verify command. The PostToolUse hook already reports smells per file as you edit; don't ignore its messages.

Add a section before "Getting better":

## Periodic UI audit

Run this weekly (Monday morning, Central time) when the owner's scheduled task asks for it, and also when a wave of UI work lands. Dispatch the `ui-smells-advisor` agent (`.claude/agents/ui-smells-advisor.md`) with the repo root; it compares against the first audit in `docs/agents/ui-smells-audit.md`. It reads and reports; it never edits. Pass its VERDICT and top fixes to the owner as proposals. Fixes that change what people see are the owner's call.
