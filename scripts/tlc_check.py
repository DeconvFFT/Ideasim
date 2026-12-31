#!/usr/bin/env python3
"""Run TLC on specs/dream_gate.tla, then on each mutation of it, and check every verdict.

The spec passes only if TLC finds no error with every mutation switch off, and each switch, turned on alone in a
copy of the config, makes TLC report the property named next to it in dream_gate.tla. A mutant that TLC does not
catch means the property is too weak to trust, so it fails this check too.

The jar is not in the repo: set TLA2TOOLS_JAR, or put it at ~/tools/tla/tla2tools.jar. Exit 0 when every verdict is
as expected, 1 when any is not, 2 when TLC or the jar cannot be found. TLC's own output for each run goes to
--out (default: a temporary folder), and its path is printed.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "specs" / "dream_gate.tla"
CFG = ROOT / "specs" / "dream_gate.cfg"
DEFAULT_JAR = Path.home() / "tools" / "tla" / "tla2tools.jar"
CLEAN = "Model checking completed. No error has been found."

# (switches turned on, properties TLC must report). The pairing is the one dream_gate.tla states next to each switch.
MUTANTS = [
    ({"DreamAppliesGated"}, {"NoApplyWithoutApproval"}),
    ({"ApproveIgnoresPrecondition"}, {"NoStaleApply"}),
    ({"ApproveTwice"}, {"TerminalStable"}),
    ({"ApproveTwice", "ApproveIgnoresPrecondition"}, {"ApplyAtMostOnce"}),
    ({"RejectAfterApply"}, {"TerminalStable"}),
    ({"AutoTouchesGated"}, {"GatedChangesApproved"}),
    ({"ReopenStale"}, {"TerminalStable"}),
]


def config_with(on: set[str]) -> str:
    text = CFG.read_text()
    for name in on:
        text, n = re.subn(rf"(\b{name}\s*=\s*)FALSE\b", r"\1TRUE", text)
        if n != 1:
            raise SystemExit(f"switch {name} not found exactly once in {CFG}")
    return text


def run_tlc(jar: Path, cfg_text: str, work: Path, label: str, continue_after: bool) -> tuple[str, Path]:
    run = work / label
    run.mkdir(parents=True)
    shutil.copy(SPEC, run / SPEC.name)
    (run / "dream_gate.cfg").write_text(cfg_text)
    cmd = ["java", "-XX:+UseParallelGC", "-cp", str(jar), "tlc2.TLC", "-workers", "auto",
           "-metadir", str(run / "states"), "-config", "dream_gate.cfg", SPEC.name]
    if continue_after:
        cmd.insert(cmd.index("-config"), "-continue")
    p = subprocess.run(cmd, cwd=run, capture_output=True, text=True, timeout=1800)
    out = p.stdout + p.stderr
    (run / "tlc.out").write_text(out)
    return out, run / "tlc.out"


def reported(out: str) -> set[str]:
    names = set()
    for line in out.splitlines():
        m = re.match(r"Error: (?:Invariant|Action property) (\w+) is violated", line)
        if m:
            names.add(m.group(1))
        elif "Temporal properties were violated" in line:
            names.add("<temporal>")
    return names


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--jar", type=Path, default=Path(os.environ.get("TLA2TOOLS_JAR", DEFAULT_JAR)))
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    if not args.jar.is_file() or shutil.which("java") is None:
        print(f"TLC not available: jar {args.jar} {'found' if args.jar.is_file() else 'missing'}, "
              f"java {'found' if shutil.which('java') else 'missing'}", file=sys.stderr)
        return 2
    work = args.out or Path(tempfile.mkdtemp(prefix="tlc-"))
    work.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(args.jar.read_bytes()).hexdigest()
    print(f"# jar {args.jar} sha256 {digest}")
    print(f"# TLC output under {work}")
    ok = True

    out, path = run_tlc(args.jar, CFG.read_text(), work, "clean", continue_after=False)
    version = next((ln for ln in out.splitlines() if ln.startswith("TLC2 Version")), "TLC2 Version unknown")
    print(f"# {version}")
    states = next((ln for ln in out.splitlines() if "distinct states found" in ln), "")
    clean = CLEAN in out and not reported(out)
    ok &= clean
    print(f"clean spec: {'no error' if clean else 'UNEXPECTED: ' + ', '.join(sorted(reported(out))) or 'no verdict'}"
          f" | {states.strip()} | {path}")

    for on, expect in MUTANTS:
        label = "+".join(sorted(on))
        out, path = run_tlc(args.jar, config_with(on), work, label, continue_after=len(on) > 1)
        got = reported(out)
        hit = expect <= got
        ok &= hit
        print(f"{label}: expected {', '.join(sorted(expect))}; TLC reported {', '.join(sorted(got)) or 'nothing'}"
              f" -> {'caught' if hit else 'NOT CAUGHT'} | {path}")
    print(f"# result: {'every verdict as expected' if ok else 'a verdict differs from the expected one'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
