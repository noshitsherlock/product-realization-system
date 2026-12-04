#!/usr/bin/env python3
"""Independent nonaccepting closure contracts; only disposable fixture roles run."""
from __future__ import annotations
import copy
import json
import http.client
import threading
import time
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from delivery.work import Coordinator,WorkError,digest,source_fingerprint
from delivery.run_closure import RunClosure,limits_view
from delivery.project_tasks import TaskStore
from delivery.browser_verification import BrowserVerification
from test_work_coordinator import FixtureExecutor,QA,CRITERION
from test_browser_verification import PLAN

FIELDS={'title':'Resolve remaining observation','problem':'Unresolved observation','outcome':'Continue only after normal planning and scope review.','priority':'normal'}

class RunClosureTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.target=Path(self.temp.name).resolve()/'product';self.target.mkdir()
        subprocess.run(['git','init','-q',str(self.target)],check=True)
        (self.target/'README.md').write_text('Disposable closure fixture\n')
        self.executor=FixtureExecutor(self.target)
        self.work=Coordinator(self.target,'closure-fixture',self.executor)

    def exhausted(self,absolute=False):
        if absolute:
            self.executor.overrides['qa']=dict(QA,verdict='blocked',blockers=['Unresolved synthetic observation.'],acceptance=[dict(criterion=CRITERION,verdict='blocked',evidence='Missing observation.')])
        state=self.work.create('Implement the fixture',[[sys.executable,'-c','pass']],max_invocations=20 if absolute else 1)
        state=self.work.approve(self.work.scope_digest(state),'fixture-only')
        if absolute:
            for _ in range(18):
                state=self.work.resume('Synthetic prerequisite inspected; unresolved fixture evidence remains.')
        self.assertEqual(state['blocked_kind'],'limit')
        return state

    def close(self,state=None,**changes):
        state=state or self.work.load()
        return self.work.close_not_accepted(changes.get('candidate',state['expected_fingerprint']),changes.get('actor','Synthetic closer'),changes.get('reason','Unresolved evidence cannot be completed within this run.'))

    def test_absolute_ceiling_closure_preserves_frozen_evidence_and_has_no_execution_effect(self):
        before=self.exhausted(absolute=True)
        self.assertEqual(len(before['attempts']),20)
        self.assertTrue(limits_view(self.work,before)['absolute_ceiling'])
        frozen={key:copy.deepcopy(before.get(key)) for key in ('attempts','not_started_attempts','reports','check_results','definition','approval','extensions','host_verification_receipt','expected_fingerprint')}
        calls=list(self.executor.calls);source=source_fingerprint(self.target)
        with mock.patch.object(self.executor,'execute',side_effect=AssertionError('Closure dispatched a role')),mock.patch.object(self.executor,'check_command',side_effect=AssertionError('Closure started checks')):
            closed=self.close(before)
        self.assertEqual(closed['status'],'closed_not_accepted')
        self.assertFalse(closed.get('acceptance'))
        self.assertEqual(source_fingerprint(self.target),source)
        self.assertEqual(self.executor.calls,calls)
        self.assertEqual({key:closed.get(key) for key in frozen},frozen)
        self.assertEqual(self.work.load()['closure'],closed['closure'])
        self.assertFalse(limits_view(self.work,closed)['can_close'])
        self.assertNotEqual(closed['reports']['qa']['verdict'],'accept')
        from delivery.accepted_handoff import AcceptedHandoff
        self.assertFalse(AcceptedHandoff(self.work).view()['can_review'])
        self.assertNotEqual(subprocess.run(['git','-C',str(self.target),'rev-parse','--verify','HEAD'],capture_output=True).returncode,0)

    def test_five_fix_absolute_ceiling_closes_without_reissuing_remaining_role_capacity(self):
        self.executor.overrides['qa']=dict(QA,verdict='changes_requested',
            findings=[dict(severity='major',description='Synthetic unresolved behavior.',path='feature.txt')],
            acceptance=[dict(criterion=CRITERION,verdict='fail',evidence='Synthetic repeated failing criterion.')])
        state=self.work.create('Implement fixture',[[sys.executable,'-c','pass']],max_invocations=20,fix_limit=5)
        state=self.work.approve(self.work.scope_digest(state),'fixture-only')
        self.assertEqual(state['blocked_kind'],'limit')
        self.assertEqual(state['fix_rounds'],5)
        self.assertLess(len(state['attempts']),20)
        view=limits_view(self.work,state)
        self.assertTrue(view['absolute_ceiling']);self.assertFalse(view['can_extend'])
        before=list(self.executor.calls)
        closed=self.close(state)
        with self.assertRaises(WorkError):self.work.extend(max_invocations=20,fix_limit=5,reason='No reset is allowed.')
        self.assertEqual(self.executor.calls,before)
        self.assertEqual(closed['fix_rounds'],5)
        self.assertEqual(self.work.load()['status'],'closed_not_accepted')

    def test_invalid_decisions_and_unexhausted_or_pending_work_cannot_close(self):
        state=self.exhausted()
        for change in ({'candidate':'0'*64},{'actor':''},{'actor':'A\nB'},{'actor':'λ'*201},{'reason':''},{'reason':'bad\0reason'},{'candidate':None}):
            with self.subTest(change=change),self.assertRaises(WorkError):self.close(state,**change)
        for update in ({'status':'awaiting_scope','blocked_kind':None},{'inflight':{'role':'engineer'}},{'status':'blocked','blocked_kind':'prerequisite'}):
            changed=copy.deepcopy(state);changed.update(update)
            self.work.save(changed,'fixture.controlled_state')
            with self.subTest(update=update),self.assertRaises(WorkError):self.close(changed)
        self.work.save(state,'fixture.restore')
        host=self.work.directory/'verification';host.mkdir(exist_ok=True)
        (host/'journal.json').write_text(json.dumps({'status':'running'}))
        with self.assertRaises(WorkError):self.close(state)

    def test_close_is_exactly_idempotent_and_saved_candidate_drift_is_never_adopted(self):
        state=self.exhausted();saved=state['expected_fingerprint']
        (self.target/'operator-file.txt').write_text('Unadopted current worktree change\n')
        subprocess.run(['git','-C',str(self.target),'add','README.md'],check=True)
        subprocess.run(['git','-C',str(self.target),'-c','user.name=Synthetic Fixture','-c','user.email=fixture@example.test','commit','-qm','Disposable fixture HEAD drift'],check=True)
        head=subprocess.check_output(['git','-C',str(self.target),'rev-parse','HEAD'])
        current=source_fingerprint(self.target);self.assertNotEqual(saved,current)
        closed=self.close(state);bytes_before=self.work.state_path.read_bytes()
        self.assertEqual(closed['expected_fingerprint'],saved)
        self.assertEqual(source_fingerprint(self.target),current)
        self.assertEqual(subprocess.check_output(['git','-C',str(self.target),'rev-parse','HEAD']),head)
        repeated=self.close(closed)
        self.assertEqual(repeated['closure'],closed['closure'])
        self.assertEqual(self.work.state_path.read_bytes(),bytes_before)
        for change in ({'actor':'Different actor'},{'reason':'Different reason'}):
            with self.subTest(change=change),self.assertRaises(WorkError):self.close(closed,**change)
        for action in (lambda:self.work.resume('Reopen closed fixture'),lambda:self.work.recover('Recover closed fixture', True),lambda:self.work.accept(saved,'Synthetic accept actor')):
            with self.assertRaises(WorkError):action()
        self.assertEqual(self.work.state_path.read_bytes(),bytes_before)

    def test_closed_record_detects_evidence_budget_and_qa_tampering(self):
        state=self.close(self.exhausted())
        original=self.work.state_path.read_bytes()
        for key,value in (('attempts',[]),('reports',{}),('check_results',[{'tampered':True}]),('fix_rounds',4),('approval',None),('host_verification_receipt','changed-receipt')):
            changed=copy.deepcopy(state);changed[key]=value
            self.work.state_path.write_text(json.dumps(changed))
            with self.subTest(key=key),self.assertRaises(WorkError):self.work.load()
            self.work.state_path.write_bytes(original)

    def test_followup_is_explicit_linked_draft_and_retry_never_overwrites_edited_task(self):
        state=self.close(self.exhausted());hash_=state['closure']['closure_hash']
        store=TaskStore(self.target)
        self.assertIsNone(store.followup_for(self.work.run_id,hash_))
        original=self.work.state_path.read_bytes();calls=list(self.executor.calls);source=source_fingerprint(self.target)
        task=store.create_followup(self.work.run_id,hash_,'Synthetic task actor',FIELDS)
        self.assertEqual(task['run_ids'],[])
        self.assertIsNone(task.get('planning'))
        self.assertEqual(task['source_closure']['candidate'],state['expected_fingerprint'])
        self.assertEqual(task['source_closure']['closure_hash'],hash_)
        edited=store.save(dict(FIELDS,title='Edited operator follow-up'),task['id'],task['revision'])
        retry=store.create_followup(self.work.run_id,hash_,'Synthetic retry actor',dict(FIELDS,title='Would overwrite edited draft'))
        self.assertEqual(retry['id'],edited['id']);self.assertEqual(retry['fields'],edited['fields'])
        self.assertEqual(len(store._values()),1)
        self.assertEqual(self.work.state_path.read_bytes(),original)
        self.assertEqual(self.executor.calls,calls);self.assertEqual(source_fingerprint(self.target),source)
        for actor,hash_value in (('',hash_),('A\nB',hash_),('Actor','0'*64)):
            with self.subTest(actor=actor,hash=hash_value),self.assertRaises(WorkError):store.create_followup(self.work.run_id,hash_value,actor,FIELDS)

