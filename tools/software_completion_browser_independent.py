#!/usr/bin/env python3
"""Disposable real-source dashboard journey; synthetic role and physical reports."""
from pathlib import Path
import hashlib,json,shutil,sys,time
from unittest import mock
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
EVIDENCE=ROOT/'docs/evidence/software-completion-event-readiness'
PRODUCT=ROOT.parent/'products/jul-quiz'
if '--browser' in sys.argv:
 from playwright.sync_api import sync_playwright,expect
 config=json.loads(sys.stdin.read())
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path=str(Path.home()/'Library/Caches/ms-playwright/chromium-1255/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing'),headless=True)
  context=browser.new_context(viewport={'width':1440,'height':1000})
  context.add_init_script("localStorage.setItem('delivery.projectView','overview');localStorage.setItem('delivery.taskDetailView','full')")
  page=context.new_page()
  page.on('pageerror',lambda error:print('BROWSER ERROR',str(error),flush=True))
  page.goto(config['url']);page.wait_for_timeout(1200)
  page.get_by_role('button',name='Open recommended task',exact=True).click();page.wait_for_timeout(700)
  panel=page.locator('.software-completion')
  panel.locator('summary').click();panel.locator('input[name=completion-actor]').fill('Synthetic independent browser operator')
  panel.get_by_role('button',name='Review acceptance change',exact=True).click()
  expect(panel.locator('pre')).to_contain_text('Review:')
  panel.get_by_role('checkbox').check();panel.get_by_role('button',name='Approve acceptance change',exact=True).click()
  page.get_by_text('Software acceptance change approved — QA and acceptance remain',exact=True).wait_for(timeout=10000)
  checks=page.locator('details.checks-history');checks.locator('summary').first.click()
  checks.locator('input[name=retest-actor]').fill('Synthetic independent browser operator')
  checks.get_by_role('button',name='Review retest effects',exact=True).click()
  expect(checks.get_by_role('status')).to_contain_text('Operator: Synthetic independent browser operator')
  checks.get_by_label('Run only this reviewed retest and preserve earlier results and acceptance.',exact=True).check()
  checks.get_by_role('button',name='Run reviewed retest',exact=True).click()
  checks.locator('summary').filter(has_text='technical · passed').wait_for(timeout=40000)
  print('TECHNICAL RETEST PASSED THROUGH UI',flush=True)
  observations=[]
  for width in (1440,320):
   page.set_viewport_size({'width':width,'height':1000});page.wait_for_timeout(300)
   overflow=page.evaluate('() => document.documentElement.scrollWidth > window.innerWidth')
   observations.append({'width':width,'horizontal_overflow':overflow})
   assert not overflow,observations
   page.screenshot(path=str(EVIDENCE/('checks-history-'+str(width)+'.png')),full_page=True)
  page.set_viewport_size({'width':1440,'height':1000})
  for attempt in range(2):
   page.reload();page.get_by_role('button',name='Open recommended task',exact=True).click()
   checks=page.locator('details.checks-history');checks.locator('summary').first.click()
   expect(checks.locator('.check-history-row').first).to_contain_text('passed')
   expect(page.locator('.software-completion')).to_contain_text('Pending. Planned event: Monday')
  checks.locator('input[name=retest-actor]').fill('Typed fixture observer survives polling')
  page.wait_for_timeout(1300)
  expect(checks.locator('input[name=retest-actor]')).to_have_value('Typed fixture observer survives polling')
  checks.locator('select').select_option('event-projector')
  expect(checks.get_by_role('button',name='Review retest effects',exact=True)).to_be_disabled()
  checks.get_by_role('button',name='Open app testing for an event retest',exact=True).click()
  page.get_by_label('Your name for this test',exact=True).fill('Synthetic independent browser operator')
  page.get_by_role('button',name='Start app',exact=True).click()
  page.get_by_role('button',name='Stop app',exact=True).wait_for(timeout=15000)
  page.screenshot(path=str(EVIDENCE/'owned-app-running-desktop.png'),full_page=True)
  page.get_by_role('button',name='Stop app',exact=True).click()
  page.get_by_role('button',name='Start app',exact=True).wait_for(timeout=15000)
  observations.append({'reloads':2,'typed_actor_survived_poll':True,'event_review_without_active_LAN':'disabled','owned_preview':'started and stopped through UI'})
  (EVIDENCE/'browser-observations.json').write_text(json.dumps(observations,indent=2))
  print('RELOAD NAVIGATION AND OWNED PREVIEW PASSED',flush=True)

  browser.close()
 sys.exit()
from test_dashboard import DashboardTests
from test_software_completion_independent import IndependentSoftwareCompletionTests
original_setup=DashboardTests.setUp
def real_setup(c):
 original_setup(c)
 for name in ('.gitignore','app.py','quiz.py','qr.py','static','tests','README.md'):
  source=PRODUCT/name;target=c.target/name
  if source.is_dir():shutil.copytree(source,target)
  else:shutil.copyfile(source,target)
 c.checks=[[sys.executable,'-m','unittest','discover','-s','tests','-q']]
 from delivery.project_preview import PreviewManager
 c.server.dashboard.previews=PreviewManager(c.target.parent/'owned-previews',c.server.dashboard._authorize_preview,authorize_review=c.server.dashboard._authorize_review_preview)
 directory=c.target/'.git/delivery-starter';directory.mkdir()
 recipe=(ROOT/'starters/local-web/recipe.py').read_bytes();(directory/'recipe.py').write_bytes(recipe)
 (directory/'manifest.json').write_text(json.dumps({'setup_hash':'a'*64,'recipe_hash':hashlib.sha256(recipe).hexdigest()}))
qa=IndependentSoftwareCompletionTests();EVIDENCE.mkdir(parents=True,exist_ok=True)
try:
 with mock.patch.object(DashboardTests,'setUp',real_setup):c,h,e,r,s=qa.build(dashboard=True)
 original_documents=qa.original(c)
 print('fixture ready',c.work.load()['status'],flush=True)
 import subprocess
 result=subprocess.run(['/tmp/julquiz-cloud-venv/bin/python',__file__,'--browser'],input=json.dumps({'url':c.server.launch_url}),text=True,capture_output=True)
 print(result.stdout);print(result.stderr);assert result.returncode==0
 from delivery.work import source_fingerprint
 assert c.work.load()['expected_fingerprint']==source_fingerprint(c.target)
 assert len(c.executor.calls)==3,c.executor.calls
 assert qa.original(c)==original_documents
 assert not c.work.load().get('acceptance')
 history=c.detail()['checks_history'];assert len(history['history'])==1,history
 assert history['history'][0]['status']=='passed',history
 before=c.work.state_path.read_bytes()
 for _ in range(3):c.detail()
 assert c.work.state_path.read_bytes()==before
 assert c.server.dashboard.previews.active('project-1') is False
 summary={'fixture':'temporary Git repository with copied Julquiz source; no private product DB','roles':'3 synthetic fixture invocations; zero actual model calls','protected_checks':{'returncode':c.work.load()['check_results'][-1]['returncode'],'summary':Path(c.work.load()['check_results'][-1]['stderr_path']).read_text().strip()},'source_unchanged':True,'original_acceptance':'not created; phone proof still required','retest_count':len(history['history']),'retest_status':history['history'][0]['status'],'read_only_gets_preserved_state':True,'owned_preview_stopped':True}
 (EVIDENCE/'fresh-fixture-summary.json').write_text(json.dumps(summary,indent=2))


finally:qa.doCleanups()
