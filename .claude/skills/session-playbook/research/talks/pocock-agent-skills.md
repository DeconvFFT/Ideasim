# Matt Pocock — "Building Great Agent Skills: The Missing Manual"

- **Event:** AI Engineer World's Fair 2026 (pre-recorded; the speaker says he could not attend in person) [00:00]
- **Video:** https://www.youtube.com/watch?v=UNzCG3lw6O0
- **Transcript:** https://ai.engineer/api/data/transcript?slug=building-great-agent-skills&format=json (stored copy, retrieved 2026-11-21)
- **Coverage:** Whole talk, 00:00 to the last segment at 19:55 (about 21k characters). Read in five passes by time window. The fetch tool would not return the raw transcript, only extracts, so each quote below is a short verbatim excerpt it returned, under 30 words. Timestamps are segment starts, so a quote may fall up to about 60 seconds after its stamp.
- **Caption doubts:** "2PRD" is very likely the skill name `to-prd`. "grill with docs" may be a skill name such as `grill-with-docs`. "theright" is a caption run-together of "the right".
- **Framework:** a four-part skill checklist: **trigger, structure, steering, pruning** [01:50]. It is encoded in his `writing-great-skills` skill (Matt Pocock Skills repo) [02:35, 19:55].
- **Not covered in the talk** (checked): CLAUDE.md or AGENTS.md, hooks, scripts or code inside skills, subagents. Sections 2 and 4 below hold only what the talk does say on those topics.

## 1. Writing a SKILL.md (structure, trigger wording, length, progressive disclosure)

- **Practice:** Judge every skill against four checks: trigger, structure, steering, pruning. — "I'm going to give you a skill checklist, a checklist of things you can look at inside the skill." [01:50]
- **Practice:** Get it working first, then shrink it. — "how do you make the skill as small as possible." [02:35]
- **Practice:** The description is always in context and is what the model reads to decide whether to invoke. — "the description of the skill always ends up in the agent's context" [03:28]
- **Practice:** After invocation, the SKILL.md body is loaded. Put the substance there, not in the description. — "I end up reading the skill.md file, which is where the meat of the skill is, into my context window." [03:28]
- **Practice:** Treat the description as a context pointer to the fuller file. (The talk gives no further wording rules for descriptions.) — "This description serves as a kind of context pointer. It sits in the agent's context, pointing to another file" [04:23]
- **Practice:** Set `disable-model-invocation: true` to make a skill user-invoked only, so its description is hidden from the agent. — "we can see it has disable model invocation true. This means that this little description here will only show to the user." [04:23]
- **Practice:** He prefers user-invoked skills for control, because a model-invoked skill may simply be skipped. — "Whereas my skills, I much prefer to be in full control." / "the model may just choose not to follow it." [06:16]
- **Practice:** Build a skill from two units, steps and reference. — "The steps are the step-by-step procedure that the skill is going to walk through" [07:22]
- **Practice:** A skill can be reference-only or steps-only. Thinking in both units still helps break it down. — "You can have skills that have no steps and are only reference" [07:22]
- **Practice:** Method: decide the steps, write them, then pull out the reference they need into a separate section. — "you put it in a separate little spot in the skill, which is for reference material." [08:24]
- **Practice:** Add a human-in-the-loop checkpoint as a step where judgment matters. Example: `to-prd` confirms test seams with the user. — "it confirms the test seams with the user, so there's like a little human-in-the-loop checkpoint there" [08:24]
- **Practice:** Keep the main SKILL.md as small as possible. — "we want to make the main skill.md file as small as possible." [08:24]
- **Practice:** Progressive disclosure by branch: reference used by only one branch moves out of SKILL.md. — "if you have reference material that's only used in one branch, then that's a candidate for being removed" [09:28]
- **Practice:** A single-branch skill keeps its reference inline. — "So 2PRD, there's only one branch, and all the reference material belongs on that branch" [09:28]
- **Practice:** Put branch-specific templates (e.g. ADR, context.md) in separate .md files inside the skill folder and point to them. — "you point the context template to a separate markdown file inside the skills folder" [10:30]
- **Practice:** Rule as stated. — "Hide branching reference material behind context pointers." [10:30]

## 2. Skill vs CLAUDE.md vs hook vs script

- The talk does not discuss CLAUDE.md, AGENTS.md, hooks or scripts. Its only placement axis is model-invoked vs user-invoked skill.
- **Practice:** Every model-invoked skill adds context load on every request. — "every time you add a model-invoked skill into your agent's environment, it increases what I'm going to call the context load on that agent." [05:17]
- **Practice:** Every user-invoked skill adds cognitive load on the user instead. — "the more user-invoked skills you have, the higher cognitive load on the user." [05:17]
- **Practice:** Keep the model-invoked set small, or make everything user-invoked. — "it seems to make sense then to either tamp down the number of model-invoked skills or to just use all user-invoked skills." [05:17]
- **Practice:** Shared markdown files gather "sediment" as people add to them (an indirect warning about shared instruction files). — "everyone starts contributing to a shared markdown file." [18:05]

## 3. Testing and evaluating skills (hill climbing on skills)

