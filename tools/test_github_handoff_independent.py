#!/usr/bin/env python3
"""Independent GitHub handoff contracts: disposable Git + fake forge, no network."""
from pathlib import Path
import copy
import json
import subprocess
import sys
import tempfile
import unittest
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tools')]
GITHUB_FIXTURE_URLS = json.loads((ROOT/'tools/fixtures/github_handoff_urls.json').read_text())
from delivery.accepted_handoff import AcceptedHandoff
from delivery.github_handoff import GitHubHandoff
from delivery.work import Coordinator, WorkError
from test_work_coordinator import FixtureExecutor


class IndependentForge:
    available = True
    def __init__(self, base):
        self.base = base
        self.reads, self.effects = [], []
        self.repos = {
            'upstream/inspector': dict(id=101, full_name='upstream/inspector', private=False,
                default_branch='main', permissions=dict(push=False)),
            'daniel/inspector': dict(id=202, full_name='daniel/inspector', private=False,
                default_branch='main', permissions=dict(push=True), fork=True, source=dict(id=101)),
        }
        self.branches = {('upstream/inspector', 'main'):base, ('daniel/inspector','main'):base}
        self.account_value = dict(id=303, login='daniel')
        self.prs = {}
        self.fail_after_push = False
        self.fail_after_pr = False
        self.pr_override = {}
    def account(self):
        self.reads.append('account'); return copy.deepcopy(self.account_value)
    def repository(self, name):
        self.reads.append(('repository', name)); return copy.deepcopy(self.repos[name])
    def branch(self, repository, branch):
        self.reads.append(('branch', repository, branch)); return self.branches.get((repository,branch))
    def pulls(self, upstream, push_repository, branch, base):
        self.reads.append(('pulls', upstream, push_repository, branch, base)); return list(copy.deepcopy(self.prs).values())
    def pull(self, upstream, number):
        self.reads.append(('pull', upstream, number)); return copy.deepcopy(self.prs[number])
    def push(self, target, commit, repository, branch):
        self.effects.append(('push', repository, branch, commit))
        if (repository,branch) in self.branches: raise WorkError('Independent create-only ref conflict')
        self.branches[(repository,branch)] = commit
        if self.fail_after_push: raise WorkError('Independent transport result lost after push')
    def create_pull(self, upstream, payload):
        self.effects.append(('pr', upstream, copy.deepcopy(payload)))
        owner, branch = payload['head'].split(':',1)
        head_repo = next(repo for repo in self.repos.values() if repo['full_name'].startswith(owner+'/'))
        self.prs[1] = dict(number=1, html_url='https://github.com/'+upstream+'/pull/1',
            state='open', draft=True, merged=False, title=payload['title'], body=payload['body'],
            base=dict(ref=payload['base'], sha=self.branches[(upstream,payload['base'])], repo=dict(id=self.repos[upstream]['id'])),
            head=dict(ref=branch, sha=self.branches[(head_repo['full_name'],branch)], repo=dict(id=head_repo['id'])))
        self.prs[1].update(copy.deepcopy(self.pr_override))
        if self.fail_after_pr: raise WorkError('Independent API result lost after create')
        return dict(number=1)


class GitHubIndependentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.target = Path(self.temp.name).resolve()/'app'; self.target.mkdir()
        self.git('init','-q','-b','main'); self.git('config','user.name','Independent QA'); self.git('config','user.email','qa@example.test')
        (self.target/'README.md').write_text('Synthetic baseline\n')
        self.git('add','README.md'); self.git('commit','-qm','Baseline')
        self.base = self.git('rev-parse','HEAD')
        self.git('remote','add','upstream',GITHUB_FIXTURE_URLS['inspector_upstream'])
        self.git('remote','add','origin',GITHUB_FIXTURE_URLS['inspector_fork'])
        self.executor = FixtureExecutor(self.target)
        self.work = Coordinator(self.target,'independent-github',self.executor)
        s = self.work.create('Synthetic accepted update',[[sys.executable,'-c','pass']])
        s = self.work.approve(self.work.scope_digest(s),'synthetic scope actor')
        self.work.accept(s['expected_fingerprint'],'synthetic acceptance actor')
        local = AcceptedHandoff(self.work); review = local.review('Independent accepted update','QA','qa@example.test')
        local.commit(review['review_hash'],review['candidate'],'synthetic local commit actor')
        self.candidate = review['candidate']; self.commit = self.git('rev-parse','HEAD')
        self.forge = IndependentForge(self.base); self.handoff = GitHubHandoff(self.work,self.forge)
        self.state_bytes = self.work.state_path.read_bytes()
        self.index_bytes = (self.target/'.git/index').read_bytes()
        self.config_bytes = (self.target/'.git/config').read_bytes()
    def git(self,*args):
        return subprocess.check_output(['git','-C',str(self.target),*args],stderr=subprocess.DEVNULL).decode().strip()
    def review(self, branch='factory/qa-check'):
        view = self.handoff.review('upstream/inspector','daniel/inspector','main',branch,
            'Copy the accepted PID','Verified locally; synthetic publication contract.')
        return view['review']
    def publish(self, review):
        return self.handoff.publish(review['review_hash'],review['candidate'],'independent publication actor')
    def test_views_are_network_free_and_review_has_no_external_effects(self):
        view = self.handoff.view(); self.assertTrue(view['can_review']); self.assertEqual(self.forge.reads,[])
        review = self.review(); self.assertEqual(self.forge.effects,[])
        self.assertEqual(review['base_sha'],self.base); self.assertEqual(review['commit'],self.commit)
        self.assertFalse(review['upstream']['permissions']['push']); self.assertTrue(review['push_repository']['permissions']['push'])
    def test_read_only_upstream_existing_fork_publish_preserves_local_work(self):
        review = self.review(); result = self.publish(review)
        self.assertEqual(result['receipt']['commit'],self.commit)
        self.assertEqual(result['receipt']['url'],GITHUB_FIXTURE_URLS['inspector_pr_one'])
        self.assertEqual([x[0] for x in self.forge.effects],['push','pr'])
        self.assertEqual(self.forge.branches[('upstream/inspector','main')],self.base)
        self.assertEqual(self.forge.branches[('daniel/inspector','main')],self.base)
        self.assertEqual(self.work.state_path.read_bytes(),self.state_bytes)
        self.assertEqual((self.target/'.git/index').read_bytes(),self.index_bytes)
        self.assertEqual((self.target/'.git/config').read_bytes(),self.config_bytes)
        self.assertEqual(self.publish(review)['receipt']['commit'],self.commit)
        self.assertEqual(len(self.forge.effects),2)
        self.assertEqual(self.git('status','--porcelain'),'')
    def test_missing_remotes_does_not_infer_username_repository_or_query_network(self):
        self.git('remote','remove','origin'); self.git('remote','remove','upstream')
        view = self.handoff.view(); self.assertFalse(view['can_review']); self.assertFalse(view['configured'])
        self.assertIn('remote',view['reason']); self.assertEqual(self.forge.reads,[]); self.assertEqual(self.forge.effects,[])
    def test_base_or_default_branch_cannot_be_publication_target(self):
        with self.assertRaises(WorkError): self.review('main')
        self.assertEqual(self.forge.effects,[])
    def test_preexisting_feature_branch_is_not_adopted_or_overwritten(self):
        self.forge.branches[('daniel/inspector','factory/qa-check')] = self.base
        with self.assertRaises(WorkError): self.review()
        self.assertEqual(self.forge.effects,[])
    def test_unrelated_or_read_only_push_repository_is_rejected(self):
        for change in [dict(source=dict(id=999)),dict(permissions=dict(push=False))]:
            before = copy.deepcopy(self.forge.repos['daniel/inspector'])
            self.forge.repos['daniel/inspector'].update(change)
            with self.assertRaises(WorkError): self.review()
            self.forge.repos['daniel/inspector'] = before
        self.assertEqual(self.forge.effects,[])
    def test_changed_source_staging_or_remote_invalidates_review_before_effect(self):
        review = self.review(); (self.target/'feature.txt').write_text('unreviewed')
        with self.assertRaises(WorkError): self.publish(review)
        self.assertEqual(self.forge.effects,[])
        (self.target/'feature.txt').write_text('implemented'); self.git('add','feature.txt')
        # Introduce a staged removal while leaving the accepted worktree intact.
        self.git('update-index','--force-remove','feature.txt')
        with self.assertRaises(WorkError): self.publish(review)
        self.assertEqual(self.forge.effects,[])
    def test_remote_identity_permissions_account_and_base_changes_block_publication(self):
        review = self.review()
        mutations = [
            (lambda: self.forge.account_value.update(id=404), lambda: self.forge.account_value.update(id=303)),
            (lambda: self.forge.repos['upstream/inspector'].update(id=999), lambda: self.forge.repos['upstream/inspector'].update(id=101)),
            (lambda: self.forge.repos['daniel/inspector'].update(private=True), lambda: self.forge.repos['daniel/inspector'].update(private=False)),
            (lambda: self.forge.branches.update({('upstream/inspector','main'):'a'*40}), lambda: self.forge.branches.update({('upstream/inspector','main'):self.base})),
        ]
        for mutate,restore in mutations:
            mutate()
            with self.assertRaises(WorkError): self.publish(review)
            restore()
        self.assertEqual(self.forge.effects,[])
    def test_push_uncertainty_needs_read_only_reconciliation_and_new_explicit_action(self):
        review = self.review(); self.forge.fail_after_push=True
        with self.assertRaises(WorkError): self.publish(review)
        self.assertTrue(self.handoff.view()['can_reconcile'])
        effects = copy.deepcopy(self.forge.effects)
        with self.assertRaises(WorkError): self.publish(review)
        self.assertEqual(self.forge.effects,effects)
        inspected = self.handoff.reconcile(review['review_hash'],'independent inspector')
        self.assertEqual(self.forge.effects,effects); self.assertEqual(inspected['status'],'branch_published')
        self.forge.fail_after_push=False; self.publish(review)
        self.assertEqual([x[0] for x in self.forge.effects],['push','pr'])
    def test_lost_pr_response_reconciles_exact_remote_result_without_duplicate(self):
        review = self.review(); self.forge.fail_after_pr=True
        with self.assertRaises(WorkError): self.publish(review)
        effects = copy.deepcopy(self.forge.effects)
        result = self.handoff.reconcile(review['review_hash'],'independent inspector')
        self.assertEqual(result['receipt']['commit'],self.commit); self.assertEqual(self.forge.effects,effects)
    def test_unverified_pr_link_or_identity_never_becomes_receipt(self):
        review = self.review(); self.forge.pr_override=dict(html_url='https://evil.example/pull/1')
        with self.assertRaises(WorkError): self.publish(review)
        self.assertIsNone(self.handoff.view()['receipt'])
        self.assertTrue(self.handoff.view()['can_reconcile'])
        effects = copy.deepcopy(self.forge.effects)
        with self.assertRaises(WorkError): self.handoff.reconcile(review['review_hash'],'independent inspector')
        self.assertEqual(self.forge.effects,effects)


if __name__ == '__main__': unittest.main()
