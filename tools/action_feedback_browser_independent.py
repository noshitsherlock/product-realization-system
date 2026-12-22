#!/usr/bin/env python3
"""Local manual delayed-response UI proof; no backend mutation/model/download.

Real fixture Git/checks/HTTP/Chromium supply the page. Every POST is held and
answered by this isolated browser context; no request reaches a backend worker.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from playwright.sync_api import sync_playwright, expect
from delivery.browser_toolkit import browser_root
from test_check_prerequisites_independent import CheckPrerequisitesIndependent

EVIDENCE = ROOT / '.git/operator-preflight/action-feedback-001/qa'
EVIDENCE.mkdir(parents=True, exist_ok=True)
checks, posts, page_errors, helpers = [], [], [], []


def check(condition, label):
    checks.append(dict(check=label, passed=bool(condition)))
    if not condition:
        raise AssertionError(label)


def pump_until(page, predicate, label, timeout=6500):
    deadline = time.monotonic() + timeout / 1000
    while time.monotonic() < deadline:
        if predicate():
            return
        page.wait_for_timeout(25)
    raise AssertionError(label)


try:
    installation = json.loads((browser_root() / 'installation.json').read_text())
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(executable_path=installation['executable'], headless=True)
        try:
            for width, motion in ((1440, 'no-preference'), (320, 'reduce')):
                helper = CheckPrerequisitesIndependent()
                helpers.append(helper)
                fixture = helper.attach(helper.build(legacy=True))
                state = fixture.work.load()
                fixture.service.review(state['expected_fingerprint'])
                before = helper.snapshot(fixture)
                projected = copy.deepcopy(helper.detail(fixture))
                current = dict(job=None, hold_idle=False, held_idle=[], held_posts=[], requests=[])
                context = browser.new_context(viewport=dict(width=width, height=1000), reduced_motion=motion)
                context.add_init_script("localStorage.setItem('delivery.projectView','overview');localStorage.setItem('delivery.taskDetailView','full')")
                page = context.new_page()
                page.on('pageerror', lambda error: page_errors.append(str(error)))

                def intercept(route):
                    request = route.request
                    path = urlsplit(request.url).path
                    if request.method == 'POST':
                        current['requests'].append(dict(path=path, body=request.post_data_json))
                        current['held_posts'].append(route)
                        return
                    if path == '/api/job':
                        if current['hold_idle']:
                            current['hold_idle'] = False
                            current['held_idle'].append(route)
                        else:
                            route.fulfill(status=200, json=dict(job=current['job']))
                    elif path == '/api/projects/project-1/runs/cache-fixture':
                        route.fulfill(status=200, json=dict(run=projected))
                    else:
                        route.continue_()

                context.route('**/api/**', intercept)
                try:
                    page.goto(fixture.server.launch_url)

                    def open_run():
                        page.get_by_role('button', name='Overview', exact=True).first.click()
                        page.get_by_role('button', name='Open recommended task', exact=True).click()
                        page.locator('.task-guidance .guidance-action').click()

                    # Preserve a valid local draft to exercise conflicting form
                    # submission through Enter while a different request waits.
                    page.get_by_role('button', name='Add task', exact=True).click()
                    page.get_by_label('Task title', exact=True).fill('Unsaved independent feedback draft')
                    page.get_by_label('What problem should this solve?', exact=True).fill('Synthetic valid draft; never save it.')
                    page.get_by_label('What should be possible afterward?', exact=True).fill('No mutation while another request is pending.')
                    expect(page.get_by_role('button', name='Save task', exact=True)).to_be_enabled()
                    open_run()
                    panel = page.get_by_role('heading', name='Restore missing build dependencies', exact=True).locator('..')
                    actor = panel.get_by_label('Your name for this recovery', exact=True)
                    consent = panel.get_by_role('checkbox')
                    download = panel.locator('form.handoff-confirm button[type=button]')
                    retry = panel.locator('form.handoff-confirm button[type=submit]')
                    notice = page.locator('#job-notice')
                    expect(download).to_be_disabled()
                    actor.fill('')
                    actor.press('Enter')
                    check(not current['requests'], f'{width}: invalid actor does not send a request or enter busy state')
                    check(panel.get_attribute('aria-busy') != 'true' and not notice.is_visible(),
                          f'{width}: invalid form creates no false global or section working state')
                    actor.fill('Independent delayed-response reviewer')
                    expect(download).to_be_disabled()
                    consent.check()
                    expect(download).to_be_enabled()
                    check(not current['requests'], f'{width}: navigation/draft/consent alone submit no mutation')

                    current['hold_idle'] = True
                    page.get_by_role('button', name='Refresh', exact=True).click()
                    pump_until(page, lambda: bool(current['held_idle']), 'No pre-mutation idle poll was captured.')
                    geometry = download.evaluate('(element) => ({width:element.offsetWidth, height:element.offsetHeight})')
                    download.click()
                    pump_until(page, lambda: len(current['held_posts']) == 1, 'Download request was not intercepted.')
                    expect(download).to_be_disabled()
                    expect(retry).to_be_disabled()
                    expect(download).to_have_attribute('data-working', 'true')
                    expect(download).to_have_attribute('aria-busy', 'true')
                    expect(panel).to_have_attribute('aria-busy', 'true')
                    expect(download).to_contain_text('Starting download')
                    expect(notice).to_be_visible()
                    check('request' in notice.inner_text().lower(), f'{width}: global pre-acknowledgement state says requesting rather than observed execution')
                    check(notice.get_attribute('aria-live') == 'polite' or notice.get_attribute('role') == 'status', f'{width}: global feedback has polite status semantics')
                    size = download.evaluate('(element) => ({width:element.offsetWidth, height:element.offsetHeight})')
                    check(abs(size['height'] - geometry['height']) < 2 and size['width'] >= geometry['width'] - 2,
                          f'{width}: pending label/spinner avoids disruptive button shrink or height change')
                    if motion == 'reduce':
                        animation = download.evaluate('(element) => getComputedStyle(element, "::before").animationName')
                        check(animation == 'none', f'{width}: reduced motion retains textual busy feedback without spinning')
                    else:
                        check(download.evaluate('(element) => getComputedStyle(element, "::before").content') != 'none',
                              f'{width}: pending button exposes visible spinner decoration')
                    page.screenshot(path=str(EVIDENCE / f'delayed-download-{width}.png'), full_page=True)
                    activity_tab = page.get_by_role('tab', name='Activity', exact=True)
                    expect(activity_tab).to_be_enabled()
                    activity_tab.click()
                    expect(activity_tab).to_have_attribute('aria-selected', 'true')
                    page.get_by_role('tab', name='Overview', exact=True).click()
                    check(len(current['requests']) == 1, f'{width}: activity navigation remains available and starts no additional work')

                    # Disabled recovery controls and valid competing form Enter
                    # must not produce another request before acknowledgement.
                    download.click(force=True)
                    retry.click(force=True)
                    page.get_by_role('button', name='Add task', exact=True).click()
                    expect(page.get_by_label('Task title', exact=True)).to_have_value('Unsaved independent feedback draft')
                    expect(page.get_by_role('button', name='Save task', exact=True)).to_be_disabled()
                    page.get_by_label('Task title', exact=True).press('Enter')
                    page.wait_for_timeout(150)
                    check(len(current['requests']) == 1, f'{width}: duplicate/conflicting controls and valid draft Enter produce one POST')
                    check(notice.is_visible(), f'{width}: pending global feedback survives read-only navigation')
                    open_run()
                    expect(download).to_be_disabled()
                    expect(download).to_contain_text('Starting download')
                    check(True, f'{width}: pending ownership survives navigation back to the recovery')

                    panel.evaluate('''element => {
                      window.__feedbackIdleSamples = [];
                      window.__feedbackObserver = new MutationObserver(() => {
                        if (!element.isConnected) return;
                        const button = element.querySelector('form.handoff-confirm button[type=submit]');
                        window.__feedbackIdleSamples.push({enabled: !button.disabled, busy: element.getAttribute('aria-busy')});
                      });
                      window.__feedbackObserver.observe(element, {subtree:true, attributes:true, attributeFilter:['disabled','aria-busy']});
                    }''')
                    current['job'] = dict(id='synthetic-download-job', project_id='project-1', run_id='cache-fixture',
                        action='restore-check-prerequisites', status='running', started_at='2026-12-21T00:00:00+00:00', error=None)
                    current['held_posts'][0].fulfill(status=202, json=dict(job=current['job']))
                    expect(download).to_contain_text('Downloading')
                    expect(download).to_be_disabled()
                    current['held_idle'][0].fulfill(status=200, json=dict(job=None))
                    page.wait_for_timeout(150)
                    expect(download).to_be_disabled()
                    expect(retry).to_be_disabled()
                    expect(panel).to_have_attribute('aria-busy', 'true')
                    samples = panel.evaluate('() => { window.__feedbackObserver.disconnect(); return window.__feedbackIdleSamples; }')
                    check(all(not item['enabled'] and item['busy'] == 'true' for item in samples),
                          f'{width}: acknowledgement and stale pre-mutation idle poll never unlock known running work')
                    check('download' in notice.inner_text().lower(), f'{width}: acknowledged job has named download feedback')

                    projected['check_prerequisites'].update(status='restored', can_prepare=False, can_restore=False,
                        reason='Synthetic observed completion; no actual download occurred.')
                    current['job'] = dict(current['job'], status='completed', finished_at='2026-12-21T00:00:01+00:00')
                    expect(download).to_be_hidden(timeout=6500)
                    actor.fill('Independent delayed-response reviewer')
                    expect(retry).to_be_enabled()
                    check(True, f'{width}: observed completion ends working feedback and enables separate check retry')

                    # A second action, Retry, uses the same pre-acknowledgement
                    # ownership. Refusal and transport failure never auto-replay.
                    current['job'] = None
                    retry.click()
                    pump_until(page, lambda: len(current['held_posts']) == 2, 'Retry request was not intercepted.')
                    expect(retry).to_contain_text('Requesting checks')
                    expect(retry).to_have_attribute('aria-busy', 'true')
                    expect(panel).to_have_attribute('aria-busy', 'true')
                    current['held_posts'][1].fulfill(status=409, json=dict(error='Synthetic exact-check refusal; inspect the saved review.'))
                    expect(panel.locator('.form-error')).to_contain_text('Synthetic exact-check refusal')
                    expect(retry).to_be_enabled()
                    expect(panel).to_have_attribute('aria-busy', 'false')
                    expect(actor).to_have_value('Independent delayed-response reviewer')
                    page.wait_for_timeout(2800)
                    check(len(current['requests']) == 2, f'{width}: HTTP failure restores controls/draft without automatic replay')
                    retry.click()
                    pump_until(page, lambda: len(current['held_posts']) == 3, 'Transport-failure fixture request was not intercepted.')
                    current['held_posts'][2].abort('failed')
                    expect(panel.locator('.form-error')).to_be_visible()
                    error_text = panel.locator('.form-error').inner_text().lower()
                    check('did not start' not in error_text and 'no work was started' not in error_text,
                          f'{width}: transport failure does not invent a not-started result')
                    page.wait_for_timeout(2800)
                    check(len(current['requests']) == 3, f'{width}: transport error submits no automatic retry')
                    check(page.evaluate('document.documentElement.scrollWidth <= innerWidth'), f'{width}: feedback and error layout have no horizontal overflow')
                    page.screenshot(path=str(EVIDENCE / f'action-error-{width}.png'), full_page=True)
                    check(helper.snapshot(fixture) == before, f'{width}: browser response fixtures preserve actual coordinator/source/attempts')
                    check([item['body'].get('action') for item in current['requests']] == [
                        'restore-check-prerequisites', 'retry-prerequisite-checks', 'retry-prerequisite-checks'],
                        f'{width}: exactly three deliberate intercepted requests; zero server workers')
                finally:
                    posts.extend(current['requests'])
                    context.close()
        finally:
            browser.close()
    check(not page_errors, 'No JavaScript page errors')
finally:
    for helper in reversed(helpers):
        helper.doCleanups()
    (EVIDENCE / 'browser-results.json').write_text(json.dumps(dict(
        evidence='Synthetic role/check fixture and actual local Chromium/HTTP. All POSTs intercepted and delayed in isolated context; no backend mutation/download/check/AI call. Job and stale-poll responses are explicit view fixtures.',
        checks=checks, requests=posts, page_errors=page_errors), indent=2))

print(json.dumps(dict(checks=len(checks), passed=sum(item['passed'] for item in checks),
    deliberate_intercepted_posts=len(posts), backend_mutations=0, downloads=0, model_calls=0, page_errors=page_errors)))