- **Practice:** Eval model-invoked skills for triggering: does each fire at the right time? — "people need to eval their skills to make sure they're being called at the right time." [06:16] (caption reads "theright")
- **Practice:** Deletion test: delete a passage and check whether behaviour changes. If it does not, the passage was a no-op. — "What would happen if you just deleted that paragraph?" [18:05]
- **Practice:** Check leading words in reasoning traces. If the agent repeats the phrase, the steering took. — "you'll notice in the reasoning traces that it's saying, okay, we're going to do this as a thin vertical slice" [14:15]
- **Practice:** Iterate when behaviour is off: make leading words more consistent and stronger, and look for new ones (agents can suggest candidates). — "you need to make your leading words more consistent, more powerful, and look for others" [14:15]
- **Practice:** Run the `writing-great-skills` skill over other skills, community ones included, as a quality audit. — "maybe even use it to run over some community-authored skills so that you can check" [19:55]

## 4. Verification

- **Practice:** The core aim is a skill that does what it claims. — "make sure that it's doing what it says it's doing." [01:50]
- **Practice:** Verify third-party skills before you rely on them. — "check that the skills that you're actually pulling in are any good." [19:55]
- **Practice:** Use reasoning traces as the observable signal that steering worked. (Same evidence as section 3.) — "watching those leading words appear" [19:03]
- The talk covers no formal or test-based verification of code output.

## 5. Context and token efficiency

- **Practice:** Model-invoked descriptions cost tokens on every request, so keep the count low. — "So if you have 100 model-invoked skills, that's going to be 100 descriptions inside the context for your agent." [05:17] / "which is costing you tokens on every request." [05:17]
- **Practice:** Every word cut from SKILL.md saves tokens, and smaller skills are easier to maintain and audit. — "every time you shave off a word, that is a token shaved." [09:28] / "Smaller skills are just easier to maintain, easier to audit, fewer words to think about" [09:28]
- **Practice:** Compress prose into leading words. — "using deletion tests, using making sure that I compact things into leading words." [18:05]
- **Practice:** Load branch reference only when needed, via context pointers (see section 1). — "It's a reference that's external to the skill.md that you can just easily reference." [10:30]

## 6. Building agent systems well (steering, leg work, pruning)

- **Practice:** Steer with "leading words": short, meaning-dense terms the agent repeats in its reasoning and output. — "these leading words are really powerful with agents because you put the leading word in the skill itself" [12:23]
- **Practice:** Example: agents default to horizontal, layer-by-layer work. — "they will generally code up all of the database layer, then all of the schemas, then all of the API endpoints" [12:23]
- **Practice:** Use "vertical slice" as the leading word to get end-to-end thin slices and better plans. — "We want to slice up the work instead of horizontal slices into vertical slices." [13:15]
- **Practice:** Watch for too little "leg work" (clarifying questions, codebase exploration). — "sometimes the agent just doesn't do enough leg work" [14:15]
- **Practice:** Failure mode: when the agent can see the end goal, it rushes the early steps (plan mode). — "It sees that its ultimate goal is to create a plan, and so it just does a small amount of leg work" [15:13]
- **Practice:** Split phases into separate skills so the agent sees only the current step (e.g. a grilling skill, then `to-prd`). — "So grill with docs now is its own skill, where the agent only sees that part of the process" [15:13]
- **Practice:** Hide future steps to raise effort on the current one. Split only where the extra leg work is needed. — "this is a really cool technique for increasing leg work on the step that you're on by hiding the future goal" [16:18]
- **Practice:** A massive skill is a symptom of another failure mode, so diagnose the cause rather than trim blindly. — "Massive skills are usually a kind of symptom of something else going wrong" [16:18]
- **Practice:** Don't repeat yourself: one source of truth per part, reference material included. — "I like to have every part of the skill to have a single source of truth." [17:07]
- **Practice:** Remove sediment. Keep only what is relevant to all branches, and move or delete the rest. — "You need to make sure that the stuff that's been added is relevant for all branches." [18:05]
- **Practice:** Delete stale material outright. — "Or maybe there's stuff in there that's totally stale, in which case you just need to kill it dead." [18:05]
- **Practice:** Hunt no-ops: text that looks like it does something but doesn't change behaviour. Example: a long commit-message paragraph in an implement skill. — "So things inside the skill that appear to do something but don't actually influence the agent's behavior" [18:05]
- **Practice:** End with a final pass for sediment, crud and no-ops. — "watching out for sediment, watching out for crud, and watching out especially for no-ops." [19:03]

## SKILL.md rules (strictly from the talk)

1. Decide model-invoked vs user-invoked first. Use `disable-model-invocation: true` unless the agent must auto-trigger it, and keep the model-invoked set small. [04:23, 05:17, 06:16]
2. Write the description as a context pointer to the body. Then eval that it fires at the right time. [04:23, 06:16]
3. Structure the body as steps plus reference. Write the steps first, then put the reference they need in its own section. [07:22, 08:24]
4. Keep SKILL.md as small as possible. Move reference used by only one branch into sibling .md files behind context pointers. [08:24, 09:28, 10:30]
5. Steer with consistent leading words (e.g. "vertical slice"), and confirm they show up in reasoning traces. [12:23, 13:15, 14:15]
6. Where a step gets too little leg work, split later phases into separate skills so the agent can't see the end goal. [15:13, 16:18]
7. Keep one source of truth per part, with no duplication across body and reference. [17:07]
8. Deletion-test every paragraph and delete no-ops, sediment and stale text. [18:05, 19:03]
