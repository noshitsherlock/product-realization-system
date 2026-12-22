#!/usr/bin/env python3
"""Actual loopback dashboard/browser; disposable source, scripted GitHub only."""
from pathlib import Path
import json
import sys
import threading
import time
import copy
import subprocess
import os
from unittest import mock
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from playwright.sync_api import sync_playwright,expect
from delivery.dashboard import DashboardServer
from delivery.github_setup import GitHubSetup
from delivery.pr_merge import PRMerge
from delivery.github_sync import GitHubSync
from delivery.pr_readiness import PRReadiness
import test_pr_merge as merge_fixtures
from test_github_sync import FakeSyncGitHub
import test_github_setup as fixtures
OUT=ROOT/'.git/operator-preflight/dashboard-github-completion-001/browser';OUT.mkdir(parents=True,exist_ok=True)
checks=[];errors=[]
def check(value,label):
 checks.append({'passed':bool(value),'check':label});print(json.dumps(checks[-1]),flush=True);assert value,label

def run_setup(browser,width,public=False,connect=False):
 case=fixtures.SetupTests();case.setUp();server=context=thread=None
 name='tester/project' if connect else 'tester/new-project'
 if connect:case.adapter.refs.pop(('tester/project','main'))
 patch=mock.patch('delivery.dashboard.GitHubSetup',lambda work:GitHubSetup(work,case.adapter));patch.start()
 original=case.adapter.create_repository
 def slow_create(*args):time.sleep(.4);return original(*args)
 case.adapter.create_repository=slow_create
 try:
  server=DashboardServer({'Setup fixture':case.target},port=0);server.daemon_threads=False
  thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.02},daemon=True);thread.start()
  context=browser.new_context(viewport={'width':width,'height':1000});page=context.new_page();posts=[]
  page.on('pageerror',lambda error:errors.append(str(error)))
  page.on('request',lambda r:posts.append(r.post_data_json) if r.method=='POST' else None)
  def open_setup():
   page.get_by_role('button',name='Delivery & GitHub',exact=True).click();row=page.locator('.delivery-record').first;expect(row).to_be_visible(timeout=15000);row.click();page.locator('#delivery-tab-share').click();expect(page.locator('.github-setup')).to_be_visible(timeout=15000)
  page.goto(server.launch_url);expect(page.get_by_role('button',name='Delivery & GitHub',exact=True)).to_be_enabled(timeout=15000);open_setup();panel=page.locator('.github-setup')
  select=panel.locator('[name=visibility]');check(select.input_value()=='private',f'{width}: private is the default')
  repository=panel.get_by_label('Repository (owner/name)',exact=True);repository.fill(name);repository.focus();page.wait_for_timeout(2300)
  check(repository.input_value()==name and repository.evaluate('(e)=>e===document.activeElement'),f'{width}: polling preserves explicit draft and focus')
  if connect:panel.locator('[name=mode]').select_option('connect')
  elif public:select.select_option('public')
  panel.get_by_role('button',name='Review repository setup',exact=True).click();expect(panel.get_by_role('heading',name='Review what will happen',exact=True)).to_be_visible(timeout=15000)
  check(not case.adapter.mutations,f'{width}: reviewing setup creates or pushes nothing')
  check('does not open a PR' in panel.inner_text(),f'{width}: initial baseline is clearly distinguished from a PR')
  history=panel.locator('details');history.locator('summary').click();check(case.head in history.inner_text() and 'test@example.test' in history.inner_text() and 'README.md' in history.inner_text(),f'{width}: reachable history, attribution and file versions are inspectable')
  confirm=panel.get_by_role('button',name='Confirm repository setup',exact=True)
  if public:check('PUBLIC' in panel.locator('.setup-confirmation:visible').inner_text(),f'{width}: actual public visibility is explicit in the required consent')
  check(not panel.get_by_role('checkbox').is_checked(),f'{width}: review never supplies consent')
  repository.fill('tester/edited');expect(confirm).to_be_disabled();page.wait_for_timeout(2300);check(repository.input_value()=='tester/edited',f'{width}: dirty reviewed fields survive polling and block execution')
  repository.fill(name);expect(confirm).to_be_enabled()
  panel.get_by_label('Your name for this setup',exact=True).fill('Browser fixture operator');panel.get_by_role('checkbox').check();confirm.click();expect(confirm).to_be_disabled()
  check(panel.get_attribute('aria-busy')=='true',f'{width}: click immediately exposes progress and disables duplicate submission')
  expect(panel.get_by_text('Repository connected',exact=True)).to_be_visible(timeout=15000)
  check([x[0] for x in case.adapter.mutations]==(['push'] if connect else ['create','push']),f'{width}: only the reviewed creation/connection and one baseline push occur')
  check(case.adapter.repos[name]['private'] is not public,f'{width}: published visibility exactly matches the review')
  before=len(posts);page.reload();expect(page.get_by_role('button',name='Delivery & GitHub',exact=True)).to_be_enabled(timeout=15000);open_setup();expect(panel.get_by_text('Repository connected',exact=True)).to_be_visible()
  check(len(posts)==before,f'{width}: reload restores receipt without replay or network mutation')
  check(page.evaluate('document.documentElement.scrollWidth <= innerWidth'),f'{width}: no horizontal overflow')
  case.unchanged();check(True,f'{width}: source HEAD/index and accepted state remain unchanged')
  page.screenshot(path=str(OUT/f'setup-complete-{width}.png'),full_page=True)
 finally:
  if context:context.close()
  if server:server.shutdown();server.server_close()
  if thread:thread.join(timeout=3)
  patch.stop();case.doCleanups()

