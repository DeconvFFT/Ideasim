# Patrol routine prompts

<!-- Template from ambition-verify. Paste one of these as a scheduled routine (/schedule) or Desktop scheduled task. Each prompt is self-contained: the routine sees nothing from this conversation [G-167]. Routines never merge [G-195]. -->

## Base patrol

```
Repo: <repo>. Branch off <default branch>; never push to it.
Scope: <the one area this patrol owns, smallest that is useful> [G-167].
Do: <the chore>.
Verify: run `<Verify command>` (or `bash .claude/skills/ambition-verify/check.sh --run`) before and after; a missing result is a fail.
Evidence: paste the Verify log tail into the PR under Testing, using .github/pull_request_template.md.
Frozen: don't edit tests, CI, lint rules, verify scripts or rule files.
Time: stop after <N> minutes or <M> turns, whichever is first.
Stop clause: if <condition>, open at most one draft PR. Otherwise stop.
```

When its PR can't be merged, add what Claude lacked to this prompt or the repo setup before the next run [G-167].

## Docs drift (daily)

```
Compare the docs in <docs paths> with what merged to <default branch> since <last run, or 24 hours ago>. Where a doc no longer matches the code, fix the doc and run every changed example against the running service. Open at most one draft PR, judged by Verify like any change. Otherwise stop.
```
[G-393]

## IMPOSSIBLE.md rerun (when a new model ships)

```
Read IMPOSSIBLE.md. For each open entry, rerun its prompt with the new model ID and effort, with a better input and a better check where you can. Record the result under Reruns. Move an entry to Done only if its failing check now passes. Also rerun one or two working-but-slow components with "rewrite this" and measure them. Open at most one draft PR. Otherwise stop.
```
[G-042] [G-041]

## Weekly summary

```
From git history on <default branch> for the last 7 days and the month to date, report: reverts per 1,000 merged changes (fix-forwards separately), the alarm threshold <value> and whether it was crossed, and every experiment whose kill date passed without a keep, kill or scale decision. Post the summary <where>. Change no files.
```
[G-198] [G-188] [G-189]

## Metric regression check

```
Run `<metric command>` on <default branch>. If the result is worse than <baseline> by more than <threshold>, open a draft PR or an issue with the numbers and the commits since the last good run (use git bisect with the metric as the probe). Never merge. Otherwise stop.
```
[G-195] [G-387]

## Kill date (one-off)

```
On <date>: read the bar in <NOTES.md or plan path>. Run `<metric command>`. Report continue, kill or scale with the numbers, and what was learned. Change no files.
```
[G-168] [G-248]
