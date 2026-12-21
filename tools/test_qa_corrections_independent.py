#!/usr/bin/env python3
"""Independent mixed-QA correction contracts; disposable repos, no providers."""
from __future__ import annotations

import copy
import argparse
import json
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]

from delivery.qa_corrections import QACorrections
from delivery.work import WorkError, source_fingerprint
import test_work_coordinator as fixtures

SOURCE_CRITERION = 'The feature file contains corrected.'
EVIDENCE_CRITERION = 'A browser observation verifies the completed feature.'
CRITERIA = [SOURCE_CRITERION, EVIDENCE_CRITERION]
MIXED_QA = {
    'verdict': 'changes_requested',
    'summary': 'A source correction is needed; browser observations remain missing.',
    'findings': [{'severity': 'medium', 'description': 'The current source writes broken rather than corrected.', 'path': 'feature.txt'}],
    'acceptance': [
        {'criterion': SOURCE_CRITERION, 'verdict': 'fail', 'evidence': 'The independently observed source file contains broken.'},
        {'criterion': EVIDENCE_CRITERION, 'verdict': 'blocked', 'evidence': 'No matching browser observations have been supplied.'}],
    'blockers': ['Browser observations have not been supplied.']}
AFTER_SOURCE_FIX = {
    'verdict': 'blocked', 'summary': 'Source was corrected; browser evidence still needs review.', 'findings': [],
    'acceptance': [
        {'criterion': SOURCE_CRITERION, 'verdict': 'pass', 'evidence': 'The new source and actual frozen file check were observed.'},
        {'criterion': EVIDENCE_CRITERION, 'verdict': 'blocked', 'evidence': 'Browser observations are still unavailable.'}],
    'blockers': ['Browser observations have not been supplied.']}


