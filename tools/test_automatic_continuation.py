#!/usr/bin/env python3
"""Finite automatic continuation: real owned helpers/Git and synthetic AI roles."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import threading
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from delivery.automatic_continuation import AutomaticContinuation
from delivery.dashboard import Dashboard
from delivery.host_verification import HostVerification
from delivery.work import WorkError, source_fingerprint
import test_host_verification as host_fixture
import test_work_coordinator as coordinator_fixture


class AutomaticContinuationTests(unittest.TestCase):
    def build(self, mode='passed', recipe_id='gui-filter-preferences-v1'):
        fixture = host_fixture.HostVerificationTests(); fixture.setUp(); self.addCleanup(fixture.doCleanups)
        fixture.executor.overrides.pop('qa')
        fixture.recipe = fixture.host.register({'schema_version': 1, 'id': recipe_id,
            'title': 'Explicit synthetic automatic helper', 'description': 'Core authority fixture only; no GUI or real product proof.',
            'effects': ['Write owned synthetic proof only.'], 'checks': [{'id': 'native-case', 'title': 'Synthetic subprocess observed'}],
            'argv': [sys.executable, '{recipe_root}/helper.py', '{output}', mode],
            'files': [{'source': str(fixture.helper), 'path': 'helper.py'}], 'timeout_seconds': 10}, 'Synthetic recipe reviewer')
        fixture.live = [False]
        fixture.automatic = AutomaticContinuation(fixture.work, session='test-launch', active=lambda: fixture.live[0])
        return fixture

    def prepare(self, case):
        candidate = case.work.load()['expected_fingerprint']
        review = case.automatic.prepare(candidate)
        return candidate, review

    def start(self, case):
        candidate, review = self.prepare(case)
        journal = case.automatic.reserve(candidate, review['review_hash'], 'Synthetic operator', True)
        case.live[0] = True
        return journal

    def snapshot(self, case):
        return {'source': source_fingerprint(case.target), 'state': case.work.state_path.read_bytes(), 'roles': list(case.executor.calls)}

    def test_already_approved_ready_engineering_uses_existing_checks_qa_and_new_candidate(self):
        fixture = coordinator_fixture.CoordinatorTests(); fixture.setUp(); self.addCleanup(fixture.doCleanups)
        state = fixture.start()
        # Explicit fixture pause immediately after ordinary scope approval;
        # the later real coordinator continuation still owns every phase.
        with mock.patch.object(fixture.work, '_advance', side_effect=lambda state: state):
            ready = fixture.work.approve(fixture.work.scope_digest(state), 'Synthetic exact scope reviewer')
        self.assertEqual((ready['status'], ready['phase']), ('ready', 'engineer'))
        live = [False]
        service = AutomaticContinuation(fixture.work, session='ready-fixture', active=lambda:live[0])
        review = service.prepare(ready['expected_fingerprint'])
        self.assertEqual(review['binding']['operation'], 'resume_approved')
        service.reserve(ready['expected_fingerprint'], review['review_hash'], 'Synthetic operator', True)
        live[0] = True
        result = service.perform()
        self.assertEqual(result['status'], 'completed')
        after = fixture.work.load()
        self.assertNotEqual(after['expected_fingerprint'], ready['expected_fingerprint'])
        self.assertEqual(after['status'], 'awaiting_acceptance')
        self.assertEqual(fixture.executor.calls, ['product_lead', 'engineer', 'qa'])
        self.assertFalse(after.get('acceptance'))
        self.assertEqual(after['check_results'][0]['returncode'], 0)

    def test_prepare_and_passive_reads_do_not_dispatch_or_change_product_state(self):
        case = self.build(); before = self.snapshot(case)
        _, review = self.prepare(case)
        self.assertEqual(self.snapshot(case), before)
        self.assertEqual(review['binding']['operation'], 'verify_then_qa')
        self.assertEqual(review['binding']['recipe']['recipe_hash'], case.recipe['recipe_hash'])
        view = case.automatic.view(); self.assertTrue(view['can_start'])
        self.assertFalse((case.host.directory / 'journal.json').exists())
        self.assertEqual(self.snapshot(case), before)

    def test_one_explicit_start_runs_existing_helper_then_ordinary_qa_but_not_acceptance(self):
        case = self.build(); calls = list(case.executor.calls)
        self.start(case)
        self.assertEqual(case.executor.calls, calls)
        result = case.automatic.perform()
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(case.executor.calls, calls + ['qa'])
        state = case.work.load()
        self.assertEqual(state['status'], 'awaiting_acceptance')
        self.assertFalse(state.get('acceptance'))
        self.assertEqual(state['fix_rounds'], 0)
        self.assertIn('host_verification_evidence', case.executor.prompts[-1][1])
        journal = (case.automatic.directory / 'journal.json').read_bytes()
        with self.assertRaises(WorkError): case.automatic.perform()
        self.assertEqual((case.automatic.directory / 'journal.json').read_bytes(), journal)
        self.assertEqual(case.executor.calls, calls + ['qa'])

    def test_exact_consent_actor_candidate_and_review_are_required(self):
        for variant in ['actor', 'consent', 'candidate', 'review', 'source']:
            with self.subTest(variant=variant):
                case = self.build(); candidate, review = self.prepare(case)
                actor, consent, token = 'Synthetic operator', True, review['review_hash']
                if variant == 'actor': actor = ''
                elif variant == 'consent': consent = False
                elif variant == 'candidate': candidate = '0' * 64
                elif variant == 'review': token = '0' * 64
                elif variant == 'source': (case.target / 'README.md').write_text('external drift')
                before = self.snapshot(case)
                with self.assertRaises(WorkError): case.automatic.reserve(candidate, token, actor, consent)
                self.assertEqual(self.snapshot(case), before)
                self.assertFalse((case.automatic.directory / 'journal.json').exists())

    def test_unreviewed_limits_and_frozen_helper_drift_cannot_start(self):
        for variant in ['limits', 'helper']:
            with self.subTest(variant=variant):
                case = self.build(); candidate, review = self.prepare(case)
                if variant == 'helper':
                    frozen = case.host.directory / 'bundles' / case.recipe['recipe_hash'] / 'helper.py'
                    frozen.chmod(0o600); frozen.write_text('changed')
                else:
                    state = case.work.load(); state['definition']['max_invocations'] += 1
                    case.work.state_path.write_text(json.dumps(state))
                before = self.snapshot(case)
                with self.assertRaises(WorkError): case.automatic.reserve(candidate, review['review_hash'], 'Synthetic operator', True)
                self.assertEqual(self.snapshot(case), before)

    def test_existing_passed_receipt_requests_qa_without_rerunning_helper(self):
        case = self.build()
        case.host.reserve(case.recipe['recipe_hash'], case.recipe['candidate'], 'Synthetic operator'); case.host.perform()
        host_before = (case.host.directory / 'journal.json').read_bytes()
        _, review = self.prepare(case)
        self.assertEqual(review['binding']['operation'], 'qa_from_receipt')
        self.start(case); result = case.automatic.perform()
        self.assertEqual(result['status'], 'completed')
        self.assertEqual((case.host.directory / 'journal.json').read_bytes(), host_before)
        self.assertEqual(case.executor.calls, ['product_lead', 'engineer', 'qa', 'qa'])

    def test_failed_helper_does_not_run_qa_or_retry(self):
        case = self.build('missing-artifact'); self.start(case)
        result = case.automatic.perform()
        self.assertEqual(result['status'], 'paused')
        self.assertEqual(case.executor.calls, ['product_lead', 'engineer', 'qa'])
        self.assertEqual(case.work.load()['status'], 'blocked')
        before = (case.host.directory / 'journal.json').read_bytes()
        with self.assertRaises(WorkError): self.prepare(case)
        self.assertEqual((case.host.directory / 'journal.json').read_bytes(), before)

    def test_cooperative_pause_between_helper_and_qa_preserves_receipt_and_needs_new_review(self):
        case = self.build(); reservation = self.start(case)
        original = HostVerification.perform
        def perform(host):
            result = original(host)
            case.automatic.pause(reservation['id'], 'Synthetic pause operator')
            return result
        with mock.patch.object(HostVerification, 'perform', perform):
            result = case.automatic.perform()
        case.live[0] = False
        self.assertEqual(result['status'], 'paused')
        self.assertTrue(case.host.view()['can_continue'])
        view = case.automatic.view()
        self.assertEqual(view['reason'], result['reason'])
        self.assertIn('independent QA has not been requested', view['reason'])
        self.assertIn('fresh review', view['review_hint'])
        self.assertEqual(case.executor.calls, ['product_lead', 'engineer', 'qa'])
        self.start(case); result = case.automatic.perform()
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(case.executor.calls, ['product_lead', 'engineer', 'qa', 'qa'])
        self.assertEqual(len(list((case.host.directory / 'attempts').iterdir())), 1)

    def test_other_launch_and_repeated_start_never_replay_reserved_work(self):
        case = self.build(); candidate, review = self.prepare(case)
        case.automatic.reserve(candidate, review['review_hash'], 'Synthetic operator', True)
        before = self.snapshot(case)
        other = AutomaticContinuation(case.work, session='other-launch', active=lambda: False)
        self.assertEqual(other.view()['status'], 'interrupted')
        with self.assertRaises(WorkError): other.perform()
        with self.assertRaises(WorkError): case.automatic.reserve(candidate, review['review_hash'], 'Synthetic operator', True)
        self.assertEqual(self.snapshot(case), before)
        self.assertFalse((case.host.directory / 'journal.json').exists())

    def test_manual_recipe_and_exhausted_allowance_are_not_automated(self):
        case = self.build(recipe_id='guided-native-copy-pid-v1')
        with self.assertRaises(WorkError): self.prepare(case)
        self.assertFalse(case.automatic.view()['can_prepare'])
        case = self.build()
        with mock.patch.object(case.work, 'effective_limits', return_value={'max_invocations':3, 'fix_limit':2}):
            with self.assertRaises(WorkError): self.prepare(case)
        self.assertEqual(case.executor.calls, ['product_lead', 'engineer', 'qa'])

    def test_live_helper_is_factory_work_not_running_qa_and_pause_remains_responsive(self):
        case = self.build(); dash = Dashboard({'Synthetic':case.target}, executor_factory=lambda _:case.executor)
        self.addCleanup(dash.close)
        candidate = case.work.load()['expected_fingerprint']
        dash.submit('project-1', 'native-fixture', {'action':'prepare-automatic-continuation','candidate':candidate})
        dash._future.result(timeout=10)
        review = dash.detail('project-1', 'native-fixture')['automatic_continuation']['review']
        started = threading.Event(); proceed = threading.Event(); self.addCleanup(proceed.set)
        original = HostVerification.perform
        def delayed(host):
            started.set(); self.assertTrue(proceed.wait(5)); return original(host)
        with mock.patch.object(HostVerification, 'perform', delayed):
            dash.submit('project-1', 'native-fixture', {'action':'start-automatic-continuation','candidate':candidate,
                'review_hash':review['review_hash'],'actor':'Synthetic operator','confirmed':True})
            self.assertTrue(started.wait(5))
            detail = dash.detail('project-1', 'native-fixture')
            automatic = detail['automatic_continuation']
            self.assertEqual(detail['status'], 'blocked')
            self.assertEqual(detail['activity']['current']['role'], 'automatic_continuation')
            self.assertEqual(detail['presentation']['guidance']['owner'], 'Factory')
            self.assertTrue(automatic['can_pause'])
            dash.submit('project-1', 'native-fixture', {'action':'pause-automatic-continuation',
                'sequence_id':automatic['journal']['id'],'actor':'Synthetic operator'})
            proceed.set(); dash._future.result(timeout=10)
        self.assertEqual(case.executor.calls, ['product_lead', 'engineer', 'qa'])
        self.assertEqual(case.work.load()['status'], 'blocked')
        self.assertEqual(dash.detail('project-1', 'native-fixture')['automatic_continuation']['status'], 'paused')

    def test_http_action_uses_shared_worker_and_keeps_scope_approval_separate(self):
        case = self.build(); dash = Dashboard({'Synthetic':case.target}, executor_factory=lambda _:case.executor)
        self.addCleanup(dash.close)
        candidate = case.work.load()['expected_fingerprint']
        job = dash.submit('project-1', 'native-fixture', {'action':'prepare-automatic-continuation','candidate':candidate})
        dash._future.result(timeout=10)
        self.assertEqual(dash.job()['status'], 'completed')
        self.assertEqual(case.executor.calls, ['product_lead', 'engineer', 'qa'])
        review = dash.detail('project-1', 'native-fixture')['automatic_continuation']['review']
        with self.assertRaises(WorkError):
            dash.submit('project-1', 'native-fixture', {'action':'start-automatic-continuation','candidate':candidate,
                'review_hash':review['review_hash'],'actor':'Synthetic operator','confirmed':False})
        dash.submit('project-1', 'native-fixture', {'action':'start-automatic-continuation','candidate':candidate,
            'review_hash':review['review_hash'],'actor':'Synthetic operator','confirmed':True})
        dash._future.result(timeout=10)
        self.assertEqual(case.work.load()['status'], 'awaiting_acceptance')
        self.assertEqual(dash.job()['status'], 'completed')
        self.assertEqual(case.executor.calls, ['product_lead', 'engineer', 'qa', 'qa'])


if __name__ == '__main__':
    unittest.main()
