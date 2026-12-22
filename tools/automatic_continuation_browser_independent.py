#!/usr/bin/env python3
"""Full dashboard automatic-continuation UI with owned synthetic runtime.

Actual reviewed helper execution and ordinary synthetic QA are used. No real
provider, native desktop, user's product or release action is involved.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from playwright.sync_api import sync_playwright,expect
from delivery.browser_toolkit import browser_root
import test_automatic_continuation_independent as fixtures
from test_blocked_run_recovery_independent import RecoveryIndependent

OUT=ROOT/'.git/operator-preflight/simple-board-automation-001/qa';OUT.mkdir(parents=True,exist_ok=True)
checks,errors,posts=[],[],[]

def check(condition,label):
    checks.append({'passed':bool(condition),'check':label});assert condition,label

with sync_playwright() as runtime:
    browser=runtime.chromium.launch(executable_path=json.loads((browser_root()/'installation.json').read_text())['executable'],headless=True)
    try:
        for width in (1440,320):
            owner=fixtures.AutomaticIndependent();http=RecoveryIndependent()
            case=owner.build(recipe=False)
            release = case.base / 'browser-helper-release'
            wait = ("import time\nout=Path(sys.argv[1])\n"
                    + "release=Path(" + repr(str(release)) + ")\n"
                    + "deadline=time.monotonic()+8\n"
                    + "while not release.exists():\n"
                    + "    if time.monotonic() >= deadline: raise TimeoutError('Owned browser fixture was not released')\n"
                    + "    time.sleep(.025)\n")
            case.helper.write_text(fixtures.HELPER.replace("out=Path(sys.argv[1])", wait))
            owner.register(case);http.attach(case)
            try:
                original_state=case.work.load();calls=list(case.executor.calls);source=original_state['expected_fingerprint']
                case.executor.overrides.pop('qa')
                context=browser.new_context(viewport={'width':width,'height':1000},reduced_motion='reduce' if width==320 else 'no-preference')
                context.add_init_script("localStorage.setItem('delivery.taskDetailView','full')")
                page=context.new_page();page.on('pageerror',lambda error:errors.append(str(error)))
                def observe(route):
                    if route.request.method=='POST':
                        body=route.request.post_data_json;posts.append(body)
                        if body.get('action') not in {'prepare-automatic-continuation','start-automatic-continuation','pause-automatic-continuation'}:
                            route.abort();raise AssertionError('Unexpected browser execution '+str(body))
                    route.continue_()
                context.route('**/api/**',observe)
                page.goto(case.server.launch_url)
                if width==320:page.locator('#project-picker').select_option('project-1')
                else:page.locator('#projects button').first.click()
                page.locator('.board-task').filter(has_text='Verify a synthetic host prerequisite').locator('.board-task-open').click()
                panel=page.locator('.automatic-continuation');expect(panel).to_be_visible()
                prepare=panel.get_by_role('button',name='Review automatic continuation',exact=True)
                expect(prepare).to_be_enabled()
                check(case.executor.calls==calls,f'{width}: opening automatic flow starts no role')
                prepare.click()
                start=panel.locator('form button[type=submit]')
                expect(start).to_be_visible();expect(start).to_be_disabled()
                actor=panel.get_by_label('Your name for automatic continuation',exact=True)
                actor.fill('Independent browser operator');expect(start).to_be_disabled()
                consent=panel.get_by_role('checkbox');consent.check();expect(start).to_be_enabled()
                check(case.executor.calls==calls and not (case.host.directory/'journal.json').exists(),f'{width}: reviewing and consent alone execute nothing')
                details=panel.locator('details');details.locator('summary').click()
                expect(details).to_contain_text(source)
                check('verify_then_qa' in details.inner_text(),f'{width}: exact review identifies finite helper and QA sequence')
                details.locator('summary').click()
                start.click()
                expect(start).to_be_disabled()
                pause=panel.get_by_role('button',name='Pause after current operation',exact=True)
                expect(pause).to_be_visible();expect(pause).to_be_enabled()
                check(page.locator('#job-notice').is_visible(),f'{width}: running work has immediate global feedback')
                if width==320:
                    with page.expect_response(lambda response: response.request.method == 'POST'
                            and response.request.post_data_json.get('action') == 'pause-automatic-continuation'):
                        pause.click()
                    expect(panel).to_contain_text('Pause requested')
                    release.write_text('Observed pause response; let the owned operation finish.\n')
                    expect(panel).to_contain_text('Paused for your next decision',timeout=15000)
                    check(case.executor.calls==calls,f'{width}: cooperative pause stops QA after current helper')
                    check(case.host.view()['can_continue'],f'{width}: pause keeps passing owned helper evidence')
                    page.screenshot(path=str(OUT/f'automatic-paused-{width}.png'),full_page=True)
                    prepare=panel.get_by_role('button',name='Review automatic continuation',exact=True);expect(prepare).to_be_enabled();prepare.click()
                    expect(start).to_be_visible();expect(consent).not_to_be_checked()
                    actor.fill('Independent browser operator');consent.check();start.click()
                else:
                    release.write_text('Observed active controls; let the owned operation finish.\n')
                expect(panel).to_contain_text('Approved sequence finished',timeout=20000)
                check(case.work.load()['status']=='awaiting_acceptance',f'{width}: sequence stops before candidate acceptance')
                check(case.executor.calls==calls+['qa'],f'{width}: exactly one ordinary QA role ran')
                check(len(list((case.host.directory/'attempts').iterdir()))==1,f'{width}: helper was not rerun or duplicated')
                check(case.work.load().get('acceptance') is None,f'{width}: browser automation never accepts or publishes')
                check(case.work.load()['definition']==original_state['definition'],f'{width}: original limits/scope/checks preserved')
                page.screenshot(path=str(OUT/f'automatic-completed-{width}.png'),full_page=True)
                before=list(case.executor.calls);page.reload()
                page.locator('.board-task').filter(has_text='Verify a synthetic host prerequisite').locator('.board-task-open').click()
                expect(page.get_by_text('Approved sequence finished',exact=True)).to_be_visible()
                check(case.executor.calls==before,f'{width}: page reload starts no additional work')
                context.close()
            finally:http.doCleanups();owner.doCleanups()
    finally:browser.close()
check(not errors,'no automatic-continuation dashboard JavaScript errors')
report={'status':'passed','checks':checks,'page_errors':errors,'browser_posts':posts,
        'limitation':'Full dashboard and actual owned helper subprocesses with synthetic QA roles. No live product/provider or physical-native evidence.'}
(OUT/'automatic-browser-results.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({'status':'passed','checks':len(checks),'widths':[1440,320],'errors':errors,'posts':len(posts)}))
