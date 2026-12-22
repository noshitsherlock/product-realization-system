#!/usr/bin/env python3
"""Stopped-attempt recovery: real child liveness/Git, explicitly synthetic roles."""

from __future__ import annotations

import json
import os
import signal
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]

from delivery.dashboard import Dashboard
from delivery.interruption_recovery import InterruptionRecovery
from delivery.work import WorkError
import test_work_coordinator as coordinator_fixture


class InterruptionRecoveryTests(unittest.TestCase):
    def build(self, phase='product_lead', live=False):
        case = coordinator_fixture.CoordinatorTests(); case.setUp(); self.addCleanup(case.doCleanups)
        if phase != 'product_lead':
            case.start()
        def interrupt(request):
            if request.role == phase:
                raise KeyboardInterrupt('Synthetic abrupt host interruption')
        case.executor.on_role = interrupt
        with self.assertRaises(KeyboardInterrupt):
            case.start() if phase == 'product_lead' else case.approve()
        case.executor.on_role = None
        state = case.work.load()
        directory = case.work.directory / state['inflight']['directory']; directory.mkdir(parents=True, exist_ok=True)
        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)' if live else 'pass'], start_new_session=True)
        if live:
            def cleanup():
                if child.poll() is None: child.terminate()
                child.wait(timeout=5)
            self.addCleanup(cleanup)
        else:
            child.wait(timeout=5)
        path = directory / 'process.json'
        path.write_text(json.dumps({'pid': child.pid, 'completed': False}))
        case.child = child; case.process_path = path; case.recovery = InterruptionRecovery(case.work)
        return case

    def test_passive_review_has_no_mutation_dispatch_or_refund(self):
        case = self.build(); before = case.work.state_path.read_bytes(); calls = list(case.executor.calls)
        first = case.recovery.view(); second = case.recovery.view()
        self.assertTrue(first['can_recover']); self.assertEqual(first, second)
        self.assertEqual(case.work.state_path.read_bytes(), before); self.assertEqual(case.executor.calls, calls)
        self.assertEqual(len(case.work.load()['attempts']), 1)

    def test_recovery_before_proposal_requires_separate_planning_action(self):
        case = self.build(); state = case.work.load(); review = case.recovery.view(); calls = list(case.executor.calls)
        result = case.recovery.recover(review['review_hash'], 'Fixture operator', '', True)
        self.assertEqual((result['status'], result['phase']), ('ready', 'lead'))
        self.assertIsNone(result['approval']); self.assertIsNone(result['inflight'])
        self.assertEqual(result['attempts'], state['attempts']); self.assertEqual(result['definition'], state['definition'])
        self.assertEqual(result['fix_rounds'], state['fix_rounds']); self.assertEqual(case.executor.calls, calls)
        self.assertEqual(result['events'][-1]['detail']['actor'], 'Fixture operator')
        self.assertFalse(case.recovery.view()['available'])
        self.assertEqual(Dashboard.allowed_actions(result), ['resume'])

    def test_existing_scope_must_be_approved_again_without_changing_attempts(self):
        case = self.build('engineer'); state = case.work.load(); calls = list(case.executor.calls)
        result = case.recovery.recover(case.recovery.view()['review_hash'], 'Fixture operator', 'Stopped unchanged attempt reviewed.', True)
        self.assertEqual((result['status'], result['phase']), ('awaiting_scope', 'engineer'))
        self.assertEqual(result['proposal'], state['proposal']); self.assertIsNone(result['approval'])
        self.assertEqual(result['attempts'], state['attempts']); self.assertEqual(case.executor.calls, calls)

    def test_live_process_remains_blocked_until_it_exits(self):
        case = self.build(live=True); before = case.work.state_path.read_bytes()
        view = case.recovery.view(); self.assertFalse(view['can_recover']); self.assertIn('still alive', view['reason'])
        self.assertFalse(case.recovery.view(active=True)['available'])
        with self.assertRaises(WorkError): case.recovery.recover('0'*64, 'Fixture operator', 'Cannot duplicate process.', True)
        self.assertEqual(case.work.state_path.read_bytes(), before)
        case.child.terminate(); case.child.wait(timeout=5)
        self.assertTrue(case.recovery.view()['can_recover'])

    def test_dead_leader_with_live_owned_descendant_cannot_recover(self):
        case = self.build()
        helper = "import time; time.sleep(20)"
        code = "import subprocess,sys; p=subprocess.Popen([sys.executable,'-c'," + repr(helper) + "],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); print(p.pid,flush=True)"
        leader = subprocess.Popen([sys.executable, '-c', code], start_new_session=True, stdout=subprocess.PIPE, text=True)
        descendant = int(leader.stdout.readline().strip()); leader.stdout.close(); leader.wait(timeout=5)
        def cleanup_group():
            try: os.killpg(leader.pid, signal.SIGTERM)
            except ProcessLookupError: pass
        self.addCleanup(cleanup_group)
        case.process_path.write_text(json.dumps({'pid': leader.pid, 'process_group': leader.pid, 'completed': True}))
        before = case.work.state_path.read_bytes()
        self.assertFalse(case.recovery.view()['can_recover'])
        with self.assertRaises(WorkError): case.recovery.recover('0'*64, 'Fixture operator', '', True)
        self.assertEqual(case.work.state_path.read_bytes(), before)

    def test_missing_unsafe_malformed_or_partial_source_evidence_refuses(self):
        for variant in ['missing', 'symlink', 'malformed', 'pid', 'completed', 'source']:
            with self.subTest(variant=variant):
                case = self.build(); before = case.work.state_path.read_bytes()
                if variant == 'missing': case.process_path.unlink()
                elif variant == 'symlink':
                    backup = case.process_path.with_suffix('.saved'); case.process_path.rename(backup); case.process_path.symlink_to(backup)
                elif variant == 'malformed': case.process_path.write_text('{')
                elif variant == 'pid': case.process_path.write_text(json.dumps({'pid': True, 'completed': False}))
                elif variant == 'completed': case.process_path.write_text(json.dumps({'pid': case.child.pid}))
                elif variant == 'source': (case.target / 'README.md').write_text('Unreviewed partial changes')
                self.assertFalse(case.recovery.view()['can_recover'])
                with self.assertRaises(WorkError): case.recovery.recover('0'*64, 'Fixture operator', 'No uncertain replay.', True)
                self.assertEqual(case.work.state_path.read_bytes(), before)

    def test_stale_review_and_missing_consent_cannot_recover(self):
        for variant in ['review', 'state', 'actor', 'reason', 'consent']:
            with self.subTest(variant=variant):
                case = self.build(); review = case.recovery.view(); token = review['review_hash']; actor = 'Fixture operator'; reason = 'Reviewed stopped attempt'; confirmed = True
                if variant == 'review': token = '0'*64
                elif variant == 'state':
                    value = case.work.load(); value['reason'] = 'Changed checkpoint'; case.work.state_path.write_text(json.dumps(value))
                elif variant == 'actor': actor = ''
                elif variant == 'reason': reason = None
                else: confirmed = False
                before = case.work.state_path.read_bytes()
                with self.assertRaises(WorkError): case.recovery.recover(token, actor, reason, confirmed)
                self.assertEqual(case.work.state_path.read_bytes(), before)

    def test_shared_dashboard_action_is_model_free_and_projects_attention(self):
        case = self.build(); dashboard = Dashboard({'Fixture': case.target}, executor_factory=lambda target: case.executor)
        self.addCleanup(dashboard.close); calls = list(case.executor.calls)
        value = dashboard.detail('project-1', 'feature-1')
        self.assertEqual(value['recovery']['next']['target'], 'interruption-recovery')
        self.assertEqual(value['presentation']['section'], 'needs_decision')
        review = value['interruption_recovery']
        job = dashboard.submit('project-1', 'feature-1', {'action': 'recover-interrupted', 'review_hash': review['review_hash'], 'actor': 'Fixture operator', 'reason': 'Reviewed stopped host attempt.', 'confirmed': True})
        dashboard._future.result(timeout=5)
        self.assertEqual(dashboard.job()['status'], 'completed'); self.assertEqual(case.executor.calls, calls)
        self.assertEqual(case.work.load()['status'], 'ready')


if __name__ == '__main__':
    unittest.main()
