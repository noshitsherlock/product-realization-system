"""Independent actual-Chromium native activation observations.

Synthetic, self-contained documents only. No provider, app repository, server,
native clipboard, receipt, acceptance or remote mutation is involved.
"""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote

from playwright.sync_api import sync_playwright, expect

from adapters.web.runner import ACTIVATION_OBSERVER, activation_snapshot, activation_delta, case_evidence
from delivery.browser_toolkit import browser_root
from delivery.qa_evidence import _bounded


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / '.git/operator-preflight/browser-activation-001/qa'
CHECKS = []
ERRORS = []


def check(condition, label):
    CHECKS.append({'passed': bool(condition), 'check': label})
    print(json.dumps(CHECKS[-1]), flush=True)
    assert condition, label


def fixture_html(duplicate=False):
    extra = '''reset.addEventListener('keydown', event => {
      if (event.key === 'Enter' || event.key === ' ') reset.click();
    });''' if duplicate else ''
    return '''<!doctype html><meta charset="utf-8"><title>Activation fixture</title>
      <button id="reset" type="button">Reset</button><output id="count">0</output>
      <script>
      const reset = document.getElementById('reset');
      reset.addEventListener('click', () => document.getElementById('count').textContent = '0');
      ''' + extra + '</script>'


def observations(browser, width, duplicate):
    context = browser.new_context(viewport={'width': width, 'height': 800})
    context.add_init_script(ACTIVATION_OBSERVER)
    try:
        page = context.new_page()
        page.on('pageerror', lambda error: ERRORS.append(str(error)))
        page.goto('data:text/html,' + quote(fixture_html(duplicate)))
        reset = page.get_by_role('button', name='Reset', exact=True)
        reset.focus()
        seen = []
        for key in ('Enter', 'Space'):
            before = activation_snapshot(page)
            page.keyboard.press(key)
            delta = activation_delta(before, activation_snapshot(page), key)
            expect(page.locator('#count')).to_have_text('0')
            wanted = 2 if duplicate else 1
            check(delta.get('complete') is True and delta.get('click_count') == wanted
                  and delta.get('trusted_click_count') == 1
                  and delta.get('synthetic_click_count') == int(duplicate),
                  f'{width}/{"duplicate" if duplicate else "normal"}/{key}: actual events distinguish multiplicity despite identical displayed zero')
            check(len(delta['events']) == wanted and all(event['target']['id'] == 'reset' for event in delta['events']),
                  f'{width}/{"duplicate" if duplicate else "normal"}/{key}: events retain exact observed button identity')
            seen.append(delta)
        return seen
    finally:
        context.close()


def unavailable_intervals(browser):
    context = browser.new_context()
    context.add_init_script(ACTIVATION_OBSERVER)
    try:
        page = context.new_page()
        page.on('pageerror', lambda error: ERRORS.append(str(error)))
        page.goto('data:text/html,' + quote(fixture_html()))
        before = activation_snapshot(page)
        page.goto('data:text/html,' + quote(fixture_html() + '<p>new document</p>'))
        check(activation_delta(before, activation_snapshot(page), 'Enter')['complete'] is False,
              'Document navigation cannot be treated as a measured activation interval')
        page.evaluate("() => {for (let index=0; index<130; index++) document.getElementById('reset').click();}")
        before = activation_snapshot(page)
        page.get_by_role('button', name='Reset', exact=True).focus()
        page.keyboard.press('Enter')
        after = activation_snapshot(page)
        check(after['total'] == 131 and len(after['events']) == 128,
              'Actual event capture stays bounded while preserving total count')
        check(activation_delta(before, after, 'Enter')['complete'] is False,
              'Exhausted event buffer cannot report a complete single-activation observation')
    finally:
        context.close()
    plain = browser.new_context()
    try:
        page = plain.new_page()
        page.goto('data:text/html,' + quote(fixture_html()))
        check(activation_snapshot(page) is None and activation_delta(None, None, 'Enter')['complete'] is False,
              'Absent observer remains unavailable rather than becoming zero or one click')
    finally:
        plain.close()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    facts = []
    with sync_playwright() as runtime:
        executable = json.loads((browser_root() / 'installation.json').read_text())['executable']
        browser = runtime.chromium.launch(executable_path=executable, headless=True)
        try:
            for width in (1440, 320):
                for duplicate in (False, True):
                    seen = observations(browser, width, duplicate)
                    view = {'name': 'desktop' if width == 1440 else 'narrow',
                            'metrics': {'reset': {'keyboard_activation': seen}}}
                    evidence = case_evidence('reset', [view], True)
                    wanted = 2 if duplicate else 1
                    check(f'Enter:{wanted}(native=1,script={int(duplicate)},complete=True)' in evidence
                          and f'Space:{wanted}(native=1,script={int(duplicate)},complete=True)' in evidence,
                          f'{width}/{"duplicate" if duplicate else "normal"}: real count and synthetic duplicate survive compact report context')
                    facts.extend({'viewport': view['name'], 'case_id': 'duplicate' if duplicate else 'normal',
                                  'observation': delta} for delta in seen)
            unavailable_intervals(browser)
        finally:
            browser.close()
    excerpt = _bounded({'native_activation_observations': facts,
                        'coverage': ['unrelated ' * 10000], 'observations': ['unrelated ' * 10000]})
    check(excerpt['text'].startswith('native_activation_observations:') and '"synthetic_click_count": 1' in excerpt['text']
          and '"click_count": 2' in excerpt['text'] and excerpt['truncated'],
          'Bounded QA context preserves actual duplicate-activation facts before oversized unrelated sections')
    check(not ERRORS, 'No JavaScript errors in actual normal/duplicate observer documents')
    (OUT / 'results.json').write_text(json.dumps({'checks': CHECKS, 'observations': facts, 'errors': ERRORS,
        'boundary': 'Real Chromium events on synthetic documents, not product acceptance or live provider evidence.'}, indent=2) + '\n')


if __name__ == '__main__':
    main()
