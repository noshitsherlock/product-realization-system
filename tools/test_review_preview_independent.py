#!/usr/bin/env python3
"""Independent review-preview contracts; actual HTTP is loopback-only."""
from __future__ import annotations

import http.client
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import sys
import subprocess
import tempfile
import threading
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from delivery.accepted_handoff import AcceptedHandoff
from delivery.review_preview import ReviewPreview
import delivery.review_preview as preview_module
from delivery.work import WorkError, source_fingerprint
from delivery.browser_verification import source_files
import test_qa_recovery_independent as recovery_fixture


class ReviewAuthorityIndependentTests(unittest.TestCase):
    def build(self, *, dashboard=False, extra_database=None):
        suite = recovery_fixture.EventObservationsIndependentTests()
        original_execute = recovery_fixture.fixture.FixtureExecutor.execute
        def execute(executor, request):
            result = original_execute(executor, request)
            if request.role == 'engineer' and extra_database:
                (executor.target / extra_database).write_bytes(b'Synthetic private database fixture; no real records.')
            return result
        with mock.patch.object(recovery_fixture.fixture.FixtureExecutor, 'execute', execute):
            case, host, event, receipt = suite.build(dashboard=dashboard)
        self.addCleanup(suite.doCleanups)
        metadata = case.target / '.git/delivery-starter'
        metadata.mkdir()
        recipe = (ROOT / 'starters/local-web/recipe.py').read_bytes()
        (metadata / 'recipe.py').write_bytes(recipe)
        (metadata / 'manifest.json').write_text(json.dumps({'setup_hash': 'a' * 64, 'recipe_hash': hashlib.sha256(recipe).hexdigest()}))
        addresses = [{'interface': 'en0', 'address': '192.168.10.2'}, {'interface': 'en1', 'address': '10.20.30.40'}]
        candidate = case.work.load()['expected_fingerprint']
        record = {'purpose': 'review', 'status': 'ready', 'candidate': candidate, 'preview_id': 'synthetic-owned-preview',
                  'url': 'http://127.0.0.1:12345/', 'host_url': 'http://127.0.0.1:12345/host',
                  'participant_url': 'http://127.0.0.1:12345/', 'logs': {}}
        manager = mock.Mock()
        manager.status.return_value = record
        manager.active.return_value = True
        preview = ReviewPreview(case.work, manager, 'project-1', addresses=lambda: list(addresses))
        # Interface classification is synthetic here; actual runtime/HTTP tests
        # exercise the adapter separately. No fake live listener is launched.
        classifier = mock.patch('delivery.review_preview.review_interface', return_value='jul-quiz-v1')
        classifier.start(); self.addCleanup(classifier.stop)
        firewall = mock.patch('delivery.review_preview.network_check', return_value={
            'status': 'allowed', 'application_path': '/synthetic/Python.app',
            'reason': 'Synthetic allowed firewall fixture; no OS settings are read or changed.', 'steps': []})
        firewall.start(); self.addCleanup(firewall.stop)
        return case, host, event, receipt, preview, manager, addresses, record

    @staticmethod
    def identity(case, host, receipt):
        return (case.work.state_path.read_bytes(), source_fingerprint(case.target), list(case.executor.calls),
                (host._attempt(receipt['attempt_id']) / 'receipt.json').read_bytes())

    def test_unaccepted_authority_and_reads_preserve_receipt_budget_and_acceptance_gate(self):
        case, host, event, receipt, preview, manager, addresses, record = self.build()
        before = self.identity(case, host, receipt)
        candidate = case.work.load()['expected_fingerprint']
        snapshot = preview.authorize(candidate)
        self.assertEqual(snapshot['candidate'], candidate)
        self.assertFalse(case.work.load().get('acceptance'))
        with self.assertRaises(WorkError):
            AcceptedHandoff(case.work).authorize(candidate)
        for _ in range(3):
            view = preview.view()
            self.assertTrue(view['supported'], view)
        manager.start.assert_not_called(); manager.restart.assert_not_called(); manager.stop.assert_not_called()
        self.assertFalse(preview.directory.exists())
        self.assertEqual(self.identity(case, host, receipt), before)
        self.assertTrue(event.gate(case.work.load()))
        self.assertEqual(host.receipt(case.work.load(), receipt['receipt_hash'], require_blocker=False)['candidate'], candidate)

    def test_exact_phone_review_is_inert_and_requires_explicit_interface_and_confirmation(self):
        case, host, event, receipt, preview, manager, addresses, record = self.build()
        candidate = record['candidate']
        before = self.identity(case, host, receipt)
        for address in [None, '', '8.8.8.8', '127.0.0.1', '192.168.10.99']:
            with self.subTest(address=address), self.assertRaises((WorkError, TypeError, ValueError)):
                preview.prepare_phone(candidate, address)
        review = preview.prepare_phone(candidate, addresses[1]['address'])
        self.assertEqual(review['address'], '10.20.30.40')
        self.assertIn(f":{review['port']}/", review['participant_url'])
        with socket.socket() as probe:
            self.assertNotEqual(probe.connect_ex(('127.0.0.1', review['port'])), 0)
        manager.start.assert_not_called(); manager.restart.assert_not_called()
        self.assertEqual(self.identity(case, host, receipt), before)

        for changes in [{'confirmed': False}, {'actor': ''}, {'review_hash': '0' * 64}, {'candidate': '0' * 64}]:
            params = dict(candidate=candidate, review_hash=review['review_hash'], actor='Synthetic exact network reviewer', confirmed=True)
            params.update(changes)
            with self.subTest(changes=changes), self.assertRaises(WorkError):
                preview.enable_phone(**params)
        manager.restart.assert_not_called()
        preview.enable_phone(candidate, review['review_hash'], 'Synthetic exact network reviewer', True)
        manager.restart.assert_called_once_with('project-1', case.work.run_id, candidate, purpose='review',
                                                lan={'address': review['address'], 'port': review['port']})
        self.assertEqual(self.identity(case, host, receipt), before)

    def test_changed_frozen_check_output_refuses_preview_authority(self):
        case, host, event, receipt, preview, manager, addresses, record = self.build()
        check = case.work.load()['check_results'][0]
        output = case.work.directory / check['directory'] / 'stdout.txt'
        output.write_text('Changed independent fixture frozen check output')
        before = self.identity(case, host, receipt)
        with self.assertRaises(WorkError):
            preview.authorize(record['candidate'])
        self.assertFalse(preview.view()['supported'])
        manager.start.assert_not_called(); manager.restart.assert_not_called()
        self.assertEqual(self.identity(case, host, receipt), before)

    def test_existing_database_files_are_never_copied_into_review_preview(self):
        for name in ['records.db', 'records.sqlite', 'records.sqlite3', 'records.sqlite3-wal', 'records.sqlite3-shm']:
            with self.subTest(name=name):
                case, host, event, receipt, preview, manager, addresses, record = self.build(extra_database=name)
                before = self.identity(case, host, receipt)
                with self.assertRaises(WorkError):
                    preview.authorize(record['candidate'])
                manager.start.assert_not_called(); manager.restart.assert_not_called()
                self.assertEqual(self.identity(case, host, receipt), before)

    def test_changed_source_runtime_interface_or_review_cannot_enable_but_owned_stop_remains(self):
        for kind in ['source', 'runtime', 'interface', 'review', 'ownership']:
            with self.subTest(kind=kind):
                case, host, event, receipt, preview, manager, addresses, record = self.build()
                review = preview.prepare_phone(record['candidate'], addresses[0]['address'])
                if kind == 'source':
                    (case.target / 'feature.txt').write_text('unreviewed fixture source')
                elif kind == 'runtime':
                    (case.target / '.git/delivery-starter/recipe.py').write_text('unreviewed runtime')
                elif kind == 'interface':
                    addresses.clear()
                elif kind == 'ownership':
                    record['preview_id'] = 'different-owned-preview'
                else:
                    path = preview.directory / 'phone-review.json'
                    value = json.loads(path.read_text()); value['review']['port'] += 1
                    path.write_text(json.dumps(value))
                before = self.identity(case, host, receipt)
                with self.assertRaises((WorkError, OSError, ValueError)):
                    preview.enable_phone(record['candidate'], review['review_hash'], 'Synthetic stale review actor', True)
                manager.restart.assert_not_called()
                preview.stop(record['candidate'])
                manager.stop.assert_called_once_with('project-1', case.work.run_id, record['candidate'])
                self.assertEqual(self.identity(case, host, receipt), before)

    def test_frozen_helper_hash_change_invalidates_review_without_launch(self):
        case, host, event, receipt, preview, manager, addresses, record = self.build()
        fake_core = case.target.parent / 'synthetic-core'
        for name in ['adapters/web/preview.py', 'adapters/web/participant_gateway.py']:
            path = fake_core / name; path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes((ROOT / name).read_bytes())
        with mock.patch('delivery.review_preview.CORE', fake_core):
            review = preview.prepare_phone(record['candidate'], addresses[0]['address'])
            (fake_core / 'adapters/web/participant_gateway.py').write_text('changed synthetic frozen helper')
            with self.assertRaises(WorkError):
                preview.enable_phone(record['candidate'], review['review_hash'], 'Synthetic helper reviewer', True)
        manager.restart.assert_not_called()

    def test_stop_requires_exact_owned_candidate_and_never_grants_observation_authority(self):
        case, host, event, receipt, preview, manager, addresses, record = self.build()
        before = self.identity(case, host, receipt)
        with self.assertRaises(WorkError):
            preview.stop('0' * 64)
        manager.stop.assert_not_called()
        record['purpose'] = 'accepted'
        with self.assertRaises(WorkError):
            preview.stop(record['candidate'])
        manager.stop.assert_not_called()
        record['purpose'] = 'review'
        (case.target / 'feature.txt').write_text('Synthetic stale source')
        preview.stop(record['candidate'])
        manager.stop.assert_called_once_with('project-1', case.work.run_id, record['candidate'])
        self.assertEqual(case.work.state_path.read_bytes(), before[0])
        self.assertEqual(case.executor.calls, before[2])
        self.assertEqual((host._attempt(receipt['attempt_id']) / 'receipt.json').read_bytes(), before[3])
        self.assertTrue(event.gate(case.work.load()))

    def test_fresh_firewall_block_refuses_before_stopping_or_recording_network_approval(self):
        case, host, event, receipt, preview, manager, addresses, record = self.build()
        review = preview.prepare_phone(record['candidate'], addresses[0]['address'])
        self.assertTrue(preview.view()['lan']['can_enable'])
        before = self.identity(case, host, receipt)
        blocked = {'status': 'blocked', 'application_path': '/synthetic/Python.app',
                   'reason': 'Synthetic exact-runtime firewall refusal.', 'steps': ['Allow this exact app manually.']}
        with mock.patch('delivery.review_preview.network_check', return_value=blocked):
            view = preview.view()
            self.assertFalse(view['lan']['can_enable'])
            self.assertEqual(view['lan']['network_check'], blocked)
            with self.assertRaises(WorkError):
                preview.enable_phone(record['candidate'], review['review_hash'], 'Synthetic network reviewer', True)
        manager.restart.assert_not_called(); manager.stop.assert_not_called(); manager.start.assert_not_called()
        self.assertFalse((preview.directory / 'phone-approval.json').exists())
        self.assertEqual(self.identity(case, host, receipt), before)

    def test_unknown_or_nonapplicable_diagnostic_does_not_invent_a_firewall_block(self):
        case, host, event, receipt, preview, manager, addresses, record = self.build()
        review = preview.prepare_phone(record['candidate'], addresses[0]['address'])
        before = self.identity(case, host, receipt)
        for status in ['unknown', 'not_applicable']:
            diagnostic = {'status': status, 'application_path': None, 'reason': 'Synthetic unverified network status.', 'steps': []}
            with self.subTest(status=status), mock.patch('delivery.review_preview.network_check', return_value=diagnostic):
                self.assertTrue(preview.view()['lan']['can_enable'])
                preview.enable_phone(record['candidate'], review['review_hash'], 'Synthetic exact network reviewer', True)
                manager.restart.assert_called_once()
                manager.restart.reset_mock()
        self.assertEqual(self.identity(case, host, receipt), before)

    def test_protected_http_reviews_job_lock_and_source_work_gate(self):
        case, host, event, receipt, preview, manager, addresses, record = self.build(dashboard=True)
        dashboard = case.server.dashboard
        dashboard.previews = manager
        candidate = record['candidate']
        route = '/api/projects/project-1/runs/feature-1/actions'
        body = dict(action='prepare-phone-preview', candidate=candidate, address=addresses[0]['address'])
        before = self.identity(case, host, receipt)
        self.assertEqual(case.request(route, body, token=False)[0], 401)
        self.assertEqual(case.request(route, body, origin=False)[0], 403)
        self.assertEqual(case.action(**dict(body, argv=['unsafe']))[0], 409)
        with mock.patch('delivery.review_preview.local_addresses', return_value=addresses):
            self.assertEqual(case.action(**body)[0], 202)
            self.assertEqual(case.wait_job()['status'], 'completed')
        manager.restart.assert_not_called(); manager.start.assert_not_called()
        for action in [dict(action='resume', resolved='Synthetic prerequisite description'),
                       dict(action='review-commit', message='Synthetic fixture', author_name='Fixture', author_email='fixture@example.org'),
                       dict(action='create-commit', candidate=candidate, review_hash='a' * 64, actor='Synthetic commit actor')]:
            status, value = case.action(**action)
            self.assertEqual(status, 409)
            self.assertIn('Stop', json.dumps(value))
        entered, release = threading.Event(), threading.Event()
        def held_stop(*args, **kwargs):
            entered.set()
            if not release.wait(5):
                raise WorkError('Independent fixture timeout')
        manager.stop.side_effect = held_stop
        try:
            self.assertEqual(case.action(action='review-preview-stop', candidate=candidate)[0], 202)
            self.assertTrue(entered.wait(3))
            self.assertEqual(case.action(action='review-preview-start', candidate=candidate)[0], 409)
        finally:
            release.set()
        self.assertEqual(case.wait_job()['status'], 'completed')
        manager.start.assert_not_called()
        self.assertEqual(self.identity(case, host, receipt), before)


class FirewallDiagnosticIndependentTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        version = self.base / 'Python.framework/Versions/3.99'
        self.executable = version / 'bin/python3.99'
        self.executable.parent.mkdir(parents=True)
        self.executable.write_text('Synthetic protected Python executable, never run.')
        self.application = version / 'Resources/Python.app'
        self.application.mkdir(parents=True)
        self.tool = self.base / 'socketfilterfw'
        self.tool.write_text('Synthetic firewall tool, never run.')
        self.runtime = {'tools': {'python': {'path': str(self.executable)}}}
        platform = mock.patch.object(preview_module.sys, 'platform', 'darwin')
        platform.start(); self.addCleanup(platform.stop)
        tool = mock.patch.object(preview_module, 'FIREWALL_TOOL', self.tool)
        tool.start(); self.addCleanup(tool.stop)

    def test_exact_runtime_bundle_and_readonly_flags_are_used_for_each_poll(self):
        for state, expected in [('blocked', 'blocked'), ('permitted', 'allowed'), ('allowed', 'allowed')]:
            calls = []
            def read(argv, **kwargs):
                calls.append((argv, kwargs))
                if argv == [str(self.tool), '--getglobalstate']:
                    output = 'Firewall is enabled. (State = 1)'
                elif argv == [str(self.tool), '--getappblocked', str(self.application)]:
                    output = f'Incoming connection to {self.application} is {state}.'
                else:
                    self.fail(f'Unexpected firewall command: {argv!r}')
                return subprocess.CompletedProcess(argv, 0, stdout=output, stderr='')
            with self.subTest(state=state), mock.patch.object(preview_module.subprocess, 'run', side_effect=read):
                for _ in range(2):
                    result = preview_module.network_check(self.runtime)
                    self.assertEqual(result['status'], expected)
                    self.assertEqual(result['application_path'], str(self.application))
                self.assertEqual(len(calls), 4)
                for argv, kwargs in calls:
                    self.assertIn(argv[1], {'--getglobalstate', '--getappblocked'})
                    self.assertEqual(kwargs['stdin'], subprocess.DEVNULL)
                    self.assertEqual(kwargs['timeout'], 2)
                    self.assertEqual(kwargs['cwd'], '/')
                    self.assertEqual(kwargs['env'], {'PATH': '/usr/bin:/bin:/usr/sbin:/sbin', 'LANG': 'C', 'LC_ALL': 'C'})

    def test_nonmac_missing_tool_and_wrong_runtime_remain_unverified_without_guessing_an_app(self):
        with mock.patch.object(preview_module.subprocess, 'run') as command:
            with mock.patch.object(preview_module.sys, 'platform', 'linux'):
                self.assertEqual(preview_module.network_check(self.runtime)['status'], 'not_applicable')
            with mock.patch.object(preview_module, 'FIREWALL_TOOL', self.base / 'missing-tool'):
                self.assertEqual(preview_module.network_check(self.runtime)['status'], 'unknown')
            unrelated = self.base / 'unrelated-python'
            unrelated.write_text('Not the protected framework runtime.')
            result = preview_module.network_check({'tools': {'python': {'path': str(unrelated)}}})
            self.assertEqual(result['status'], 'unknown')
            self.assertIsNone(result['application_path'])
            command.assert_not_called()

    def test_unrecognized_or_failed_reads_never_claim_permission_or_mutate_settings(self):
        outcomes = [subprocess.CompletedProcess([], 0, stdout='unexpected localized output', stderr=''),
                    subprocess.CompletedProcess([], 1, stdout='', stderr='failure'),
                    subprocess.TimeoutExpired(str(self.tool), 2), OSError('Synthetic missing tool')]
        for outcome in outcomes:
            with self.subTest(outcome=type(outcome).__name__):
                arguments = {'side_effect': outcome} if isinstance(outcome, BaseException) else {'return_value': outcome}
                with mock.patch.object(preview_module.subprocess, 'run', **arguments) as command:
                    self.assertEqual(preview_module.network_check(self.runtime)['status'], 'unknown')
                    self.assertEqual(command.call_args.args[0], [str(self.tool), '--getglobalstate'])

    def test_disabled_global_firewall_is_not_phone_reachability_evidence(self):
        result = subprocess.CompletedProcess([], 0, stdout='Firewall is disabled. (State = 0)', stderr='')
        with mock.patch.object(preview_module.subprocess, 'run', return_value=result) as command:
            check = preview_module.network_check(self.runtime)
        self.assertEqual(check['status'], 'not_applicable')
        self.assertIn('does not establish phone connectivity', check['reason'])
        self.assertEqual(command.call_count, 1)
        self.assertEqual(command.call_args.args[0], [str(self.tool), '--getglobalstate'])






if __name__ == '__main__':
    unittest.main()
