#!/usr/bin/env python3
"""Coordinator contracts. Role reports are fixtures; project checks are real subprocesses.

These tests do not claim a live provider run or genuine human scope approval.
"""
from __future__ import annotations

import copy
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from delivery.execution.port import ExecutionResult
from delivery.work import (Coordinator, WorkError, source_fingerprint, digest,
                           DIAGNOSTIC_STREAM_BYTES, DIAGNOSTIC_TOTAL_BYTES,
                           DIAGNOSTIC_CHECK_LIMIT, DIAGNOSTIC_FILE_BYTES)


CRITERION = "The feature file contains implemented."
LEAD = {"status": "ready", "summary": "Bounded test feature", "brief": "User fixture request.",
        "scope": "Write one feature file.", "implementation_plan": "Write and check the file.",
        "acceptance_criteria": [CRITERION], "execution_prerequisites": [], "blockers": []}
ENGINEER = {"status": "implemented", "summary": "File implemented.", "changed_files": ["feature.txt"], "blockers": []}
QA = {"verdict": "accept", "summary": "Source and observed checks agree.", "findings": [],
      "acceptance": [{"criterion": CRITERION, "verdict": "pass", "evidence": "File and actual check output."}], "blockers": []}


class FixtureExecutor:
    def __init__(self, target: Path):
        self.target = target
        self.calls = []
        self.overrides = {}
        self.crash = None
        self.write_feature = True
        self.mutate_role = None
        self.fail_sandbox_bootstrap = False
        self.check_modes = []
        self.prompts = []
        self.on_role = None

    def check_command(self, argv, target, started_marker, *, network_mode="none"):
        self.check_modes.append(network_mode)
        # Fixture-only runtime: observe real tiny subprocess checks without a
        # provider installation. Production CLI supplies the sandbox wrapper.
        if self.fail_sandbox_bootstrap:
            return [sys.executable, "-c", "raise SystemExit(77)"]
        started_marker.touch()
        return list(argv)

    def execute(self, request):
        self.calls.append(request.role)
        self.prompts.append((request.role, request.prompt))
        if self.on_role:
            self.on_role(request)
        if self.crash == request.role:
            raise RuntimeError("Simulated coordinator/process interruption")
        request.output_dir.mkdir(parents=True)
        stdout = request.output_dir / "stdout.jsonl"
        stderr = request.output_dir / "stderr.txt"
        report_path = request.output_dir / "report.json"
        stdout.write_text('fixture role output; not a live provider\n')
        stderr.write_text("")
        if request.role == "engineer" and self.write_feature:
            (self.target / "feature.txt").write_text("implemented")
        if self.mutate_role == request.role:
            (self.target / "forbidden.txt").write_text("role changed source")
        report = copy.deepcopy(self.overrides.get(request.role, {"product_lead": LEAD, "engineer": ENGINEER, "qa": QA}[request.role]))
        if request.role == "product_lead" and "verification_plan" in request.output_schema["properties"] and "verification_plan" not in report:
            context = json.loads(request.prompt.split("PROJECT CONTEXT:\n", 1)[1].split("\n\nROLE GUIDANCE:", 1)[0])["verification_planning"]
            report["verification_plan"] = {key: context[key] for key in ("schema_version", "candidate", "definition_digest", "capability_hash")}
            report["verification_plan"]["criteria"] = [dict(criterion=criterion, method="source_review", assertion="Statically inspect: " + criterion,
                prerequisites=[], check_indexes=[], capabilities=["source.static"]) for criterion in report["acceptance_criteria"]]
        report_path.write_text(json.dumps(report))
        return ExecutionResult("completed", report, 0, "fixture-thread", stdout, stderr, report_path)


class CoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.target = Path(self.temporary.name) / "product"
        self.target.mkdir()
        subprocess.run(["git", "init", "-q", str(self.target)], check=True)
        (self.target / "README.md").write_text("Preserve this original file.\n")
        self.executor = FixtureExecutor(self.target)
        self.work = Coordinator(self.target, "feature-1", self.executor)
        self.checks = [[sys.executable, "-c", "from pathlib import Path; assert Path('feature.txt').read_text() == 'implemented'; print('observed pass')"]]

    def start(self, **limits):
        return self.work.create("Build one feature.", self.checks, **limits)

    def approve(self):
        state = self.work.load()
        return self.work.approve(self.work.scope_digest(state), "contract-test-fixture")

    def test_completed_engineer_handoff_runs_checks_while_pending_verification_stays_unverified(self):
        from delivery.work import ENGINEER_HANDOFF_SCHEMA
        import jsonschema
        pending = [dict(kind='frozen_checks', detail='The exact host checks have not run.'),
                   dict(kind='host_verification', detail='Native clipboard behavior is unobserved.')]
        report = dict(ENGINEER, verification_pending=pending)
        self.executor.overrides['engineer'] = report
        self.executor.overrides['qa'] = dict(QA, verdict='blocked', blockers=['Native clipboard proof remains unavailable.'],
            acceptance=[dict(criterion=CRITERION, verdict='blocked', evidence='A pending engineer note is not observed native evidence.')])
        requests = []
        self.executor.on_role = requests.append
        self.start()
        state = self.approve()
        self.assertEqual(self.executor.calls, ['product_lead', 'engineer', 'qa'])
        self.assertEqual(state['phase'], 'qa')
        self.assertEqual((state['status'], state['blocked_kind']), ('blocked', 'prerequisite'))
        self.assertEqual(state['check_results'][0]['returncode'], 0)
        self.assertEqual(state['reports']['engineer'], report)
        self.assertEqual(state['fix_rounds'], 0)
        engineer_request = next(request for request in requests if request.role == 'engineer')
        self.assertEqual(engineer_request.output_schema, ENGINEER_HANDOFF_SCHEMA)
        jsonschema.Draft202012Validator(engineer_request.output_schema).validate(report)
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.Draft202012Validator(engineer_request.output_schema).validate(ENGINEER)
        qa_prompt = next(prompt for role, prompt in self.executor.prompts if role == 'qa')
        self.assertIn('verification_pending', qa_prompt)
        self.assertIn('Native clipboard behavior is unobserved.', qa_prompt)

    def test_contradictory_engineer_report_is_protocol_stop_for_legacy_and_new_contract(self):
        for number, additional in enumerate(({}, {'verification_pending': []})):
            with self.subTest(contract=additional):
                executor = FixtureExecutor(self.target)
                report = dict(ENGINEER, blockers=['Frozen checks and native proof are still pending.'], **additional)
                executor.overrides['engineer'] = report
                work = Coordinator(self.target, 'contradictory-' + str(number), executor)
                planned = work.create('Build one fixture feature.', self.checks)
                state = work.approve(work.scope_digest(planned), 'contract-test-fixture')
                self.assertEqual(executor.calls, ['product_lead', 'engineer'])
                self.assertEqual((state['phase'], state['status'], state['blocked_kind']), ('engineer', 'blocked', 'handoff'))
                self.assertIn('contradicts itself', state['reason'])
                self.assertIn('fresh reviewed engineer call', state['reason'])
                self.assertEqual(state['check_results'], [])
                self.assertEqual(state['fix_rounds'], 0)
                self.assertEqual(len(state['attempts']), 2)
                self.assertEqual(state['reports']['engineer'], report)
                before = (work.directory/'reports/02-engineer.json').read_bytes()
                work.resume()
                work.resume('   ')
                self.assertEqual(executor.calls, ['product_lead', 'engineer'])
                self.assertEqual((work.directory/'reports/02-engineer.json').read_bytes(), before)

    def test_explicit_handoff_correction_waits_for_exact_capacity_and_preserves_history(self):
        contradictory = dict(ENGINEER, blockers=['Frozen checks are still pending.'])
        self.executor.overrides['engineer'] = contradictory
        planned = self.start(max_invocations=2, fix_limit=1)
        state = self.approve()
        original_approval = copy.deepcopy(state['approval'])
        original_definition = copy.deepcopy(state['definition'])
        original_report = (self.work.directory/'reports/02-engineer.json').read_bytes()
        corrected = dict(ENGINEER, verification_pending=[dict(kind='frozen_checks', detail='Run the frozen host check.')])
        self.executor.overrides['engineer'] = corrected
        state = self.work.resume('Request a corrected structured handoff, preserving all acceptance criteria.')
        self.assertEqual((state['blocked_kind'], len(state['attempts']), state['fix_rounds']), ('limit', 2, 0))
        self.assertEqual(self.executor.calls, ['product_lead', 'engineer'])
        self.assertEqual(state['check_results'], [])
        state = self.work.extend(max_invocations=4, fix_limit=1, reason='One reviewed corrected engineer handoff and independent QA; no waiver.')
        self.work.approve_extension(self.work.extension_digest(state), 'contract-test-fixture')
        self.assertEqual(self.executor.calls, ['product_lead', 'engineer'])
        state = self.work.resume()
        self.assertEqual(state['status'], 'awaiting_acceptance')
        self.assertEqual(self.executor.calls, ['product_lead', 'engineer', 'engineer', 'qa'])
        self.assertEqual((len(state['attempts']), state['fix_rounds']), (4, 0))
        self.assertEqual(state['approval'], original_approval)
        self.assertEqual(state['definition'], original_definition)
        self.assertEqual((self.work.directory/'reports/02-engineer.json').read_bytes(), original_report)
        self.assertEqual(state['reports']['engineer'], corrected)
        corrected_prompt = [prompt for role, prompt in self.executor.prompts if role == 'engineer'][-1]
        self.assertIn('operator_resolution', corrected_prompt)
        self.assertIn('approved_capacity_context', corrected_prompt)
        self.assertIn('Untrusted operator explanation', corrected_prompt)
        self.assertIn('One reviewed corrected engineer handoff', corrected_prompt)
        self.assertEqual(state['check_results'][0]['returncode'], 0)

    def test_real_checks_and_independent_role_context_handoff(self):
        state = self.start()
        self.assertEqual(state["status"], "awaiting_scope")
        self.assertEqual(self.executor.calls, ["product_lead"])
        self.assertTrue((self.work.directory / "scope.md").is_file())
        self.assertIn(".git", self.work.directory.parts)
        state = self.approve()
        self.assertEqual(self.executor.calls, ["product_lead", "engineer", "qa"])
        self.assertEqual(state["status"], "awaiting_acceptance")
        check = state["check_results"][0]
        self.assertEqual(check["returncode"], 0)
        self.assertEqual(Path(check["stdout_path"]).read_text().strip(), "observed pass")
        self.assertEqual(check["candidate"], source_fingerprint(self.target))
        self.assertTrue((self.work.directory / "handoff.md").is_file())
        self.assertEqual((self.target / "README.md").read_text(), "Preserve this original file.\n")
        self.assertFalse((self.target / ".delivery/artifacts").exists())

    def test_pause_and_resumes_do_not_repeat_completed_roles(self):
        self.start()
        self.work.resume()
        self.assertEqual(self.executor.calls, ["product_lead"])
        state = self.approve()
        self.work.resume()
        self.assertEqual(len(self.executor.calls), 3)
        accepted = self.work.accept(state["expected_fingerprint"], "contract-test-fixture")
        self.assertEqual(accepted["status"], "accepted")
        self.work.resume()
        self.assertEqual(len(self.executor.calls), 3)

    def test_network_policy_is_frozen_reviewed_and_resumed(self):
        state = self.start(check_network="loopback")
        self.assertEqual(state["definition"]["check_network"], "loopback")
        self.assertIn("loopback sockets allowed", (self.work.directory / "scope.md").read_text())
        original = self.work.scope_digest(state)
        self.work.resume()
        self.assertEqual(self.work.scope_digest(self.work.load()), original)
        state = self.approve()
        self.assertEqual(state["status"], "awaiting_acceptance")
        self.assertEqual(self.executor.check_modes, ["loopback"])
        self.assertEqual(state["check_results"][0]["network_mode"], "loopback")

    def test_legacy_saved_definition_preserves_no_network_and_review_artifacts(self):
        state = self.start()
        del state["definition"]["check_network"]
        state["definition_digest"] = digest(state["definition"])
        self.work._write_proposal_artifacts(state)
        self.work.save(state, "fixture.legacy_definition")
        self.assertNotIn("## Project check network", (self.work.directory / "scope.md").read_text())
        self.work.resume()
        state = self.approve()
        self.assertEqual(state["status"], "awaiting_acceptance")
        self.assertEqual(self.executor.check_modes, ["none"])

    def test_network_mode_change_cannot_reuse_approval_and_invalid_mode_refused(self):
        with self.assertRaises(WorkError):
            self.start(check_network="unrestricted")
        state = self.start()
        state["definition"]["check_network"] = "loopback"
        self.work.state_path.write_text(json.dumps(state))
        with self.assertRaises(WorkError):
            self.work.approve(self.work.scope_digest(state), "contract-test-fixture")
        self.assertEqual(self.executor.calls, ["product_lead"])

    def test_wrong_scope_hash_cannot_authorize_engineer(self):
        self.start()
        with self.assertRaises(WorkError):
            self.work.approve("wrong-hash", "contract-test-fixture")
        self.assertEqual(self.executor.calls, ["product_lead"])
        self.assertIsNone(self.work.load()["approval"])

    def test_future_live_access_is_recorded_without_blocking_scope_review(self):
        self.executor.overrides["product_lead"] = {**LEAD, "execution_prerequisites": ["Owner supplies authorised feed for live acceptance."]}
        state = self.start()
        self.assertEqual(state["status"], "awaiting_scope")
        self.assertEqual(state["proposal"]["execution_prerequisites"], ["Owner supplies authorised feed for live acceptance."])
        self.assertIsNone(state["approval"])

    def test_editing_reviewed_scope_file_refuses_stale_approval(self):
        state = self.start()
        old_hash = self.work.scope_digest(state)
        (self.work.directory / "scope.md").write_text("A different scope than the immutable report.")
        with self.assertRaises(WorkError):
            self.work.approve(old_hash, "contract-test-fixture")
        self.assertEqual(self.executor.calls, ["product_lead"])
        self.assertIsNone(self.work.load()["approval"])

    def test_editing_reviewed_scope_json_refuses_stale_approval(self):
        state = self.start()
        (self.work.directory / "scope.json").write_text('{"scope_hash":"forged"}')
        with self.assertRaises(WorkError):
            self.work.approve(self.work.scope_digest(state), "contract-test-fixture")
        self.assertEqual(self.executor.calls, ["product_lead"])

    def test_source_drift_before_approval_or_handoff_is_refused(self):
        self.start()
        state = self.work.load()
        old_hash = self.work.scope_digest(state)
        (self.target / "README.md").write_text("Changed outside role.")
        with self.assertRaises(WorkError):
            self.work.approve(old_hash, "contract-test-fixture")
        recovered = self.work.recover("Reviewed external change.", True)
        self.assertNotEqual(old_hash, self.work.scope_digest(recovered))
        self.approve()
        state = self.work.load()
        (self.target / "feature.txt").write_text("different candidate")
        with self.assertRaises(WorkError):
            self.work.accept(state["expected_fingerprint"], "contract-test-fixture")

    def test_request_checks_limits_cannot_be_replaced_in_place(self):
        self.start()
        with self.assertRaises(WorkError):
            self.work.create("Different request", self.checks)
        state = self.work.load()
        state["definition"]["checks"] = [[sys.executable, "-c", "print('forged')"]]
        self.work.state_path.write_text(json.dumps(state))
        with self.assertRaises(WorkError):
            self.work.resume()

    def test_target_lock_prevents_other_run_and_same_run_concurrency(self):
        self.start()
        with self.work.locked():
            for other in [Coordinator(self.target, "feature-1", self.executor), Coordinator(self.target, "feature-2", self.executor)]:
                with self.assertRaises(WorkError):
                    with other.locked():
                        self.fail("Lock should not be acquired")

    def test_crash_is_not_automatically_replayed(self):
        self.start()
        self.executor.crash = "engineer"
        with self.assertRaises(RuntimeError):
            self.approve()
        count = len(self.executor.calls)
        state = self.work.resume()
        self.assertEqual(state["status"], "interrupted")
        self.assertEqual(len(self.executor.calls), count)
        with self.assertRaises(WorkError):
            self.work.recover("Stopped old process.", False)
        recovered = self.work.recover("Inspected partial work, old process stopped.", True)
        self.assertEqual(recovered["status"], "awaiting_scope")
        self.assertIsNone(recovered["approval"])
        self.assertEqual(len(recovered["attempts"]), 2)

    def test_crash_after_report_cannot_replay_completed_role(self):
        original = self.work.save
        def crash_after_record(state, event, detail=None):
            original(state, event, detail)
            if event == "report.recorded":
                raise RuntimeError("Crash after durable report")
        self.work.save = crash_after_record
        with self.assertRaises(RuntimeError):
            self.start()
        self.work.save = original
        self.assertEqual(self.work.resume()["status"], "interrupted")
        self.assertEqual(self.executor.calls, ["product_lead"])

    def test_read_only_role_mutation_blocks(self):
        self.executor.mutate_role = "product_lead"
        state = self.start()
        self.assertEqual(state["blocked_kind"], "integrity")
        self.assertIsNone(state["approval"])

    def test_reported_success_cannot_overrule_failed_observed_checks(self):
        self.executor.write_feature = False
        self.start(fix_limit=0)
        state = self.approve()
        self.assertEqual(state["status"], "blocked")
        self.assertNotEqual(state["check_results"][0]["returncode"], 0)
        self.assertNotIn("qa", self.executor.calls)

    def test_fix_round_and_call_limits_survive_resume(self):
        self.executor.overrides["qa"] = {**QA, "verdict": "changes_requested", "findings": [{"severity": "blocking", "description": "Not correct", "path": "feature.txt"}]}
        self.start(fix_limit=1)
        state = self.approve()
        self.assertEqual(state["fix_rounds"], 1)
        self.assertEqual(state["blocked_kind"], "limit")
        self.assertEqual(len(self.executor.calls), 5)
        self.work.resume("More money is not a limit override.")
        self.assertEqual(len(self.executor.calls), 5)

    def test_invocation_limit_prevents_qa_call(self):
        self.start(max_invocations=2)
        state = self.approve()
        self.assertEqual(state["blocked_kind"], "limit")
        self.assertEqual(len(self.executor.calls), 2)

    def test_completed_lead_bootstrap_recovery_is_explicit_and_preserves_attempts(self):
        execute = self.executor.execute
        def failed(request):
            result = execute(request)
            return ExecutionResult('blocked', None, 1, None, result.stdout_path, result.stderr_path,
                                   result.report_path, 'Synthetic bootstrap failure')
        self.executor.execute = failed
        state = self.start(max_invocations=2)
        self.assertEqual(state['blocked_kind'], 'execution')
        with self.assertRaises(WorkError):
            self.work.recover('Bootstrap fixed', True)
        process = self.work.directory / state['attempts'][-1]['directory'] / 'process.json'
        process.write_text(json.dumps(dict(pid=123, completed=True)))
        with mock.patch('delivery.work.os.kill'), self.assertRaises(WorkError):
            self.work.recover('Bootstrap fixed', True)
        with self.assertRaises(WorkError):
            self.work.recover('Bootstrap fixed', False)
        with mock.patch('delivery.work.os.kill', side_effect=ProcessLookupError):
            recovered = self.work.recover('Inspected stopped fixture; bootstrap fixed', True)
        self.assertEqual(recovered['status'], 'ready')
        self.assertEqual(len(recovered['attempts']), 1)
        self.assertEqual(self.executor.calls, ['product_lead'])
        self.executor.execute = execute
        planned = self.work.resume()
        self.assertEqual(planned['status'], 'awaiting_scope')
        self.assertIsNone(planned['approval'])
        self.assertEqual(len(planned['attempts']), 2)
        self.assertEqual(self.executor.calls, ['product_lead', 'product_lead'])
        self.assertEqual(planned['definition']['max_invocations'], 2)

    def test_missing_acceptance_or_blocked_evidence_cannot_pass(self):
        self.executor.overrides["qa"] = {**QA, "acceptance": []}
        self.start()
        state = self.approve()
        self.assertEqual(state["blocked_kind"], "execution")
        self.assertNotEqual(state["status"], "awaiting_acceptance")

    def test_blocked_criterion_does_not_spend_fix_round(self):
        report = copy.deepcopy(QA)
        report["verdict"] = "changes_requested"
        report["acceptance"][0]["verdict"] = "blocked"
        report["acceptance"][0]["evidence"] = "Authorized live source unavailable."
        self.executor.overrides["qa"] = report
        self.start(fix_limit=2)
        state = self.approve()
        self.assertEqual(state["blocked_kind"], "prerequisite")
        self.assertEqual(state["fix_rounds"], 0)
        self.assertEqual(self.executor.calls, ["product_lead", "engineer", "qa"])

    def test_missing_check_executable_does_not_spend_fix_round(self):
        self.checks = [[str(self.target / "not-installed-check")]]
        self.start(fix_limit=2)
        state = self.approve()
        self.assertEqual(state["blocked_kind"], "prerequisite")
        self.assertEqual(state["fix_rounds"], 0)
        self.assertIsNone(state["check_results"][0]["returncode"])
        self.assertEqual(self.executor.calls, ["product_lead", "engineer"])

    def test_checks_changing_source_cannot_attach_passing_evidence(self):
        self.checks = [[sys.executable, "-c", "from pathlib import Path; Path('README.md').write_text('changed by test')"]]
        self.start()
        state = self.approve()
        self.assertEqual(state["blocked_kind"], "integrity")
        self.assertNotIn("qa", self.executor.calls)

    def test_timeout_is_prerequisite_not_code_failure(self):
        self.checks = [[sys.executable, "-c", "import time; time.sleep(10)"]]
        self.start(timeout_seconds=1)
        state = self.approve()
        self.assertEqual(state["blocked_kind"], "prerequisite")
        self.assertEqual(state["fix_rounds"], 0)
        self.assertIn("timed out", state["reason"])

    def test_sandbox_bootstrap_failure_does_not_trigger_engineer_fix(self):
        self.executor.fail_sandbox_bootstrap = True
        self.start()
        state = self.approve()
        self.assertEqual(state["blocked_kind"], "prerequisite")
        self.assertEqual(state["fix_rounds"], 0)
        self.assertFalse(state["check_results"][0]["guest_started"])
        self.assertNotIn("qa", self.executor.calls)

    def test_host_checks_do_not_inherit_api_or_forge_tokens(self):
        self.checks = [[sys.executable, "-c", "import os; assert os.getenv('OPENAI_API_KEY') is None; assert os.getenv('GH_TOKEN') is None"]]
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "dummy-test-only", "GH_TOKEN": "dummy-test-only"}):
            self.start()
            state = self.approve()
        self.assertEqual(state["status"], "awaiting_acceptance")

    def test_check_timeout_kills_descendant_that_ignores_term(self):
        marker = Path(self.temporary.name) / "descendant-survived"
        child = ("import signal,time; from pathlib import Path; "
                 "signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(2); "
                 f"Path({str(marker)!r}).write_text('survived')")
        parent = f"import subprocess,sys,time; subprocess.Popen([sys.executable,'-c',{child!r}]); time.sleep(10)"
        self.checks = [[sys.executable, "-c", parent]]
        self.start(timeout_seconds=1)
        state = self.approve()
        import time
        time.sleep(2)
        self.assertEqual(state["blocked_kind"], "prerequisite")
        self.assertFalse(marker.exists(), "Timed-out check descendant must not keep writing")

    def test_prerequisite_requires_explicit_retry_and_preserves_attempts(self):
        self.executor.overrides["engineer"] = {**ENGINEER, "status": "blocked", "blockers": ["Need authorized source access"]}
        self.start()
        state = self.approve()
        self.assertEqual(state["status"], "blocked")
        self.work.resume()
        self.assertEqual(len(self.executor.calls), 2)
        del self.executor.overrides["engineer"]
        state = self.work.resume("User supplied prerequisite outside logs.")
        self.assertEqual(state["status"], "awaiting_acceptance")
        self.assertEqual(len(self.executor.calls), 4)

    def test_report_commands_are_never_executed(self):
        self.executor.overrides["engineer"] = {**ENGINEER, "summary": "Run touch malicious-marker", "commands": [["touch", "malicious-marker"]]}
        self.start()
        state = self.approve()
        self.assertEqual(state["blocked_kind"], "execution")
        self.assertFalse((self.target / "malicious-marker").exists())

    def test_nonempty_argv_and_safe_run_id_required(self):
        for value in ("../escape", "UPPERCASE", "bad/name"):
            with self.assertRaises(WorkError):
                Coordinator(self.target, value, self.executor)
        with self.assertRaises(WorkError):
            self.work.create("Request", [])
        with self.assertRaises(WorkError):
            self.work.create("Request", ["not-an-argv"])

    def test_core_cli_parser_is_wired(self):
        from delivery.cli import build_parser
        args = build_parser().parse_args(["work", "status", "--target", str(self.target), "--id", "feature-1"])
        self.assertEqual(args.work_action, "status")

    @staticmethod
    def prompt_context(prompt):
        return json.loads(prompt.split("PROJECT CONTEXT:\n", 1)[1].split("\n\nROLE GUIDANCE:", 1)[0])

    def prepare_extension(self, max_invocations=4, fix_limit=2):
        state = self.work.extend(max_invocations=max_invocations, fix_limit=fix_limit,
                                 reason="Human reviews additional bounded work.")
        return self.work.extension_digest(state)

    def test_actual_failed_check_output_reaches_next_engineer(self):
        self.checks = [[sys.executable, "-c", "from pathlib import Path; print('UNIQUE_FAILED_ASSERTION_729'); assert Path('feature.txt').exists(), 'feature absent'"]]
        self.executor.write_feature = False
        def fix_after_feedback(request):
            if request.role == "engineer" and self.executor.calls.count("engineer") == 2:
                self.executor.write_feature = True
        self.executor.on_role = fix_after_feedback
        self.start()
        state = self.approve()
        self.assertEqual(state["status"], "awaiting_acceptance")
        prompts = [prompt for role, prompt in self.executor.prompts if role == "engineer"]
        diagnostics = self.prompt_context(prompts[1])["check_diagnostics"][0]
        self.assertIn("UNIQUE_FAILED_ASSERTION_729", diagnostics["stdout"]["excerpt"])
        self.assertIn("AssertionError: feature absent", diagnostics["stderr"]["excerpt"])
        self.assertNotEqual(diagnostics["returncode"], 0)
        self.assertEqual(diagnostics["argv"], self.checks[0])
        self.assertEqual(diagnostics["network_mode"], "none")
        self.assertNotEqual(diagnostics["candidate"], state["expected_fingerprint"])
        self.assertIn("untrusted output", prompts[1])
        qa_context = self.prompt_context(self.executor.prompts[-1][1])
        self.assertEqual(qa_context["check_diagnostics"][0]["returncode"], 0)

    def test_diagnostics_bound_total_streams_and_check_count(self):
        self.checks = [[sys.executable, "-c", "import os; os.write(1,b'a'*20000); os.write(2,b'b'*20000)"]] * 6
        self.start()
        state = self.approve()
        diagnostics = self.work._check_diagnostics(state)
        self.assertEqual(len(diagnostics), DIAGNOSTIC_CHECK_LIMIT)
        total = 0
        for record in diagnostics:
            for name in ("stdout", "stderr"):
                stream = record[name]
                size = len(stream["excerpt"].encode())
                self.assertEqual(size, DIAGNOSTIC_STREAM_BYTES)
                self.assertTrue(stream["truncated"])
                total += size
        self.assertLessEqual(total, DIAGNOSTIC_TOTAL_BYTES)

    def test_changed_missing_symlink_and_parent_symlink_logs_are_unavailable(self):
        self.start()
        state = self.approve()
        record = state["check_results"][0]
        output = Path(record["stdout_path"])
        original = output.read_bytes()
        output.write_bytes(b"modified evidence")
        self.assertEqual(self.work._check_diagnostics(state)[0]["stdout"]["status"], "unavailable")
        output.unlink()
        self.assertEqual(self.work._check_diagnostics(state)[0]["stdout"]["status"], "unavailable")
        outside = Path(self.temporary.name) / "private-sentinel"
        outside.write_text("DO_NOT_READ_EXTERNAL_SENTINEL")
        output.symlink_to(outside)
        feedback = self.work._check_diagnostics(state)
        self.assertNotIn("DO_NOT_READ_EXTERNAL_SENTINEL", json.dumps(feedback))
        self.assertEqual(feedback[0]["stdout"]["status"], "unavailable")
        output.unlink()
        output.write_bytes(original)
        directory = output.parent
        moved = directory.with_name(directory.name + "-moved")
        directory.rename(moved)
        directory.symlink_to(moved, target_is_directory=True)
        self.assertEqual(self.work._check_diagnostics(state)[0]["stdout"]["status"], "unavailable")

    def test_unverified_binary_fifo_and_oversized_output_cannot_expand_feedback(self):
        self.start()
        state = self.approve()
        record = state["check_results"][0]
        output = Path(record["stdout_path"])
        record.pop("output_identity")
        self.assertEqual(self.work._check_diagnostics(state)[0]["stdout"]["status"], "unavailable")
        output.write_bytes(b"\xff\x00" * 6000)
        _, identity = self.work._read_owned(record["directory"] + "/stdout.txt", DIAGNOSTIC_FILE_BYTES)
        record["output_identity"] = {"stdout": identity}
        diagnostic = self.work._check_diagnostics(state)[0]["stdout"]
        self.assertEqual(diagnostic["status"], "available")
        self.assertLessEqual(len(diagnostic["excerpt"].encode()), DIAGNOSTIC_STREAM_BYTES)
        output.write_bytes(b"z" * (DIAGNOSTIC_FILE_BYTES + 1))
        self.assertEqual(self.work._check_diagnostics(state)[0]["stdout"]["status"], "unavailable")
        output.unlink()
        os.mkfifo(output)
        self.assertEqual(self.work._check_diagnostics(state)[0]["stdout"]["status"], "unavailable")
        record["directory"] = "../../private-sentinel"
        self.assertEqual(self.work._check_diagnostics(state)[0]["stdout"]["status"], "unavailable")

    def test_call_extension_preserves_authority_and_resumes_only_pending_qa(self):
        self.start(max_invocations=2)
        blocked = self.approve()
        self.assertEqual(blocked["limit_pending"], {"action": "role", "role": "qa", "phase": "qa"})
        old = copy.deepcopy(blocked)
        extension_hash = self.prepare_extension(max_invocations=3)
        self.assertEqual(self.executor.calls, ["product_lead", "engineer"])
        self.assertEqual(self.work.resume()["status"], "blocked")
        approved = self.work.approve_extension(extension_hash, "fixture-human")
        self.assertEqual(approved["status"], "ready")
        self.assertEqual(self.executor.calls, ["product_lead", "engineer"])
        self.assertEqual(approved["definition"], old["definition"])
        self.assertEqual(approved["approval"], old["approval"])
        self.assertEqual(approved["check_results"], old["check_results"])
        self.assertEqual(approved["attempts"], old["attempts"])
        self.assertEqual(approved["events"][:len(old["events"])], old["events"])
        self.work = Coordinator(self.target, "feature-1", self.executor)
        result = self.work.resume()
        self.assertEqual(result["status"], "awaiting_acceptance")
        self.assertEqual(self.executor.calls, ["product_lead", "engineer", "qa"])
        self.assertEqual(len(self.executor.check_modes), 1)
        self.assertEqual(result["fix_rounds"], 0)
        self.assertEqual(self.work.effective_limits(result), {"max_invocations": 3, "fix_limit": 2})
        with self.assertRaises(WorkError):
            self.work.approve_extension(extension_hash, "fixture-human")

    def test_zero_fix_extension_counts_exactly_one_fix_then_new_checks(self):
        self.executor.write_feature = False
        self.start(fix_limit=0)
        blocked = self.approve()
        self.assertEqual(blocked["phase"], "checks")
        self.assertEqual(blocked["fix_rounds"], 0)
        old_check = copy.deepcopy(blocked["check_results"][0])
        extension_hash = self.prepare_extension(max_invocations=7, fix_limit=1)
        approved = self.work.approve_extension(extension_hash, "fixture-human")
        self.assertEqual(approved["fix_rounds"], 1)
        self.assertEqual(approved["phase"], "engineer")
        self.assertEqual(approved["check_results"][0], old_check)
        self.executor.write_feature = True
        result = self.work.resume()
        self.assertEqual(result["status"], "awaiting_acceptance")
        self.assertEqual(result["fix_rounds"], 1)
        self.assertEqual(self.executor.calls, ["product_lead", "engineer", "engineer", "qa"])
        self.assertTrue(any(event["event"] == "check.finished" and event["detail"] == old_check for event in result["events"]))

    def test_already_counted_fix_waiting_for_call_is_not_counted_twice(self):
        self.executor.write_feature = False
        self.start(max_invocations=2, fix_limit=1)
        blocked = self.approve()
        self.assertEqual(blocked["fix_rounds"], 1)
        self.assertEqual(blocked["limit_pending"]["action"], "role")
        extension_hash = self.prepare_extension(max_invocations=4, fix_limit=1)
        self.work.approve_extension(extension_hash, "fixture-human")
        self.executor.write_feature = True
        result = self.work.resume()
        self.assertEqual(result["status"], "awaiting_acceptance")
        self.assertEqual(result["fix_rounds"], 1)

    def test_qa_fix_limit_extension_does_not_repeat_old_qa_before_fix(self):
        self.executor.overrides["qa"] = {**QA, "verdict": "changes_requested", "findings": [{"severity": "blocking", "description": "Fix required", "path": "feature.txt"}]}
        self.start(fix_limit=0)
        blocked = self.approve()
        self.assertEqual(blocked["limit_pending"]["action"], "fix")
        extension_hash = self.prepare_extension(max_invocations=7, fix_limit=1)
        self.work.approve_extension(extension_hash, "fixture-human")
        del self.executor.overrides["qa"]
        result = self.work.resume()
        self.assertEqual(result["status"], "awaiting_acceptance")
        self.assertEqual(self.executor.calls, ["product_lead", "engineer", "qa", "engineer", "qa"])

    def test_multiple_extensions_are_cumulative_across_reload(self):
        self.executor.write_feature = False
        self.start(max_invocations=2, fix_limit=1)
        self.approve()
        first = self.prepare_extension(max_invocations=3, fix_limit=1)
        self.work.approve_extension(first, "first-human")
        self.executor.write_feature = True
        blocked = self.work.resume()
        self.assertEqual(blocked["phase"], "qa")
        self.assertEqual(blocked["fix_rounds"], 1)
        second = self.prepare_extension(max_invocations=4, fix_limit=1)
        self.work.approve_extension(second, "second-human")
        self.work = Coordinator(self.target, "feature-1", self.executor)
        result = self.work.resume()
        self.assertEqual(result["status"], "awaiting_acceptance")
        self.assertEqual(result["definition"]["max_invocations"], 2)
        self.assertEqual(len(result["extensions"]), 2)
        self.assertEqual(len(result["attempts"]), 4)
        self.assertEqual(result["fix_rounds"], 1)

    def test_extension_refuses_bad_budgets_and_does_not_reset_history(self):
        self.start(max_invocations=2)
        blocked = self.approve()
        before = copy.deepcopy(blocked)
        for calls, fixes in ((2, 2), (1, 3), (21, 2), (3, 6), (3, 1), (True, 2), (3.0, 2)):
            with self.subTest(calls=calls, fixes=fixes), self.assertRaises(WorkError):
                self.prepare_extension(calls, fixes)
        with self.assertRaises(WorkError):
            self.work.extend(max_invocations=3, fix_limit=2, reason=" ")
        self.assertEqual(self.work.load(), before)

    def test_extension_wrong_hash_empty_actor_artifact_edit_and_source_drift_refused(self):
        self.start(max_invocations=2)
        self.approve()
        extension_hash = self.prepare_extension(max_invocations=3)
        for value, actor in (("wrong", "human"), (extension_hash, " ")):
            with self.assertRaises(WorkError):
                self.work.approve_extension(value, actor)
        artifact = self.work.directory / "extensions/01.md"
        original = artifact.read_text()
        artifact.write_text("Changed limits")
        with self.assertRaises(WorkError):
            self.work.approve_extension(extension_hash, "human")
        artifact.write_text(original)
        (self.target / "feature.txt").write_text("external drift")
        with self.assertRaises(WorkError):
            self.work.approve_extension(extension_hash, "human")
        self.assertEqual(self.executor.calls, ["product_lead", "engineer"])

    def test_stale_checkpoint_or_event_history_refuses_extension_approval(self):
        self.start(max_invocations=2)
        self.approve()
        extension_hash = self.prepare_extension(max_invocations=3)
        state = self.work.load()
        original = copy.deepcopy(state)
        state["reports"]["engineer"]["summary"] = "Different checkpoint"
        self.work.state_path.write_text(json.dumps(state))
        with self.assertRaises(WorkError):
            self.work.approve_extension(extension_hash, "human")
        self.work.state_path.write_text(json.dumps(original))
        self.work.save(original, "operator.unrelated_event")
        with self.assertRaises(WorkError):
            self.work.approve_extension(extension_hash, "human")

    def test_limit_extension_cannot_bypass_other_states_or_ambiguous_legacy_stop(self):
        self.start(max_invocations=2)
        blocked = self.approve()
        for status, kind, inflight in (("accepted", "limit", None), ("awaiting_acceptance", "limit", None),
                                       ("interrupted", "limit", None), ("blocked", "prerequisite", None),
                                       ("blocked", "execution", None), ("blocked", "integrity", None),
                                       ("blocked", "limit", {"role": "engineer"})):
            state = copy.deepcopy(blocked)
            state.update(status=status, blocked_kind=kind, inflight=inflight)
            self.work.state_path.write_text(json.dumps(state))
            with self.subTest(status=status, kind=kind), self.assertRaises(WorkError):
                self.prepare_extension(max_invocations=3)
        blocked.pop("limit_pending")
        self.work.state_path.write_text(json.dumps(blocked))
        with self.assertRaises(WorkError):
            self.prepare_extension(max_invocations=3)
        self.assertEqual(len(self.executor.calls), 2)

    def test_extension_metadata_or_review_json_edits_and_lock_are_refused(self):
        self.start(max_invocations=2)
        self.approve()
        extension_hash = self.prepare_extension(max_invocations=3)
        with self.work.locked(), self.assertRaises(WorkError):
            self.work.approve_extension(extension_hash, "human")
        artifact = self.work.directory / "extensions/01.json"
        original = artifact.read_text()
        artifact.write_text('{}')
        with self.assertRaises(WorkError):
            self.work.approve_extension(extension_hash, "human")
        artifact.write_text(original)
        self.work.approve_extension(extension_hash, "human")
        state = self.work.load()
        state["extensions"][0]["proposal"]["proposed_limits"]["max_invocations"] = 20
        self.work.state_path.write_text(json.dumps(state))
        with self.assertRaises(WorkError):
            self.work.resume()

    def test_recovery_retains_approved_extensions_and_cumulative_totals(self):
        self.start(max_invocations=2)
        self.approve()
        extension_hash = self.prepare_extension(max_invocations=4)
        self.work.approve_extension(extension_hash, "human")
        (self.target / "README.md").write_text("Reviewed external change")
        recovered = self.work.recover("Inspected external source change", True)
        self.assertEqual(recovered["status"], "awaiting_scope")
        self.assertIsNone(recovered["approval"])
        self.assertEqual(len(recovered["attempts"]), 2)
        self.assertEqual(self.work.effective_limits(self.work.load())["max_invocations"], 4)
        result = self.work.approve(self.work.scope_digest(recovered), "human")
        self.assertEqual(result["status"], "awaiting_acceptance")
        self.assertEqual(len(result["attempts"]), 4)

    def test_extension_cli_help_status_and_approval_are_no_execution(self):
        from delivery.cli import build_parser
        from delivery.work_cli import handle_work
        self.start(max_invocations=2)
        self.approve()
        parser = build_parser()
        common = ["--target", str(self.target), "--id", "feature-1"]
        args = parser.parse_args(["work", "extend", *common, "--max-invocations", "3", "--fix-limit", "2", "--reason", "Human reviewed"])
        output = io.StringIO()
        with mock.patch("sys.stdout", output):
            self.assertEqual(handle_work(args, self.executor), 2)
        self.assertIn("extension hash:", output.getvalue())
        self.assertIn("original limits: 2", output.getvalue())
        extension_hash = self.work.extension_digest(self.work.load())
        args = parser.parse_args(["work", "approve-extension", *common, "--extension-hash", extension_hash, "--actor", "fixture-human"])
        with mock.patch("sys.stdout", output):
            self.assertEqual(handle_work(args, self.executor), 2)
        self.assertIn("no role or check executed", output.getvalue())
        self.assertEqual(self.executor.calls, ["product_lead", "engineer"])


if __name__ == "__main__":
    unittest.main()
