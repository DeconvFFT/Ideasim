# Lance Martin — "Your Old Prompts Are Making Claude Worse" (AI Engineer)

- **Talk:** https://www.youtube.com/watch?v=ys6YQ2yfBpM
- **Transcript:** https://ai.engineer/api/data/transcript?slug=youtube-0757b8e5871260c5b062&format=json
- **Coverage:** Transcript runs from 0 ms to 3,061,240 ms (about 51:01 of a ~64 min video). The last ~13 min are not in the source. Every part of that 0–51:01 range was queried: roughly 7 windows were copied segment by segment, and the rest came back as targeted exact-quote extracts.
- **Method caveat:** The transcript could only be read through WebFetch's summarising model. Quotes are its character-for-character copies of the auto-captions, so minor drift is possible. Timestamps are segment starts converted from ms.
- **Caption doubts (flagged inline as [cap?]):** "Cloud Code"/"Cloud MD"/"Cloud API" = Claude Code / CLAUDE.md / Claude API. Command names "checkup prompt audit", "Cloud API build eval", "Cloud API hill climb" are caption renderings, so their exact slash-command spelling is unverified. "NanoGDPT" = nanoGPT. "LMS judge" = LLM judge. "prompt artist" = prompt audit. The model names (Opus 4.8, Opus 5, Opus 5.5, Fable, Sonnet, Haiku) are as captioned.
- **Talk structure:** Five themes, all aimed at moving applications onto the cost/quality Pareto frontier: (1) audit prompts, (2) prompt cache, (3) eval design, (4) hill climbing (quality and cost), (5) harnesses for long-running agents. Q&A follows from ~24:30.

## 1. Writing prompts / skills / CLAUDE.md for current Claude models

- **Practice:** Treat prompts as debt-accumulating artifacts and audit them, especially on a model migration. — "First, audit your prompts. This is a kind of important point that prompts accumulate debt just like code." [01:31]
- **Practice:** Delete "think step by step" style instructions. — "We used to use things like think step by step." [01:41]
- **Practice:** Delete verification rituals ("double check your work"). — "We used to use verification rituals, double check your work." [01:41]
- **Practice:** Delete thoughtfulness boosters ("be maximally thorough"). — "We used to use thoughtfulness boosters, be maximally thorough." [01:49]
- **Practice:** Delete prescribed scratchpads and "how to think" scaffolding. — "Sometimes we would use kind of scratch pads, tell the agent how to think, give it places to think." [01:49] / "You don't need that anymore." [01:58]
- **Practice:** Let the model decide when and how much to think. — "Frontier models are very good at thinking, choosing when to think." [01:58]
- **Practice:** Don't tell the model how to verify its work or to be thoughtful. — "They don't need to be told what to do and like kind of how to verify their work." [02:07] / "They don't need to be told to be thoughtful." [02:13]
- **Practice:** Over-prompting has a real cost. — "And worse, when you do these things, it actually increases cost and can reduce performance" [02:18]
- **Practice:** Remove contradictory rules. Frontier models try to honour all of them and get confused. — "But with frontier models, they'll often get confused by contradictory rules." [02:37]
- **Practice:** Audit the whole Claude Code configuration (skills, prompts, CLAUDE.md), not just the API prompt. — "So your skills, your prompts within Cloud Code itself." [03:05] [cap?] / "These skills will audit your code, anything in the working directory of Cloud Code." [03:24] [cap?]
- **Practice:** Use the prompt-audit command, which strips rituals and boosters to cut tokens. — "In Cloud Code, you can run this command, checkup prompt audit." [02:50] [cap? command name] / "it's removing verification rituals, boosters that are actually causing Opus 5.5 to expend excessive tokens." [04:48]
- **Practice:** Measure the anti-patterns: inject each one individually into an eval and see what it costs. — "And in this process I inject each anti-pattern individually and measure the result." [04:09]
- **Practice:** The audit is the cheapest win to try first. — "of all the things I talked about, is the simplest thing to try [...]" [49:33] [cap? "prompt artist"] / "It's very simple and often very effective." [49:41]
- **Practice:** On migrating to the latest frontier model, remove these patterns outright. — "But my view is basically when you do a migration to the latest, to, like, to, like, Opus 5.5, just do this." [50:17]
- **Practice:** The cut-off is fuzzy. Around Opus 4.5 is where the patterns stop helping. — "It's maybe, like, Opus, like, 4.5 is the point at which these things start to, like, become less relevant." [50:06]
- **Practice:** Weaker or smaller models may still need some boosters. This is speculative, so test it. — "Maybe it does need slightly more boosters." [50:40] / "I don't know if that's true." [50:42]
- **Practice:** Turn repeated workflows into skills by asking Claude to do it. — "And then you can ask Claude, okay, turn that into a skill." [28:50] / "I actually think you should just have Claude do that." [28:58]
- **Practice:** Claude can spot repetition worth promoting to a skill. — "So Claude is pretty good at like catching, okay, you're doing some repetitive thing." [28:54]
- **Not covered in transcript:** ALL CAPS / MUST / IMPORTANT emphasis and few-shot examples are never discussed in 0–51:01 (checked by targeted queries). Do not attribute rules on them to this talk.

