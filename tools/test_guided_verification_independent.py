#!/usr/bin/env python3
"""Independent guided-test contracts. All people/reports are synthetic fixtures."""
from __future__ import annotations

import base64
import copy
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import socket
import subprocess
from pathlib import Path
import sys
import threading
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from delivery.qr_observation import decode_png
from delivery.guided_verification import GuidedVerification, current_review_runtime
from delivery.preview_capture import verify_owner
from delivery.work import WorkError, source_fingerprint
from delivery.selected_low_repairs import SelectedLowRepairs
from delivery.qa_corrections import QACorrections
from delivery.project_checks import ProjectChecks, assert_passing_checks
from delivery.project_preview import PreviewManager
import test_review_preview_independent as preview_fixture
import test_selected_low_repairs as selected_fixture

URL = 'http://192.168.53.20:12345/'
# Fixed fixture generated offline; CI never imports or reads the real product.
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAQgAAAEICAAAAACGnTUjAAADaklEQVR4nO3QUW7cMAwFwNz/0i0QvF3AqWVSsrfxJvP+bFEiOR9/5DMf3z3AXQIiAZGASEAkIBIQCYgERAIiAZGASEAkIBIQCYgERAIiAZGASEAkIBIQCYgERAIiAZGASEAkIBIQSQnxsZjRO6vvXz0PCBAgdvuCAAFity+IsxBVXbd+ddFXzfOsu+qhbj2IL+cgQGzPQYDYnoP4KRCzg96tHgQIECBAgADxPhDde1U9CBAgQIAAAeL3QkwPBmK/z6vmedZ1B7qqMYjZwUDs93nVPM+67kBXNQYxOxiI/T6vmudZ1x2oqqvqV99ZXWy2HsSj7qqHqnoQJ98BAWJbDwLEtv52ELMZDXLV9+o8IEBs74MAsb0PAsT2PoizEGfTher+f9mcL28AIg1ApAGINACRBiDSAEQa/BSI2UWurh/dq+YFAQIECBAgQHw/xNXpAs3er+rLuv4K1wTEoyGINASRhiDSEEQagkjDd4UYPdT9f3bw6r3Z82Hf2cFm/4MYDDbbD0TzPRAgQOy+B+JuELMNq3e6fbr32nN0B+0O2G08eqfbBwQIECCO+oAAcXOI7kKj+7OLVv+X5wEBAgQIECBAXA5RDV7Vj76797r9q3tl36qgO0g1AIjZgUAc14Fo9gfRvFf2rQq6g1QDgJgd6K4QZxeeBRjdX/0PAgSI3f8gQIDY/Q/iaohqoe7/0YDVQt0Fq+9yv3YhiLmFZxcBAQIEiKNFQLwbRPfB7qAV3Nl0F/+nf3fBbh0IEMeLjM6790GAAAHi6P5tIM5mFbJ7/yogEI93+iutBcSXQbt1IEBs60CA2NbdFqLbqFqku+hqfTU3iME5CBAgds9BgACxe74MUdVVg3YXriBG/SqQcu7ZxWbrQRSDghj8BwECxO5/EO8KUQ06+10tdBaqGxCPPmUBiONFQIA4HqyqH32P3q36gQDx5hDVe9W71cKz/YdzlQUgjhuBAHE8cHcQEMU5iOJdED8NYnahVYguFAgQIECAAAHi+yBm66tBqz6rENNzlwUgFh8EsV8Pohi02wdE8z6I4hzE6txlwWJGA60uVPXpvgcCBAgQIECA+H8QvyUgEhAJiAREAiIBkYBIQCQgEhAJiAREAiIBkYBIQCQgEhAJiAREAiIBkYBIQCQgEhAJiAREAiIBkYBI/gJUrg5F+ohk1wAAAABJRU5ErkJggg==')


