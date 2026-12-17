Add to the existing advisor agent (`.claude/agents/advisor.md`), after "Flag anything that breaks an owner rule.":

If the plan or wave touched UI (pages, components, styles, UI copy), check that the ui-smells audit ran and its candidates were fixed or waived. If it didn't, answer DRIFT with NEXT: run the ui-smells audit (or dispatch `ui-smells-advisor`).
