"""scripts/north_star_audit.py stays in step with the source: each line it breaks is there once, each test it names
exists. The audit itself runs by hand (about five minutes)."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import north_star_audit as audit

TESTS = audit.ROOT / "tests"


@pytest.mark.parametrize("clause", audit.CLAUSES, ids=lambda c: f"{c[0]}: {c[1]}")
def test_the_line_to_break_occurs_once_and_the_named_test_exists(clause):
    _, _, module, old, new, test = clause
    assert old != new and (audit.ROOT / "src" / "ideasim" / module).read_text().count(old) == 1
    file, _, name = test.partition("::")
    assert re.search(rf"^def {name}\(", (TESTS / file).read_text(), re.M) if name else (TESTS / file).exists()


def test_every_milestone_in_the_done_predicate_has_clauses():
    predicate = (audit.ROOT / "PLAN.md").read_text().split("## Done-predicate")[1].split("\n## ")[0]
    assert {c[0] for c in audit.CLAUSES} == set(re.findall(r"^- (M\d):", predicate, re.M))