class GuidedIndependentTests(unittest.TestCase):
    def build(self, *, dashboard=False):
        suite = preview_fixture.ReviewAuthorityIndependentTests()
        case, host, event, receipt, preview, manager, addresses, record = suite.build(dashboard=dashboard)
        self.addCleanup(suite.doCleanups)
        classifier = mock.patch('delivery.guided_verification.review_interface', return_value='jul-quiz-v1')
        classifier.start(); self.addCleanup(classifier.stop)
        record.update(lan={'address': '192.168.53.20', 'port': 12345}, network_enabled=True,
                      review_interface='jul-quiz-v1', participant_url=URL)
        manager.capture_identity.side_effect = lambda *args: copy.deepcopy({
            'record': record, 'runtime': current_review_runtime(case.work),
            'ownership_hash': hashlib.sha256(b'SYNTHETIC_OWNED_NONCE').hexdigest()})
        manager.availability.return_value = {'supported': True, 'status': 'not_started'}
        owner = GuidedVerification(case.work, manager, 'project-1')
        facts = {key: URL for key in ('configured_url', 'host_link_text', 'host_link_href', 'decoded_qr_url', 'participant_url')}
        facts.update(participant_language='sv', participant_name_label='Ditt namn', participant_native_name_input=True,
                     attribution='Synthetic machine fixture; no real phone/projector observation.',
                     private_cookie='PRIVATE_COOKIE_SENTINEL', smoke_token='PRIVATE_NONCE_SENTINEL')
        capture = mock.patch('delivery.preview_capture.capture_preview', return_value=(facts, PNG))
        helper = capture.start(); self.addCleanup(capture.stop)
        def stop(*args):
            # Capture must be durable before teardown; no user reports yet.
            self.assertTrue(list(owner.directory.glob('capture-*.json')))
            record['status'] = 'stopped'
            manager.active.return_value = False
            return copy.deepcopy(record)
        manager.stop.side_effect = stop
        return case, host, event, receipt, owner, manager, record, helper

    @staticmethod
    def notes(**changes):
        value = {'actor': 'Synthetic independent observer', 'environment_url': URL,
                 'phone_observation': 'Synthetic fixture report only: no actual phone was used during this automated contract.',
                 'phone_reference': '', 'display_observation': 'Synthetic fixture report only: no actual projector was used during this automated contract.',
                 'display_reference': '', 'phone_confirmed': True, 'display_confirmed': True,
                 'details': {'phone_opened_url': True, 'phone_swedish_entry': True,
                             'display_name': 'Synthetic display fixture', 'viewing_distance': 'Synthetic distance, not measured',
                             'palette_reference': 'Synthetic palette fixture', 'readable_qr': True,
                             'readable_link': True, 'readable_counts': True}}
        value.update(changes)
        return value

    @staticmethod
    def identity(case, host, receipt):
        return (case.work.state_path.read_bytes(), source_fingerprint(case.target), list(case.executor.calls),
                (host._attempt(receipt['attempt_id']) / 'receipt.json').read_bytes())

    def test_durable_notes_save_under_preview_target_lock_without_becoming_evidence(self):
        case, host, event, receipt, owner, manager, record, helper = self.build()
        before = self.identity(case, host, receipt)
        with case.work.locked():
            saved = owner.save_draft(record['candidate'], self.notes(phone_confirmed=False))
        self.assertEqual(owner.draft(record['candidate'])['draft_hash'], saved['draft_hash'])
        self.assertIn('no evidence authority', saved['attribution'])
        for _ in range(3): owner.view()
        helper.assert_not_called(); manager.stop.assert_not_called()
        self.assertEqual(self.identity(case, host, receipt), before)
        self.assertTrue(event.gate(case.work.load()))
        self.assertEqual(list(event.directory.glob('observation-*.json')), [])

    def test_finish_captures_exact_url_before_stop_and_stores_only_attributed_user_reports(self):
        case, host, event, receipt, owner, manager, record, helper = self.build()
        self.assertEqual(decode_png(PNG), URL)
        before = self.identity(case, host, receipt)
        saved = owner.save_draft(record['candidate'], self.notes())
        view = owner.finish(record['candidate'], saved['draft_hash'])
        self.assertEqual(view['finish']['status'], 'completed', view)
        self.assertEqual(helper.call_count, 1)
        manager.stop.assert_called_once()
        reports = list(event.directory.glob('observation-guided-*.json'))
        self.assertEqual(len(reports), 2)
        self.assertTrue(all(json.loads(path.read_text())['binding']['attribution'] == 'user_reported' for path in reports))
        durable = '\n'.join(path.read_text() for path in owner.directory.glob('*.json'))
        self.assertNotIn('PRIVATE_COOKIE_SENTINEL', durable)
        self.assertNotIn('PRIVATE_NONCE_SENTINEL', durable)
        self.assertEqual(list(owner.directory.glob('*.png')), [])
        self.assertIn(URL, durable)
        self.assertEqual(self.identity(case, host, receipt), before)
        self.assertFalse(case.work.load().get('acceptance'))
        history = {path: path.read_bytes() for path in reports}
        owner.finish(record['candidate'], saved['draft_hash'])
        self.assertEqual(helper.call_count, 1)
        manager.stop.assert_called_once()
        self.assertEqual({path: path.read_bytes() for path in reports}, history)
        self.assertEqual(self.identity(case, host, receipt), before)

    def test_missing_confirmations_wrong_url_or_stale_draft_cannot_capture_or_stop(self):
        case, host, event, receipt, owner, manager, record, helper = self.build()
        before = self.identity(case, host, receipt)
        for notes in [self.notes(phone_confirmed=False, display_confirmed=False),
                      self.notes(actor=''), self.notes(phone_observation='I clicked yes'),
                      self.notes(environment_url='https://julquiz.example/mingel?lang=sv&from=qr#start'),
                      self.notes(details={})]:
            saved = owner.save_draft(record['candidate'], notes)
            with self.assertRaises(WorkError): owner.finish(record['candidate'], saved['draft_hash'])
        saved = owner.save_draft(record['candidate'], self.notes())
        with self.assertRaises(WorkError): owner.finish(record['candidate'], '0' * 64)
        helper.assert_not_called(); manager.stop.assert_not_called()
        self.assertEqual(list(event.directory.glob('observation-*.json')), [])
        self.assertEqual(self.identity(case, host, receipt), before)

    def test_phone_now_and_display_later_keep_original_phone_proof_and_qa_pending(self):
        case, host, event, receipt, owner, manager, record, helper = self.build()
        phone_notes = self.notes(display_confirmed=False, display_observation='')
        phone_notes['details'].update(display_name='', viewing_distance='', palette_reference='',
                                      readable_qr=False, readable_link=False, readable_counts=False)
        saved = owner.save_draft(record['candidate'], phone_notes)
        first = owner.finish(record['candidate'], saved['draft_hash'])
        self.assertEqual(first['finish']['status'], 'completed')
        self.assertFalse(first['can_send_qa'])
        reports = list(event.directory.glob('observation-guided-*.json'))
        self.assertEqual(len(reports), 1)
        phone = reports[0]
        self.assertEqual(json.loads(phone.read_text())['binding']['check_id'], 'event-phone')
        phone_bytes = phone.read_bytes()
        self.assertFalse(event.view()['ready'])
        calls = list(case.executor.calls)
        # A later independently owned temporary preview uses the same candidate
        # and technical receipt. Old draft confirmations cannot transfer.
        record.update(preview_id='synthetic-later-office-preview', status='ready')
        manager.active.return_value = True
        changed = owner.view()
        self.assertFalse(changed['draft']['phone_confirmed'])
        self.assertFalse(changed['draft']['display_confirmed'])
        self.assertFalse(changed['can_finish'])
        self.assertEqual(phone.read_bytes(), phone_bytes)
        owner.save_draft(record['candidate'], self.notes(phone_confirmed=False, display_confirmed=False))
        display_notes = self.notes(phone_confirmed=False, display_confirmed=True, phone_observation='')
        display_notes['details'].update(phone_opened_url=False, phone_swedish_entry=False)
        later = owner.save_draft(record['candidate'], display_notes)
        final = owner.finish(record['candidate'], later['draft_hash'])
        self.assertEqual(final['finish']['status'], 'completed')
        self.assertTrue(final['can_send_qa'])
        self.assertEqual(phone.read_bytes(), phone_bytes)
        self.assertEqual(len(list(event.directory.glob('observation-guided-*.json'))), 2)
        self.assertEqual(helper.call_count, 2)
        self.assertEqual(case.executor.calls, calls)
        self.assertFalse(case.work.load().get('acceptance'))

    def test_source_drift_keeps_old_notes_without_transferring_confirmations_or_evidence(self):
        case, host, event, receipt, owner, manager, record, helper = self.build()
        saved = owner.save_draft(record['candidate'], self.notes())
        old = owner.draft(record['candidate'])
        (case.target / 'feature.txt').write_text('Synthetic source drift while notes remain saved')
        view = owner.view()
        self.assertFalse(view['can_finish'])
        self.assertFalse(view['draft']['phone_confirmed'])
        self.assertFalse(view['draft']['display_confirmed'])
        self.assertEqual(owner.draft(record['candidate']), old)
        with self.assertRaises(WorkError): owner.finish(record['candidate'], saved['draft_hash'])
        helper.assert_not_called(); manager.stop.assert_not_called()
        self.assertEqual(list(event.directory.glob('observation-*.json')), [])

    def test_failed_stop_keeps_notes_and_capture_but_creates_no_human_evidence(self):
        case, host, event, receipt, owner, manager, record, helper = self.build()
        saved = owner.save_draft(record['candidate'], self.notes())
        manager.stop.side_effect = WorkError('Synthetic owned cleanup failure')
        before = self.identity(case, host, receipt)
        with self.assertRaises(WorkError): owner.finish(record['candidate'], saved['draft_hash'])
        self.assertEqual(owner.draft(record['candidate'])['draft_hash'], saved['draft_hash'])
        self.assertEqual(owner.view()['finish']['status'], 'failed')
        self.assertTrue(owner.view()['resume_finish'])
        self.assertEqual(owner.view()['stage'], 'record')
        self.assertTrue(list(owner.directory.glob('capture-*.json')))
        self.assertEqual(list(event.directory.glob('observation-*.json')), [])
        calls = helper.call_count
        for _ in range(3): owner.view()
        self.assertEqual(helper.call_count, calls)
        self.assertEqual(manager.stop.call_count, 1)
        self.assertEqual(self.identity(case, host, receipt), before)

    def test_partial_save_retries_explicitly_without_duplicating_first_report_or_recapturing(self):
        case, host, event, receipt, owner, manager, record, helper = self.build()
        saved = owner.save_draft(record['candidate'], self.notes())
        original = owner.events.record
        def record_one(*args, **kwargs):
            if args[2] == 'projector-brand': raise WorkError('Synthetic interrupted second save')
            return original(*args, **kwargs)
        with mock.patch.object(owner.events, 'record', side_effect=record_one):
            with self.assertRaises(WorkError): owner.finish(record['candidate'], saved['draft_hash'])
        first = next(event.directory.glob('observation-guided-*.json'))
        contents = first.read_bytes()
        self.assertFalse(event.view()['ready'])
        detached = GuidedVerification(case.work, None, 'project-1')
        view = detached.finish(record['candidate'], saved['draft_hash'])
        self.assertEqual(view['finish']['status'], 'completed', view)
        self.assertEqual(first.read_bytes(), contents)
        self.assertEqual(len(list(event.directory.glob('observation-guided-*.json'))), 2)
        self.assertEqual(helper.call_count, 1)
        manager.stop.assert_called_once()

    def test_bad_image_or_different_configured_url_cannot_stop_or_record(self):
        for kind in ['invalid-image', 'generic-fixture-image', 'different-link']:
            with self.subTest(kind=kind):
                case, host, event, receipt, owner, manager, record, helper = self.build()
                saved = owner.save_draft(record['candidate'], self.notes())
                facts, png = helper.return_value
                if kind == 'invalid-image': png = b'not an observed QR PNG'
                elif kind == 'generic-fixture-image': png = (ROOT / 'tools/fixtures/jul-quiz-join-v3.png').read_bytes()
                else:
                    facts = dict(facts, host_link_href='https://unrelated.example.org/')
                helper.return_value = (facts, png)
                with self.assertRaises((WorkError, ValueError)):
                    owner.finish(record['candidate'], saved['draft_hash'])
                manager.stop.assert_not_called()
                self.assertEqual(list(event.directory.glob('observation-*.json')), [])
                self.assertEqual(owner.draft(record['candidate'])['draft_hash'], saved['draft_hash'])

    def test_changed_frozen_check_output_refuses_before_capture_or_stop(self):
        case, host, event, receipt, owner, manager, record, helper = self.build()
        saved = owner.save_draft(record['candidate'], self.notes())
        check = case.work.load()['check_results'][0]
        (case.work.directory / check['directory'] / 'stdout.txt').write_text('Synthetic altered frozen check log')
        with self.assertRaises(WorkError):
            owner.finish(record['candidate'], saved['draft_hash'])
        helper.assert_not_called(); manager.stop.assert_not_called()
        self.assertEqual(list(event.directory.glob('observation-*.json')), [])

    def test_protected_http_requires_exact_review_and_refuses_duplicate_finish_jobs(self):
        case, host, event, receipt, owner, manager, record, helper = self.build(dashboard=True)
        case.server.dashboard.previews = manager
        route = '/api/projects/project-1/runs/feature-1/actions'
        body = dict(action='save-test-draft', candidate=record['candidate'], draft=self.notes())
        before = self.identity(case, host, receipt)
        self.assertEqual(case.request(route, body, token=False)[0], 401)
        self.assertEqual(case.request(route, body, origin=False)[0], 403)
        self.assertEqual(case.action(**dict(body, argv=['unsafe']))[0], 409)
        self.assertEqual(case.action(**dict(body, draft=dict(self.notes(), screenshot='browser-supplied-proof')))[0], 409)
        self.assertEqual(case.action(**body)[0], 202)
        self.assertEqual(case.wait_job()['status'], 'completed')
        saved = owner.draft(record['candidate'])
        helper.assert_not_called(); manager.stop.assert_not_called()
        self.assertEqual(self.identity(case, host, receipt), before)
        entered, release = threading.Event(), threading.Event()
        result = helper.return_value
        def held_capture(*args):
            entered.set()
            if not release.wait(5): raise WorkError('Independent fixture timeout')
            return result
        helper.side_effect = held_capture
        finish = dict(action='finish-testing', candidate=record['candidate'], draft_hash=saved['draft_hash'])
        try:
            self.assertEqual(case.action(**finish)[0], 202)
            self.assertTrue(entered.wait(3))
            self.assertEqual(case.action(**finish)[0], 409)
            self.assertEqual(case.action(**body)[0], 409)
        finally:
            release.set()
        self.assertEqual(case.wait_job()['status'], 'completed')
        self.assertEqual(case.detail()['guided_verification']['finish']['status'], 'completed')
        self.assertEqual(helper.call_count, 1)
        manager.stop.assert_called_once()
        self.assertEqual(self.identity(case, host, receipt), before)
        self.assertFalse(case.work.load().get('acceptance'))

    def test_preview_replacement_during_capture_refuses_before_owned_stop(self):
        case, host, event, receipt, owner, manager, record, helper = self.build()
        saved = owner.save_draft(record['candidate'], self.notes())
        result = helper.return_value
        def replaced(*args):
            record['preview_id'] = 'synthetic-replacement-during-capture'
            return result
        helper.side_effect = replaced
        with self.assertRaises(WorkError): owner.finish(record['candidate'], saved['draft_hash'])
        manager.stop.assert_not_called()
        self.assertEqual(list(event.directory.glob('observation-*.json')), [])

    def test_interrupted_dashboard_reads_never_replay_capture_or_stop_or_save(self):
        case, host, event, receipt, owner, manager, record, helper = self.build()
        saved = owner.save_draft(record['candidate'], self.notes())
        manager.stop.side_effect = WorkError('Synthetic interrupted owned teardown')
        with self.assertRaises(WorkError): owner.finish(record['candidate'], saved['draft_hash'])
        history = {path: path.read_bytes() for path in owner.directory.glob('*.json')}
        detached = GuidedVerification(case.work, None, 'project-1')
        for _ in range(3):
            view = detached.view()
            self.assertFalse(view['can_finish'])
            self.assertFalse(view['can_send_qa'])
        self.assertEqual({path: path.read_bytes() for path in owner.directory.glob('*.json')}, history)
        helper.assert_called_once(); manager.stop.assert_called_once()
        self.assertEqual(list(event.directory.glob('observation-*.json')), [])

    def test_failed_before_capture_then_stopped_session_returns_to_try_without_losing_notes(self):
        case, host, event, receipt, owner, manager, record, helper = self.build()
        saved = owner.save_draft(record['candidate'], self.notes())
        old_notes = owner.draft(record['candidate'])
        helper.side_effect = WorkError('Synthetic capture failed before any durable preview proof')
        with self.assertRaises(WorkError): owner.finish(record['candidate'], saved['draft_hash'])
        current = owner.view()
        self.assertEqual(current['stage'], 'record')
        journal = owner._journal(owner._finish_id(record['candidate'], saved['draft_hash'], receipt['receipt_hash']))
        self.assertIsNone(json.loads(journal.read_text())['capture_hash'])
        history = {path: path.read_bytes() for path in owner.directory.glob('*.json')}
        calls, source = list(case.executor.calls), source_fingerprint(case.target)
        record['status'] = 'stopped'; manager.active.return_value = False
        for _ in range(3):
            view = owner.view()
            self.assertFalse(view['draft_context_current'])
            self.assertFalse(view['resume_finish'])
            self.assertEqual(view['stage'], 'try')
            self.assertFalse(view['can_finish']); self.assertFalse(view['can_send_qa'])
            self.assertNotIn('Synthetic capture failed', view['reason'])
        self.assertEqual(owner.draft(record['candidate']), old_notes)
        self.assertEqual({path: path.read_bytes() for path in owner.directory.glob('*.json')}, history)
        self.assertEqual(case.executor.calls, calls)
        self.assertEqual(source_fingerprint(case.target), source)
        helper.assert_called_once(); manager.stop.assert_not_called()
        self.assertEqual(list(event.directory.glob('observation-*.json')), [])

    def test_changed_technical_receipt_after_owned_stop_cannot_record_human_evidence(self):
        case, host, event, receipt, owner, manager, record, helper = self.build()
        saved = owner.save_draft(record['candidate'], self.notes())
        stop = manager.stop.side_effect
        def changed_receipt(*args):
            result = stop(*args)
            (host._attempt(receipt['attempt_id']) / 'receipt.json').write_text('{}')
            return result
        manager.stop.side_effect = changed_receipt
        with self.assertRaises((WorkError, KeyError, ValueError)):
            owner.finish(record['candidate'], saved['draft_hash'])
        self.assertEqual(record['status'], 'stopped')
        self.assertEqual(owner.draft(record['candidate'])['draft_hash'], saved['draft_hash'])
        self.assertEqual(list(event.directory.glob('observation-*.json')), [])

    def test_durable_machine_capture_tampering_invalidates_context(self):
        case, host, event, receipt, owner, manager, record, helper = self.build()
        saved = owner.save_draft(record['candidate'], self.notes())
        owner.finish(record['candidate'], saved['draft_hash'])
        path = next(owner.directory.glob('capture-*.json'))
        value = json.loads(path.read_text())
        identity = value['hash']
        value['capture']['facts']['configured_url'] = 'https://forged.example.org/'
        path.write_text(json.dumps(value))
        with self.assertRaises(WorkError):
            owner.capture_context(case.work, identity, record['candidate'], receipt['receipt_hash'], URL)
        self.assertFalse(event.view()['ready'])
        self.assertFalse(owner.view()['can_send_qa'])
        self.assertEqual(helper.call_count, 1)

    def test_existing_reports_without_actual_preview_machine_proof_cannot_resume_qa(self):
        case, host, event, receipt, owner, manager, record, helper = self.build()
        notes = self.notes()
        for check, prefix in [('event-phone', 'phone'), ('projector-brand', 'display')]:
            event.record(record['candidate'], receipt['receipt_hash'], check, notes['actor'], URL,
                         notes[prefix + '_observation'], '', True)
        self.assertTrue(event.view()['ready'])
        self.assertTrue(event.gate(case.work.load()))
        calls = list(case.executor.calls)
        technical = (host._attempt(receipt['attempt_id']) / 'receipt.json').read_bytes()
        previous = case.work.load().get('host_verification_receipt')
        state_bytes = case.work.state_path.read_bytes()
        with self.assertRaises(WorkError):
            case.work.resume(verification_receipt=receipt['receipt_hash'])
        result = case.work.load()
        self.assertEqual(result['status'], 'blocked')
        self.assertEqual(case.work.state_path.read_bytes(), state_bytes)
        self.assertEqual(case.executor.calls, calls)
        self.assertEqual(result.get('host_verification_receipt'), previous)
        self.assertEqual((host._attempt(receipt['attempt_id']) / 'receipt.json').read_bytes(), technical)
        self.assertFalse(result.get('acceptance'))
        helper.assert_not_called(); manager.stop.assert_not_called()

    def test_tampered_cleanup_receipt_cannot_resume_partial_save_from_detached_dashboard(self):
        case, host, event, receipt, owner, manager, record, helper = self.build()
        saved = owner.save_draft(record['candidate'], self.notes())
        original = owner.events.record
        def partial(*args, **kwargs):
            if args[2] == 'projector-brand': raise WorkError('Synthetic interrupted second save')
            return original(*args, **kwargs)
        with mock.patch.object(owner.events, 'record', side_effect=partial):
            with self.assertRaises(WorkError): owner.finish(record['candidate'], saved['draft_hash'])
        first = next(event.directory.glob('observation-guided-*.json'))
        proof = first.read_bytes()
        cleanup = next(owner.directory.glob('stopped-*.json'))
        cleanup.write_text('{}')
        detached = GuidedVerification(case.work, None, 'project-1')
        self.assertFalse(detached.view()['can_finish'])
        with self.assertRaises(WorkError): detached.finish(record['candidate'], saved['draft_hash'])
        self.assertEqual(first.read_bytes(), proof)
        self.assertEqual(len(list(event.directory.glob('observation-guided-*.json'))), 1)
        helper.assert_called_once(); manager.stop.assert_called_once()

    def newer_technical_reports(self, attachment):
        case, host, event, receipt, owner, manager, record, helper = self.build()
        state = case.work.load()
        if attachment == 'old': state['host_verification_receipt'] = receipt['receipt_hash']
        else: state.pop('host_verification_receipt', None)
        case.work.save(state, 'fixture.saved_technical_attachment', {'kind': attachment})
        program = (case.target.parent / 'event-helper.py').resolve()
        review = host.register({'schema_version':1, 'id':'jul-quiz-browser-v1',
            'title':'Synthetic newer technical checkpoint', 'description':'No actual phone or projector.',
            'effects':['Write synthetic software evidence only.'],
            'checks':[{'id':'software','title':'Synthetic software check'}],
            'argv':[sys.executable,'{recipe_root}/helper.py','{output}'],
            'files':[{'source':str(program),'path':'helper.py'}], 'timeout_seconds':10},
            'Synthetic current technical registrar')
        host.reserve(review['recipe_hash'], review['candidate'], 'Synthetic current technical reviewer')
        newer = host.perform()
        self.assertEqual(newer['status'], 'passed')
        self.assertNotEqual(newer['receipt_hash'], receipt['receipt_hash'])
        saved = owner.save_draft(record['candidate'], self.notes())
        owner.finish(record['candidate'], saved['draft_hash'])
        return case, host, event, newer, owner, manager, record, helper, receipt

    def test_current_receipt_readiness_uses_readonly_prospective_attachment(self):
        for attachment in ['old', 'absent']:
            with self.subTest(attachment=attachment):
                case, host, event, newer, owner, manager, record, helper, previous = self.newer_technical_reports(attachment)
                before = case.work.state_path.read_bytes()
                calls, source = list(case.executor.calls), source_fingerprint(case.target)
                reports = {path:path.read_bytes() for path in event.directory.glob('observation-*.json')}
                self.assertEqual(len(reports), 2)
                for _ in range(3):
                    view = owner.view()
                    self.assertTrue(view['technical']['ready'], view)
                    self.assertEqual(view['technical']['receipt_hash'], newer['receipt_hash'])
                    self.assertTrue(view['can_send_qa'], view)
                self.assertEqual(case.work.state_path.read_bytes(), before)
                current = case.work.load()
                if attachment == 'old': self.assertEqual(current['host_verification_receipt'], previous['receipt_hash'])
                else: self.assertNotIn('host_verification_receipt', current)
                self.assertEqual({path:path.read_bytes() for path in reports}, reports)
                self.assertEqual(case.executor.calls, calls)
                self.assertEqual(source_fingerprint(case.target), source)
                self.assertFalse(current.get('acceptance'))

    def test_prospective_readiness_still_refuses_changed_current_receipt_or_artifacts(self):
        for kind in ['receipt', 'artifact']:
            with self.subTest(kind=kind):
                case, host, event, newer, owner, manager, record, helper, previous = self.newer_technical_reports('old')
                before = case.work.state_path.read_bytes()
                calls = list(case.executor.calls)
                path = host._attempt(newer['attempt_id']) / ('receipt.json' if kind == 'receipt' else 'software-proof.txt')
                path.write_text('{}' if kind == 'receipt' else 'Synthetic altered current technical artifact')
                view = owner.view()
                self.assertFalse(view['can_send_qa'])
                self.assertEqual(case.work.state_path.read_bytes(), before)
                self.assertEqual(case.executor.calls, calls)

    def test_partial_report_then_changed_draft_and_stopped_app_keeps_restart_first(self):
        case, host, event, receipt, owner, manager, record, helper = self.build()
        phone = self.notes(display_confirmed=False, display_observation='')
        phone['details'].update(display_name='', viewing_distance='', palette_reference='',
                                readable_qr=False, readable_link=False, readable_counts=False)
        saved = owner.save_draft(record['candidate'], phone)
        owner.finish(record['candidate'], saved['draft_hash'])
        report = next(event.directory.glob('observation-guided-*.json'))
        report_bytes = report.read_bytes()
        changed = self.notes(phone_confirmed=False, display_confirmed=False,
                             phone_observation='Synthetic later notes; a new session is needed for the office display.')
        edited = owner.save_draft(record['candidate'], changed)
        self.assertNotEqual(edited['draft_hash'], saved['draft_hash'])
        calls = list(case.executor.calls)
        view = owner.view()
        self.assertEqual(view['stage'], 'try', view)
        self.assertFalse(view['can_send_qa'])
        self.assertIn('phone', view['reason'].lower())
        self.assertTrue('start' in view['reason'].lower() or 'restart' in view['reason'].lower())
        self.assertEqual(report.read_bytes(), report_bytes)
        self.assertEqual(case.executor.calls, calls)
        helper.assert_called_once(); manager.stop.assert_called_once()


