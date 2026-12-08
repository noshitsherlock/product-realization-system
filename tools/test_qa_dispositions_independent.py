#!/usr/bin/env python3
"""Independent exact-low-finding deferral contracts; fixture roles, real checks."""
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
from delivery.qa_dispositions import QADispositions
from delivery.work import WorkError, digest, source_fingerprint
import test_work_coordinator as fixtures

FINDINGS = [
    {'severity': 'low', 'description': 'Keyboard focus could be clearer; this is not an accessibility conformance claim.', 'path': 'feature.txt'},
    {'severity': 'low', 'description': 'Large datasets need a performance follow-up; no performance fix was observed.', 'path': 'feature.txt'},
]
LOW_QA = dict(copy.deepcopy(fixtures.QA), verdict='changes_requested', findings=FINDINGS)


class QADispositionsIndependentTests(unittest.TestCase):
    def build(self, qa=None, max_invocations=7):
        case = fixtures.CoordinatorTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.executor.overrides['qa'] = copy.deepcopy(LOW_QA if qa is None else qa)
        def block_second_engineer(request):
            if request.role == 'engineer' and case.executor.calls.count('engineer') > 1:
                case.executor.write_feature = False
                case.executor.overrides['engineer'] = dict(copy.deepcopy(fixtures.ENGINEER), status='blocked', changed_files=[], blockers=['Findings are outside approved source changes.'])
        case.executor.on_role = block_second_engineer
        state = case.start(max_invocations=max_invocations)
        state = case.work.approve(case.work.scope_digest(state), 'Synthetic scope reviewer')
        self.assertEqual(state['status'], 'blocked')
        return case

    @staticmethod
    def snapshot(case):
        return (case.work.state_path.read_bytes(), source_fingerprint(case.target), list(case.executor.calls))

    @staticmethod
    def reasons(findings=FINDINGS):
        return {digest(f): 'Defer this observed limitation outside this narrowly approved slice; no fix or conformance is claimed.' for f in findings}

    def test_exact_review_and_approval_preserve_authority_then_require_new_independent_qa(self):
        case = self.build()
        original = case.work.load()
        self.assertEqual((original['phase'], case.executor.calls), ('engineer', ['product_lead', 'engineer', 'qa', 'engineer']))
        before = self.snapshot(case)
        disposition = QADispositions(case.work)
        review = disposition.review(self.reasons())
        self.assertEqual(self.snapshot(case), before)
        context = disposition.approve(review['review_hash'], review['candidate'], 'Synthetic technical reviewer')
        approved = case.work.load()
        self.assertEqual(case.executor.calls, before[2])
        self.assertEqual(source_fingerprint(case.target), before[1])
        for key in ('approval', 'definition', 'check_results', 'expected_fingerprint'):
            self.assertEqual(approved[key], original[key])
        self.assertEqual(approved['fix_rounds'], original['fix_rounds'])
        self.assertEqual((approved['status'], approved['phase']), ('ready', 'qa'))
        self.assertFalse(approved.get('acceptance'))
        self.assertEqual([x['finding'] for x in context['findings']], FINDINGS)
        self.assertIn('No criterion', context['boundary'])
        case.executor.overrides['qa'] = dict(copy.deepcopy(LOW_QA), verdict='accept', summary='All criteria pass; exact keyboard and performance limitations remain deferred and were not fixed.')
        state = case.work.resume()
        self.assertEqual(state['status'], 'awaiting_acceptance')
        self.assertEqual(case.executor.calls, before[2] + ['qa'])
        self.assertFalse(state.get('acceptance'))
        self.assertEqual(state['reports']['qa']['findings'], FINDINGS)
        prompt = case.executor.prompts[-1][1]
        self.assertIn('reviewed_low_findings', prompt)
        self.assertIn('never hide it', prompt)
        handoff = (case.work.directory / 'handoff.md').read_text()
        for finding in FINDINGS:
            self.assertIn(finding['description'], handoff)

    def test_default_contract_and_changed_findings_remain_strict(self):
        case = self.build()
        self.assertFalse(QADispositions(case.work).allows(case.work.load(), FINDINGS))
        for variant in ('changed', 'more_severe', 'missing', 'new'):
            with self.subTest(variant=variant):
                case = self.build()
                disposition = QADispositions(case.work)
                review = disposition.review(self.reasons())
                disposition.approve(review['review_hash'], review['candidate'], 'Synthetic reviewer')
                findings = copy.deepcopy(FINDINGS)
                if variant == 'changed': findings[0]['description'] += ' changed'
                elif variant == 'more_severe': findings[0]['severity'] = 'medium'
                elif variant == 'missing': findings.pop()
                else: findings.append(dict(findings[0], description='New limitation'))
                case.executor.overrides['qa'] = dict(copy.deepcopy(fixtures.QA), findings=findings)
                state = case.work.resume()
                self.assertNotEqual(state['status'], 'awaiting_acceptance')
                self.assertFalse(state.get('acceptance'))

    def test_review_requires_every_passing_criterion_checks_and_low_findings(self):
        for variant in ('failed', 'blocked', 'missing_criterion', 'empty_evidence', 'blocker', 'medium'):
            with self.subTest(variant=variant):
                report = copy.deepcopy(LOW_QA)
                if variant == 'failed': report['acceptance'][0]['verdict'] = 'fail'
                elif variant == 'blocked': report['acceptance'][0]['verdict'] = 'blocked'
                elif variant == 'missing_criterion': report['acceptance'] = []
                elif variant == 'empty_evidence': report['acceptance'][0]['evidence'] = ''
                elif variant == 'blocker': report['blockers'] = ['Missing proof']
                else: report['findings'][0]['severity'] = 'medium'
                case = self.build(report)
                before = self.snapshot(case)
                with self.assertRaises((WorkError, ValueError)):
                    QADispositions(case.work).review(self.reasons(report['findings']))
                self.assertEqual(self.snapshot(case), before)

    def test_missing_reasons_actor_and_capacity_refuse_without_calls(self):
        case = self.build()
        disposition = QADispositions(case.work)
        before = self.snapshot(case)
        for reasons in ({}, {digest(FINDINGS[0]): 'Only one'}, {k: '' for k in self.reasons()}, {k: 'x' * 2001 for k in self.reasons()}):
            with self.assertRaises(WorkError): disposition.review(reasons)
            self.assertEqual(self.snapshot(case), before)
        review = disposition.review(self.reasons())
        for actor in ('', 'bad\nactor', 'x' * 201):
            with self.assertRaises(WorkError): disposition.approve(review['review_hash'], review['candidate'], actor)
            self.assertEqual(self.snapshot(case), before)
        for key in ('review_hash', 'candidate'):
            args = dict(review_hash=review['review_hash'], candidate=review['candidate'], actor='Synthetic reviewer')
            args[key] = '0' * 64
            with self.assertRaises(WorkError): disposition.approve(**args)
            self.assertEqual(self.snapshot(case), before)
        exhausted = self.build(max_invocations=4)
        before = self.snapshot(exhausted)
        with self.assertRaises(WorkError): QADispositions(exhausted.work).review(self.reasons())
        self.assertEqual(self.snapshot(exhausted), before)

    def test_review_binding_tamper_source_changes_and_symlinks_refuse(self):
        for artifact in ('source', 'scope', 'report', 'engineer_report', 'review', 'symlink', 'report_symlink', 'scope_symlink', 'checks', 'check_argv', 'receipt', 'attempt', 'approval'):
            with self.subTest(artifact=artifact):
                case = self.build()
                disposition = QADispositions(case.work)
                review = disposition.review(self.reasons())
                if artifact == 'source': (case.target / 'feature.txt').write_text('external change')
                elif artifact == 'scope':
                    path = case.work.directory / 'scope.md'; path.write_text(path.read_text() + '\nChanged')
                elif artifact == 'report':
                    path = case.work.directory / 'reports/03-qa.json'; value = json.loads(path.read_text()); value['summary'] = 'Changed'; path.write_text(json.dumps(value))
                elif artifact == 'engineer_report':
                    path = case.work.directory / 'reports/04-engineer.json'; value = json.loads(path.read_text()); value['summary'] = 'Changed'; path.write_text(json.dumps(value))
                elif artifact in ('report_symlink', 'scope_symlink'):
                    path = case.work.directory / ('reports/03-qa.json' if artifact == 'report_symlink' else 'scope.json')
                    other = case.target.parent / 'other-metadata.json'; path.rename(other); path.symlink_to(other)
                elif artifact in ('review', 'symlink'):
                    path = disposition.directory / 'review.json'
                    if artifact == 'review':
                        value = json.loads(path.read_text()); value['binding']['reasons'] = {}; path.write_text(json.dumps(value))
                    else:
                        other = case.target.parent / 'other-review.json'; path.rename(other); path.symlink_to(other)
                else:
                    state = case.work.load()
                    if artifact == 'checks': state['check_results'][0]['returncode'] = 1
                    elif artifact == 'check_argv': state['check_results'][0]['argv'] = [sys.executable, '-c', 'pass']
                    elif artifact == 'receipt': state['host_verification_receipt'] = {'tampered': True}
                    elif artifact == 'approval': state['approval']['scope_hash'] = '0' * 64
                    else: state['attempts'][-1]['source_after'] = '0' * 64
                    case.work.state_path.write_text(json.dumps(state))
                before = self.snapshot(case)
                with self.assertRaises((WorkError, ValueError, KeyError)):
                    disposition.approve(review['review_hash'], review['candidate'], 'Synthetic reviewer')
                self.assertEqual(self.snapshot(case), before)

    def test_required_host_context_is_not_waived_by_low_finding_review(self):
        from delivery.host_verification import HostVerification
        case = self.build()
        before = self.snapshot(case)
        with mock.patch.object(HostVerification, 'required', new_callable=mock.PropertyMock, return_value=True):
            with mock.patch.object(HostVerification, 'context', side_effect=WorkError('Missing or stale host proof')) as context:
                with self.assertRaisesRegex(WorkError, 'Missing or stale'):
                    QADispositions(case.work).review(self.reasons())
                context.assert_called_once()
        self.assertEqual(self.snapshot(case), before)

    def test_real_synthetic_host_receipt_and_artifact_stay_required(self):
        from test_host_verification import HostVerificationTests
        for tamper in (False, True):
            with self.subTest(tamper=tamper):
                case = HostVerificationTests()
                case.setUp()
                self.addCleanup(case.doCleanups)
                result = case.perform()
                case.executor.overrides['qa'] = copy.deepcopy(LOW_QA)
                def stop_engineer(request):
                    if request.role == 'engineer':
                        case.executor.write_feature = False
                        case.executor.overrides['engineer'] = dict(copy.deepcopy(fixtures.ENGINEER), status='blocked', changed_files=[], blockers=['Outside scope'])
                case.executor.on_role = stop_engineer
                state = case.work.resume(verification_receipt=result['receipt_hash'])
                self.assertEqual((state['status'], state['phase']), ('blocked', 'engineer'))
                receipt = copy.deepcopy(state['host_verification_receipt'])
                disposition = QADispositions(case.work)
                review = disposition.review(self.reasons())
                if tamper:
                    artifacts = list(case.host.directory.rglob('proof.txt'))
                    self.assertTrue(artifacts)
                    for artifact in artifacts: artifact.write_text('Changed original host observation')
                    before = self.snapshot(case)
                    with self.assertRaises((WorkError, ValueError)):
                        disposition.approve(review['review_hash'], review['candidate'], 'Synthetic reviewer')
                    self.assertEqual(self.snapshot(case), before)
                else:
                    disposition.approve(review['review_hash'], review['candidate'], 'Synthetic reviewer')
                    case.executor.overrides['qa'] = dict(copy.deepcopy(LOW_QA), verdict='accept')
                    state = case.work.resume()
                    self.assertEqual(state['status'], 'awaiting_acceptance')
                    self.assertEqual(state['host_verification_receipt'], receipt)

    def test_cli_review_and_approval_need_exact_operator_fields(self):
        from delivery.work_cli import register_work_parser
        parser = argparse.ArgumentParser()
        register_work_parser(parser.add_subparsers(), lambda args: args)
        for action in ('review-qa-findings', 'defer-qa-findings'):
            command = ['work', action, '--target', '/disposable', '--id', 'fixture']
            with mock.patch('sys.stderr'):
                with self.assertRaises(SystemExit): parser.parse_args(command)
            fields = ['--reasons-file', '/disposable/reasons.json'] if action == 'review-qa-findings' else ['--review-hash', 'a' * 64, '--candidate', 'b' * 64, '--actor', 'Synthetic reviewer']
            parsed = parser.parse_args(command + fields)
            self.assertEqual(parsed.work_action, action)


if __name__ == '__main__': unittest.main()
