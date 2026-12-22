#!/usr/bin/env python3
"""Recovery projection and exact one-QA-step review, using owned coordinator fixtures."""
from __future__ import annotations
import copy
from dataclasses import replace
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import test_qa_dispositions_independent as contracts
from delivery.qa_dispositions import QADispositions
from delivery.planning_retry import PlanningRetry
import test_work_coordinator as coordinator_fixtures
from delivery.recovery import apply_recovery, recovery_view
from delivery.work import WorkError, digest, source_fingerprint


class RecoveryBackendTests(unittest.TestCase):
    def test_verified_new_qa_evidence_exposes_exact_allowance_review_without_waiving_old_summary(self):
        run = {'status':'blocked', 'phase':'qa', 'blocked_kind':'limit', 'actions':['extend'],
               'verification_needs':{'missing':[{'criterion':'Historical missing observation'}]},
               'presentation':{'guidance':{'target':'evidence','action':'Review setup'}},
               'qa_review_readiness':{'ready':True,'reason':'Verified new observations need independent review.'}}
        before = copy.deepcopy(run)
        shown = apply_recovery(run)
        self.assertEqual(shown['next']['target'],'review'); self.assertEqual(shown['next']['label'],'Prepare QA allowance review')
        self.assertEqual(run['verification_needs'],before['verification_needs']); self.assertEqual(run['actions'],['extend'])
        run['actions']=['approve-extension']; self.assertEqual(apply_recovery(run)['next']['label'],'Approve the exact QA allowance')
        run.update(status='ready',blocked_kind=None,actions=['resume'])
        self.assertEqual(apply_recovery(run)['next']['label'],'Continue to independent QA')
        run['qa_review_readiness']['ready']=False
        self.assertNotEqual(apply_recovery(run)['state'],'qa_ready')

    def test_passed_browser_receipt_replaces_stale_missing_setup_guidance(self):
        run = {'status': 'blocked', 'phase': 'qa', 'actions': ['resume'],
               'presentation': {'guidance': {'target': 'evidence', 'action': 'Review verification setup'}},
               'verification_needs': {'missing': [{'criterion': 'Observe browser behavior'}]},
               'browser_verification': {'available': True, 'status': 'review'},
               'verification_task': {'status': 'passed', 'can_continue': True},
               'qa_recovery': {'stage': 'verification', 'failed_criteria': []}}
        host_before = copy.deepcopy(run['verification_task'])
        result = apply_recovery(run)
        self.assertEqual(result['next']['target'], 'host')
        self.assertEqual(result['next']['label'], 'Continue to QA')
        self.assertEqual(run['presentation']['guidance']['target'], 'host')
        self.assertEqual(run['verification_task'], host_before)
        self.assertEqual(run['status'], 'blocked')
        self.assertEqual(run['actions'], ['resume'])
        run['budgets'] = {'consumed': {'max_invocations': 7}, 'effective': {'max_invocations': 7}}
        exhausted = apply_recovery(run)
        self.assertEqual(exhausted['next']['label'], 'Record result; review QA capacity')
        self.assertIn('no extra AI call', exhausted['next']['effect'])
        run['budgets']['effective']['max_invocations'] = 8
        self.assertEqual(apply_recovery(run)['next']['label'], 'Continue to QA')

    def test_unavailable_browser_receipt_or_separate_gate_does_not_offer_qa(self):
        base = {'status': 'blocked', 'phase': 'qa',
                'presentation': {'guidance': {'target': 'evidence'}},
                'browser_verification': {'available': True},
                'verification_task': {'status': 'passed', 'can_continue': True}}
        for override in ({'verification_task': {'status': 'stale', 'can_continue': False}},
                         {'quiz_verification': {'supported': True}},
                         {'guided_verification': {'enabled': True}},
                         {'qa_recovery': {'stage': 'repair', 'failed_criteria': ['Failed behavior']}}):
            run = copy.deepcopy(base)
            run.update(override)
            self.assertNotEqual(apply_recovery(run)['state'], 'verification_ready')

    def build(self, maximum=7, qa=None):
        helper = contracts.QADispositionsIndependentTests()
        self.addCleanup(helper.doCleanups)
        return helper.build(qa=qa, max_invocations=maximum)

    def snapshot(self, case):
        return (case.work.state_path.read_bytes(), source_fingerprint(case.target), list(case.executor.calls))

    def test_native_summary_uses_already_validated_ready_flag_without_granting_actions(self):
        run = {'status':'blocked', 'phase':'qa',
               'gui_filter_verification':{'supported':True, 'status':'registered', 'ready_for_qa':True},
               'verification_task':{'configured':True, 'status':'passed'},
               'presentation':{'guidance':{'state':'Earlier summary', 'target':'host'}}}
        host_before = copy.deepcopy(run['verification_task'])
        native_before = copy.deepcopy(run['gui_filter_verification'])
        apply_recovery(run)
        self.assertEqual(run['recovery']['headline'], 'Automatic verification passed')
        self.assertEqual(run['presentation']['status_label'], 'Automatic verification passed')
        self.assertEqual(run['presentation']['next_action'], 'Review results and send to QA')
        self.assertEqual(run['presentation']['current_activity'], run['recovery']['why'])
        self.assertEqual(run['verification_task'], host_before)
        self.assertEqual(run['gui_filter_verification'], native_before)
        self.assertNotIn('actions', run)
        run['gui_filter_verification'].pop('ready_for_qa')
        self.assertEqual(recovery_view(run)['headline'], 'Ready for automatic GUI verification')

    def test_read_only_view_exposes_exact_review_and_stale_source_is_disabled(self):
        case = self.build(); service = QADispositions(case.work); before = self.snapshot(case)
        view = service.view()
        self.assertTrue(view['available']); self.assertTrue(view['can_prepare'])
        self.assertEqual(view['status'], 'review')
        self.assertEqual([x['hash'] for x in view['findings']], [digest(x) for x in contracts.FINDINGS])
        self.assertEqual(before, self.snapshot(case))
        (case.target / 'feature.txt').write_text('external change')
        stale = service.view()
        self.assertFalse(stale['can_prepare']); self.assertFalse(stale['can_approve'])
        with self.assertRaises(WorkError):
            service.review(contracts.QADispositionsIndependentTests.reasons(), candidate=view['candidate'])

    def test_exact_capacity_then_low_review_then_explicit_independent_qa(self):
        case = self.build(maximum=4); service = QADispositions(case.work)
        state = case.work.load(); used = len(state['attempts']); self.assertEqual(used, 4)
        before_calls = list(case.executor.calls); fixes = state['fix_rounds']
        view = service.view(); self.assertEqual(view['status'], 'capacity'); self.assertTrue(view['can_prepare_capacity'])
        pending = service.prepare_capacity(view['qa_hash'], view['candidate'])
        state = case.work.load(); proposal = state['extensions'][-1]['proposal']
        self.assertEqual(proposal['proposed_limits']['max_invocations'], used + 1)
        self.assertEqual(proposal['proposed_limits']['fix_limit'], proposal['current_limits']['fix_limit'])
        self.assertTrue(pending['can_approve_capacity']); self.assertEqual(case.executor.calls, before_calls)
        case.work.approve_extension(pending['extension_hash'], 'Fixture operator')
        state = case.work.load(); self.assertEqual((state['status'], state['blocked_kind']), ('blocked', 'prerequisite'))
        self.assertEqual(state['fix_rounds'], fixes); self.assertNotIn('qa_disposition', state)
        view = service.view(); self.assertTrue(view['can_prepare']); self.assertEqual(view['capacity']['remaining'], 1)
        review = service.review(contracts.QADispositionsIndependentTests.reasons(), candidate=view['candidate'])
        self.assertTrue(service.view()['can_approve']); self.assertEqual(case.executor.calls, before_calls)
        service.approve(review['review_hash'], view['candidate'], 'Fixture operator')
        state = case.work.load(); self.assertEqual((state['status'], state['phase'], state['blocked_kind']), ('ready', 'qa', None))
        self.assertNotEqual(state['status'], 'accepted'); self.assertEqual(service.view()['status'], 'awaiting_qa')
        self.assertEqual(case.executor.calls, before_calls)
        case.executor.overrides['qa'] = dict(copy.deepcopy(contracts.LOW_QA), verdict='accept')
        final = case.work.resume()
        self.assertEqual(case.executor.calls, before_calls + ['qa'])
        self.assertEqual(len(final['attempts']), used + 1)
        self.assertNotEqual(final['status'], 'accepted')
        self.assertEqual(service.view()['status'], 'recorded')

    def test_capacity_stale_guard_and_absolute_ceiling(self):
        case = self.build(maximum=4); service = QADispositions(case.work); view = service.view(); before = self.snapshot(case)
        with self.assertRaises(WorkError): service.prepare_capacity('0' * 64, view['candidate'])
        self.assertEqual(before, self.snapshot(case))
        state = case.work.load(); state['attempts'] = [{}] * 20
        with mock.patch.object(service, '_basis', return_value={}), mock.patch.object(case.work, 'effective_limits', return_value={'max_invocations': 20, 'fix_limit': 4}):
            with self.assertRaisesRegex(WorkError, 'absolute AI-step ceiling'): service._capacity_basis(state)
        self.assertEqual(before, self.snapshot(case))

    def test_failed_or_high_findings_never_get_a_disposition_button(self):
        qa = copy.deepcopy(contracts.LOW_QA); qa['findings'][0]['severity'] = 'high'
        case = self.build(qa=qa); view = QADispositions(case.work).view()
        self.assertFalse(view['available']); self.assertFalse(view['can_prepare_capacity'])
        qa = copy.deepcopy(contracts.LOW_QA); qa['acceptance'][0]['verdict'] = 'fail'
        case = self.build(qa=qa); view = QADispositions(case.work).view()
        self.assertFalse(view['available']); self.assertFalse(view['can_prepare'])


    def failed_planning(self, maximum=7, mutate=False):
        case = coordinator_fixtures.CoordinatorTests(); case.setUp(); self.addCleanup(case.doCleanups)
        execute = case.executor.execute
        def fail(request):
            value = execute(request)
            if mutate: (case.target / 'unexpected.txt').write_text('changed')
            return replace(value, status='failed', report=None, error='Synthetic planning stream failure')
        case.executor.execute = fail
        case.start(max_invocations=maximum)
        case.executor.execute = execute
        return case

    def test_planning_retry_is_reviewed_stable_and_preserves_failed_history(self):
        case = self.failed_planning(); service = PlanningRetry(case.work); before = self.snapshot(case)
        view = service.view(); self.assertTrue(view['available'])
        self.assertEqual(service.view()['review_hash'], view['review_hash'])
        self.assertEqual(before, self.snapshot(case)); self.assertIsNone(case.work.load()['proposal'])
        final = service.request(view['candidate'], view['attempt'], view['review_hash'], 'Fixture retry reviewer')
        self.assertEqual(case.executor.calls, ['product_lead', 'product_lead'])
        self.assertEqual(len(final['attempts']), 2); self.assertEqual(final['attempts'][0]['status'], 'failed')
        self.assertIsNotNone(final['proposal']); self.assertIsNone(final.get('approval'))
        self.assertTrue(any(event['event'] == 'planning.retry_requested' for event in final['events']))
        self.assertFalse(service.view()['available'])

    def test_planning_retry_rejects_stale_or_changed_or_exhausted_work(self):
        case = self.failed_planning(); service = PlanningRetry(case.work); view = service.view(); before = self.snapshot(case)
        with self.assertRaises(WorkError): service.request(view['candidate'], view['attempt'], '0' * 64, 'Fixture actor')
        with self.assertRaises(WorkError): service.request(view['candidate'], True, view['review_hash'], 'Fixture actor')
        self.assertEqual(before, self.snapshot(case))
        (case.target / 'changed.txt').write_text('external change')
        self.assertFalse(service.view()['available'])
        with self.assertRaises(WorkError): service.request(view['candidate'], view['attempt'], view['review_hash'], 'Fixture actor')
        full = self.failed_planning(maximum=1); self.assertFalse(PlanningRetry(full.work).view()['available'])
        changed = self.failed_planning(mutate=True); self.assertFalse(PlanningRetry(changed.work).view()['available'])
        case = self.failed_planning(); service = PlanningRetry(case.work)
        state = case.work.load(); state['phase'] = 'qa'
        with self.assertRaises(WorkError): service._basis(state)
        state['phase'] = 'lead'; state['inflight'] = {'role': 'product_lead'}
        with self.assertRaises(WorkError): service._basis(state)

    def test_failed_lead_does_not_claim_unrecorded_verification_is_saved(self):
        run = {'status': 'blocked', 'phase': 'lead', 'verification': {'configured': False, 'checks': []},
               'handoff': {'checks': []}, 'browser_verification': {'status': 'unavailable'},
               'verification_task': {'configured': False}, 'event_observations': {'checks': [{'id': 'planned-only'}]},
               'planning_retry': {'available': True, 'reason': 'Planning failed without changing source.',
                                  'effect': 'Runs one fresh planning call.'}}
        result = recovery_view(run)
        self.assertEqual(result['next']['target'], 'planning-retry')
        evidence = next(item for item in result['saved'] if item['label'] == 'Verification records')
        self.assertEqual(evidence['status'], 'not_recorded')
        self.assertNotIn('Your observations', [item['label'] for item in result['saved']])
        run['handoff']['checks'] = [{'returncode': 0, 'candidate': 'fixture'}]
        evidence = next(item for item in recovery_view(run)['saved'] if item['label'] == 'Verification records')
        self.assertEqual(evidence['status'], 'retained')

    def test_live_guided_helper_keeps_the_requested_user_step_ahead_of_activity(self):
        run = {'status': 'blocked', 'phase': 'qa', 'actions': [],
               'presentation': {'guidance': {'target': 'host', 'owner': 'You', 'action': 'Check this step',
                                             'state': 'Inspect fixture', 'happened': 'Complete the guided native step.'}},
               'activity': {'current': {'role': 'host_verification', 'live': True, 'label': 'Inspect fixture'}},
               'verification_task': {'configured': True, 'status': 'running', 'can_capture': True}}
        result = apply_recovery(run)
        self.assertEqual(result['next']['target'], 'host'); self.assertTrue(result['next']['enabled'])
        self.assertEqual(run['presentation']['guidance']['owner'], 'You')
        self.assertEqual(run['presentation']['guidance']['target'], 'host')

    def test_active_request_keeps_read_only_activity_navigation_enabled(self):
        run = {'status': 'running', 'phase': 'engineer', 'actions': [],
               'activity': {'current': {'label': 'Engineer is working', 'live': True,
                   'provider_wait': {'reason': 'capacity', 'retrying': True}}}}
        result = apply_recovery(run)
        self.assertEqual(result['headline'], 'Waiting for AI capacity')
        self.assertEqual(result['next']['target'], 'activity'); self.assertTrue(result['next']['enabled'])
        self.assertEqual(run['presentation']['guidance']['target'], 'activity')
        self.assertEqual(run['status'], 'running'); self.assertEqual(run['actions'], [])
        run['activity']['current']['provider_wait'] = None
        result = apply_recovery(run)
        self.assertEqual(result['state'], 'working'); self.assertTrue(result['next']['enabled'])

    def test_generic_missing_browser_observations_win_over_neutral_setup_guidance(self):
        run = {'status': 'blocked', 'phase': 'qa', 'actions': ['resume'],
               'presentation': {'guidance': {'target': 'evidence', 'action': 'Review verification setup'}},
               'quiz_verification': {'supported': False},
               'qa_recovery': {'available': True, 'stage': 'verification', 'failed_criteria': []},
               'verification_needs': {'missing': [{'criterion': 'Observe the counter in a browser'}]},
               'browser_verification': {'available': True, 'status': 'missing', 'can_prepare': True},
               'verification_task': {'configured': False}}
        result = apply_recovery(run)
        self.assertEqual(result['next']['target'], 'browser')
        self.assertEqual(run['presentation']['guidance']['target'], 'browser')
        self.assertIn('one approved planning step', result['next']['effect'])
        run['browser_verification'].update(can_prepare=True, can_review=True, status='ready')
        ready = apply_recovery(run)
        self.assertEqual(ready['next']['target'], 'browser')
        self.assertEqual(ready['next']['label'], 'Review browser verification')
        self.assertIn('no AI call', ready['next']['effect'])
        self.assertNotIn('not been prepared', ready['why'])
        run['verification_task'].update(can_continue=True)
        run['presentation']['guidance'].update(target='host', action='Continue to QA')
        self.assertEqual(apply_recovery(run)['next']['target'], 'host')
        run['verification_task'].update(can_continue=False)
        run['qa_recovery']['failed_criteria'] = [{'criterion': 'Source defect', 'verdict': 'fail'}]
        run['presentation']['guidance'].update(target='qa-recovery', action='Review repair')
        self.assertEqual(apply_recovery(run)['next']['target'], 'qa-recovery')
        run['qa_recovery']['failed_criteria'] = []; run['quiz_verification']['supported'] = True
        self.assertEqual(apply_recovery(run)['next']['target'], 'qa-recovery')
        run['quiz_verification']['supported'] = False; run['guided_verification'] = {'supported': True}
        self.assertEqual(apply_recovery(run)['next']['target'], 'qa-recovery')
        run['guided_verification'] = {'supported': False}; run['verification_task']['mode'] = 'native-guided'
        self.assertEqual(apply_recovery(run)['next']['target'], 'qa-recovery')

    def test_projection_one_primary_guidance_and_distinct_delivery(self):
        run = {'status': 'blocked', 'actions': [], 'phase': 'qa',
               'presentation': {'guidance': {'target': 'qa-recovery', 'action': 'Old conflicting action'}},
               'qa_disposition': {'available': True, 'status': 'review', 'findings': [{'hash': 'a'}]},
               'accepted_handoff': {'accepted': False, 'commit': None},
               'run_closure': {'can_close': True}}
        result = apply_recovery(run)
        self.assertEqual(result['next']['target'], 'qa-disposition')
        self.assertEqual(run['presentation']['guidance']['action'], result['next']['label'])
        self.assertEqual([x['id'] for x in result['alternatives']], ['stop'])
        self.assertTrue(all(x['status'] == 'not_recorded' for x in result['delivery'].values()))
        run['qa_disposition']['status'] = 'awaiting_qa'; run['actions'] = ['resume']
        result = apply_recovery(run); self.assertEqual(result['next']['target'], 'review'); self.assertTrue(result['next']['enabled'])
        run['accepted_handoff'] = {'accepted': True, 'status': 'committed', 'commit': 'abc', 'github': {'status': 'branch_published'}}
        result = recovery_view(run)
        self.assertEqual([result['delivery'][x]['status'] for x in ('accepted','commit','push','deployed')], ['recorded','recorded','recorded','not_recorded'])
        run['status'] = 'closed'; result = apply_recovery(run)
        self.assertEqual(result['state'], 'closed_unaccepted'); self.assertEqual(result['next']['target'], 'closure')
        self.assertIn('historical', result['why'])


