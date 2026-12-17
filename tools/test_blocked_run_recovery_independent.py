#!/usr/bin/env python3
"""Independent HTTP recovery contracts: fixture roles, real protected coordinator/checks."""
from __future__ import annotations
import copy,hashlib,json,sys,threading,time,unittest
from dataclasses import replace
import subprocess
from unittest import mock
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from delivery.dashboard import DashboardServer
from delivery.work import WorkError
import test_dashboard as dashboard_fixture
import test_qa_dispositions_independent as disposition_fixture
import test_work_coordinator as coordinator_fixture
import test_qa_recovery_independent as generic_fixture
import test_accepted_handoff as handoff_fixture
from delivery.project_delivery import ProjectDelivery
FINDINGS=disposition_fixture.FINDINGS
LOW_QA=disposition_fixture.LOW_QA

class RecoveryIndependent(unittest.TestCase):
    def build(self,qa=None,limit=7):
        fixture=disposition_fixture.QADispositionsIndependentTests();case=fixture.build(qa=qa,max_invocations=limit)
        self.addCleanup(fixture.doCleanups)
        return self.attach(case)
    def attach(self,case):
        case.server=DashboardServer({'Independent recovery':case.target},port=0,executor_factory=lambda target:case.executor)
        case.server.daemon_threads=False  # Owned fixture waits for in-flight reads before deleting its target.
        thread=threading.Thread(target=case.server.serve_forever,kwargs={'poll_interval':.01},daemon=True);thread.start()
        def close():case.server.shutdown();case.server.server_close();thread.join(2)
        self.addCleanup(close)
        case.request=lambda path='/api/projects',body=None,**kw:dashboard_fixture.DashboardTests.request(case,path,body,**kw)
        return case
    def failed_planning(self,limit=7):
        case=coordinator_fixture.CoordinatorTests();case.setUp();self.addCleanup(case.doCleanups)
        execute=case.executor.execute
        def fail(request):
            value=execute(request)
            return replace(value,status='failed',report=None,error='Synthetic independent interrupted planning stream')
        case.executor.execute=fail
        case.start(max_invocations=limit)
        case.executor.execute=execute
        self.assertEqual((case.work.load()['status'],case.work.load()['phase']),('blocked','lead'))
        return self.attach(case)
    def generic_browser_blocked(self):
        from delivery.browser_verification import BrowserVerification
        helper=generic_fixture.QARecoveryIndependentTests();self.addCleanup(helper.doCleanups)
        report=copy.deepcopy(generic_fixture.REPORT);report['findings']=[];report['summary']='Synthetic generic web criteria need actual browser observations.'
        case=helper.build(report=report,planning=0);self.attach(case)
        # Owned view-model fixture: actual fixed checks pass; the browser recipe is
        # supported but has not yet been planned. No evidence is fabricated or saved.
        case.server.dashboard.browser_recipe_factory=lambda record: {}
        eligible=mock.patch.object(BrowserVerification,'eligible',return_value=True);eligible.start();self.addCleanup(eligible.stop)
        toolkit=mock.patch('delivery.dashboard.toolkit_status',return_value={'available':True,'status':'ready','summary':'Synthetic supported toolkit view fixture; no install or runtime call.'});toolkit.start();self.addCleanup(toolkit.stop)
        return case
    def detail(self,c):
        status,body,_=c.request('/api/projects/project-1/runs/feature-1');self.assertEqual(status,200,body);return body['run']
    def action(self,c,body,expected=202):
        status,result,_=c.request('/api/projects/project-1/runs/feature-1/actions',body);self.assertEqual(status,expected,result)
        if status==202:
            deadline=time.monotonic()+8
            while time.monotonic()<deadline:
                _,response,_=c.request('/api/job');job=response.get('job')
                if job and job['status']!='running':
                    self.assertEqual(job['status'],'completed',job);break
                time.sleep(.02)
            else:self.fail('bounded recovery job did not finish')
        return self.detail(c)
    def reasons(self,view):return {item['hash']:'Synthetic operator reviewed this exact remaining limitation; no fix or conformance claim is made.' for item in view['findings']}
    def prepare(self,c):
        run=self.detail(c);value=run['qa_disposition'];return self.action(c,{'action':'prepare-qa-disposition','candidate':run['candidate'],'reasons':self.reasons(value)})
    def test_exact_review_requires_explicit_approval_and_fresh_qa(self):
        c=self.build();before=copy.deepcopy(c.work.load());calls=list(c.executor.calls);run=self.prepare(c)
        self.assertEqual(c.executor.calls,calls);self.assertTrue(run['qa_disposition']['can_approve']);self.assertEqual(run['recovery']['next']['target'],'qa-disposition')
        review=run['qa_disposition']['review'];run=self.action(c,{'action':'approve-qa-disposition','candidate':run['candidate'],'review_hash':review['review_hash'],'actor':'Synthetic independent operator'})
        self.assertEqual(c.executor.calls,calls);self.assertEqual((c.work.load()['status'],c.work.load()['phase']),('ready','qa'));self.assertIsNone(c.work.load()['blocked_kind'])
        self.assertFalse(c.work.load().get('acceptance'));self.assertEqual(c.work.load()['fix_rounds'],before['fix_rounds'])
        with self.assertRaises(WorkError):c.work.accept(run['candidate'],'Synthetic premature accept')
    def test_exhausted_low_review_proposes_only_one_qa_step(self):
        c=self.build(limit=4);run=self.detail(c);before=copy.deepcopy(c.work.load());calls=list(c.executor.calls)
        self.assertTrue(run['qa_disposition']['can_prepare_capacity']);self.assertEqual(run['recovery']['next']['target'],'qa-disposition')
        run=self.action(c,{'action':'prepare-qa-disposition-capacity','candidate':run['candidate'],'qa_hash':run['qa_disposition']['qa_hash']})
        self.assertEqual(c.executor.calls,calls);self.assertEqual(c.work.load()['fix_rounds'],before['fix_rounds'])
        proposal=run['qa_disposition']['capacity'];self.assertIn('extension_hash',run['qa_disposition'])
        self.assertFalse(run['qa_disposition']['can_prepare']);self.assertEqual(c.work.effective_limits(c.work.load())['max_invocations'],4)
        run=self.action(c,{'action':'approve-extension','extension_hash':run['qa_disposition']['extension_hash'],'actor':'Synthetic exact capacity reviewer'})
        self.assertEqual(c.executor.calls,calls);self.assertEqual(c.work.effective_limits(c.work.load())['max_invocations'],5)
        self.assertTrue(run['qa_disposition']['can_prepare']);self.assertEqual(c.work.load()['fix_rounds'],before['fix_rounds'])
    def test_other_severities_or_failed_criteria_never_offer_low_review(self):
        for report in [dict(copy.deepcopy(LOW_QA),findings=[dict(FINDINGS[0],severity='medium')]),dict(copy.deepcopy(LOW_QA),blockers=['Unresolved real blocker'])]:
            with self.subTest(report=report):
                c=self.build(qa=report);run=self.detail(c);self.assertFalse(run['qa_disposition']['can_prepare']);self.assertFalse(run['qa_disposition']['can_approve']);self.assertFalse(run['qa_disposition']['can_prepare_capacity'])
    def test_source_change_invalidates_prepared_review_without_spending_ai(self):
        c=self.build();run=self.prepare(c);calls=list(c.executor.calls);candidate=run['candidate'];review=run['qa_disposition']['review']['review_hash']
        (c.target/'feature.txt').write_text('Synthetic changed source after review')
        self.action(c,{'action':'approve-qa-disposition','candidate':candidate,'review_hash':review,'actor':'Synthetic stale operator'},expected=409)
        self.assertEqual(c.executor.calls,calls);self.assertFalse(c.work.load().get('acceptance'));self.assertFalse(self.detail(c)['qa_disposition']['can_approve'])
    def test_missing_reason_or_wrong_hash_does_not_create_authority(self):
        c=self.build();run=self.detail(c);calls=list(c.executor.calls)
        self.action(c,{'action':'prepare-qa-disposition','candidate':run['candidate'],'reasons':{}},expected=409)
        self.assertEqual(c.executor.calls,calls);self.assertFalse(c.work.load().get('qa_disposition'))
    def test_acceptance_never_implies_commit_push_or_deployment(self):
        c=self.build();run=self.prepare(c)
        run=self.action(c,{'action':'approve-qa-disposition','candidate':run['candidate'],'review_hash':run['qa_disposition']['review']['review_hash'],'actor':'Synthetic independent operator'})
        c.executor.overrides['qa']=dict(copy.deepcopy(LOW_QA),verdict='accept')
        state=c.work.resume();self.assertEqual(state['status'],'awaiting_acceptance')
        c.work.accept(state['expected_fingerprint'],'Synthetic fixture acceptance operator')
        current=self.detail(c)['recovery']['delivery']
        self.assertNotEqual(current['accepted']['status'],'not_recorded')
        for name in ['commit','push','deployed']:self.assertEqual(current[name]['status'],'not_recorded',current)

    def test_absolute_ceiling_projection_offers_honest_closure(self):
        from delivery.recovery import apply_recovery
        c=self.build(limit=4);run=copy.deepcopy(self.detail(c))
        # Presentation fixture only; no protected state or real limit is changed.
        run['budgets']['effective']['max_invocations']=20;run['budgets']['consumed']['max_invocations']=20
        run['qa_disposition'].update(can_prepare=False,can_approve=False,can_prepare_capacity=False,can_approve_capacity=False,status='capacity',reason='Absolute AI-step ceiling reached.')
        run['run_closure']['can_close']=True
        apply_recovery(run)
        self.assertEqual(run['recovery']['next']['target'],'closure')
        self.assertTrue(run['recovery']['next']['enabled'])
        self.assertFalse(c.work.load().get('acceptance'))

    def test_failed_planning_http_retry_spends_one_step_and_preserves_history(self):
        c=self.failed_planning();before=copy.deepcopy(c.work.load());run=self.detail(c);value=run['planning_retry']
        self.assertTrue(value['available']);self.assertEqual(self.detail(c)['planning_retry']['review_hash'],value['review_hash'])
        source_status_before=subprocess.check_output(['git','-C',str(c.target),'status','--porcelain'])
        source_before={str(path.relative_to(c.target)):hashlib.sha256(path.read_bytes()).hexdigest() for path in c.target.rglob('*') if path.is_file() and '.git' not in path.relative_to(c.target).parts}
        calls=list(c.executor.calls);first_attempt=copy.deepcopy(before['attempts'][0]);limits=copy.deepcopy(c.work.effective_limits(before))
        run=self.action(c,{'action':'retry-planning','candidate':value['candidate'],'attempt':value['attempt'],'review_hash':value['review_hash'],'actor':'Synthetic independent retry operator'})
        state=c.work.load();self.assertEqual(state['status'],'awaiting_scope');self.assertEqual(state['attempts'][0],first_attempt)
        self.assertEqual(len(state['attempts']),len(before['attempts'])+1);self.assertEqual(c.executor.calls,calls+['product_lead'])
        self.assertEqual(c.work.effective_limits(state),limits);self.assertEqual(state['fix_rounds'],before['fix_rounds'])
        self.assertEqual(subprocess.check_output(['git','-C',str(c.target),'status','--porcelain']),source_status_before)
        self.assertEqual({str(path.relative_to(c.target)):hashlib.sha256(path.read_bytes()).hexdigest() for path in c.target.rglob('*') if path.is_file() and '.git' not in path.relative_to(c.target).parts},source_before)
        self.assertFalse(state.get('approval'));self.assertFalse(state.get('acceptance'))
        events=[event for event in state['events'] if event['event']=='planning.retry_requested'];self.assertEqual(len(events),1)
        self.assertEqual(events[0]['detail']['actor'],'Synthetic independent retry operator')
    def test_failed_planning_http_retry_rejects_stale_identity_exhaustion_and_no_actor(self):
        for variant in ['attempt','boolean_attempt','hash','candidate','source','exhausted','no_actor','missing_actor']:
            with self.subTest(variant=variant):
                c=self.failed_planning(limit=1 if variant=='exhausted' else 7);run=self.detail(c);value=run['planning_retry'];state=copy.deepcopy(c.work.load());calls=list(c.executor.calls)
                body={'action':'retry-planning','candidate':value['candidate'] or run['candidate'],'attempt':value['attempt'] or 1,'review_hash':value['review_hash'] or '0'*64,'actor':'Synthetic rejected retry operator'}
                if variant=='attempt':body['attempt']+=1
                elif variant=='boolean_attempt':body['attempt']=True
                elif variant=='hash':body['review_hash']='0'*64
                elif variant=='candidate':body['candidate']='0'*64
                elif variant=='source':(c.target/'external-source-change.txt').write_text('Synthetic source changed after planning failure')
                elif variant=='no_actor':body['actor']='  '
                elif variant=='missing_actor':del body['actor']
                status,result,_=c.request('/api/projects/project-1/runs/feature-1/actions',body)
                self.assertIn(status,(400,409),result);self.assertEqual(c.executor.calls,calls)
                current=c.work.load();self.assertEqual(current['attempts'],state['attempts']);self.assertEqual(current['fix_rounds'],state['fix_rounds'])
                self.assertFalse(current.get('approval'));self.assertFalse(current.get('acceptance'));self.assertFalse(any(event['event']=='planning.retry_requested' for event in current['events']))

    def test_generic_missing_browser_observations_route_to_browser_not_event_checks(self):
        c=self.generic_browser_blocked();before=c.work.state_path.read_bytes();calls=list(c.executor.calls);run=self.detail(c)
        self.assertFalse(run['quiz_verification']['supported'])
        self.assertTrue(run['browser_verification']['available']);self.assertTrue(run['browser_verification']['can_prepare'])
        self.assertTrue(c.work.load()['check_results']);self.assertTrue(all(check['returncode']==0 for check in c.work.load()['check_results']))
        self.assertEqual(run['presentation']['guidance']['target'],'browser')
        self.assertEqual(run['recovery']['next']['target'],'browser')
        self.assertNotIn('projector',run['recovery']['why'].lower());self.assertNotIn('forefront',run['recovery']['why'].lower())
        self.assertEqual(c.work.state_path.read_bytes(),before);self.assertEqual(c.executor.calls,calls)

    def test_unborn_exact_acceptance_routes_to_reviewable_local_save_without_writes(self):
        helper=handoff_fixture.HandoffTests();helper.setUp();self.addCleanup(helper.doCleanups)
        handoff=helper.accept();before=handoff.work.state_path.read_bytes();calls=list(handoff.work.executor.calls)
        index=helper.target/'.git/index';self.assertFalse(index.exists())
        delivery=ProjectDelivery(helper.target).view();row=delivery['items'][0]
        self.assertIsNone(delivery['local']['head']);self.assertFalse(row['is_historical']);self.assertEqual(row['next_action']['label'],'Review local save')
        self.assertIsNone(row['commit']);self.assertFalse(index.exists());self.assertEqual(handoff.work.state_path.read_bytes(),before)
        review=helper.review(handoff);self.assertTrue(review['review_hash'])
        self.assertFalse(index.exists());self.assertFalse(handoff.receipt_path.exists());self.assertEqual(handoff.work.state_path.read_bytes(),before);self.assertEqual(handoff.work.executor.calls,calls)
    def test_unborn_source_drift_or_staging_does_not_authorize_a_local_save(self):
        for variant in ['source','staged']:
            with self.subTest(variant=variant):
                helper=handoff_fixture.HandoffTests();helper.setUp();self.addCleanup(helper.doCleanups);handoff=helper.accept()
                if variant=='source':(helper.target/'README.md').write_text('Synthetic independent source drift after acceptance')
                else:helper.git('add','README.md')
                index=helper.target/'.git/index';before_index=index.read_bytes() if index.exists() else None;before=handoff.work.state_path.read_bytes();calls=list(handoff.work.executor.calls)
                delivery=ProjectDelivery(helper.target).view();row=delivery['items'][0]
                self.assertTrue(row['is_historical']);self.assertEqual(row['next_action']['label'],'Inspect accepted version history');self.assertIsNone(row['commit'])
                with self.assertRaises(WorkError):helper.review(handoff)
                self.assertEqual(index.read_bytes() if index.exists() else None,before_index);self.assertEqual(handoff.work.state_path.read_bytes(),before);self.assertFalse(handoff.receipt_path.exists());self.assertEqual(handoff.work.executor.calls,calls)

    def test_http_authority_still_required(self):
        c=self.build();run=self.detail(c);body={'action':'prepare-qa-disposition','candidate':run['candidate'],'reasons':self.reasons(run['qa_disposition'])}
        for headers in [{'token':False},{'origin':False}]:
            status,_,_=c.request('/api/projects/project-1/runs/feature-1/actions',body,**headers);self.assertIn(status,(401,403))
        self.assertFalse(c.work.load().get('qa_disposition'))

if __name__=='__main__':unittest.main(verbosity=2)
