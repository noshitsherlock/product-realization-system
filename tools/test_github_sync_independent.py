#!/usr/bin/env python3
"""Independent sync QA: real disposable Git histories, fake GitHub facts, no network."""
from pathlib import Path
import copy
import json
import hashlib
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT),str(ROOT/'tools')]
GITHUB_FIXTURE_URLS = json.loads((ROOT/'tools/fixtures/github_handoff_urls.json').read_text())
from delivery.github_sync import GitHubSync
from delivery.work import Coordinator, WorkError, source_fingerprint
from test_github_handoff_independent import IndependentForge
import test_github_handoff_independent as publication_fixtures
from test_work_coordinator import FixtureExecutor


class SyncForge(IndependentForge):
    def __init__(self, base, remote, incoming):
        super().__init__(base)
        self.remote, self.incoming = Path(remote), incoming
        self.branches[('upstream/inspector','main')] = incoming
        self.branches[('daniel/inspector','main')] = incoming
        self.fetches=[]
    def fetch(self,target,head,repository,branch,snapshot):
        self.fetches.append(dict(head=head,repository=repository,branch=branch,snapshot=str(snapshot)))
        assert not Path(snapshot).exists()
        subprocess.run(['git','-c','core.hooksPath=/dev/null','clone','--bare','--no-hardlinks',str(target),str(snapshot)],
            check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        subprocess.run(['git','--git-dir='+str(snapshot),'-c','core.hooksPath=/dev/null','fetch','--no-tags',str(self.remote),
            'refs/heads/main:refs/heads/incoming'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)


class GitHubSyncIndependentTests(unittest.TestCase):
    def setUp(self):
        self.fixture=publication_fixtures.GitHubIndependentTests();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.target=self.fixture.target;self.work=self.fixture.work
        self.base=self.fixture.commit;self.root=self.target.parent
        self.remote_work=self.root/'remote-work'
        self.command('clone','--no-hardlinks',str(self.target),str(self.remote_work))
        self.remote_git('config','user.name','Remote QA');self.remote_git('config','user.email','remote@example.test')
        (self.remote_work/'README.md').write_text('Remote accepted update plus new unverified remote work\n')
        (self.remote_work/'new-source.txt').write_text('New remote source\n')
        self.remote_git('add','.');self.remote_git('commit','-qm','New remote work after accepted feature')
        self.incoming=self.remote_git('rev-parse','HEAD')
        self.remote=self.root/'remote.git';self.command('clone','--bare','--no-hardlinks',str(self.remote_work),str(self.remote))
        self.forge=SyncForge(self.base,self.remote,self.incoming);self.sync=GitHubSync(self.work,self.forge)
        self.state_bytes=self.work.state_path.read_bytes()
    def command(self,*args):
        return subprocess.check_output(['git',*args],stderr=subprocess.DEVNULL).decode().strip()
    def git(self,*args):return self.command('-C',str(self.target),*args)
    def remote_git(self,*args):return self.command('-C',str(self.remote_work),*args)
    def snapshot(self):
        files={str(p.relative_to(self.target)):(p.read_bytes(),p.stat().st_mode) for p in self.target.rglob('*')
            if p.is_file() and '.git' not in p.relative_to(self.target).parts}
        return dict(head=self.git('rev-parse','HEAD'),branch=self.git('symbolic-ref','HEAD'),
            source=source_fingerprint(self.target),files=files,index=(self.target/'.git/index').read_bytes(),
            config=(self.target/'.git/config').read_bytes(),state=self.work.state_path.read_bytes())
    def review(self):
        self.sync.check();return self.sync.review()['review']
    def test_view_and_check_review_are_model_free_and_leave_original_git_untouched(self):
        before=self.snapshot();calls=list(self.fixture.executor.calls)
        self.sync.view();self.assertEqual(self.forge.reads,[]);self.assertEqual(self.forge.fetches,[])
        checked=self.sync.check();self.assertTrue(checked['can_review'])
        review=self.sync.review()['review'];self.assertIn(self.incoming,str(review));self.assertIn('new-source.txt',str(review))
        self.assertEqual(self.snapshot(),before);self.assertEqual(self.fixture.executor.calls,calls)
        self.assertEqual(self.forge.effects,[])
    def test_explicit_update_fast_forwards_exact_tree_preserving_original_acceptance(self):
        review=self.review();before=self.snapshot()
        result=self.sync.update(review['review_hash'],'Independent sync actor')
        self.assertEqual(self.git('rev-parse','HEAD'),self.incoming)
        self.assertEqual(self.git('rev-parse','HEAD^{tree}'),self.command('--git-dir='+str(self.remote),'rev-parse',self.incoming+'^{tree}'))
        self.assertEqual((self.target/'new-source.txt').read_text(),'New remote source\n')
        self.assertEqual(self.work.state_path.read_bytes(),self.state_bytes)
        self.assertEqual((self.target/'.git/config').read_bytes(),before['config'])
        self.assertEqual(result['receipt']['new_head'],self.incoming)
        after=self.snapshot();again=self.sync.update(review['review_hash'],'Independent repeated click')
        self.assertEqual(again['receipt']['new_head'],self.incoming);self.assertEqual(self.snapshot(),after)
        self.assertEqual(self.forge.effects,[])
    def test_dirty_worktree_or_untracked_file_never_gets_discarded(self):
        (self.target/'personal.txt').write_text('Keep my unrelated untracked work')
        before=self.snapshot();view=self.sync.check();self.assertFalse(view['can_review'])
        with self.assertRaises(WorkError):self.sync.review()
        self.assertEqual(self.snapshot(),before)
    def test_staged_changes_after_review_block_update(self):
        review=self.review();self.git('update-index','--force-remove','feature.txt');before=self.snapshot()
        with self.assertRaises(WorkError):self.sync.update(review['review_hash'],'Independent sync actor')
        self.assertEqual(self.snapshot(),before)
    def test_newer_remote_ref_or_changed_account_cannot_apply_stale_review(self):
        review=self.review();before=self.snapshot()
        self.forge.branches[('upstream/inspector','main')]='a'*40
        self.forge.branches[('daniel/inspector','main')]='a'*40
        with self.assertRaises(WorkError):self.sync.update(review['review_hash'],'Independent sync actor')
        self.assertEqual(self.snapshot(),before)
        self.forge.branches[('upstream/inspector','main')]=self.incoming
        self.forge.branches[('daniel/inspector','main')]=self.incoming
        self.forge.account_value=dict(id=999,login='another-account')
        with self.assertRaises(WorkError):self.sync.update(review['review_hash'],'Independent sync actor')
        self.assertEqual(self.snapshot(),before)
    def test_local_branch_switch_invalidates_update_without_rewriting_history(self):
        review=self.review();self.git('branch','other-branch');self.git('symbolic-ref','HEAD','refs/heads/other-branch');before=self.snapshot()
        with self.assertRaises(WorkError):self.sync.update(review['review_hash'],'Independent sync actor')
        self.assertEqual(self.snapshot(),before)
    def test_active_delivery_work_blocks_update(self):
        review=self.review();other=Coordinator(self.target,'new-unfinished',FixtureExecutor(self.target))
        other.create('New work already planned',[[sys.executable,'-c','pass']]);before=self.snapshot()
        with self.assertRaises(WorkError):self.sync.update(review['review_hash'],'Independent sync actor')
        self.assertEqual(self.snapshot(),before)
    def test_diverged_history_is_not_reset_rebased_or_stashed(self):
        (self.target/'local-only.txt').write_text('Independent local commit\n');self.git('add','local-only.txt');self.git('commit','-qm','Local work')
        before=self.snapshot();view=self.sync.check();self.assertFalse(view['can_review'])
        self.assertIn('diverg',str(view).lower())
        with self.assertRaises(WorkError):self.sync.review()
        self.assertEqual(self.snapshot(),before)
    def test_repo_clean_filters_and_reference_hooks_never_execute(self):
        sentinel=self.root/'unexpected-git-code'
        script=self.root/'forbidden-filter.sh';script.write_text('#!/bin/sh\ntouch '+shlex.quote(str(sentinel))+'\ncat\n');script.chmod(0o755)
        self.git('config','filter.forbidden.clean',str(script));self.git('config','filter.forbidden.required','true')
        (self.target/'.git/info/attributes').write_text('*.txt filter=forbidden\n')
        for name in ['reference-transaction','post-checkout','post-merge']:
            path=self.target/'.git/hooks'/name;path.write_bytes(script.read_bytes());path.chmod(0o755)
        before=self.snapshot();checked=self.sync.check()
        self.assertFalse(sentinel.exists(),'Git status/filters/hooks executed untrusted repository code')
        if checked['can_review']:
            review=self.sync.review()['review'];self.sync.update(review['review_hash'],'Independent no-hooks actor')
            self.assertEqual(self.git('rev-parse','HEAD'),self.incoming)
        else:
            self.assertEqual(self.snapshot(),before)
        self.assertFalse(sentinel.exists(),'Sync executed untrusted repository filter or hook')

    def test_ignored_user_file_collision_is_preserved(self):
        (self.target/'.git/info/exclude').write_text('new-source.txt\n')
        (self.target/'new-source.txt').write_text('Personal ignored data; do not overwrite')
        before=self.snapshot();self.sync.check()
        with self.assertRaises(WorkError):self.sync.review()
        self.assertEqual(self.snapshot(),before)
    def record_merged_pr(self):
        from delivery.github_handoff import GitHubHandoff
        publication=GitHubHandoff(self.work,self.fixture.forge)
        review=publication.review('upstream/inspector','daniel/inspector','main','factory/sync-observation',
            'Accepted local change','Independent fake publication for status observation')['review']
        publication.publish(review['review_hash'],review['candidate'],'Synthetic publication actor')
        self.forge.prs=copy.deepcopy(self.fixture.forge.prs)
        self.forge.prs[1].update(merged=True,merged_at='2026-12-05T10:00:00Z',state='closed')
        self.forge.prs[1]['base']['repo']['full_name']='upstream/inspector'
    def test_merged_pr_observation_is_separate_from_local_update(self):
        self.record_merged_pr()
        before=self.snapshot();view=self.sync.check()
        self.assertEqual(view['check']['pr']['state'],'merged')
        self.assertEqual(view['check']['pr']['url'],GITHUB_FIXTURE_URLS['inspector_pr_one'])
        self.assertEqual(self.snapshot(),before)
        self.assertEqual(self.forge.effects,[])
    def test_unverified_live_pr_identity_cannot_be_reported_as_merged(self):
        self.record_merged_pr();before=self.snapshot()
        for field,value in [('html_url','https://unrelated.example/pull/1'),('number',999)]:
            previous=self.forge.prs[1][field];self.forge.prs[1][field]=value
            with self.assertRaises(WorkError):self.sync.check()
            self.forge.prs[1][field]=previous
            self.assertEqual(self.snapshot(),before)
        self.forge.prs[1]['head']['sha']='0'*40
        with self.assertRaises(WorkError):self.sync.check()
        self.assertEqual(self.snapshot(),before)
    def test_lost_receipt_can_reconcile_only_already_complete_git_state(self):
        review=self.review();original=self.sync._save
        def fail_receipt(path,value):
            if path==self.sync.receipt_path:raise OSError('Independent receipt-write interruption')
            return original(path,value)
        with mock.patch.object(self.sync,'_save',side_effect=fail_receipt),self.assertRaises(OSError):
            self.sync.update(review['review_hash'],'Independent interrupted actor')
        self.assertEqual(self.git('rev-parse','HEAD'),self.incoming)
        self.assertTrue(self.sync.view()['can_reconcile'])
        before=self.snapshot();result=self.sync.reconcile('Independent inspector')
        self.assertEqual(result['receipt']['new_head'],self.incoming)
        self.assertEqual(self.snapshot(),before)
        self.assertEqual(self.work.state_path.read_bytes(),self.state_bytes)
    def test_partial_files_and_index_transition_cannot_be_replayed_or_repaired_by_inspection(self):
        review=self.review();original=self.sync._save
        def interrupt_ref(path,value):
            if path==self.sync.intent_path and value.get('phase')=='updating_ref' and value.get('status')!='needs_inspection':
                raise OSError('Independent interruption before ref transition')
            return original(path,value)
        with mock.patch.object(self.sync,'_save',side_effect=interrupt_ref),self.assertRaises(OSError):
            self.sync.update(review['review_hash'],'Independent interrupted actor')
        self.assertEqual(self.git('rev-parse','HEAD'),self.base)
        self.assertTrue(self.sync.view()['can_reconcile'])
        before=self.snapshot()
        with self.assertRaises(WorkError):self.sync.update(review['review_hash'],'Independent retry actor')
        self.assertEqual(self.snapshot(),before)
        with self.assertRaises(WorkError):self.sync.reconcile('Independent inspector')
        self.assertEqual(self.snapshot(),before)
        self.assertEqual(self.work.state_path.read_bytes(),self.state_bytes)


if __name__=='__main__':unittest.main()