class QAReviewReadinessTests(unittest.TestCase):
    def build(self):
        import test_first_run_reliability as fixtures
        from delivery.work import Coordinator
        original = Coordinator.create
        def bounded(work, *args, **kwargs):
            kwargs['max_invocations'] = 3
            return original(work, *args, **kwargs)
        fixture = fixtures.EvidenceReliabilityTests()
        with mock.patch.object(Coordinator, 'create', bounded): fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.register(); observed=fixture.observe()
        fixture.work.resume(verification_receipt=observed['host_verification_receipt'])
        self.assertEqual(fixture.work.load()['blocked_kind'],'limit')
        return fixture

    def test_current_verified_novel_proof_gives_one_qa_suggestion_without_mutation(self):
        from delivery.qa_evidence import review_readiness
        case=self.build(); before=case.work.state_path.read_bytes(); calls=list(case.executor.calls)
        value=review_readiness(case.work,case.work.load())
        self.assertTrue(value['ready'],value); self.assertTrue(value['needs_allowance'])
        self.assertEqual(value['suggested_limits'],{'max_invocations':4,'fix_limit':2})
        self.assertEqual(case.work.state_path.read_bytes(),before); self.assertEqual(case.executor.calls,calls)

    def test_identical_current_proof_missing_coverage_and_source_drift_do_not_route_to_capacity(self):
        from delivery.qa_evidence import review_readiness,snapshot,checkpoint
        case=self.build(); state=case.work.load(); evidence=snapshot(case.work,state)
        repeated=copy.deepcopy(state); repeated['qa_evidence_checkpoint']=checkpoint(evidence,case.executor.overrides['qa'])
        self.assertFalse(review_readiness(case.work,repeated)['ready'])
        missing=copy.deepcopy(evidence); missing['coverage']=[dict(item,status='unknown') for item in evidence['coverage']]
        with mock.patch('delivery.qa_evidence.snapshot',return_value=missing):
            self.assertFalse(review_readiness(case.work,state)['ready'])
        (case.target/'README.md').write_text('Unreviewed source drift')
        self.assertFalse(review_readiness(case.work,state)['ready'])


if __name__ == '__main__':
    unittest.main()
