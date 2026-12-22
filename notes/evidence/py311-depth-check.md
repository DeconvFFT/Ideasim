# Python 3.11 depth check (2026-12-15)

The last reviewer found that on Python 3.11 (allowed by `pyproject.toml`), json's nesting limit counts call frames, so
the `--local` taint (one frame deeper than `run.py`) could fail to parse a reply the run kept, at one exact depth.
`gateway.MAX_JSON_DEPTH` (100) now caps every reply parser far below that limit. This script mirrors the reviewer's
case; it was run with `/usr/bin/python3.11 -I` and `PYTHONPATH=<tree>/src`.

Output on 146a9b6 (before the cap) and on the commit that adds it:

```
old: 3.11.18 cases: 183 leaks: 6 [(5, 982, 'Nah982.'), (5, 982, 'Dear982!'), (10, 977, 'Nah977.'), (10, 977, 'Dear977!')]
new: 3.11.18 cases: 183 leaks: 0 []
```

Script:

```python
"""Python 3.11: does the --local taint fingerprint every value the run keeps, at the depths where json's limit sits?
Mirrors the reviewer's case: a reply with a brace nested too deep, then a fenced object nested `d` levels, parsed by
the run at one stack depth and by the taint one frame deeper (both in a worker thread)."""
import json, sys, threading
from ideasim import gateway as g, plan as plan_mod

def at_depth(k, fn):
    return fn() if k == 0 else at_depth(k - 1, fn)

def reply(d):
    return ('{"x": ' + '[' * 3000 + '\n```json\n{"q_intent": "Nah%d.", "q_objection": "Dear%d!", "pad": ' % (d, d)
            + '[' * d + ']' * d + '}\n```')

leaks, kept_n = [], 0
def work():
    global kept_n
    for base in (5, 10, 20):
        for d in list(range(90, 111)) + list(range(960, 1000)):
            text = reply(d)
            try:
                kept = at_depth(base, lambda: plan_mod.extract_json(text))
                vals = [v for v in kept.values() if isinstance(v, str)]
            except plan_mod.PlanError:
                vals = [text]  # the run keeps the whole reply
            kept_n += 1
            taint = g.PersonaTaint()
            at_depth(base + 1, lambda: taint.add_answer(text))
            for v in vals:
                if taint.scrub(json.dumps({"text": v}))[1] == 0:
                    leaks.append((base, d, v[:12]))
t = threading.Thread(target=work); t.start(); t.join()
print(sys.version.split()[0], "cases:", kept_n, "leaks:", len(leaks), leaks[:4])
```
