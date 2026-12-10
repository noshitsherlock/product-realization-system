#!/usr/bin/env python3
"""Independent QA recovery contracts. All roles/actors are synthetic fixtures."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]

from delivery.browser_verification import BrowserVerification
from delivery.qa_corrections import QACorrections
from delivery.qa_recovery import QARecovery
from delivery.work import WorkError, source_fingerprint
from delivery.event_observations import EventObservations
from delivery.host_verification import HostVerification
from delivery.qa_evidence import snapshot as evidence_snapshot
import test_work_coordinator as fixture
from test_browser_verification import PLAN

CRITERIA = ['The saved fixture source exists.', 'A browser observes the complete shared-session flow.']
REPORT = {
    'verdict': 'changes_requested', 'summary': 'Synthetic material source defect and missing observations.',
    'findings': [{'severity': 'medium', 'description': 'The observed fixture source still contains the broken marker.', 'path': 'feature.txt:1'}],
    'acceptance': [
        {'criterion': CRITERIA[0], 'verdict': 'pass', 'evidence': 'Actual frozen subprocess observed the fixture file.'},
        {'criterion': CRITERIA[1], 'verdict': 'blocked', 'evidence': 'No independent shared-session browser observation exists.'}],
    'blockers': ['Browser observations are missing.']}


class QARecoveryIndependentTests(unittest.TestCase):
    def build(self, *, report=None, planning=3, limit=7, dashboard=False):
        if dashboard:
            from test_dashboard import DashboardTests
            case = DashboardTests()
        else:
            case = fixture.CoordinatorTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.executor.write_feature = False
        case.executor.overrides['product_lead'] = dict(copy.deepcopy(fixture.LEAD), acceptance_criteria=list(CRITERIA))
        case.executor.overrides['qa'] = copy.deepcopy(report or REPORT)

        def write(request):
            if request.role == 'engineer':
                (case.target / 'feature.txt').write_text('broken fixture' if case.executor.calls.count('engineer') == 1 else 'repaired fixture')

        case.executor.on_role = write
        checks = [[sys.executable, '-c', "from pathlib import Path; assert Path('feature.txt').is_file(); print('real fixture file check')"]]
        case.work.create('Repair one observed fixture source defect; preserve missing browser verification.', checks,
                         max_invocations=limit, fix_limit=2)
        state = case.work.load()
        case.work.approve(case.work.scope_digest(state), 'Synthetic independent scope reviewer')
        self.assertEqual((case.work.load()['status'], case.work.load()['phase']), ('blocked', 'qa'))
        plan = copy.deepcopy(PLAN)
        plan['coverage'] = [{'criterion': criterion, 'case_ids': ['heading'],
                             'not_covered_reason': 'Synthetic unexecuted planning fixture only.'} for criterion in CRITERIA]
        case.executor.overrides['product_lead'] = plan
        browser = BrowserVerification(case.work, lambda value: {})
        with mock.patch.object(browser, 'eligible', return_value=True):
            for _ in range(planning):
                browser.prepare(case.executor)
        return case

    @staticmethod
    def snapshot(case):
        return {'state': case.work.state_path.read_bytes(), 'source': source_fingerprint(case.target),
                'calls': list(case.executor.calls), 'qa': (case.work.directory / 'reports/03-qa.json').read_bytes()}

    def test_exact_capacity_review_and_approval_preserve_history_and_do_not_start_repair(self):
        case = self.build()
        before = self.snapshot(case)
        state = case.work.load()
        recovery = QARecovery(case.work)
        view = recovery.view()
        self.assertTrue(view['can_prepare_capacity'], view)
        self.assertEqual(view['capacity']['used'], 6)
        self.assertFalse(view['can_repair'])
        self.assertEqual(self.snapshot(case), before)
        proposed = recovery.prepare_capacity(view['qa_hash'], view['candidate'])
        self.assertTrue(proposed['can_approve_capacity'], proposed)
        record = case.work.load()['extensions'][-1]
        self.assertEqual(record['proposal']['proposed_limits'], {'max_invocations': 12, 'fix_limit': 2})
        self.assertIsNone(record['approval'])
        self.assertEqual(case.work.effective_limits(case.work.load()), {'max_invocations': 7, 'fix_limit': 2})
        self.assertEqual(case.executor.calls, before['calls'])
        self.assertEqual(source_fingerprint(case.target), before['source'])
        approved = case.work.approve_extension(proposed['extension_hash'], 'Synthetic capacity reviewer')
        self.assertEqual((approved['status'], approved['phase']), ('blocked', 'qa'))
        self.assertEqual(approved['definition'], state['definition'])
        self.assertEqual(approved['approval'], state['approval'])
        self.assertEqual(approved['attempts'], state['attempts'])
        self.assertEqual(approved['fix_rounds'], 0)
        self.assertFalse(approved.get('acceptance'))
        self.assertEqual(case.executor.calls, before['calls'])
        ready = QACorrections(case.work).view()
        self.assertTrue(ready['can_request'], ready)
        self.assertEqual(len(case.work.load()['attempts']), 6)
        with mock.patch.object(case.work, '_advance', side_effect=lambda value: value):
            requested = QACorrections(case.work).request(ready['qa_hash'], ready['candidate'], 'Synthetic source reviewer')
        self.assertEqual((requested['phase'], requested['fix_rounds']), ('engineer', 1))
        self.assertEqual(case.executor.calls, before['calls'])
        self.assertEqual(source_fingerprint(case.target), before['source'])

    def test_explicit_repair_runs_engineer_then_stops_before_unobserved_qa(self):
        case = self.build()
        recovery = QARecovery(case.work)
        view = recovery.view()
        proposal = recovery.prepare_capacity(view['qa_hash'], view['candidate'])
        case.work.approve_extension(proposal['extension_hash'], 'Synthetic capacity reviewer')
        current = QACorrections(case.work).view()
        before = self.snapshot(case)
        result = QACorrections(case.work).request(current['qa_hash'], current['candidate'], 'Synthetic source reviewer')
        self.assertEqual(case.executor.calls, before['calls'] + ['engineer'])
        self.assertEqual((result['status'], result['phase']), ('blocked', 'qa'))
        self.assertNotEqual(result['expected_fingerprint'], current['candidate'])
        self.assertEqual((case.target / 'feature.txt').read_text(), 'repaired fixture')
        self.assertEqual(result['fix_rounds'], 1)
        self.assertTrue(all(c['returncode'] == 0 and c['candidate'] == result['expected_fingerprint'] for c in result['check_results']))
        self.assertFalse(result.get('acceptance'))
        self.assertIn('verification', result['reason'].lower())
        self.assertEqual((case.work.directory / 'reports/03-qa.json').read_bytes(), before['qa'])

    def test_material_findings_work_without_failed_criteria_but_evidence_only_and_low_do_not(self):
        for severity in ['medium', 'high', 'critical', 'low', None]:
            with self.subTest(severity=severity):
                report = copy.deepcopy(REPORT)
                if severity is None:
                    report['findings'] = []
                else:
                    report['findings'][0]['severity'] = severity
                case = self.build(report=report, planning=1, limit=9)
                before = self.snapshot(case)
                view = QACorrections(case.work).view()
                self.assertEqual(view['can_request'], severity in ['medium', 'high', 'critical'], view)
                self.assertEqual(self.snapshot(case), before)

    def test_readonly_planning_must_be_canonical_completed_and_source_unchanged(self):
        for kind in ['purpose', 'directory', 'source_before', 'source_after', 'status', 'report', 'plan_binding', 'report_symlink']:
            with self.subTest(kind=kind):
                case = self.build()
                old = QARecovery(case.work).view()
                state = case.work.load()
                last = state['attempts'][-1]
                if kind in {'purpose', 'directory', 'source_before', 'source_after', 'status'}:
                    last[kind] = {'purpose': 'unrelated', 'directory': 'attempts/06-engineer',
                                  'source_before': '0' * 64, 'source_after': '0' * 64, 'status': 'failed'}[kind]
                    case.work.state_path.write_text(json.dumps(state))
                elif kind == 'plan_binding':
                    path = case.work.directory / 'browser-plan/plan.json'
                    value = json.loads(path.read_text()); value['binding']['candidate'] = '0' * 64
                    path.write_text(json.dumps(value))
                else:
                    path = case.work.directory / last['directory'] / 'report.json'
                    value = path.read_text()
                    if kind == 'report':
                        report = json.loads(value); report['summary'] = 'Different plan after the saved review'
                        path.write_text(json.dumps(report))
                    else:
                        other = case.target.parent / 'external-report.json'; other.write_text(value)
                        path.unlink(); path.symlink_to(other)
                before = self.snapshot(case)
                self.assertFalse(QARecovery(case.work).view()['can_prepare_capacity'])
                with self.assertRaises((WorkError, OSError, ValueError)):
                    QARecovery(case.work).prepare_capacity(old['qa_hash'], old['candidate'])
                self.assertEqual(self.snapshot(case), before)

    def test_changed_candidate_qa_scope_or_findings_cannot_approve_stale_capacity(self):
        for kind in ['candidate', 'qa', 'scope_markdown', 'approval', 'proposal', 'review_markdown']:
            with self.subTest(kind=kind):
                case = self.build()
                recovery = QARecovery(case.work)
                view = recovery.view()
                proposed = recovery.prepare_capacity(view['qa_hash'], view['candidate'])
                if kind == 'candidate':
                    (case.target / 'feature.txt').write_text('changed by another operator')
                elif kind == 'qa':
                    path = case.work.directory / 'reports/03-qa.json'
                    value = json.loads(path.read_text()); value['summary'] += ' changed'
                    path.write_text(json.dumps(value))
                elif kind == 'scope_markdown':
                    path = case.work.directory / 'scope.md'; path.write_text(path.read_text() + '\nChanged approved scope')
                elif kind == 'review_markdown':
                    path = case.work.directory / 'extensions/01.md'; path.write_text(path.read_text() + '\nChanged review')
                else:
                    state = case.work.load()
                    if kind == 'approval': state['approval']['scope_hash'] = '0' * 64
                    else: state['proposal']['scope'] += ' unapproved scope'
                    case.work.state_path.write_text(json.dumps(state))
                before = self.snapshot(case)
                with self.assertRaises((WorkError, OSError, ValueError)):
                    case.work.approve_extension(proposed['extension_hash'], 'Synthetic reviewer')
                self.assertEqual(self.snapshot(case), before)

    def test_invalid_identity_unknown_source_and_unneeded_extension_do_not_spend(self):
        case = self.build()
        recovery = QARecovery(case.work)
        view = recovery.view()
        before = self.snapshot(case)
        for qa_hash, candidate in [('0' * 64, view['candidate']), (view['qa_hash'], '0' * 64)]:
            with self.assertRaises(WorkError): recovery.prepare_capacity(qa_hash, candidate)
        self.assertEqual(self.snapshot(case), before)
        proposed = recovery.prepare_capacity(view['qa_hash'], view['candidate'])
        before = self.snapshot(case)
        with self.assertRaises(WorkError): case.work.approve_extension(proposed['extension_hash'], '')
        self.assertEqual(self.snapshot(case), before)
        enough = self.build(planning=1, limit=9)
        current = QARecovery(enough.work).view()
        self.assertFalse(current['can_prepare_capacity'])
        self.assertTrue(current['can_repair'])
        with self.assertRaises(WorkError): QARecovery(enough.work).prepare_capacity(current['qa_hash'], current['candidate'])

    def test_material_eligibility_requires_a_safe_actionable_material_source_finding(self):
        for unsafe in ['missing.py', '../../outside.py', '.git/config']:
            with self.subTest(path=unsafe):
                report = copy.deepcopy(REPORT)
                report['findings'][0]['path'] = unsafe
                report['findings'].append({'severity': 'low', 'description': 'A nonblocking cosmetic fixture observation.',
                                           'path': 'feature.txt'})
                case = self.build(report=report, planning=1, limit=9)
                before = self.snapshot(case)
                view = QACorrections(case.work).view()
                self.assertFalse(view['can_request'], view)
                self.assertEqual(self.snapshot(case), before)

    def test_http_capacity_action_keeps_session_origin_exact_fields_and_separate_approval(self):
        case = self.build(dashboard=True)
        before = self.snapshot(case)
        view = case.detail()['qa_recovery']
        self.assertTrue(view['can_prepare_capacity'], view)
        body = {'action': 'prepare-qa-capacity', 'qa_hash': view['qa_hash'], 'candidate': view['candidate']}
        route = '/api/projects/project-1/runs/feature-1/actions'
        self.assertEqual(case.request(route, body, token=False)[0], 401)
        self.assertEqual(case.request(route, body, origin=False)[0], 403)
        self.assertEqual(case.action(**dict(body, argv=['unsafe']))[0], 409)
        self.assertEqual(self.snapshot(case), before)
        self.assertEqual(case.action(**body)[0], 202)
        self.assertEqual(case.wait_job()['status'], 'completed')
        value = case.detail()['qa_recovery']
        self.assertTrue(value['can_approve_capacity'])
        self.assertEqual(case.executor.calls, before['calls'])
        self.assertEqual(source_fingerprint(case.target), before['source'])
        self.assertIsNone(case.work.load()['extensions'][-1]['approval'])


EVENT_CRITERIA = ['AC-01. A physical phone opens the configured Swedish entry page.',
                  'AC-09. The approved palette and projector are readable at the intended distance.']
SYNTHETIC_HELPER = '''import json,sys
from pathlib import Path
out=Path(sys.argv[1]);(out/'software-proof.txt').write_text('Synthetic software fixture observation; no physical phone or projector.\\n')
(out/'report.json').write_text(json.dumps({'status':'passed','summary':'Synthetic technical fixture only.','observations':[{'id':'software','status':'passed','evidence':'Actual tiny fixture child wrote software-proof.txt; no physical observation is claimed.'}],'artifacts':[{'path':'software-proof.txt','description':'Synthetic software observation'}]}))
'''


class EventObservationsIndependentTests(unittest.TestCase):
    def build(self, *, run_technical=True, dashboard=False):
        if dashboard:
            from test_dashboard import DashboardTests
            case = DashboardTests()
        else:
            case = fixture.CoordinatorTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.executor.overrides['product_lead'] = dict(copy.deepcopy(fixture.LEAD), acceptance_criteria=list(EVENT_CRITERIA))
        case.executor.overrides['qa'] = {
            'verdict': 'blocked', 'summary': 'Synthetic event observations remain missing.', 'findings': [],
            'acceptance': [{'criterion': c, 'verdict': 'blocked', 'evidence': 'No actual user-reported physical fixture observation is recorded.'} for c in EVENT_CRITERIA],
            'blockers': ['Event phone and projector observations are missing.']}
        case.work.create('Observe explicitly human-reported event checks; do not manufacture physical evidence.', case.checks,
                         max_invocations=7, fix_limit=2)
        state = case.work.load()
        case.work.approve(case.work.scope_digest(state), 'Synthetic event scope reviewer')
        helper = (case.target.parent / 'event-helper.py').resolve()
        helper.write_text(SYNTHETIC_HELPER)
        host = HostVerification(case.work)
        view = host.register({'schema_version': 1, 'id': 'jul-quiz-browser-v1',
                              'title': 'Synthetic technical fixture', 'description': 'No actual browser, phone or projector is used.',
                              'effects': ['Write a disposable synthetic technical observation.'],
                              'checks': [{'id': 'software', 'title': 'Synthetic software check'}],
                              'argv': [sys.executable, '{recipe_root}/helper.py', '{output}'],
                              'files': [{'source': str(helper), 'path': 'helper.py'}], 'timeout_seconds': 10},
                             'Synthetic verifier registrar')
        event = EventObservations(case.work)
        event.require()
        result = None
        if run_technical:
            host.reserve(view['recipe_hash'], view['candidate'], 'Synthetic technical reviewer')
            result = host.perform()
            self.assertEqual(result['status'], 'passed', result)
        return case, host, event, result

    @staticmethod
    def payload(case, result, check_id='event-phone'):
        return dict(candidate=case.work.load()['expected_fingerprint'], receipt_hash=result['receipt_hash'],
                    check_id=check_id, actor='Synthetic human observer', environment_url='https://event.example.org/quiz',
                    observation='Synthetic reported observation: the physical check was described by the test fixture, not performed by this test.',
                    evidence_reference='Synthetic local test reference; not actual event evidence.', observed=True)

    @staticmethod
    def identity(case):
        return case.work.state_path.read_bytes(), source_fingerprint(case.target), list(case.executor.calls)

    def test_missing_manual_checks_prevent_qa_without_spending_an_ai_step(self):
        case, host, event, result = self.build()
        before = self.identity(case)
        view = event.view()
        self.assertTrue(view['enabled'])
        self.assertTrue(view['can_record'])
        self.assertFalse(view['ready'])
        self.assertEqual({x['status'] for x in view['checks']}, {'pending'})
        self.assertTrue(event.gate(case.work.load()))
        with self.assertRaises(WorkError):
            case.work.resume(verification_receipt=result['receipt_hash'])
        self.assertEqual(self.identity(case), before)
        self.assertFalse(case.work.load().get('acceptance'))

    def test_user_reports_are_separate_from_machine_receipt_and_require_new_qa(self):
        case, host, event, result = self.build()
        before = self.identity(case)
        proof = (host._attempt(result['attempt_id']) / 'receipt.json').read_bytes()
        first = event.record(**self.payload(case, result))
        self.assertFalse(first['ready'])
        both = event.record(**self.payload(case, result, 'projector-brand'))
        self.assertTrue(both['ready'])
        self.assertEqual({x['status'] for x in both['checks']}, {'user_reported'})
        self.assertEqual(self.identity(case), before)
        self.assertEqual((host._attempt(result['attempt_id']) / 'receipt.json').read_bytes(), proof)
        context = event.context(case.work.load())
        self.assertIn('not machine-verified', context['attribution'])
        self.assertTrue(all(x['attribution'] == 'user_reported' for x in context['observations']))
        self.assertIsNone(event.gate(case.work.load()))
        case.executor.overrides['qa'] = {
            'verdict': 'accept', 'summary': 'Synthetic QA independently reviewed fixture software and explicitly synthetic human reports.',
            'findings': [], 'blockers': [],
            'acceptance': [{'criterion': c, 'verdict': 'pass', 'evidence': 'Synthetic fixture QA reviewed the attributed report; this is not physical event evidence.'} for c in EVENT_CRITERIA]}
        state = case.work.resume(verification_receipt=result['receipt_hash'])
        self.assertEqual((state['status'], state['phase']), ('awaiting_acceptance', 'handoff'))
        self.assertEqual(case.executor.calls, before[2] + ['qa'])
        self.assertFalse(state.get('acceptance'))
        prompt = case.executor.prompts[-1][1]
        self.assertIn('user_reported', prompt)
        self.assertIn('not machine-verified', prompt)

    def test_button_confirmation_alone_invalid_fields_and_stale_identity_cannot_record(self):
        case, host, event, result = self.build()
        original = self.payload(case, result)
        variants = [dict(original, observed=False), dict(original, observation='I clicked yes'),
                    dict(original, candidate='0' * 64), dict(original, receipt_hash='0' * 64),
                    dict(original, actor=''), dict(original, check_id='unsupported'),
                    dict(original, environment_url='http://127.0.0.1:8000/'),
                    dict(original, environment_url='http://127.0.0.2:8000/'),
                    dict(original, environment_url='http://[::ffff:127.0.0.1]:8000/'),
                    dict(original, environment_url='https://fixture.invalid/'),
                    dict(original, environment_url='https://user:password@event.example/quiz')]
        before = self.identity(case)
        for value in variants:
            with self.subTest(value={k: value[k] for k in ('observed', 'candidate', 'check_id', 'environment_url')}):
                with self.assertRaises(WorkError): event.record(**value)
                self.assertEqual(self.identity(case), before)
                self.assertEqual(list(event.directory.glob('observation-*.json')), [])

    def test_missing_failed_or_changed_technical_evidence_cannot_be_replaced_by_user_prose(self):
        case, host, event, _ = self.build(run_technical=False)
        before = self.identity(case)
        with self.assertRaises(WorkError): event.record(**self.payload(case, {'receipt_hash': '0' * 64}))
        self.assertEqual(self.identity(case), before)
        self.assertFalse(event.view()['can_record'])
        case2, host2, event2, result2 = self.build()
        artifact = host2._attempt(result2['attempt_id']) / 'software-proof.txt'
        artifact.write_text('Changed after technical verification')
        before = self.identity(case2)
        with self.assertRaises(WorkError): event2.record(**self.payload(case2, result2))
        self.assertEqual(self.identity(case2), before)

    def test_latest_failed_technical_attempt_cannot_reuse_old_reported_event_evidence(self):
        case, host, event, result = self.build()
        event.record(**self.payload(case, result))
        helper = (case.target.parent / 'failed-event-helper.py').resolve()
        helper.write_text(SYNTHETIC_HELPER.replace("'status':'passed'", "'status':'failed'"))
        review = host.register({'schema_version': 1, 'id': 'jul-quiz-browser-v1',
                               'title': 'Synthetic failing technical fixture', 'description': 'Actual fixture failure.',
                               'effects': ['Write a disposable failed technical observation.'],
                               'checks': [{'id': 'software', 'title': 'Synthetic software check'}],
                               'argv': [sys.executable, '{recipe_root}/helper.py', '{output}'],
                               'files': [{'source': str(helper), 'path': 'helper.py'}], 'timeout_seconds': 10},
                              'Synthetic verifier registrar')
        host.reserve(review['recipe_hash'], review['candidate'], 'Synthetic technical reviewer')
        failed = host.perform()
        self.assertEqual(failed['status'], 'failed')
        before = self.identity(case)
        self.assertFalse(event.view()['can_record'])
        self.assertTrue(event.gate(case.work.load()))
        with self.assertRaises(WorkError): event.record(**self.payload(case, result, 'projector-brand'))
        self.assertEqual(self.identity(case), before)

    def test_report_tampering_symlinks_and_changed_source_refuse(self):
        for kind in ['report', 'symlink', 'source']:
            with self.subTest(kind=kind):
                case, host, event, result = self.build()
                event.record(**self.payload(case, result))
                path = next(event.directory.glob('observation-*.json'))
                if kind == 'source':
                    (case.target / 'feature.txt').write_text('Unreviewed source changed')
                elif kind == 'report':
                    value = json.loads(path.read_text()); value['binding']['attribution'] = 'machine_verified'
                    path.write_text(json.dumps(value))
                else:
                    other = case.target.parent / 'outside-observation.json'; other.write_bytes(path.read_bytes())
                    path.unlink(); path.symlink_to(other)
                before = self.identity(case)
                with self.assertRaises((WorkError, OSError, ValueError)):
                    event.record(**self.payload(case, result, 'projector-brand'))
                self.assertEqual(self.identity(case), before)

    def test_repeated_identical_reports_do_not_invent_new_semantic_evidence(self):
        case, host, event, result = self.build()
        event.record(**self.payload(case, result))
        state = dict(case.work.load(), host_verification_receipt=result['receipt_hash'])
        first = evidence_snapshot(case.work, state)
        event.record(**self.payload(case, result))
        second = evidence_snapshot(case.work, state)
        self.assertEqual(first['key'], second['key'])
        self.assertEqual(first['by_criterion'], second['by_criterion'])
        self.assertEqual(len(list(event.directory.glob('observation-*.json'))), 2)

    def test_manual_requirement_survives_recipe_replacement_and_cannot_accept_without_observations(self):
        case, host, event, result = self.build()
        before = self.identity(case)
        state = case.work.load()
        state.update(status='awaiting_acceptance', phase='handoff')
        case.work.state_path.write_text(json.dumps(state))
        with self.assertRaises(WorkError):
            case.work.accept(state['expected_fingerprint'], 'Synthetic acceptance actor')
        self.assertNotEqual(case.work.load()['status'], 'accepted')
        self.assertEqual(case.executor.calls, before[2])
        state.update(status='blocked', phase='qa', blocked_kind='prerequisite')
        case.work.state_path.write_text(json.dumps(state))
        recipe = json.loads((host.directory / 'recipe.json').read_text())
        recipe['definition']['id'] = 'ordinary-browser-fixture'
        # Replace through the real operator registration path, not direct
        # metadata edits. The persistent manual requirement must still apply.
        helper = (case.target.parent / 'event-helper.py').resolve()
        host.register({'schema_version': 1, 'id': 'ordinary-browser-fixture',
                       'title': 'Different synthetic recipe', 'description': 'Cannot waive event checks.',
                       'effects': ['Synthetic proof only.'],
                       'checks': [{'id': 'software', 'title': 'Synthetic software check'}],
                       'argv': [sys.executable, '{recipe_root}/helper.py', '{output}'],
                       'files': [{'source': str(helper), 'path': 'helper.py'}], 'timeout_seconds': 10},
                      'Synthetic recipe registrar')
        self.assertTrue(event.enabled)
        self.assertTrue(event.gate(case.work.load()))
        self.assertFalse(event.view()['can_record'])

    def test_http_manual_record_is_authenticated_origin_bound_and_never_approves_candidate(self):
        case, host, event, result = self.build(dashboard=True)
        body = dict(self.payload(case, result), action='record-event-observation')
        route = '/api/projects/project-1/runs/feature-1/actions'
        before = self.identity(case)
        self.assertEqual(case.request(route, body, token=False)[0], 401)
        self.assertEqual(case.request(route, body, origin=False)[0], 403)
        self.assertEqual(case.action(**dict(body, argv=['unsafe']))[0], 409)
        self.assertEqual(self.identity(case), before)
        self.assertEqual(case.action(**body)[0], 202)
        self.assertEqual(case.wait_job()['status'], 'completed')
        detail = case.detail()['event_observations']
        self.assertFalse(detail['ready'])
        self.assertEqual([x['status'] for x in detail['checks']], ['user_reported', 'pending'])
        self.assertEqual(self.identity(case), before)
        self.assertFalse(case.work.load().get('acceptance'))


FAILED_HELPER = '''import json,subprocess,sys
from pathlib import Path
out=Path(sys.argv[1])
subprocess.run([sys.executable,'-c','pass'],check=True)
observations=[{'id':'synthetic-assertion','status':'failed','evidence':'Synthetic fixture assertion failed; no actual product result.'},{'id':'browser-integrity','status':'passed','evidence':'Synthetic fixture subprocess completed; no real browser is claimed.'}]
machine={'source_candidate':sys.argv[2],'failure_kind':'observed_assertions','source_unchanged':True,'cleanup_verified':True,'owned_children_stopped':1,'cleanup_errors':[],'observations':observations}
(out/'quiz-observations.json').write_text(json.dumps(machine))
(out/'report.json').write_text(json.dumps({'status':'failed','summary':'Synthetic completed fixture assertion failure.','observations':observations,'artifacts':[{'path':'quiz-observations.json','description':'Synthetic failed fixture observations'}]}))
'''


class QuizFailuresIndependentTests(unittest.TestCase):
    def build(self, *, change=None, recipe_id='jul-quiz-browser-v1', dashboard=False, exhausted=False):
        from delivery.quiz_failures import QuizFailures
        suite = EventObservationsIndependentTests()
        case, host, event, _ = suite.build(run_technical=False, dashboard=dashboard)
        self.addCleanup(suite.doCleanups)
        if exhausted:
            plan = copy.deepcopy(PLAN)
            plan['coverage'] = [{'criterion': criterion, 'case_ids': ['heading'],
                                 'not_covered_reason': 'Synthetic unexecuted plan only.'} for criterion in EVENT_CRITERIA]
            case.executor.overrides['product_lead'] = plan
            browser = BrowserVerification(case.work, lambda value: {})
            with mock.patch.object(browser, 'eligible', return_value=True):
                while len(case.work.load()['attempts']) < 7:
                    browser.prepare(case.executor)
        helper = (case.target.parent / 'failed-quiz-helper.py').resolve()
        source = FAILED_HELPER
        if change:
            source = source.replace(*change)
        helper.write_text(source)
        candidate = case.work.load()['expected_fingerprint']
        view = host.register({'schema_version': 1, 'id': recipe_id,
                              'title': 'Independent synthetic failed fixture',
                              'description': 'No actual quiz/browser/phone is tested.',
                              'effects': ['Run one tiny owned subprocess and write a synthetic failed report.'],
                              'checks': [{'id': 'synthetic-assertion', 'title': 'Synthetic failure'},
                                         {'id': 'browser-integrity', 'title': 'Synthetic completion'}],
                              'argv': [sys.executable, '{recipe_root}/helper.py', '{output}', candidate],
                              'files': [{'source': str(helper), 'path': 'helper.py'}], 'timeout_seconds': 10},
                             'Synthetic independent verifier registrar')
        host.reserve(view['recipe_hash'], candidate, 'Synthetic independent technical reviewer')
        result = host.perform()
        self.assertEqual(result['status'], 'failed', result)
        self.assertTrue(event.gate(case.work.load()))
        return case, host, event, result, QuizFailures(case.work)

    def test_one_explicit_failure_review_bypasses_missing_human_evidence_only_for_analysis(self):
        for verdict in ['accept', 'changes_requested']:
            with self.subTest(verdict=verdict):
                case, host, event, result, failures = self.build()
                before = EventObservationsIndependentTests.identity(case)
                view = failures.view()
                self.assertTrue(view['can_review'], view)
                self.assertEqual(EventObservationsIndependentTests.identity(case), before)
                case.executor.overrides['qa'] = {
                    'verdict': verdict, 'summary': 'Synthetic QA failure analysis only.',
                    'findings': ([] if verdict == 'accept' else [{'severity': 'medium', 'description': 'Synthetic source correction remains.', 'path': 'feature.txt:1'}]),
                    'blockers': [], 'acceptance': [{'criterion': c, 'verdict': 'pass', 'evidence': 'Synthetic report only.'} for c in EVENT_CRITERIA]}
                state = failures.review(view['failure_hash'], view['candidate'], 'Synthetic failed-check reviewer')
                self.assertEqual(case.executor.calls, before[2] + ['qa'])
                self.assertEqual(state['status'], 'blocked')
                self.assertFalse(state.get('acceptance'))
                self.assertEqual(source_fingerprint(case.target), before[1])
                self.assertTrue(event.gate(state))
                self.assertFalse(failures.view()['can_review'])
                with self.assertRaises(WorkError):
                    failures.review(view['failure_hash'], view['candidate'], 'Synthetic replay actor')
                with self.assertRaises(WorkError):
                    case.work.accept(view['candidate'], 'Synthetic forbidden acceptance')
                self.assertEqual(case.executor.calls, before[2] + ['qa'])

    def test_unsafe_cleanup_unsupported_recipe_and_changed_artifacts_refuse_without_calls(self):
        variants = [dict(change=("'cleanup_verified':True", "'cleanup_verified':False")),
                    dict(change=("'owned_children_stopped':1", "'owned_children_stopped':0")),
                    dict(change=("'source_unchanged':True", "'source_unchanged':False")),
                    dict(recipe_id='unsupported-independent-fixture'), {}, {}]
        for index, variant in enumerate(variants):
            with self.subTest(index=index):
                case, host, event, result, failures = self.build(**variant)
                original = failures.view()
                if index == 4:
                    (host._attempt(result['attempt_id']) / 'quiz-observations.json').write_text('{}')
                elif index == 5:
                    (case.target / 'feature.txt').write_text('unreviewed candidate')
                before = EventObservationsIndependentTests.identity(case)
                self.assertFalse(failures.view()['can_review'])
                with self.assertRaises((WorkError, OSError, ValueError)):
                    failures.review(original.get('failure_hash') or '0' * 64,
                                    original.get('candidate') or source_fingerprint(case.target),
                                    'Synthetic failed-check actor')
                self.assertEqual(EventObservationsIndependentTests.identity(case), before)

    def test_failure_http_requires_exact_review_identity_session_origin_and_actor(self):
        case, host, event, result, failures = self.build(dashboard=True)
        view = failures.view()
        self.assertTrue(view['can_review'], view)
        body = dict(action='review-quiz-failure', failure_hash=view['failure_hash'], candidate=view['candidate'], actor='Synthetic HTTP failure reviewer')
        route = '/api/projects/project-1/runs/feature-1/actions'
        before = EventObservationsIndependentTests.identity(case)
        self.assertEqual(case.request(route, body, token=False)[0], 401)
        self.assertEqual(case.request(route, body, origin=False)[0], 403)
        for changed in [dict(body, argv=['unsafe']), dict(body, actor=''),
                        dict(body, failure_hash='0' * 64), dict(body, candidate='0' * 64)]:
            status, _ = case.action(**changed)
            if status == 202:
                self.assertEqual(case.wait_job()['status'], 'failed')
            else:
                self.assertEqual(status, 409)
            self.assertEqual(EventObservationsIndependentTests.identity(case), before)
        self.assertEqual(case.action(**body)[0], 202)
        self.assertEqual(case.wait_job()['status'], 'completed')
        self.assertEqual(case.executor.calls, before[2] + ['qa'])
        self.assertEqual(case.work.load()['status'], 'blocked')
        self.assertFalse(case.work.load().get('acceptance'))

    def test_exhausted_failure_analysis_requires_separate_capacity_approval(self):
        case, host, event, result, failures = self.build(exhausted=True)
        before = EventObservationsIndependentTests.identity(case)
        view = failures.view()
        self.assertTrue(view['can_review'], view)
        self.assertTrue(view['requires_capacity'], view)
        self.assertEqual(view['remaining'], 0)
        state = failures.review(view['failure_hash'], view['candidate'], 'Synthetic capacity-limited reviewer')
        self.assertEqual((state['status'], state['blocked_kind']), ('blocked', 'limit'))
        self.assertEqual(case.executor.calls, before[2])
        self.assertEqual(case.work.effective_limits(state)['max_invocations'], 7)
        self.assertFalse(state.get('acceptance'))
        self.assertEqual(source_fingerprint(case.target), before[1])


if __name__ == '__main__':
    unittest.main()
