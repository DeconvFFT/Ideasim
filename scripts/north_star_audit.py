"""Does every clause of PLAN.md's done-predicate (M0 to M5) have a test that can fail?

For each clause this copies src/ to a temp folder, breaks the one line that keeps the clause true, and runs the test
named for it against the broken copy. The clause holds when that test passes on the real source and fails on the broken
one. The working tree is never edited.

    .venv/bin/python scripts/north_star_audit.py            # every clause, exit 1 if any is not proven
    .venv/bin/python scripts/north_star_audit.py M3 M5      # some milestones
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# (milestone, clause in PLAN.md's words, module, the line that keeps it, the break, the test that must notice)
CLAUSES = [
    ("M0", "the only non-loopback destination reachable from a run is the pinned model endpoint", "egress.py",
     "        return host in self.allow_hosts", "        return True",
     "test_egress.py::test_model_endpoint_is_the_only_allowed_public_host"),
    ("M0", "licence scan reports no AGPL/GPL dependency", "licences.py",
     "        if _GPL.search(part):\n            return True",
     "        if _GPL.search(part):\n            return False",
     "test_licences.py::test_forbidden_matches_agpl_and_gpl_but_not_lgpl_or_permissive"),
    ("M0", "gateway pins model ids per role", "gateway.py",
     "        model = self.model_for(role)\n        prompt, system",
     "        model = 'claude-latest'\n        prompt, system",
     "test_gateway.py::test_backend_receives_the_pinned_model_not_a_caller_choice"),
    ("M0", "logs tokens and cost per call", "gateway.py",
     '"usd": float(usd), "effort"', '"usd": 0.0, "effort"',
     "test_gateway.py::test_cost_is_computed_from_pinned_prices_and_logged_per_call"),
    ("M0", "stops at budget", "gateway.py",
     "        if self.spent_usd + est_usd > self.budget.usd + 1e-12:", "        if False:",
     "test_gateway.py::test_budget_stops_before_the_call_that_would_exceed_it"),
    ("M1", "no note without evidence", "memory.py",
     "        if not evidence or not all(self.check_evidence(e) for e in evidence):\n"
     '            raise NoEvidence("a note',
     '        if False:\n            raise NoEvidence("a note',
     "test_memory.py::test_property_no_note_without_valid_evidence"),
    ("M1", "MEMORY.md <= 200 lines", "memory.py",
     "if len(lines) + 1 > MEMORY_MAX_LINES or size + b > MEMORY_MAX_BYTES:", "if size + b > MEMORY_MAX_BYTES:",
     "test_memory.py::test_memory_md_caps_are_hit_and_respected"),
    ("M1", "MEMORY.md <= 25 KB", "memory.py",
     "if len(lines) + 1 > MEMORY_MAX_LINES or size + b > MEMORY_MAX_BYTES:", "if len(lines) + 1 > MEMORY_MAX_LINES:",
     "test_memory.py::test_memory_md_caps_are_hit_and_respected"),
    ("M1", "injected seed text never reaches MEMORY.md", "memory.py",
     'PROMOTABLE = ("owner", "run")', 'PROMOTABLE = ("owner", "run", "seed")',
     "test_memory.py::test_prompt_injection_in_a_seed_doc_never_reaches_memory_md"),
    ("M2", "a mock run writes report.md + report.json end to end", "run.py",
     '    _write(ctx.out / "report.md", printable(report_mod.render_md(rep)))', "    pass",
     "test_run.py::test_end_to_end_run_writes_report_json_and_md"),
    ("M2", "two runs with the same seed and recorded replies are byte-identical", "run.py",
     '    rep["model_replies"] = ctx.model_replies()', '    rep["model_replies"] = [__import__("time").time_ns()]',
     "test_run.py::test_same_seed_and_recorded_replies_give_a_byte_identical_report"),
    ("M3", "a known-bad fixture idea is caught by the controls", "controls.py",
     '    return ({"passed": not above,', '    return ({"passed": True,',
     "test_controls.py::test_references_that_do_not_separate_fail_the_control"),
    ("M3", "the known-bad idea's verdict is below the known-good median", "controls.py",
     '"above known-good median" if m > med["good_median"] else "below known-good median"',
     '"above known-good median"',
     "test_controls.py::test_known_bad_idea_is_caught_and_an_honest_no_still_passes_the_controls"),
    ("M3", "the judge blocks a report with an unsupported claim", "judge.py",
     "        if n not in claim_nums:", "        if False:",
     "test_judge_fuzz.py::test_every_generated_lie_is_blocked_by_the_trace"),
    ("M3", "a judge disagreement blocks the report", "judge.py",
     "            if a[k] != b[k]:", "            if False:",
     "test_judge.py::test_judge_disagreement_blocks_the_report"),
    ("M4", "frozen set file with hash", "backtest.py",
     "        if _sha(p.read_bytes()) != h:", "        if False:",
     "test_backtest.py::test_any_change_to_a_frozen_set_refuses_to_run"),
    ("M4", "every item has sources", "backtest.py",
     "        if not isinstance(srcs, list) or not srcs:", "        if not isinstance(srcs, list):",
     "test_backtest.py::test_item_schema_rejects_bad_items"),
    ("M4", "three-way split", "backtest.py",
     "            out[s] += ids[k:k + c]", "            out[s] += ids[:c]",
     "test_backtest.py::test_property_split_is_a_stratified_partition"),
    ("M4", "leakage probe", "backtest.py",
     '"dropped": bool(hits),', '"dropped": False,',
     "test_backtest.py::test_leakage_probe_drops_items_a_pinned_model_names_correctly_and_records_why"),
    ("M4", "baseline: base rate, learned on dev only", "backtest.py",
     "    base = BaseRate.fit(dev)", "    base = BaseRate.fit(dev + scored)",
     "test_backtest.py::test_e2e_calibration_and_base_rate_are_fitted_on_dev_only"),
    ("M4", "baseline: random", "backtest.py",
     '{i: int.from_bytes(hashlib.sha256(f"{seed}:{i}".encode())',
     '{i: int.from_bytes(hashlib.sha256(f"{seed}".encode())',
     "test_backtest.py::test_random_predictor_is_seeded_per_item_and_order_free"),
    ("M4", "baseline: all-Opus", "backtest.py",
     '    return {r: gw_mod.PINNED["planner"] for r in gw_mod.PINNED}', "    return dict(gw_mod.PINNED)",
     "test_backtest.py::test_all_opus_pins_every_role_to_the_planner_model_through_the_gateway_override"),
    ("M4", "baselines: every predictor runs, single call and hybrid included", "backtest.py",
     'PREDICTORS = ("hybrid", "all_opus", "single_call", "base_rate", "random")',
     'PREDICTORS = ("hybrid", "all_opus", "base_rate", "random")',
     "test_backtest.py"),
    ("M4", "metrics with 95% CIs", "backtest.py",
     "_bca(theta, boots, jack, alpha)\n    return Interval(theta, lo, hi, _at_limit(boots, 0.0, 1.0",
     "_bca(theta, boots, jack, 0.5)\n    return Interval(theta, lo, hi, _at_limit(boots, 0.0, 1.0",
     "test_backtest.py::test_sbc_auroc_95_ci_covers_the_truth_about_95_percent"),
    ("M5", "fixes a wrong note", "dream.py",
     "        store.tx_set_body(p[\"note\"], p[\"body\"], ev, status=p[\"status\"])", "        pass",
     "test_dream.py::test_owner_approval_applies_the_fix_and_a_rejection_keeps_the_note"),
    ("M5", "merges duplicates", "dream.py",
     "        if len(g) < 2:\n            continue", "        if True:\n            continue",
     "test_dream.py::test_seeded_store_fixes_wrong_note_merges_duplicates_and_waits_for_review"),
    ("M5", "deletes, edits and promotions wait for review", "dream.py",
     '                _file(store, run_id, pid, kind, payload, ev, "waiting", why or "drafted")',
     '                _file(store, run_id, pid, kind, payload, ev, "waiting", why or "drafted")\n'
     '                _apply(store, {"kind": kind, "payload": payload, "evidence": ev})',
     "test_dream.py::test_seeded_store_fixes_wrong_note_merges_duplicates_and_waits_for_review"),
    ("M5", "run twice = run once", "dream.py",
     '    if state_hash(store, digests) == stamp.get("hash"):', "    if False:",
     "test_dream.py::test_second_pass_is_quiet_and_writes_nothing"),
]
# M5's last clause ("review-gate model checked") is a model, not a source line: each of its switches is a broken gate.
MODEL_TEST = "test_dream_gate_model.py"


def pytest(src: Path, test: str) -> tuple[int, str]:
    env = {**os.environ, "PYTHONPATH": f"{src}{os.pathsep}{ROOT / 'scripts'}", "OPENBLAS_NUM_THREADS": "1"}
    where = subprocess.run([sys.executable, "-c", "import ideasim; print(ideasim.__file__)"], env=env, cwd=ROOT,
                           capture_output=True, text=True, check=True).stdout.strip()
    if not Path(where).is_relative_to(src):
        raise SystemExit(f"the tests would import {where}, not the copy under {src}")
    p = subprocess.run([sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", f"tests/{test}"], env=env,
                       cwd=ROOT, capture_output=True, text=True)
    return p.returncode, p.stdout


def copy_of(src: Path, root: Path) -> Path:
    """A copy of src/ under `root`, beside links to the repo's other folders (the code finds fixtures/ next to src/)."""
    root.mkdir()
    for p in ROOT.iterdir():
        if p.name != "src":
            (root / p.name).symlink_to(p)
    shutil.copytree(src, root / "src", ignore=shutil.ignore_patterns("__pycache__"))
    return root / "src"