class ClosureSurfaceTests(unittest.TestCase):
    setUp=RunClosureTests.setUp
    exhausted=RunClosureTests.exhausted

    def server(self):
        from delivery.dashboard import DashboardServer
        server=DashboardServer({'Fixture':self.target},port=0,executor_factory=None)
        thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':0.01},daemon=True);thread.start()
        def cleanup():
            server.shutdown();thread.join(2);server.server_close()
        self.addCleanup(cleanup)
        return server

    def request(self,server,body=None,token=True,origin=True,path=None):
        headers={'Content-Type':'application/json'}
        if token:headers['X-Delivery-Token']=server.token
        if origin:headers['Origin']=server.origin
        connection=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=3)
        try:
            connection.request('POST' if body is not None else 'GET',path or '/api/projects/project-1/runs/closure-fixture/actions',body=json.dumps(body) if body is not None else None,headers=headers)
            response=connection.getresponse();return response.status,json.loads(response.read())
        finally:connection.close()

    def wait(self,server):
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            _,value=self.request(server,path='/api/job')
            if value.get('job') and value['job']['status']!='running':return value['job']
            time.sleep(.01)
        self.fail('Closure HTTP job did not finish in three seconds')

    def test_http_authority_strict_payload_busy_and_inert_reads_without_executor(self):
        state=self.exhausted();server=self.server();before=self.work.state_path.read_bytes();calls=list(self.executor.calls)
        body=dict(action='close-unaccepted',candidate=state['expected_fingerprint'],actor='Synthetic HTTP actor',reason='No remaining approved capacity.')
        self.assertEqual(self.request(server,body,token=False)[0],401)
        self.assertEqual(self.request(server,body,origin=False)[0],403)
        self.assertEqual(self.request(server,dict(body,extra='unauthorized'))[0],409)
        self.assertEqual(self.request(server,dict(body,candidate='0'*64))[0],202)
        self.assertEqual(self.wait(server)['status'],'failed')
        self.assertEqual(self.work.state_path.read_bytes(),before)
        # A normal active job prevents simultaneous terminal authority changes.
        future=mock.Mock();future.done.return_value=False
        server.dashboard._future=future;server.dashboard._job={'status':'running','id':'synthetic-busy'}
        self.assertEqual(self.request(server,body)[0],409)
        server.dashboard._future=None;server.dashboard._job=None
        for _ in range(2):
            code,detail=self.request(server,path='/api/projects/project-1/runs/closure-fixture')
            self.assertEqual(code,200);self.assertTrue(detail['run']['run_closure']['can_close'])
        self.assertEqual(self.work.state_path.read_bytes(),before)
        self.assertEqual(self.request(server,body)[0],202)
        self.assertEqual(self.wait(server)['status'],'completed')
        closed=self.work.load();self.assertEqual(closed['status'],'closed_not_accepted')
        code,detail=self.request(server,path='/api/projects/project-1/runs/closure-fixture')
        self.assertEqual(code,200);self.assertFalse(detail['run'].get('accepted_handoff',{}).get('can_review',False))
        follow=dict(action='create-follow-up',closure_hash=closed['closure']['closure_hash'],actor='Synthetic HTTP follow-up actor',fields=FIELDS)
        self.assertEqual(self.request(server,dict(follow,command=['forbidden']))[0],409)
        self.assertEqual(self.request(server,follow)[0],202);self.assertEqual(self.wait(server)['status'],'completed')
        self.assertEqual(self.executor.calls,calls)
        self.assertEqual(self.work.load()['status'],'closed_not_accepted')
        self.assertEqual(len(TaskStore(self.target)._values()),1)

    def test_cli_terminal_actions_ignore_broken_ai_configuration_and_preserve_worktree(self):
        state=self.exhausted()
        (self.target/'unadopted-cli.txt').write_text('Synthetic operator drift is not adopted by closure.\n')
        source=source_fingerprint(self.target)
        self.assertNotEqual(source,state['expected_fingerprint'])
        config=self.target.parent/'broken-execution.json';config.write_text('{ malformed JSON')
        fields=self.target.parent/'followup.json';fields.write_text(json.dumps(FIELDS))
        common=['--target',str(self.target),'--id',self.work.run_id,'--execution-config',str(config)]
        result=subprocess.run([sys.executable,'-m','delivery.cli','work','close-unaccepted',*common,'--candidate',state['expected_fingerprint'],'--actor','Synthetic CLI actor','--reason','Ceiling reached.'],cwd=ROOT,capture_output=True,text=True,timeout=5)
        self.assertEqual(result.returncode,0,result.stderr)
        closed=self.work.load();self.assertEqual(closed['status'],'closed_not_accepted')
        result=subprocess.run([sys.executable,'-m','delivery.cli','work','create-follow-up',*common,'--closure-hash',closed['closure']['closure_hash'],'--actor','Synthetic CLI follow-up actor','--fields-file',str(fields)],cwd=ROOT,capture_output=True,text=True,timeout=5)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(len(TaskStore(self.target)._values()),1)
        self.assertEqual(source_fingerprint(self.target),source)
        self.assertEqual(self.work.load()['status'],'closed_not_accepted')

    def blocked_with_capacity(self):
        self.executor.overrides['qa']=dict(QA,verdict='blocked',blockers=['Synthetic missing observation.'],acceptance=[dict(criterion=CRITERION,verdict='blocked',evidence='Not observed.')])
        state=self.work.create('Implement the fixture',[[sys.executable,'-c','pass']],max_invocations=7)
        state=self.work.approve(self.work.scope_digest(state),'fixture-only')
        self.assertEqual((state['status'],state['blocked_kind']),('blocked','prerequisite'))
        self.assertLess(len(state['attempts']),7)
        return state

    def retire(self,state,**changes):
        return self.work.retire(changes.get('candidate',state['expected_fingerprint']),changes.get('actor','Synthetic retirer'),changes.get('reason','No longer wanted after source drift.'))

    def test_retire_closes_stopped_run_with_capacity_even_after_source_drift(self):
        state=self.blocked_with_capacity();saved=state['expected_fingerprint'];calls=list(self.executor.calls)
        view=limits_view(self.work,state)
        self.assertTrue(view['can_retire']);self.assertFalse(view['can_close'])
        with self.assertRaises(WorkError):self.work.close_not_accepted(state['expected_fingerprint'],'Synthetic closer','Capacity remains.')
        subprocess.run(['git','-C',str(self.target),'add','-A'],check=True)
        subprocess.run(['git','-C',str(self.target),'-c','user.name=Synthetic Fixture','-c','user.email=fixture@example.test','commit','-qm','Operator commit causes drift'],check=True)
        self.assertNotEqual(source_fingerprint(self.target),saved)
        with self.assertRaises(WorkError):self.work.resume('Drift blocks ordinary continuation.')
        retired=self.retire(state)
        self.assertEqual(retired['status'],'closed_not_accepted')
        self.assertEqual(retired['closure']['binding']['trigger'],'retired')
        self.assertEqual(retired['expected_fingerprint'],saved)
        self.assertEqual(self.executor.calls,calls)
        self.assertFalse(limits_view(self.work,retired)['can_retire'])
        self.assertEqual(self.retire(retired)['closure'],retired['closure'])
        for action in (lambda:self.work.resume('Reopen retired fixture'),lambda:self.work.recover('Recover retired fixture',True),lambda:self.work.accept(saved,'Synthetic accept actor')):
            with self.assertRaises(WorkError):action()
        self.assertEqual(self.work.load()['closure'],retired['closure'])

    def test_retire_refuses_running_interrupted_and_acceptance_pending_work(self):
        state=self.blocked_with_capacity()
        for update in ({'inflight':{'role':'engineer'}},{'status':'running','blocked_kind':None},{'status':'interrupted'},{'status':'awaiting_acceptance','blocked_kind':None}):
            changed=copy.deepcopy(state);changed.update(update)
            self.work.save(changed,'fixture.controlled_state')
            with self.subTest(update=update):
                self.assertFalse(limits_view(self.work,changed)['can_retire'])
                with self.assertRaises(WorkError):self.retire(changed)
        self.work.save(state,'fixture.restore')
        for change in ({'candidate':'0'*64},{'actor':''},{'reason':''}):
            with self.subTest(change=change),self.assertRaises(WorkError):self.retire(state,**change)

    def test_http_retire_is_offered_only_when_close_is_not_and_records_retired(self):
        state=self.blocked_with_capacity();server=self.server();calls=list(self.executor.calls)
        code,detail=self.request(server,path='/api/projects/project-1/runs/closure-fixture')
        self.assertEqual(code,200)
        closure=detail['run']['run_closure'];self.assertTrue(closure['can_retire']);self.assertFalse(closure['can_close'])
        body=dict(action='retire',candidate=state['expected_fingerprint'],actor='Synthetic HTTP retirer',reason='Superseded by a new task.')
        self.assertEqual(self.request(server,dict(body,extra='x'))[0],409)
        self.assertEqual(self.request(server,dict(body,action='close-unaccepted'))[0],202)
        self.assertEqual(self.wait(server)['status'],'failed')
        self.assertEqual(self.request(server,body)[0],202)
        self.assertEqual(self.wait(server)['status'],'completed')
        code,detail=self.request(server,path='/api/projects/project-1/runs/closure-fixture')
        self.assertEqual(detail['run']['status'],'closed_not_accepted')
        self.assertEqual(detail['run']['presentation']['status_label'],'Retired')
        self.assertEqual(self.executor.calls,calls)

    def test_exhausted_runs_keep_close_and_do_not_offer_retire_in_dashboard(self):
        self.exhausted();server=self.server()
        _,detail=self.request(server,path='/api/projects/project-1/runs/closure-fixture')
        self.assertTrue(detail['run']['run_closure']['can_close']);self.assertFalse(detail['run']['run_closure']['can_retire'])

if __name__=='__main__':unittest.main()
