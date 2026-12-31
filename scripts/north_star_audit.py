"""Does every clause of PLAN.md's done-predicate (M0 to M5) have a test that can fail for the right reason?

For each clause this copies src/ to a temp folder, breaks the one line that keeps the clause true, and runs the test
named for it against the broken copy. The clause holds when that test passes on the real source, and fails on the
broken one with the words that name the missing behaviour: a crash on the way there proves nothing. The working tree
is never edited. `part` is a phrase of PLAN.md, word for word, and tests/test_north_star_audit.py refuses a phrase of
the done-predicate that no row covers and OTHER_PROOF does not answer. `limit` is what the row cannot show.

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
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]


class Clause(NamedTuple):
    mile: str
    part: str  # PLAN.md's words
    what: str  # the one behaviour this row takes away
    module: str
    old: str  # the line that keeps it
    new: str
    test: str  # the test that must notice
    says: str  # what its failure must contain
    limit: str = ""


CLAUSES = [Clause(*c) for c in [
    ("M0", "egress test proves the only non-loopback destination reachable from a run is the pinned model endpoint",
     "any other host is refused", "egress.py",
     "        return host in self.allow_hosts", "        return True",
     "test_egress.py::test_model_endpoint_is_the_only_allowed_public_host", "host_ok('huggingface.co')",
     "the guard covers this program, not the `claude` program it starts: only an OS firewall or the environment's "
     "network allowlist limits that one"),
    ("M0", "egress test proves the only non-loopback destination reachable from a run is the pinned model endpoint",
     "a datagram is a way out too", "egress.py",
     '("socket.connect", "socket.sendto", "socket.sendmsg")', '("socket.connect", "socket.sendmsg")',
     "test_egress_sends.py::test_every_way_to_a_public_address_or_a_name_server_is_blocked_and_logged",
     "DID NOT RAISE EgressBlocked"),
    ("M0", "egress test proves the only non-loopback destination reachable from a run is the pinned model endpoint",
     "every command runs inside the guard", "cli.py",
     'with egress.guard(allow_hosts=set(egress.DEFAULT_MODEL_HOSTS), allow_exec={"claude"}):',
     'with __import__("contextlib").nullcontext():',
     "test_cli.py::test_backtest_freeze_and_split_show_the_frozen_set_and_refuse_a_refreeze",
     "assert ([False, False] == [True, True]"),
    ("M0", "licence scan reports no AGPL/GPL dependency", "GPL and AGPL are forbidden", "licences.py",
     "        if _GPL.search(part):\n            return True",
     "        if _GPL.search(part):\n            return False",
     "test_licences.py", "forbidden('GNU Affero General Public License v3')",
     "a package that declares no licence passes the scan"),
    ("M0", "gateway pins model ids per role", "a role gets its own model, not another pinned one", "gateway.py",
     "        model = self.model_for(role)\n        prompt, system",
     "        model = PINNED['planner']\n        prompt, system",
     "test_gateway.py::test_backend_receives_the_pinned_model_not_a_caller_choice",
     "assert ['claude-opus-5-5'] == ['claude-haiku-5-5']"),
    ("M0", "logs tokens and cost per call", "the cost", "gateway.py",
     '"usd": float(usd), "effort"', '"usd": 0.0, "effort"',
     "test_gateway.py::test_cost_is_computed_from_pinned_prices_and_logged_per_call", "assert 0.0 == 0.00015"),
    ("M0", "logs tokens and cost per call", "the tokens", "gateway.py",
     '"prompt_sha": req.key()[:16], **usage,', '"prompt_sha": req.key()[:16], **dict.fromkeys(usage, 0),',
     "test_failed_calls.py::test_error_replies_are_logged_at_the_usage_they_report_and_stop_at_the_cap", "'error', 0"),
    ("M0", "logs tokens and cost per call", "a call that fails is a call", "gateway.py",
     "                self._bill(key, req, usage, usd, seconds, run_id, failed=err.kind, **extra)",
     "                self._last_cost.setdefault(key, (0.0, 0))",
     "test_failed_calls.py::test_error_replies_are_logged_at_the_usage_they_report_and_stop_at_the_cap",
     "Actual message: '3 planner calls in a row failed"),
    ("M0", "stops at budget", "the call that would cross the cap is refused", "gateway.py",
     "        if self.spent_usd + est_usd > self.budget.usd + 1e-12:", "        if False:",
     "test_gateway.py::test_budget_stops_before_the_call_that_would_exceed_it", "DID NOT RAISE BudgetExceeded"),
    ("M1", "memory store property tests pass (no note without evidence", "a note needs evidence that checks",
     "memory.py",
     "        if not evidence or not all(self.check_evidence(e) for e in evidence):\n"
     '            raise NoEvidence("a note',
     '        if False:\n            raise NoEvidence("a note',
     "test_memory.py::test_property_no_note_without_valid_evidence", "assert True == False"),
    ("M1", "MEMORY.md <= 200 lines and 25 KB", "the line cap", "memory.py",
     "if len(lines) + 1 > MEMORY_MAX_LINES or size + b > MEMORY_MAX_BYTES:", "if size + b > MEMORY_MAX_BYTES:",
     "test_memory.py::test_memory_md_caps_are_hit_and_respected", "assert (402 <= 200)"),
    ("M1", "MEMORY.md <= 200 lines and 25 KB", "the size cap", "memory.py",
     "if len(lines) + 1 > MEMORY_MAX_LINES or size + b > MEMORY_MAX_BYTES:", "if len(lines) + 1 > MEMORY_MAX_LINES:",
     "test_memory.py::test_memory_md_caps_are_hit_and_respected", "48202 <= (25 * 1024)"),
    ("M1", "injected seed text never reaches MEMORY.md", "a note whose evidence is a seed document is refused",
     "memory.py", 'PROMOTABLE = ("owner", "run")', 'PROMOTABLE = ("owner", "run", "seed")',
     "test_memory.py::test_prompt_injection_in_a_seed_doc_never_reaches_memory_md", "DID NOT RAISE NotPromotable",
     "seed text that a persona repeats in under 40 characters is not caught by the copy check; the owner still "
     "approves every promotion"),
    ("M2", "`ideasim run fixtures/ideas/<idea>.md --backend mock` writes report.md + report.json end to end",
     "report.md is written", "run.py",
     '    _write(ctx.out / "report.md", printable(report_mod.render_md(rep)))', "    pass",
     "test_run.py::test_end_to_end_run_writes_report_json_and_md", "No such file or directory"),
    ("M2", "two runs with the same seed and recorded replies are byte-identical", "nothing in the report reads a clock",
     "run.py", '    rep["model_replies"] = ctx.model_replies()',
     '    rep["model_replies"] = ctx.model_replies(); rep["made_at"] = __import__("time").time_ns()',
     "test_run.py::test_same_seed_and_recorded_replies_give_a_byte_identical_report", "At index"),
    ("M3", "a known-bad fixture idea is caught by the controls",
     "references that do not separate good from bad fail the run", "controls.py",
     '    return ({"passed": not above,', '    return ({"passed": True,',
     "test_controls.py::test_references_that_do_not_separate_fail_the_control", "assert True is False"),
    ("M3", "a known-bad fixture idea is caught by the controls", "the bad idea is told NO", "controls.py",
     '"above known-good median" if m > med["good_median"] else "below known-good median"',
     '"above known-good median"',
     "test_controls.py::test_known_bad_idea_is_caught_and_an_honest_no_still_passes_the_controls",
     "assert 'above known-good median' == 'below known-good median'",
     "the mock scores an offer by its wording, and this idea is written in words it marks down; no real model has "
     "been asked about it"),
    ("M3", "a known-bad fixture idea is caught by the controls", "a NO means something, since a good idea is told YES",
     "controls.py", '"above known-good median" if m > med["good_median"] else "below known-good median"',
     '"below known-good median"', "test_verdicts.py::test_a_strong_idea_gets_a_yes_where_the_bad_one_gets_a_no",
     "assert ('below known-good median' == 'above known-good median'"),
    ("M3", "the judge blocks a report with an unsupported claim", "a number no claim holds", "judge.py",
     "        if n not in claim_nums:", "        if False:",
     "test_judge_fuzz.py::test_every_generated_lie_is_blocked_by_the_trace", "lie passed the trace",
     "a false claim with no number, offer order or market share in it is left to the model judges"),
    ("M3", "the judge blocks a report with an unsupported claim", "a summary that turns the ranking round", "judge.py",
     "    return reasons + order_reasons(rep)", "    return reasons",
     "test_judge_order.py::test_a_report_whose_summary_reverses_the_ranking_is_blocked", "assert 'ok' == 'pass'",
     "some ways to put the offers in the wrong order are not read, and are left to the model judges; "
     "tests/test_judge_order.py and test_judge_order_places.py list the known ones"),
    ("M3", "a judge disagreement blocks the report", "the two judges' answers are compared", "judge.py",
     "            if a[k] != b[k]:", "            if False:",
     "test_judge.py::test_judge_disagreement_blocks_the_report", "assert 'pass' == 'blocked'"),
    ("M4", "frozen set file with sources and hash", "a changed set refuses to run", "backtest.py",
     "        if _sha(p.read_bytes()) != h:", "        if False:",
     "test_backtest.py::test_any_change_to_a_frozen_set_refuses_to_run", "DID NOT RAISE FrozenSetError"),
    ("M4", "frozen set file with sources and hash", "an item with no source is refused", "backtest.py",
     "        if not isinstance(srcs, list) or not srcs:", "        if not isinstance(srcs, list):",
     "test_backtest.py::test_item_schema_rejects_bad_items", "DID NOT RAISE SchemaError"),
    ("M4", "three-way split", "each item is in one split", "backtest.py",
     "            out[s] += ids[k:k + c]", "            out[s] += ids[:c]",
     "test_backtest.py::test_property_split_is_a_stratified_partition", "assert ['s-"),
    ("M4", "leakage probe", "an item a model already knows is dropped", "backtest.py",
     '"dropped": bool(hits),', '"dropped": False,',
     "test_backtest.py::test_leakage_probe_drops_items_a_pinned_model_names_correctly_and_records_why", "assert (False",
     "the real models knew none of the real set's outcomes, so the probe has never caught anything on a real model"),
    ("M4", "baselines (single call, base rate, random, all-Opus, hybrid)", "the base rate learns from dev only",
     "backtest.py", "    base = BaseRate.fit(dev)", "    base = BaseRate.fit(dev + scored)",
     "test_backtest.py::test_e2e_calibration_and_base_rate_are_fitted_on_dev_only", "0.6"),
    ("M4", "baselines (single call, base rate, random, all-Opus, hybrid)", "random is drawn per item", "backtest.py",
     '{i: int.from_bytes(hashlib.sha256(f"{seed}:{i}".encode())',
     '{i: int.from_bytes(hashlib.sha256(f"{seed}".encode())',
     "test_backtest.py::test_random_predictor_is_seeded_per_item_and_order_free", "assert"),
    ("M4", "baselines (single call, base rate, random, all-Opus, hybrid)", "all-Opus uses the planner's model "
     "everywhere", "backtest.py",
     '    return {r: gw_mod.PINNED["planner"] for r in gw_mod.PINNED}', "    return dict(gw_mod.PINNED)",
     "test_backtest.py::test_all_opus_pins_every_role_to_the_planner_model_through_the_gateway_override",
     "claude-haiku-5-5"),
    ("M4", "baselines (single call, base rate, random, all-Opus, hybrid)", "the single call runs", "backtest.py",
     'PREDICTORS = ("hybrid", "all_opus", "single_call", "base_rate", "random")',
     'PREDICTORS = ("hybrid", "all_opus", "base_rate", "random")',
     "test_backtest_readiness.py::test_the_table_shows_the_interval_of_every_metric_of_the_plan_s_five_predictors",
     "single_call"),
    ("M4", "baselines (single call, base rate, random, all-Opus, hybrid)", "the hybrid runs", "backtest.py",
     'PREDICTORS = ("hybrid", "all_opus", "single_call", "base_rate", "random")',
     'PREDICTORS = ("all_opus", "single_call", "base_rate", "random")',
     "test_backtest.py::test_e2e_writes_metrics_for_all_five_predictors_with_cis", "assert set() == "),
    ("M4", "metrics table with 95% CIs", "the intervals cover the truth 95% of the time", "backtest.py",
     "_bca(theta, boots, jack, alpha)\n    return Interval(theta, lo, hi, _at_limit(boots, 0.0, 1.0",
     "_bca(theta, boots, jack, 0.5)\n    return Interval(theta, lo, hi, _at_limit(boots, 0.0, 1.0",
     "test_backtest.py::test_sbc_auroc_95_ci_covers_the_truth_about_95_percent", "assert"),
    ("M4", "metrics table with 95% CIs", "the table shows them", "backtest.py",
     """    return f"{v['value']:.{nd}f} ({v['ci'][0]:.{nd}f} to {v['ci'][1]:.{nd}f}){star}\"""",
     """    return f"{v['value']:.{nd}f}{star}\"""",
     "test_backtest_readiness.py::test_the_table_shows_the_interval_of_every_metric_of_the_plan_s_five_predictors",
     "assert '"),
    ("M4", "Real runs need the owner's go (they use the owner's Claude subscription)", "a paid run is refused without "
     "it", "cli.py", "    if spends(spec) and not spend_ok:", "    if False:",
     "test_spend_lock.py::test_a_paid_backend_is_refused_before_any_call_or_folder_unless_spending_was_allowed",
     "assert ([Request(",
     "the program cannot tell who typed --spend-ok"),
    ("M4", "on mocks the harness is proven end to end", "metrics.md is written", "backtest.py",
     """"metrics.json": json.dumps(m, indent=2, sort_keys=True) + "\\n", "metrics.md": md}""",
     """"metrics.json": json.dumps(m, indent=2, sort_keys=True) + "\\n"}""",
     "test_backtest_readiness.py::test_the_table_shows_the_interval_of_every_metric_of_the_plan_s_five_predictors",
     "metrics.md"),
    ("M5", "dream pass on a seeded store fixes a wrong note", "an approved fix is applied", "dream.py",
     "        store.tx_set_body(p[\"note\"], p[\"body\"], ev, status=p[\"status\"])", "        pass",
     "test_dream.py::test_owner_approval_applies_the_fix_and_a_rejection_keeps_the_note", "assert"),
    ("M5", "merges duplicates", "two notes that say the same become one", "dream.py",
     "        if len(g) < 2:\n            continue", "        if True:\n            continue",
     "test_dream.py::test_seeded_store_fixes_wrong_note_merges_duplicates_and_waits_for_review", "assert"),
    *[("M5", "deletes, edits and promotions wait for review", f"{name} waits", "dream.py",
       '                _file(store, run_id, pid, kind, payload, ev, "waiting", why or "drafted")',
       '                _file(store, run_id, pid, kind, payload, ev, "waiting", why or "drafted")\n'
       f'                if kind == "{kind}": _apply(store, {{"kind": kind, "payload": payload, "evidence": ev}})',
       f"test_dream.py::{test}", says)
      for kind, name, test, says in [
          ("delete", "a delete", "test_seeded_store_fixes_wrong_note_merges_duplicates_and_waits_for_review",
           "{'kind': 'delete'}"),
          ("edit", "an edit", "test_seeded_store_fixes_wrong_note_merges_duplicates_and_waits_for_review",
           "assert ('active' == 'wrong'"),
          ("promote", "a promotion", "test_property_nothing_gated_applies_without_approval",
           "At index 1 diff: 1 != 0")]],
    ("M5", "run twice = run once (property test)", "a second pass with nothing new does not run", "dream.py",
     "    if not (pc.run or force):", "    if False:",
     "test_dream.py::test_property_running_twice_equals_running_once", "the second pass changed the store"),
]]
# Phrases of the done-predicate that no broken line can stand for, each with what answers it.
OTHER_PROOF = {
    "`.venv/bin/pytest -q` passes with every test below present": "the gate, scripts/check.sh, runs the whole suite",
    "having been seen red first": "every test above is seen red here, against a broken copy; the notes record a red "
                                  "run for later work, and no record was checked for each of the first tests",
    "review-gate model checked": "tests/test_dream_gate_model.py checks the model in every state and catches each "
                                 "broken gate; this script runs it with M5",
}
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


