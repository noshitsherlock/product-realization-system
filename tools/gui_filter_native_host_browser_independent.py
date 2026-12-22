#!/usr/bin/env python3
"""Full dashboard native host-panel routing; synthetic owned helper, no actual product/AI."""
import copy,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from test_gui_filter_verification_independent import GuiFilterVerificationIndependent
from test_blocked_run_recovery_independent import RecoveryIndependent
from delivery.host_verification import HostVerification
from delivery.browser_toolkit import browser_root
from playwright.sync_api import sync_playwright,expect
OUT=ROOT/'.git/operator-preflight/gui-filter-automated-verification-001/qa';OUT.mkdir(parents=True,exist_ok=True)
checks=[];errors=[];posts=[]
def check(value,label):
 checks.append({'passed':bool(value),'check':label});assert value,label
owner=GuiFilterVerificationIndependent();http=RecoveryIndependent()
try:
 case=owner.build(executable_fixture=True);state,_,_=owner.repair(case);candidate=state['expected_fingerprint']
 review=case.service.prepare_verification(candidate);case.service.register_verification(candidate,review['review_hash'],'Independent synthetic registration reviewer')
 http.attach(case)
 def detail():
  status,body,_=case.request('/api/projects/project-1/runs/feature-1');assert status==200,body;return body['run']
 registered=detail();check(registered['verification_task']['can_run'],'real registered fixture projects explicit Run verification')
 before=owner.snapshot(case);host=HostVerification(case.work);recipe=host.view();host.reserve(recipe['recipe_hash'],candidate,'Independent synthetic fixture operator');result=host.perform();check(result['status']=='passed','synthetic owned helper passes; no actual native product execution')
 passed=detail();check(passed['verification_task']['can_continue'],'actual synthetic receipt projects separate Continue to QA')
 check(owner.snapshot(case)==before,'synthetic host run changes no source/state/QA/roles')
 with sync_playwright() as runtime:
  browser=runtime.chromium.launch(executable_path=json.loads((browser_root()/'installation.json').read_text())['executable'],headless=True)
  try:
   for width in (1440,320):
    projected=copy.deepcopy(registered);ctx=browser.new_context(viewport={'width':width,'height':1000});ctx.add_init_script("localStorage.setItem('delivery.projectView','overview');localStorage.setItem('delivery.taskDetailView','full')");page=ctx.new_page();page.on('pageerror',lambda error:errors.append(str(error)))
    def intercept(route):
     request=route.request
     if request.method=='POST':posts.append(request.post_data_json);route.fulfill(status=200,json={})
     elif request.url.split('?')[0].endswith('/api/projects/project-1/runs/feature-1'):route.fulfill(status=200,json={'run':projected})
     else:route.continue_()
    ctx.route('**/api/**',intercept);page.goto(case.server.launch_url);page.get_by_role('button',name='Open recommended task',exact=True).click()
    expect(page.get_by_role('heading',name='Verify remembered GUI filters',exact=True)).to_be_visible()
    page.evaluate('state.refs.hostCheck.panel.dataset.independentTest="native-host"')
    panel=page.locator('[data-independent-test=native-host]')
    expect(panel).to_be_visible();expect(panel.get_by_role('button',name='Run verification',exact=True)).to_be_visible();expect(panel.get_by_label('Your name for this verification record',exact=True)).to_be_visible()
    check(page.evaluate('state.refs.form.hidden && state.refs.qaRecovery.panel.hidden'),f'{width}: registered host shows Run+actor while generic resume/correction remain hidden')
    check(projected['recovery']['next']['target']=='host',f'{width}: registered primary guidance targets host panel')
    page.locator('.task-guidance .guidance-action').click();expect(panel).to_be_visible();check(page.evaluate('state.refs.hostCheck.panel.parentElement===state.refs.review && !state.refs.hostCheck.controls.hidden'),f'{width}: primary navigation reveals host controls in review rather than hidden legacy container')
    page.screenshot(path=str(OUT/f'native-host-registered-{width}.png'),full_page=True)
    # Exercise exact prior failure topology before polling dedicated-native state.
    page.evaluate('state.refs.qaRecovery.legacy.append(state.refs.hostCheck.panel);state.refs.hostCheck.controls.hidden=true;state.refs.hostCheck.actorLabel.hidden=true')
    page.evaluate('poll()');expect(panel).to_be_visible();expect(panel.get_by_role('button',name='Run verification',exact=True)).to_be_visible();expect(panel.get_by_label('Your name for this verification record',exact=True)).to_be_visible()
    check(page.evaluate('state.refs.hostCheck.panel.parentElement===state.refs.review'),f'{width}: native render restores host from prior legacy container')
    projected=copy.deepcopy(passed);page.evaluate('poll()');expect(panel.get_by_role('button',name='Continue to QA',exact=True)).to_be_visible()
    check(projected['recovery']['next']['target']=='host',f'{width}: passing receipt primary navigation targets results/QA host panel')
    page.locator('.task-guidance .guidance-action').click();expect(panel.get_by_role('button',name='Continue to QA',exact=True)).to_be_visible()
    check(page.evaluate('state.refs.form.hidden && state.refs.qaRecovery.panel.hidden'),f'{width}: passing host keeps explicit QA action reachable and generic forms absent')
    page.screenshot(path=str(OUT/f'native-host-passed-{width}.png'),full_page=True)
    check(not posts,f'{width}: navigation, render, restore and polling start no POST')
    ctx.close()
  finally:browser.close()
 check(not errors,'no dashboard browser JavaScript errors');check(owner.snapshot(case)==before,'all browser navigation preserves synthetic source/state/QA/role history')
 report={'status':'passed','checks':checks,'posts':posts,'page_errors':errors,'limitation':'Full real dashboard assets and temporary HTTP fixture; actual synthetic helper receipt. No actual product native check, no browser execution POST, no independent coordinator QA call.'}
 (OUT/'native-host-browser-results.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({'status':'passed','checks':len(checks),'posts':len(posts),'errors':errors}))
finally:http.doCleanups();owner.doCleanups()
