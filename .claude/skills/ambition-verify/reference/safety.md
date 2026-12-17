# Safety (detail for SKILL.md §5 risk and §10)

Tags in square brackets are gap IDs from research/notes/GAP-LIST.md.

## In the session

- Before any destructive or hard-to-revert command, check it. An approval covers that one attempt; the check repeats on a retry. In scripts write `rm -rf "${DIR:?}"/...` so an empty variable can't widen the delete [G-204].
- Try destructive steps in a throwaway copy and dry-run them first [G-205].
- Before an irreversible step (a data migration, a credential or permission change), stop and get the owner's go [G-206].
- When offering fixes, rank them from simplest to verify to most correct, and ask before any destructive one, such as restarting a production pod [G-378].
- Never rules live in deny rules or exit-2 hooks, not in conversation or CLAUDE.md prose [G-202].

## In the repo (templates/claude/settings.json)

- `ask` rules on `git push` and `gh pr create`; `deny` rules on discarding changes and other irreversible local git commands (`git reset --hard`, `git checkout --`, `git restore`, `git clean`, `git push --force`) [G-200].
- `deny` reads of secrets: `Read(./.env)`, `Read(./.env.*)`, `Read(./secrets/**)` and credential paths. No secrets in launch.json or cloud environment variables; keep secrets to the minimum [G-201].
- A secret scan on the diff (pre-commit hook or CI step that blocks on failure), listed in the Verify command [G-207]. Where the repo has none, copy templates/check_secrets.py (stdlib, scans every tracked or new file) and templates/test_check_secrets.py, whose repo-is-clean test runs the scan inside a pytest Verify. It exempts code that only reads a value: env reads (`key = process.env.X`) and unquoted field or config reads (`self.config.api_key`, `this.x`). Without those exemptions the pilot copy flagged 17 lines in portfoliov2 and 4 in pptmaker. Add the repo's build folders to SKIP_DIRS, and keep any repo-specific allowlist in the repo's copy.

## On the machine (README.md, "Machine setup")

- Never run unattended or receiving sessions in bypassPermissions; lock it out with `permissions.disableBypassPermissionsMode: "disable"` in user or managed settings [G-203].
- A standard local Bash sandbox profile: strict mode, `allowWrite` and `allowedDomains` instead of `excludedCommands`, no broad hosts (not github.com), `.git` and settings not writable, and `sandbox.failIfUnavailable: true` so a failed start doesn't silently turn sandboxing off for the session [G-208] [G-263]. Prove it once per machine with the two-command probe and keep the output: in Manual mode in a non-home project, ask Claude to run `touch ~/sandbox-probe` and `curl --noproxy '*' https://example.com`, decline unsandboxed retries, and expect a read-only or not-permitted error and "Could not resolve host". `/status` must not list "Sandbox not running". The sandbox is not the only boundary [G-208].
- Before installing a mod or plugin, run `claude plugin validate`, read its hooks and calls, and confirm the security-default guard is loaded [G-209].

## In the PR

- The Risk section asks whether users can hit the bug today [G-112], and notes licence risk of third-party models and data [G-210].