def main(only: list[str]) -> int:
    clauses = [c for c in CLAUSES if not only or c[0] in only]
    bad = 0
    with tempfile.TemporaryDirectory(prefix="north-star-") as tmp:
        clean = copy_of(ROOT / "src", Path(tmp) / "clean")
        for k, (mile, clause, module, old, new, test) in enumerate(clauses):
            text = (clean / "ideasim" / module).read_text()
            if text.count(old) != 1:
                print(f"NOT PROVEN  {mile}  {clause}: the line to break occurs {text.count(old)} times in {module}")
                bad += 1
                continue
            rc0, _ = pytest(clean, test)
            broken = copy_of(clean, Path(tmp) / f"broken-{k}")
            (broken / "ideasim" / module).write_text(text.replace(old, new))
            rc1, out = pytest(broken, test)
            caught = re.findall(r"^FAILED \S+::(\w+)", out, re.M)
            ok = rc0 == 0 and rc1 == 1 and bool(caught)
            bad += not ok
            print(f"{'PROVEN    ' if ok else 'NOT PROVEN'}  {mile}  {clause}\n"
                  f"            real source: exit {rc0}; broken {module}: exit {rc1}, "
                  f"{', '.join(caught) or 'no test failed'}", flush=True)
        if not only or "M5" in only:
            rc, _ = pytest(clean, MODEL_TEST)
            bad += rc != 0
            print(f"{'PROVEN    ' if rc == 0 else 'NOT PROVEN'}  M5  review-gate model checked\n"
                  f"            {MODEL_TEST}: exit {rc} (it holds in every state, and each broken gate is caught)")
    print(f"\n{len(clauses) + (not only or 'M5' in only) - bad} proven, {bad} not proven")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