class StableCaptureIdentityIndependentTests(unittest.TestCase):
    def build(self):
        suite = GuidedIndependentTests()
        case, host, event, receipt, owner, mocked, record, helper = suite.build()
        self.addCleanup(suite.doCleanups)
        manager = PreviewManager(case.work.directory / 'independent-owned-previews', lambda *args: None)
        self.addCleanup(manager.close)
        self.addCleanup(manager._owned.clear)
        process = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'],
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        def cleanup_process():
            if process.poll() is None: process.terminate()
            process.wait(timeout=3)
        self.addCleanup(cleanup_process)
        record.update(project_id='project-1', run_id=case.work.run_id, source_fingerprint=record['candidate'],
                      starter_id='local-web-v1', kind='python')
        item = {'record': record, 'runtime': current_review_runtime(case.work), 'process': process,
                'ownership_hash': hashlib.sha256(b'SYNTHETIC_OWNED_NONCE').hexdigest()}
        manager._owned['project-1'] = item
        manager._save(record)
        def stop(*args):
            self.assertTrue(list(owner.directory.glob('capture-*.json')))
            cleanup_process()
            record.update(status='stopped', url=None)
            manager._save(record)
            return manager.status('project-1', case.work.run_id)
        manager.stop = mock.Mock(side_effect=stop)
        owner.manager = manager
        # Capture transport is synthetic; the manager projection, bookkeeping,
        # ownership process and finish/evidence protocol are real.
        return case, host, event, receipt, owner, manager, record, helper, item, process

    def test_normal_manager_logs_and_save_timestamps_do_not_replace_capture_identity(self):
        case, host, event, receipt, owner, manager, record, helper, item, process = self.build()
        saved = owner.save_draft(record['candidate'], GuidedIndependentTests.notes())
        calls = list(case.executor.calls)
        source = source_fingerprint(case.target)
        result = helper.return_value
        before = manager.capture_identity('project-1', case.work.run_id, record['candidate'], record['preview_id'])
        def monitored(*args):
            with manager._lock:
                record['logs'] = {'stdout':'Synthetic normal monitor output', 'stderr':'', 'truncated':False}
                with mock.patch('delivery.project_preview.now', return_value='2030-01-01T00:00:00+00:00'):
                    manager._save(record)
            self.assertEqual(manager.capture_identity('project-1', case.work.run_id, record['candidate'], record['preview_id']), before)
            return result
        helper.side_effect = monitored
        view = owner.finish(record['candidate'], saved['draft_hash'])
        self.assertEqual(view['finish']['status'], 'completed')
        self.assertEqual(len(list(event.directory.glob('observation-guided-*.json'))), 2)
        self.assertIsNotNone(process.poll())
        manager.stop.assert_called_once()
        self.assertEqual(case.executor.calls, calls)
        self.assertEqual(source_fingerprint(case.target), source)
        captures = '\n'.join(path.read_text() for path in owner.directory.glob('capture-*.json'))
        self.assertNotIn('worker_identity', captures)
        self.assertNotIn(item['ownership_hash'], captures)

    def test_security_or_owned_process_change_during_capture_still_refuses(self):
        for kind in ['url', 'host_url', 'participant_url', 'lan', 'network', 'nonce', 'runtime',
                     'preview', 'candidate', 'project', 'process-instance']:
            with self.subTest(kind=kind):
                case, host, event, receipt, owner, manager, record, helper, item, process = self.build()
                candidate = record['candidate']
                saved = owner.save_draft(candidate, GuidedIndependentTests.notes())
                result = helper.return_value
                def changed(*args):
                    if kind in {'url', 'host_url', 'participant_url'}: record[kind] += 'changed'
                    elif kind == 'lan': record['lan'] = dict(record['lan'], port=12346)
                    elif kind == 'network': record['network_enabled'] = False
                    elif kind == 'nonce': item['ownership_hash'] = '0' * 64
                    elif kind == 'runtime': item['runtime'] = dict(item['runtime'], starter_id='changed-runtime')
                    elif kind == 'preview': record['preview_id'] = 'changed-owned-preview'
                    elif kind == 'candidate': record['candidate'] = 'f' * 64
                    elif kind == 'project': record['project_id'] = 'unrelated-project'
                    else: item['process'] = mock.Mock(pid=process.pid, poll=mock.Mock(return_value=None))
                    return result
                helper.side_effect = changed
                with self.assertRaises(WorkError): owner.finish(candidate, saved['draft_hash'])
                manager.stop.assert_not_called()
                self.assertEqual(list(event.directory.glob('observation-*.json')), [])
                self.assertEqual(owner.draft(candidate)['draft_hash'], saved['draft_hash'])


