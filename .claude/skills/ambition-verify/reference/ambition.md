# Setting the bar (detail for SKILL.md §1 and §2)

Tags in square brackets are the gap IDs in research/notes/GAP-LIST.md that each line applies. TRACE.md maps every ID to a line.

## The ladder

Walk it before you pick a target, and answer each rung's question instead of just naming the rung [G-006]:

| Rung | What you're really doing | What has to change | The question to ask |
|---|---|---|---|
| 2x | The same thing, faster | Your tools | What can I delegate? |
| 5x | Things differently, several streams in parallel | Your process | What am I waiting on? |
| 10x | Different things: the next ten features, not the next three | Your verification | What would we build if building cost a tenth? |
| 100x | Different questions: twenty experiments instead of one argument | Your decisions | What would we try if trying were nearly free? |

Before the ladder, climb one rung in altitude: what should happen next, and what is the goal beyond the goal? [G-010] Use that altitude when the work is after an outcome (meetings about it are the tell); keep task altitude for creative work [G-346].

Claim a rung only when its arrived-when test holds [G-002]:

| Rung | Prerequisites | You've arrived when |
|---|---|---|
| 2x | Well-defined tasks, local tests, diff review | You trust the agent's diffs on simple, well-defined tasks |
| 5x | CI on every agent branch, a preview per change, small PRs, parallel environments, review based on evidence | You run three to five things at once and almost nothing is reverted later |
| 10x | Evals, visual regression, performance budgets, contract tests, flags and staged rollouts, written quality criteria | Most merges need no line-by-line review and the revert rate holds |
| 100x | Flags, cohorts, trusted metrics, thresholds and kill dates set in advance, weekly decisions, routine kills | Experiments hit preset thresholds and nobody argues about the results |

Framing that helps:

- A 10x gain is often easier than 10%, because it forces a different approach. The task you give is the ceiling on what you learn about the agent, so set it as if the agent could do far more [G-249].
- Tell the model the hard target is reasonable: asked for 5 s, ask for 200 ms and say it can be solved [G-348]. Show it something comparable that has already been done (the four-minute-mile effect) [G-349].
- The model's own size estimate is an inherited constraint too. Divide it by 30 [G-007].
- A hard target raises risk-taking, so the kill line and the must-not-change list matter more, not less [G-023].
- For work that is new or complex for you or the agent, set a learning goal first (find and test about three approaches), then the performance goal [G-018]. Split the 10x target into checkpoints you can verify inside one session, each with its own metric [G-019].
- On a tight token budget, start with the one ambitious task on the current plan that would teach you most about what the agent can do [G-254].

## The bar, field by field

Write each field as a value, not an essay; keep to one worked example (SKILL.md) so it doesn't narrow what gets tried [G-380].

- **Why it matters**, one line next to the ask. A terse goal with no reason gets less commitment [G-020].
- **Success criteria** an agent could grade an attempt against [G-026]. Agree what good means before anything is built [G-250].
- **Metric**: measures the outcome, not output volume [G-058]. Add a **guard metric** for what must not change (for example, screenshot pixels while hill-climbing speed) [G-058].
- **Kill date**: dated before launch; the default outcome is kill [G-008]. Check it against how long the fastest known comparable effort took [G-024]. Schedule a one-off run on that date [G-168]. A kill is a finished result: report what was learned and what it saved [G-388].
- **Blast radius**: a flag, a cohort or an experimental label; frame the work as an experiment, not a commitment [G-008].
- **Must not change**: for a port or rewrite, name the API or behaviour that must stay the same as a contract, and check the port against it with the same tests or recorded inputs on old and new [G-343].
- **Load assumption** for a service or pipeline: size the design for 10 to 25 times today's load and write the number down [G-032].
- **Performance budget table** for user-facing work (first paint and the like), before building [G-059].
- **Maintenance cost**: cheap to build isn't cheap to keep. State the support, docs, edge cases and security exposure each 10x proposal adds [G-253].
- **Scope**: an explicit list. Problems you find outside it (and suites that already fail) go in the summary or their own session, not into this diff [G-038].
- **Effort**: medium for clear scope, high for bug fixes in existing code, higher for hard autonomous work; reset it when the model changes [G-035].

## The planning prompt (FIG 17, verbatim)

For a roadmap, backlog or big piece of work, run this on the plan before building [G-001]:

> Here's our roadmap for next quarter: [roadmap]. Here's our prioritized backlog: [backlog].
>
> Assume it's now 10x cheaper to build things, but we have the same review capacity, the same amount of user attention and the same decision-making process. Taking that seriously, how would you rewrite the roadmap? What could we try that isn't on it? Divide each estimate by 30. What would have to be true to hit that, sorted into real constraints, inherited constraints and verification gaps? Which decisions are we debating that we should test instead, and what's the cheapest test, with success criteria and kill dates? What would we need to ship safely at this pace? What should we stop doing? Don't water the answer down to fit our current pace.
>
> If you were a two-person startup starting today with the latest AI tools, going after our product's customers, where would you start, what would you deliberately not build, and what do our users put up with today that you'd get rid of? Which of those could we build ourselves in two weeks, and what would stop us?

