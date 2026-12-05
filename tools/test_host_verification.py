#!/usr/bin/env python3
"""Host verification contracts with disposable source and clearly synthetic evidence."""
from __future__ import annotations

import copy
import fcntl
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from delivery.host_verification import HostVerification
from delivery.work import Coordinator, WorkError, source_fingerprint
from test_work_coordinator import FixtureExecutor, QA

HELPER = r'''
import json,sys,time
from pathlib import Path
out=Path(sys.argv[1]);mode=sys.argv[2]
status='passed'
if mode=='guided':
 (out/'progress.json').write_text(json.dumps({'status':'action_required','step':'inspect','label':'Inspect fixture','instructions':'Perform the fixture action, then capture.','can_capture':True,'can_next':False,'can_cancel':True}))
 end=time.monotonic()+8
 while time.monotonic()<end:
  if (out/'control.json').exists():
   command=json.loads((out/'control.json').read_text())
   if command['action']=='cancel':status='cancelled';break
   if command['action']=='capture':break
  time.sleep(.02)
 else:status='blocked'
if mode=='change-source':Path('changed-by-helper.txt').write_text('Source changed')
(out/'proof.txt').write_text('Observed synthetic host subprocess fixture, not native GUI evidence.')
report={'status':status,'summary':'Synthetic host verification '+status,'observations':[{'id':'native-case','status':'passed' if status=='passed' else 'blocked','evidence':'Actual synthetic subprocess wrote proof.txt.'}],'artifacts':[{'path':'proof.txt','description':'Synthetic observed artifact'}]}
if mode=='missing-observation':report['observations']=[]
if mode=='missing-artifact':report['artifacts']=[]
if mode in ('managed-journal','managed-receipt'):
 name='journal.json' if mode=='managed-journal' else 'receipt.json'
 if name=='receipt.json':(out/name).write_text('{}')
 report['artifacts']=[{'path':name,'description':'Protocol metadata must not become evidence.'}]
if mode=='symlink-artifact':
 (out/'proof.txt').unlink();(out/'proof.txt').symlink_to(Path('README.md').resolve())
(out/'report.json').write_text(json.dumps(report))
raise SystemExit(5 if mode=='bad-exit' else 0)
'''


class HostVerificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.target = self.base / "product"
        self.target.mkdir()
        subprocess.run(["git", "init", "-q", str(self.target)], check=True)
        (self.target / "README.md").write_text("Preserved fixture source\n")
        self.executor = FixtureExecutor(self.target)
        self.executor.overrides["qa"] = dict(QA, verdict="blocked", blockers=["Host fixture observation is missing."])
        self.work = Coordinator(self.target, "native-fixture", self.executor)
        state = self.work.create("Verify a synthetic host prerequisite", [[sys.executable, "-c", "pass"]])
        self.state = self.work.approve(self.work.scope_digest(state), "fixture-only")
        self.assertEqual(self.state["blocked_kind"], "prerequisite")
        self.helper = self.base / "helper.py"
        self.helper.write_text(HELPER)
        self.host = HostVerification(self.work, active=lambda: True)

    def register(self, mode="passed"):
        return self.host.register({"schema_version": 1, "id": "fixture-v1", "title": "Synthetic host verification",
                                   "description": "Run only a disposable subprocess fixture.", "effects": ["Write bounded synthetic evidence in protected metadata."],
                                   "checks": [{"id": "native-case", "title": "Observe synthetic host subprocess evidence"}],
                                   "argv": [sys.executable, "{recipe_root}/helper.py", "{output}", mode],
                                   "files": [{"source": str(self.helper), "path": "helper.py"}], "timeout_seconds": 10}, "fixture-only")

    def perform(self, mode="passed"):
        recipe = self.register(mode)
        self.host.reserve(recipe["recipe_hash"], recipe["candidate"], "fixture-only")
        return self.host.perform()

    def test_recipe_review_and_reads_do_not_execute_or_change_coordinator(self):
        before = self.work.state_path.read_bytes()
        calls = list(self.executor.calls)
        recipe = self.register()
        self.assertTrue(recipe["can_run"])
        self.assertEqual(self.host.view()["checks"][0]["id"], "native-case")
        self.assertEqual(self.work.state_path.read_bytes(), before)
        self.assertEqual(self.executor.calls, calls)
        with self.assertRaises(WorkError):
            self.host.reserve("stale", recipe["candidate"], "fixture-only")
        with self.assertRaises(WorkError):
            self.work.resume("I typed that the problem is resolved")
        self.assertEqual(self.executor.calls, calls)

    def test_managed_journal_and_receipt_cannot_be_evidence(self):
        for mode in ('managed-journal', 'managed-receipt'):
            with self.subTest(mode=mode):
                result = self.perform(mode)
                self.assertEqual(result['status'], 'failed')
                self.assertFalse(result['can_continue'])
                self.assertIn('managed state', result['error'])
                self.assertIsNone(result.get('receipt_hash'))
                self.assertEqual(len(self.executor.calls), 3)

    def test_snapshot_bytes_and_exact_pass_receipt_continue_only_qa(self):
        recipe = self.register()
        self.helper.write_text("raise SystemExit('Changed original helper must not run')")
        self.host.reserve(recipe["recipe_hash"], recipe["candidate"], "fixture-only")
        result = self.host.perform()
        self.assertEqual(result["status"], "passed")
        self.assertTrue(result["can_continue"])
        self.assertEqual(len(self.executor.calls), 3)
        self.executor.overrides.pop("qa")
        state = self.work.resume(verification_receipt=result["receipt_hash"])
        self.assertEqual(state["status"], "awaiting_acceptance")
        self.assertEqual(self.executor.calls, ["product_lead", "engineer", "qa", "qa"])
        self.assertEqual(state["fix_rounds"], 0)
        self.assertIn("host_verification_evidence", self.executor.prompts[-1][1])
        self.assertIn("Synthetic host verification passed", self.executor.prompts[-1][1])
        self.assertEqual(self.host.view()["status"], "continued")
        self.assertFalse(self.host.view()["can_continue"])
        self.assertIsNone(state.get("acceptance"))
        repeated = self.work.resume(verification_receipt=result["receipt_hash"])
        self.assertEqual(repeated["status"], "awaiting_acceptance")
        self.assertEqual(len(self.executor.calls), 4)

    def test_no_report_only_or_nonzero_exit_pass(self):
        for mode in ("missing-observation", "missing-artifact", "bad-exit", "symlink-artifact"):
            with self.subTest(mode=mode):
                result = self.perform(mode)
                self.assertNotEqual(result["status"], "passed")
                self.assertFalse(result["can_continue"])
                self.assertFalse(result.get("receipt_hash"))

    def test_source_change_refuses_pass(self):
        result = self.perform("change-source")
        self.assertFalse(result["can_continue"])
        self.assertNotEqual(result["status"], "passed")
        self.assertEqual(len(self.executor.calls), 3)

    def test_stale_recipe_source_and_artifacts_refuse_continuation(self):
        recipe = self.register()
        self.host.reserve(recipe["recipe_hash"], recipe["candidate"], "fixture-only")
        with self.assertRaises(WorkError):
            self.host.reserve(recipe["recipe_hash"], recipe["candidate"], "fixture-only")
        result = self.host.perform()
        proof = self.host.directory / "attempts" / result["attempt_id"] / "proof.txt"
        proof.write_text("Tampered artifact")
        self.assertFalse(self.host.view()["can_continue"])
        with self.assertRaises(WorkError):
            self.work.resume(verification_receipt=result["receipt_hash"])

    def test_guided_capture_and_cancel_are_typed_and_candidate_bound(self):
        recipe = self.register("guided")
        reserved = self.host.reserve(recipe["recipe_hash"], recipe["candidate"], "fixture-only")
        thread = threading.Thread(target=self.host.perform)
        thread.start()
        self.addCleanup(lambda: thread.join(timeout=10))
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            view = self.host.view()
            if view.get("can_capture"):
                break
            time.sleep(.02)
        self.assertTrue(view["can_capture"])
        with self.assertRaises(WorkError):
            self.host.step(reserved["attempt_id"], "wrong-step", "capture")
        self.host.step(reserved["attempt_id"], "inspect", "capture")
        thread.join(timeout=5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(self.host.view()["status"], "passed")

    def test_fast_capture_finalization_waits_for_the_controller_journal_lock(self):
        """A real fast fixture may finish before step() releases its journal lock."""
        recipe = self.register('guided')
        reserved = self.host.reserve(recipe['recipe_hash'], recipe['candidate'], 'fixture-only')
        before_source = source_fingerprint(self.target)
        before_state = self.work.state_path.read_bytes()
        before_calls = list(self.executor.calls)
        step_holds_lock = threading.Event()
        release_step = threading.Event()
        contention = threading.Event()
        worker_finished = threading.Event()
        result, errors = {}, {}
        original_save = self.host._save_journal
        original_flock = fcntl.flock

        def held_controller_save(journal):
            if journal.get('status') == 'running' and journal.get('control_sequence') == 1:
                # control.json is already atomically published; leave the real
                # controller lock held while the subprocess consumes it/exits.
                step_holds_lock.set()
                if not release_step.wait(4):
                    raise AssertionError('Owned controller gate was not released')
            return original_save(journal)

        def observed_flock(fd, operation):
            try:
                return original_flock(fd, operation)
            except BlockingIOError:
                if threading.current_thread() is worker and step_holds_lock.is_set():
                    contention.set()
                raise

        def perform():
            try:
                result['view'] = self.host.perform()
            except Exception as error:
                errors['worker'] = error
            finally:
                worker_finished.set()

        def capture():
            try:
                self.host.step(reserved['attempt_id'], 'inspect', 'capture')
            except Exception as error:
                errors['controller'] = error

        worker = threading.Thread(target=perform, name='qa-owned-finalizer')
        controller = threading.Thread(target=capture, name='qa-owned-controller')
        with mock.patch.object(self.host, '_save_journal', side_effect=held_controller_save), \
                mock.patch('delivery.host_verification.fcntl.flock', side_effect=observed_flock):
            try:
                worker.start()
                deadline = time.monotonic() + 4
                while time.monotonic() < deadline and not self.host.view().get('can_capture'):
                    time.sleep(.01)
                self.assertTrue(self.host.view().get('can_capture'), errors)
                controller.start()
                self.assertTrue(step_holds_lock.wait(2), errors)
                self.assertTrue(contention.wait(2), errors)
                self.assertFalse(worker_finished.wait(.1),
                    f'Transient controller contention must not fail finalization: {errors}')
            finally:
                release_step.set()
                if controller.ident is not None:
                    controller.join(timeout=5)
                worker.join(timeout=5)
        self.assertFalse(worker.is_alive())
        self.assertFalse(controller.is_alive())
        self.assertEqual(errors, {})
        self.assertEqual(result['view']['status'], 'passed')
        self.assertTrue(result['view']['receipt_hash'])
        self.assertEqual(len(list((self.host.directory / 'attempts').glob('*/receipt.json'))), 1)
        self.assertEqual(source_fingerprint(self.target), before_source)
        self.assertEqual(self.work.state_path.read_bytes(), before_state)
        self.assertEqual(self.executor.calls, before_calls)
        with self.assertRaises(WorkError):
            self.host.perform()

    def test_external_lock_refuses_immediately_and_bounded_wait_expires_without_mutation(self):
        before_state = self.work.state_path.read_bytes()
        before_source = source_fingerprint(self.target)
        attempts = []

        def acquire(options, finished):
            started = time.monotonic()
            try:
                with self.host.locked(**options):
                    attempts.append(('unexpected_acquisition', 0))
            except Exception as error:
                attempts.append((error, time.monotonic() - started))
            finally:
                finished.set()

        with self.host.locked():
            for options in ({}, {'wait_seconds': .08}):
                with self.subTest(options=options):
                    finished = threading.Event()
                    thread = threading.Thread(target=acquire, args=(options, finished))
                    thread.start()
                    try:
                        self.assertTrue(finished.wait(1), 'Lock acquisition exceeded its explicit bound')
                    finally:
                        thread.join(timeout=1)
                    self.assertFalse(thread.is_alive())
                    error, elapsed = attempts[-1]
                    self.assertIsInstance(error, WorkError)
                    if options:
                        self.assertGreaterEqual(elapsed, .06)
                    else:
                        self.assertLess(elapsed, .5)
        self.assertEqual(self.work.state_path.read_bytes(), before_state)
        self.assertEqual(source_fingerprint(self.target), before_source)
        self.assertFalse((self.host.directory / 'journal.json').exists())

    def test_uncertain_reservation_is_not_replayed_and_recovery_is_explicit(self):
        recipe = self.register()
        self.host.reserve(recipe["recipe_hash"], recipe["candidate"], "fixture-only")
        restarted = HostVerification(self.work, active=lambda: False)
        self.assertEqual(restarted.view()["status"], "interrupted")
        with self.assertRaises(WorkError):
            restarted.reserve(recipe["recipe_hash"], recipe["candidate"], "fixture-only")
        with self.assertRaises(WorkError):
            restarted.perform()
        with self.assertRaises(WorkError):
            restarted.recover("Inspected disposable fixture", False)
        recovered = restarted.recover("Inspected disposable fixture", True)
        self.assertEqual(recovered["status"], "cancelled")
        self.assertTrue(recovered["can_run"])

    def test_new_candidate_after_fix_does_not_consume_a_phantom_qa_call(self):
        result = self.perform()
        failed = copy.deepcopy(QA)
        failed.update(verdict="changes_requested", blockers=[])
        failed["acceptance"][0]["verdict"] = "fail"
        self.executor.overrides["qa"] = failed
        def mutate(request):
            if request.role == "engineer":
                (self.target / "fixed.txt").write_text("New fixture candidate")
        self.executor.on_role = mutate
        state = self.work.resume(verification_receipt=result["receipt_hash"])
        self.assertEqual(state["status"], "blocked")
        self.assertEqual(state["blocked_kind"], "prerequisite")
        self.assertIsNone(state["inflight"])
        self.assertEqual(self.executor.calls, ["product_lead", "engineer", "qa", "qa", "engineer"])
        self.assertFalse(self.host.view()["can_continue"])

    def test_host_artifact_integrity_is_required_at_acceptance(self):
        result = self.perform()
        self.executor.overrides.pop("qa")
        state = self.work.resume(verification_receipt=result["receipt_hash"])
        self.assertEqual(state["status"], "awaiting_acceptance")
        artifact = self.host.directory / "attempts" / result["attempt_id"] / "proof.txt"
        artifact.write_text("Evidence changed after QA")
        with self.assertRaises(WorkError):
            self.work.accept(state["expected_fingerprint"], "fixture-only")
        self.assertIsNone(self.work.load().get("acceptance"))

    def test_host_artifact_changed_during_qa_does_not_reach_handoff(self):
        result = self.perform()
        self.executor.overrides.pop("qa")
        artifact = self.host.directory / "attempts" / result["attempt_id"] / "proof.txt"
        def mutate(request):
            if request.role == "qa":
                artifact.write_text("Evidence changed during the fixture QA role")
        self.executor.on_role = mutate
        state = self.work.resume(verification_receipt=result["receipt_hash"])
        self.assertEqual(state["status"], "blocked")
        self.assertEqual(state["blocked_kind"], "prerequisite")
        self.assertIn("changed during QA", state["reason"])
        self.assertIsNone(state.get("acceptance"))

    def test_missing_required_recipe_cannot_fall_back_to_unverified_text(self):
        self.register()
        (self.host.directory / "recipe.json").unlink()
        self.assertTrue(self.host.view()["configured"])
        self.assertFalse(self.host.view()["can_continue"])
        with self.assertRaises(WorkError):
            self.work.resume("Pretend the native check happened")
        self.assertEqual(len(self.executor.calls), 3)

    def test_new_reviewed_recipe_keeps_prior_pass_as_history_and_requires_new_run(self):
        passed = self.perform()
        reviewed = self.register("guided")
        self.assertEqual(reviewed["status"], "review")
        self.assertTrue(reviewed["can_run"])
        self.assertFalse(reviewed["can_continue"])
        self.assertEqual(reviewed["previous_attempt"]["attempt_id"], passed["attempt_id"])
        with self.assertRaises(WorkError):
            self.work.resume(verification_receipt=passed["receipt_hash"])
        reserved = self.host.reserve(reviewed["recipe_hash"], reviewed["candidate"], "fixture-only")
        self.assertNotEqual(reserved["attempt_id"], passed["attempt_id"])
        self.assertFalse(reserved["can_continue"])


if __name__ == "__main__":
    unittest.main()