class ProjectCheckRecoveryIndependentTests(unittest.TestCase):
    def build(self, *, dashboard=False):
        suite = GuidedIndependentTests()
        built = suite.build(dashboard=dashboard)
        self.addCleanup(suite.doCleanups)
        return built

    def remount(self, case):
        original = type(case.work)._read_owned
        def read_owned(work, relative, maximum):
            data, identity = original(work, relative, maximum)
            if relative.startswith('checks/') and relative.endswith(('/stdout.txt', '/stderr.txt')):
                identity = dict(identity, device=identity['device'] + 2)
            return data, identity
        return mock.patch.object(type(case.work), '_read_owned', read_owned)

    def test_device_only_drift_has_explicit_append_only_recovery_without_role_or_acceptance(self):
        case, host, event, receipt, owner, manager, record, helper = self.build()
        work, before = case.work, copy.deepcopy(case.work.load())
        calls, source = list(case.executor.calls), source_fingerprint(case.target)
        old_files = {work.directory / item['directory'] / (stream + '.txt'):
                     (work.directory / item['directory'] / (stream + '.txt')).read_bytes()
                     for item in before['check_results'] for stream in ['stdout', 'stderr']}
        technical = (host._attempt(receipt['attempt_id']) / 'receipt.json').read_bytes()
        state_bytes = work.state_path.read_bytes()
        recovery = ProjectChecks(work)
        with self.remount(case):
            view = recovery.view()
            self.assertTrue(view['needed']); self.assertTrue(view['can_run'])
            self.assertEqual(view['commands'], before['definition']['checks'])
            self.assertEqual(work.state_path.read_bytes(), state_bytes)
            result = recovery.run(record['candidate'], 'Synthetic remount recovery observer')
            self.assertTrue(result['passed']); self.assertEqual(result['AI_steps'], 0)
            after = work.load()
            assert_passing_checks(work, after, record['candidate'])
            self.assertFalse(recovery.view()['needed'])
            self.assertEqual(after['events'][:len(before['events'])], before['events'])
            self.assertGreater(len(after['events']), len(before['events']))
            self.assertEqual([item['argv'] for item in after['check_results']], before['definition']['checks'])
            self.assertTrue(set(item['directory'] for item in before['check_results']).isdisjoint(
                            item['directory'] for item in after['check_results']))
            self.assertEqual((after['status'], after['phase']), ('blocked', 'qa'))
            self.assertFalse(owner.view()['technical']['ready'])
            self.assertFalse(owner.view()['can_send_qa'])
            with self.assertRaises(WorkError): recovery.run(record['candidate'], 'Synthetic duplicate recovery')
        for key in ['definition', 'approval', 'attempts', 'fix_rounds', 'reports']:
            self.assertEqual(after[key], before[key])
        self.assertEqual({path: path.read_bytes() for path in old_files}, old_files)
        self.assertEqual((host._attempt(receipt['attempt_id']) / 'receipt.json').read_bytes(), technical)
        self.assertEqual(case.executor.calls, calls)
        self.assertEqual(source_fingerprint(case.target), source)
        self.assertFalse(after.get('acceptance'))
        helper.assert_not_called(); manager.stop.assert_not_called()

    def test_actor_source_scope_and_target_lock_refuse_without_running_commands(self):
        for kind in ['actor', 'candidate', 'source', 'scope', 'lock']:
            with self.subTest(kind=kind):
                case, host, event, receipt, owner, manager, record, helper = self.build()
                recovery = ProjectChecks(case.work)
                if kind == 'source': (case.target / 'feature.txt').write_text('Synthetic source drift')
                elif kind == 'scope': (case.work.directory / 'scope.md').write_text('Synthetic altered scope')
                before = case.work.state_path.read_bytes()
                calls = list(case.executor.calls)
                with self.remount(case):
                    with self.assertRaises(WorkError):
                        if kind == 'lock':
                            with case.work.locked(): recovery.run(record['candidate'], 'Synthetic locked recovery')
                        else:
                            recovery.run('f' * 64 if kind == 'candidate' else record['candidate'],
                                         '' if kind == 'actor' else 'Synthetic refused recovery')
                self.assertEqual(case.work.state_path.read_bytes(), before)
                self.assertEqual(case.executor.calls, calls)

    def test_http_recovery_requires_session_origin_exact_fields_and_stopped_preview(self):
        case, host, event, receipt, owner, manager, record, helper = self.build(dashboard=True)
        case.server.dashboard.previews = manager
        route = '/api/projects/project-1/runs/feature-1/actions'
        body = {'action': 'refresh-project-checks', 'candidate': record['candidate'],
                'actor': 'Synthetic HTTP remount reviewer'}
        calls, before = list(case.executor.calls), case.work.state_path.read_bytes()
        with self.remount(case):
            self.assertEqual(case.request(route, body, token=False)[0], 401)
            self.assertEqual(case.request(route, body, origin=False)[0], 403)
            self.assertEqual(case.action(**dict(body, commands=[['unapproved-command']]))[0], 409)
            self.assertEqual(case.action(**body)[0], 409)
            self.assertEqual(case.work.state_path.read_bytes(), before)
            manager.active.return_value = False
            record['status'] = 'stopped'
            self.assertEqual(case.action(**body)[0], 202)
            self.assertEqual(case.wait_job()['status'], 'completed')
        self.assertEqual(case.executor.calls, calls)
        self.assertEqual(case.work.load()['status'], 'blocked')
        self.assertFalse(case.work.load().get('acceptance'))
        helper.assert_not_called(); manager.stop.assert_not_called()

    def test_failed_approved_check_stops_without_engineering_or_qa(self):
        listener = socket.socket()
        self.addCleanup(listener.close)
        listener.bind(('127.0.0.1', 0)); listener.listen(2)
        port = listener.getsockname()[1]
        fixture_class = preview_fixture.recovery_fixture.fixture.CoordinatorTests
        original_setup = fixture_class.setUp
        def setup(case):
            original_setup(case)
            case.checks.append([sys.executable, '-c',
                                f"import socket; socket.create_connection(('127.0.0.1', {port}), timeout=.5).close()"])
        with mock.patch.object(fixture_class, 'setUp', setup):
            case, host, event, receipt, owner, manager, record, helper = self.build()
        before = copy.deepcopy(case.work.load())
        calls, source = list(case.executor.calls), source_fingerprint(case.target)
        self.assertEqual(len(before['check_results']), 2)
        listener.close()
        with self.remount(case):
            result = ProjectChecks(case.work).run(record['candidate'], 'Synthetic failed-check recovery observer')
        after = case.work.load()
        self.assertFalse(result['passed'])
        self.assertEqual((after['status'], after['phase']), ('blocked', 'qa'))
        self.assertTrue(any(item['returncode'] != 0 for item in after['check_results']))
        self.assertEqual(case.executor.calls, calls)
        self.assertEqual(source_fingerprint(case.target), source)
        for key in ['definition', 'approval', 'attempts', 'fix_rounds', 'reports']:
            self.assertEqual(after[key], before[key])
        self.assertFalse(after.get('acceptance'))
        helper.assert_not_called(); manager.stop.assert_not_called()


