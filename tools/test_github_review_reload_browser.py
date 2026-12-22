#!/usr/bin/env python3
"""Persisted publication reviews in real HTTP/Chromium; fake GitHub, no push."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import threading
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from playwright.sync_api import sync_playwright,expect
from delivery.browser_toolkit import browser_root
from delivery.dashboard import DashboardServer
from delivery.github_handoff import GitHubHandoff
from delivery.work import source_fingerprint
import test_github_handoff as fixtures

OUT=ROOT/'.git/operator-preflight/github-review-reload-001/owner';OUT.mkdir(parents=True,exist_ok=True)
checks,errors=[],[]


def check(condition,label):
    checks.append({'passed':bool(condition),'check':label});print(json.dumps(checks[-1]),flush=True);assert condition,label


def run(browser,width):
    fixture=fixtures.GitHubHandoffTests();fixture.setUp();server=context=thread=None
    patch=mock.patch('delivery.dashboard.GitHubHandoff',lambda work:GitHubHandoff(work,fixture.adapter));patch.start()
    try:
        review=fixture.review(branch='factory/reload-reviewed',title='Exact reviewed publication title',body='Exact reviewed body.\nThe draft must survive navigation.',base='')
        check(fixture.handoff.view()['defaults']['branch']!=review['branch'],f'{width}: fixture review deliberately differs from generated defaults')
        before=(source_fingerprint(fixture.target),fixture.work.state_path.read_bytes(),fixture.handoff.review_path.read_bytes())
        server=DashboardServer({'Review fixture':fixture.target},port=0);server.daemon_threads=False
        thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.02},daemon=True);thread.start()
        context=browser.new_context(viewport={'width':width,'height':1000})
        page=context.new_page();posts=[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.on('request',lambda request:posts.append(request.url) if request.method=='POST' else None)
        def open_review():
            expect(page.locator('.board-task-open').first).to_be_visible(timeout=15000);page.locator('.board-task-open').first.click()
            mode=page.locator('.next-step-mode button');expect(mode).to_be_visible(timeout=15000)
            if mode.inner_text()=='Full details':mode.click()
            expect(page.locator('.github-draft')).to_be_visible(timeout=15000)
        def values():
            return {name:page.locator('.github-draft [name='+name+']').input_value() for name in ('upstream','push_repository','base','branch','title','body')}
        expected={'upstream':'team/project','push_repository':'team/project','base':'','branch':review['branch'],'title':review['title'],'body':review['body']}
        publish=lambda:page.locator('.github-confirm').get_by_role('button',name='Publish branch and open draft PR',exact=True)
        page.goto(server.launch_url);open_review()
        check(values()==expected,f'{width}: mount restores normalized exact saved review including requested empty base')
        check(publish().is_enabled(),f'{width}: unchanged saved review can be explicitly published without another review')
        page.reload();open_review()
        check(values()==expected and publish().is_enabled(),f'{width}: fresh page reload restores persisted review instead of defaults')
        branch=page.locator('.github-draft [name=branch]');branch.fill(review['branch']+'-edited')
        expect(publish()).to_be_disabled();page.wait_for_timeout(2800)
        check(branch.input_value()==review['branch']+'-edited' and branch.evaluate('(element)=>element===document.activeElement'),f'{width}: polling preserves explicit draft edits and input focus')
        check(publish().is_disabled(),f'{width}: dirty draft still requires a new exact review')
        page.get_by_role('button',name='Overview',exact=True).click();open_review()
        check(values()['branch']==review['branch']+'-edited' and publish().is_disabled(),f'{width}: back navigation preserves in-memory dirty draft over persisted review')
        page.locator('.github-draft [name=branch]').fill(review['branch']);expect(publish()).to_be_enabled()
        check(values()==expected,f'{width}: returning the exact reviewed fields restores the publication action')
        page.screenshot(path=str(OUT/f'restored-review-{width}.png'),full_page=True)
        check(not posts and not fixture.adapter.mutations,f'{width}: viewing/editing/restoring never publishes or submits a mutation')
        check(before==(source_fingerprint(fixture.target),fixture.work.state_path.read_bytes(),fixture.handoff.review_path.read_bytes()),f'{width}: source, run and persisted review are unchanged')
    finally:
        if context:context.close()
        if server:server.shutdown();server.server_close()
        if thread:thread.join(timeout=3)
        patch.stop();fixture.doCleanups()


def main():
    browser_root()
    with sync_playwright() as runtime:
        browser=runtime.chromium.launch(headless=True)
        try:
            for width in (1440,320):run(browser,width)
        finally:browser.close()
    check(not errors,'No dashboard JavaScript errors')
    (OUT/'results.json').write_text(json.dumps({'checks':checks,'page_errors':errors,'boundary':'Actual read-only HTTP/browser with disposable accepted Git fixture and fake GitHub; no publication.'},indent=2)+'\n')


if __name__=='__main__':main()
