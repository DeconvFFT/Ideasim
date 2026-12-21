## What changes

<!-- Before and after, in plain words. Say why the change works, in a sentence the author can defend [G-114]. Name every change the owner didn't ask for [G-364]. -->

## Approach and trade-offs

<!-- What you chose, what you didn't, and what it costs to maintain (support, docs, edge cases, security exposure) [G-113] [G-253]. -->

## Root cause

<!-- For a fix: the cause, and how you know [G-080]. -->

## Testing

<!-- Before and after: the metric's baseline and final value, screenshots or recordings [G-047].
     Ran live: ... | Unit tests only: ... | Not run, and why: ... [G-081]
     Paste the tail of the Verify log from the final commit; if review fixes landed later, say whether they were rerun live [G-071] [G-385].
     Tool and runtime versions the checks ran on [G-083]. If a kept change didn't move the metric, say so and why it was kept [G-381]. -->

Verified by: <!-- Verify command, exit code, log path, session link, cloud session yes/no; or "none", the reason, and the missing access (data, repo, secret) that would allow it [G-057] [G-072] -->

Not verified: <!-- What you couldn't reproduce or check [G-080]. -->

## Limitations and known gaps

<!-- What this doesn't catch: false negatives and false positives [G-082]. Out-of-scope problems found, and failing suites you didn't touch [G-038]. -->

## Risk

<!-- Tier: low (merge on green) | feel or UX (a person tries it) | data format or public contract (a person reads the code). Set by what the change touches; tie-break to the higher tier [G-094].
     Does it set a pattern other code will follow? Then a person checks the evidence [G-358].
     Can users hit the bug today? [G-112] Licence risk of third-party models or data? [G-210] -->

## How to revert

<!-- The exact revert step, and anything that doesn't come back with it (data, sent messages, deploys). -->

How to stop: <!-- How to stop the agent acting further on this PR (remove a watch label, end the routine) [G-330]. -->

## Checks this PR edits

<!-- Tests, lint rules, CI files, verify scripts and rule files (CLAUDE.md, REVIEW.md, CODEOWNERS, .claude/, .github/, git hooks, MCP config) this PR changes, and why. List rule files as dependency changes. "None" is the normal answer; `check.sh --diff <base>` lists them [G-116]. -->

## How it was built (optional)

<!-- The files and sources read, the prompt and the number of iterations [G-085]. Name the model and effort only if the
     repo's owner wants them recorded; many owners forbid model names in PR bodies and commits, and their rule wins [G-084].
     Delete this section if there's nothing to add. -->