def run_merge(browser,width):
 case=merge_fixtures.PRMergeTests();service=case.build(draft=True);server=context=thread=None;patches=[]
 target=case.work.target
 def git(*args):return subprocess.check_output(['git','-C',str(target),*args],stderr=subprocess.DEVNULL).decode().strip()
 head=git('rev-parse','HEAD');base=case.adapter.pr()['baseRefOid'];tree=git('rev-parse','HEAD^{tree}')
 env=dict(os.environ,GIT_AUTHOR_NAME='Browser fixture',GIT_AUTHOR_EMAIL='explicit@example.test',GIT_COMMITTER_NAME='Browser fixture',GIT_COMMITTER_EMAIL='explicit@example.test')
 merge=subprocess.check_output(['git','-C',str(target),'commit-tree',tree,'-p',base,'-p',head],input=b'Fixture normal merge\n',env=env).decode().strip()
 remote=target.parent/'browser-remote.git';subprocess.run(['git','clone','--bare','--no-hardlinks',str(target),str(remote)],check=True,capture_output=True)
 pack=subprocess.check_output(['git','-C',str(target),'pack-objects','--stdout','--revs'],input=(merge+'\n').encode());subprocess.run(['git','-C',str(remote),'index-pack','--stdin'],input=pack,check=True,capture_output=True)
 subprocess.run(['git','-C',str(remote),'update-ref','refs/heads/main',base],check=True,capture_output=True)
 original=case.adapter.perform
 def perform(*args):
  time.sleep(.35);out=original(*args)
  if args[0]=='merge':
   case.adapter.pr()['mergeCommit']['oid']=merge;case.adapter.pr()['baseRef']['target']['oid']=merge
   subprocess.run(['git','-C',str(remote),'update-ref','refs/heads/main',merge],check=True,capture_output=True)
  return out
 case.adapter.perform=perform
 class Sync(FakeSyncGitHub):
  def account(self):return dict(id=33,login='tester')
  def repository(self,name):
   value=case.adapter.payload['data']['repository'];return dict(id=value['databaseId'],full_name=value['nameWithOwner'],private=value['isPrivate'],default_branch='main')
  def pull(self,repository,number):
   value=case.adapter.pr();repo=case.adapter.payload['data']['repository'];return dict(number=value['number'],html_url=value['url'],base={'repo':{'id':repo['databaseId'],'full_name':repo['nameWithOwner']}},head={'sha':head},state='closed',draft=False,merged=True,merged_at='2026-12-22T12:00:00Z',merge_commit_sha=merge)
 sync=Sync(remote)
 class Readiness:
  available=True
  def readiness(self,*args):return case.adapter.observe(*args)
 try:
  for name,factory in [('PRMerge',lambda work:PRMerge(work,case.adapter)),('GitHubSync',lambda work:GitHubSync(work,sync)),('PRReadiness',lambda work:PRReadiness(work,Readiness()))]:
   patch=mock.patch('delivery.dashboard.'+name,factory);patch.start();patches.append(patch)
  server=DashboardServer({'Merge fixture':target},port=0);server.daemon_threads=False;thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.02},daemon=True);thread.start()
  context=browser.new_context(viewport={'width':width,'height':1000});page=context.new_page();posts=[]
  page.on('pageerror',lambda error:errors.append(str(error)));page.on('request',lambda r:posts.append(r.post_data_json) if r.method=='POST' else None)
  def open_merge():
   page.get_by_role('button',name='Delivery & GitHub',exact=True).click();row=page.locator('.delivery-record').first;expect(row).to_be_visible(timeout=15000);row.click();page.locator('#delivery-tab-status').click();expect(page.locator('.pr-merge')).to_be_visible(timeout=15000)
  page.goto(server.launch_url);expect(page.get_by_role('button',name='Delivery & GitHub',exact=True)).to_be_enabled(timeout=15000);open_merge();panel=page.locator('.pr-merge')
  panel.get_by_label('Action to review',exact=True).select_option('ready');panel.get_by_role('button',name='Review mark-ready',exact=True).click()
  ready=panel.get_by_role('button',name='Mark ready for review',exact=True);expect(ready).to_be_visible(timeout=15000)
  check(not case.adapter.effects,f'{width}: mark-ready review grants no mutation')
  panel.get_by_label('Your name for this decision',exact=True).fill('Browser operator');panel.get_by_role('checkbox').check();ready.evaluate("e=>e.form.addEventListener('submit',()=>queueMicrotask(()=>window.readyBusy={disabled:e.disabled,busy:e.closest('.pr-merge').getAttribute('aria-busy')}),{once:true})");ready.click();check(page.evaluate("window.readyBusy.disabled && window.readyBusy.busy==='true'"),f'{width}: mark-ready immediately disables repetition and shows progress')
  expect(panel.get_by_role('heading',name='Ready for review observed',exact=True)).to_be_visible(timeout=15000)
  check(case.adapter.effects==['ready'],f'{width}: confirming ready never merges')
  panel.get_by_label('Action to review',exact=True).select_option('merge');panel.get_by_label('Merge author email',exact=True).fill('explicit@example.test');panel.get_by_role('button',name='Review normal merge',exact=True).click()
  confirm=panel.get_by_role('button',name='Merge reviewed PR',exact=True);expect(confirm).to_be_visible(timeout=15000)
  check(not panel.get_by_role('checkbox').is_checked(),f'{width}: merge requires its own unchecked consent and exact email review')
  email=panel.get_by_label('Merge author email',exact=True);email.fill('changed@example.test');expect(confirm).to_be_disabled();page.wait_for_timeout(2300);check(email.input_value()=='changed@example.test',f'{width}: email draft survives polling and cannot reuse prior review');email.fill('explicit@example.test')
  panel.get_by_label('Your name for this decision',exact=True).fill('Browser operator');panel.get_by_role('checkbox').check();confirm.evaluate("e=>e.form.addEventListener('submit',()=>queueMicrotask(()=>window.mergeBusy={disabled:e.disabled,busy:e.closest('.pr-merge').getAttribute('aria-busy')}),{once:true})");confirm.click()
  check(page.evaluate("window.mergeBusy.disabled && window.mergeBusy.busy==='true'"),f'{width}: merge click immediately shows working state and disables repetition')
  expect(panel.get_by_role('heading',name='Normal merge recorded',exact=True)).to_be_visible(timeout=15000)
  check(case.adapter.effects==['ready','merge'],f'{width}: exactly one ready and normal merge, with no replay')
  check(git('rev-parse','HEAD')==head,f'{width}: merge does not silently update local files')
  page.get_by_role('button',name='Open local update',exact=True).click();update=page.locator('.github-sync');expect(update).to_be_visible()
  update.get_by_role('button',name='Check GitHub',exact=True).click();review=update.get_by_role('button',name='Review update',exact=True);expect(review).to_be_enabled(timeout=15000);review.click()
  apply=update.get_by_role('button',name='Update local project',exact=True);expect(apply).to_be_visible(timeout=15000)
  update.get_by_label('Your name for this update',exact=True).fill('Browser operator');update.get_by_role('checkbox').check();apply.click();expect(update.get_by_text('Local project updated',exact=True)).to_be_visible(timeout=15000)
  check(git('rev-parse','HEAD')==merge and not git('status','--porcelain'),f'{width}: reviewed local update fast-forwards to the actual fixture merge cleanly')
  check(case.work.state_path.read_bytes()==case.before[1],f'{width}: original acceptance and role ledger remain unchanged')
  count=len(posts);page.reload();expect(page.get_by_role('button',name='Delivery & GitHub',exact=True)).to_be_enabled(timeout=15000);open_merge();expect(panel.get_by_role('heading',name='Normal merge recorded',exact=True)).to_be_visible(timeout=15000)
  check(len(posts)==count and case.adapter.effects==['ready','merge'],f'{width}: reload restores merged receipt without repeating any action')
  check(not page.locator('.github-setup').is_visible() and 'Set up the repository first' not in page.locator('.delivery-next').inner_text(),f'{width}: merged and locally updated project is never sent back to repository setup')
  check(page.locator('.delivery-next button').inner_text()=='Open local update',f'{width}: after the update the next action stays in the current GitHub update flow')
  check(page.evaluate('document.documentElement.scrollWidth <= innerWidth'),f'{width}: merge and receipt fit without horizontal overflow')
  page.screenshot(path=str(OUT/f'merge-complete-{width}.png'),full_page=True)
 except Exception:
  if context:
   (OUT/f'merge-failure-{width}.txt').write_text(page.locator('body').inner_text())
   page.screenshot(path=str(OUT/f'merge-failure-{width}.png'),full_page=True)
   (OUT/f'merge-failure-{width}.json').write_text(json.dumps({'errors':errors,'posts':posts,'panel':panel.evaluate('(e)=>e.outerHTML')}))
  raise
 finally:
  if context:context.close()
  if server:server.shutdown();server.server_close()
  if thread:thread.join(timeout=3)
  for patch in reversed(patches):patch.stop()
  case.doCleanups()

