---
name: self-check
description: Check your own work before you hand it over, sized to what it is. Load it when you start work that produces something (code, a page, a chart, research, a draft, a plan), and look at it again before you call that work done.
---

# Check your own work

The owner's instructions, recorded rules and safety rules win over this file. A check never sends, submits, pays, posts or merges anything.

**If the repo's `session-playbook` has a section called "Check your own work, sized to the job",** follow that section instead of this file.

**In a repo with `ambition-verify`,** its rules are the minimum for code: the Verify command on the final commit, and its one reviewer. There, use this file only for research, writing and looking at rendered work.

## 1. Before you start

- Write down what a good result is and how you'll score it: a failing test, a number to beat, a source to match, a list of things a reader must find. Leave the steps open. Don't loosen the score later to pass; if it was wrong, say so.
- Keep the original next to you (the ask, drawing, screenshot, job post, data) and check against that, not your memory of it.
- Pick the size of the check. If two rows fit, take the smaller one unless the work is risky.

| Work | Check |
|---|---|
| Small fix, a line of copy, a chat reply | One look at what changed, then stop |
| Normal code change | Run it for real once, plus the tests for what changed. The full suite once at the end |
| Finished work people will see: a page, chart, document, or a message sent in the owner's name | Section 2 |
| Risky or hard to reproduce: a migration, a flaky bug | As much as it needs |

## 2. Finished work people will see

A round is one review plus its fixes. One is normal, two is the limit.

1. Get a rough version working end to end.
2. Look at the real thing: render it, zoom in, click through it, open the file you'll attach. Fix whatever looks worst.
3. When you think you're done, call that the first draft. Give a fresh subagent the ask, the original and the result, but not your reasons. Tell it to critique like a picky expert and to show where each problem is and what it saw.
4. Settle each point by looking at the evidence. Fix what holds and drop what doesn't. A reviewer's objection is a claim to check, not an order.
5. Take one more full pass. In a second round, give the reviewer the list of what was found and fixed.
6. If you can't tell whether the new version is better, have a fresh subagent compare the two without knowing which is new. If the new one doesn't win, undo the changes of taste but keep every fix for a fault you confirmed.

Subagents usually can't start their own, so if a helper made the work, you run the review on it. If you are the reviewer, don't start another one. If you can't start a subagent at all, reread the work cold against the original and say nobody else reviewed it. No test can say whether motion or visual feel is right, so say a person needs to look.

## 3. Research, facts and numbers

- With more than one source, say what in them doesn't match up.
- Open the source for every number, name, date and quote. A search snippet isn't the source.
- Calculate any figure you derived. Don't estimate it.
- Say what you couldn't open or read in full.

## 4. When the request changes midway

Change only what was asked or marked. Check against the same list as before plus the new points, and keep the old version (or its commit) to compare.

## 5. When to stop

- Don't re-run a check that passed if nothing it covers has changed since.
- Do what was asked. List other work you noticed at the end and leave it alone.
- A check that crashed, timed out or couldn't run is not a pass. Fix it, or report it as not run and don't call that part done.
- Same problem after 3 tries: stop and bring what you tried.

## 6. Handing over

Say in a line or two what you checked and how, what is still weak, and what you couldn't check. Never say "verified" about something you didn't run or open.

Method: adapted from Addy Osmani's Dec 21, 2026 post on claude.dev about checking your own work.
