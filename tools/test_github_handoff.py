#!/usr/bin/env python3
"""Disposable Git and scripted GitHub contracts; never publish to GitHub."""
from pathlib import Path
import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tools')]
GITHUB_FIXTURE_URLS = json.loads((ROOT/'tools/fixtures/github_handoff_urls.json').read_text())
from delivery.accepted_handoff import AcceptedHandoff
from delivery.github_handoff import GitHubHandoff, GitHubCLI, remote_repository
from delivery.work import Coordinator, WorkError, source_fingerprint
from test_work_coordinator import FixtureExecutor


class FakeGitHub:
    available = True
    def __init__(self, base):
        self.base = base; self.refs = {('team/project','main'):base, ('tester/project','main'):base}
        self.repos = {'team/project':dict(id=11,full_name='team/project',private=False,default_branch='main',permissions={'push':True}),
            'tester/project':dict(id=22,full_name='tester/project',private=False,default_branch='main',permissions={'push':True},fork=True,source={'id':11})}
        self.prs=[]; self.mutations=[]; self.fail_after_push=False;self.fail_after_pr=False
    def account(self): return dict(id=33,login='tester')
    def repository(self,name): return copy.deepcopy(self.repos[name])
    def branch(self,repo,branch): return self.refs.get((repo.lower(),branch))
    def pulls(self,upstream,push_repository,branch,base): return copy.deepcopy(self.prs)
    def pull(self,upstream,number): return copy.deepcopy(next(pr for pr in self.prs if pr['number']==number))
    def push(self,local,commit,repo,branch):
        self.mutations.append(('push',repo,branch))
        if (repo,branch) in self.refs: raise WorkError('create-only collision')
        self.refs[repo,branch]=commit
        if self.fail_after_push: raise WorkError('Lost push reply')
    def create_pull(self,upstream,payload):
        self.mutations.append(('pr',upstream))
        owner,branch=payload['head'].split(':',1)
        repo=owner+'/'+payload.get('head_repo',upstream.split('/')[1])
        value=dict(number=1,html_url='https://github.com/'+upstream+'/pull/1',state='open',draft=True,
            title=payload['title'],body=payload['body'],
            base={'repo':{'id':self.repos[upstream]['id']},'ref':payload['base'],'sha':self.refs[upstream,payload['base']]},
            head={'repo':{'id':self.repos[repo]['id']},'ref':branch,'sha':self.refs[repo,branch]})
        self.prs.append(value)
        if self.fail_after_pr: raise WorkError('Lost PR reply')
        return {'number':1}


