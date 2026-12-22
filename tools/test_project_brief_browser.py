#!/usr/bin/env python3
"""Read-only project brief through actual HTTP/Chromium; synthetic setup roles."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from playwright.sync_api import sync_playwright, expect
from delivery.browser_toolkit import browser_root
from delivery.dashboard import DashboardServer
from delivery.work import Coordinator, source_fingerprint
import test_project_setup as setup_fixture
import test_work_coordinator as fixture

OUT = ROOT / '.git/operator-preflight/project-brief-001/owner'
OUT.mkdir(parents=True, exist_ok=True)
checks, errors = [], []


def check(condition, label):
    checks.append({'passed': bool(condition), 'check': label})
    print(json.dumps(checks[-1]), flush=True)
    assert condition, label


def run(browser, width):
    setup = setup_fixture.ProjectSetupTests(); setup.setUp()
    imported = fixture.CoordinatorTests(); imported.setUp()
    server = context = thread = None
    try:
        fields = dict(setup_fixture.FIELDS, name='Brief fixture',
                      problem='Keep the actual idea readable. <script>throw new Error("must remain literal")</script>',
                      users='A reader returning after several tasks.', feature='The original first useful feature, before later tasks.')
        draft = setup.store.save(fields); review = setup.store.review(draft['id'])
        setup.store.approve(review['id'],review['setup_hash'],'Synthetic setup operator')
        created = setup.store.perform(review['id'],setup.executor)
        target = setup.workspace / fields['slug']; work = Coordinator(target,'first-feature')
        setup.store.register_projects({'Imported fixture':imported.target})
        before = (source_fingerprint(target),work.state_path.read_bytes(),source_fingerprint(imported.target),
                  (setup.store.intakes/(created['id']+'.json')).read_bytes(),list(setup.executors[target].calls))
        server = DashboardServer({},port=0,factory_store=setup.store,executor_factory=lambda path:setup.executors.get(path,imported.executor))
        server.daemon_threads=False
        thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.02},daemon=True);thread.start()
        context=browser.new_context(viewport={'width':width,'height':1000},reduced_motion='reduce' if width==320 else 'no-preference')
        page=context.new_page();posts=[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.on('request',lambda request:posts.append(request.url) if request.method=='POST' else None)
        page.goto(server.launch_url)
        def choose(project):
            if width==320:page.get_by_label('Choose project',exact=True).select_option(project)
            else:page.locator('#projects [data-project="'+project+'"]').click()
        choose('project-1')
        page.locator('.board-task-open').first.click()
        approve=page.get_by_role('button',name='Approve and build',exact=True)
        expect(approve).to_be_visible(timeout=15000)
        form=approve.locator('xpath=ancestor::form');actor=form.locator('input[name=actor]');actor.fill('Brief reader')
        toggle=page.get_by_role('button',name='Project brief',exact=True);toggle.click()
        panel=page.locator('#project-brief-panel');expect(panel).to_be_visible()
        text=panel.inner_text()
        check(all(value in text for value in fields.values() if value!=fields['slug']),f'{width}: exact saved name/problem/users/first feature shown')
        check('Original setup' in text and 'Original project idea' in text,f'{width}: original idea and setup are labelled separately from current task')
        check(panel.locator('script').count()==0 and '<script>' in text,f'{width}: saved idea renders as literal text')
        check(actor.input_value()=='Brief reader' and approve.is_visible(),f'{width}: opening brief preserves selected task and typed actor')
        expect(toggle).to_be_focused();scroll=page.evaluate('window.scrollY')
        page.wait_for_timeout(2800)
        check(panel.is_visible() and toggle.get_attribute('aria-expanded')=='true' and toggle.evaluate('(element)=>element===document.activeElement'),f'{width}: polling preserves disclosure and focus')
        check(abs(page.evaluate('window.scrollY')-scroll)<2,f'{width}: polling does not jump or scroll the brief')
        page.screenshot(path=str(OUT/f'project-brief-{width}.png'),full_page=True)
        toggle.click();expect(panel).to_be_hidden();check(actor.input_value()=='Brief reader',f'{width}: closing brief preserves current action fields')
        choose('project-2');toggle.click();expect(panel).to_be_visible()
        check('No original project idea is saved' in panel.inner_text() and fields['problem'] not in panel.inner_text(),f'{width}: imported project has honest no-idea state without previous-project content')
        choose('project-1');toggle.click();expect(panel).to_be_visible()
        check(fields['problem'] in panel.inner_text() and 'No original project idea is saved' not in panel.inner_text(),f'{width}: returning project uses only its own saved brief')
        page.get_by_role('button',name='New project',exact=True).click();expect(panel).to_be_hidden()
        check(not posts,f'{width}: brief reading/switching starts no mutation or AI request')
        after=(source_fingerprint(target),work.state_path.read_bytes(),source_fingerprint(imported.target),
               (setup.store.intakes/(created['id']+'.json')).read_bytes(),list(setup.executors[target].calls))
        check(after==before,f'{width}: product sources, run state, intake and role counts remain unchanged')
        check(page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'),f'{width}: no horizontal page overflow')
    finally:
        if context:context.close()
        if server:server.shutdown();server.server_close()
        if thread:thread.join(timeout=3)
        imported.doCleanups();setup.doCleanups()


def main():
    browser_root()
    with sync_playwright() as runtime:
        browser=runtime.chromium.launch(headless=True)
        try:
            for width in (1440,320):run(browser,width)
        finally:browser.close()
    check(not errors,'No dashboard JavaScript errors')
    (OUT/'results.json').write_text(json.dumps({'checks':checks,'page_errors':errors,'boundary':'Synthetic-role setup with actual read-only HTTP/browser observations; no real product/run/remote mutations.'},indent=2)+'\n')


if __name__=='__main__':main()
