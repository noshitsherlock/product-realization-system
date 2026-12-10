#!/usr/bin/env python3
"""Backend recovery contracts; synthetic roles, real disposable local checks."""
from __future__ import annotations

import argparse
import copy
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from delivery.qa_corrections import QACorrections
from delivery.qa_recovery import QARecovery
from delivery.work import WorkError, source_fingerprint
from delivery.work_cli import register_work_parser
import test_qa_corrections_independent as fixtures


class RecoveryBackendTests(unittest.TestCase):
    def build(self, maximum=4):
        owner = fixtures.QACorrectionsIndependentTests()
        report = copy.deepcopy(fixtures.MIXED_QA)
        report['acceptance'][0]['verdict'] = 'blocked'
        case = owner.build(report=report, max_invocations=maximum)
        self.addCleanup(owner.doCleanups)
        return case

    def test_preemptive_review_approval_and_repair_are_separate(self):
        case = self.build()
        before = case.work.load()
        source = source_fingerprint(case.target)
        calls = list(case.executor.calls)
        recovery = QARecovery(case.work)
        view = recovery.view()
        self.assertTrue(view['can_prepare_capacity'], view)
        self.assertEqual(view['capacity']['remaining'], 1)
        self.assertFalse(view['can_repair'])
        pending = recovery.prepare_capacity(view['qa_hash'], view['candidate'])
        self.assertTrue(pending['can_approve_capacity'])
        proposed = case.work.load()
        self.assertEqual(case.work.effective_limits(proposed)['max_invocations'], 4)
        self.assertEqual(proposed['blocked_kind'], 'prerequisite')
        approved = case.work.approve_extension(pending['extension_hash'], 'Fixture technical operator')
        self.assertEqual((approved['status'], approved['phase']), ('blocked', 'qa'))
        self.assertEqual(case.work.effective_limits(approved), {'max_invocations': 9, 'fix_limit': 2})
        self.assertEqual(approved['fix_rounds'], 0)
        self.assertEqual(approved['definition'], before['definition'])
        self.assertEqual(approved['approval'], before['approval'])
        self.assertEqual(source_fingerprint(case.target), source)
        self.assertEqual(case.executor.calls, calls)
        correction = QACorrections(case.work).view()
        self.assertTrue(correction['can_request'])
        with mock.patch.object(case.work, '_advance', side_effect=lambda state: state):
            state = QACorrections(case.work).request(correction['qa_hash'], correction['candidate'], 'Fixture repair operator')
        self.assertEqual((state['status'], state['phase'], state['fix_rounds']), ('ready', 'engineer', 1))
        self.assertFalse(state.get('acceptance'))
        self.assertEqual(case.executor.calls, calls)

    def test_allowance_with_room_keeps_default_extension_rules(self):
        case = self.build(maximum=7)
        view = QARecovery(case.work).view()
        self.assertFalse(view['can_prepare_capacity'])
        self.assertTrue(view['can_repair'])
        before = case.work.state_path.read_bytes()
        with self.assertRaises(WorkError):
            QARecovery(case.work).prepare_capacity(view['qa_hash'], view['candidate'])
        with self.assertRaises(WorkError):
            case.work.extend(max_invocations=12, fix_limit=2, reason='Not an exhausted limit action')
        self.assertEqual(case.work.state_path.read_bytes(), before)

    def test_review_refuses_stale_hash_and_changed_checkpoint(self):
        case = self.build()
        recovery = QARecovery(case.work)
        view = recovery.view()
        before = case.work.state_path.read_bytes()
        with self.assertRaises(WorkError):
            recovery.prepare_capacity('0' * 64, view['candidate'])
        self.assertEqual(case.work.state_path.read_bytes(), before)
        pending = recovery.prepare_capacity(view['qa_hash'], view['candidate'])
        state = case.work.load()
        case.work.save(state, 'fixture.changed_checkpoint', {'note': 'A real intervening event'})
        snapshot = case.work.state_path.read_bytes()
        with self.assertRaises(WorkError):
            case.work.approve_extension(pending['extension_hash'], 'Fixture technical operator')
        self.assertEqual(case.work.state_path.read_bytes(), snapshot)
        self.assertEqual(len(case.executor.calls), 3)

    def test_replacement_verifier_does_not_strand_engineering_or_waive_qa(self):
        import test_host_verification as host_fixtures
        from delivery.host_verification import HostVerification
        case = self.build(maximum=7)
        helper = (case.target.parent / 'host-fixture.py').resolve()
        helper.write_text(host_fixtures.HELPER)
        host = HostVerification(case.work)
        recipe = {'schema_version': 1, 'id': 'recovery-fixture-v1', 'title': 'Synthetic review fixture',
                  'description': 'Owned local synthetic evidence only.', 'effects': ['Write protected synthetic proof.'],
                  'checks': [{'id': 'native-case', 'title': 'Observe synthetic subprocess'}],
                  'argv': [sys.executable, '{recipe_root}/helper.py', '{output}', 'passed'],
                  'files': [{'source': str(helper), 'path': 'helper.py'}], 'timeout_seconds': 10}
        view = host.register(recipe, 'Fixture verifier operator')
        host.reserve(view['recipe_hash'], view['candidate'], 'Fixture verifier operator')
        proof = host.perform()
        self.assertEqual(proof['status'], 'passed')
        state = case.work.resume(verification_receipt=proof['receipt_hash'])
        self.assertEqual((state['status'], state['phase']), ('blocked', 'qa'))
        old_receipt = state['host_verification_receipt']
        host.register(dict(recipe, id='recovery-fixture-v2'), 'Fixture replacement verifier operator')
        review = QACorrections(case.work).view()
        self.assertTrue(review['can_request'], review)
        calls = list(case.executor.calls)
        state = QACorrections(case.work).request(review['qa_hash'], review['candidate'], 'Fixture repair operator')
        self.assertEqual(case.executor.calls, calls + ['engineer'])
        self.assertEqual((case.target / 'feature.txt').read_text(), 'corrected')
        self.assertEqual((state['status'], state['phase'], state['blocked_kind']), ('blocked', 'qa', 'prerequisite'))
        self.assertEqual(state['host_verification_receipt'], old_receipt)
        self.assertIn('verification evidence', state['reason'].lower())
        self.assertFalse(state.get('acceptance'))

    def test_cli_requires_exact_capacity_review_identity(self):
        parser = argparse.ArgumentParser()
        register_work_parser(parser.add_subparsers(), lambda args: args)
        args = parser.parse_args(['work', 'prepare-qa-capacity', '--target', '/tmp/fixture', '--id', 'fixture',
                                  '--qa-hash', 'a' * 64, '--candidate', 'b' * 64])
        self.assertEqual(args.work_action, 'prepare-qa-capacity')
        self.assertEqual(args.qa_hash, 'a' * 64)
        status = parser.parse_args(['work', 'qa-recovery-status', '--target', '/tmp/fixture', '--id', 'fixture'])
        self.assertEqual(status.work_action, 'qa-recovery-status')


if __name__ == '__main__':
    unittest.main()
