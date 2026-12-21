#!/usr/bin/env python3
"""Owner regressions for exact cache review lifecycle; all Cargo work is synthetic."""
from __future__ import annotations

import copy
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import test_check_prerequisites_independent as fixtures
from delivery.work import WorkError


class PrerequisiteLifecycleTests(unittest.TestCase):
    def build(self, **kw):
        case = fixtures.CheckPrerequisitesIndependent()
        self.addCleanup(case.doCleanups)
        return case.build(**kw)

    def test_failed_fetch_requires_fresh_review_and_new_review_can_restore(self):
        case = self.build(); service = case.service; candidate = service.view()['candidate']
        first = service.review(candidate)
        before = fixtures.CheckPrerequisitesIndependent.snapshot(case)
        with mock.patch.object(service, '_run_fetch', side_effect=WorkError('Synthetic fixed fetch failure')):
            with self.assertRaises(WorkError): service.restore(candidate, first['review_hash'], 'Fixture operator')
        self.assertEqual(service.view()['status'], 'restore_failed')
        self.assertFalse(service.view()['can_restore']); self.assertTrue(service.view()['can_prepare'])
        second = service.review(candidate)
        self.assertNotEqual(first['review_hash'], second['review_hash'])
        self.assertTrue(service.view()['can_restore'])
        with mock.patch.object(service, '_run_fetch', return_value={'returncode':0,'guest_started':True}):
            restored = service.restore(candidate, second['review_hash'], 'Fixture operator')
        self.assertEqual(restored['status'], 'restored'); self.assertFalse(restored['can_prepare'])
        self.assertEqual(before, fixtures.CheckPrerequisitesIndependent.snapshot(case))
        self.assertTrue(list(service.directory.glob('journal-*.json')))

    def test_staged_copy_is_outside_original_source_and_git_and_is_removed(self):
        case = self.build(); service = case.service; candidate = service.view()['candidate']; review = service.review(candidate)
        observed = {}
        def capture(spec, output):
            snapshot = Path(spec['target']); observed['snapshot'] = snapshot
            self.assertFalse(snapshot.is_relative_to(case.target)); self.assertFalse(snapshot.is_relative_to(case.work.root.parent))
            self.assertEqual((snapshot/'Cargo.lock').read_bytes(), (case.target/'Cargo.lock').read_bytes())
            self.assertEqual((snapshot/'Cargo.toml').read_bytes(), (case.target/'Cargo.toml').read_bytes())
            self.assertNotEqual(Path(spec['output']), output)
            return {'returncode':0,'guest_started':True}
        with mock.patch.object(service, '_run_fetch', side_effect=capture): service.restore(candidate, review['review_hash'], 'Fixture operator')
        self.assertFalse(observed['snapshot'].exists())

    def test_new_source_failure_after_cache_retry_needs_explicit_repair_capacity(self):
        case = self.build(legacy=True); state = case.work.load(); candidate = state['expected_fingerprint']
        original_checks = case.work._checks
        def source_failure(state):
            with mock.patch('delivery.check_prerequisites.offline_cargo_failure', return_value=None):
                original_checks(state)
            return False
        with mock.patch.object(case.work,'_checks',side_effect=source_failure), mock.patch('delivery.check_prerequisites.offline_cargo_failure', side_effect=[{'package':'ab_glyph','version':'0.2.32','failures':[{'package':'ab_glyph','version':'0.2.32','argv':case.work.load()['definition']['checks'][1]}]}, None]):
            result = case.service.retry(candidate, 'Fixture operator')
        state = case.work.load()
        self.assertFalse(result['passed']); self.assertEqual(state['blocked_kind'], 'limit')
        self.assertEqual(state['limit_pending']['action'], 'fix'); self.assertEqual(len(state['attempts']),3);self.assertEqual(state['fix_rounds'],1)


if __name__ == '__main__': unittest.main()
