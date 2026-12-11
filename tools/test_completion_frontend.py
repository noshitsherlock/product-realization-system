#!/usr/bin/env python3
"""Disposable browser fixtures verify completion/retest controls without executing workers."""
import copy
import json
from pathlib import Path
import sys
import unittest
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from delivery.browser_toolkit import browser_root,toolkit_status
import test_guided_verification_frontend as guided_ui
wait_js=guided_ui.wait_js

@unittest.skipUnless(toolkit_status()['available'],'Managed browser unavailable')
class CompletionFrontendTests(unittest.TestCase):
    def test_completion_and_accepted_retest_preserve_inputs_and_disclosures(self):
        from playwright.sync_api import sync_playwright
        installation=json.loads((browser_root()/'installation.json').read_text())
        with sync_playwright() as playwright:
            browser=playwright.chromium.launch(executable_path=installation['executable'])
            for width in [1440,320]:
                suite=guided_ui.GuidedFrontendIndependentTests();self.addCleanup(suite.doCleanups)
                case,_,initial,_,_,_=suite.build()
                run=copy.deepcopy(initial);candidate=run['candidate']
                run['software_completion']={'supported':True,'can_review':True,'can_approve':False,'approved':False,'candidate':candidate,'software_status':'pending','event_status':'pending','original_criterion':'Original AC-09 projector requirement','revised_criterion':'Software AC-09 readability requirement','event_item':'Intended projector: pending','review':None}
                run['checks_history']={'supported':True,'checks':[{'id':'technical','title':'Fixed technical checks','status':'pending','candidate':candidate,'can_retest':True}],'history':[]}
                cached={path:case.request(path)[1] for path in ['/api/projects','/api/intakes','/api/projects/project-1/runs','/api/projects/project-1/tasks']}
                posts=[];errors=[];jobs={"current":None}
                context=browser.new_context(viewport={'width':width,'height':900},reduced_motion='reduce');page=context.new_page();page.on('pageerror',lambda error:errors.append(str(error)))
                def route(r):
                    request=r.request;path=urlsplit(request.url).path
                    if request.method=='POST':
                        body=request.post_data_json;posts.append(body)
                        if body['action']=='review-software-completion':
                            review=dict(run['software_completion'],actor=body['actor'],candidate=candidate,review_hash='a'*64,original_scope_hash='scope',checks_digest='checks')
                            run['software_completion'].update(review=review,can_approve=True)
                            r.fulfill(status=200,json={'review':review});return
                        if body['action']=='review-checks-retest':
                            r.fulfill(status=200,json={'review':{'review_hash':'b'*64,'actor':body['actor'],'candidate':candidate,'check_id':body['check_id'],'effects':'Synthetic fixed checks; no worker executes.','environment':{'network':'none'}}});return
                        if body['action']=='run-checks-retest':
                            jobs['current']={'id':'fixture-retest','project_id':'project-1','run_id':'feature-1','action':'run-checks-retest','status':'running','error':None}
                            r.fulfill(status=202,json={'job':jobs['current']});return
                        r.fulfill(status=200,json={});return
                    if path=='/api/projects/project-1/runs/feature-1':r.fulfill(status=200,json={'run':run});return
                    if path=='/api/job':r.fulfill(status=200,json={'job':jobs['current']});return
                    if path in cached:r.fulfill(status=200,json=cached[path]);return
                    r.continue_()
                context.route('**/*',route)
                page.goto(case.server.launch_url);wait_js(page,"typeof selectProject === 'function' && state.projects.length > 0")
                page.evaluate("async()=>{await selectProject('project-1');await selectRun('feature-1');}")
                self.assertEqual(posts,[])
                page.get_by_role('button',name='Review software acceptance change',exact=True).click()
                self.assertTrue(page.locator('.software-completion details').evaluate('(e)=>e.open'))
                actor=page.locator('[name=completion-actor]');actor.fill('Fixture operator')
                page.get_by_role('button',name='Review acceptance change',exact=True).click()
                wait_js(page,"state.refs.completion.value.can_approve")
                self.assertTrue(page.get_by_role('button',name='Approve acceptance change',exact=True).is_disabled())
                actor.focus();page.evaluate('poll()');page.wait_for_timeout(150)
                self.assertEqual(actor.input_value(),'Fixture operator');self.assertTrue(actor.evaluate('(e)=>e===document.activeElement'))
                checks=page.locator('.checks-history');checks.locator('summary').first.click()
                self.assertGreaterEqual(page.locator('.checks-history select').bounding_box()['height'],44)
                page.locator('[name=retest-actor]').fill('Retest observer')
                page.get_by_role('button',name='Review retest effects',exact=True).click()
                wait_js(page,'Boolean(state.refs.checksHistory.reviewed)')
                self.assertTrue(page.get_by_role('button',name='Run reviewed retest',exact=True).is_disabled())
                page.evaluate('poll()');page.wait_for_timeout(150)
                self.assertEqual(page.locator('[name=retest-actor]').input_value(),'Retest observer')
                self.assertTrue(checks.evaluate('(e)=>e.open'))
                page.screenshot(path=f'/tmp/software-completion-{width}.png',full_page=True)
                self.assertEqual(len(posts),2)
                checks.get_by_role('checkbox',name='Run only this reviewed retest and preserve earlier results and acceptance.',exact=True).check()
                page.get_by_role('button',name='Run reviewed retest',exact=True).click()
                wait_js(page,"state.job?.action==='run-checks-retest' && state.job.status==='running'")
                self.assertIn('This retest is running. Please wait; no additional click is needed.',page.locator('.checks-retest-status').inner_text())
                self.assertTrue(page.get_by_role('button',name='Run reviewed retest',exact=True).is_disabled())
                self.assertTrue(page.get_by_role('button',name='Review retest effects',exact=True).is_disabled())
                page.evaluate("state.refs.checksHistory.form.dispatchEvent(new Event('submit',{bubbles:true,cancelable:true}))")
                page.evaluate('poll()');page.wait_for_timeout(150)
                self.assertEqual(len(posts),3)
                self.assertEqual(page.locator('[name=retest-actor]').input_value(),'Retest observer')
                self.assertTrue(checks.evaluate('(e)=>e.open'))
                jobs['current']['status']='completed'
                run['checks_history']['history']=[{'check_id':'technical','status':'passed','actor':'Retest observer','candidate':candidate,'finished_at':'2026-12-11T12:00:00Z'}]
                page.evaluate('poll()');page.wait_for_timeout(150)
                self.assertIn('Saved retest: passed',page.locator('.checks-retest-status').inner_text())
                self.assertIn('Review the saved evidence below',page.locator('.checks-retest-status').inner_text())
                run.update(status='accepted')
                run['software_completion'].update(approved=True,can_review=False,software_status='complete')
                page.evaluate('poll()');page.wait_for_timeout(150)
                page.locator('.checks-history select').select_option('event-projector')
                page.get_by_role('button',name='Open app testing for an event retest',exact=True).click()
                self.assertTrue(page.locator('#guided-try').is_visible())
                page.locator('.guided-step').filter(has_text='Record your test').click()
                page.get_by_role('button',name='Record an event retest in Checks & history',exact=True).click()
                self.assertTrue(page.locator('[name=retest-display_name]').is_visible())
                self.assertEqual(len(posts),3)

                self.assertFalse(errors,errors)
                self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth'),f'overflow at {width}px')
                context.close()
            browser.close()
if __name__=='__main__':unittest.main()
