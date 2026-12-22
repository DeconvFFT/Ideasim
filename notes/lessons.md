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