For a single task, drop the roadmap and backlog lines and keep the rest.

Then act on each pile [G-005]:

| Pile | Sounds like | Do |
|---|---|---|
| Real constraints | "The migration takes 40 hours to run." | Start these today, in parallel, before anything is built |
| Inherited constraints | "QA needs a week." "The agent said it would take a week." | Question each one; many were sized for human speed |
| Verification gaps | "We wouldn't know if it worked." | Invest here first; this is the ceiling |

## Before building: the five walls

Check each one and write the fix into the plan [G-003]:

| Wall | Fix |
|---|---|
| Customer attention | Ship coherent releases, not a stream; use agents to polish and prune |
| Decision cadence | Move decisions to the work; agree cut-off criteria in advance and let experiments decide |
| The rest of the company | Draft the docs, support notes and enablement with the feature |
| Collisions | Explicit ownership and interfaces; run integration checks constantly |
| Taste | Spend the saved time on decisions only people can make |

## Sorting a backlog or batch

Sort on risk x how easy it is to verify, and apply each square's action [G-004]:

| | Easy to verify | Hard to verify |
|---|---|---|
| Low risk | Batch it: build with agents, gate with automated checks, ship behind flags | Ship small to a subset, watch, keep or roll back |
| High risk | Build with agents, then review the evidence yourself | Spend your human time here |

When building is faster than meeting, test instead of meeting, through a funnel with a cheaper test at each stage and thresholds set in advance: 10 built, 5 after dogfooding, 2 or 3 to a small cohort, 1 to an A/B test [G-252]. When options are cheap to build, build several side by side and choose by looking [G-016]. Fast evidence matters because it lets you decide keep or kill sooner; run the cheap, fast checks first [G-251].

## Go deeper (detail for SKILL.md §2)

- If the ask doesn't fit in one paragraph, have Claude interview the owner and write SPEC.md (the acceptance spec, before code), then review the result against it; propose a subject or user when it's unclear [G-013] [G-250].
- For a broad goal, explore first, then list causes or hypotheses ranked by impact with the metric each one moves [G-017].
- Name the bar, the evidence and the instruments; leave the steps to the agent. State priorities and the outcome wanted, not the framework [G-014]. A role is fine as framing for taste work when it comes with a concrete check (tension T8).
- Prefer code references (tests, mockups, a reference function) over prose or screenshots as the spec [G-036].
- Write specific tasks: name the file or function, paste the exact error, say what fixed means, failing test first [G-034].
- Range without sprawl: list the fields the work touches (rewrite its nouns as verbs) and run one adversarial expert pass from each. That adds critique, not scope (tension T13) [G-011].
- Before you build, answer the ask the way a generic prompt would. Anything that matches that answer isn't good enough yet [G-027].
- Depth bar: keep going until the best people in the field might learn something from the work [G-347].
- Give the model as much of the raw data as you can get, not only the fields the task seems to need [G-345].
- Mark every fact in the plan you haven't confirmed, and confirm it before relying on it [G-028].
- Before acting on a believed cause, reproduce it from the raw data [G-056].
- A rough order-of-magnitude estimate is fine before precise measurement when it unblocks a decision [G-025].
- For an analysis, compute the result two ways; when they disagree, find out why before choosing [G-370].
- When the ask is a question, check each claim in the answer by running code against real data, and change no files [G-363].
- For user-facing builds, use the brief's real content throughout and write real copy where the brief has none, never lorem ipsum [G-383].

## Plans and pilots

- For PR-sized or long work, agree the plan with the owner, commit it as docs/<task>-plan.md, and give the plan and exploration files to the builder and the reviewer. Risky delegated work needs a plan first [G-030]. Use Plan mode to write the bar and plan before a big change, then approve it into edits [G-031].
- For fan-out work, run a small throwaway pilot first (about 3 items), diff it against an expert result, and size the cost from it [G-033].
- Taste decisions go to a page with controls and a copy-as-prompt export, clickable prototype first, not to prose [G-043]. A throwaway config editor exports only the keys that changed plus a ready-to-paste prompt, and warns when a change breaks a dependency between keys [G-332].
- When the end state is measurable, run `/goal` with three parts (the metric, what must not change, a stop clause), phrased as something the transcript will show. Have Claude print the evidence, because the evaluator sees only the conversation. Read the evaluator's reason, treat "impossible" as a kill, keep one goal per session, and check in at 30 minutes or less [G-046]. Example from Addy's post: "/goal no rider can win the race by only holding the up arrow, and the autopilot still wins with all four. No edits to board handling or the test. Print the standings each round. Or stop after 25 turns."
- Interrupt policy: decide and report reversible choices; ask about irreversible ones (formats, merges), always with options and a recommendation [G-015].
- After the first version passes, ask for a 5 to 10x better second pass with before and after numbers and the checks unchanged [G-012].
- When a goal is met and verified, set the next rung, unless the revert rate says to hold (measurement.md) [G-022].

## Validation has three parts

Verify the work, decide whether it's worth shipping, and kill it when it isn't. The kill-date review records one of continue, kill or scale [G-248].
