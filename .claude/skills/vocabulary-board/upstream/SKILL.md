---
name: vocabulary-board
description: Create a standalone interactive image grid that teaches the vocabulary of a specific task. Use when someone wants a visual glossary, wants to learn the words for their work, or needs to name details so they can ask for precise changes.
---

# Vocabulary board

Give the user one self-contained HTML file they can open offline. The page is just a grid of visual examples. Each tile teaches one term through one pointed example and one request the user could make.

## Decide what belongs

- Start from the user's work and task. Inspect the available material first. Infer the relevant fields from what you find. Never carry over a fixed list of disciplines, terms or examples from another task.
- If the subject is missing, ask for it. If several scopes are plausible and the user hasn't chosen one, ask one short question before building. Offer concrete choices drawn from this material, including the whole subject. Respect an explicit scope without asking again.
- Within scope, cover every distinct, useful term you can support, even when the grid gets long. Look beyond obvious parts to states, relationships, changes over time, hidden mechanisms and ways of evaluating the work where relevant. Check each candidate by writing a specific request that becomes clearer with that term. Merge duplicates and drop filler.
- Work in the user's language. Ground terms in the supplied evidence or an appropriate reliable source. Separate observed facts from proposed changes. Never imply that a diagram proves an unseen mechanism, or invent outcomes. Keep private details out of embedded assets, including areas outside visible crops. Leave the underlying work unchanged.

## Make the grid

- Choose the clearest visual for **each** term. Crop an image with enough context to recognize the subject, draw a diagram for a relationship, or illustrate a change with successive states or a short replay. Use any other visual form that teaches it better. A marker must point to the exact feature, transition or connection being named.
- At rest show only visuals and small markers. Keep relevant text intrinsic to the example. No page heading, labels outside the visuals, prose panels, tabs, separate prompt, script or video. Group related tiles by proximity. Give each visual enough room at phone and desktop sizes.
- Hover anywhere on a tile, focus it by keyboard, or tap it to reveal a pointer from the marker to the **term** and **one short, natural request using that term**. Show what someone could actually ask an agent to do with this material. Skip standalone definitions. Keep the target visible and the annotation readable without shifting the grid.
- Let users dismiss with pointer exit, blur, a second tap, an outside tap or Escape as appropriate. Show one annotation at a time. Make the same content accessible with keyboard and assistive technology. Respect reduced motion and provide a still way to see the change.
- Embed all assets, styles and interaction code. Reuse shared imagery efficiently. No network calls, external dependencies or server required. Verify offline rendering, correct marker placement, narrow layouts, open and dismiss interactions and coverage against the selected scope. Deliver a direct file link. Mention any material evidence gaps briefly outside the board.
