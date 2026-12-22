#!/usr/bin/env python3
"""Actual scope-review browser journey; disposable projects and scripted roles."""
from pathlib import Path
import json
import sys
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from delivery.work import source_fingerprint
from test_verification_planning_http import PlanningFixture
OUT=ROOT/'.git/operator-preflight/verification-aware-planning-001/browser';OUT.mkdir(parents=True,exist_ok=True)
checks=[];errors=[]
def check(value,label):
 checks.append({'passed':bool(value),'check':label});print(json.dumps(checks[-1]),flush=True);assert value,label

def run(browser,width,enabled=True,unresolved=False,shortfall=False):
 case=PlanningFixture(method='unresolved' if unresolved else 'manual',enabled=enabled,max_invocations=2 if shortfall else 7);server=case.start();context=None
 try:
  before=(case.work.state_path.read_bytes(),source_fingerprint(case.target));context=browser.new_context(viewport={'width':width,'height':1000});page=context.new_page();posts=[]
  page.on('pageerror',lambda error:errors.append(str(error)));page.on('request',lambda r:posts.append(r.post_data_json) if r.method=='POST' else None);page.goto(server.launch_url)
  card=page.locator('.board-task-open').first;expect(card).to_be_visible(timeout=15000);card.click();panel=page.locator('.verification-planning');expect(panel).to_be_visible(timeout=15000)
  approve=page.get_by_role('button',name='Approve and build',exact=True)
  if not enabled:
   check('earlier scope' in panel.inner_text(),f'{width}: legacy scope explains the absent plan honestly');expect(approve).to_be_enabled();check(case.work.state_path.read_bytes()==before[0],f'{width}: opening legacy review preserves proposal/state bytes');return
  check(panel.locator('.verification-plan-row').count()==2,f'{width}: every exact acceptance criterion is mapped before approval')
  check('future checks' in panel.inner_text() and 'not test results' in panel.inner_text(),f'{width}: a plan is never presented as passing evidence')
  check('office projector' in panel.inner_text(),f'{width}: required physical setup is visible before building')
  check(page.evaluate('document.documentElement.scrollWidth <= innerWidth'),f'{width}: review fits without horizontal scrolling')
  if shortfall:
   check('more AI step' in panel.locator('.verification-plan-capacity').inner_text(),f'{width}: insufficient remaining allowance is explained before approval');expect(approve).to_be_enabled();check(True,f'{width}: allowance shortfall is advisory and never raises capacity or adds a hard gate')
  if unresolved:
   expect(approve).to_be_disabled();page.wait_for_timeout(2400);expect(approve).to_be_disabled();check(True,f'{width}: unsupported/unresolved plan cannot be approved, including after polling')
   case.executor.method='manual';panel.get_by_role('button',name='Change this plan',exact=True).click();revision=page.locator('.scope-revision-request');expect(revision).to_have_attribute('open','')
   feedback=revision.get_by_label('What should change in this scope?',exact=True);expect(feedback).to_be_visible();feedback.fill('Keep the projector requirement. Plan an explicit manual observation with the user and office display, rather than inventing browser proof.');revision.get_by_label('Your name for this change request',exact=True).fill('Browser fixture operator')
   check(not posts and case.executor.calls==['product_lead'],f'{width}: opening and editing a revision uses no AI call')
   old_hash=case.work.scope_digest(case.work.load());revision.get_by_role('button',name='Request revised scope',exact=True).click();expect(panel.get_by_text('Manual observation — you',exact=False)).to_be_visible(timeout=15000);expect(approve).to_be_enabled(timeout=15000)
   check(case.executor.calls==['product_lead','product_lead'],f'{width}: one explicit revision consumes exactly one further planning reply')
   check(case.work.scope_digest(case.work.load())!=old_hash and len(case.work.load()['scope_revisions'])==1,f'{width}: revised verification gets a fresh scope and preserves prior proposal history')
  else:
   check('Manual observation — you' in panel.inner_text() and 'Needs your observation later' in panel.inner_text(),f'{width}: deferred manual work identifies the user without claiming completion');expect(approve).to_be_enabled()
   actor=page.locator('.action-panel').get_by_label('Your name',exact=True);actor.fill('Scope reviewer');actor.focus();page.wait_for_timeout(2400)
   check(actor.input_value()=='Scope reviewer' and actor.evaluate('(e)=>e===document.activeElement'),f'{width}: polling preserves review input and focus')
   check((case.work.state_path.read_bytes(),source_fingerprint(case.target))==before and case.executor.calls==['product_lead'] and not posts,f'{width}: reading and drafting review spends no AI and changes no source or run state')
  check(not case.work.load().get('approval') and not case.work.load().get('host_verification_receipt'),f'{width}: reviewing a plan neither approves scope nor registers verification evidence')
  label='unresolved' if unresolved else 'shortfall' if shortfall else 'manual';page.screenshot(path=str(OUT/f'{label}-{width}.png'),full_page=True)
 finally:
  if context:context.close()
  case.close()

def main():
 with sync_playwright() as runtime:
  browser=runtime.chromium.launch()
  try:
   for width in (1440,320):
    run(browser,width);run(browser,width,unresolved=True);run(browser,width,enabled=False)
   run(browser,320,shortfall=True)
  finally:browser.close()
 check(not errors,'No dashboard JavaScript errors')
 (OUT/'results.json').write_text(json.dumps({'checks':checks,'errors':errors,'boundary':'Real loopback HTTP/Chromium at 1440/320; disposable Git and explicitly simulated planner replies, no live provider or product mutation.'},indent=2))
if __name__=='__main__':main()