## 2. Hill climbing / evals

- **Practice:** Claude self-corrects well, so give it a well-structured eval and let it hill climb. — "So if you give Claude a well-structured evaluation, it can basically just hill climb in that eval" [09:08]
- **Practice:** The eval must be climbable. — "And you have to give Claude an evaluation that is climbable." [09:19]
- **Practice:** Scores should rise with model size and with thinking. — "You should generally see on your evaluation as you step up model and performance goes up." [10:00] / "As you increase thinking performance should go up." [10:07]
- **Practice:** Keep headroom at the frontier. — "There should be headroom to improve at the frontier." [10:11]
- **Practice:** Keep run-to-run variance low. — "And there should be low run-run variance." [10:18]
- **Practice:** Purge ambiguous or unsolvable tasks. They fake headroom and burn tokens. — "So it looks like, oh, I have 20% more that I can get on this, but no model can actually achieve it." [10:39] / "So you could spend many tokens hill-climbing on an evaluation that's effectively saturated." [10:45]
- **Practice:** Build the eval with a guided command: give it the problem, your interest and the raw data. — "Cloud API build eval." [10:54] [cap?] / "So you can kind of give this skill, hey, here's a problem I want to solve." [11:15]
- **Practice:** Hill climbing can run autonomously, with no human in the loop. — "So autonomously look at an evaluation and autonomously kind of improving on it without you in the loop." [12:01]
- **Practice:** Guard against overfitting to the eval (e.g. adding an OCR tool that only one eval task needs). — "So what happens is your harness to solve the eval adds like an OCR tool." [12:34] / "You run it in production and performance is not better at all." [13:13]
- **Practice:** Use a train/test split. The climber never sees test. — "It will look at your evaluation and it will split into test and train sets." [13:51] / "So what's nice about that is at every round, it never sees a test split." [14:18]
- **Practice:** Train up while test stays flat signals overfitting. — "If you see train improving but test flat, it's a signal, ooh, you might be overfitting." [14:32]
- **Practice:** Hill climb a skill against an eval built from source docs, giving Claude both the skill text and the docs. Example skill started at 66%; the final score is not stated in the transcript. — "So I set up a hill climbing loop with giving Cloud code access to the skill text and the documentation itself." [15:32]
- **Practice:** Text surfaces (prompts, skills) are ideal targets because they are constrained. — "Simple text-based surfaces are very, very good for this kind of hill climbing process." [16:25] / "So it's like a very constrained surface to modify." [27:00]
- **Practice:** Prompts overfit easily even with a train/test split, so be careful. — "Claude's very good at wiggling the prompt into a shape that does well in your eval." [28:15] / "So you have to be very careful with prompts." [28:22]
- **Practice:** Minimum requirement for hill climbing: an eval plus a good/bad signal. — "Hill climbing only requires that you have an eval and you have some signal that Claude can use to judge good versus bad." [26:18]
- **Practice:** Hill climb for cost. Hold performance fixed and search model, effort and prompt. This works even on a saturated eval. — "So then you can just tell the hill climber, okay, keep performance fixed and just try to burn down cost." [18:11] / "And it'll search things like effort, model, and your prompts." [16:55]
- **Practice:** Reported result of that search. — "So we basically got a 90% reduction in cost with notable improvement in performance autonomously using the hill climber." [17:46]
- **Practice:** Multi-objective: tell Claude the objectives (cost, performance, speed). Optimise them one at a time if it gets hard. — "And, yeah, you can just tell Claude the multi-objective." [48:42] / "Maybe you could think about kind of changing one thing at once, doing them serially." [49:26]
- **Practice:** A stuck climber usually means a broken eval, so fix the eval. — "It's not guaranteed to converge at all." [36:41] / "It's because the eval is poorly structured." [37:26]
- **Practice:** Eval cases should reflect production. Avoid adversarially sampling one model's failures, since capability is jagged. — "making sure those cases represent what you actually care about in production." [32:41] / "Promote cases of an eval set that are hard or interesting from first principles" [33:26]
- **Practice:** Whether to build evals for personal automations depends on how important the task is. — "It probably depends a bit on the importance of the task." [34:56]

