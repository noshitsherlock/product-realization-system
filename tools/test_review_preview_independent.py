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
from adapters.web.participant_gateway import ParticipantGateway, validate_address, validate_lan
from delivery.accepted_handoff import AcceptedHandoff
from delivery.review_preview import ReviewPreview
import delivery.review_preview as preview_module
from delivery.work import WorkError, source_fingerprint
from delivery.browser_verification import source_files
from adapters.web import test_review_preview as adapter_fixture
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


class ReviewRuntimeIndependentTests(unittest.TestCase):
    def test_isolated_supervisor_gateway_ready_means_actual_http_assets_work(self):
        case = adapter_fixture.ReviewLifecycleTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        with socket.socket() as reservation:
            reservation.bind(('127.0.0.1', 0))
            port = reservation.getsockname()[1]
        case.spec['lan'] = {'address': '192.168.53.20', 'port': port}
        original_popen = subprocess.Popen
        def exact_launch(argv, **kwargs):
            script_index = argv.index(str(case.wrapper))
            argv = [argv[0], '-I', '-u', *argv[script_index:]]
            kwargs.update(stderr=subprocess.DEVNULL, cwd=ROOT,
                          env={key: value for key, value in os.environ.items() if key in
                               {'PATH', 'HOME', 'USER', 'LOGNAME', 'SHELL', 'LANG', 'LC_ALL', 'TMPDIR', 'TMP', 'TEMP', 'CODEX_HOME'}})
            return original_popen(argv, **kwargs)
        with mock.patch.object(adapter_fixture.subprocess, 'Popen', side_effect=exact_launch):
            case.launch()
        ready = case.wait({'ready', 'failed'})
        self.assertEqual(ready['status'], 'ready', ready)
        authority = f'192.168.53.20:{port}'
        for path in ['/', '/static/app.js', '/static/style.css', '/api/participant']:
            with self.subTest(path=path):
                status, raw = case.request(port, path, authority)
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(raw)['joinUrl'], ready['participant_url'])
        self.assertEqual(case.request(port, '/host', authority)[0], 404)
        self.assertEqual(case.request(port, '/api/host/claim', authority)[0], 404)
        upstream = int(ready['url'].split(':')[2].strip('/'))
        status, raw = case.request(upstream, '/health', f'127.0.0.1:{upstream}')
        self.assertEqual(status, 200)
        nonce = json.loads(raw)['smoke_token']
        self.assertRegex(nonce, r'^[0-9a-f]{48}$')
        status, raw = case.request(port, '/health', authority)
        self.assertEqual(status, 200)
        self.assertNotIn(nonce.encode(), raw)
        case.process.stdin.close()
        self.assertEqual(case.wait({'stopped', 'failed'})['status'], 'stopped')
        case.process.wait(timeout=10)
        case.assert_closed(port); case.assert_closed(upstream)

    def test_real_owned_copy_excludes_private_store_and_stale_source_cannot_prevent_cleanup(self):
        case = adapter_fixture.ReviewLifecycleTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        private = case.target / '.local/real.sqlite3'
        private.parent.mkdir()
        private.write_bytes(b'Synthetic original event store; never real product data.')
        app = adapter_fixture.APP.replace('import argparse,json,os', 'import argparse,json,os\nfrom pathlib import Path')
        app = app.replace("'cookie':self.headers.get('Cookie')}", "'cookie':self.headers.get('Cookie'),'privatePresent':Path('.local/real.sqlite3').exists()}")
        (case.target / 'app.py').write_text(app)
        candidate = source_fingerprint(case.target)
        case.spec.update(files=source_files(case.target), candidate=candidate, source_fingerprint=candidate)
        case.launch()
        ready = case.wait({'ready', 'failed'})
        self.assertEqual(ready['status'], 'ready', ready)
        port = int(ready['url'].split(':')[2].strip('/'))
        status, raw = case.request(port, '/', f'127.0.0.1:{port}')
        self.assertEqual(status, 200)
        self.assertFalse(json.loads(raw)['privatePresent'])
        self.assertEqual(private.read_bytes(), b'Synthetic original event store; never real product data.')
        self.assertEqual(source_fingerprint(case.target), candidate)
        (case.target / 'app.py').write_text('Synthetic source drift after preview became ready')
        case.process.stdin.close()
        stopped = case.wait({'stopped', 'failed'})
        self.assertEqual(stopped['status'], 'stopped', stopped)
        case.process.wait(timeout=10)
        case.assert_closed(port)
        self.assertEqual(private.read_bytes(), b'Synthetic original event store; never real product data.')


