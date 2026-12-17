#!/usr/bin/env python3
"""Disposable Git handoffs use synthetic roles, never actual product acceptance."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from delivery.accepted_handoff import AcceptedHandoff
from delivery.work import Coordinator, WorkError, source_fingerprint
from test_work_coordinator import FixtureExecutor

class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.target=Path(self.temp.name).resolve()/'project';self.target.mkdir()
        self.git('init','-q');self.git('config','user.name','Configured Author');self.git('config','user.email','configured@example.test')
        (self.target/'README.md').write_text('Accepted fixture\n')
    def git(self,*args):
        return subprocess.check_output(['git','-C',str(self.target),*args],stderr=subprocess.DEVNULL).decode().strip()
    def accept(self, name='fixture'):
        w=Coordinator(self.target,name,FixtureExecutor(self.target));s=w.create('Synthetic useful feature',[[sys.executable,'-c','pass']]);s=w.approve(w.scope_digest(s),'synthetic actor');w.accept(s['expected_fingerprint'],'synthetic actor');return AcceptedHandoff(w)
    def review(self,h): return h.review('Save accepted version','Reviewed Author','reviewed@example.test')
    def perform(self,h,r): return h.commit(r['review_hash'],r['candidate'],'synthetic actor')
    def test_project_ledger_unborn_exact_candidate_offers_review_without_writes(self):
        from delivery.project_delivery import ProjectDelivery
        h=self.accept();before=h.work.state_path.read_bytes()
        ledger=ProjectDelivery(self.target);local=ledger._local();value=ledger.view();row=value['items'][0]
        self.assertIsNone(value['local']['head']);self.assertIsNone(value['local']['clean'])
        self.assertTrue(local['manifest']);self.assertEqual(local['fingerprint'],h.work.load()['expected_fingerprint'])
        self.assertFalse(row['is_historical']);self.assertEqual(row['next_action']['target'],'local')
        self.assertIsNone(row['commit']);self.assertEqual(h.work.state_path.read_bytes(),before)
        self.assertFalse((self.target/'.git/index').exists());self.assertFalse(h.receipt_path.exists())
    def test_project_ledger_unborn_source_drift_stays_historical(self):
        from delivery.project_delivery import ProjectDelivery
        h=self.accept();before=h.work.state_path.read_bytes()
        (self.target/'README.md').write_text('Changed after acceptance\n')
        row=ProjectDelivery(self.target).view()['items'][0]
        self.assertTrue(row['is_historical']);self.assertEqual(row['next_action']['label'],'Inspect accepted version history')
        self.assertEqual(h.work.state_path.read_bytes(),before)
    def test_project_ledger_unborn_staged_index_stays_blocked(self):
        from delivery.project_delivery import ProjectDelivery
        h=self.accept();self.git('add','README.md');before=(self.target/'.git/index').read_bytes()
        value=ProjectDelivery(self.target).view();row=value['items'][0]
        self.assertTrue(row['is_historical']);self.assertEqual(row['next_action']['label'],'Inspect accepted version history')
        self.assertIn('staging index',value['local']['reason'])
        self.assertEqual((self.target/'.git/index').read_bytes(),before)
    def test_unborn_commit_has_exact_tree_clean_index_and_immutable_acceptance(self):
        h=self.accept();before=h.work.state_path.read_bytes();files={x.name:x.read_bytes() for x in self.target.iterdir() if x.is_file()};r=self.review(h)
        self.assertIn('README.md',{x['path'] for x in r['changes']});self.assertIsNone(r['parent'])
        v=self.perform(h,r);self.assertEqual(v['status'],'committed');self.assertIsNone(v['reason']);self.assertEqual(self.git('status','--porcelain'),'')
        self.assertEqual(h.work.state_path.read_bytes(),before);self.assertEqual(files,{x.name:x.read_bytes() for x in self.target.iterdir() if x.is_file()})
        self.assertEqual(self.git('log','-1','--format=%an <%ae>'),'Reviewed Author <reviewed@example.test>')
        self.assertEqual(self.perform(h,r)['commit']['commit'],v['commit']['commit']);self.assertEqual(self.git('rev-list','--count','HEAD'),'1')
        self.assertEqual(h.authorize(r['candidate'])['source_fingerprint'],source_fingerprint(self.target))
    def test_changed_source_is_readable_history_without_reusing_acceptance(self):
        h = self.accept(); before = h.work.state_path.read_bytes()
        (self.target/'README.md').write_text('New remote or local work after acceptance\n')
        view = h.view()
        self.assertTrue(view['accepted'])
        self.assertEqual(view['status'], 'historical')
        self.assertFalse(view['can_review'])
        self.assertIn('earlier accepted version', view['reason'])
        with self.assertRaises(WorkError): h.authorize(view['candidate'])
        self.assertEqual(h.work.state_path.read_bytes(), before)

    def test_existing_head_deletions_binary_executable_and_unrelated_ignored_data(self):
        (self.target/'gone.txt').write_text('remove me\n');self.git('add','.');self.git('commit','-qm','Baseline');parent=self.git('rev-parse','HEAD')
        (self.target/'gone.txt').unlink();(self.target/'image.bin').write_bytes(b'\x00\x01binary');(self.target/'run.sh').write_text('#!/bin/sh\nexit 0\n');(self.target/'run.sh').chmod(0o755)
        (self.target/'.gitignore').write_text('.local/\n');(self.target/'.local').mkdir();(self.target/'.local/private').write_text('not a source file')
        h=self.accept();r=self.review(h);self.assertEqual(r['parent'],parent);changes={x['path']:x for x in r['changes']};self.assertEqual(changes['gone.txt']['status'],'deleted');self.assertTrue(changes['image.bin']['binary']);self.assertEqual(changes['run.sh']['mode'],0o100755)
        v=self.perform(h,r);self.assertEqual(v['commit']['parent'],parent);self.assertNotIn('.local',self.git('ls-tree','-r','--name-only','HEAD'));self.assertEqual((self.target/'.local/private').read_text(),'not a source file');self.assertEqual(self.git('status','--porcelain'),'')
    def test_staged_changes_are_refused_without_index_modification(self):
        h=self.accept();self.git('add','README.md');index=(self.target/'.git/index').read_bytes()
        with self.assertRaisesRegex(WorkError,'staging index'):self.review(h)
        self.assertEqual((self.target/'.git/index').read_bytes(),index);self.assertFalse(h.receipt_path.exists())
    def test_source_head_index_or_message_drift_invalidates_review(self):
        h=self.accept();r=self.review(h);(self.target/'README.md').write_text('changed after acceptance')
        with self.assertRaises(WorkError):self.perform(h,r)
        self.assertFalse(h.receipt_path.exists());self.assertNotEqual(self.git('status','--porcelain'),'')
    def test_review_hash_and_foreign_lock_refuse_without_deleting_it(self):
        h=self.accept();r=self.review(h)
        with self.assertRaises(WorkError):h.commit('0'*64,r['candidate'],'actor')
        lock=self.target/'.git/index.lock';lock.write_bytes(b'foreign lock')
        with self.assertRaises(OSError):self.perform(h,r)
        self.assertEqual(lock.read_bytes(),b'foreign lock');self.assertFalse(h.receipt_path.exists())
    def test_hooks_filters_and_signer_are_not_executed(self):
        sentinel=Path(self.temp.name).resolve()/'executed';program=Path(self.temp.name).resolve()/'forbidden.sh';program.write_text('#!/bin/sh\ntouch '+str(sentinel)+'\nexit 1\n');program.chmod(0o755)
        hooks=self.target/'.git/hooks';(hooks/'pre-commit').write_bytes(program.read_bytes());(hooks/'pre-commit').chmod(0o755);(hooks/'reference-transaction').write_bytes(program.read_bytes());(hooks/'reference-transaction').chmod(0o755)
        self.git('config','filter.forbidden.clean',str(program));self.git('config','filter.forbidden.required','true');self.git('config','commit.gpgsign','true');self.git('config','gpg.program',str(program));(self.target/'.gitattributes').write_text('*.md filter=forbidden\n')
        h=self.accept();v=self.perform(h,self.review(h));self.assertEqual(v['status'],'committed');self.assertFalse(sentinel.exists());self.assertEqual(self.git('show','HEAD:README.md'),'Accepted fixture')
    def test_source_identity_and_preview_authorization_do_not_run_fsmonitor_hook(self):
        h=self.accept();sentinel=Path(self.temp.name).resolve()/'fsmonitor-called';program=Path(self.temp.name).resolve()/'fsmonitor.sh'
        program.write_text('#!/bin/sh\ntouch '+str(sentinel)+'\nprintf "token\\0"\n');program.chmod(0o755)
        self.git('config','core.fsmonitor',str(program));self.git('config','core.fsmonitorHookVersion','2')
        source_fingerprint(self.target);h.authorize(h.work.load()['expected_fingerprint']);r=self.review(h);self.perform(h,r)
        self.assertFalse(sentinel.exists())

    def test_known_private_path_or_symlink_does_not_get_committed(self):
        (self.target/'.env').write_text('PRIVATE_SENTINEL=not-shared');h=self.accept()
        with self.assertRaises(WorkError):self.review(h)
        self.assertFalse(h.receipt_path.exists())
    def test_unaccepted_and_interrupted_handoffs_never_replay(self):
        h=self.accept();r=self.review(h);original=h._save
        def fail_receipt(path,value):
            if path==h.receipt_path:raise OSError('synthetic receipt interruption')
            return original(path,value)
        with patch.object(h,'_save',side_effect=fail_receipt),self.assertRaises(OSError):self.perform(h,r)
        commit=self.git('rev-parse','HEAD');self.assertIn('interrupted',h.view()['reason']);self.assertEqual(self.git('status','--porcelain'),'')
        with self.assertRaises(WorkError):self.perform(h,r)
        self.assertEqual(self.git('rev-parse','HEAD'),commit)
    def test_other_current_run_and_detached_head_refuse(self):
        h=self.accept();other=Coordinator(self.target,'next-task',FixtureExecutor(self.target));other.create('Another proposed feature',[[sys.executable,'-c','pass']])
        with self.assertRaisesRegex(WorkError,'unfinished run'):self.review(h)
    def test_bounded_identity_and_full_delta_no_source_side_effects(self):
        h=self.accept();before=source_fingerprint(self.target)
        with self.assertRaises(WorkError):h.review('message','Name\nextra','a@example.test')
        r=self.review(h);self.assertEqual(before,source_fingerprint(self.target));self.assertEqual(self.git('status','--porcelain').count('??'),2)
        self.assertEqual(r['author']['name'],'Reviewed Author');self.assertEqual(h.view()['identity']['name'],'Configured Author')

if __name__=='__main__':unittest.main()