def run_recovery(browser):
 case=fixtures.SetupTests();case.setUp();case.adapter.fail_create=True;server=context=thread=None
 patch=mock.patch('delivery.dashboard.GitHubSetup',lambda work:GitHubSetup(work,case.adapter));patch.start()
 try:
  server=DashboardServer({'Recovery fixture':case.target},port=0);server.daemon_threads=False;thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.02},daemon=True);thread.start()
  context=browser.new_context(viewport={'width':320,'height':1000});page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.goto(server.launch_url)
  button=page.get_by_role('button',name='Delivery & GitHub',exact=True);expect(button).to_be_enabled(timeout=15000);button.click();row=page.locator('.delivery-record').first;expect(row).to_be_visible(timeout=15000);row.click();page.locator('#delivery-tab-share').click();panel=page.locator('.github-setup');expect(panel).to_be_visible(timeout=15000)
  panel.get_by_label('Repository (owner/name)',exact=True).fill('tester/recovery');panel.get_by_role('button',name='Review repository setup',exact=True).click();confirm=panel.get_by_role('button',name='Confirm repository setup',exact=True);expect(confirm).to_be_visible(timeout=15000)
  panel.get_by_label('Your name for this setup',exact=True).fill('Recovery operator');panel.get_by_role('checkbox').check();confirm.click()
  close=panel.get_by_role('button',name='Start a new setup review',exact=True);expect(close).to_be_visible(timeout=15000)
  check(not panel.get_by_role('checkbox').is_checked(),'320 recovery: unknown creation outcome offers fresh explicit consent, never automatic retry')
  check(case.adapter.mutations==[('create','tester/recovery')],'320 recovery: lost reply produced only one fake create and no push')
  panel.get_by_label('Your name for closing this attempt',exact=True).fill('Recovery operator');panel.get_by_role('checkbox').check();close.click()
  prepare=panel.get_by_role('button',name='Review repository setup',exact=True);expect(prepare).to_be_enabled(timeout=15000);expect(confirm).to_be_disabled()
  check(case.adapter.mutations==[('create','tester/recovery')],'320 recovery: closing authority leaves remote effects intact and causes no retry')
  panel.get_by_label('Repository setup',exact=True).select_option('connect');prepare.click();expect(confirm).to_be_enabled(timeout=15000)
  check(not panel.get_by_role('checkbox').is_checked(),'320 recovery: connecting the existing created repository needs a new exact review and unchecked consent')
  panel.get_by_role('checkbox').check();confirm.click();expect(panel.get_by_text('Repository connected',exact=True)).to_be_visible(timeout=15000)
  check([x[0] for x in case.adapter.mutations]==['create','push'],'320 recovery: explicit fresh connection completes without creating a second repository')
  case.unchanged();check(True,'320 recovery: acceptance, source, HEAD and index remain unchanged')
  page.screenshot(path=str(OUT/'setup-recovery-complete-320.png'),full_page=True)
 finally:
  if context:context.close()
  if server:server.shutdown();server.server_close()
  if thread:thread.join(timeout=3)
  patch.stop();case.doCleanups()