class ParticipantGatewayIndependentTests(unittest.TestCase):
    def setUp(self):
        self.nonce = 'a' * 48
        self.requests = []
        self.redirect = False
        self.upstream_nonce = self.nonce
        owner = self

        class Upstream(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                owner.requests.append((self.command, self.path, dict(self.headers)))
                value = {'smoke_token': owner.upstream_nonce, 'ok': True} if self.path == '/health' else {'participant': True}
                raw = json.dumps(value).encode()
                self.send_response(302 if owner.redirect and self.path != '/health' else 200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(raw)))
                self.send_header('Set-Cookie', 'jul_host=host-secret; HttpOnly')
                if owner.redirect:
                    self.send_header('Location', '/host')
                self.end_headers()
                self.wfile.write(raw)

            def do_POST(self):
                self.rfile.read(int(self.headers.get('Content-Length', '0')))
                self.do_GET()

        self.upstream = ThreadingHTTPServer(('127.0.0.1', 0), Upstream)
        self.upstream.daemon_threads = True
        self.thread = threading.Thread(target=self.upstream.serve_forever, kwargs={'poll_interval': .01}, daemon=True)
        self.thread.start()
        self.addCleanup(self.close_upstream)
        with socket.socket() as reservation:
            reservation.bind(('127.0.0.1', 0))
            self.port = reservation.getsockname()[1]
        self.authority = f'192.168.10.2:{self.port}'
        self.origin = 'http://' + self.authority
        self.gateway = ParticipantGateway('192.168.10.2', self.port, self.upstream.server_port,
                                          self.nonce, join_path='/mingel', _test_address='127.0.0.1')
        self.gateway.start()
        self.addCleanup(self.gateway.stop)
        self.requests.clear()

    def close_upstream(self):
        self.upstream.shutdown()
        self.upstream.server_close()
        self.thread.join(timeout=3)

    def request(self, path='/', *, method='GET', headers=None, body=None):
        merged = {'Host': self.authority, 'Connection': 'close'}
        merged.update(headers or {})
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=3)
        try:
            connection.request(method, path, body=body, headers=merged)
            result = connection.getresponse()
            return result.status, dict(result.getheaders()), result.read()
        finally:
            connection.close()

    def test_exact_upstream_nonce_is_required_before_gateway_binds(self):
        with socket.socket() as reservation:
            reservation.bind(('127.0.0.1', 0))
            port = reservation.getsockname()[1]
        self.upstream_nonce = 'b' * 48
        with self.assertRaises(ValueError):
            ParticipantGateway('192.168.10.2', port, self.upstream.server_port,
                               self.nonce, _test_address='127.0.0.1')
        with socket.socket() as probe:
            self.assertNotEqual(probe.connect_ex(('127.0.0.1', port)), 0)

    def test_participant_routes_work_without_leaking_host_cookie_or_health_nonce(self):
        for path in ['/', '/mingel', '/api/participant', '/api/progress', '/static/app.js', '/static/style.css', '/join-qr.png']:
            status, headers, raw = self.request(path, headers={'Cookie': 'jul_host=host-secret; jul_guest=guest-token-0123456789; other=private'})
            self.assertEqual(status, 200, path)
            forwarded = self.requests[-1][2]
            self.assertEqual(forwarded['Host'], self.authority)
            self.assertNotIn('host-secret', json.dumps(forwarded))
            self.assertNotIn('private', json.dumps(forwarded))
            self.assertEqual(forwarded.get('Cookie'), 'jul_guest=guest-token-0123456789')
            self.assertNotIn('host-secret', json.dumps(headers))
        status, _, raw = self.request('/health')
        self.assertEqual(status, 200)
        self.assertNotIn(self.nonce.encode(), raw)
        status, _, _ = self.request('/api/join', method='POST', headers={'Origin': self.origin, 'Content-Type': 'application/json'}, body='{"name":"Alex"}')
        self.assertEqual(status, 200)

    def test_host_factory_absolute_encoded_and_ambiguous_routes_never_reach_upstream(self):
        paths = ['/host', '/api/host/claim', '/api/host/recover', '/api/host/start',
                 '/api/projects', '/api/projects/project-1/runs', '/api/../host/claim',
                 '/%68ost', '/api/%68ost/claim', '/api/host%2fclaim',
                 '//host', '/api//host/claim', '/./host', '/%2e%2e/host',
                 '/api/participant?redirect=/host', 'http://127.0.0.1/host',
                 '/api/participant/', '/API/participant']
        for path in paths:
            with self.subTest(path=path):
                before = len(self.requests)
                status, _, _ = self.request(path)
                self.assertIn(status, (400, 403, 404))
                self.assertEqual(len(self.requests), before)

    def test_forged_headers_and_cross_origin_posts_never_reach_upstream(self):
        variants = [{'Host': '127.0.0.1:' + str(self.upstream.server_port)}, {'Host': 'evil.example'},
                    {'Origin': 'http://evil.example'}, {'Sec-Fetch-Site': 'cross-site'},
                    {'Forwarded': 'host=127.0.0.1'}, {'X-Forwarded-Host': 'localhost'},
                    {'X-Original-URL': '/host'}, {'X-Rewrite-URL': '/api/host/claim'},
                    {'X-HTTP-Method-Override': 'POST'}, {'Authorization': 'Bearer private'}]
        for headers in variants:
            with self.subTest(headers=headers):
                before = len(self.requests)
                status, _, _ = self.request('/api/participant', headers=headers)
                self.assertIn(status, (400, 403))
                self.assertEqual(len(self.requests), before)
        status, _, _ = self.request('/api/join', method='POST', headers={'Origin': 'http://evil.example', 'Content-Type': 'application/json'}, body='{}')
        self.assertEqual(status, 403)

    def test_upstream_redirects_are_not_forwarded_to_host(self):
        self.redirect = True
        status, headers, _ = self.request('/api/participant')
        self.assertEqual(status, 502)
        self.assertNotIn('Location', headers)

    def test_upstream_identity_is_rechecked_for_every_request(self):
        self.upstream_nonce = 'b' * 48
        before = len(self.requests)
        status, _, _ = self.request('/api/participant')
        self.assertEqual(status, 502)
        self.assertEqual([x[1] for x in self.requests[before:]], ['/health'])

    def test_live_thread_is_insufficient_when_real_handler_cannot_answer(self):
        class BrokenHandler(BaseHTTPRequestHandler):
            def setup(self):
                raise RuntimeError('PRIVATE_INDEPENDENT_HANDLER_SECRET')
        self.gateway.server.RequestHandlerClass = BrokenHandler
        self.assertTrue(self.gateway.healthy())
        with self.assertRaises((ValueError, OSError, http.client.HTTPException)) as raised:
            self.gateway.probe()
        self.assertNotIn('PRIVATE_INDEPENDENT_HANDLER_SECRET', str(raised.exception))
        diagnostics = json.dumps(self.gateway.server.diagnostics())
        self.assertIn('RuntimeError', diagnostics)
        self.assertNotIn('PRIVATE_INDEPENDENT_HANDLER_SECRET', diagnostics)

    def test_duplicate_host_and_transfer_framing_are_rejected_without_forwarding(self):
        messages = [f'GET /api/participant HTTP/1.1\r\nHost: {self.authority}\r\nHost: localhost\r\nConnection: close\r\n\r\n',
                    f'POST /api/join HTTP/1.1\r\nHost: {self.authority}\r\nTransfer-Encoding: chunked\r\nContent-Type: application/json\r\nConnection: close\r\n\r\n0\r\n\r\n']
        for message in messages:
            before = len(self.requests)
            with socket.create_connection(('127.0.0.1', self.port), timeout=3) as client:
                client.sendall(message.encode())
                status = client.recv(4096).split(b'\r\n', 1)[0]
            self.assertIn(b' 400 ', status)
            self.assertEqual(len(self.requests), before)

    def test_stop_closes_only_owned_gateway_and_leaves_upstream_alive(self):
        self.assertTrue(self.gateway.healthy())
        self.gateway.stop()
        self.assertFalse(self.gateway.healthy())
        with socket.socket() as probe:
            self.assertNotEqual(probe.connect_ex(('127.0.0.1', self.port)), 0)
        connection = http.client.HTTPConnection('127.0.0.1', self.upstream.server_port, timeout=3)
        connection.request('GET', '/health')
        self.assertEqual(connection.getresponse().status, 200)
        connection.close()

    def test_network_selection_refuses_public_loopback_ambiguous_or_unreviewed_fields(self):
        for address in ['127.0.0.1', '0.0.0.0', '8.8.8.8', '169.254.1.1', '224.0.0.1', '::1', '192.168.001.2']:
            with self.subTest(address=address), self.assertRaises(ValueError):
                validate_address(address)
        for value in [{'address': '192.168.1.2'}, {'address': '192.168.1.2', 'port': True},
                      {'address': '192.168.1.2', 'port': 0}, {'address': '192.168.1.2', 'port': 1234, 'upstream': 'evil'}]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_lan(value)


if __name__ == '__main__':
    unittest.main()