class QACorrectionsIndependentTests(unittest.TestCase):
    def build(self, report=None, fixture=fixtures.CoordinatorTests, **limits):
        case = fixture()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.executor.write_feature = False
        case.executor.overrides['product_lead'] = dict(copy.deepcopy(fixtures.LEAD), acceptance_criteria=list(CRITERIA))
        case.executor.overrides['qa'] = copy.deepcopy(MIXED_QA if report is None else report)

        def write_source(request):
            if request.role == 'engineer':
                content = 'broken' if case.executor.calls.count('engineer') == 1 else 'corrected'
                (case.target / 'feature.txt').write_text(content)

        case.executor.on_role = write_source
        checks = [[sys.executable, '-c', "from pathlib import Path; assert Path('feature.txt').is_file(); print('observed actual file check')"]]
        case.work.create('Correct one fixture source file; preserve a separate browser evidence gate.', checks,
                         max_invocations=limits.get('max_invocations', 7), fix_limit=limits.get('fix_limit', 2))
        state = case.work.load()
        state = case.work.approve(case.work.scope_digest(state), 'Independent synthetic scope reviewer')
        self.assertEqual((state['status'], state['phase'], state['blocked_kind']), ('blocked', 'qa', 'prerequisite'))
        self.assertEqual(case.executor.calls, ['product_lead', 'engineer', 'qa'])
        return case

    @staticmethod
    def snapshot(case):
        return {'state': case.work.state_path.read_bytes(), 'source': source_fingerprint(case.target),
                'calls': list(case.executor.calls),
                'report': (case.work.directory / 'reports/03-qa.json').read_bytes()}

    def test_existing_resume_cannot_honestly_resolve_mixed_source_and_evidence_failure(self):
        case = self.build()
        before_calls = list(case.executor.calls)
        result = case.work.resume('Inspect the unchanged QA source findings; missing browser evidence was not resolved.')
        self.assertEqual(result['status'], 'blocked')
        self.assertEqual(case.executor.calls, before_calls + ['qa'])
        self.assertEqual((case.target / 'feature.txt').read_text(), 'broken')
        self.assertEqual(result['fix_rounds'], 0)

    def test_view_is_offline_and_correction_boundary_preserves_scope_capacity_and_missing_proof(self):
        case = self.build()
        before = self.snapshot(case)
        state = case.work.load()
        approval = copy.deepcopy(state['approval'])
        definition = copy.deepcopy(state['definition'])
        checkpoint = copy.deepcopy(state['qa_evidence_checkpoint'])
        correction = QACorrections(case.work)
        view = correction.view()
        self.assertTrue(view['can_request'], view)
        self.assertEqual(view['candidate'], state['expected_fingerprint'])
        self.assertTrue(view['qa_hash'])
        self.assertEqual(self.snapshot(case), before)
        with mock.patch.object(case.work, '_advance', side_effect=lambda state: state):
            result = correction.request(view['qa_hash'], view['candidate'], 'Independent synthetic correction reviewer')
        self.assertEqual((result['status'], result['phase'], result['fix_rounds']), ('ready', 'engineer', 1))
        self.assertEqual(result['approval'], approval)
        self.assertEqual(result['definition'], definition)
        self.assertEqual(result['qa_evidence_checkpoint'], checkpoint)
        self.assertFalse(result.get('acceptance'))
        self.assertEqual(case.executor.calls, before['calls'])
        self.assertEqual(source_fingerprint(case.target), before['source'])
        events = [entry['event'] for entry in result['events']]
        self.assertIn('qa.corrections_requested', events)
        self.assertNotEqual(events[-1], 'prerequisite.operator_resolved')

    def test_explicit_correction_runs_engineer_real_checks_and_qa_without_accepting_missing_evidence(self):
        case = self.build()
        prior = case.work.load()
        case.executor.overrides['qa'] = copy.deepcopy(AFTER_SOURCE_FIX)
        correction = QACorrections(case.work)
        view = correction.view()
        result = correction.request(view['qa_hash'], view['candidate'], 'Independent synthetic correction reviewer')
        self.assertEqual(case.executor.calls, ['product_lead', 'engineer', 'qa', 'engineer', 'qa'])
        self.assertEqual((case.target / 'feature.txt').read_text(), 'corrected')
        self.assertEqual((result['status'], result['phase']), ('blocked', 'qa'))
        self.assertEqual(result['fix_rounds'], 1)
        self.assertNotEqual(result['expected_fingerprint'], prior['expected_fingerprint'])
        self.assertEqual(result['approval'], prior['approval'])
        self.assertEqual(result['definition'], prior['definition'])
        self.assertFalse(result.get('acceptance'))
        self.assertTrue(result['check_results'])
        self.assertTrue(all(item['returncode'] == 0 and item['guest_started'] for item in result['check_results']))
        self.assertTrue(all(item['candidate'] == result['expected_fingerprint'] for item in result['check_results']))
        self.assertIn('Browser observations', result['reason'])
        self.assertFalse(QACorrections(case.work).view()['can_request'])
        self.assertEqual((case.work.directory / 'reports/03-qa.json').read_text(), json.dumps(MIXED_QA, indent=2) + '\n')

    def test_hash_candidate_actor_and_source_changes_refuse_without_spending_or_state_change(self):
        case = self.build()
        correction = QACorrections(case.work)
        view = correction.view()
        before = self.snapshot(case)
        for qa_hash, candidate, actor in [
            ('0' * 64, view['candidate'], 'Independent reviewer'),
            (view['qa_hash'], '0' * 64, 'Independent reviewer'),
            (view['qa_hash'], view['candidate'], ''),
            (view['qa_hash'], view['candidate'], 'bad\nactor')]:
            with self.subTest(qa_hash=qa_hash, candidate=candidate, actor=actor):
                with self.assertRaises((WorkError, ValueError)):
                    correction.request(qa_hash, candidate, actor)
                self.assertEqual(self.snapshot(case), before)
        (case.target / 'feature.txt').write_text('external change')
        changed = self.snapshot(case)
        self.assertFalse(correction.view()['can_request'])
        with self.assertRaises(WorkError):
            correction.request(view['qa_hash'], view['candidate'], 'Independent reviewer')
        self.assertEqual(self.snapshot(case), changed)

    def test_invalid_or_nonactionable_reports_cannot_open_a_correction_route(self):
        variants = []
        report = copy.deepcopy(MIXED_QA); report['verdict'] = 'blocked'; report['findings'] = []; variants.append(('blocked evidence without actionable source findings', report))
        report = copy.deepcopy(MIXED_QA); report['acceptance'][0]['verdict'] = 'blocked'; report['findings'][0]['severity'] = 'low'; variants.append(('evidence-only low finding without failed criterion', report))
        report = copy.deepcopy(MIXED_QA); report['findings'] = []; variants.append(('no source finding', report))
        report = copy.deepcopy(MIXED_QA); report['findings'][0]['path'] = '../../outside.py'; variants.append(('escaped path', report))
        report = copy.deepcopy(MIXED_QA); report['findings'][0]['path'] = '.git/config'; variants.append(('protected metadata', report))
        report = copy.deepcopy(MIXED_QA); report['findings'][0]['path'] = 'missing-file.py'; variants.append(('missing source', report))
        report = copy.deepcopy(MIXED_QA); report['acceptance'][0]['criterion'] = EVIDENCE_CRITERION; variants.append(('duplicate criterion', report))
        report = copy.deepcopy(MIXED_QA); report['acceptance'].pop(); variants.append(('missing criterion', report))
        report = copy.deepcopy(MIXED_QA); report['acceptance'][0]['evidence'] = ''; variants.append(('no failure evidence', report))
        for label, report in variants:
            with self.subTest(label=label):
                case = self.build(report)
                correction = QACorrections(case.work)
                before = self.snapshot(case)
                self.assertFalse(correction.view()['can_request'], label)
                self.assertEqual(self.snapshot(case), before)

    def test_numeric_line_ranges_are_annotations_without_weakening_path_guards(self):
        report=copy.deepcopy(MIXED_QA)
        report['findings']=[dict(report['findings'][0],path=name) for name in
            ['feature.txt:41-43','feature.txt:70-76','feature.txt:41','feature.txt:41:3']]
        case=self.build(report);view=QACorrections(case.work).view()
        self.assertTrue(view['can_request'],view);self.assertEqual(len(view['findings']),4)
        for path in ('../../outside.py:41-43','.git/config:70-76','/tmp/outside.py:1-3',
                     'feature.txt:41-forty','feature.txt:41-43:9'):
            with self.subTest(path=path):
                unsafe=copy.deepcopy(MIXED_QA);unsafe['findings'][0]['path']=path
                owned=self.build(unsafe);before=self.snapshot(owned)
                self.assertFalse(QACorrections(owned.work).view()['can_request'])
                self.assertEqual(self.snapshot(owned),before)
        class LinkedSource(fixtures.CoordinatorTests):
            def setUp(self):
                super().setUp();(self.target/'source-link.txt').symlink_to('feature.txt')
        linked=copy.deepcopy(MIXED_QA);linked['findings'][0]['path']='source-link.txt:41-43'
        owned=self.build(linked,fixture=LinkedSource);before=self.snapshot(owned)
        self.assertFalse(QACorrections(owned.work).view()['can_request'])
        self.assertEqual(self.snapshot(owned),before)

    def test_exhausted_fix_or_role_capacity_is_never_increased(self):
        for limits in ({'fix_limit': 0}, {'max_invocations': 4}):
            with self.subTest(limits=limits):
                case = self.build(**limits)
                before = self.snapshot(case)
                correction = QACorrections(case.work)
                view = correction.view()
                self.assertFalse(view['can_request'], view)
                with self.assertRaises(WorkError):
                    correction.request(view.get('qa_hash') or '0' * 64,
                                       view.get('candidate') or case.work.load()['expected_fingerprint'], 'Independent reviewer')
                self.assertEqual(self.snapshot(case), before)

    def test_canonical_report_and_scope_artifact_tampering_refuse_before_a_call(self):
        for artifact in ('qa', 'scope', 'scope_markdown', 'approval', 'proposal', 'attempt'):
            with self.subTest(artifact=artifact):
                case = self.build()
                correction = QACorrections(case.work)
                view = correction.view()
                if artifact == 'qa':
                    path = case.work.directory / 'reports/03-qa.json'
                    report = json.loads(path.read_text()); report['summary'] = 'Changed outside recorded QA'; path.write_text(json.dumps(report))
                elif artifact == 'scope':
                    path = case.work.directory / 'scope.json'
                    scope = json.loads(path.read_text()); scope['proposal']['summary'] = 'Unreviewed scope change'; path.write_text(json.dumps(scope))
                elif artifact == 'scope_markdown':
                    path = case.work.directory / 'scope.md'
                    path.write_text(path.read_text() + '\nUnreviewed scope change.\n')
                else:
                    state = case.work.load()
                    if artifact == 'approval':
                        state['approval']['scope_hash'] = '0' * 64
                    elif artifact == 'proposal':
                        state['proposal']['summary'] = 'Unreviewed proposal change'
                    else:
                        state['attempts'][-1]['source_after'] = '0' * 64
                    case.work.state_path.write_text(json.dumps(state))
                before = self.snapshot(case)
                self.assertFalse(correction.view()['can_request'])
                with self.assertRaises(WorkError):
                    correction.request(view['qa_hash'], view['candidate'], 'Independent reviewer')
                self.assertEqual(self.snapshot(case), before)

    def test_cli_parser_requires_exact_bound_review_fields(self):
        from delivery.work_cli import register_work_parser
        parser = argparse.ArgumentParser()
        register_work_parser(parser.add_subparsers(), lambda args: args)
        command = ['work', 'request-qa-corrections', '--target', '/disposable', '--id', 'fixture']
        with mock.patch('sys.stderr'):
            with self.assertRaises(SystemExit):
                parser.parse_args(command)
        parsed = parser.parse_args(command + ['--qa-hash', 'a' * 64, '--candidate', 'b' * 64, '--actor', 'Fixture reviewer'])
        self.assertEqual((parsed.qa_hash, parsed.candidate, parsed.actor), ('a' * 64, 'b' * 64, 'Fixture reviewer'))

    def test_protected_http_offline_review_and_exact_correction_dispatch(self):
        from test_dashboard import DashboardTests
        case = self.build(fixture=DashboardTests)
        before = self.snapshot(case)
        detail = case.detail()
        view = detail['qa_corrections']
        self.assertTrue(view['can_request'])
        self.assertIn('request-qa-corrections', detail['actions'])
        self.assertEqual(self.snapshot(case), before)
        body = {'action': 'request-qa-corrections', 'qa_hash': view['qa_hash'], 'candidate': view['candidate'], 'actor': 'Independent HTTP reviewer'}
        path = '/api/projects/project-1/runs/feature-1/actions'
        self.assertEqual(case.request(path, body, token=False)[0], 401)
        self.assertEqual(case.request(path, body, origin=False)[0], 403)
        self.assertEqual(case.action(**dict(body, command=['unsafe']))[0], 409)
        self.assertEqual(case.action(**dict(body, candidate=''))[0], 409)
        self.assertEqual(case.action(**dict(body, actor='x' * 10001))[0], 409)
        self.assertEqual(self.snapshot(case), before)
        self.assertEqual(case.action(**dict(body, qa_hash='0' * 64))[0], 202)
        self.assertEqual(case.wait_job()['status'], 'failed')
        self.assertEqual(self.snapshot(case), before)
        case.executor.overrides['qa'] = copy.deepcopy(AFTER_SOURCE_FIX)
        self.assertEqual(case.action(**body)[0], 202)
        self.assertEqual(case.wait_job()['status'], 'completed')
        self.assertEqual(case.executor.calls, ['product_lead', 'engineer', 'qa', 'engineer', 'qa'])
        self.assertEqual(case.work.load()['status'], 'blocked')
        self.assertFalse(case.detail()['qa_corrections']['can_request'])


if __name__ == '__main__':
    unittest.main()
