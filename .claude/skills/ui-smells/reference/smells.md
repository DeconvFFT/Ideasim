# The UI smell guide

Read this in full before judging scanner candidates. Smells 1 to 8 follow Taylor Finley's guide as it stands today (gist revision 04209d8, public domain; original text in `../upstream/LLM_UI_SMELLS.md`). Smells 9 to 12 and the String Audit come from the same author's Nov 13 revisions. Those sections were cut minutes later, though a few of their examples survive in today's Smells 2 and 7; the sections are restored here in my words. Smell 13 collects additions from the Hacker News thread (item 50783703) and the gist comments. Each smell lists the scanner checks that look for it; checks marked "eye only" have no regex and need you. Every "Fine when" line is mine, not the author's, and so is anything marked (added).

Core test for everything below: does this communicate state, guide attention to an action, or help the person understand what the tool does or where they are? If not, cut it.

## Why models produce these

The author gives three causes, which help you spot a smell the scanner misses:

1. Convergence on the average. A model picks the most likely next token, so with no constraints its look drifts to the average of every Tailwind, Dribbble and tutorial page from 2019 to 2024: purple gradients, rounded cards, Inter, three-column feature grids.
2. Reward for looking busy. Human raters who judge quickly tend to reward output that looks high-effort at a glance, so flashy copy, badges and effects score better than quiet, working restraint.
3. Context leakage. When a model is told how to build something ("run it client-side"), it tends to put that instruction on the page ("100% client-side WebAssembly processing"). Smells 2 and 10 are this cause showing up in text.

## Smell 1: Eyebrows and tactical furniture

A tiny uppercase, letter-spaced, often monospace label above a heading or card: `01 / OVERVIEW`, `// SYSTEM STATUS`, `ACTIVE | 37 UNITS`. The model is trying to make a plain box look technical.

- Fix: delete it. If the heading says what the section is, the label adds nothing.
- Fine when: it is real data (a serial number, a build ID, terminal output), or a single category tag on a blog card the reader filters by.
- Checks: `eyebrow-tracking`, `mono-label`, `numbered-eyebrow`, `slash-heading`, `eyebrow-flood` (four or more in one file).

## Smell 2: Context leakage

The UI talks about how it was built or what the builder was told: "Built with Hugo. Written from Neovim." "All files processed locally in your browser" on a tool nobody chose for privacy. A tagline lifted from the client brief. "Real services, no mocks." "Your upload is in the queue." or "Not processed yet." (the server's state, not the person's). A button reading `[Save 3 contacts as known people]` because the database field is `relation: known`. The model can't tell its instructions apart from what the person needs to read.

- Fix: read every string as the person using it. If they don't care about the stack or the constraint, delete the string.
- Fine when: the claim is why people pick the product (a privacy tool), said once where it matters.
- Checks: `leak-stack`, `leak-architecture`, `leak-state`, `placeholder-copy` (added: Lorem ipsum, John Doe, Acme Inc).

## Smell 3: Pulsing badges and fake telemetry

Green radar dots and pills on things that never change: "ACTIVE" on a profile that is always active, "VERIFIED" next to an internal logo, "LIVE", "SYNCED", "SYSTEM READY" on a static page. (Added) Big invented numbers ("1.2M checks/min", "99.99% uptime", "Trusted by 10,000 teams") on a page that measures nothing.

- Fix: badges are for exceptions (Disconnected, Error, Syncing 3 left). A normal, permanent state gets no badge. Animate only while a real background process runs. Remove numbers you can't source.
- Fine when: the status really changes and the page shows it changing; the number comes from your own data and is linked.
- Checks: `pulse-dot`, `fake-status`, `fake-metric`, `invented-proof` (star rows, "rated 4.9").

## Smell 4: The purple and aurora monoculture

