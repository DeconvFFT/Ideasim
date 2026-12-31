"""scripts/planner_probe.py: the planner-only measurement of owner decision O20. Only the Claude call is mocked."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import planner_probe as pp  # noqa: E402


def rows(old, new):
    return ([{"task": "old", "seed": i, "blockers": b, "caveats": []} for i, b in enumerate(old)]
            + [{"task": "new", "seed": i, "blockers": b, "caveats": ["a limit"]} for i, b in enumerate(new)])


@pytest.mark.parametrize("old, new, passed", [
    ([["x"], ["y"], ["z"]], [[], [], []], True),
    ([["x"], [], ["z"]], [[], [], []], False),     # one old seed without a blocker
    ([["x"], ["y"], ["z"]], [[], ["w"], []], False),  # one blocker on the task the model check runs
])
def test_the_pass_rule_needs_a_blocker_on_every_old_seed_and_none_on_the_new_task(old, new, passed):
    assert pp.verdict(rows(old, new))["passed"] is passed


def test_a_mock_run_probes_both_inputs_per_seed_and_fails_the_rule_when_the_old_fixture_gives_no_blocker(tmp_path):
    assert pp.main([str(tmp_path), "--backend", "mock", "--seeds", "0", "1"]) == 1  # the mock planner names none
    res = json.loads((tmp_path / "planner_probe.json").read_text())
    assert sorted((r["task"], r["seed"]) for r in res["rows"]) == [("new", 0), ("new", 1), ("old", 0), ("old", 1)]
    assert all(set(r) == {"task", "seed", "blockers", "caveats"} for r in res["rows"])
    assert (res["old_all_blocked"], res["new_none_blocked"], res["passed"]) == (False, True, False)
    assert len((tmp_path / "planner.cost.jsonl").read_text().splitlines()) == 4
