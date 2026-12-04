#!/usr/bin/env python3
"""Disposable coordinator revisions; no actual models or product approvals."""
from pathlib import Path
import argparse
import copy
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from delivery.work import Coordinator, WorkError, digest, source_fingerprint
from delivery.work_cli import register_work_parser, handle_work
from test_work_coordinator import FixtureExecutor, LEAD


class ScopeRevisionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name).resolve();self.target=self.base/'project';self.target.mkdir()
        subprocess.run(['git','init','-q',str(self.target)],check=True)
        (self.target/'README.md').write_text('Synthetic source\n')
        self.executor=FixtureExecutor(self.target);self.work=Coordinator(self.target,'revision',self.executor)
    def start(self,**limits):
        return self.work.create('Synthetic feature',[[sys.executable,'-c','pass']],**limits)
    def revise(self,state,feedback='  Make the proposed behavior clearer.\nKeep all frozen checks.  '):
        return self.work.revise_scope(self.work.scope_digest(state),'Reviewer',feedback)
    def test_legacy_digest_unchanged_and_identical_revisions_get_unique_lineage(self):
        initial=self.start();old_hash=self.work.scope_digest(initial)
        self.assertEqual(old_hash,digest(dict(target=initial['target'],run_id='revision',
            definition_digest=initial['definition_digest'],proposal=initial['proposal'],source=initial['expected_fingerprint'])))
        definition=copy.deepcopy(initial['definition']);source=source_fingerprint(self.target)
        first=self.revise(initial);second=self.revise(first)
        self.assertEqual(self.executor.calls,['product_lead']*3)
        self.assertEqual(first['proposal'],initial['proposal']);self.assertEqual(second['proposal'],initial['proposal'])
        self.assertEqual(len({old_hash,self.work.scope_digest(first),self.work.scope_digest(second)}),3)
        history=self.work.scope_revision_view()['history'];self.assertEqual(history[1]['parent_scope_hash'],self.work.scope_digest(first))
        self.assertEqual(history[0]['previous_proposal'],initial['proposal']);self.assertEqual(history[1]['previous_proposal'],first['proposal'])
        self.assertEqual(second['definition'],definition);self.assertEqual(source_fingerprint(self.target),source)
        self.assertEqual(len(list((self.work.directory/'reports').glob('*product_lead.json'))),3)
    def test_feedback_is_exact_attributed_data_and_engineering_waits_fresh_approval(self):
        state=self.start();old_hash=self.work.scope_digest(state);definition=copy.deepcopy(state['definition'])
        feedback='  More readable scope.\nDo not alter limits.\t '
        revised=self.revise(state,feedback)
        self.assertIn(feedback,self.executor.prompts[-1][1])
        history=self.work.scope_revision_view()['history'];self.assertEqual(history[-1]['feedback'],feedback)
        self.assertEqual(history[-1]['actor'],'Reviewer');self.assertEqual(history[-1]['status'],'completed')
        self.assertEqual(revised['definition'],definition);self.assertEqual(revised['status'],'awaiting_scope')
        with self.assertRaises(WorkError):self.work.approve(old_hash,'Reviewer')
        self.assertEqual(self.executor.calls,['product_lead','product_lead'])
        completed=self.work.approve(self.work.scope_digest(revised),'Reviewer')
        self.assertEqual(completed['status'],'awaiting_acceptance')
        self.assertEqual(self.executor.calls,['product_lead','product_lead','engineer','qa'])
        self.work._assert_approval(completed)
        self.assertEqual(completed['approval']['scope_revision_id'],revised['scope_revision_id'])
    def test_old_approval_cannot_authorize_identical_revised_proposal(self):
        state=self.start();old_hash=self.work.scope_digest(state);revised=self.revise(state)
        forged=copy.deepcopy(revised);forged['approval']=dict(scope_hash=old_hash,
            proposal_digest=digest(revised['proposal']),definition_digest=revised['definition_digest'],actor='Reviewer')
        with self.assertRaises(WorkError):self.work._assert_approval(forged)
        forged['approval']['scope_revision_id']=revised['scope_revision_id']
        with self.assertRaises(WorkError):self.work._assert_approval(forged)
    def test_capacity_missing_executor_and_invalid_feedback_never_mutate_original(self):
        state=self.start(max_invocations=1);before=self.work.state_path.read_bytes()
        self.assertFalse(self.work.scope_revision_view()['can_revise'])
        with self.assertRaisesRegex(WorkError,'No planning calls'):self.revise(state)
        self.assertEqual(self.work.state_path.read_bytes(),before)
        self.assertFalse((self.work.directory/'scope-revisions').exists())
    def test_invalid_unicode_bounds_and_missing_execution_are_pre_dispatch(self):
        state=self.start();scope=self.work.scope_digest(state);before=self.work.state_path.read_bytes()
        for actor,feedback in [('','valid'),('r'*201,'valid'),('Reviewer',' '),('Reviewer','é'*2001),('Reviewer','text\0')]:
            with self.subTest(actor=actor,bytes=len(feedback.encode())),self.assertRaises(WorkError):
                self.work.revise_scope(scope,actor,feedback)
        with self.assertRaisesRegex(WorkError,'execution profile'):
            Coordinator(self.target,'revision').revise_scope(scope,'Reviewer','valid feedback')
        self.assertEqual(self.work.state_path.read_bytes(),before);self.assertEqual(self.executor.calls,['product_lead'])
    def test_stale_source_or_artifact_refuses_before_new_call(self):
        state=self.start();before=self.work.state_path.read_bytes()
        (self.target/'README.md').write_text('external change')
        with self.assertRaises(WorkError):self.revise(state)
        (self.target/'README.md').write_text('Synthetic source\n')
        (self.work.directory/'plan.md').write_text('external artifact change')
        with self.assertRaises(WorkError):self.revise(state)
        self.assertEqual(self.work.state_path.read_bytes(),before);self.assertEqual(self.executor.calls,['product_lead'])
    def test_interruption_reload_and_resume_never_replay_call(self):
        state=self.start();self.executor.crash='product_lead'
        with self.assertRaises(RuntimeError):self.revise(state)
        crashed=self.work.load();self.assertEqual(crashed['status'],'running');self.assertIsNone(crashed['proposal'])
        self.assertIsNone(crashed['approval']);self.assertFalse(self.work.scope_revision_view()['can_revise'])
        restarted=Coordinator(self.target,'revision',self.executor)
        self.assertEqual(restarted.resume()['status'],'interrupted')
        self.assertEqual(restarted.resume()['status'],'interrupted')
        self.assertEqual(self.executor.calls,['product_lead','product_lead'])
        self.assertEqual(len(restarted.scope_revision_view()['history']),1)
    def test_orphan_archive_and_history_tamper_are_never_overwritten(self):
        state=self.start();before=self.work.state_path.read_bytes()
        orphan=self.work.directory/'scope-revisions/01';orphan.mkdir(parents=True)
        (orphan/'sentinel').write_text('preserve')
        with self.assertRaisesRegex(WorkError,'interrupted archive'):self.revise(state)
        self.assertEqual((orphan/'sentinel').read_text(),'preserve');self.assertEqual(self.work.state_path.read_bytes(),before)
        self.assertEqual(self.executor.calls,['product_lead'])
    def test_explicit_source_recovery_refreshes_revision_source_binding(self):
        revised=self.revise(self.start());old_hash=self.work.scope_digest(revised)
        (self.target/'README.md').write_text('Explicitly inspected recovery source\n')
        recovered=self.work.recover('Inspected external source changes',True)
        self.assertNotEqual(self.work.scope_digest(recovered),old_hash)
        self.assertEqual(recovered['status'],'awaiting_scope');self.assertIsNone(recovered['approval'])
        with self.assertRaises(WorkError):self.work.approve(old_hash,'Reviewer')
        self.assertEqual(self.executor.calls,['product_lead','product_lead'])

    def test_completed_history_tamper_blocks_reload(self):
        state=self.start();self.revise(state)
        artifact=self.work.directory/'scope-revisions/01/scope.md';artifact.chmod(0o600);artifact.write_text('changed history')
        with self.assertRaisesRegex(WorkError,'Archived scope revision artifact'):self.work.load()
    def test_approved_running_or_accepted_cannot_request_revision(self):
        state=self.start();scope=self.work.scope_digest(state);completed=self.work.approve(scope,'Reviewer')
        before=self.work.state_path.read_bytes();calls=list(self.executor.calls)
        with self.assertRaises(WorkError):self.work.revise_scope(scope,'Reviewer','different scope')
        self.assertEqual(self.work.state_path.read_bytes(),before);self.assertEqual(self.executor.calls,calls)
        self.work.accept(completed['expected_fingerprint'],'Reviewer')
        with self.assertRaises(WorkError):self.work.revise_scope(scope,'Reviewer','different scope')
    def test_cli_feedback_file_and_status_preserve_history_and_reject_stale_hash(self):
        state=self.start();scope=self.work.scope_digest(state);feedback=self.base/'feedback.txt';feedback.write_text('  Keep keyboard use.\nAdd clear wording. ')
        parser=argparse.ArgumentParser();sub=parser.add_subparsers(dest='command');register_work_parser(sub,lambda args:None)
        args=parser.parse_args(['work','revise-scope','--target',str(self.target),'--id','revision','--scope-hash',scope,'--actor','CLI Reviewer','--feedback-file',str(feedback)])
        output=io.StringIO()
        with redirect_stdout(output):code=handle_work(args,self.executor)
        self.assertEqual(code,2);self.assertIn('scope revision: 1',output.getvalue());self.assertIn('CLI Reviewer',output.getvalue())
        self.assertIn('scope-revisions/01',output.getvalue());self.assertIn(feedback.read_text(),output.getvalue())
        self.assertEqual(self.executor.calls,['product_lead','product_lead'])
        with redirect_stdout(io.StringIO()),redirect_stderr(io.StringIO()):code=handle_work(args,self.executor)
        self.assertEqual(code,3);self.assertEqual(self.executor.calls,['product_lead','product_lead'])


if __name__=='__main__':unittest.main()
