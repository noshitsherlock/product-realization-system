#!/usr/bin/env python3
"""Disposable Git synchronization and fake GitHub facts; never user projects."""
from pathlib import Path
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
GITHUB_FIXTURE_URLS = json.loads((ROOT/'tools/fixtures/github_handoff_urls.json').read_text())
from delivery.accepted_handoff import AcceptedHandoff
from delivery.github_sync import GitHubSync
from delivery.work import Coordinator,WorkError,source_fingerprint
from test_work_coordinator import FixtureExecutor


class FakeSyncGitHub:
    available=True
    def __init__(self,remote):
        self.remote=remote;self.fetches=0;self.api_calls=0
        self.repo=dict(id=10,full_name='team/project',private=False,default_branch='main')
    def account(self):self.api_calls+=1;return dict(id=11,login='tester')
    def repository(self,name):self.api_calls+=1;return copy.deepcopy(self.repo)
    def branch(self,repository,branch):
        self.api_calls+=1
        return subprocess.check_output(['git','-C',str(self.remote),'rev-parse','refs/heads/'+branch],stderr=subprocess.DEVNULL).decode().strip()
    def pull(self,repository,number):raise AssertionError('No saved PR in this fixture')
    def fetch(self,target,head,repository,branch,snapshot):
        self.fetches+=1
        subprocess.run(['git','clone','--bare','--no-hardlinks',str(target),str(snapshot)],check=True,capture_output=True)
        subprocess.run(['git','-c','core.hooksPath=/dev/null','-C',str(snapshot),'fetch','--no-tags',str(self.remote),
            'refs/heads/'+branch+':refs/heads/incoming'],check=True,capture_output=True)


class GitHubSyncTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve();self.target=self.root/'app';self.target.mkdir()
        self.git('init','-q','-b','main');self.git('config','user.name','Test');self.git('config','user.email','test@example.test')
        (self.target/'README.md').write_text('baseline\n');(self.target/'.gitignore').write_text('ignored/\n')
        self.git('add','.');self.git('commit','-qm','Baseline');self.base=self.git('rev-parse','HEAD')
        self.work=Coordinator(self.target,'feature',FixtureExecutor(self.target))
        s=self.work.create('Synthetic accepted feature',[[sys.executable,'-c','pass']]);s=self.work.approve(self.work.scope_digest(s),'Tester')
        self.work.accept(s['expected_fingerprint'],'Tester');h=AcceptedHandoff(self.work);r=h.review('Accepted feature','Test','test@example.test');h.commit(r['review_hash'],r['candidate'],'Tester')
        self.old=self.git('rev-parse','HEAD');self.remote=self.root/'remote.git'
        subprocess.run(['git','clone','--bare','--no-hardlinks',str(self.target),str(self.remote)],check=True,capture_output=True)
        self.upstream=self.root/'upstream'
        subprocess.run(['git','clone',str(self.remote),str(self.upstream)],check=True,capture_output=True)
        self.upgit('config','user.name','Upstream');self.upgit('config','user.email','upstream@example.test')
        self.git('remote','add','origin',GITHUB_FIXTURE_URLS['upstream_https'])
        self.adapter=FakeSyncGitHub(self.remote);self.sync=GitHubSync(self.work,self.adapter)
        self.state=self.work.state_path.read_bytes();self.config=(self.target/'.git/config').read_bytes()
    def git(self,*args):return subprocess.check_output(['git','-C',str(self.target),*args],stderr=subprocess.DEVNULL).decode().strip()
    def upgit(self,*args):return subprocess.check_output(['git','-C',str(self.upstream),*args],stderr=subprocess.DEVNULL).decode().strip()
    def incoming(self,name='README.md',data='upstream change\n'):
        (self.upstream/name).parent.mkdir(parents=True,exist_ok=True);(self.upstream/name).write_text(data)
        self.upgit('add','-f',name);self.upgit('commit','-qm','Incoming change');self.upgit('push','-q','origin','main')
        return self.upgit('rev-parse','HEAD')
    def review(self):return self.sync.review()['review']
    def update(self,review):return self.sync.update(review['review_hash'],'Tester')
    def assert_original(self):
        self.assertEqual(self.git('rev-parse','HEAD'),self.old)
        self.assertEqual(self.work.state_path.read_bytes(),self.state)
        self.assertEqual((self.target/'.git/config').read_bytes(),self.config)

    def test_check_and_review_fetch_isolated_and_never_change_local_git_or_source(self):
        new=self.incoming();fingerprint=source_fingerprint(self.target);index=(self.target/'.git/index').read_bytes()
        self.assertEqual(self.sync.view()['status'],'not_checked');self.assertEqual(self.adapter.api_calls,0)
        checked=self.sync.check();self.assertEqual(checked['check']['relation'],'updates_available')
        review=self.review();self.assertEqual(review['remote_sha'],new);self.assertEqual(review['local']['head'],self.old)
        self.assertEqual(review['commit_count'],1);self.assertIn('README.md',{c['path'] for c in review['changes']})
        self.assertEqual(source_fingerprint(self.target),fingerprint);self.assertEqual((self.target/'.git/index').read_bytes(),index);self.assert_original()

    def test_explicit_update_is_fast_forward_preserves_acceptance_and_is_idempotent(self):
        new=self.incoming();review=self.review();value=self.update(review)
        self.assertEqual(value['status'],'updated');self.assertEqual(value['receipt']['old_head'],self.old)
        self.assertEqual(value['receipt']['new_head'],new);self.assertEqual(self.git('rev-parse','HEAD'),new)
        self.assertEqual((self.target/'README.md').read_text(),'upstream change\n')
        self.assertEqual(self.work.state_path.read_bytes(),self.state);self.assertEqual((self.target/'.git/config').read_bytes(),self.config)
        fingerprint=source_fingerprint(self.target);self.update(review);self.assertEqual(source_fingerprint(self.target),fingerprint)
        self.assertEqual(self.sync.check()['check']['relation'],'up_to_date')

    def test_dirty_worktree_or_staging_cannot_be_updated(self):
        self.incoming();(self.target/'README.md').write_text('preserve my changes\n')
        self.assertEqual(self.sync.check()['check']['relation'],'dirty')
        with self.assertRaises(WorkError):self.review()
        self.git('add','README.md');before=(self.target/'.git/index').read_bytes()
        with self.assertRaises(WorkError):self.review()
        self.assertEqual((self.target/'.git/index').read_bytes(),before);self.assert_original()

    def test_source_index_remote_account_and_base_changes_invalidate_confirmation(self):
        self.incoming();review=self.review();(self.target/'README.md').write_text('after review\n')
        with self.assertRaises(WorkError):self.update(review)
        self.assert_original()

    def test_ignored_untracked_collision_is_preserved(self):
        self.incoming('ignored/notes.txt','incoming\n');(self.target/'ignored').mkdir();(self.target/'ignored/notes.txt').write_text('private local\n')
        with self.assertRaisesRegex(WorkError,'untracked or ignored'):self.review()
        self.assertEqual((self.target/'ignored/notes.txt').read_text(),'private local\n');self.assert_original()

    def test_existing_or_active_delivery_work_blocks_sync(self):
        self.incoming();other=Coordinator(self.target,'active-task',FixtureExecutor(self.target));other.create('Pending task',[[sys.executable,'-c','pass']])
        with self.assertRaisesRegex(WorkError,'unfinished'):self.sync.check()
        self.assertEqual(self.adapter.fetches,0)

    def test_ahead_and_diverged_histories_are_honest_and_never_reset(self):
        self.upgit('checkout','-q','-B','main',self.base);self.upgit('push','-q','--force','origin','main')
        self.assertEqual(self.sync.check()['check']['relation'],'local_ahead')
        self.incoming('different.txt','diverged\n')
        self.assertEqual(self.sync.check()['check']['relation'],'diverged')
        with self.assertRaises(WorkError):self.review()
        self.assert_original()

    def test_hooks_and_clean_filters_are_never_executed(self):
        self.incoming();sentinel=self.root/'EXECUTED';script=self.root/'forbidden.sh';script.write_text('#!/bin/sh\ntouch '+str(sentinel)+'\nexit 1\n');script.chmod(0o755)
        hooks=self.target/'.git/hooks';(hooks/'reference-transaction').write_bytes(script.read_bytes());(hooks/'reference-transaction').chmod(0o755)
        info=self.target/'.git/info';(info/'attributes').write_text('* filter=forbidden\n')
        self.git('config','filter.forbidden.clean',str(script));self.git('config','filter.forbidden.smudge',str(script));self.git('config','filter.forbidden.required','true')
        review=self.review();self.update(review);self.assertFalse(sentinel.exists())

    def test_partial_file_failure_never_replays_or_discards_changes(self):
        self.incoming();review=self.review();original=self.sync._write_file
        def fail(path,data,mode):original(path,data,mode);raise OSError('synthetic interruption')
        with mock.patch.object(self.sync,'_write_file',side_effect=fail),self.assertRaises(OSError):self.update(review)
        self.assertTrue(self.sync.view()['can_reconcile']);self.assertEqual(self.git('rev-parse','HEAD'),self.old)
        with self.assertRaises(WorkError):self.update(review)
        with self.assertRaises(WorkError):self.sync.reconcile('Tester')
        self.assertEqual((self.target/'README.md').read_text(),'upstream change\n')
        self.assertEqual(self.work.state_path.read_bytes(),self.state)

    def test_completed_transition_without_receipt_reconciles_without_ref_replay(self):
        new=self.incoming();review=self.review();save=self.sync._save
        def fail(path,value):
            if path==self.sync.receipt_path:raise OSError('lost receipt')
            return save(path,value)
        with mock.patch.object(self.sync,'_save',side_effect=fail),self.assertRaises(OSError):self.update(review)
        self.assertEqual(self.git('rev-parse','HEAD'),new)
        with mock.patch.object(self.sync.local,'_git',wraps=self.sync.local._git) as calls:
            value=self.sync.reconcile('Inspector')
        self.assertEqual(value['receipt']['new_head'],new)
        self.assertFalse(any(c.args and c.args[0]=='update-ref' for c in calls.call_args_list))

    def test_multiple_updates_keep_immutable_receipts(self):
        first=self.incoming();a=self.review();self.update(a)
        second=self.incoming('other.txt','second\n');b=self.review();self.update(b)
        receipts=list((self.sync.directory/'receipts').glob('*.json'));self.assertEqual(len(receipts),2)
        self.update(a);self.assertEqual(self.git('rev-parse','HEAD'),second)
        self.assertEqual(self.sync.view()['receipt']['new_head'],second)

    def test_foreign_index_lock_is_not_removed(self):
        self.incoming();review=self.review();lock=self.target/'.git/index.lock';lock.write_bytes(b'foreign owner')
        with self.assertRaises(OSError):self.update(review)
        self.assertEqual(lock.read_bytes(),b'foreign owner');self.assert_original()

    def test_recorded_pr_reports_actual_merged_state_without_project_mutation(self):
        from delivery.github_handoff import GitHubHandoff
        self.incoming();publication=GitHubHandoff(self.work,self.adapter)
        publication._save(publication.receipt_path,dict(upstream='team/project',number=7,commit=self.old))
        value=dict(number=7,html_url=GITHUB_FIXTURE_URLS['upstream_pr_seven'],state='closed',draft=False,
            merged=True,merged_at='2026-12-04T12:00:00Z',base={'repo':{'id':10,'full_name':'team/project'}},head={'sha':self.old})
        with mock.patch.object(self.adapter,'pull',return_value=value):
            checked=self.sync.check()
        self.assertEqual(checked['check']['pr']['state'],'merged');self.assert_original()
        with mock.patch.object(self.adapter,'pull',return_value=dict(value,html_url='https://wrong.example/pull/7')):
            with self.assertRaises(WorkError):self.sync.check()

    def test_uncertain_publication_blocks_sync_until_inspected(self):
        from delivery.github_handoff import GitHubHandoff
        self.incoming();publication=GitHubHandoff(self.work,self.adapter)
        publication._save(publication.intent_path,dict(status='uncertain',phase='pr_started'))
        with self.assertRaisesRegex(WorkError,'publication needs inspection'):self.sync.check()
        self.assertEqual(self.adapter.fetches,0)

    def test_closed_history_does_not_block_current_clean_project(self):
        self.incoming();other=Coordinator(self.target,'historical-closed',FixtureExecutor(self.target))
        state=other.create('Historical unfinished task',[[sys.executable,'-c','pass']])
        state.update(status='closed_not_accepted',inflight=None)
        from delivery.work import atomic_json
        atomic_json(other.state_path,state)
        self.assertEqual(self.sync.check()['check']['relation'],'updates_available')

    def test_actual_isolated_fetch_transport_can_use_disposable_bare_git(self):
        from delivery.github_sync import GitHubSyncCLI,run_git
        new=self.incoming();snapshot=self.root/'actual-snapshot.git';adapter=GitHubSyncCLI()
        adapter.executable=adapter.executable or '/usr/bin/false'
        original=subprocess.run;fingerprint=source_fingerprint(self.target)
        def redirect(args,**kwargs):
            args=list(args)
            if GITHUB_FIXTURE_URLS['upstream_https'] in args:
                args[args.index(GITHUB_FIXTURE_URLS['upstream_https'])]=str(self.remote)
            return original(args,**kwargs)
        with mock.patch('delivery.github_sync.subprocess.run',side_effect=redirect):
            adapter.fetch(self.target,self.old,'team/project','main',snapshot)
        self.assertEqual(run_git(snapshot,'rev-parse','refs/heads/incoming').decode().strip(),new)
        self.assertEqual(run_git(snapshot,'rev-parse',self.old).decode().strip(),self.old)
        self.assertEqual(source_fingerprint(self.target),fingerprint);self.assert_original()


if __name__=='__main__':unittest.main()
