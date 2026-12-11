#!/usr/bin/env python3
"""Read-only independent unfinished-retest presentation check; synthetic HTTP data."""
from pathlib import Path
import copy,json,sys
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from playwright.sync_api import sync_playwright,expect
from delivery.browser_toolkit import browser_root
import test_guided_verification_frontend as fixture
EVIDENCE=ROOT/'docs/evidence/software-completion-event-readiness'
suite=fixture.GuidedFrontendIndependentTests()
try:
 c,_,initial,_,_,_=suite.build();run=copy.deepcopy(initial);candidate=run['candidate']
 run['software_completion']={'supported':True,'approved':True,'candidate':candidate,'software_status':'complete','event_status':'pending'}
 operation={'check_id':'technical','candidate':candidate,'actor':'Synthetic unfinished observer','status':'incomplete','started_at':'2026-12-11T12:00:00Z','error':'Synthetic interrupted retest: inspect owned processes first.','notes':'UNFINISHED_NOTE_SENTINEL','evidence':[{'path':'attempt-synthetic/checks/stdout.txt'}]}
 run['checks_history']={'supported':True,'checks':[{'id':'technical','title':'Fixed technical checks','status':'incomplete','candidate':candidate,'can_retest':False}],'history':[operation],'incomplete_operations':[operation]}
 cached={p:c.request(p)[1] for p in ['/api/projects','/api/intakes','/api/projects/project-1/runs','/api/projects/project-1/tasks']}
 posts=[];errors=[];results=[]
 installation=json.loads((browser_root()/'installation.json').read_text())
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path=installation['executable'])
  for width in (1440,320):
   context=browser.new_context(viewport={'width':width,'height':1000},reduced_motion='reduce');page=context.new_page();page.on('pageerror',lambda error:errors.append(str(error)))
   def route(r):
    path=urlsplit(r.request.url).path
    if r.request.method=='POST':posts.append(r.request.post_data_json);r.fulfill(status=409,json={'error':'No actions authorized in this read-only test'});return
    if path=='/api/projects/project-1/runs/feature-1':r.fulfill(status=200,json={'run':run});return
    if path=='/api/job':r.fulfill(status=200,json={'job':None});return
    if path in cached:r.fulfill(status=200,json=cached[path]);return
    r.continue_()
   context.route('**/*',route);page.goto(c.server.launch_url);fixture.wait_js(page,'state.projects.length>0')
   page.evaluate("async()=>{await selectProject('project-1');await selectRun('feature-1');}")
   checks=page.locator('.checks-history');checks.locator('summary').first.click();expect(checks.locator('.checks-retest-status')).to_contain_text('Retest incomplete. Inspect unfinished test below')
   inspector=checks.locator('.unfinished-retest');inspector.get_by_text('Inspect unfinished test',exact=True).click()
   expect(inspector).to_contain_text('UNFINISHED_NOTE_SENTINEL');expect(inspector).to_contain_text('attempt-synthetic/checks/stdout.txt')
   page.evaluate('poll()');page.wait_for_timeout(200);assert inspector.evaluate('(e)=>e.open')
   checks.locator('[name=retest-actor]').fill('Synthetic inspection operator')
   assert checks.get_by_role('button',name='Review retest effects',exact=True).is_disabled()
   assert checks.get_by_role('button',name='Run reviewed retest',exact=True).is_disabled()
   assert page.evaluate('() => document.documentElement.scrollWidth <= innerWidth')
   page.screenshot(path=str(EVIDENCE/f'unfinished-presentation-{width}.png'),full_page=True);results.append({'width':width,'inspection_visible':True,'notes_and_attempt_paths_visible':True,'open_after_poll':True,'actions_disabled':True})
   context.close()
  browser.close()
 assert not posts,posts
 assert not errors,errors
 (EVIDENCE/'unfinished-presentation-observations.json').write_text(json.dumps({'observations':results,'posts':0,'browser_errors':0},indent=2))
 print('PASS: unfinished inspection readable and retained at 1440/320; zero POSTs and browser errors.')
finally:suite.doCleanups()