### Grading
- **Practice:** Write a rubric a human can apply first. — "Build a rubric that you as a human can reason about first." [30:36]
- **Practice:** No arbitrary scales. Use binary, crisp criteria. — "Point two, don't use arbitrary scales." [30:53] / "Make it crisp and simple." [31:01] / "Like ideally a binary classification, good versus bad." [31:02]
- **Practice:** For multiple qualities, use several binary classifiers, not a 1–10 score. — "If you want to evaluate multiple things, you can set up like multiple binary classifiers" [31:06] / "That's extremely noisy." [31:15]
- **Practice:** Check grader agreement across models, and run replicates. — "Have sonnet, opus, and fable all grade using your rubric." [31:19] / "If they all disagree, that's like a bad sign." [31:23] / "Another test, run replicates." [31:25]
- **Practice:** Use pairwise comparison for open-ended outputs (e.g. generative UI judged A vs B, aggregated with an Elo-style score). — "Pair-wise comparisons can actually be quite good." [31:55] / "I think then those results were rolled across many trials and scored with something like an ELO score." [45:34]
- **Practice:** Use smaller, cheaper models as graders. — "And also for grading, you often want to use smaller, cheaper models." [34:20]

## 3. Research & planning

- **Practice:** Hill climbing is the same loop as auto research: run an experiment, measure, look, adapt. — "The hill climbing process, though, was, like, very similar where, like, Claude runs some experiments." [47:53] / "It measures loss." [47:57] / "It then adapts." [48:00]
- **Practice:** Give the model a clear, verifiable objective and let it work over long horizons. — "So, again, there's, like, a very clear verifiable objective." [46:33] / "The point is that models are good at autonomous work over long horizons." [47:08]
- **Practice:** Humans steer the goal (what is being measured). Claude does the tedium. — "So I think that humans still have the role to kind of steer the goal." [42:31] / "Like, what are we actually trying to evaluate?" [42:42]
- **Practice:** Shift human time to eval design, then let it run. — "People are spending much more time on eval design" [23:46] / "let it run for a long period of time and hill climb on that evaluation" [23:32]
- **Practice:** Human taste guides the process. — "So really it's about what we were talking about before, the human taste, guiding the process, what do I care about?" [44:43]
- **Practice:** Let Claude handle eval plumbing. — "Much of the tedium of, like, you know, building an eval runner and stuff, that's, like, cloud can handle all that." [44:36] [cap?]

## 4. Verification

- **Practice:** Look at the raw data before automating. Have Claude annotate it and flag likely errors. — "it should indeed walk the user through the data first, which I actually agree with." [24:38] / "So Claude's really good at kind of identifying, ooh, okay, here's cases where there might be errors." [25:17]
- **Practice:** Show the raw data in a viewer, then promote good examples into the eval set. Keep a human in the loop. — "if Claude then shows those raw, like the raw data to you in a viewer." [25:32] / "And then once that's done, you can kind of promote like examples to your eval set." [26:06]
- **Practice:** At small scale, a Claude-built data viewer is enough. — "Like you don't necessarily need a fancy observability system." [36:14] / "Cloud's very good at kind of building your UIs and visualization surfaces." [36:25] [cap?]
- **Practice:** Validate the eval's design before trusting the climb (see §2: headroom, variance, no ambiguous tasks, held-out test). — "It's very important to get this right." [10:49]
- **Note:** The talk's advice is to remove in-prompt "double check your work" rituals [01:41] and to put verification in external evals and graders instead.

## 5. Context / token efficiency

