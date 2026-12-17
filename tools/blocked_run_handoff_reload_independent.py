#!/usr/bin/env python3
"""Focused saved local-review hydration and unsaved draft guard; zero real commits."""
from __future__ import annotations
import json,re,sys,types
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from playwright.sync_api import sync_playwright,expect
from delivery.browser_toolkit import browser_root
import test_accepted_handoff as handoff_fixture
import test_blocked_run_recovery_independent as contracts
EVIDENCE=ROOT/'.git/operator-preflight/blocked-run-recovery-001/qa';EVIDENCE.mkdir(parents=True,exist_ok=True)
helper=handoff_fixture.HandoffTests();helper.setUp();case=contracts.RecoveryIndependent();checks=[];posts=[];errors=[]
def check(value,label):
 checks.append({'check':label,'pass':bool(value)})
 if not value:raise AssertionError(label)
try:
 handoff=helper.accept(name='feature-1');review=helper.review(handoff)
 fixture=case.attach(types.SimpleNamespace(target=helper.target,work=handoff.work,executor=handoff.work.executor))
 before=handoff.work.state_path.read_bytes();calls=list(handoff.work.executor.calls);run_title=case.detail(fixture)['title']
 review_path=handoff.directory/'review.json';review_before=review_path.read_bytes()
 installation=json.loads((browser_root()/'installation.json').read_text())
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path=installation['executable'],headless=True)
  context=browser.new_context(viewport={'width':1440,'height':1000});page=context.new_page();page.on('pageerror',lambda error:errors.append(str(error)))
  page.on('request',lambda request:posts.append(request.post_data_json) if request.method=='POST' else None)
  try:
   page.goto(fixture.server.launch_url)
   def open_saved_run():
    summary=page.locator('summary').filter(has_text='Completed and closed work');expect(summary).to_be_visible()
    if summary.locator('..').get_attribute('open') is None:summary.click()
    page.get_by_role('button',name=re.compile('^'+re.escape(run_title))).first.click()
   open_saved_run();panel=page.locator('.accepted-handoff');expect(panel).to_be_visible()
   message=panel.get_by_label('Commit message',exact=True);name=panel.get_by_label('Commit author name',exact=True);email=panel.get_by_label('Commit author email',exact=True);create=panel.get_by_role('button',name='Create local commit',exact=True)
   expect(message).to_have_value('Save accepted version');expect(name).to_have_value('Reviewed Author');expect(email).to_have_value('reviewed@example.test');expect(create).to_be_enabled()
   check(True,'fresh page hydrates saved review metadata rather than title/default Git identity')
   page.screenshot(path=str(EVIDENCE/'handoff-saved-review-reload-1440.png'),full_page=True)
   if not name.is_visible():name.locator('xpath=ancestor::details[1]').locator('summary').click()
   message.fill('Unsaved independent commit-message draft');name.fill('Unsaved Independent Author');email.fill('unsaved@example.test');expect(create).to_be_disabled()
   page.wait_for_timeout(2800)
   expect(message).to_have_value('Unsaved independent commit-message draft');expect(name).to_have_value('Unsaved Independent Author');expect(email).to_have_value('unsaved@example.test');expect(create).to_be_disabled()
   check(True,'ordinary polling preserves unsaved fields and dirty-review commit guard')
   page.get_by_role('button',name='Overview',exact=True).first.click();open_saved_run()
   expect(panel.get_by_label('Commit message',exact=True)).to_have_value('Unsaved independent commit-message draft');expect(panel.get_by_role('button',name='Create local commit',exact=True)).to_be_disabled()
   check(True,'same-page navigation preserves draft precedence over stored review defaults')
   page.screenshot(path=str(EVIDENCE/'handoff-unsaved-draft-1440.png'),full_page=True)
   check(not posts,'review hydration and draft navigation send no mutation request');check(not errors,'no JavaScript page errors')
  finally:context.close();browser.close()
 check(handoff.work.state_path.read_bytes()==before,'original acceptance/coordinator state unchanged');check(review_path.read_bytes()==review_before,'stored exact review unchanged');check(not handoff.receipt_path.exists(),'no commit receipt created');check(not (helper.target/'.git/index').exists(),'real staging index absent');check(handoff.work.executor.calls==calls,'no model call dispatched')
finally:
 case.doCleanups();helper.doCleanups()
 (EVIDENCE/'handoff-reload-results.json').write_text(json.dumps({'evidence':'fixture roles; actual saved review/Git repository and Chromium; no commit submitted','checks':checks,'posts':posts,'page_errors':errors},indent=2))
print(json.dumps({'checks':len(checks),'passed':sum(c['pass'] for c in checks),'posts':len(posts),'page_errors':errors}))
