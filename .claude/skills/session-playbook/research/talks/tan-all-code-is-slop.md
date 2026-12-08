# Lauren Tan (poteto) — "All Code Is Slop (Except Mine)"
AI Engineer CODE 2026, Nov 11 2026. Clip: https://www.youtube.com/watch?v=O_zcc6Xl12g
Primary transcript: https://ai.engineer/api/code/reading-download/transcripts/lauren-tan.md
Edited copy (caption fixes): https://shared.btbytes.com/2026/all-code-is-slop-except-mine.html

**Coverage:** Whole talk, 01:01:02–01:18:36 (primary timestamps; edited copy uses 0:00–16:55 relative). The fetch tool would not output the full transcript in one dump, so this uses its section-by-section outline of the whole talk plus targeted verbatim pulls (4 passes). Every quote is verbatim from the primary auto-caption, errors included. Caption doubts: "ploy crust" = pull requests; "TA plus" = TLA+; "agents.mmd" = AGENTS.md; "pros" = prose; "Grabbot/Grockbot/Grathbot/graphbot" = the product (edited copy: "Grok Bot"); "SpaceXsi" = employer name, uncertain.

## 1. Ambition / scale of agent work
- **Practice:** Aim for orders-of-magnitude output without lowering quality. That is the job, not an outlier feat. — "the job of a software engineer the meta of being a software engineer is figuring out how to maintain" [01:02:35] (continues: keep quality while greatly increasing productivity, per edited copy)
- **Practice:** Personal benchmark of thousands of PRs a month. — "I did something crazy last month and I shipped 3,000 ploy crust to production." [01:02:06]
- **Practice:** Budget real time to build the environment first. It took about 6 months. — "it took me six months to get to a point where I could ship thousands of pull requests" [01:03:06]
- **Practice:** Team-scale metrics to track: monthly PRs, release cadence and contributors. — "our team shipped a ridiculous 11,000 pull requests to production, which is a wild number." [01:15:00]; "we cut a new stable version about once a day." [01:15:12]; "in October we had about 227 people who contributed at least one pull request." [01:15:30]
- **Practice:** Plan for review volume going from single digits to hundreds. — "today that number is more like 300." [01:05:06] (the transcript does not say "per week")

## 2. Hill climbing / feedback loops / metrics
- **Practice:** Turn every correction into a deterministic check, not more prose. That is how the loop climbs. — "every time we correct our agents, it turns into one of these deterministic checks" [01:10:36]
- **Practice:** Fix the inner loop before automating it. — "if your inner coding loop produces slop, then automating that loop just produces more slop" [01:17:01]
- **Practice:** Order of fixes: lint rule to stop new cases, then clean up old ones, then strengthen verification. — "start with a lint rule to prevent new occurrences of anti-atterns" [01:16:45]; "clean up those uh old patterns as well" [01:16:49]; "make sure that your verification story is really strong." [01:16:53]
- **Practice:** Use revert rate as the guardrail quality metric while velocity rises. — "is steady at about half a percent." [01:15:49] (the revert rate)
- **Practice:** Track app performance as a second guardrail. — "has stayed not just stable but has improved on multiple dimensions" [01:16:02] (startup, typing, chat switching, per edited copy)
- **Practice:** Build an outer loop. Routines and connectors kick off cloud agents that fuzz each release, open fix PRs and auto-merge them. — "Grockbot will automatically spin up a new cursor project for us that will fuzz the entire application" [01:17:47]; "And then it's going to open fixed PRs for each of those bugs that it" [01:17:58]; "it's going to automerge it as uh crazy as that sounds." [01:18:03]

## 3. Research & planning method
- **Practice:** Spend environment effort by an inverse pyramid: deterministic layers first, then verification, then prose last. — "So this inverse pyramid is how I think about where to spend time on your agents environment." [01:03:27]; "The first two layers are deterministic." [01:03:34]
- **Practice:** Treat the codebase as the main input and tend it like a garden. — "because code is the biggest input for agents." [01:05:48]; "your codebase is kind of like a garden." [01:04:53]
- **Practice:** Give agents a shared vocabulary with a "feature map" of user-facing features. — "that's basically kind of like a site map" [01:11:48]; "of all of the features that are available in your application from the user's point of view." [01:11:48]
- (The talk gives no separate research-method advice beyond this.)