- **Practice:** Use the prompt cache. It is billed at about a tenth of base tokens. — "So prompt cache is billed at like a tenth the rate of base token." [05:54]
- **Practice:** The cache is a strict prefix match, so never change bytes early in the prompt. — "Now the problem is prompt cache are a strict prefix match." [06:14] / "So any, even a byte change in your prefix will invalidate the cache." [06:20]
- **Practice:** Track cache hit rate. — "you can see for your application your prompt cache hit rate, which is very important to track." [06:36]
- **Practice:** Order context from most global to most volatile: system instructions and tools (global), then CLAUDE.md and memory (per project), then session state, then messages. — "system instructions, tools, things that are globally cached across all of your sessions." [07:03] / "You can think about Cloud MD and memory." [07:10] / "That's kind of cached per project." [07:11] / "Session state is kind of per session." [07:14]
- **Practice:** Cache optimisation is free savings, reported at up to 72%. — "We found opportunities to reduce costs by up to 72% with no meaningful change in performance" [07:53] / "It's like effectively just free cost savings." [08:32]
- **Practice:** Prefer a stronger model at low effort over a weaker model at high effort. — "Better models, low effort are often more token efficient, therefore cheaper than weaker models at high effort." [40:23]
- **Practice:** Start at low effort and dial up. Don't start at max. — "Try low to start." [40:34] / "You can always dial back up." [40:36] / "But I think the counter is people often start with something like max effort." [40:52] / "It's extremely token hungry." [40:56]
- **Practice:** Sweet spot: a very smart model that isn't trying too hard. — "But basically, I like very, very smart model, not trying too hard." [40:38]
- **Practice:** Search model and effort from low upward until performance falls below baseline. — "So it'll kind of search through the different models at low effort first." [39:39] / "And basically continue that search until you see degradation performance below the baseline." [39:43]
- **Practice:** A bad eval (an unsolvable last 20%) wastes huge token budgets. — "You burn a huge number of tokens trying to solve those final 20% of problems that are effectively not solvable." [42:19]

## 6. Building agent systems well

- **Practice:** Design harnesses to exploit the latest models. — "it's very important to design harnesses that can take most advantage of the latest cloud models." [19:02] [cap?]
- **Practice:** Decouple the brain (harness) from the hands (sandbox). — "Is decoupling the brain from the hands." [20:33]
- **Practice:** Make harness and sandbox recoverable. — "if the harness dies or the sandbox dies, the system can recover." [20:46]
- **Practice:** Keep the session log as an independent, durable object and recover from it. — "the session log is an independent object separate from the harness, separate from the sandbox." [21:08] / "So if the harness dies, the sandbox dies, you can always recover from the session log." [21:16]
- **Practice:** Never give the agent direct access to secrets. Use vault references instead. — "So vaults ensure that Cloud can reference API keys or secrets, but it can't actually see them." [21:41] [cap?]
- **Practice:** Reliability and security matter more as agents run for hours or days. — "So reliability and security become much more important as agents can operate for hours, days, and maybe soon weeks." [22:00]
- **Practice:** Evals are owned by whoever owns the product. — "It's typically based on ownership, like, of the product." [44:13]

## SKILL.md rules (strictly from the talk)

1. Audit prompts, skills and CLAUDE.md like code debt, and re-audit on every model migration. [01:31], [50:17]
2. Delete "think step by step", "double check your work", "be maximally thorough" and prescribed scratchpads. Current frontier models don't need them, and they raise cost and can lower quality. [01:41]–[02:18]
3. Remove contradictory rules. Frontier models get confused by them. [02:37]
4. Keep the stable prefix (system instructions, tools, then CLAUDE.md and memory) byte-identical, and put volatile session state and messages last, so the cache prefix survives. [06:14]–[07:15]
5. Start with the strongest model at low effort and raise effort only if an eval shows a regression. Never start at max effort. [40:23]–[40:58]
6. Before hill climbing, make the eval climbable: headroom, low variance, no ambiguous or unsolvable tasks, and scores that rise with model and thinking. [10:00]–[10:45]
7. Hill climb with a train/test split. Train up while test stays flat means overfitting, so reject changes that only fit the eval. [13:51]–[14:32], [28:15]
8. Grade with human-reasonable rubrics made of binary criteria, never 0–10 scales. Check agreement across models, run replicates, use pairwise comparison for open-ended work, and use cheaper graders. [30:36]–[31:57], [34:20]
9. Humans set the goal and look at raw data first. Claude does the tedium (eval runner, viewer, annotation). [24:38], [42:31], [44:36]
10. When a workflow repeats, ask Claude to turn it into a skill. [28:50]–[28:58]
