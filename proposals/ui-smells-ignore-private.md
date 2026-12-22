# Proposal: keep ui-smells out of private/ and runs/

Status: applied 2026-12-18 at the owner's yes (`private/` and `runs/`). One more line is proposed below.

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

## After applying (2026-12-18)

- With `.ui-smells-ignore` holding `private/` and `runs/`, the walk covers 811 files in 0.01 s, but
  `check.py --repo .` still times out at 60 s.
- The cause now is the gitignored `models/` folder: 4.0 GB of embedder weights. `scan()` reads every walked
  file whole before it checks the extension, so it reads 4 GB of binary as text.
- Measured with a third line, `models/`, added for the test and then taken out again: the whole-repo scan takes
  0.67 s and reports `ui-smells 1.1.2: 6 UI files, 0 smell candidates, 0 hints`.
- Proposed: add `models/` to `.ui-smells-ignore`. Not applied: the owner's yes covered `private/` and `runs/`.
- A second scanner fix to send upstream: check `is_ui_file` on the extension before reading the file, so a
  binary file is never read.
