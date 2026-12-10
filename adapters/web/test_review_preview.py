#!/usr/bin/env python3
"""Real owned HTTP processes; transparent sandbox fixture, never LAN exposure."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import selectors
import socket
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from delivery.browser_verification import source_files
from delivery.project_preview import runtime_snapshot
from delivery.project_setup import FactoryStore
from delivery.work import source_fingerprint

APP = '''import argparse,json,os
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=0);p.add_argument('--join-url');a=p.parse_args()
class H(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def do_GET(self):
  value={'status':'ok','smoke_token':os.environ['DELIVERY_SMOKE_TOKEN']} if self.path=='/health' else {'joinUrl':a.join_url,'host':self.headers.get('Host'),'cookie':self.headers.get('Cookie')}
  data=json.dumps(value).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
s=ThreadingHTTPServer(('127.0.0.1',a.port),H);print(json.dumps({'port':s.server_port}),flush=True);s.serve_forever()
'''


def free_port():
    with socket.socket() as connection:
        connection.bind(('127.0.0.1', 0))
        return connection.getsockname()[1]


class ReviewLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.target = self.base / 'source'
        self.target.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.target)], check=True)
        store = FactoryStore(self.base / 'factory')
        fields = {'name': 'Review fixture', 'slug': 'review-fixture', 'problem': 'Fixture', 'users': 'Tests', 'feature': 'Preview'}
        _, files, recipe = store._starter(fields)
        for name, data in files.items():
            path = self.target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        (self.target / 'app.py').write_text(APP)
        metadata = self.target / '.git/delivery-starter'
        metadata.mkdir()
        (metadata / 'recipe.py').write_bytes(recipe)
        (metadata / 'manifest.json').write_text(json.dumps({'setup_hash': 'a' * 64, 'recipe_hash': hashlib.sha256(recipe).hexdigest()}))
        runtime = runtime_snapshot(self.target, verify_tools=True)
        runtime['review_interface'] = 'jul-quiz-v1'
        self.spec = {'core': str(ROOT), 'target': str(self.target), 'files': source_files(self.target),
                     'candidate': source_fingerprint(self.target), 'source_fingerprint': source_fingerprint(self.target),
                     'runtime': runtime, 'purpose': 'review', 'lan': None}
        self.wrapper = self.base / 'supervisor.py'
        self.wrapper.write_text("import sys,runpy\nfrom pathlib import Path\nsys.path.insert(0," + repr(str(ROOT)) + ")\n"
            "from adapters.web import runner,participant_gateway\n"
            "def fixture(argv,workspace,marker,protected):\n marker.touch();return argv\nrunner.sandbox=fixture\n"
            "original=participant_gateway.ParticipantGateway\n"
            "class LoopbackGateway(original):\n def __init__(self,*args,**kw):super().__init__(*args,**kw,_test_address='127.0.0.1')\n"
            "participant_gateway.ParticipantGateway=LoopbackGateway\nrunpy.run_path(" + repr(str(ROOT / 'adapters/web/preview.py')) + ",run_name='__main__')\n")
        self.process = None

    def launch(self):
        spec_path = self.base / 'control' / 'preview' / 'spec.json'
        spec_path.parent.mkdir(parents=True, exist_ok=True)
        spec_path.write_text(json.dumps(self.spec))
        # Match PreviewManager: isolated, unbuffered interpreter, core cwd,
        # sanitized environment. A transparent sandbox remains explicit here.
        env = {key: value for key, value in os.environ.items()
               if key in {'PATH', 'HOME', 'TMPDIR', 'LANG', 'LC_ALL', 'SYSTEMROOT'}}
        self.process = subprocess.Popen([sys.executable, '-I', '-u', str(self.wrapper), '--spec', str(spec_path)],
            cwd=ROOT, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, start_new_session=True)
        self.addCleanup(self.cleanup)
        self.selector = selectors.DefaultSelector()
        self.selector.register(self.process.stdout, selectors.EVENT_READ)
        self.addCleanup(self.selector.close)

    def wait(self, expected, timeout=20):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.selector.select(.1):
                raw = self.process.stdout.readline()
                if not raw:
                    self.fail('Supervisor exited without expected observation: ' + self.process.stderr.read().decode()[:2000])
                value = json.loads(raw)
                if value['status'] in expected:
                    return value
        self.fail('No owned preview observation within bound.')

    def cleanup(self):
        if self.process is not None:
            if self.process.poll() is None:
                self.process.stdin.close()
                self.process.wait(timeout=12)
            for stream in (self.process.stdin, self.process.stdout, self.process.stderr):
                stream.close()

    def request(self, port, path, host):
        connection = http.client.HTTPConnection('127.0.0.1', port, timeout=3)
        try:
            connection.request('GET', path, headers={'Host': host})
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def assert_closed(self, port):
        with socket.socket() as connection:
            connection.settimeout(.3)
            self.assertNotEqual(connection.connect_ex(('127.0.0.1', port)), 0)

    def test_unaccepted_local_review_real_process_and_eof_cleanup(self):
        self.launch()
        value = self.wait({'ready', 'failed'})
        self.assertEqual(value['status'], 'ready', value)
        port = int(value['url'].split(':')[2].strip('/'))
        self.assertEqual(value['host_url'], f'http://127.0.0.1:{port}/host')
        self.assertFalse(value['network_enabled'])
        self.assertEqual(self.request(port, '/', f'127.0.0.1:{port}')[0], 200)
        self.process.stdin.close()
        self.assertEqual(self.wait({'stopped', 'failed'})['status'], 'stopped')
        self.process.wait(timeout=10)
        self.assert_closed(port)
        self.assertEqual(source_fingerprint(self.target), self.spec['candidate'])

    def test_simulated_gateway_real_upstream_join_url_and_owned_cleanup(self):
        port = free_port()
        self.spec['lan'] = {'address': '192.168.53.20', 'port': port}
        self.launch()
        value = self.wait({'ready', 'failed'})
        self.assertEqual(value['status'], 'ready', value)
        self.assertEqual(value['participant_url'], f'http://192.168.53.20:{port}/')
        status, raw = self.request(port, '/', f'192.168.53.20:{port}')
        self.assertEqual(status, 200)
        body = json.loads(raw)
        self.assertEqual(body['joinUrl'], value['participant_url'])
        self.assertEqual(body['host'], f'192.168.53.20:{port}')
        self.assertEqual(self.request(port, '/host', f'192.168.53.20:{port}')[0], 404)
        upstream = int(value['url'].split(':')[2].strip('/'))
        self.process.stdin.close()
        self.assertEqual(self.wait({'stopped', 'failed'})['status'], 'stopped')
        self.process.wait(timeout=10)
        self.assert_closed(port)
        self.assert_closed(upstream)

    def test_gateway_bind_conflict_never_adopts_or_kills_unrelated_listener(self):
        with socket.socket() as unrelated:
            unrelated.bind(('127.0.0.1', 0))
            unrelated.listen()
            port = unrelated.getsockname()[1]
            self.spec['lan'] = {'address': '192.168.53.20', 'port': port}
            self.launch()
            self.assertEqual(self.wait({'ready', 'failed'})['status'], 'failed')
            self.process.wait(timeout=10)
            with socket.socket() as connection:
                self.assertEqual(connection.connect_ex(('127.0.0.1', port)), 0)

    def broken_gateway(self, after_ready=False):
        text = self.wrapper.read_text()
        original = "class LoopbackGateway(original):\n def __init__(self,*args,**kw):super().__init__(*args,**kw,_test_address='127.0.0.1')\n"
        replacement = """class LoopbackGateway(original):
 def break_handler(self):
  class Broken(self.server.RequestHandlerClass):
   def setup(self):raise RuntimeError('PRIVATE_FIXTURE_SECRET_NEVER_EXPORT')
  self.server.RequestHandlerClass=Broken
 def __init__(self,*args,**kw):
  super().__init__(*args,**kw,_test_address='127.0.0.1')
  self.probes=0
