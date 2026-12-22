#!/usr/bin/env python3
"""Actual Chromium on isolated fixture-role recovery; never a real AI/human claim."""
from __future__ import annotations
import copy,json,re,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from playwright.sync_api import sync_playwright,expect
from delivery.browser_toolkit import browser_root
import test_blocked_run_recovery_independent as fixtures
EVIDENCE=ROOT/'.git/operator-preflight/blocked-run-recovery-001/qa';EVIDENCE.mkdir(parents=True,exist_ok=True)
RESULT_NAME='browser-delivery-results.json' if '--delivery-only' in sys.argv else 'browser-results.json'
results=[];errors=[]
def check(value,label):
 results.append({'check':label,'pass':bool(value)})
 if not value:raise AssertionError(label)
installation=json.loads((browser_root()/'installation.json').read_text())
with sync_playwright() as p:
 browser=p.chromium.launch(executable_path=installation['executable'],headless=True)
 try:
  for width in (() if '--delivery-only' in sys.argv else (1440,390,320)):
   case=fixtures.RecoveryIndependent();c=case.build(limit=4)
   c.executor.overrides['qa']=dict(copy.deepcopy(fixtures.LOW_QA),verdict='accept')
   context=browser.new_context(viewport={'width':width,'height':1000},reduced_motion='reduce');context.add_init_script("localStorage.setItem('delivery.projectView','overview');localStorage.setItem('delivery.taskDetailView','full')");page=context.new_page();page.on('pageerror',lambda error:errors.append(str(error)));posts=[];page.on('request',lambda request:posts.append(request.post_data_json) if request.method=='POST' and '/runs/' in request.url else None)
   try:
    page.goto(c.server.launch_url);page.get_by_role('button',name='Open recommended task',exact=True).click()
    brief=page.locator('.task-guidance');panel=page.locator('.qa-disposition');expect(panel).to_be_visible()
    check('What is kept' in brief.inner_text(),f'{width}: preserved work visible');check('What happens next' in brief.inner_text(),f'{width}: one next-step explanation')
    check(page.get_by_role('button',name='Resume',exact=True).count()==0,f'{width}: competing generic resume is hidden');page.screenshot(path=str(EVIDENCE/f'low-capacity-{width}.png'),full_page=True)
    (EVIDENCE/f'initial-visible-{width}.json').write_text(json.dumps({'buttons':page.get_by_role('button').all_text_contents(),'labels':page.get_by_role('textbox').count(),'resume_visible':page.get_by_role('button',name='Resume',exact=True).count()>0},indent=2))
    panel.get_by_label('Your name for this decision',exact=True).fill('Synthetic independent browser operator')
    before=len(c.executor.calls);panel.get_by_role('button',name='Prepare exact QA allowance review',exact=True).dblclick()
    approve_capacity=panel.get_by_role('button',name='Approve one QA step',exact=True);expect(approve_capacity).to_be_visible(timeout=10000)
    check(len(c.executor.calls)==before,f'{width}: preparing allowance spends no AI');check(sum(x.get('action')=='prepare-qa-disposition-capacity' for x in posts)==1,f'{width}: native double click submits one allowance review')
    panel.get_by_role('checkbox',name='Approve exactly one additional QA step. Repair rounds stay unchanged.',exact=True).check();approve_capacity.click()
    prepare=panel.get_by_role('button',name='Prepare limitation review',exact=True);expect(prepare).to_be_enabled(timeout=10000)
    check(c.work.effective_limits(c.work.load())['max_invocations']==5,f'{width}: reviewed allowance adds exactly one QA step')
    check(len(c.executor.calls)==before,f'{width}: allowance approval starts no AI')
    fields=panel.locator('textarea');check(fields.count()==2,f'{width}: each exact finding has a reason')
    for i in range(fields.count()):fields.nth(i).fill(f'Synthetic explicit reason {i+1}: limitation remains; no claimed fix, conformance or performance guarantee.')
    original=fields.nth(0).input_value();page.wait_for_timeout(2800);check(fields.nth(0).input_value()==original,f'{width}: polling preserves reason drafts')
    prepare.click();record=panel.get_by_role('button',name='Record limitation and require QA',exact=True);expect(record).to_be_visible(timeout=10000)
    consent=panel.get_by_role('checkbox',name='Record these exact reasons for this version. This does not accept the software or skip QA.',exact=True)
    consent.check();fields=panel.locator('textarea');fields.nth(0).fill(original+' Revised.');expect(record).to_be_disabled();check(not consent.is_checked(),f'{width}: edited prepared reasons invalidate consent')
    prepare.click();expect(record).to_be_enabled(timeout=10000);consent.check();page.wait_for_timeout(2800);check(consent.is_checked(),f'{width}: polling preserves same-review consent')
    page.screenshot(path=str(EVIDENCE/f'low-review-{width}.png'),full_page=True)
    record.click();expect(panel.get_by_role('status')).to_contain_text(re.compile(r'Continue.*independent QA'),timeout=10000)
    check(len(c.executor.calls)==before,f'{width}: limitation approval starts no QA or acceptance');check(not c.work.load().get('acceptance'),f'{width}: no implicit acceptance')
    resume=page.get_by_role('button',name='Continue to independent QA',exact=True);expect(resume).to_be_visible();form=page.locator('form').filter(has=resume)
    textboxes=form.get_by_role('textbox');check(textboxes.count()==0,f'{width}: fresh QA needs no generic prerequisite explanation');resume.click()
    page.get_by_role('button',name='Review candidate',exact=True).wait_for(timeout=10000)
    expect(panel.get_by_role('status')).to_contain_text('QA history');expect(panel.get_by_label('Your name for this decision',exact=True)).not_to_be_visible();check(True,f'{width}: recorded limitation history no longer asks to run QA or edit attribution');check(c.work.load()['status']=='awaiting_acceptance',f'{width}: explicit fresh fixture QA completes candidate');check(len(c.executor.calls)==before+1,f'{width}: exactly one fresh QA step spent')
    check(page.evaluate('document.documentElement.scrollWidth <= innerWidth'),f'{width}: no document horizontal overflow')
    page.screenshot(path=str(EVIDENCE/f'qa-passed-{width}.png'),full_page=True)
   finally:
    (EVIDENCE/f'checkpoint-{width}.json').write_text(json.dumps({'run':case.detail(c),'state_status':c.work.load()['status'],'state_reason':c.work.load()['reason'],'calls':c.executor.calls,'visible':page.locator('body').inner_text()},indent=2))
    page.screenshot(path=str(EVIDENCE/f'checkpoint-{width}.png'),full_page=True)
    context.close();case.doCleanups()
  # Fresh accepted fixture proves acceptance does not imply source publication/deployment.
  accepted_case=fixtures.RecoveryIndependent();accepted=accepted_case.build()
  context=browser.new_context(viewport={'width':1440,'height':1000});context.add_init_script("localStorage.setItem('delivery.projectView','overview');localStorage.setItem('delivery.taskDetailView','full')");page=context.new_page();page.on('pageerror',lambda error:errors.append(str(error)))
  try:
   run=accepted_case.prepare(accepted)
   accepted_case.action(accepted,{'action':'approve-qa-disposition','candidate':run['candidate'],'review_hash':run['qa_disposition']['review']['review_hash'],'actor':'Synthetic fixture decision operator'})
   accepted.executor.overrides['qa']=dict(copy.deepcopy(fixtures.LOW_QA),verdict='accept')
   final=accepted.work.resume();accepted.work.accept(final['expected_fingerprint'],'Synthetic fixture acceptance operator')
   page.goto(accepted.server.launch_url);page.locator('summary').filter(has_text='Completed and closed work').click();page.get_by_role('button',name=re.compile(r'^Build one feature\.')).first.click()
   records=page.locator('.task-guidance .delivery-record');expect(records).to_be_visible(timeout=10000)
   check(records.locator('dt').all_text_contents()==['Accepted','Committed','Pushed','Deployed'],'accepted UI names four distinct delivery states')
   states=records.locator('dd').all_text_contents();check(states==['Recorded','Not recorded','Not recorded','Not recorded'],'accepted UI does not claim commit, push or deployment')
   page.screenshot(path=str(EVIDENCE/'accepted-delivery-1440.png'),full_page=True)
   check(page.evaluate('document.documentElement.scrollWidth <= innerWidth'),'accepted1440: no horizontal overflow')
   for width in (390,320):
    page.set_viewport_size({'width':width,'height':1000})
    check(records.locator('dt').all_text_contents()==['Accepted','Committed','Pushed','Deployed'],f'accepted{width}: four delivery labels remain visible')
    check(records.locator('dd').all_text_contents()==['Recorded','Not recorded','Not recorded','Not recorded'],f'accepted{width}: acceptance does not imply publication')
    check(page.evaluate('document.documentElement.scrollWidth <= innerWidth'),f'accepted{width}: no horizontal overflow')
    page.screenshot(path=str(EVIDENCE/f'accepted-delivery-{width}.png'),full_page=True)
  finally:context.close();accepted_case.doCleanups()
 finally:browser.close();(EVIDENCE/RESULT_NAME).write_text(json.dumps({'role_evidence':'deterministic fixture roles; actual coordinator/checks/browser','checks':results,'page_errors':errors},indent=2))
check(not errors,'no JavaScript page errors')
(EVIDENCE/RESULT_NAME).write_text(json.dumps({'role_evidence':'deterministic fixture roles; actual coordinator/checks/browser','checks':results,'page_errors':errors},indent=2))
print(json.dumps({'checks':len(results),'passed':sum(x['pass'] for x in results),'page_errors':errors}))
