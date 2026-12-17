---
name: verify
description: Run and drive this repo's real app to prove a change works, and report only what was seen. Use it aggressively, whenever code that users, callers or data touch has changed, before calling any such change done or opening a PR.
---
<!-- Template from ambition-verify. Copy to .claude/skills/verify/SKILL.md; the folder and name must be exactly "verify" [G-051]; at the repo root it replaces the bundled /verify, so /verify and other agents follow these steps. Fill in every <angle-bracket> field, delete sections that don't apply, then stress-test the skill until it runs fast and gives the same answer twice [G-051]. Never set disable-model-invocation on this skill [G-145]. -->

# Verify <app>

Tools: <the MCP server, shell commands, or browser driver this repo uses>. Pick the most precise one: an MCP server, then the shell, then a browser for web apps. Computer use only for native apps and simulators, and never in `-p` or parallel worktrees [G-261]. Default browser driver: <launch.json browser pane or Chrome for Testing>; Claude in Chrome only when the check needs the owner's signed-in identity [G-075]. These are the tools, not a script: reach states nobody wrote down when the change needs them [G-390].

## 1. Start from clean [G-051]

- Build the artifact users get: <production build or packaged CLI command>, not only the dev server [G-361].
- Start what it needs: <services, ports (read PORT, one per worktree), database>. If startup can outlast the Bash tool's 2-minute default, the repo sets BASH_DEFAULT_TIMEOUT_MS [G-064].
- Health check: <URL or command and its expected output>.
- If the check uses an MCP server, save `claude mcp list` output first; a server that didn't connect means no result [G-314].

## 2. Unblock [G-391]

- Test identity: <test user or token, and how to get it; never the owner's real credentials>.
- State setup: <script and parameters, for example `scripts/seed.sh --items 50 --user test`>. Call it with other values when the change needs a state nobody scripted.
- Seeded or example data: check every date-windowed view against today's date [G-340].

## 3. Exercise the change

- Feature map, the grading rubric for end-to-end checks [G-052]:

  | User path | Steps or shortcut | Selector or command | Expected result |
  |---|---|---|---|
  | <path> | <steps> | <selector> | <result> |

- At each step, assert real state in code (API response, stored row, file on disk), not only screenshots, and check the end state [G-354].
- For a CLI or TUI, drive it through tmux: `tmux new -d -s v '<cmd>'`, `tmux send-keys -t v '<keys>' Enter`, `tmux capture-pane -pt v` [G-355].
- For a service: hit the route, then read the DB rows and log lines the change should produce [G-389].
- Send at least one bad input as well as a good one, and quote the real output of each [G-365].
- In a browser, ask for console errors by pattern: <pattern, for example `Error|Uncaught|Failed to load`> [G-076].
- User-facing floor: mobile width, visible keyboard focus, reduced motion [G-062].

## 4. Evidence and report

- Screenshot before and after; on failure, the step trace, a screenshot and the step that failed [G-244].
- Results as a matrix: each mode or user path against each metric [G-243].
- Strip secrets, tokens and personal data from logs and screenshots before quoting them [G-070].
- Report only what you saw. A step you couldn't run is "not run" with the reason, never a pass [G-051].

## When you hit a blocker

Find a way past it, then update this skill so the next run doesn't hit it. That update goes in its own PR, or under "Checks this PR edits"; it is never made so the change under test can pass (tension T24) [G-390].
