#!/usr/bin/env python3
"""Focused native generic-web evidence routing; owned fixture roles, zero model calls."""
from __future__ import annotations
import copy,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from playwright.sync_api import sync_playwright,expect
from delivery.browser_toolkit import browser_root
import test_blocked_run_recovery_independent as contracts
EVIDENCE=ROOT/'.git/operator-preflight/blocked-run-recovery-001/qa';EVIDENCE.mkdir(parents=True,exist_ok=True)
case=contracts.RecoveryIndependent();fixture=case.generic_browser_blocked();checks=[];errors=[];posts=[]
def check(value,label):
 checks.append({'check':label,'pass':bool(value)})
 if not value:raise AssertionError(label)
try:
 before=fixture.work.state_path.read_bytes();calls=list(fixture.executor.calls);run=case.detail(fixture)
 check(run['presentation']['guidance']['target']=='browser','actual HTTP view routes generic missing observations to browser')
 check(all(item['returncode']==0 for item in fixture.work.load()['check_results']),'actual fixed technical checks already passed')
 installation=json.loads((browser_root()/'installation.json').read_text())
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path=installation['executable'],headless=True)
  context=browser.new_context(viewport={'width':1440,'height':1000});context.add_init_script("localStorage.setItem('delivery.projectView','overview');localStorage.setItem('delivery.taskDetailView','full')");page=context.new_page();page.on('pageerror',lambda error:errors.append(str(error)))
  page.on('request',lambda request:posts.append(request.post_data_json) if request.method=='POST' else None)
  try:
   for variant in ['normal','technical-pass-view','passed-receipt-view']:
    if variant in ['technical-pass-view','passed-receipt-view']:
     # Frontend-only contradictory legacy metadata fixture. The authoritative
     # server action still says browser; this must not hide that visible form.
     projected=copy.deepcopy(run);projected['verification_task']=dict(projected.get('verification_task') or {},status='passed')
     if variant=='passed-receipt-view':
      projected['browser_verification'].update(status='passed',can_prepare=False)
      projected['qa_recovery']['stage']='verification'
      projected['verification_task'].update(configured=True,can_continue=True,can_resume=True,candidate=run['candidate'],receipt_hash='f'*64)
      projected['presentation']['guidance']['target']='host'
      projected['recovery']['next'].update(target='host',label='Review QA continuation')
     context.unroute('**/api/projects/project-1/runs/feature-1')
     context.route('**/api/projects/project-1/runs/feature-1',lambda route:route.fulfill(status=200,json={'run':projected}))
    page.goto(fixture.server.launch_url);page.reload();page.get_by_role('button',name='Open recommended task',exact=True).click()
    if variant!='passed-receipt-view':
     plan=page.get_by_role('button',name='Prepare browser check',exact=True);expect(plan).to_be_visible(timeout=10000)
     check(plan.is_enabled(),variant+': prepare browser plan is reachable and enabled')
     page.locator('.task-guidance .guidance-action').click()
     expect(plan).to_be_visible();check(True,variant+': recommended action opens the actual browser panel')
    else:
     expect(page.locator('.task-guidance .guidance-action')).to_contain_text('Review QA continuation')
     check(True,variant+': passed receipt routes to host continuation')
    visible=page.locator('body').inner_text().lower()
    check('forefront' not in visible and 'projector' not in visible,variant+': no unrelated theme/projector instructions')
    check(page.get_by_role('heading',name='Your event checks',exact=True).count()==0,variant+': no event phone/projector panel')
    check('phone and join url' not in visible,variant+': no Jul-quiz phone requirement')
    page.screenshot(path=str(EVIDENCE/f'generic-browser-{variant}-1440.png'),full_page=True)
   check(not posts,'navigation starts no planning/model request')
   check(not errors,'no JavaScript page errors')
  finally:context.close();browser.close()
 check(fixture.work.state_path.read_bytes()==before,'guidance/navigation preserve protected state')
 check(fixture.executor.calls==calls,'guidance/navigation spend no model calls')
finally:
 case.doCleanups()
 (EVIDENCE/'generic-browser-native-results.json').write_text(json.dumps({'evidence':'fixture roles; actual fixed checks, HTTP projection and Chromium; simulated technical-pass metadata and passed-receipt continuation in later read-only views','checks':checks,'page_errors':errors,'posts':posts},indent=2))
print(json.dumps({'checks':len(checks),'passed':sum(c['pass'] for c in checks),'page_errors':errors,'posts':len(posts)}))
