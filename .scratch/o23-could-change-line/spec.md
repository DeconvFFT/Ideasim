# O23: say under each failed framing or order test whether its shift could change a conclusion

Status: ready-for-agent

## The ask

On 2026-12-17 the owner answered "yes, go with both" to: "Do you want me to add a 'could this change the ranking'
line to each failed control in the report and keep t as the gate?" The t interval alone keeps deciding pass or fail
(O22). The line makes a failed control's meaning legible before M6 without loosening any gate.

Background: `notes/control_rules.md`, sections "Margin rules measured (O23, 2026-12-16)" and "The t interval on the
mock and the real seeds"; `notes/open-items.md`, row O23.

## Requirements

1. Gate unchanged. Every control's `passed`, the run's `control_passed`, its flags and its status are identical to
   base 0752150 on every input. Shown by one differential command that exits non-zero on any mismatch, over mock runs
   (honest, biased, and runs with a gap that is not clear) and the three real seeds, each as saved and with its t
   tests.
2. One entry per failed `framing_flip` or `order_wording` test in report.json (a structured record, outside
   `controls`), and one line for it in report.md's Controls section. The line names its control, test and target,
   and gives the shift, the far bound of its interval with the level, the size at which the nearest conclusion
   changes, the answer (yes or no) and which conclusion that is. A "no" says the control still fails.
3. Conclusions counted are the report's own statements: (a) two offers swap ranks, at half their gap; (b) whether a
   gap is clear changes, in either direction, at half the distance from the nearer end of its 95% interval to 0;
   (c) an offer's verdict against the known-good or known-bad median changes, at its distance from that median. So
   a pair's limit is min(|d|, |lo|, |hi|) / 2 for every gap, clear or not, with `clear` read from the report. A
   reference probe stands in for every offer: the nearest limit of any offer counts. When the nearest conclusion is a
   change of clarity and the ranks would still hold at the far bound, the line says so: the ranks would swap only at
   the larger size. Opposite shifts on the two offers of a pair (the halving) are the worst case under "never a false
   no"; the notes say why.
4. The answer is decided on the numbers the line prints (2 decimals), so it never reads "no" beside equal-looking
   numbers.
5. Never a false "no": tested against an independent brute-force reading that includes "a clear gap stays clear",
   and, for the real seeds, by re-running report.build's paired comparison on the saved answers with the shifted
   scores.
6. The writer receives byte for byte what it did before. The two judges receive the new lines in report.md. The
   notes state what this does to recorded replays (C24).
7. One source of truth: the margin arithmetic lives in `src/ideasim/impact.py`; `scripts/control_rules_experiment.py`
   calls it and keeps O23's measured rule (clear pairs, half the gap) through an argument, and its existing tests pass
   unedited.
8. No existing test is edited or deleted. New tests fail on base 0752150 and catch these mutants: `>=` changed to
   `>`; the probe no longer taking the smallest limit; the far bound taken from the wrong end; a gap that is not
   clear ignored; a clear gap becoming not clear ignored.
9. Real seeds (evidence under `notes/evidence/`, with O23's measured answer beside each): seed 0 has no line;
   seed 1 own framing on self-serve "no"; seed 1 order on the probe "yes"; seed 2 own framing on self-serve "yes"
   (O23 measured "no": the lead stops being clear at about 0.27, the ranks swap only at 0.34, and the far bound is
   0.29); seed 2 order on self-serve "yes".
10. The owner's page (`web.py`) shows the line readably; `web.render_markdown` flattens nested bullets.
11. Notes: a section in `notes/control_rules.md`; the O23 row in `notes/open-items.md`; an entry in
    `notes/progress.md`; open items for what the line does not cover (a shift that varies by persona; the
    one-sided reading; how often "no" appears by persona count and bias size; arm-level and segment statements); and
    C26 if reproduced: `judge.trace` blocks a report whose finding has a negative interval bound (pre-existing, seen
    on base by the arena's candidate 1).

## Out of scope

Any change to what passes or fails a control; telling the writer; fixing C26 (it gets its own change).