An unasked-for indigo or violet primary (#6366f1, #8b5cf6, Tailwind `indigo-600`), 135-degree diagonal gradients, giant blurred blobs behind the hero. (Added) Gradient text and coloured glows behind headlines. It is the most common palette in template libraries, so it is what the model reaches for.

- Fix: high-contrast neutrals plus one accent that someone chose for the brand. Use a flat colour wherever a gradient isn't doing a job.
- Fine when: purple is the actual brand colour (then make it the brand's exact value, used on purpose).
- Checks: `purple-hex`, `purple-class`, `diagonal-gradient`, `aurora-blob`, `gradient-text`, `glow-shadow`.

## Smell 5: Fingernail cards and card inception

A coloured pill tab or curved notch sticking out of a card's top edge, cards inside cards inside an auto-fit grid. (Added) A coloured stripe down one side. The model can't do hierarchy with space and type, so it boxes everything.

- Fix: separate content with spacing, a divider or type size. Make the main workspace big and the secondary details compact. One level of container at most.
- Fine when: a card is genuinely a separate, movable object (a draggable task, a product in a cart).
- Checks: `side-stripe`, `fingernail` (hint), `glass` (hint), `big-radius` (hint), `card-grid` (hint, eight or more boxed cards in a file). Nesting is eye only.

## Smell 6: Emoji and icon decoration

🚀 Fast performance. ✨ Smart workflows. 💡 Pro tip. Emoji in headings, buttons, nav and bullets. (Added) Text arrows (→) standing in for icons; hand-drawn SVG logos.

- Fix: no emoji in controls and headings. If an item needs an icon, use the app's one icon set (Lucide, Heroicons, Phosphor) and only where the icon adds meaning.
- Fine when: the content is user-written (chat messages, reactions), or the product is about emoji.
- Checks: `emoji-ui`, `arrow-glyph` (hint).

## Smell 7: Performative copy

Every screen reads like an anxious startup landing page. Verbs: elevate, supercharge, unleash, empower, unlock. Taglines: "Experience the power of ... with our cutting-edge intuitive interface." Formulas: "It's not just a dashboard, it's your command center." A login screen with seven slogans. A hint beside a button that repeats the button: `[Add a reference]` "Add a reference to something whose value you know, then type its value." A disabled button labelled with an instruction: `[Select items to import]`.

- Fix: plain, literal copy. "Assign bugs, track progress, and ship updates." A page called Projects says "Projects". Instead of `[Add a reference]` plus a sentence, `[Add a known value]` and no sentence.
- Fine when: it is a quote from a real customer, attributed and linked.
- Checks: `buzzword`, `em-dash-flood` (added; hint, six or more em dashes in visible text in one file), `explain-hint`, `disabled-instruction`.

## Smell 8: The second-order "tasteful AI" trap

Trying to avoid purple, the model lands on the indie-hacker look instead: cream paper (#FBF9F5), a high-contrast editorial serif (Fraunces, Playfair, Cormorant) with JetBrains Mono, terracotta or sage accents, `//` on headings. The counter-trend is now its own average.

- Fix: match the look to the domain. An inventory tracker shouldn't look like a 19th-century catalogue. Pick from the product's real world (its industry, its users' other tools), not from "what tasteful AI sites look like".
- Fine when: the domain calls for it (a bookshop, a literary site), or the brand guide says so.
- Checks: `cream-paper`, `editorial-font`, `terracotta` (all hints: these are judgement calls).

## Smell 9: Explaining instead of naming (restored)

A hint under a button that repeats the button. Instructions under a canvas. A sentence restating what a checkbox already shows. A disabled button whose label is an instruction ("Select items to import"). The button examples also appear in today's Smell 7; the rest of this section was cut.

- Fix: put the meaning in the control's name and delete the sentence. A disabled button keeps its normal label; the reason it is disabled shows where the missing input is.
- Checks: `explain-hint` (hint), `disabled-instruction`.

## Smell 10: Internal concepts in labels (restored)

Word-level leakage: a database field or flag as button text ("Save as known people" from `relation: known`), parenthetical category glosses ("(a document)"), status lines about queues, workers or caches ("in the queue", "not processed yet"), fetch dates nobody asked for. The "known people" and queue examples also appear in today's Smell 2; the rest of this section was cut.

- Fix: delete the status line rather than reword it. Label things by what the person gets.
- Checks: `leak-state`. Most cases are eye only.

## Smell 11: Machinery between the person and the value (restored)

A "Set size" mode with Save and Cancel when the value is already on screen. One-shot "Make it 1920 px" buttons. Rows of sentence-fragment choices. Handles that look draggable and aren't. Separate tools merged behind tabs. The same label on every row.

- Fix: edit values in place, make handles drag, give each intent its own entry point. Never replace a visible control with a hidden gesture.
- Checks: eye only.

## Smell 12: Decoration on pictures and panels (restored)

Tabs and watermarks over images, glow blobs behind product shots, auto-captions, tinted callouts with coloured edges, short accent bars above headings, mostly empty side panels, fake window chrome (three traffic-light dots), number badges on pictures.

- Fix: let the picture be the picture. Remove the frame, the dots, the bar.
- Checks: `window-chrome`, `accent-bar` (hint).

## Smell 13: Additions from the Hacker News thread and gist comments

- Captions that state the obvious, or say what the UI is not doing.
- A technical explanation next to every button.
- The same architecture claim repeated in the header, the footer and the help text ("100% client-side").
- Green text on a dark background (terminal cosplay); thin or light fonts on dark backgrounds.
- Fake "Live" and "Connected" telemetry in the nav.
- Dashboards with too many panels.
- Odd verbs ("Fetch its contents" where "Load" would do).
- Liquid-glass tab bars and heavy blur tiles.
- Motion that follows nothing: scroll fade-ins, parallax, bouncing scroll cues, `transition: all`.
- Checks: `unmotivated-motion`, `thin-font`, `neon-green` (all hints). The rest is eye only.

## The String Audit (restored; run it on every UI change)

1. List every visible string the change touches, plus the rest of that screen and flow (or the whole section, if copy lives in a translation file).
2. For each string, delete it if removing it costs the person nothing the controls don't already give them.
3. Keep a string only if it is about their task in their words, sounds like something a person would say, appears once, and (for a button) is a verb phrase that stays the same when disabled.
4. For each control, ask whether a mode, a Save step or a button in front of a value could become in-place editing.
5. Look at every frame at the size the person sees, not only the element you were asked about.

Then, once you find one smell, look for more of the same kind on that screen before you stop.

## Quick checklist

| Check | Pass | Red flag |
|---|---|---|
| Motivation | every animation, gradient and border shows state or hierarchy | "it looked too plain without it" |
| Eyebrows | monospace and numbers only for real terminal output or IDs | `01 // OVERVIEW` above a heading |
| Telemetry | badges only for changing or exceptional states | a pulsing green dot on something static |
| Leakage | copy is about the person's task | "processed client-side in your browser" |
| Copy | plain nouns and verbs | elevate, unleash, supercharge, seamless |
| Containers | space and type do the structure | twelve identical rounded cards |
| Icons | one icon set, each with a job | emoji on headings and buttons |
| Strings | every string survives the String Audit | a sentence that repeats its button |

## One caution from the critics

A ban list moves the model to the next default rather than to good design (several HN commenters, and yage.ai citing arXiv 2510.01171 on output homogenisation). So generate from positive anchors (the real product, its users, its brand, a reference site you admire), and use this guide to audit afterwards, in a fresh context.
