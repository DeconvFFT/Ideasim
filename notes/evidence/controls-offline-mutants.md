# Mutants of scripts/controls_offline.py (2026-12-15)

Each line is one deliberate break of the script, made with sed, then `pytest -x tests/test_controls_offline.py`;
"caught" means a test failed. The script was restored after each, and checked byte for byte at the end.

```
caught: diff against base
caught: framing alpha not split
caught: order alpha not split
caught: offsets swapped
caught: one-sided pass
caught: unscored rows kept
caught: duplicates allowed
caught: exit 0 always
restored
```

The sed lines, in order:

```
sed -i 's/other\[i\] - rerun\[i\]/other[i] - scores[(target, "ref" if target.startswith("ref:") else "base")][i]/' $f; run "diff against base"
sed -i 's|0.05 / (2 \* len(targets))|0.05|' $f; run "framing alpha not split"
sed -i 's|0.05 / len(targets)|0.05|' $f; run "order alpha not split"
sed -i 's/FRAMING_OFFSET, ORDER_OFFSET = 211, 307/FRAMING_OFFSET, ORDER_OFFSET = 307, 211/' $f; run "offsets swapped"
sed -i 's/lo <= 0 <= hi/lo <= 0/' $f; run "one-sided pass"
sed -i 's/        if row\["score"\] is None:/        if False:/' $f; run "unscored rows kept"
sed -i 's/            raise ValueError(f"more than one/            pass  # (f"more than one/' $f; run "duplicates allowed"
sed -i 's/return 0 if passed else 1/return 0/' $f; run "exit 0 always"
```
