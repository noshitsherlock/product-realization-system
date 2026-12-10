#!/usr/bin/env python3
"""Independent concrete web runtime/gateway HTTP contracts; loopback fixtures only."""
from __future__ import annotations

import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from adapters.web.participant_gateway import ParticipantGateway, validate_address, validate_lan
from adapters.web import test_review_preview as adapter_fixture
from delivery.browser_verification import source_files
from delivery.work import source_fingerprint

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