class SelectedLowGateIndependentTests(unittest.TestCase):
    def build(self):
        suite = selected_fixture.SelectedLowRepairTests()
        case = suite.build()
        self.addCleanup(suite.doCleanups)
        return case

    def test_explicit_selected_low_repair_never_rewrites_qa_or_waives_original_criteria(self):
        case = self.build()
        work, state = case.work, case.work.load()
        source, calls = source_fingerprint(case.target), list(case.executor.calls)
        report, definition, approval = (copy.deepcopy(state[key]) for key in ['reports', 'definition', 'approval'])
        canonical_files = {path: path.read_bytes() for path in (work.directory / 'reports').glob('*qa*')}
        selected = SelectedLowRepairs(work)
        self.assertFalse(QACorrections(work).view()['can_request'])
        review = selected.prepare(source, [0])
        self.assertEqual(review['binding']['findings'], [report['qa']['findings'][0]])
        self.assertEqual(review['binding']['findings'][0]['severity'], 'low')
        proposal = selected.prepare_capacity(review['repair_hash'], source)
        with self.assertRaises(WorkError): selected.request(review['repair_hash'], source, 'Synthetic selected repair actor')
        self.assertEqual(case.executor.calls, calls)
        self.assertEqual(source_fingerprint(case.target), source)
        work.approve_extension(proposal['extension_hash'], 'Synthetic exact selected capacity reviewer')
        self.assertEqual(case.executor.calls, calls)
        self.assertEqual(work.load()['fix_rounds'], 2)
        result = selected.request(review['repair_hash'], source, 'Synthetic selected repair actor')
        self.assertEqual(case.executor.calls, calls + ['engineer'])
        self.assertEqual((result['status'], result['phase'], result['fix_rounds']), ('blocked', 'qa', 3))
        self.assertEqual(result['reports']['qa'], report['qa'])
        self.assertEqual(result['definition'], definition)
        self.assertEqual(result['approval'], approval)
        self.assertEqual({path: path.read_bytes() for path in canonical_files}, canonical_files)
        self.assertFalse(result.get('acceptance'))
        with self.assertRaises(WorkError): selected.request(review['repair_hash'], source, 'Synthetic replay actor')
        self.assertEqual(case.executor.calls, calls + ['engineer'])

    def test_stale_source_or_tampered_selection_cannot_consume_approved_selected_capacity(self):
        for kind in ['source', 'selection']:
            with self.subTest(kind=kind):
                case = self.build()
                work = case.work
                source, calls = source_fingerprint(case.target), list(case.executor.calls)
                selected = SelectedLowRepairs(work)
                review = selected.prepare(source, [0])
                proposal = selected.prepare_capacity(review['repair_hash'], source)
                work.approve_extension(proposal['extension_hash'], 'Synthetic exact capacity reviewer')
                if kind == 'source':
                    (case.target / 'feature.txt').write_text('Synthetic unreviewed source change')
                else:
                    path = selected.directory / 'review.json'
                    value = json.loads(path.read_text()); value['binding']['selected_indices'] = [1]
                    path.write_text(json.dumps(value))
                with self.assertRaises(WorkError): selected.request(review['repair_hash'], source, 'Synthetic stale review actor')
                self.assertEqual(case.executor.calls, calls)
                self.assertEqual(work.load()['fix_rounds'], 2)
                self.assertFalse(work.load().get('acceptance'))

    def test_requirements_allowed_paths_and_patch_hash_cannot_change_after_reservation(self):
        case = self.build()
        source = source_fingerprint(case.target)
        selected = SelectedLowRepairs(case.work)
        diff = 'Synthetic reviewed patch guidance for feature.txt only.'
        constraints = {'requirements': ['Synthetic explicit attendance bound: 100 participants.'],
                       'allowed_paths': ['feature.txt'],
                       'prepared_patch': {'diff': diff, 'sha256': hashlib.sha256(diff.encode()).hexdigest()}}
        review = selected.prepare(source, [0], constraints)
        proposal = selected.prepare_capacity(review['repair_hash'], source)
        calls = list(case.executor.calls)
        for changed in [dict(constraints, requirements=['Changed unreviewed bound']),
                        dict(constraints, allowed_paths=['feature.txt', 'README.md']),
                        dict(constraints, prepared_patch={'diff': diff, 'sha256': '0' * 64})]:
            with self.subTest(changed=changed), self.assertRaises(WorkError):
                selected.prepare(source, [0], changed)
        self.assertEqual(case.executor.calls, calls)
        case.work.approve_extension(proposal['extension_hash'], 'Synthetic constrained-repair capacity reviewer')
        result = selected.request(review['repair_hash'], source, 'Synthetic constrained repair actor')
        self.assertEqual(case.executor.calls, calls + ['engineer'])
        prompt = case.executor.prompts[-1][1]
        self.assertIn(diff, prompt)
        self.assertIn('100 participants', prompt)
        self.assertEqual(result['status'], 'blocked')
        self.assertFalse(result.get('acceptance'))

    def test_engineer_change_outside_reviewed_source_paths_stops_before_qa(self):
        case = self.build()
        selected = SelectedLowRepairs(case.work)
        source, calls = source_fingerprint(case.target), list(case.executor.calls)
        report = copy.deepcopy(case.work.load()['reports']['qa'])
        review = selected.prepare(source, [0], {'requirements': ['Synthetic bounded source repair.'], 'allowed_paths': ['feature.txt']})
        proposal = selected.prepare_capacity(review['repair_hash'], source)
        case.work.approve_extension(proposal['extension_hash'], 'Synthetic path-limited capacity reviewer')
        original = case.executor.on_role
        def extra_change(request):
            if original: original(request)
            if request.role == 'engineer':
                (case.target / 'README.md').write_text('Synthetic engineer exceeded reviewed source path')
        case.executor.on_role = extra_change
        result = selected.request(review['repair_hash'], source, 'Synthetic bounded engineer reviewer')
        self.assertEqual(case.executor.calls, calls + ['engineer'])
        self.assertEqual((result['status'], result['blocked_kind']), ('blocked', 'handoff'))
        self.assertEqual(result['reports']['qa'], report)
        self.assertFalse(result.get('acceptance'))


