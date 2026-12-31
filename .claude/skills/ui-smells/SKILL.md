---
name: ui-smells
description: Audit user-facing UI for the tells of AI-generated design (eyebrow labels, leaked build or prompt details in copy, pulsing badges and fake "Live" status, default purple gradients and glow blobs, fingernail and nested cards, emoji icons, hype copy, the cream-and-serif "tasteful AI" look) and remove them. Runs a scanner, then a fresh-context review against the smell guide, then fixes by deleting. Use after writing or changing any web page, component, stylesheet, Streamlit or HTML UI, or UI copy; before saying UI work is done or opening a PR that touches UI; when reviewing a UI PR; when someone asks for a design or slop audit; and on the advisor's periodic UI audit.
---

# ui-smells

AI models fill a UI with the same decorations: a tiny uppercase label above every heading, a pulsing green "Live" dot on a page that never changes, an indigo gradient, a glowing blob, a sentence explaining what a button already says. Each one is an "unmotivated camera move": it is there to look like software, not to help the person using it. This skill finds them and takes them out.

It comes from Taylor Finley's public-domain guide "LLM UI Smells & How to Avoid Them" (the copy in `upstream/`), which Simon Willison ran on one of his projects and said "caught a couple I had missed". @liamjohnston.ai's reel (Dec 2026) shows the move: type the gist link into Claude and have it audit the page against the guide ("audit for these" is Simon Willison's wording; the reel's audio wasn't heard). This skill adds what the reel and the guide don't have: a scanner with 41 checks, tests, a hook that flags smells as you write (in repos whose house rules allow it), the four smells the author wrote and later cut, and the best additions from the Hacker News thread. Provenance is in SOURCE.md; the full guide with fixes is in `reference/smells.md`.

## The one rule

If a design choice only exists to show that someone knew how to make it, delete it. Every animation, badge, border, gradient and line of copy has to tell the person what the thing does, where they are, what state it is in, or what to do next.

## When to run it

| Moment | What to run |
|---|---|
| You just edited a UI file | Nothing, where the repo has the hook: it scans that file and tells you. Fix what it reports before moving on. In a repo with no hook (the reason is in its ignore file), run `scan.py PATH` on the file yourself. |
| You are about to say UI work is done, or open a PR that touches UI | Steps 1 to 5 below on the changed files (`--changed origin/HEAD`). |
| Reviewing someone's UI PR | Steps 1 and 2, and leave findings as review comments. |
| Asked for a design audit, or the advisor's periodic run | Steps 1 to 6 on the whole repo, and write the report. |
| Starting a new UI from scratch | Don't feed the smell list to the generator. Describe what you want in positive terms (a real product, a real look, the brand colours), build it, then audit in a fresh context. A ban list alone makes the model swap to the next default. |

## The audit

1. **Scan.** From the repo root:
   ```bash
   python3 .claude/skills/ui-smells/scripts/scan.py --changed origin/HEAD   # or no flag for the whole repo
   ```
   It prints `file:line: [S<n> rule] message` and the line. These are candidates, not verdicts. Hints (marked `(hint)`) are weaker signals.
2. **Read with fresh eyes.** Open each screen the change touches (the files, and the rendered page if you can run it). Read `reference/smells.md` in full, then judge every candidate and look for the smells a regex can't see: copy that restates the button, a status line about the server's state, machinery in front of a value, cards in cards, a dashboard with too many panels. If you can start a subagent, give it the files and `reference/smells.md` with no other context, so it judges what a stranger sees, not what you meant.
3. **Fix by deleting.** The usual fix is removal: drop the eyebrow, the badge, the glow, the sentence. Replace only where something must stay (an emoji icon becomes the app's icon set, a purple becomes the brand colour). Never change what the app does.
4. **String audit.** For every visible string on the touched screens, ask: would the person lose anything if it were gone? Keep it only if it is about their task, in their words, said once, and (for a button) a verb phrase that keeps its label when disabled. Once you find one smell, look for more of the same kind on that screen.
5. **Look at it at real size.** Render the page (or take a screenshot) at phone and desktop width and check that nothing broke and nothing new looks like decoration. Run the scanner again.
6. **Report** (audits and periodic runs only):
   ```
   UI smells audit, <repo>, <date>, scanner <version>
   Scanner: <N> smell candidates, <N> hints across <N> files (by smell: ...)
   Confirmed: <N>. Waived: <N>. False alarms: <N>.
   Top fixes (highest impact first, at most 8): file:line, smell, what to delete or change
   Left alone on purpose: what and why
   Trend: candidates now vs last report
   ```
   End with the single change that would remove the most noise.

## When a smell is fine

The brief, the brand guide or the owner's word overrides every check. A pulsing dot is right while an upload is in progress. "Runs in your browser" is right on a privacy tool people chose for that reason, said once. Monospace is right for real terminal output, IDs and code. A serif is right for a literary magazine. Mark a deliberate case where it lives so the next scan stays quiet:

```tsx
{/* ui-smells-ok: pulse-dot shows a real upload in progress */}
```

Put whole folders the person never sees (design prototypes, generated files, admin tools, other skills' demos) in `.ui-smells-ignore` at the repo root (or `.claude/ui-smells-ignore`), one glob per line. Tests and fixtures are skipped by default; pass a file by name to scan it anyway. Hints are not reported inside `components/ui/` (shadcn primitives), and `animate-pulse` on loading skeletons is left alone.

## Scanner reference

| Flag | Does |
|---|---|
| `PATH ...` | scan these files or folders (default: the repo) |
| `--changed REF` | only files changed against a git ref |
| `--strict` | exit 1 if any smell-level candidate (for CI) |
| `--no-hints` | hide hints |
| `--json` | machine-readable output |
| `--list-rules` | print all 41 checks |
| `--hook` | Claude Code PostToolUse mode: reads the hook JSON on stdin, scans the one edited file, adds findings to the model's context, never blocks, fails open |

It reads HTML, JSX/TSX, Vue, Svelte, Astro, MDX, CSS/SCSS, Swift, server templates, Rust files with a `view!`, `html!` or `rsx!` macro (Leptos, Yew, Dioxus), and JS/TS/Python files that build UI (Streamlit, Gradio, HTML strings). Python 3.8+, standard library only, no network.

Comments: it skips comment lines, block and HTML comments, trailing Python `#` notes, inline `/* */` notes and trailing ` // ` notes. In JSX, text after `//` inside markup is rendered, so it is still read. The read-through has to catch what it can't see: copy that repeats a button, a dead control with no handler, two footers, a scaffold page title, invented numbers typed as plain text, and anything built across several lines (a `className` on a different line from its `<Link>`). The first audits found their biggest problems here, not in the scanner's list.

## Add it to a repo

1. Run `python3 scripts/install.py --repo PATH` from this folder (add `--ignore 'docs/design/'` for folders people never see). It copies the skill without the reel screenshots, adds the routing row to the skill guide, the Prove step and Periodic UI audit section to the coordinator, the `ui-smells-advisor` agent, a line in the existing advisor, and the PostToolUse hook. Each edit is skipped if it's already there. If the repo's own tests pin its hook list (localgranola does), or builds `.claude/settings.json` from a kit (aiengineerhq does), pass `--no-hook 'reason'` instead: the reason goes in the ignore file, and the coordinator and advisor still run the scan.
2. With no installer, do the same by hand from `templates/` and `hooks/settings-snippet.json`.
3. Write the first audit to `ui-smells-audit.md` beside the skill guide (`docs/agents/` in most repos); the advisor compares against it.
4. Run `python3 .claude/skills/ui-smells/scripts/check.py --repo .` until it passes.

## Verify

```bash
python3 scripts/check.py            # the skill: recall, coverage, precision, hook, speed, manifest
python3 scripts/check.py --repo .   # also the repo wiring, run from a repo root
```

Bar (ambition-verify): 100% of planted smells found across 41 checks, 0 findings on the clean near-miss fixtures, the hook silent on clean files and fail-open on bad input, a full-repo scan under 5 seconds, and app behaviour unchanged. On real code: at least 70% of smell-level candidates confirmed by the advisor's read-through (1.0.0 measured about 52% in aiengineerhq, 64% in pptmaker, 96% in fini-ai). Kill date: Jan 17, 2027. If after three rounds of tuning a check still produces more false alarms than real finds in the periodic reports, demote it to a hint or delete it. Real-repo baselines are in `proof/baseline.md`.

## How this relates to other skills

- **craft-transitions** adds motion that means something; this skill removes motion that doesn't. Its CSS and JS pass this scanner with no findings; its demo page uses a 🔍 emoji for the search toggle, which an app should swap for its own icon.
- **humanize** and pstack's **unslop** fix prose. Use them on long UI copy (empty states, onboarding, emails); this skill covers labels, badges and layout.
- **ambition-verify** sets the bar format above.
