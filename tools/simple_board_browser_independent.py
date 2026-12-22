#!/usr/bin/env python3
"""Full dashboard board/backlog browser QA on disposable local projects.

Actual HTTP capture/priority writes and polling are exercised. No live product,
provider, publication or acceptance action is dispatched by the browser.
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT),str(ROOT/'tools')]
from playwright.sync_api import sync_playwright,expect
from delivery.browser_toolkit import browser_root
from delivery.dashboard import Project
from delivery.project_tasks import TaskStore
from delivery.work import Coordinator
import test_dashboard as fixture

OUT = ROOT/'.git/operator-preflight/simple-board-automation-001/qa'
OUT.mkdir(parents=True,exist_ok=True)
checks,errors,posts = [],[],[]

def check(condition,label):
    checks.append({'passed':bool(condition),'check':label})
    assert condition,label


with sync_playwright() as runtime:
    browser = runtime.chromium.launch(executable_path=json.loads((browser_root()/'installation.json').read_text())['executable'],headless=True)
    try:
        for width in (1440,320):
            case = fixture.DashboardTests();case.setUp()
            try:
                # Synthetic roles prepare factual accepted and scope-review
                # records. All browser interactions below spend zero roles.
                state = case.start();state = case.work.approve(case.work.scope_digest(state),'Synthetic setup reviewer')
                case.work.accept(state['expected_fingerprint'],'Synthetic setup reviewer')
                planned = Coordinator(case.target,'board-planning',case.executor)
                planned.create('Task: Review this proposed scope',case.checks)
                store=TaskStore(case.target)
                first=store.capture('Alpha saved idea',notes='A saved Swedish idea åäö')
                second=store.capture('Beta saved idea')
                other=case.target.parent/'other-product';other.mkdir();subprocess.run(['git','init','-q',str(other)],check=True)
                (other/'README.md').write_text('Synthetic second project.\n')
                case.server.dashboard.projects['project-2']=Project('project-2','Other project',other)
                baseline_calls=list(case.executor.calls)
                context=browser.new_context(viewport={'width':width,'height':1000},reduced_motion='reduce' if width==320 else 'no-preference')
                page=context.new_page();page.on('pageerror',lambda error:errors.append(str(error)))
                held=[];hold=False
                def intercept(route):
                    request=route.request
                    if request.method=='POST':
                        body=request.post_data_json;posts.append(body)
                        if body.get('action') not in {'capture','prioritize'}:
                            route.abort();raise AssertionError('Unexpected browser mutation '+str(body))
                        if hold and body.get('action')=='capture':
                            held.append(route);return
                    route.continue_()
                context.route('**/api/**',intercept)
                page.goto(case.server.launch_url)
                page.locator('#project-picker').select_option('project-1') if width==320 else page.locator('#projects button').filter(has_text='Fixture project').click()
                board=page.locator('.project-board');expect(board).to_be_visible()
                check(page.locator('.board-column').count()==5,f'{width}: all five lifecycle columns render')
                expect(page.locator('.board-column[data-stage=accepted]')).to_contain_text('Accepted locally')
                check(not posts or all(p.get('action') in {'capture','prioritize'} for p in posts),f'{width}: opening board starts no execution')
                page.get_by_role('button',name='Needs you',exact=False).click()
                expect(page.locator('.board-task')).to_have_count(1)
                check(page.locator('.board-task').get_attribute('data-stage')=='planning',f'{width}: attention filter retains lifecycle position')
                page.get_by_role('button',name='All tasks',exact=True).click()
                title=page.get_by_label('Quick task title',exact=True)
                extra=page.locator('.board-capture-extra');extra.locator('summary').click()
                notes=page.get_by_label('Notes (optional)',exact=True)
                title.fill('Unsaved idea before polling');notes.fill('Notes remain while work updates.');notes.focus()
                page.evaluate('poll()');expect(notes).to_be_focused();expect(title).to_have_value('Unsaved idea before polling');expect(notes).to_have_value('Notes remain while work updates.')
                check(extra.get_attribute('open') is not None,f'{width}: polling preserves input, focus and disclosure')
                # Project switches retain the local unsaved capture draft.
                if width==320:
                    page.locator('#project-picker').select_option('project-2')
                    expect(page.locator('.board-task')).to_have_count(0)
                    page.locator('#project-picker').select_option('project-1')
                else:
                    page.locator('#projects button').filter(has_text='Other project').click()
                    expect(page.locator('.board-task')).to_have_count(0)
                    page.locator('#projects button').filter(has_text='Fixture project').click()
                expect(page.locator('.board-task').filter(has_text='Alpha saved idea')).to_be_visible()
                expect(page.get_by_label('Quick task title',exact=True)).to_have_value('Unsaved idea before polling')
                check(True,f'{width}: switching projects preserves separate board draft')
                title=page.get_by_label('Quick task title',exact=True);title.fill('<img src=x onerror=alert(1)>')
                add=page.locator('.board-capture button[type=submit]')
                count_before=len(posts);hold=True;add.click()
                try:expect(add).to_be_disabled()
                except Exception:
                    print(json.dumps({'width':width,'posts':posts,'held':len(held),'state':page.evaluate('({project:state.project,selection:state.selection,busy:state.busy,job:state.job,taskRequest:state.taskRequest,boardProject:state.simpleBoardRefs.project,pending:state.simpleBoardRefs.pending,valid:state.simpleBoardRefs.form.checkValidity(),title:state.simpleBoardRefs.title.value,priority:state.simpleBoardRefs.priority.value})'),'errors':errors}),flush=True)
                    page.screenshot(path=str(OUT/f'simple-board-failure-{width}.png'),full_page=True)
                    raise
                expect(page.locator('.board-capture')).to_have_attribute('aria-busy','true')
                title.press('Enter');add.click(force=True)
                check(len(posts)==count_before+1 and len(held)==1,f'{width}: pending capture locks repeated clicks and Enter')
                hold=False;held.pop().continue_()
                card=page.locator('.board-task').filter(has_text='<img src=x onerror=alert(1)>')
                expect(card).to_be_visible();expect(add).to_be_enabled()
                check(card.locator('img,script').count()==0,f'{width}: captured markup renders as literal task text')
                check(len([t for t in store.list() if t['fields']['title']=='<img src=x onerror=alert(1)>'])==1,f'{width}: one durable task was saved')
                # Saving more ideas remains available while an unrelated,
                # deliberately held synthetic engineering operation runs.
                entered,release=threading.Event(),threading.Event()
                def hold_engineer(request):
                    if request.role=='engineer':
                        entered.set()
                        if not release.wait(12):raise AssertionError('Owned browser fixture was not released')
                case.executor.on_role=hold_engineer
                pending=planned.load()
                case.server.dashboard.submit('project-1','board-planning',{'action':'approve','scope_hash':planned.scope_digest(pending),'actor':'Synthetic background setup'})
                try:
                    check(entered.wait(3),f'{width}: owned synthetic background work actually started')
                    page.evaluate('poll()');expect(page.locator('#job-notice')).to_be_visible()
                    title.fill('Queued while the factory works');expect(add).to_be_enabled()
                    active_calls=list(case.executor.calls);add.click()
                    expect(page.locator('.board-task').filter(has_text='Queued while the factory works')).to_be_visible()
                    check(case.executor.calls==active_calls,f'{width}: capture during actual background work dispatches no additional role')
                    check(case.server.dashboard.job()['status']=='running',f'{width}: background work remains active after backlog save')
                finally:
                    release.set();case.server.dashboard._future.result(timeout=12);case.executor.on_role=None
                baseline_calls=list(case.executor.calls);page.evaluate('poll()')
                # Optimistic priority writes reorder actual persisted backlog.
                priority=page.get_by_label('Priority for Beta saved idea',exact=True)
                priority.select_option('high');priority.press('Tab');page.evaluate('poll()')
                expect(page.locator('.board-column[data-stage=backlog] .board-task').first).to_contain_text('Beta saved idea')
                check(store.get(second['id'])['fields']['priority']=='high',f'{width}: real priority change reorders backlog')
                page.wait_for_function('!state.busy && !state.pendingMutations.size && !state.simpleBoardRefs.pending')
                expect(add).to_have_text('Add to backlog')
                check(add.get_attribute('data-working') is None,f'{width}: capture feedback returns to idle after saving and priority update')
                # Keyboard action has real focus decoration, not color-only state.
                title=page.get_by_label('Quick task title',exact=True);title.focus();expect(title).to_be_focused()
                focus=title.evaluate('(element)=>({style:getComputedStyle(element).outlineStyle,width:getComputedStyle(element).outlineWidth})')
                check(focus['style']!='none' and focus['width']!='0px',f'{width}: keyboard focus is visibly outlined')
                overflow=page.evaluate('document.documentElement.scrollWidth > innerWidth+1')
                check(not overflow,f'{width}: board has no horizontal page overflow')
                page.screenshot(path=str(OUT/f'simple-board-{width}.png'),full_page=True)
                # Existing project overview remains reachable and persisted.
                page.get_by_role('group',name='Project view',exact=True).get_by_role('button',name='Overview',exact=True).click()
                expect(page.locator('.project-overview')).to_be_visible()
                page.reload();expect(page.locator('.project-overview')).to_be_visible()
                page.get_by_role('group',name='Project view',exact=True).get_by_role('button',name='Board',exact=True).click();expect(page.locator('.project-board')).to_be_visible()
                expect(page.locator('.board-task').filter(has_text='<img src=x onerror=alert(1)>')).to_be_visible()
                check(True,f'{width}: explicit overview view and durable capture survive reload')
                before_open=len(posts)
                page.locator('.board-task').filter(has_text='Beta saved idea').locator('.board-task-open').click()
                editor=page.locator('#task-editor');expect(editor).to_be_visible()
                expect(editor.locator('[name=title]')).to_have_value('Beta saved idea')
                expect(editor.locator('[name=problem]')).to_have_value('')
                expect(editor.locator('[name=outcome]')).to_have_value('')
                expect(page.get_by_role('button',name='Plan task',exact=True)).to_be_hidden()
                expect(editor.get_by_role('button',name='Save changes',exact=True)).to_be_visible()
                check(len(posts)==before_open,f'{width}: incomplete card shows the actual Save step and hides competing Plan without mutation')
                page.screenshot(path=str(OUT/f'simple-board-task-{width}.png'),full_page=True)
                check(case.executor.calls==baseline_calls,f'{width}: all board interactions spend zero model roles')
                context.close()
            finally:case.doCleanups()
    finally:browser.close()
check(not errors,'no dashboard JavaScript errors')
report={'status':'passed','checks':checks,'page_errors':errors,'browser_posts':posts,
        'limitation':'Owned temporary projects and synthetic role setup only. Actual HTTP backlog writes, full dashboard assets and browser interactions; no live provider/product execution.'}
(OUT/'simple-board-browser-results.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({'status':'passed','checks':len(checks),'widths':[1440,320],'errors':errors,'mutations':len(posts)}))
