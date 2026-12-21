#!/usr/bin/env python3
"""Independent isolated Chromium component checks; no backend/provider/native work."""
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from playwright.sync_api import sync_playwright,expect
from delivery.browser_toolkit import browser_root
OUT=ROOT/'.git/operator-preflight/gui-filter-automated-verification-001/qa'
OUT.mkdir(parents=True,exist_ok=True)
bootstrap='''
const state={project:'synthetic-project',run:'synthetic-run',busy:false,job:null};
let posts=[];
function node(tag,cls='',text=''){const e=document.createElement(tag);e.className=cls;e.textContent=text;return e}
function section(text){const e=node('section');e.append(node('h2','',text));return e}
function setText(e,v){e.textContent=v}
function pendingActionForRun(){return null}
function reserveActionButton(){}
function refreshActionFeedback(){}
function runPath(r,p){return p+'/'+r}
async function api(path,body){posts.push(body);return {}}
async function poll(){}
function renderJob(){}
'''
finish='''
const refs=buildGuiFilterVerification();document.querySelector('main').append(refs.panel);
const run={id:state.run,status:'blocked',gui_filter_verification:{supported:true,candidate:'candidate-one',contract_hash:'contract-one',status:'prepared',can_prepare_capacity:true}};
function update(values){Object.assign(run.gui_filter_verification,values);renderGuiFilterVerification(refs,run)}
renderGuiFilterVerification(refs,run);
'''
checks=[];errors=[]
def check(value,label):
 checks.append({'passed':bool(value),'check':label})
 assert value,label
assets=ROOT/'delivery/dashboard_assets'
css='\n'.join((assets/name).read_text() for name in ('style.css','recovery.css','qa_recovery.css'))
html='<style>'+css+'</style><main></main><script>'+bootstrap+(assets/'gui_filter_verification.js').read_text()+finish+'</script>'
with sync_playwright() as p:
 executable=json.loads((browser_root()/'installation.json').read_text())['executable']
 browser=p.chromium.launch(executable_path=executable,headless=True)
 try:
  for width in (1440,320):
   ctx=browser.new_context(viewport={'width':width,'height':1000},reduced_motion='reduce' if width==320 else 'no-preference')
   page=ctx.new_page();page.on('pageerror',lambda error:errors.append(str(error)))
   page.set_content(html)
   button=page.get_by_role('button',name='Review one repair and final QA',exact=True)
   expect(button).to_be_enabled();check(page.evaluate('posts.length')==0,f'{width}: passive render starts no work')
   button.click();check(page.evaluate('posts.length')==1,f'{width}: explicit prepare sends one request')
   page.evaluate("update({can_prepare_capacity:false,can_approve_capacity:true,extension_hash:'extension-one'})")
   approve=page.get_by_role('button',name='Approve exact repair allowance',exact=True)
   actor=page.get_by_label('Your name for this decision');consent=page.get_by_role('checkbox')
   expect(approve).to_be_disabled();actor.fill('Independent browser reviewer');expect(approve).to_be_disabled();consent.check();expect(approve).to_be_enabled()
   check(True,f'{width}: actor and exact consent required')
   page.evaluate("update({extension_hash:'extension-two'})");expect(consent).not_to_be_checked();expect(approve).to_be_disabled();expect(actor).to_have_value('Independent browser reviewer')
   check(True,f'{width}: changed allowance resets consent and preserves operator draft')
   consent.check();approve.click();check(page.evaluate("posts[1].extension_hash==='extension-two' && !('candidate' in posts[1])"),f'{width}: exact revised allowance request')
   page.evaluate("update({can_approve_capacity:false,can_request_repair:true,status:'approved'})")
   repair=page.get_by_role('button',name='Request reviewed source repair',exact=True);expect(repair).to_be_disabled();consent.check();repair.click()
   check(page.evaluate("posts[2].action==='request-gui-filter-repair' && posts[2].contract_hash==='contract-one'"),f'{width}: source repair explicit and exact')
   page.evaluate("update({can_request_repair:false,can_prepare_verification:true,status:'repaired'})")
   page.get_by_role('button',name='Prepare automatic verification review',exact=True).click()
   page.evaluate("update({can_prepare_verification:false,can_register_verification:true,status:'verification_review',verification_review:{review_hash:'review-one'}})")
   register=page.get_by_role('button',name='Register reviewed verification',exact=True);expect(register).to_be_disabled();consent.check()
   page.evaluate("update({verification_review:{review_hash:'review-two'}})");expect(consent).not_to_be_checked();expect(register).to_be_disabled();consent.check();register.click()
   check(page.evaluate("posts[4].review_hash==='review-two' && posts[4].confirmed===true"),f'{width}: helper review change resets consent; exact registration request')
   page.evaluate("update({can_register_verification:false,status:'registered'})")
   expect(page.locator('.recovery-status')).to_contain_text('Run verification');expect(page.locator('form')).to_be_hidden()
   check(page.evaluate('posts.length')==5,f'{width}: registration starts no verification or QA')
   page.screenshot(path=str(OUT/f'gui-filter-registered-{width}.png'),full_page=True)
   page.evaluate("update({can_request_repair:true,status:'approved'});refs.consent.checked=true;state.job={status:'running',project_id:state.project,run_id:run.id};renderGuiFilterVerification(refs,run)")
   expect(page.get_by_role('button',name='Request reviewed source repair',exact=True)).to_be_disabled();expect(actor).to_be_disabled();expect(consent).to_be_disabled()
   check(True,f'{width}: running job disables conflicting form controls')
   page.screenshot(path=str(OUT/f'gui-filter-running-{width}.png'),full_page=True)
   ctx.close()
 finally:browser.close()
check(not errors,'no browser JavaScript errors')
report={'status':'passed','checks':checks,'page_errors':errors,'limitation':'Isolated actual-component browser fixture with mocked API and projected stage updates. No full-dashboard integration, live backend, native GUI or actual product role execution.'}
(OUT/'gui-filter-component-browser-results.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({'status':'passed','checks':len(checks),'widths':[1440,320],'backend_calls':0,'evidence':str(OUT)}))
