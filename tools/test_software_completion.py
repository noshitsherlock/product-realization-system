#!/usr/bin/env python3
"""Synthetic event-session contracts; no physical venue or browser claim."""
from pathlib import Path
import copy
import json
import sys
import unittest
from unittest import mock
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from delivery.checks_history import ChecksHistory
from delivery.work import WorkError
import test_software_completion_independent as fixtures


class OwnedSession:
    def __init__(self, candidate):
        self.record = {'status': 'ready', 'candidate': candidate, 'preview_id': 'synthetic-current-session',
                       'participant_url': 'http://192.168.10.2:45678/', 'network_enabled': True}
        self.order = []
    def status(self, project, run):
        return copy.deepcopy(self.record)
    def active(self, project):
        return self.record['status'] == 'ready'
    def capture_identity(self, project, run, candidate, preview_id):
        if candidate != self.record['candidate'] or preview_id != self.record['preview_id'] or self.record['status'] != 'ready':
            raise WorkError('Synthetic owned session changed')
        return {'record': copy.deepcopy(self.record), 'runtime': {'synthetic': 'owned-runtime'}, 'ownership_hash': 'synthetic-only'}
    def stop(self, project, run, candidate):
        self.order.append('stop')
        self.record['status'] = 'stopped'
        return copy.deepcopy(self.record)


class SoftwareCompletionEventTests(unittest.TestCase):
    def build(self):
        fixture = fixtures.IndependentSoftwareCompletionTests()
        self.addCleanup(fixture.doCleanups)
        case, host, events, receipt, completion = fixture.build()
        candidate = fixture.amend(case, completion)
        manager = OwnedSession(candidate)
        owner = ChecksHistory(case.work, manager, 'fixture-project')
        for name, value in [('current_review_runtime', {'synthetic': 'current-runtime'}), ('capture_helpers', {'synthetic': 'helper-hash'})]:
            patch = mock.patch('delivery.guided_verification.' + name, return_value=value)
            patch.start(); self.addCleanup(patch.stop)
        draft = {'actor': 'QA', 'environment_url': manager.record['participant_url'], 'display_confirmed': True,
                 'display_observation': 'Synthetic fixture observer reports readable QR, join link and counts on the intended display.',
                 'display_reference': 'synthetic-display-reference',
                 'details': {'display_name': 'Synthetic intended event projector', 'viewing_distance': 'Synthetic three metres',
                             'palette_reference': 'Synthetic visual reference', 'readable_qr': True, 'readable_link': True, 'readable_counts': True}}
        return case, completion, owner, manager, candidate, draft

    def test_event_capture_precedes_owned_cleanup_and_history_is_current_context_only(self):
        case, completion, owner, manager, candidate, draft = self.build()
        state = case.work.load()
        state.update(status='accepted', acceptance={'candidate': candidate, 'actor': 'Synthetic original acceptance', 'at': 'fixture'})
        case.work.save(state, 'fixture.accepted', {})
        acceptance = copy.deepcopy(state['acceptance'])
        calls = list(case.executor.calls)
        review = owner.review(candidate, 'event-projector', 'QA')
        owner.reserve(review['review_hash'], candidate, 'event-projector', 'QA', draft)
        def capture(record, secret):
            manager.order.append('capture')
            return {'configured_url': draft['environment_url'], 'decoded_qr_url': draft['environment_url']}, b'synthetic QR bytes'
        with mock.patch('delivery.preview_capture.capture_preview', side_effect=capture):
            result = owner.perform(review['review_hash'])
        self.assertEqual(result['status'], 'passed', result.get('error'))
        self.assertEqual(manager.order[:2], ['capture', 'stop'])
        self.assertEqual(case.work.load()['acceptance'], acceptance)
        self.assertEqual(case.executor.calls, calls)
        self.assertEqual(completion.view()['software_status'], 'complete')
        self.assertEqual(completion.view()['event_status'], 'passed')
        with mock.patch('delivery.guided_verification.current_review_runtime', return_value={'synthetic': 'changed-runtime'}):
            self.assertEqual(completion.view()['event_status'], 'pending')
        capture_file = owner.directory / next(item['path'] for item in result['evidence'] if item['path'].endswith('capture.json'))
        capture_file.write_text('{}')
        self.assertFalse(owner.view()['supported'])
        self.assertIn('changed', owner.view()['reason'])

    def test_reviewed_event_session_and_actor_cannot_be_substituted(self):
        case, completion, owner, manager, candidate, draft = self.build()
        review = owner.review(candidate, 'event-projector', 'QA')
        before = case.work.state_path.read_bytes()
        with self.assertRaises(WorkError):
            owner.reserve(review['review_hash'], candidate, 'event-projector', 'Other actor', draft)
        wrong = dict(draft, environment_url='http://192.168.10.3:45678/')
        with self.assertRaises(WorkError):
            owner.reserve(review['review_hash'], candidate, 'event-projector', 'QA', wrong)
        manager.record['preview_id'] = 'synthetic-restarted-session'
        with self.assertRaises(WorkError):
            owner.reserve(review['review_hash'], candidate, 'event-projector', 'QA', draft)
        self.assertEqual(case.work.state_path.read_bytes(), before)

    def test_unfinished_retest_is_visible_and_never_replayed_by_reading(self):
        case, completion, owner, manager, candidate, draft = self.build()
        review = owner.review(candidate, 'event-projector', 'QA')
        owner.reserve(review['review_hash'], candidate, 'event-projector', 'QA', draft)
        before = case.work.state_path.read_bytes()
        calls = list(case.executor.calls)
        for _ in range(2):
            snapshot = owner.view()
            self.assertTrue(snapshot['supported'], snapshot.get('reason'))
            self.assertEqual(snapshot['incomplete_operations'][0]['status'], 'incomplete')
            self.assertFalse(any(c['can_retest'] for c in snapshot['checks']))
            self.assertEqual(completion.view()['event_status'], 'incomplete')
        self.assertEqual(manager.order, [])
        self.assertEqual(case.work.state_path.read_bytes(), before)
        self.assertEqual(case.executor.calls, calls)

    def test_failed_capture_is_retained_and_owned_runtime_stops_without_event_pass(self):
        case, completion, owner, manager, candidate, draft = self.build()
        review = owner.review(candidate, 'event-projector', 'QA')
        owner.reserve(review['review_hash'], candidate, 'event-projector', 'QA', draft)
        with mock.patch('delivery.preview_capture.capture_preview', side_effect=WorkError('Synthetic refused capture')):
            result = owner.perform(review['review_hash'])
        self.assertEqual(result['status'], 'failed')
        self.assertIn('refused capture', result['error'])
        self.assertEqual(manager.record['status'], 'stopped')
        self.assertEqual(completion.view()['event_status'], 'failed')
        with self.assertRaises(WorkError):
            owner.perform(review['review_hash'])
        with self.assertRaises(WorkError):
            owner.reserve(review['review_hash'], candidate, 'event-projector', 'QA', draft)


if __name__ == '__main__':
    unittest.main()
