#!/usr/bin/env python3
"""Synthetic roles, real protected coordinator state and disposable checks."""
import argparse
import copy
import hashlib
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from delivery.qa_corrections import QACorrections
from delivery.selected_low_repairs import SelectedLowRepairs
from delivery.work import WorkError, source_fingerprint
from delivery.work_cli import register_work_parser
import test_qa_corrections_independent as fixtures


class SelectedLowRepairTests(unittest.TestCase):
    def build(self):
        owner = fixtures.QACorrectionsIndependentTests()
        report = copy.deepcopy(fixtures.MIXED_QA)
        report['findings'][0]['severity'] = 'low'
        report['acceptance'][0]['verdict'] = 'blocked'
        report['findings'].append({'severity': 'low', 'description': 'Another observation remains separate.', 'path': 'README.md'})
        case = owner.build(report=report, max_invocations=12, fix_limit=2)
        self.addCleanup(owner.doCleanups)
        state = case.work.load()
        state['fix_rounds'] = 2  # Synthetic exhausted-fix checkpoint.
        case.work.save(state, 'fixture.fix_checkpoint', {'round': 2})
        return case

    def test_explicit_selection_capacity_approval_and_engineering_are_separate(self):
        case = self.build()
        work, state = case.work, case.work.load()
        canonical = copy.deepcopy(state['reports']['qa'])
        source, calls, scope = source_fingerprint(case.target), list(case.executor.calls), copy.deepcopy(state['approval'])
        selected = SelectedLowRepairs(work)
        before_state = work.state_path.read_bytes()
        self.assertTrue(selected.view()['can_prepare'])
        self.assertEqual(work.state_path.read_bytes(), before_state)
        self.assertFalse(QACorrections(work).view()['can_request'])
        with self.assertRaises(WorkError):
            QACorrections(work).request('x' * 64, source, 'Fixture operator')
        review = selected.prepare(source, [0])
        self.assertEqual(len(review['binding']['findings']), 1)
        self.assertEqual(review['binding']['findings'][0]['severity'], 'low')
        self.assertEqual(review['binding']['minimum_limits'], {'max_invocations': 12, 'fix_limit': 3})
        with self.assertRaises(WorkError):
            selected.request(review['repair_hash'], source, 'Fixture operator')
        extension = selected.prepare_capacity(review['repair_hash'], source)
        self.assertEqual(selected.view()['extension_hash'], extension['extension_hash'])
        self.assertTrue(selected.view()['can_approve_capacity'])
        self.assertEqual(case.executor.calls, calls)
        self.assertEqual(work.effective_limits(work.load()), {'max_invocations': 12, 'fix_limit': 2})
        approved = work.approve_extension(extension['extension_hash'], 'Fixture capacity reviewer')
        self.assertEqual((approved['status'], approved['phase'], approved['fix_rounds']), ('blocked', 'qa', 2))
        self.assertEqual(case.executor.calls, calls)
        self.assertEqual(approved['reports']['qa'], canonical)
        self.assertEqual(approved['approval'], scope)
        self.assertEqual(source_fingerprint(case.target), source)
        self.assertTrue(selected.view()['can_request'])
        self.assertEqual(selected.prepare(source, [0]), review)
        with self.assertRaises(WorkError):
            selected.prepare(source, [1])
        state = selected.request(review['repair_hash'], source, 'Fixture selected-repair operator')
        self.assertEqual(case.executor.calls, calls + ['engineer'])
        self.assertEqual((state['status'], state['phase'], state['fix_rounds']), ('blocked', 'qa', 3))
        self.assertNotEqual(state['expected_fingerprint'], source)
        self.assertEqual(state['reports']['qa'], canonical)
        self.assertEqual(state['approval'], scope)
        self.assertIsNone(state.get('acceptance'))
        self.assertIn('explicitly send', state['reason'])
        with self.assertRaises(WorkError):
            selected.request(review['repair_hash'], source, 'Replay operator')

    def test_unsafe_duplicate_nonlow_and_stale_selections_refuse(self):
        for indices in ([], [0, 0], [-1], [99], ['0'], [1, 0]):
            with self.subTest(indices=indices):
                case = self.build()
                with self.assertRaises(WorkError):
                    SelectedLowRepairs(case.work).prepare(case.work.load()['expected_fingerprint'], indices)
        case = self.build()
        selected = SelectedLowRepairs(case.work)
        candidate = case.work.load()['expected_fingerprint']
        review = selected.prepare(candidate, [0])
        (case.target / 'feature.txt').write_text('Changed after selection')
        with self.assertRaises(WorkError):
            selected.prepare_capacity(review['repair_hash'], candidate)
        self.assertEqual(len(case.executor.calls), 3)

    def test_tampered_canonical_report_and_selection_cannot_gain_capacity(self):
        case = self.build()
        selected = SelectedLowRepairs(case.work)
        state = case.work.load()
        review = selected.prepare(state['expected_fingerprint'], [0])
        path = case.work.directory / 'reports/03-qa.json'
        path.write_text('{}')
        with self.assertRaises(WorkError):
            selected.prepare_capacity(review['repair_hash'], state['expected_fingerprint'])
        self.assertEqual(len(case.executor.calls), 3)

    def test_unrelated_or_changed_capacity_review_cannot_authorize_selection(self):
        case = self.build()
        selected = SelectedLowRepairs(case.work)
        source = case.work.load()['expected_fingerprint']
        review = selected.prepare(source, [0])
        extension = selected.prepare_capacity(review['repair_hash'], source)
        with self.assertRaises(WorkError):
            selected.prepare(source, [1])
        with self.assertRaises(WorkError):
            case.work.approve_extension('0' * 64, 'Fixture operator')
        path = selected.directory / 'review.json'
        path.write_text('{}')
        with self.assertRaises(WorkError):
            case.work.approve_extension(extension['extension_hash'], 'Fixture operator')
        self.assertEqual(len(case.executor.calls), 3)

    def test_cli_requires_explicit_indexes_hash_candidate_and_actor(self):
        parser = argparse.ArgumentParser()
        register_work_parser(parser.add_subparsers(dest='command'), lambda args: None)
        reviewed = parser.parse_args(['work', 'review-selected-low-repair', '--target', '/tmp/owned', '--id', 'fixture',
                                     '--candidate', 'a' * 64, '--finding-index', '1'])
        self.assertEqual(reviewed.finding_index, [1])
        request = parser.parse_args(['work', 'request-selected-low-repair', '--target', '/tmp/owned', '--id', 'fixture',
                                    '--candidate', 'a' * 64, '--repair-hash', 'b' * 64, '--actor', 'Fixture human'])
        self.assertEqual(request.actor, 'Fixture human')

    def test_exact_constraints_and_patch_guidance_reach_engineering_and_bind_capacity(self):
        case = self.build()
        selected = SelectedLowRepairs(case.work)
        source = case.work.load()['expected_fingerprint']
        patch = 'A bounded reviewed fixture diff, never executed by the coordinator.\n'
        constraints = {'requirements': ['Use the explicitly reviewed bound of 100; do not guess another target.'],
                       'allowed_paths': ['feature.txt'],
                       'prepared_patch': {'diff': patch, 'sha256': hashlib.sha256(patch.encode()).hexdigest()}}
        review = selected.prepare(source, [0], constraints)
        self.assertEqual(selected.prepare(source, [0]), review)
        visible = selected.view()['review']
        self.assertEqual(visible['constraints']['requirements'], constraints['requirements'])
        self.assertEqual(visible['constraints']['prepared_patch_sha256'], constraints['prepared_patch']['sha256'])
        self.assertNotIn('diff', visible['constraints'])
        extension = selected.prepare_capacity(review['repair_hash'], source)
        case.work.approve_extension(extension['extension_hash'], 'Fixture exact constraints reviewer')
        altered = copy.deepcopy(constraints)
        altered['requirements'] = ['Use a different target.']
        with self.assertRaises(WorkError):
            selected.prepare(source, [0], altered)
        state = selected.request(review['repair_hash'], source, 'Fixture repair operator')
        self.assertEqual(state['blocked_kind'], 'prerequisite')
        completed = state['selected_low_repair_completed']
        self.assertEqual(completed['binding']['constraints'], constraints)
        prompt = case.work._prompt(dict(state, selected_low_repair_active=review), 'engineer')
        self.assertIn('explicit_selected_low_repair', prompt)
        self.assertIn('100', prompt)
        self.assertIn(patch.strip(), prompt)

    def test_source_changes_outside_reviewed_files_block_before_qa_without_reverting(self):
        case = self.build()
        selected = SelectedLowRepairs(case.work)
        source = case.work.load()['expected_fingerprint']
        review = selected.prepare(source, [0], {'allowed_paths': ['feature.txt']})
        extension = selected.prepare_capacity(review['repair_hash'], source)
        case.work.approve_extension(extension['extension_hash'], 'Fixture reviewer')
        previous = case.executor.on_role
        def extra_change(request):
            previous(request)
            if request.role == 'engineer':
                (case.target / 'README.md').write_text('Unreviewed source change')
        case.executor.on_role = extra_change
        state = selected.request(review['repair_hash'], source, 'Fixture operator')
        self.assertEqual(state['blocked_kind'], 'handoff')
        self.assertIn('outside its reviewed file boundary', state['reason'])
        self.assertEqual(case.executor.calls, ['product_lead', 'engineer', 'qa', 'engineer'])
        self.assertEqual((case.target / 'README.md').read_text(), 'Unreviewed source change')


if __name__ == '__main__':
    unittest.main()
