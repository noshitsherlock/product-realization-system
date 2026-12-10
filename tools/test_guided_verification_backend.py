#!/usr/bin/env python3
"""Fixed guided capture and notes contracts; all browser traffic uses loopback fixtures."""
from pathlib import Path
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import sys
import threading
import unittest
from urllib.parse import quote
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from delivery.qr_observation import decode_png
from delivery.browser_toolkit import toolkit_status
from delivery.guided_verification import clean_draft
from delivery.preview_capture import capture_preview, verify_owner, valid_qr_url
from delivery.work import WorkError


class GuidedDraftTests(unittest.TestCase):
    def test_partial_notes_are_valid_but_confirmations_and_concrete_fields_are_strict(self):
        empty = clean_draft({})
        self.assertFalse(empty['phone_confirmed'])
        self.assertFalse(empty['display_confirmed'])
        self.assertFalse(empty['details']['phone_opened_url'])
        for value in ({'phone_confirmed': 'yes'}, {'details': {'unreviewed': True}},
                      {'details': {'viewing_distance': 4}}, {'details': {'readable_qr': 'true'}},
                      {'actor': 'x' * 121}, {'phone_observation': '\0'}, {'command': 'anything'}):
            with self.subTest(value=value), self.assertRaises(WorkError):
                clean_draft(value)

    def test_qr_cache_buster_requires_exact_owned_path_and_decoded_url(self):
        origin, expected = 'http://127.0.0.1:45679', 'http://192.168.10.2:45678/'
        valid = origin + '/join-qr.png?url=' + quote(expected, safe='')
        self.assertTrue(valid_qr_url(valid, origin, expected))
        self.assertTrue(valid_qr_url(origin + '/join-qr.png', origin, expected))
        for invalid in (valid + '#fragment', valid + '&other=1', valid + '&url=' + quote(expected, safe=''),
                        valid.replace('?url=', '?%75rl='), valid.replace('127.0.0.1', 'localhost'),
                        valid.replace('/join-qr.png', '/api/host/claim'), valid.replace('http:', 'https:', 1),
                        origin + '/join-qr.png?url=wrong'):
            self.assertFalse(valid_qr_url(invalid, origin, expected), invalid)

    def test_self_contained_png_fixtures_decode_exact_public_test_urls(self):
        for filename, url in [('guided-private-join.png', 'http://192.168.10.2:45678/'),
                              ('guided-loopback-join.png', 'http://127.0.0.1:45679/')]:
            self.assertEqual(decode_png((ROOT / 'tools/fixtures' / filename).read_bytes()), url)


class CaptureBrowserTests(unittest.TestCase):
    def setUp(self):
        owner = self
        self.nonce = 'synthetic-owned-test-nonce-not-to-persist'
        self.qr = (ROOT / 'tools/fixtures/guided-loopback-join.png').read_bytes()
        self.link_url = 'http://127.0.0.1:45679/'
        self.image_source = '/join-qr.png'
        self.qr_requests = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path == '/health':
                    body, kind = json.dumps({'smoke_token': owner.nonce, 'private': 'not-captured'}).encode(), 'application/json'
                elif self.path == '/host':
                    body = ('<!doctype html><html lang="sv"><a id="join-link" href="' + owner.link_url + '">' + owner.link_url + '</a><img id="join-qr" src="' + owner.image_source + '"></html>').encode()
                    kind = 'text/html'
                elif self.path.partition('?')[0] == '/join-qr.png':
                    owner.qr_requests.append(self.path)
                    body, kind = owner.qr, 'image/png'
                elif self.path == '/':
                    body, kind = b'<!doctype html><html lang="sv"><label for="guest-name">Ditt namn</label><input id="guest-name" required></html>', 'text/html'
                else:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header('Content-Type', kind)
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Set-Cookie', 'secret-test-cookie=never-retain')
                self.end_headers()
                self.wfile.write(body)

        try:
            self.server = ThreadingHTTPServer(('127.0.0.1', 45679), Handler)
        except OSError as error:
            self.skipTest('Fixed self-contained loopback QR fixture port unavailable: ' + str(error))
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.close_server)
        self.record = {'url': self.link_url, 'host_url': self.link_url + 'host', 'participant_url': self.link_url,
                       'lan': {'address': '127.0.0.1', 'port': 45679}, 'network_enabled': True,
                       'review_interface': 'jul-quiz-v1'}
        self.identity = hashlib.sha256(self.nonce.encode()).hexdigest()

    def close_server(self):
        self.server.shutdown()
        self.server.server_close()

    def test_wrong_owned_identity_refuses_before_browser(self):
        with self.assertRaisesRegex(WorkError, 'owned preview process'):
            verify_owner(self.link_url, '0' * 64)
        with mock.patch('delivery.preview_capture.toolkit_status') as toolkit:
            with self.assertRaises(WorkError):
                capture_preview(self.record, '0' * 64)
            toolkit.assert_not_called()

    @unittest.skipUnless(toolkit_status()['available'], 'Managed browser toolkit unavailable in this interpreter.')
    def test_fixed_browser_observes_actual_link_decodes_png_and_swedish_page(self):
        facts, image = capture_preview(self.record, self.identity)
        self.assertEqual(facts['configured_url'], self.link_url)
        self.assertEqual(facts['decoded_qr_url'], self.link_url)
        self.assertEqual(facts['participant_name_label'], 'Ditt namn')
        self.assertEqual(image, self.qr)
        serialized = json.dumps(facts)
        for private in (self.nonce, 'secret-test-cookie', 'never-retain', 'not-captured'):
            self.assertNotIn(private, serialized)
        self.image_source = '/join-qr.png?url=' + quote(self.link_url, safe='')
        cached_facts, _ = capture_preview(self.record, self.identity)
        self.assertEqual(cached_facts['decoded_qr_url'], self.link_url)
        self.assertIn(self.image_source, self.qr_requests)
        self.image_source = '/join-qr.png?url=' + quote('http://127.0.0.1:1/', safe='')
        with self.assertRaisesRegex(WorkError, 'exact observed QR'):
            capture_preview(self.record, self.identity)
        self.image_source = '/join-qr.png'
        self.link_url = 'http://127.0.0.1:1/'
        with self.assertRaisesRegex(WorkError, 'actual host text link'):
            capture_preview(self.record, self.identity)


if __name__ == '__main__':
    unittest.main()
