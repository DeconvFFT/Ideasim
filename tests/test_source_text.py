"""No bidirectional-control character in a source file: one was written into a test literally instead of as an
escape, where it makes an editor or a diff show the line in a misleading order (the "Trojan Source" pattern).

Text that needs such a character writes it as an escape, such as "\\u202e"."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIDI = {0x061C, 0x200E, 0x200F, *range(0x202A, 0x202F), *range(0x2066, 0x206A)}
SUFFIXES = (".py", ".sh", ".tla", ".cfg", ".toml", ".js", ".html", ".css")


def bidi_controls(root: Path = ROOT) -> list[str]:
    found = []
    for top in ("src", "scripts", "tests", "specs"):
        for f in sorted((root / top).rglob("*")):
            if f.suffix in SUFFIXES and f.is_file() and "__pycache__" not in f.parts:
                for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                    bad = sorted({f"U+{ord(c):04X}" for c in line if ord(c) in BIDI})
                    if bad:
                        found.append(f"{f.relative_to(root).as_posix()}:{n} {' '.join(bad)}")
    return found


def test_no_source_file_holds_a_bidirectional_control_character():
    assert bidi_controls() == []


def test_the_check_finds_a_literal_override_and_ignores_its_escape(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "t.py").write_text(f'a = "x{chr(0x202E)}y"\nb = "x\\u202ey"\n', encoding="utf-8")
    assert bidi_controls(tmp_path) == ["tests/t.py:1 U+202E"]
