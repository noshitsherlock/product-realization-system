#!/usr/bin/env python3
"""Explicit versioned planning entrypoints and real loopback HTTP; fake AI only."""
from pathlib import Path
import argparse
import contextlib
import copy
import io
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from delivery.dashboard import DashboardServer
from delivery.work import Coordinator
from delivery.work_cli import register_work_parser,handle_work
from delivery.verification_planning import VerificationPlanning
import test_work_coordinator as fixture
import test_project_tasks as task_fixtures
import test_project_setup as setup_fixtures

CRITERIA=['AC-01: A displayed count increases when activated.','AC-02: The host display is readable on the office projector.']
class PlanExecutor(fixture.FixtureExecutor):
 def __init__(self,target,method='manual'):
  super().__init__(target);self.method=method;self.overrides['product_lead']=dict(fixture.LEAD,acceptance_criteria=CRITERIA)
 def execute(self,request):
  result=super().execute(request)
  if request.role=='product_lead' and 'verification_plan' in result.report:
   rows=result.report['verification_plan']['criteria']
   rows[0].update(method='frozen_checks',assertion='The operator-frozen check observes the count transition.',check_indexes=[0],capabilities=['check.0'],prerequisites=[])
   rows[1].update(method=self.method,assertion='At the intended distance, the user reads the count and join link.',check_indexes=[],capabilities=['human.observation'] if self.method=='manual' else [],prerequisites=['You need the intended office projector and a firsthand observation.'])
   result.report_path.write_text(json.dumps(result.report))
  return result
class PlanningFixture:
 def __init__(self,method='manual',enabled=True,max_invocations=7):
  self.temp=tempfile.TemporaryDirectory();self.target=Path(self.temp.name).resolve();subprocess.run(['git','init','-q',str(self.target)],check=True,capture_output=True);(self.target/'README.md').write_text('Synthetic planning fixture\n');self.executor=PlanExecutor(self.target,method);self.work=Coordinator(self.target,'feature',self.executor);self.work.create('Small counter with explicitly deferred office observation',[[sys.executable,'-c','pass']],verification_planning=enabled,max_invocations=max_invocations);self.before=self.work.state_path.read_bytes();self.server=None
 def start(self):
  self.server=DashboardServer({'Planning fixture':self.target},port=0);self.server.daemon_threads=False;self.server.dashboard.executor_factory=lambda target:self.executor;self.thread=threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':.02},daemon=True);self.thread.start();return self.server
 def request(self,path,body=None,token=True,origin=True):
  server=self.server;headers={'Content-Type':'application/json'}
  if token:headers['X-Delivery-Token']=server.token
  if origin:headers['Origin']=f'http://127.0.0.1:{server.server_port}'
  request=urllib.request.Request(f'http://127.0.0.1:{server.server_port}'+path,data=json.dumps(body).encode() if body is not None else None,headers=headers)
  try:
   with urllib.request.urlopen(request,timeout=10) as response:return response.status,json.load(response)
  except urllib.error.HTTPError as error:
   with error:return error.code,json.load(error)
 def close(self):
  if self.server:self.server.shutdown();self.server.server_close();self.thread.join(timeout=3)
  self.temp.cleanup()