class OwnedCaptureHTTPIndependentTests(unittest.TestCase):
    def setUp(self):
        self.token = 'c' * 48
        self.paths = []
        owner = self
        class Health(BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_GET(self):
                owner.paths.append(self.path)
                raw = json.dumps({'smoke_token': owner.token, 'private_cookie': 'DO_NOT_PERSIST'}).encode()
                self.send_response(200)
                self.send_header('Content-Length', str(len(raw)))
                self.end_headers(); self.wfile.write(raw)
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Health)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': .01}, daemon=True)
        self.thread.start(); self.addCleanup(self.close)
        self.origin = f'http://127.0.0.1:{self.server.server_port}'

    def close(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join(timeout=3)

    def test_exact_owned_nonce_is_required_not_merely_a_listening_port(self):
        identity = hashlib.sha256(self.token.encode()).hexdigest()
        verify_owner(self.origin, identity)
        self.token = 'd' * 48
        with self.assertRaises(WorkError): verify_owner(self.origin, identity)
        self.assertEqual(self.paths, ['/health', '/health'])

    def test_unapproved_origins_refuse_before_network_request(self):
        for origin in ['https://127.0.0.1:12345', 'http://192.168.53.20:12345',
                       'http://user:password@127.0.0.1:12345', 'http://localhost:12345',
                       'http://127.0.0.1']:
            with self.subTest(origin=origin), self.assertRaises((WorkError, ValueError)):
                verify_owner(origin, '0' * 64)
        self.assertEqual(self.paths, [])


if __name__ == '__main__':
    unittest.main()
