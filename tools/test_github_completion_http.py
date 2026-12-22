#!/usr/bin/env python3
"""Local HTTP/session/strict-action routing; scripted owners, no GitHub."""
from pathlib import Path
import sys
import threading
import unittest
from unittest import mock
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
import test_dashboard as fixtures
class ScriptedOwner:
    calls=[]
    gate=None
    def __init__(self, work):self.work=work
    def view(self):return dict(status='needs_setup',can_review=True,can_execute=True,can_reconcile=False,review=None,receipt=None)
    def review(self,*args):
        self.calls.append(('review',args))
        if self.gate:self.gate.wait(timeout=5)
    def execute(self,*args):self.calls.append(('execute',args))
    def reconcile(self,*args):self.calls.append(('reconcile',args))
    def close_review(self,*args):self.calls.append(('close',args))
class CompletionHTTPTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.DashboardTests('test_exact_local_commit_handoff_is_model_free_and_preserves_acceptance');self.fixture.setUp();self.addCleanup(self.fixture.doCleanups);self.addCleanup(self.fixture.tearDown);self.fixture.start()
        state=self.fixture.work.load();state=self.fixture.work.approve(self.fixture.work.scope_digest(state),'Tester');self.fixture.work.accept(state['expected_fingerprint'],'Tester');self.fixture.server.dashboard.executor_factory=None
        self.before=self.fixture.work.state_path.read_bytes();ScriptedOwner.calls=[];ScriptedOwner.gate=None
        for name in ['GitHubSetup','PRMerge']:
            patch=mock.patch('delivery.dashboard.'+name,ScriptedOwner);patch.start();self.addCleanup(patch.stop)
    def test_exact_routes_and_no_model_or_acceptance_change(self):
        f=self.fixture
        bodies=[dict(action='review-github-setup',mode='create',repository='tester/project',visibility='private'),dict(action='execute-github-setup',review_hash='a'*64,actor='Tester'),dict(action='reconcile-github-setup',actor='Tester'),dict(action='close-github-setup',review_hash='c'*64,actor='Tester'),dict(action='review-pr-merge',operation='ready',email=''),dict(action='review-pr-merge',operation='merge',email='test@example.test'),dict(action='execute-pr-merge',review_hash='b'*64,actor='Tester'),dict(action='reconcile-pr-merge',actor='Tester')]
        for body in bodies:
            self.assertEqual(f.action(**body)[0],202,body);self.assertEqual(f.wait_job()['status'],'completed')
        self.assertEqual(len(ScriptedOwner.calls),8);self.assertEqual(f.work.state_path.read_bytes(),self.before)
    def test_auth_origin_and_strict_fields(self):
        f=self.fixture;path='/api/projects/project-1/runs/feature-1/actions';body=dict(action='review-github-setup',mode='create',repository='tester/project',visibility='private')
        self.assertEqual(f.request(path,token=False,body=body)[0],401)
        self.assertEqual(f.request(path,origin=False,body=body)[0],403)
        for bad in [dict(body,argv=['unsafe']),dict(body,visibility=True),dict(action='execute-github-setup',review_hash='a'*64,actor=''),dict(action='review-pr-merge',operation='merge',email='test@example.test',admin=True)]:
            self.assertEqual(f.action(**bad)[0],409)
        self.assertEqual(ScriptedOwner.calls,[])
    def test_preview_and_duplicate_actions_are_blocked(self):
        f=self.fixture;body=dict(action='review-github-setup',mode='create',repository='tester/project',visibility='private')
        with mock.patch.object(f.server.dashboard,'_preview_busy',return_value=True):self.assertEqual(f.action(**body)[0],409)
        gate=threading.Event();ScriptedOwner.gate=gate;self.addCleanup(gate.set)
        self.assertEqual(f.action(**body)[0],202);self.assertEqual(f.action(**body)[0],409);gate.set();self.assertEqual(f.wait_job()['status'],'completed');self.assertEqual(len(ScriptedOwner.calls),1)
    def test_offline_views_expose_controls_without_dispatch(self):
        f=self.fixture;value=f.detail();self.assertIn('github_setup',value);self.assertIn('pr_merge',value);self.assertEqual(ScriptedOwner.calls,[])
if __name__=='__main__':unittest.main()