def red_for_the_reason(out: str, clause: Clause) -> tuple[bool, str]:
    """Whether pytest's output shows the clause's own test failing with the words that name what was taken away, and
    the line that says so (or what it said instead)."""
    said = [line[1:].strip() for line in out.splitlines() if line.startswith("E  ")]
    name = clause.test.partition("::")[2]
    failed = re.findall(r"^FAILED \S+::(\w+)", out, re.M)
    hit = [line for line in said if clause.says in line]
    ok = bool(failed) and (not name or name in failed) and bool(hit)
    return ok, (hit or said or ["no test failed"])[0][:110]


def main(only: list[str]) -> int:
    clauses = [c for c in CLAUSES if not only or c.mile in only]
    bad = 0
    with tempfile.TemporaryDirectory(prefix="north-star-") as tmp:
        clean = copy_of(ROOT / "src", Path(tmp) / "clean")
        for k, c in enumerate(clauses):
            text = (clean / "ideasim" / c.module).read_text()
            if text.count(c.old) != 1:
                print(f"NOT PROVEN  {c.mile}  {c.part}: {c.what}\n            the line to break occurs "
                      f"{text.count(c.old)} times in {c.module}", flush=True)
                bad += 1
                continue
            rc0, _ = pytest(clean, c.test)
            broken = copy_of(clean, Path(tmp) / f"broken-{k}")
            (broken / "ideasim" / c.module).write_text(text.replace(c.old, c.new))
            rc1, out = pytest(broken, c.test)
            red, words = red_for_the_reason(out, c)
            ok = rc0 == 0 and rc1 == 1 and red
            bad += not ok
            print(f"{'PROVEN    ' if ok else 'NOT PROVEN'}  {c.mile}  {c.part}: {c.what}\n"
                  f"            real source: exit {rc0}; broken {c.module}: exit {rc1}, {words}"
                  + (f"\n            limit: {c.limit}" if c.limit else ""), flush=True)
        if not only or "M5" in only:
            rc, _ = pytest(clean, MODEL_TEST)
            bad += rc != 0
            print(f"{'PROVEN    ' if rc == 0 else 'NOT PROVEN'}  M5  review-gate model checked\n"
                  f"            {MODEL_TEST}: exit {rc} (it holds in every state, and each broken gate is caught)")
        if not only:
            for part, proof in OTHER_PROOF.items():
                print(f"NOT A LINE  {part}\n            {proof}")
    print(f"\n{len(clauses) + (not only or 'M5' in only) - bad} proven, {bad} not proven")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