## 4. Verification of agent work
- **Practice:** Make verification artifacts the review object, not the diff. — "our code review process has now really shrunk into looking at verification artifacts instead." [01:11:16]; "things like videos, screenshots, diagrams, formal verification." [01:11:20]
- **Practice:** Runtime verification with the tools humans use, such as Chrome DevTools Protocol. — "use debugging tools that you know human developers use as well like the Chrome DevTools protocol." [01:11:34]
- **Practice:** Formal methods: TLA+ model checking of major cross-device flows. — "we now use TA plus to do some model checking of major user flows such as uh notifications across multiple devices" [01:12:19]
- **Practice:** Lean proofs on critical custom libraries (a virtualization library). — "we wrote our own custom virtualization library and we use lean there to check that we don't" [01:12:30]
- **Practice:** Property-based UI testing (Bombadil). — "we just started looking at is property based testing as well for UIs." [01:13:03]; "this library called Bombadil." [01:13:07]
- **Practice:** Expect most tokens to go to verification. That is the trust mechanism. — "And now 6 months later, she says that 70% of her daily tokens go into verification." [01:13:35]; "what was missing for her in being able to trust her agents was the verification process." [01:13:29]
- **Practice:** Use a statechart skill to visualise state machines for review next to videos and screenshots. — "which helps you visualize state machines from uh from the user's point of view." [01:14:31]
- **Practice:** Verification is now cheap, so test everything. — "entering a golden age of software testing and verification because agents let us test everything" [01:14:08]
- **Practice:** The goal is little left to review, with agents merging most of their own PRs. — "nothing left to review, and you can just let agents merge their most of their own pull requests." [01:10:57]

## 5. Context / token efficiency, skills, hooks, CLAUDE.md, subagents
- **Practice:** Put prose (rules, skills, AGENTS.md) last, and only for judgment calls. — "So things like rules, skills, agents.mmd, things that require judgment." [01:04:16]
- **Practice:** Prefer a deterministic check over another line in the rules file. — "instead of adding another line to your rules or your agents.mmd" [01:04:43]
- **Practice:** Watch for prose files becoming excuse logs and for one-off corrections hardening into absolutes. — "they use this as a place to write down their justifications for not doing the right thing." [01:08:26]; "they treat it like a hard rule that can never be broken ever again." [01:08:41]
- **Practice:** Ban almost all code comments. They go stale and can't be enforced. — "we decided to just ban 99% of comments uh because they go stale easily" [01:09:47]
- **Practice:** Write lint error messages as agent instructions that point to the root cause. — "lint rules that give uh good and very helpful error messages telling the agent to fix the root cause" [01:10:22]
- **Practice:** A sloppy loop wastes tokens at scale, so fix it before you automate it (edited copy: "high token cost"). — "if your inner coding loop produces slop, then automating that loop just produces more slop" [01:17:01]
- **Practice:** Package reusable verification as skills in a plugin. — "I made this new skill called state chart uh in my plug-in PAC potato stack" [01:14:25] ("PAC potato stack" is a caption doubt)

## 6. Building agent systems well (other)
- **Practice:** Anti-patterns compound, because agents copy whatever looks established. — "is now likely to be just copied by the next agent since it looks like the established pattern" [01:05:58]
- **Practice:** Ban nuance-heavy APIs in product code (useEffect). — "anything that requires nuance to use well often leads to slop." [01:06:50]; "our solution has been to just ban it in product code and it's really only allowed in some places" [01:07:15]
- **Practice:** Remove whole problem classes by API design. — "categorically eliminate that problem in the code through better API design," [01:10:41]
- **Practice:** Enforce architecture boundaries mechanically (Electron main vs renderer). — "imports between them are forbidden or banned by our dependency graph analyzer and some lint rules" [01:08:01]
- **Practice:** Look for agents' quick-fix habits that harm performance (imperative timers causing GC churn) and design them out. — "So agents really loved using imperative timers." [01:08:49]; "when you have tons of timers being rapidly created and destroyed causes a lot of uh major garbage collection" [01:09:18]
- **Practice:** Build trust that is earned, not blind, by investing in the environment. — "Not blind trust, but investing in your agents environment so you can trust that your agents" [01:02:56]

## SKILL.md rules (strictly from the talk)
1. When you correct an agent, encode the fix as a deterministic check (lint, type, test, API change), not a new rules or AGENTS.md line.
2. Order your effort: deterministic layers, then runtime and formal verification, then prose for judgment only.
3. For each anti-pattern: add a lint rule to stop new cases, clean up the old ones, then strengthen verification.
4. Write lint error messages that tell the agent to fix the root cause.
5. Review verification artifacts (videos, screenshots, diagrams, model checks), not just diffs. Budget most tokens for verification.
6. Use formal methods where they pay: TLA+ for multi-device flows, Lean for critical libraries, property-based tests for UI.
7. Don't automate an inner loop that still produces slop. Fix the codebase first.
8. Track revert rate (and performance) as the quality guardrail while PR volume scales.
