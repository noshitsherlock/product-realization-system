"""Fixed read-only Jul-quiz preview observations; no arbitrary browser instructions."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit, urljoin, parse_qsl
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler

from delivery.qr_observation import decode_png
from delivery.browser_toolkit import browser_root, toolkit_status
from delivery.work import WorkError


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise WorkError('Preview capture refuses redirects.')


def verify_owner(origin, ownership_hash):
    parts = urlsplit(origin)
    if parts.scheme != 'http' or parts.hostname != '127.0.0.1' or not parts.port or parts.username or parts.password:
        raise WorkError('Capture requires the exact owned loopback app.')
    opener = build_opener(ProxyHandler({}), NoRedirect())
    with opener.open(f'http://127.0.0.1:{parts.port}/health', timeout=3) as response:
        data = response.read(8193)
        if response.status != 200 or len(data) > 8192:
            raise WorkError('The owned app health identity is unavailable.')
        token = json.loads(data).get('smoke_token')
    if not isinstance(token, str) or hashlib.sha256(token.encode()).hexdigest() != ownership_hash:
        raise WorkError('The app no longer matches the owned preview process.')


def valid_qr_url(url, origin, expected):
    try:
        parsed = urlsplit(url)
        owned = urlsplit(origin)
        if (parsed.scheme != owned.scheme or parsed.netloc != owned.netloc or parsed.path != '/join-qr.png'
                or parsed.fragment or parsed.username or parsed.password):
            return False
        return not parsed.query or (parsed.query.startswith('url=') and parse_qsl(parsed.query, keep_blank_values=True, strict_parsing=True) == [('url', expected)])
    except (ValueError, TypeError):
        return False


def bounded_qr(url):
    opener = build_opener(ProxyHandler({}), NoRedirect())
    with opener.open(url, timeout=3) as response:
        png = response.read(1024 * 1024 + 1)
        if response.status != 200 or response.headers.get('Content-Type', '').split(';')[0] != 'image/png' or len(png) > 1024 * 1024:
            raise WorkError('The actual QR image is missing or exceeds its bound.')
    return png


def capture_preview(record, ownership_hash):
    """Return sanitized facts and public QR bytes, never cookies or user records."""
    origin = record['url'].rstrip('/')
    lan = record.get('lan')
    if not lan or record.get('review_interface') != 'jul-quiz-v1' or not record.get('network_enabled'):
        raise WorkError('Enable reviewed phone testing for this exact quiz preview before finishing.')
    expected = f"http://{lan['address']}:{lan['port']}/"
    if record.get('participant_url') != expected or record.get('host_url') != origin + '/host':
        raise WorkError('The owned preview links do not match its reviewed listener.')
    verify_owner(origin, ownership_hash)
    if not toolkit_status()['available']:
        raise WorkError('The managed browser toolkit is unavailable; no browser installation was started.')
    executable = json.loads((browser_root() / 'installation.json').read_text())['executable']
    from playwright.sync_api import sync_playwright
    allowed = {
        origin + '/host', origin + '/static/app.js', origin + '/static/style.css',
        origin + '/api/progress', origin + '/join-qr.png',
        expected, expected + 'static/app.js', expected + 'static/style.css',
        expected + 'api/progress', expected + 'api/participant', expected + 'join-qr.png',
    }
    forbidden = []
    observed_images = {}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=executable, headless=True, timeout=10000)
        try:
            context = browser.new_context(service_workers='block', accept_downloads=False)
            context.set_default_timeout(5000)

            def route(request_route):
                request = request_route.request
                qr_request = valid_qr_url(request.url, origin, expected)
                if request.method != 'GET' or (request.url not in allowed and not qr_request):
                    forbidden.append(request.method + ' ' + request.url)
                    request_route.abort()
                elif qr_request:
                    # Fetch the exact actual DOM URL, including its validated cache-buster.
                    png = bounded_qr(request.url)
                    if decode_png(png) != expected:
                        raise WorkError('Independent QR decoding does not match the actual phone URL.')
                    observed_images[request.url] = png
                    request_route.fulfill(status=200, content_type='image/png', body=png)
                else:
                    request_route.continue_()

            context.route('**/*', route)
            context.on('page', lambda page: page.on('dialog', lambda dialog: dialog.dismiss()))
            host = context.new_page()
            host.goto(origin + '/host', wait_until='networkidle', timeout=10000)
            host.locator('#join-link').wait_for(state='visible')
            text = host.locator('#join-link').inner_text().strip()
            href = host.locator('#join-link').get_attribute('href')
            if text != expected or href != expected:
                raise WorkError('The actual host text link does not match the reviewed phone URL.')
            image_source = host.locator('#join-qr').get_attribute('src')
            image_url = urljoin(origin + '/host', image_source or '')
            if not image_source or not valid_qr_url(image_url, origin, expected) or image_url not in observed_images or not host.locator('#join-qr').is_visible():
                raise WorkError('The host does not display the exact observed QR image.')
            png = observed_images[image_url]
            decoded = decode_png(png)
            guest = context.new_page()
            guest.set_viewport_size({'width': 320, 'height': 720})
            response = guest.goto(expected, wait_until='networkidle', timeout=10000)
            if not response or response.status != 200 or guest.url != expected:
                raise WorkError('The exact reviewed participant page was not observed.')
            label = guest.locator('label[for="guest-name"]').inner_text().strip()
            lang = guest.locator('html').get_attribute('lang')
            control = guest.locator('input#guest-name')
            if label != 'Ditt namn' or lang != 'sv' or not control.is_visible() or control.get_attribute('required') is None:
                raise WorkError('The participant page does not show the supported Swedish name-entry controls.')
            if forbidden:
                raise WorkError('The fixed observation encountered an unreviewed browser request.')
            facts = {'configured_url': expected, 'host_link_text': text, 'host_link_href': href,
                     'decoded_qr_url': decoded, 'participant_url': guest.url,
                     'participant_language': lang, 'participant_name_label': label,
                     'participant_native_name_input': True,
                     'attribution': 'machine_observed_owned_preview; not physical phone or projector proof'}
            context.close()
        finally:
            browser.close()
    verify_owner(origin, ownership_hash)
    return facts, png