class PlanningHTTPTests(unittest.TestCase):
 def case(self,*args,**kwargs):
  case=PlanningFixture(*args,**kwargs);case.start();self.addCleanup(case.close);return case
 def test_readonly_exact_mapping_and_advisory_do_not_dispatch(self):
  case=self.case(max_invocations=2);status,payload=case.request('/api/projects/project-1/runs/feature');self.assertEqual(status,200);view=payload['run']['verification_planning'];self.assertTrue(view['approval_allowed']);self.assertEqual(view['rows'][1]['status'],'manual');self.assertGreater(view['budget']['shortfall'],0);self.assertEqual(case.work.state_path.read_bytes(),case.before);self.assertEqual(case.executor.calls,['product_lead'])
 def test_direct_approval_unresolved_is_authenticated_and_fails_before_engineering(self):
  case=self.case(method='unresolved');path='/api/projects/project-1/runs/feature/actions';body={'action':'approve','scope_hash':case.work.scope_digest(case.work.load()),'actor':'Synthetic operator'}
  self.assertEqual(case.request(path,body,token=False)[0],401);self.assertEqual(case.request(path,body,origin=False)[0],403)
  status,result=case.request(path,body);self.assertIn(status,(202,409))
  if status==202:
   for _ in range(100):
    if case.server.dashboard.job()['status']!='running':break
    time.sleep(.02)
   self.assertEqual(case.server.dashboard.job()['status'],'failed')
  self.assertEqual(case.work.load()['status'],'awaiting_scope');self.assertEqual(case.executor.calls,['product_lead']);self.assertEqual(case.work.state_path.read_bytes(),case.before)
 def test_dashboard_task_new_definition_opts_in_without_changing_old_profile(self):
  case=task_fixtures.ProjectTaskTests();case.setUp();self.addCleanup(case.doCleanups);profile=case.adopted();task=case.store.save(case.fields);before=copy.deepcopy(case.store._profile());value=case.store.reserve_plan(task['id'],task['revision'],profile['profile_hash']);record=case.store._load(task['id']);self.assertIs(record['planning']['definition']['verification_planning'],True);self.assertEqual(case.store._profile(),before)
  case.store.perform_plan(task['id'],lambda target:case.executor);state=Coordinator(case.target,value['canonical_run_id']).load();self.assertEqual(state['definition']['verification_planning'],1);self.assertEqual(state['status'],'awaiting_scope');self.assertTrue(VerificationPlanning(Coordinator(case.target,value['canonical_run_id'])).view()['enabled'])
 def test_previously_reserved_legacy_task_keeps_its_frozen_contract(self):
  case=task_fixtures.ProjectTaskTests();case.setUp();self.addCleanup(case.doCleanups);profile=case.adopted();task=case.store.save(case.fields);value=case.store.reserve_plan(task['id'],task['revision'],profile['profile_hash']);record=case.store._load(task['id']);record['planning']['definition'].pop('verification_planning');case.store._save(record)
  case.store.perform_plan(task['id'],lambda target:case.executor);state=Coordinator(case.target,value['canonical_run_id']).load();self.assertNotIn('verification_planning',state['definition']);self.assertNotIn('verification_plan',state['proposal']);self.assertEqual(state['status'],'awaiting_scope')
 def test_factory_first_feature_opts_in(self):
  case=setup_fixtures.ProjectSetupTests();case.setUp();self.addCleanup(case.doCleanups);value=case.create();target=case.workspace/setup_fixtures.FIELDS['slug'];state=Coordinator(target,'first-feature').load();self.assertEqual(state['definition']['verification_planning'],1);self.assertIn('verification_plan',state['proposal']);self.assertEqual(state['status'],'awaiting_scope')
 def test_cli_explicit_optin_and_legacy_default(self):
  for enabled in (False,True):
   with self.subTest(enabled=enabled),tempfile.TemporaryDirectory() as name:
    target=Path(name);subprocess.run(['git','init','-q',str(target)],check=True,capture_output=True);(target/'README.md').write_text('CLI fixture\n');request=target/'.git/request.txt';request.write_text('Small CLI fixture');parser=argparse.ArgumentParser();register_work_parser(parser.add_subparsers(),lambda args:None);argv=['work','start','--target',str(target),'--id','cli','--request-file',str(request),'--check',json.dumps([sys.executable,'-c','pass'])]
    if enabled:argv.append('--verification-planning')
    args=parser.parse_args(argv)
    with contextlib.redirect_stdout(io.StringIO()):handle_work(args,fixture.FixtureExecutor(target))
    state=Coordinator(target,'cli').load();self.assertEqual('verification_planning' in state['definition'],enabled);self.assertEqual('verification_plan' in state['proposal'],enabled)
if __name__=='__main__':unittest.main()
