# Proposal: keep ui-smells out of private/ and runs/

Status: for the owner. Nothing applied.

## What happens now (2026-12-17, on 782b860)

- `python3 .claude/skills/ui-smells/scripts/check.py --repo .` fails here: its whole-repo scan
  (`scan.py --root . .`) times out after 60 s.
- The cause is the gitignored `private/` folder (8,042 files, 70 MB: the backtest store). `scan.py` walks every
  folder on disk except its SKIP_DIRS and reads each candidate file. The tracked tree alone scans in 0.5 s
  (5 UI files, 0 smell candidates, 0 hints) and `runs/` alone in 0.7 s.
- The same walk is what the scheduled `ui-smells-advisor` runs, so its whole-repo audit reads files under
  `private/` on any checkout that has the store, yours included.

## Proposed change (one new file at the repo root)

`.ui-smells-ignore`:

    # Gitignored data folders, never UI: the backtest store and run output.
    private/
    runs/

Checked against the scanner's own `ignored()`: every file under `private/` and `runs/` is then skipped before
it is read. Nested folders are pruned.

## A scanner bug to send upstream (not urgent)

`walk()` joins the root's relative dir `.` with each name, so a top-level folder reads as `./private`, which no
glob in the ignore file matches. Top-level folders are therefore never pruned: their files are still skipped one
by one, so the scan is correct, only slower. A fix: build the path with `os.path.normpath` before `ignored()`.

## Alternative

Make `scan.py` skip whatever git ignores (`git check-ignore` or `git ls-files` when the root is a git repo). That
fixes every repo at once but changes the skill, so it belongs in the skill's own source.