"""
        if after_ready:
            replacement += """ def probe(self):
  super().probe()
  self.probes+=1
  if self.probes==2:self.break_handler()
"""
        else:
            replacement += "  self.break_handler()\n"
        self.assertIn(original, text)
        self.wrapper.write_text(text.replace(original, replacement))

    def test_handler_failure_cannot_be_reported_ready_even_with_live_gateway_thread(self):
        port = free_port()
        self.spec['lan'] = {'address': '192.168.53.20', 'port': port}
        self.broken_gateway()
        self.launch()
        value = self.wait({'ready', 'failed'})
        self.assertEqual(value['status'], 'failed', value)
        self.assertIn('gateway HTTP check failed', value['error'])
        self.assertIn('RuntimeError', value['error'])
        self.assertNotIn('PRIVATE_FIXTURE_SECRET', json.dumps(value))
        self.assertIsNone(value['url'])
        self.process.wait(timeout=10)
        self.assert_closed(port)
        upstream = json.loads(value['logs']['stdout'].splitlines()[0])['port']
        self.assert_closed(upstream)

    def test_runtime_http_failure_stops_gateway_and_upstream_after_prior_readiness(self):
        port = free_port()
        self.spec['lan'] = {'address': '192.168.53.20', 'port': port}
        self.broken_gateway(after_ready=True)
        self.launch()
        ready = self.wait({'ready', 'failed'})
        self.assertEqual(ready['status'], 'ready', ready)
        value = self.wait({'failed'})
        self.assertIsNone(value['url'])
        self.assertIn('RuntimeError', value['error'])
        self.assertNotIn('PRIVATE_FIXTURE_SECRET', json.dumps(value))
        self.process.wait(timeout=10)
        self.assert_closed(port)
        self.assert_closed(int(ready['url'].split(':')[2].strip('/')))


if __name__ == '__main__':
    unittest.main()