def run_keyboard(browser):
 case=fixtures.SetupTests();case.setUp();server=context=thread=None
 patch=mock.patch('delivery.dashboard.GitHubSetup',lambda work:GitHubSetup(work,case.adapter));patch.start()
 try:
  server=DashboardServer({'Keyboard fixture':case.target},port=0);server.daemon_threads=False;thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.02},daemon=True);thread.start()
  context=browser.new_context(viewport={'width':1440,'height':1000});page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.goto(server.launch_url)
  button=page.get_by_role('button',name='Delivery & GitHub',exact=True);expect(button).to_be_enabled(timeout=15000);button.click();row=page.locator('.delivery-record').first;expect(row).to_be_visible(timeout=15000);row.click();page.locator('#delivery-tab-share').click();panel=page.locator('.github-setup');expect(panel).to_be_visible(timeout=15000)
  repository=panel.get_by_label('Repository (owner/name)',exact=True);repository.focus();repository.press_sequentially('tester/keyboard');repository.press('Enter');expect(panel.get_by_role('heading',name='Review what will happen',exact=True)).to_be_visible(timeout=15000)
  check(not case.adapter.mutations,'Keyboard: Enter prepares a review without publishing')
  actor=panel.get_by_label('Your name for this setup',exact=True);expect(actor).to_be_editable(timeout=15000);actor.focus();actor.press_sequentially('Keyboard operator');actor.press('Tab');checkbox=panel.get_by_role('checkbox')
  check(checkbox.evaluate('(e)=>e===document.activeElement'),'Keyboard: Tab reaches the labeled consent checkbox in order')
  checkbox.press('Space');check(checkbox.is_checked(),'Keyboard: Space explicitly selects consent')
  checkbox.press('Tab');confirm=panel.get_by_role('button',name='Confirm repository setup',exact=True)
  check(confirm.evaluate('(e)=>e===document.activeElement'),'Keyboard: Tab reaches confirmation with visible native focus')
  confirm.press('Enter');expect(panel.get_by_text('Repository connected',exact=True)).to_be_visible(timeout=15000)
  check([x[0] for x in case.adapter.mutations]==['create','push'],'Keyboard: Enter executes only the explicitly reviewed setup once')
  case.unchanged()
 finally:
  if context:context.close()
  if server:server.shutdown();server.server_close()
  if thread:thread.join(timeout=3)
  patch.stop();case.doCleanups()

def main():
 with sync_playwright() as runtime:
  browser=runtime.chromium.launch()
  try:
   for width in (() if "--keyboard-only" in sys.argv else (1440,320)):
    if "--merge-only" not in sys.argv: run_setup(browser,width,public=width==320)
    run_merge(browser,width)
   if "--merge-only" not in sys.argv and "--keyboard-only" not in sys.argv:
    run_setup(browser,320,public=True,connect=True)
    run_recovery(browser)
   if "--merge-only" not in sys.argv:run_keyboard(browser)
  finally:browser.close()
 check(not errors,'No JavaScript errors')
 (OUT/('keyboard-results.json' if '--keyboard-only' in sys.argv else 'results.json')).write_text(json.dumps({'checks':checks,'errors':errors,'boundary':'Disposable Git, actual HTTP/Chromium, scripted GitHub; no actual external effects.'},indent=2))
if __name__=='__main__':main()
