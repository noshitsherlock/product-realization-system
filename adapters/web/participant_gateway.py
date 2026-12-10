"""Trusted, narrowly scoped Jul-quiz participant gateway. Never a general proxy."""
from __future__ import annotations

import http.client
from http.cookies import SimpleCookie, CookieError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
import re
import socket
import sys
import threading


def validate_address(address):
    value = ipaddress.IPv4Address(address)
    if str(value) != address or not any(value in ipaddress.IPv4Network(net) for net in
                                     ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')):
        raise ValueError('Phone testing requires one explicitly selected private IPv4 address.')
    return address


def validate_lan(lan):
    if not isinstance(lan, dict) or set(lan) != {'address', 'port'}:
        raise ValueError('An exact private address and port must be reviewed.')
    validate_address(lan['address'])
    if type(lan['port']) is not int or not 1 <= lan['port'] <= 65535:
        raise ValueError('Phone testing requires an exact reviewed port.')
    return lan


class _HeaderReader:
    def __init__(self, source):
        self.source, self.remaining = source, 16384

    def readline(self, limit=-1):
        if self.remaining <= 0:
            raise http.client.LineTooLong('bounded gateway headers')
        data = self.source.readline(min(2049, self.remaining + 1, limit if limit >= 0 else 2049))
        self.remaining -= len(data)
        if len(data) > 2048 or self.remaining < 0:
            raise http.client.LineTooLong('bounded gateway headers')
        return data

    def __getattr__(self, name):
        return getattr(self.source, name)


class _Server(ThreadingHTTPServer):
    daemon_threads = False
    block_on_close = True
    allow_reuse_address = False
    request_queue_size = 16

    def __init__(self, address, handler):
        self.slots = threading.BoundedSemaphore(16)
        self.active, self.lock = set(), threading.Lock()
        self.failures, self.dispatched, self.busy = [], 0, 0
        super().__init__(address, handler)

    def record_error(self, phase):
        # stderr can be intentionally discarded by the preview controller.
        # Preserve only bounded exception class names, never request data,
        # participant values, traceback locals or socket addresses.
        error, _, trace = sys.exc_info()
        name = error.__name__ if error is not None else 'UnknownError'
        line = None
        while trace is not None:
            if trace.tb_frame.f_code.co_filename == __file__:
                line = trace.tb_lineno
            trace = trace.tb_next
        with self.lock:
            self.failures.append({'phase': phase, 'type': name[:64], 'line': line})
            del self.failures[:-8]

    def handle_error(self, request, client_address):
        self.record_error('handler')

    def get_request(self):
        try:
            return super().get_request()
        except OSError:
            self.record_error('accept')
            raise

    def diagnostics(self):
        with self.lock:
            return {'dispatched': self.dispatched, 'busy': self.busy,
                    'handler_errors': list(self.failures)}

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            with self.lock:
                self.busy += 1
            self.shutdown_request(request)
            return
        with self.lock:
            self.active.add(request)
            self.dispatched += 1
        try:
            super().process_request(request, address)
        except BaseException:
            self.record_error('dispatch')
            with self.lock:
                self.active.discard(request)
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            with self.lock:
                self.active.discard(request)
            self.slots.release()

    def close_clients(self):
        with self.lock:
            for connection in tuple(self.active):
                try:
                    connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass


class ParticipantGateway:
    def __init__(self, address, port, upstream_port, nonce, join_path='/', *, _test_address=None):
        # Test-only explicit loopback injection is never part of a preview spec.
        bind = validate_address(address) if _test_address is None else _test_address
        if _test_address is not None and _test_address != '127.0.0.1':
            raise ValueError('Only explicit loopback injection is supported in tests.')
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError('The gateway port must be exact.')
        if type(upstream_port) is not int or not 1 <= upstream_port <= 65535:
            raise ValueError('The owned upstream port is invalid.')
        if not isinstance(nonce, str) or not re.fullmatch('[0-9a-f]{48}', nonce):
            raise ValueError('A fixed owned invocation nonce is required.')
        if not re.fullmatch(r'/[A-Za-z0-9/_-]*', join_path) or join_path.startswith(('/api', '/host', '//')):
            raise ValueError('The configured participant path is unsupported.')
        self.address, self.port, self.upstream_port, self.nonce = address, port, upstream_port, nonce
        self.bind_address = bind
        self.authority, self.origin = f'{address}:{port}', f'http://{address}:{port}'
        self.join_path, self.thread = join_path, None
        self.server = None
        self.verify_upstream()
        gateway = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.0'

            def setup(self):
                super().setup()
                self.connection.settimeout(4)
                self.rfile = _HeaderReader(self.rfile)

            def log_message(self, *args):
                pass  # Never persist participant names, cookies or payloads.

            def fail(self, status):
                self.close_connection = True
                self.send_response(status)
                self.send_header('Content-Length', '0')
                self.send_header('Connection', 'close')
                self.end_headers()

            def do_GET(self):
                self.forward()

            def do_POST(self):
                self.forward()

            def forward(self):
                self.close_connection = True
                allowed = ({'/', gateway.join_path, '/static/app.js', '/static/style.css', '/join-qr.png',
                            '/api/participant', '/api/progress', '/health'} if self.command == 'GET'
                           else {'/api/join', '/api/submit'})
                # Strict raw paths: no decoding, normalization, query variants,
                # absolute URI or redirects can expand the allowlist.
                if self.path not in allowed:
                    return self.fail(404)
                if len(self.headers) > 24 or any(len(self.headers.get_all(key, [])) != 1 for key in self.headers):
                    return self.fail(400)
                if self.headers.get('Host') != gateway.authority:
                    return self.fail(403)
                forbidden = ('forwarded', 'via', 'proxy-', 'x-forwarded-', 'x-original-', 'x-rewrite-', 'x-http-method')
                if any(key.lower().startswith(forbidden) for key in self.headers):
                    return self.fail(403)
                if self.headers.get('Origin') not in (None, gateway.origin) or self.headers.get('Sec-Fetch-Site') == 'cross-site':
                    return self.fail(403)
                if any(self.headers.get(key) is not None for key in ('Transfer-Encoding', 'Expect', 'Upgrade', 'Trailer', 'Authorization')):
                    return self.fail(400)
                body = None
                if self.command == 'POST':
                    length = self.headers.get('Content-Length', '')
                    if not re.fullmatch('[0-9]{1,4}', length) or not 0 < int(length) <= 4096:
                        return self.fail(413)
                    if self.headers.get('Content-Type', '').split(';')[0].strip().lower() != 'application/json':
                        return self.fail(415)
                    body = self.rfile.read(int(length))
                    if len(body) != int(length):
                        return self.fail(400)
                elif self.headers.get('Content-Length') not in (None, '0'):
                    return self.fail(400)
                headers = {'Host': gateway.authority, 'Connection': 'close', 'Accept-Encoding': 'identity'}
                if body is not None:
                    headers.update({'Origin': gateway.origin, 'Content-Type': 'application/json'})
                # Never forward a host cookie or arbitrary cookie names.
                raw_cookie = self.headers.get('Cookie', '')
                try:
                    cookies = SimpleCookie(raw_cookie)
                    guest = cookies.get('jul_guest')
                    if guest is not None and re.fullmatch('[A-Za-z0-9_-]{20,128}', guest.value):
                        headers['Cookie'] = 'jul_guest=' + guest.value
                except CookieError:
                    return self.fail(400)
                connection = None
                try:
                    gateway.verify_upstream()
                    if self.path == '/health':
                        status, payload, response_headers = 200, b'{"status":"ok"}', [('Content-Type', 'application/json')]
                    else:
                        connection = gateway.connection()
                        connection.request(self.command, self.path, body=body, headers=headers)
                        response = connection.getresponse()
                        if 300 <= response.status < 400:
                            return self.fail(502)
                        payload = response.read(262145)
                        if len(payload) > 262144:
                            return self.fail(502)
                        status, response_headers = response.status, []
                        for key, value in response.getheaders():
                            if key.lower() == 'content-type':
                                response_headers.append(('Content-Type', value))
                            elif key.lower() == 'set-cookie':
                                cookie = SimpleCookie(value)
                                guest = cookie.get('jul_guest')
                                if guest is not None and re.fullmatch('[A-Za-z0-9_-]{20,128}', guest.value):
                                    response_headers.append(('Set-Cookie', 'jul_guest=' + guest.value + '; Path=/; HttpOnly; SameSite=Strict'))
                    self.send_response(status)
                    for key, value in response_headers:
                        self.send_header(key, value)
                    self.send_header('Content-Length', str(len(payload)))
                    self.send_header('Cache-Control', 'no-store')
                    self.send_header('X-Content-Type-Options', 'nosniff')
                    self.send_header('Connection', 'close')
                    self.end_headers()
                    self.wfile.write(payload)
                except (OSError, ValueError, http.client.HTTPException, CookieError):
                    self.fail(502)
                finally:
                    if connection is not None:
                        connection.close()

        self.server = _Server((bind, port), Handler)

    def connection(self):
        return http.client.HTTPConnection('127.0.0.1', self.upstream_port, timeout=3)

    def verify_upstream(self):
        connection = self.connection()
        try:
            connection.request('GET', '/health', headers={'Host': self.authority, 'Connection': 'close'})
            response = connection.getresponse()
            raw = response.read(4097)
            health = json.loads(raw)
            if (response.status != 200 or len(raw) > 4096 or not isinstance(health, dict)
                    or response.headers.get('Content-Type', '').split(';')[0] != 'application/json'
                    or health.get('smoke_token') != self.nonce):
                raise ValueError('The upstream did not prove the owned preview invocation.')
        finally:
            connection.close()

    def start(self):
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': .1}, daemon=True)
        self.thread.start()

    def probe(self):
        """Prove this bound gateway answers HTTP, not merely that its thread lives."""
        connection = http.client.HTTPConnection(self.bind_address, self.port, timeout=3)
        try:
            connection.request('GET', '/health', headers={'Host': self.authority, 'Connection': 'close'})
            response = connection.getresponse()
            raw = response.read(4097)
            if (response.status != 200 or len(raw) > 4096
                    or response.headers.get('Content-Type', '').split(';')[0] != 'application/json'
                    or json.loads(raw) != {'status': 'ok'}):
                raise ValueError('The participant gateway did not return its fixed health response.')
        except (OSError, ValueError, http.client.HTTPException) as error:
            observed = self.server.diagnostics() if self.server is not None else {}
            raise ValueError('Participant gateway HTTP check failed (' + type(error).__name__
                             + '); diagnostics=' + json.dumps(observed, separators=(',', ':'))) from None
        finally:
            connection.close()

    def stop(self):
        if self.server is None:
            return
        if self.thread is not None:
            self.server.shutdown()
        self.server.close_clients()
        self.server.server_close()
        if self.thread is not None:
            self.thread.join(timeout=5)
            if self.thread.is_alive():
                raise ValueError('Participant gateway cleanup could not be confirmed.')
        self.server = None

    def healthy(self):
        return self.thread is not None and self.thread.is_alive() and self.server is not None