class GitHubHandoffTests(unittest.TestCase):
    def test_stat_cache_refresh_keeps_publication_review_valid_but_raw_commit_guard_unchanged(self):
        review=self.review(); index=self.target/'.git/index'; before=index.read_bytes()
        source=source_fingerprint(self.target); entries=self.git('ls-files','--stage')
        path=self.target/'README.md'; saved=path.stat()
        os.utime(path,ns=(saved.st_atime_ns,saved.st_mtime_ns+2_000_000_000))
        self.git('update-index','--refresh')
        refreshed=index.read_bytes()
        self.assertNotEqual(before,refreshed,'Fixture must actually change Git stat-cache bytes')
        self.assertEqual(self.git('ls-files','--stage'),entries); self.assertEqual(source_fingerprint(self.target),source)
        self.assertTrue(review['local']['index'].startswith('git-stage-entries-v1:'))
        self.assertNotEqual(self.local._index(self.git('rev-parse','HEAD')),review['local']['index'])
        self.assertTrue(self.handoff.view()['can_publish'])
        self.assertEqual(self.publish(review)['status'],'published')
        self.assertEqual([item[0] for item in self.adapter.mutations],['push','pr'])
        self.assertEqual(index.read_bytes(),refreshed); self.assertEqual(self.work.state_path.read_bytes(),self.before_state)

    def test_special_index_flags_or_symlink_still_block_publication_before_adapter_effect(self):
        review=self.review()
        for flag,undo in [('--assume-unchanged','--no-assume-unchanged'),('--skip-worktree','--no-skip-worktree')]:
            with self.subTest(flag=flag):
                self.git('update-index',flag,'README.md')
                with self.assertRaises(WorkError):self.publish(review)
                self.assertEqual(self.adapter.mutations,[])
                self.git('update-index',undo,'README.md')
        index=self.target/'.git/index'; saved=index.with_name('index.saved'); index.rename(saved); index.symlink_to(saved)
        try:
            with self.assertRaises(WorkError):self.publish(review)
            self.assertEqual(self.adapter.mutations,[])
        finally:
            index.unlink();saved.rename(index)

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.target=Path(self.temp.name).resolve()/'product';self.target.mkdir()
        self.git('init','-q','-b','main');self.git('config','user.name','Test');self.git('config','user.email','test@example.test')
        (self.target/'README.md').write_text('baseline\n');self.git('add','.');self.git('commit','-qm','Baseline')
        self.base=self.git('rev-parse','HEAD')
        (self.target/'README.md').write_text('accepted update\n')
        self.work=Coordinator(self.target,'feature',FixtureExecutor(self.target))
        state=self.work.create('Synthetic accepted feature',[[sys.executable,'-c','pass']]);state=self.work.approve(self.work.scope_digest(state),'Tester')
        self.work.accept(state['expected_fingerprint'],'Tester')
        self.local=AcceptedHandoff(self.work);proposal=self.local.review('Accepted feature','Test','test@example.test')
        self.local.commit(proposal['review_hash'],proposal['candidate'],'Tester')
        self.git('remote','add','origin',GITHUB_FIXTURE_URLS['upstream_https'])
        self.adapter=FakeGitHub(self.base);self.handoff=GitHubHandoff(self.work,self.adapter)
        self.before_state=self.work.state_path.read_bytes();self.before_index=(self.target/'.git/index').read_bytes()
    def git(self,*args): return subprocess.check_output(['git','-C',str(self.target),*args],stderr=subprocess.DEVNULL).decode().strip()
    def review(self,**changes):
        args=dict(upstream='team/project',push_repository='team/project',base='',branch='factory/feature',title='Accepted feature',body='Verified synthetic feature.')
        args.update(changes);return self.handoff.review(**args)['review']
    def publish(self,review): return self.handoff.publish(review['review_hash'],review['candidate'],'Tester')
    def test_view_and_review_are_nonpublishing_and_disclose_exact_history(self):
        value=self.handoff.view();self.assertTrue(value['can_review']);self.assertEqual(self.adapter.mutations,[])
        review=self.review();self.assertEqual(review['base'],'main');self.assertEqual(review['requested_base'],'')
        self.assertEqual(review['base_sha'],self.base);self.assertEqual(review['commit_count'],1)
        self.assertEqual(review['commits'][0]['sha'],self.git('rev-parse','HEAD'));self.assertEqual(self.adapter.mutations,[])
    def test_missing_remote_is_actionable_without_gh_or_network(self):
        self.git('remote','remove','origin')
        with mock.patch.object(self.adapter,'account',side_effect=AssertionError('network')):
            view=self.handoff.view()
        self.assertEqual(view['status'],'needs_setup');self.assertIn('baseline',view['setup_help']);self.assertFalse(view['can_publish'])
    def test_exact_publish_keeps_local_state_and_repeated_click_does_not_duplicate(self):
        review=self.review();source=source_fingerprint(self.target)
        value=self.publish(review);self.assertEqual(value['status'],'published');self.assertEqual(value['receipt']['url'],GITHUB_FIXTURE_URLS['upstream_pr_one'])
        self.assertEqual(self.publish(review)['receipt'],value['receipt']);self.assertEqual(len(self.adapter.mutations),2)
        self.assertEqual(source_fingerprint(self.target),source);self.assertEqual(self.work.state_path.read_bytes(),self.before_state)
        self.assertEqual((self.target/'.git/index').read_bytes(),self.before_index);self.assertEqual(self.git('branch','--show-current'),'main')
    def test_published_receipt_survives_merged_sync_head_move_without_network(self):
        review=self.review();published=self.publish(review);receipt=copy.deepcopy(published['receipt'])
        before=self.handoff.receipt_path.read_bytes()
        (self.target/'README.md').write_text('Merged main with other reviewed changes\n')
        self.git('add','README.md');self.git('commit','-qm','Merged upstream version')
        self.assertNotEqual(self.git('rev-parse','HEAD'),receipt['commit'])
        with mock.patch.object(self.adapter,'account',side_effect=AssertionError('view must not use network')), \
                mock.patch.object(self.handoff,'_local',side_effect=AssertionError('historical receipt must not require current source')):
            value=self.handoff.view()
        self.assertEqual(value['status'],'published');self.assertTrue(value['historical'])
        self.assertEqual(value['receipt'],receipt);self.assertEqual(self.handoff.receipt_path.read_bytes(),before)
        self.assertFalse(value['can_publish']);self.assertFalse(value['can_review']);self.assertFalse(value['can_reconcile'])
        self.assertIn('history',value['notice'])
        with self.assertRaises(WorkError):self.publish(review)
        with self.assertRaises(WorkError):self.handoff.reconcile(review['review_hash'],'Tester')
        self.assertEqual(len(self.adapter.mutations),2)

    def test_published_receipt_survives_dirty_worktree_but_cannot_publish_again(self):
        review=self.review();self.publish(review)
        (self.target/'README.md').write_text('New unaccepted work\n')
        value=self.handoff.view();self.assertEqual(value['status'],'published');self.assertTrue(value['historical'])
        self.assertFalse(value['can_publish'])
        with self.assertRaises(WorkError):self.publish(review)
        self.assertEqual(len(self.adapter.mutations),2)

    def test_historical_receipt_requires_saved_acceptance_and_review_binding(self):
        review=self.review();self.publish(review)
        original=self.handoff._record(self.handoff.receipt_path)
        wrong=dict(original,candidate='b'*64)
        self.handoff._save(self.handoff.receipt_path,wrong)
        value=self.handoff.view();self.assertEqual(value['status'],'unavailable');self.assertIsNone(value['receipt'])
        self.handoff._save(self.handoff.receipt_path,original)
        state=self.work.load();state['acceptance']['candidate']='a'*64
        self.work.state_path.write_text(json.dumps(state))
        value=self.handoff.view();self.assertEqual(value['status'],'unavailable');self.assertIsNone(value['receipt'])

    def test_historical_receipt_rejects_changed_local_commit_mapping(self):
        review=self.review();self.publish(review)
        local=self.local._record(self.local.receipt_path);local['commit']='a'*40
        self.local._save(self.local.receipt_path,local)
        value=self.handoff.view();self.assertEqual(value['status'],'unavailable');self.assertIsNone(value['receipt'])

    def test_existing_fork_allows_read_only_upstream(self):
        self.git('remote','add','fork',GITHUB_FIXTURE_URLS['fork_ssh'])
        self.adapter.repos['team/project']['permissions']['push']=False
        review=self.review(push_repository='tester/project');value=self.publish(review)
        self.assertEqual(value['receipt']['push_repository'],'tester/project');self.assertEqual(self.adapter.mutations[0],('push','tester/project','factory/feature'))
    def test_default_existing_or_unrelated_branch_rejected_before_publication(self):
        for branch in ['main','bad..name','-option','x.lock']:
            with self.subTest(branch=branch),self.assertRaises(WorkError):self.review(branch=branch)
        self.adapter.refs['team/project','factory/feature']=self.base
        with self.assertRaises(WorkError):self.review()
        self.assertEqual(self.adapter.mutations,[])
    def test_stale_local_source_base_or_remote_never_publishes(self):
        review=self.review();(self.target/'README.md').write_text('changed again')
        with self.assertRaises(WorkError):self.publish(review)
        (self.target/'README.md').write_text('accepted update\n')
        self.adapter.refs['team/project','main']='a'*40
        with self.assertRaises(WorkError):self.publish(review)
        self.adapter.refs['team/project','main']=self.base
        self.git('remote','set-url','origin',GITHUB_FIXTURE_URLS['other_repository'])
        with self.assertRaises(WorkError):self.publish(review)
        self.assertEqual(self.adapter.mutations,[])
    def test_lost_push_reply_requires_read_only_inspection_then_explicit_pr(self):
        review=self.review();self.adapter.fail_after_push=True
        with self.assertRaises(WorkError):self.publish(review)
        self.assertEqual(self.handoff.view()['status'],'needs_inspection')
        with self.assertRaises(WorkError):self.publish(review)
        value=self.handoff.reconcile(review['review_hash'],'Tester');self.assertEqual(value['status'],'branch_published')
        self.assertEqual(len(self.adapter.mutations),1)
        self.adapter.fail_after_push=False;self.assertEqual(self.publish(review)['status'],'published')
        self.assertEqual([x[0] for x in self.adapter.mutations],['push','pr'])
    def test_lost_pr_reply_is_reconciled_without_any_replay(self):
        review=self.review();self.adapter.fail_after_pr=True
        with self.assertRaises(WorkError):self.publish(review)
        value=self.handoff.reconcile(review['review_hash'],'Tester');self.assertEqual(value['status'],'published')
        self.assertEqual(len(self.adapter.mutations),2);self.assertEqual(len(self.adapter.prs),1)
    def test_wrong_github_reply_never_records_a_verified_link(self):
        review=self.review();original=self.adapter.pull
        def changed(upstream,number):
            result=original(upstream,number);result['head']['sha']='b'*40;return result
        self.adapter.pull=changed
        with self.assertRaises(WorkError):self.publish(review)
        self.assertFalse(self.handoff.receipt_path.exists());self.assertEqual(self.handoff.view()['status'],'needs_inspection')
    def test_only_plain_known_github_remotes_are_accepted(self):
        for value in [GITHUB_FIXTURE_URLS['credential_bearing_remote'],'https://github.com.evil/team/project','ext::echo boom',GITHUB_FIXTURE_URLS['query_bearing_remote']]:
            with self.subTest(url=value),self.assertRaises(WorkError):remote_repository(value)
        with self.assertRaises(WorkError):self.review(push_repository='unknown/project')
        self.assertEqual(self.adapter.mutations,[])
    def test_local_create_only_lease_cannot_replace_racing_branch(self):
        bare=Path(self.temp.name)/'remote.git';subprocess.run(['git','init','--bare','-q',str(bare)],check=True)
        self.git('push','-q',str(bare),self.base+':refs/heads/feature')
        commit=self.git('rev-parse','HEAD')
        result=subprocess.run(['git','-C',str(self.target),'push','--force-with-lease=refs/heads/feature:',str(bare),commit+':refs/heads/feature'],capture_output=True)
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(subprocess.check_output(['git','--git-dir='+str(bare),'rev-parse','refs/heads/feature']).decode().strip(),self.base)
    def test_transport_uses_isolated_config_raw_objects_and_create_only_cas(self):
        bare=Path(self.temp.name)/'remote.git';subprocess.run(['git','init','--bare','-q',str(bare)],check=True)
        cli=GitHubCLI();cli.executable='/usr/bin/true'
        actual=subprocess.run
        invocations=[]
        def local_transport(argv,**kwargs):
            invocations.append(list(argv))
            argv=[str(bare) if x==GITHUB_FIXTURE_URLS['upstream_https'] else x for x in argv]
            return actual(argv,**kwargs)
        with mock.patch('delivery.github_handoff.subprocess.run',side_effect=local_transport):
            cli.push(self.target,self.git('rev-parse','HEAD'),'team/project','factory/safe')
        self.assertEqual(subprocess.check_output(['git','--git-dir='+str(bare),'rev-parse','refs/heads/factory/safe']).decode().strip(),self.git('rev-parse','HEAD'))
        push=next(args for args in invocations if 'push' in args)
        self.assertIn('--force-with-lease=refs/heads/factory/safe:',push);self.assertNotIn('--force',push)
        self.assertTrue(any(x.startswith('--git-dir=') and 'factory-github-push-' in x for x in push))
        # A same-SHA racing branch reports up-to-date, never newly created.
        with mock.patch('delivery.github_handoff.subprocess.run',side_effect=local_transport), self.assertRaisesRegex(WorkError,'newly created'):
            cli.push(self.target,self.git('rev-parse','HEAD'),'team/project','factory/safe')


if __name__=='__main__':unittest.main()
