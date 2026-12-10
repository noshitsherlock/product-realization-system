#!/usr/bin/env python3
"""Independent actual-dashboard UI journey; all browser POSTs are intercepted."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import re
import sys
import time
import unittest
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from delivery.browser_toolkit import browser_root, toolkit_status
from delivery.work import WorkError, source_fingerprint
import test_guided_verification_independent as fixtures


def wait_js(page, expression, timeout=10):
    # Keep the actual dashboard CSP. Playwright's wait_for_function compiles a
    # Function inside the page; direct automation evaluation does not need it.
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        try:
            if page.evaluate('() => (' + expression + ')'): return
        except Exception as error:
            last = error
        time.sleep(.025)
    raise AssertionError(f'UI condition timed out: {expression}; {last}')


@unittest.skipUnless(toolkit_status()['available'], 'Managed browser toolkit unavailable in this interpreter.')
class GuidedFrontendIndependentTests(unittest.TestCase):
    def build(self):
        suite = fixtures.GuidedIndependentTests()
        case, host, event, receipt, owner, manager, record, helper = suite.build(dashboard=True)
        self.addCleanup(suite.doCleanups)
        case.server.dashboard.previews = manager
        initial = copy.deepcopy(case.detail())
        original_stop = manager.stop.side_effect
        saved = owner.save_draft(record['candidate'], suite.notes())
        manager.stop.side_effect = WorkError('Synthetic interrupted stop; no real process exists.')
        with self.assertRaises(WorkError): owner.finish(record['candidate'], saved['draft_hash'])
        frozen = copy.deepcopy(case.detail())
        manager.stop.side_effect = original_stop
        phone_notes = suite.notes(display_confirmed=False, display_observation='')
        phone_notes['details'].update(display_name='', viewing_distance='', palette_reference='',
                                      readable_qr=False, readable_link=False, readable_counts=False)
        owner.save_draft(record['candidate'], phone_notes)
        saved = owner.save_draft(record['candidate'], phone_notes)
        owner.finish(record['candidate'], saved['draft_hash'])
        phone = copy.deepcopy(case.detail())
        record.update(preview_id='synthetic-office-preview', status='ready')
        manager.active.return_value = True
        owner.save_draft(record['candidate'], suite.notes(phone_confirmed=False, display_confirmed=False))
        display_notes = suite.notes(phone_confirmed=False, phone_observation='')
        display_notes['details'].update(phone_opened_url=False, phone_swedish_entry=False)
        saved = owner.save_draft(record['candidate'], display_notes)
        owner.finish(record['candidate'], saved['draft_hash'])
        ready = copy.deepcopy(case.detail())
        # All underlying reports are explicit synthetic fixtures created before
        # browser testing. No browser action reaches the coordinator.
        return case, suite, initial, frozen, phone, ready

    def test_desktop_and_narrow_complete_guided_journey(self):
        from playwright.sync_api import sync_playwright
        installation = json.loads((browser_root() / 'installation.json').read_text())
        failures, checks = [], []
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=installation['executable'])
            for width in [1440, 320]:
                with self.subTest(width=width):
                    case, suite, initial, frozen, phone, ready = self.build()
                    source = source_fingerprint(case.target)
                    state_bytes = case.work.state_path.read_bytes()
                    role_calls = list(case.executor.calls)
                    cached_api = {path: case.request(path)[1] for path in [
                        '/api/projects', '/api/intakes', '/api/projects/project-1/runs',
                        '/api/projects/project-1/tasks']}
                    fixture = {'run': copy.deepcopy(initial), 'job': None, 'job_polls': 0,
                               'fail_save': False, 'hold_save': False, 'posts': [], 'external': []}
                    context = browser.new_context(viewport={'width': width, 'height': 900}, reduced_motion='reduce')
                    page = context.new_page()
                    page_errors = []
                    page.on('pageerror', lambda error: page_errors.append(str(error)))
                    prefix = '/api/projects/project-1/runs/feature-1'
                    def complete_save(body):
                        view = fixture['run']['guided_verification']
                        view.update(draft=copy.deepcopy(body['draft']), draft_hash='d' * 64,
                                    draft_context_current=True,
                                    can_finish=bool(body['draft'].get('actor') and
                                                    (body['draft'].get('phone_confirmed') or body['draft'].get('display_confirmed'))))
                    def route(request_route):
                        request = request_route.request
                        path = urlsplit(request.url).path
                        if urlsplit(request.url).hostname != '127.0.0.1':
                            fixture['external'].append(request.url); request_route.abort(); return
                        if request.method == 'POST':
                            body = request.post_data_json
                            fixture['posts'].append(copy.deepcopy(body))
                            action = body.get('action')
                            if action == 'save-test-draft' and fixture['fail_save']:
                                fixture['fail_save'] = False
                                request_route.fulfill(status=409, json={'error': 'Synthetic draft storage failure; notes kept.'}); return
                            if action == 'save-test-draft': complete_save(body)
                            fixture['job_polls'] = 0
                            fixture['job'] = {'id': 'synthetic-ui-job', 'project_id': 'project-1', 'run_id': 'feature-1',
                                              'action': action, 'status': 'running', 'error': None}
                            if action == 'continue-verified':
                                fixture['run'].update(status='running', phase='qa')
                            elif action == 'refresh-project-checks':
                                fixture['run'].update(status='running', phase='checks')
                            request_route.fulfill(status=202, json={'job': fixture['job']}); return
                        if path == prefix:
                            request_route.fulfill(status=200, json={'run': fixture['run']}); return
                        if path == '/api/job':
                            job = fixture['job']
                            if job and job['status'] == 'running' and job['action'] != 'continue-verified':
                                fixture['job_polls'] += 1
                                if not fixture['hold_save'] and fixture['job_polls'] >= 2:
                                    if job['action'] == 'finish-testing': fixture['run'] = copy.deepcopy(phone)
                                    elif job['action'] == 'refresh-project-checks':
                                        fixture['run'].update(status='blocked', phase='qa')
                                        fixture['run']['guided_verification']['project_checks'].update(needed=False, can_run=False)
                                        fixture['run']['quiz_verification']['can_prepare'] = True
                                        fixture['run']['verification_task']['can_run'] = False
                                    job['status'] = 'completed'
                            request_route.fulfill(status=200, json={'job': job}); return
                        if path in cached_api:
                            request_route.fulfill(status=200, json=cached_api[path]); return
                        request_route.continue_()
                    context.route('**/*', route)
                    def check(name, condition):
                        checks.append({'width': width, 'check': name, 'passed': bool(condition)})
                        if not condition: failures.append(f'{width}px: {name}')
                    try:
                        page.goto(case.server.launch_url)
                        wait_js(page, "typeof selectProject === 'function' && state.projects.length > 0")
                        page.evaluate("async () => { await selectProject('project-1'); await selectRun('feature-1'); }")
                        page.locator('.guided-verification').wait_for(state='visible')
                        page.locator('.guided-step').filter(has_text='Record your test').click()
                        actor = page.get_by_label('Your name for this test', exact=True)
                        notes = page.get_by_label('Phone-test notes (optional)', exact=True)
                        check('active phone URL is current and confirms only an active session', page.get_by_label('Current phone join link', exact=True).input_value()==fixtures.URL and page.get_by_role('checkbox', name=re.compile('I personally opened this exact link')).is_enabled())
                        fixture['hold_save'] = True
                        actor.fill('Synthetic independent observer')
                        wait_js(page, "state.refs.guided.saving === true")
                        actor.focus()
                        page.evaluate("async () => { await poll(); }")
                        check('actor remains editable and focused during draft autosave', actor.is_enabled() and actor.evaluate('(el) => document.activeElement === el'))
                        fixture['hold_save'] = False
                        wait_js(page, "state.refs.guided.saving === false && !state.refs.guided.dirty")
                        notes.fill('Synthetic UI fixture notes; no actual phone has been used by this automated browser.')
                        wait_js(page, "!state.refs.guided.dirty && !!state.refs.guided.draftHash")
                        notes.evaluate('(el) => { window.savedNotesNode=el; el.focus(); el.setSelectionRange(10,18); }')
                        page.evaluate("window.scrollTo(0, document.querySelector('.guided-record-form').getBoundingClientRect().top + window.scrollY - 120)")
                        before = notes.evaluate('(el) => ({top:el.getBoundingClientRect().top, y:window.scrollY, start:el.selectionStart,end:el.selectionEnd})')
                        page.evaluate("async () => { await poll(); }")
                        after = notes.evaluate('(el) => ({same:el===window.savedNotesNode,focus:document.activeElement===el,top:el.getBoundingClientRect().top,y:window.scrollY,start:el.selectionStart,end:el.selectionEnd})')
                        check('poll preserves input DOM focus selection and scroll', after['same'] and after['focus'] and after['start']==before['start'] and after['end']==before['end'] and abs(after['y']-before['y'])<=2 and abs(after['top']-before['top'])<=2)
                        artifacts = ROOT / '.git/operator-preflight/guided-test-verify-001'
                        artifacts.mkdir(parents=True, exist_ok=True)
                        page.screenshot(path=str(artifacts / f'independent-record-{width}.png'))
                        fixture['fail_save'] = True
                        text = 'Synthetic unsaved UI notes survive storage failure and an explicit retry.'
                        notes.fill(text)
                        wait_js(page, "!!state.refs.guided.failure")
                        page.evaluate("async () => { await poll(); }")
                        check('failed autosave retains editable notes and shows error', notes.input_value()==text and notes.is_enabled() and 'Synthetic draft storage failure' in page.locator('.guided-verification').inner_text())
                        page.get_by_role('button', name='Save draft', exact=True).click()
                        wait_js(page, "!state.refs.guided.dirty && !state.refs.guided.failure")
                        page.get_by_role('checkbox', name=re.compile('I personally opened this exact link')).check()
                        wait_js(page, "!state.refs.guided.dirty && state.refs.guided.run.guided_verification.can_finish")
                        finish = page.get_by_role('button', name='Finish testing and save observations', exact=True)
                        finish.click()
                        check('finish immediately acknowledges and disables duplicate action', finish.is_disabled() and bool(page.locator('.guided-status').inner_text()))
                        wait_js(page, "state.refs.guided.run.guided_verification.finish.status === 'completed'")
                        check('phone-only finish leaves office display and QA pending', not fixture['run']['guided_verification']['can_send_qa'] and 'projector-brand' in fixture['run']['guided_verification']['pending_checks'] and page.locator('.guided-saved-observation').filter(has_text='Phone test').is_visible() and page.evaluate('state.refs.guided.send.disabled') and any(post['action']=='finish-testing' for post in fixture['posts']) and not any(post['action']=='continue-verified' for post in fixture['posts']))
                        fixture['run'] = copy.deepcopy(frozen); fixture['job'] = None
                        page.evaluate("async () => { await poll(); }")
                        page.locator('.guided-step').filter(has_text='Record your test').click()
                        inline_failure = page.locator('.guided-finish-status')
                        check('frozen interrupted finish locks draft and offers inline error and retry', notes.is_disabled() and page.get_by_role('button', name=re.compile('Use (the )?current app palette as my reference')).is_disabled() and page.get_by_role('button', name='Retry finishing this test', exact=True).is_visible() and inline_failure.is_visible() and frozen['guided_verification']['finish']['error'] in inline_failure.inner_text())
                        fixture['run'] = copy.deepcopy(ready)
                        computer_report = 'Synthetic fixture: tested on my computer only; the intended office projector remains untested.'
                        for item in fixture['run']['guided_verification']['observations']['checks']:
                            if item['id'] == 'projector-brand': item['observation']['observation'] = computer_report
                        page.evaluate("async () => { await poll(); }")
                        page.locator('.guided-step').filter(has_text='Send to QA').click()
                        send = page.get_by_role('button', name='Send this version to QA', exact=True)
                        wait_js(page, '!state.refs.guided.pending && state.refs.guided.run.guided_verification.can_send_qa && !state.refs.guided.send.disabled')
                        review = page.locator('.guided-verification details').filter(has_text='Review your saved event observations')
                        check('saved computer-only report and intended-display requirement are visible before explicit QA', review.is_visible() and review.evaluate('(el)=>el.open') and computer_report in review.inner_text() and 'Reported by' in review.inner_text() and 'computer-only check leaves that event requirement outstanding' in review.inner_text() and page.get_by_role('heading', name='Independent QA review', exact=True).is_visible() and not any(post['action']=='continue-verified' for post in fixture['posts']))
                        check('QA readiness requires explicit separate action', send.is_enabled() and not any(post['action']=='continue-verified' for post in fixture['posts']))
                        send.click()
                        wait_js(page, "state.refs.guided.run.status === 'running'")
                        check('running QA shows real busy state and prevents repeat', 'Independent QA is working' in page.locator('.guided-status').inner_text() and not send.is_visible())
                        fixture['run'].update(status='awaiting_acceptance', phase='handoff')
                        fixture['run']['guided_verification']['can_save_draft'] = False
                        fixture['job']['status'] = 'completed'
                        page.evaluate("async () => { await poll(); }")
                        accept = page.locator('.guided-verification').get_by_role('button', name='Review and accept this candidate', exact=True)
                        check('candidate acceptance remains separate and unchecked', accept.is_visible() and accept.is_disabled() and not any(post['action']=='accept' for post in fixture['posts']))
                        check('observer name remains editable at candidate acceptance', actor.is_enabled())
                        page.evaluate('state.refs.guided.acceptConsent.checked = true')
                        fixture['run'].update(status='blocked', phase='qa', candidate='f' * 64)
                        fixture['run']['guided_verification'].update(candidate='f' * 64, stage='check', can_send_qa=False)
                        fixture['job'] = None
                        page.evaluate("async () => { await poll(); }")
                        check('candidate change clears acceptance and physical confirmations', page.evaluate('!state.refs.guided.acceptConsent.checked && !state.refs.guided.phoneConfirmed.checked && !state.refs.guided.displayConfirmed.checked'))
                        commands = case.work.load()['definition']['checks']
                        fixture['run']['guided_verification'].update(can_save_draft=True, stage='check',
                            project_checks={'needed':True, 'can_run':True, 'commands':commands,
                                            'reason':'Frozen check output changed after a synthetic filesystem remount.'},
                            technical={'ready':False, 'receipt_hash':None, 'reason':'Run fresh technical verification after project checks.'})
                        fixture['run']['verification_task'].update(configured=True, status='passed', can_continue=True,
                            can_record=True, can_run=True, candidate='f' * 64, id='jul-quiz-browser-v1')
                        fixture['run']['quiz_verification'] = {'can_prepare':False}
                        page.evaluate("async () => { await poll(); }")
                        wait_js(page, 'state.refs.guided.run.guided_verification.project_checks?.needed === true')
                        page.locator('.guided-step').filter(has_text='Check version').click()
                        refresh = page.get_by_role('button', name='Re-run approved project checks', exact=True)
                        check('stale project checks explain exact approved recovery without overflow', refresh.is_visible() and refresh.is_enabled() and ' '.join(commands[0]) in page.locator('.guided-verification').inner_text() and page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'))
                        controls = page.evaluate('''() => {
                          const refs = [state.refs.guided.technical, state.refs.hostCheck, state.refs.activityCheck];
                          for (const ref of refs) renderHostVerification(ref,state.detail);
                          return refs.flatMap(ref => Array.from(ref.controls.querySelectorAll('button'),button=>button.textContent));
                        }''')
                        check('guided task suppresses legacy QA controls across shared host rerenders', not any(re.search(r'continue.*QA|record.*verification', name, re.I) for name in controls))
                        refresh.click()
                        project_busy = 'Re-running' in page.locator('.guided-status').inner_text() and 'Independent QA is working' not in page.locator('.guided-status').inner_text()
                        wait_js(page, '!state.refs.guided.pending && state.refs.guided.run.guided_verification.project_checks.needed === false')
                        recovery_requests = [post for post in fixture['posts'] if post['action']=='refresh-project-checks']
                        check('explicit project recovery stops at fresh technical proof without QA', project_busy and recovery_requests == [{'action':'refresh-project-checks','candidate':'f' * 64,'actor':'Synthetic independent observer'}] and page.get_by_role('button', name='Prepare technical checks', exact=True).is_visible() and not fixture['run']['guided_verification']['technical']['ready'])
                        fixture['run']['guided_verification'].update(can_save_draft=True, stage='check')
                        fixture['run']['quiz_verification'] = {'failure_review': {'can_review': True, 'failure_hash': '1' * 64}}
                        page.evaluate("async () => { await poll(); }")
                        page.locator('.guided-step').filter(has_text='Check version').click()
                        diagnostic = page.get_by_role('button', name='Ask QA to review failed checks', exact=True)
                        consent = page.get_by_role('checkbox', name='Ask QA to review only this recorded technical failure.', exact=True)
                        check('failed-check diagnostic starts with separate unchecked consent', diagnostic.is_visible() and diagnostic.is_disabled() and not consent.is_checked())
                        actor.fill('')
                        consent.check()
                        diagnostic.click()
                        check('failed-check diagnostic requires an observer name', not any(post['action']=='review-quiz-failure' for post in fixture['posts']))
                        actor.fill('Synthetic independent observer')
                        fixture['run']['quiz_verification']['failure_review']['failure_hash'] = '2' * 64
                        page.evaluate("async () => { await poll(); }")
                        wait_js(page, 'state.refs.guided.diagnostic.dataset.hash === ' + json.dumps('2' * 64))
                        check('changed failed-check identity clears diagnostic consent', not consent.is_checked() and diagnostic.is_disabled())
                        consent.check()
                        diagnostic.click()
                        wait_js(page, '!state.refs.guided.pending')
                        requests = [post for post in fixture['posts'] if post['action']=='review-quiz-failure']
                        check('diagnostic request uses exact failure candidate and actor once', requests == [{'action':'review-quiz-failure', 'candidate':'f' * 64, 'failure_hash':'2' * 64, 'actor':'Synthetic independent observer'}])
                        current_failure = copy.deepcopy(frozen)
                        current_failure['guided_verification'].update(resume_finish=False, draft_context_current=True, can_finish=False)
                        fixture['run'] = current_failure; fixture['job'] = None
                        page.evaluate("async () => { await poll(); }")
                        wait_js(page, 'state.refs.guided.run.candidate !== ' + json.dumps('f' * 64))
                        page.locator('.guided-step').filter(has_text='Record your test').click()
                        inline = page.locator('.guided-finish-status')
                        expected_error = current_failure['guided_verification']['finish']['error']
                        check('current nonresumable failure shows actual error beside Finish', inline.is_visible() and expected_error in inline.inner_text() and 'Try the app' in inline.inner_text())
                        stale_failure = copy.deepcopy(current_failure)
                        stale_failure['guided_verification']['draft_context_current'] = False
                        stale_failure['guided_verification']['preview']['preview_id'] = 'synthetic-new-session-after-restart'
                        stale_failure['guided_verification']['current_draft_context'] = dict(
                            stale_failure['guided_verification'].get('current_draft_context') or {},
                            preview_id='synthetic-new-session-after-restart')
                        fixture['run'] = stale_failure
                        page.evaluate("async () => { await poll(); }")
                        wait_js(page, 'state.refs.guided.run.guided_verification.draft_context_current === false')
                        check('earlier session failure is historical without stale confirmations', 'earlier test session' in inline.inner_text().lower() and page.evaluate('state.refs.guided.error.hidden && !state.refs.guided.phoneConfirmed.checked && !state.refs.guided.displayConfirmed.checked'))
                        inactive = copy.deepcopy(initial)
                        inactive['guided_verification'].update(stage='try', resume_finish=False, can_finish=False)
                        inactive['guided_verification']['preview'].update(status='stopped', can_stop=False)
                        inactive['guided_verification']['preview']['lan'].update(status='disabled', participant_url=None)
                        fixture['run'] = inactive
                        page.evaluate("async () => { await poll(); }")
                        wait_js(page, 'state.refs.guided.run.guided_verification.preview.status === "stopped"')
                        page.locator('.guided-step').filter(has_text='Record your test').click()
                        previous_link = page.get_by_label('Previous phone link — not active for this session', exact=True)
                        check('inactive link explains fresh start and phone review while notes remain editable', previous_link.is_visible() and page.get_by_role('checkbox', name=re.compile('I personally opened this exact link')).is_disabled() and notes.is_enabled() and 'Start app' in page.locator('.guided-verification').inner_text() and 'Review phone access' in page.locator('.guided-verification').inner_text() and 'Enable phone testing' in page.locator('.guided-verification').inner_text())
                        check('no horizontal overflow or JavaScript exception', page.evaluate('document.documentElement.scrollWidth <= window.innerWidth') and not page_errors)
                        check('all external navigation blocked and no actual role or source mutation', not fixture['external'] and case.executor.calls==role_calls and source_fingerprint(case.target)==source and case.work.state_path.read_bytes()==state_bytes)
                    finally:
                        context.close()
            browser.close()
        print(json.dumps({'guided_frontend_checks': checks}, sort_keys=True))
        self.assertEqual(failures, [], '\n'.join(failures))


if __name__ == '__main__':
    if os.environ.get('DELIVERY_REQUIRE_BROWSER') == '1' and not toolkit_status()['available']:
        raise SystemExit('Managed Chromium is required for this CI browser gate; install it with delivery.browser_toolkit.install_browser().')
    unittest.main()
