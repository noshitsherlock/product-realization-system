#!/usr/bin/env python3
"""Read an informational PR review in Chromium; fake GitHub, synthetic roles."""
import json
from pathlib import Path
import sys
import threading
from unittest import mock
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from playwright.sync_api import sync_playwright,expect
from delivery.browser_toolkit import browser_root
from delivery.dashboard import DashboardServer
from delivery.pr_feedback import PRFeedback
from delivery.work import source_fingerprint
import test_pr_feedback as fixtures

OUT=ROOT/'.git/operator-preflight/pr-informational-review-001/owner';OUT.mkdir(parents=True,exist_ok=True)
checks,errors=[],[]
def check(condition,label):
    checks.append({'passed':bool(condition),'check':label});print(json.dumps(checks[-1]),flush=True);assert condition,label

def run(browser,width):
    case=fixtures.PRFeedbackTests();case.setUp();server=context=thread=None
    patch=mock.patch('delivery.dashboard.PRFeedback',lambda work:PRFeedback(work,case.adapter));patch.start()
    try:
        marker='AUTOMATED-INFO-FIXTURE <script>throw new Error("must remain literal")</script>'
        review=case.informational(body=marker)
        before=(source_fingerprint(case.target),case.work.state_path.read_bytes())
        server=DashboardServer({'Feedback fixture':case.target},port=0);server.daemon_threads=False
        thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.02},daemon=True);thread.start()
        context=browser.new_context(viewport={'width':width,'height':1000});page=context.new_page();posts=[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.on('request',lambda request:posts.append(request.post_data_json) if request.method=='POST' else None)
        page.goto(server.launch_url)
        delivery=page.get_by_role('button',name='Delivery & GitHub',exact=True);expect(delivery).to_be_enabled(timeout=15000);delivery.click()
        record=page.locator('.delivery-record').first;expect(record).to_be_visible(timeout=15000);record.click()
        page.locator('#delivery-tab-status').click()
        panel=page.locator('.pr-feedback');button=panel.get_by_role('button',name='Read PR feedback',exact=True)
        expect(button).to_be_enabled(timeout=15000);button.click()
        expect(panel.get_by_role('heading',name='PR feedback · informational',exact=True)).to_be_visible(timeout=15000)
        expect(button).to_be_enabled(timeout=15000)
        panel.locator('.feedback-evidence > summary').click()
        item=panel.locator('.informational-review');expect(item).to_be_visible()
        check(marker in item.inner_text() and item.locator('script').count()==0,f'{width}: exact review body is visible literal text')
        check(review['author']['login'] in item.inner_text() and review['commit']['oid'][:12] in item.inner_text(),f'{width}: actual author/current commit attribution retained')
        check(item.get_by_role('link',name='View informational review',exact=True).get_attribute('href')==review['url'],f'{width}: original review source link retained')
        check(not panel.get_by_role('button',name='Plan a fix',exact=True).is_visible(),f'{width}: informational-only feedback asks for no task fields or fix action')
        check(len(posts)==1 and posts[0]['action']=='collect-pr-feedback' and len(case.adapter.calls)==1,f'{width}: one explicit read uses one existing feedback query and no mutation/model action')
        check(before==(source_fingerprint(case.target),case.work.state_path.read_bytes()),f'{width}: source and accepted run stay unchanged')
        page.screenshot(path=str(OUT/f'informational-review-{width}.png'),full_page=True)
    finally:
        if context:context.close()
        if server:server.shutdown();server.server_close()
        if thread:thread.join(timeout=3)
        patch.stop();case.doCleanups()

def main():
    browser_root()
    with sync_playwright() as runtime:
        browser=runtime.chromium.launch(headless=True)
        try:
            for width in (1440,320):run(browser,width)
        finally:browser.close()
    check(not errors,'No dashboard JavaScript errors')
    (OUT/'results.json').write_text(json.dumps({'checks':checks,'page_errors':errors,'boundary':'Fake GitHub with actual explicit dashboard read and synthetic-role accepted fixture; no real publication or provider work.'},indent=2)+'\n')

if __name__=='__main__':main()
