"""No new source line over 120 characters: long lines were found and fixed by hand twice, so a check holds it now.

Lines already longer are counted per file in KNOWN. The count must match exactly: a file that gains a long line
fails, and a file that loses one fails until its count here is lowered, so KNOWN only shrinks."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIMIT = 120
KNOWN = {
    "scripts/check.sh": 1,
    "scripts/control_rules_experiment.py": 2,
    "scripts/smoke_cli.sh": 2,
    "scripts/ssr_lab.py": 8,
    "src/ideasim/backtest.py": 3,
    "src/ideasim/dream.py": 2,
    "src/ideasim/judge.py": 4,
    "src/ideasim/report.py": 1,
    "src/ideasim/sim.py": 1,
    "tests/test_dream.py": 14,
    "tests/test_dream_gate_model.py": 2,
    "tests/test_embedder.py": 1,
    "tests/test_gateway.py": 1,
    "tests/test_harness.py": 2,
    "tests/test_judge.py": 2,
    "tests/test_memory.py": 2,
    "tests/test_scorer_gate.py": 1,
    "tests/test_web.py": 2,
}


def long_lines(root: Path = ROOT) -> dict[str, int]:
    out = {}
    for top in ("src", "scripts", "tests"):
        for f in sorted((root / top).rglob("*")):
            if f.suffix in (".py", ".sh") and "__pycache__" not in f.parts:
                n = sum(len(line) > LIMIT for line in f.read_text(encoding="utf-8").splitlines())
                if n:
                    out[f.relative_to(root).as_posix()] = n
    return out


def test_no_source_file_gains_or_keeps_an_uncounted_line_over_120_characters():
    found = long_lines()
    assert found == KNOWN, {f: (KNOWN.get(f, 0), found.get(f, 0)) for f in set(found) | set(KNOWN)
                            if KNOWN.get(f, 0) != found.get(f, 0)}


def test_the_check_sees_a_new_long_line(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("x = 1\n" + "#" * (LIMIT + 1) + "\n" + "#" * LIMIT + "\n")
    assert long_lines(tmp_path) == {"src/a.py": 1}
