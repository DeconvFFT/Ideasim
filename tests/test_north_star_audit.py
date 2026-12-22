"""scripts/north_star_audit.py stays in step with the source and the plan: each line it breaks is there once, each test
it names exists, every phrase of the done-predicate is answered, and a test that dies on the way to its assertion does
not count as proof. The audit itself runs by hand (about ten minutes)."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import north_star_audit as audit

TESTS = audit.ROOT / "tests"
JOINING = {"and", "with", "a", "backtest", "harness"}  # what is left of the predicate once its phrases are taken out


def _predicate() -> str:
    text = (audit.ROOT / "PLAN.md").read_text().split("## Done-predicate")[1].split("\n## ")[0].split("\n", 1)[1]
    return " ".join(re.sub(r"^- (?=M\d:)", "", text.split("\nStop before M6")[0], flags=re.M).split())


@pytest.mark.parametrize("clause", audit.CLAUSES, ids=lambda c: f"{c.mile}: {c.part}: {c.what}")
def test_the_line_to_break_occurs_once_and_the_named_test_exists(clause):
    assert clause.old != clause.new
    assert (audit.ROOT / "src" / "ideasim" / clause.module).read_text().count(clause.old) == 1
    file, _, name = clause.test.partition("::")
    assert re.search(rf"^def {name}\(", (TESTS / file).read_text(), re.M) if name else (TESTS / file).exists()


def _unanswered(predicate: str, parts) -> set[str]:
    """The words of the done-predicate that no phrase covers."""
    for part in sorted(parts, key=len, reverse=True):
        assert part in predicate, f"not PLAN.md's words: {part!r}"
        predicate = predicate.replace(part, " ")
    return set(re.findall(r"[A-Za-z][\w%'-]*", re.sub(r"\bM\d:", " ", predicate))) - JOINING


def test_every_phrase_of_the_done_predicate_is_answered():
    parts = {c.part for c in audit.CLAUSES} | set(audit.OTHER_PROOF)
    assert _unanswered(_predicate(), parts) == set()


def test_leaving_out_any_phrase_is_noticed():
    parts = {c.part for c in audit.CLAUSES} | set(audit.OTHER_PROOF)
    assert [p for p in parts if not _unanswered(_predicate(), parts - {p})] == []


CLAUSE = audit.Clause("M9", "a part", "what", "m.py", "a", "b", "test_x.py::test_x", "0.0 == 0.5")


@pytest.mark.parametrize("out, proves", [
    ("E       assert 0.0 == 0.5\nFAILED tests/test_x.py::test_x - assert", True),
    ("E       KeyError: 'claude-latest'\nFAILED tests/test_x.py::test_x - KeyError", False),
    ("E       assert 0.0 == 0.5\nFAILED tests/test_x.py::test_another - assert", False),
    ("1 passed", False),
])
def test_only_the_named_test_failing_on_its_own_words_is_proof(out, proves):
    assert audit.red_for_the_reason(out, CLAUSE)[0] is proves
