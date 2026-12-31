# Lessons

Each one names the check that now stops it.

- **2026-12-21: an agent spent real money while told not to.** A reviewer ran `ideasim run ... --backend record:<file>`,
  reading "record" as a replay. 110 calls went to the owner's Claude subscription ($0.1174 at list price, and about
  $0.005 more for calls still out when it was stopped). Only the public fixture idea and the demo panel were sent. Now
  `claude-cli`, the default, and `record:<file>` refuse to start without `--spend-ok` (`tests/test_spend_lock.py`).
- **2026-12-21: "29 of 29 proven" counted tests that failed for the wrong reason.** The audit broke a line and took any
  red test as proof. Each row now names the words the failure must show (`scripts/north_star_audit.py`,
  `red_for_the_reason`).
- **2026-12-22: a recipe was about to go to the owner that no command could run.** `backtest evaluate` has no "first
  five items" option, and it asks the leak probe again unless the recording starts from the probe's own. Rehearse the
  exact commands first, on a copy of the real set with a stand-in for the `claude` program
  (`notes/evidence/2026-12-22-real-run-dress-rehearsal.txt`).
- **2026-12-22: three rounds of word rules made a check looser and longer, not better.** A reviewer showed the judge
  blocking true sentences; each looser rule passed its own tests and a fresh reader then found false ones it let
  through. The strict rule had blocked none of the real summaries. Before loosening a check, count what it costs on
  real output, and make a wrong block cheap first (here: one rewrite). `tests/test_judge_true_summaries.py` now holds
  every false sentence the looser rules let through.
- **2026-12-22: three rejected demos, no proper research, and the idea never shown first.** The owner liked the first film. The next three tries
  (a new film, a 3D town, a clickable web page) were each a concept made up here, and each rejection was answered with
  another new concept instead of stopping. Research on real launches was a look at a few home pages. Owner's words: "I
  don't know why you keep making random things" and "Why did you not use research swarms". The rule is now in `CLAUDE.md`
  ("Never again: building before researching") and in the coordinator agent. No automatic check stops this yet; a hook
  would, and that needs the owner's yes.
- **2026-12-29: 73 full answers were thrown away as "unusable".** The prompt numbers the questions and asks for their
  ids; some replies used the numbers. The report counted them but nobody looked at one until a paid run failed 8 of 56
  items. Now read by shape (`gateway.persona_answers`, `tests/test_numbered_replies.py`). When a run reports unusable
  replies, read some before reading the scores.
