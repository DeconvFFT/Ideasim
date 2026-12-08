"""The scorer must clear a bar fixed before the blind set was scored: Spearman >= 0.75 against the blind labels and
level means that rise with the level. A run whose scorer misses it is flagged, never silently trusted."""
import json
from pathlib import Path

from ideasim import report, ssr

BLIND = Path(__file__).parent / "data" / "ssr_blind.jsonl"


class Oracle:
    """Returns the true level: a perfect scorer, to check the gate passes what it should."""
    name = "oracle"

    def __init__(self):
        self.truth = {json.loads(l)["text"]: json.loads(l)["level"] for l in BLIND.read_text().splitlines() if l.strip()}

    def score(self, text):
        return float(self.truth[text])


class Constant:
    name = "constant"

    def score(self, text):
        return 3.0


def test_gate_passes_a_perfect_scorer():
    q = ssr.qualify(Oracle(), BLIND)
    assert q["passed"] is True and q["spearman"] >= 0.99 and q["n"] == 60


def test_gate_fails_a_scorer_that_does_not_rank():
    q = ssr.qualify(Constant(), BLIND)
    assert q["passed"] is False


def test_gate_fails_on_non_increasing_means_even_with_good_spearman(tmp_path):
    rows = [{"level": l, "text": f"t{l}{i}"} for l in range(1, 6) for i in range(3)]
    f = tmp_path / "b.jsonl"
    f.write_text("\n".join(json.dumps(r) for r in rows))

    class Swap:
        name = "swap"

        def score(self, text):
            l = int(text[1])
            return {4: 5.0, 5: 4.0}.get(l, float(l))
    q = ssr.qualify(Swap(), f)
    assert q["spearman"] >= 0.75 and q["passed"] is False


def test_gate_result_is_recorded_and_an_unqualified_scorer_flags_the_report():
    rep = {"controls": {"status": "run", "results": {}}, "judge": {"status": "pass"},
           "scorer_qualification": {"passed": False, "spearman": 0.7}}
    report.finalise(rep)
    assert "scorer not qualified" in " ".join(rep["flags"]) and rep["status"] == "flagged"
    rep["scorer_qualification"] = {"passed": True, "spearman": 0.9}
    report.finalise(rep)
    assert rep["status"] == "ok"


def test_a_run_reports_its_scorer_qualification(tmp_path):
    from test_run import _run  # shared fixture helper
    res, _ = _run(tmp_path)
    q = res.report["scorer_qualification"]
    assert set(q) >= {"passed", "spearman", "level_means", "n", "bar"}
    assert (not q["passed"]) == any("scorer not qualified" in f for f in res.report["flags"])
