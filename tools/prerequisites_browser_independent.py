#!/usr/bin/env python3
"""Local manual desktop/narrow cache recovery UI; fixture roles, no download/model.

Only prepare-review is submitted. Busy, changed-review and interrupted views are
explicit read-only HTTP response fixtures; they never grant backend authority.
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from playwright.sync_api import sync_playwright, expect
from delivery.browser_toolkit import browser_root
from test_check_prerequisites_independent import CheckPrerequisitesIndependent

EVIDENCE = ROOT / '.git/operator-preflight/check-prerequisite-recovery-001/qa'
EVIDENCE.mkdir(parents=True, exist_ok=True)
checks, posts, errors, helpers = [], [], [], []


def check(condition, label):
    checks.append(dict(check=label, passed=bool(condition)))
    if not condition:
        raise AssertionError(label)


try:
    installation = json.loads((browser_root() / 'installation.json').read_text())
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(executable_path=installation['executable'], headless=True)
        try:
            for width in (1440, 320):
                helper = CheckPrerequisitesIndependent()
                helpers.append(helper)
                fixture = helper.attach(helper.build(legacy=True))
                before = helper.snapshot(fixture)
                run = helper.detail(fixture)
                context = browser.new_context(viewport=dict(width=width, height=1000))
                context.add_init_script("localStorage.setItem('delivery.projectView','overview');localStorage.setItem('delivery.taskDetailView','full')")
                page = context.new_page()
                local_posts = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.on('request', lambda request: local_posts.append(request.post_data_json) if request.method == 'POST' else None)
                try:
                    page.goto(fixture.server.launch_url)
                    page.get_by_role('button', name='Open recommended task', exact=True).click()
                    expect(page.locator('.task-guidance .guidance-action')).to_contain_text('missing dependencies')
                    page.locator('.task-guidance .guidance-action').click()
                    panel = page.get_by_role('heading', name='Restore missing build dependencies', exact=True).locator('..')
                    expect(panel).to_be_visible()
                    check(not local_posts, f'{width}: navigation opens dependency review without mutation')
                    check('Review capacity' not in page.locator('.task-guidance').inner_text(), f'{width}: missing cache takes priority over allowance review')
                    visible_text = page.locator('body').inner_text()
                    check('AI allowance reached' not in visible_text and 'Approved calls used up' not in visible_text,
                          f'{width}: queue and optional closure do not falsely claim remaining AI calls are exhausted')
                    check(re.search(r'\b2\s+(?:(?:AI\s+)?steps?(?:\(s\))?\s+)?(?:left|remain)', page.locator('body').inner_text()), f'{width}: two remaining AI steps are visible')
                    prepare = panel.get_by_role('button', name='Review missing dependencies', exact=True)
                    prepare.click()
                    download = panel.get_by_role('button', name='Download reviewed dependencies', exact=True)
                    expect(download).to_be_visible()
                    expect(download).to_be_disabled()
                    actor = panel.get_by_label('Your name for this recovery', exact=True)
                    consent = panel.get_by_role('checkbox')
                    actor.fill('Independent synthetic recovery reviewer')
                    expect(download).to_be_disabled()
                    consent.check()
                    expect(download).to_be_enabled()
                    check(True, f'{width}: exact review requires named operator and download consent')
                    page.wait_for_timeout(2800)
                    expect(actor).to_have_value('Independent synthetic recovery reviewer')
                    expect(consent).to_be_checked()
                    expect(download).to_be_enabled()
                    check(True, f'{width}: ordinary polling retains actor and same-review consent')
                    check(helper.snapshot(fixture) == before, f'{width}: preparing review preserves source and coordinator state')
                    check(len(local_posts) == 1 and local_posts[0]['action'] == 'prepare-check-prerequisites', f'{width}: only review preparation was submitted')
                    check(page.evaluate('document.documentElement.scrollWidth <= innerWidth'), f'{width}: no horizontal overflow')
                    page.screenshot(path=str(EVIDENCE / f'cache-review-{width}.png'), full_page=True)

                    projected = copy.deepcopy(helper.detail(fixture))
                    job = None
                    context.route('**/api/projects/project-1/runs/cache-fixture', lambda route: route.fulfill(status=200, json=dict(run=projected)))
                    context.route('**/api/job', lambda route: route.fulfill(status=200, json=dict(job=job)))
                    job = dict(id='synthetic-busy-view', action='restore-check-prerequisites', status='running',
                               project_id='project-1', run_id='cache-fixture', started_at='2026-12-21T00:00:00+00:00', error=None)
                    expect(download).to_be_disabled(timeout=6000)
                    expect(panel.get_by_role('button', name='Retry approved checks', exact=True)).to_be_disabled()
                    expect(actor).to_be_disabled()
                    expect(panel.locator('.recovery-status')).to_contain_text('Please wait')
                    check(True, f'{width}: observed busy operation disables duplicate download/retry and names current work')
                    job = None
                    expect(download).to_be_enabled(timeout=6000)
                    projected['check_prerequisites']['review']['review_hash'] = 'b' * 64
                    expect(consent).not_to_be_checked(timeout=6000)
                    expect(download).to_be_disabled()
                    expect(actor).to_have_value('Independent synthetic recovery reviewer')
                    check(True, f'{width}: changed exact review clears consent while preserving operator draft')

                    projected['check_prerequisites'].update(status='interrupted', can_prepare=False, can_restore=False,
                        can_retry=False, reason='An unfinished cache operation needs inspection; it is not replayed automatically.')
                    expect(panel).to_contain_text('unfinished cache operation', timeout=6000)
                    expect(download).to_be_disabled()
                    expect(panel.get_by_role('button', name='Retry approved checks', exact=True)).to_be_disabled()
                    check(True, f'{width}: interrupted view remains visibly stopped without replay controls')
                    check(len(local_posts) == 1, f'{width}: polling and simulated recovery states submit no extra action')
                    page.screenshot(path=str(EVIDENCE / f'cache-interrupted-{width}.png'), full_page=True)
                    check(helper.snapshot(fixture) == before, f'{width}: all native navigation leaves actual fixture state and source unchanged')
                finally:
                    posts.extend(local_posts)
                    context.close()
        finally:
            browser.close()
    check(not errors, 'No JavaScript page errors')
finally:
    for helper in reversed(helpers):
        helper.doCleanups()
    (EVIDENCE / 'browser-results.json').write_text(json.dumps(dict(
        evidence='Synthetic role reports, real temporary Git/coordinator/checks/HTTP/Chromium. Only exact-review preparation submitted; no Cargo fetch, real provider, check retry or download. Busy/change/interruption are read-only response fixtures.',
        checks=checks, posts=posts, page_errors=errors), indent=2))

print(json.dumps(dict(checks=len(checks), passed=sum(item['passed'] for item in checks),
                     review_posts=len(posts), downloads=0, model_calls=0, page_errors=errors)))
