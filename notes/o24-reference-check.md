# O24: build brief and pass marks (settled 2026-12-29, before any code or run)

Fault: with two offers the planner's intent question names both, but each person is shown one, and the reference
offers
(toaster and so on) get that same question. So offers are refused for being off-topic or for a missing rival.

## Behaviour
1. When a run has controls on, or its idea has two or more offers, the questions asked are a fixed set owned by the
   code.
   It replaces plan["questions"] right after plan validation, so every ask uses it: offers, references, probe,
degraded
   versions, re-runs, framings, rewordings. Offers and references are therefore scored on the same words, order and
length.
2. One offer with controls off (the backtest): nothing changes. Planner prompt, worker system and prompt, question
   ids,
   Request.key() and run_id stay byte-identical, so the paid recording replays.
3. The planner prompt and template are untouched on every path.
4. On the fixed path only: the run_id key gets a question-set marker, so an old and a new result can't share an id;
   and
   the report carries one plain caveat: each person saw one offer at a time and nobody chose between offers.
5. Unchanged: worker_prompt, the mock, the scorer and its head, controls.py rules and thresholds, the reference offers
   and
   their MANIFEST, scripts/model_check.py.

## The fixed set (ids q_intent, q_objection, q_current, in this order; kinds intent, objection, current)
q_intent text: If you came across this offer today, would you sign up for it or buy it? Say definitely, probably,
   maybe, probably not or definitely not, then give your main reason in your own words.
q_intent alt_text: Is this offer something you would actually get or pay for? Answer definitely, probably, maybe,
   probably not or definitely not, and say in your own words what decides it for you.
q_objection text: What, if anything, about this offer would stop you from taking it up? Answer in one or two
   sentences.
q_objection alt_text: If anything here puts you off, what is the main thing? Reply in a sentence or two.
q_current text: What do you do or use today for whatever this offer is meant to help with? If you have no need for
   that, say so. One or two sentences.
q_current alt_text: How do you handle the thing this offer is for at the moment, if you need it at all? Reply in a
   sentence or two.

## How the one real run is judged (fixed before it runs; reported however it falls; no second run)
Run: scripts/model_check.py, seed 0, controls on, cap $3, a new recording. Resuming the same recording after a crash
is
the same run. A stop at the cap is a fail. The plan and people will differ from the old run, so old and new counts are
described side by side, not as a controlled comparison.
A. Is the question repaired? Both must hold, counted by a script committed before the run:
   A1. Under 10% of all answers about the five bad offers match, case ignored: bookkeep|\bbooks\b
   A2. Under 2% of all answers match, case ignored: (other|second) (offer|option)|(two|both|either)
   (offers?|options?)|only one (offer|option)|\bneither\b|(n't|not) (been )?(shown|listed|included|presented|offered
   here)
B. Does the terrible-idea check pass, by its unchanged rule (each bad mean below the median of the good means)?
C. Is the whole report clean (status ok, all four controls, no flags)? Reported on its own; a flag here is not a
failure of B.
Also reported: all ten reference means, lowest good minus highest bad, good median minus bad median, each offer's
label
including any flip, how many bad-offer objections name a fault of the offer rather than having no need, and any reply
that says it is an AI.
A pass is expected: each bad offer calls itself expensive or complicated and the good ones praise themselves.

## What may be said
After A and B pass: "In one run, five deliberately bad offers each scored below the middle of five good-sounding ones,
all
asked the same neutral question."
Never: that it tells good startup ideas from bad ones, catches subtle bad ideas, predicts buyers, passes reliably, or
that
people chose between offers.

## Added before the run
- The A2 pattern misses curly apostrophes ("wasn’t shown"). The count is also taken with them turned into straight
   ones, and
  A2 passes only if both counts are under 2%.
- `scripts/reference_check.py` counts A1, A2, B and C. Old runs on the old question: A1 79.3% (seed 0) and 75.4% (seed
   2),
  A2 24.7% and 24.5%, both failing A; B passed in both. So B alone never showed that the check worked.
