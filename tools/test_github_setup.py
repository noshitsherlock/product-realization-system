#!/usr/bin/env python3
"""Repository setup contracts against disposable Git and scripted GitHub only."""
from pathlib import Path
import copy
import json
import sys
import unittest
from unittest import mock
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tools')]
from delivery.github_setup import GitHubSetup
from delivery.work import WorkError
import test_github_handoff as fixture_module

class SetupGitHub(fixture_module.FakeGitHub):
    def __init__(self, base):
        super().__init__(base)
        self.fail_create = False
        self.fail_push = False
    def lookup(self, name):
        return copy.deepcopy(self.repos.get(name))
    def branches(self, name):
        return [{'name':branch} for repo,branch in self.refs if repo==name]
    def references(self, name):
        return ['refs/heads/'+branch for repo,branch in self.refs if repo==name]
    def create_repository(self, name, private, description):
        key='tester/'+name
        if key in self.repos: raise WorkError('Already exists')
        self.mutations.append(('create',key))
        value=dict(id=99, full_name=key, private=private, description=description,
            owner={'id':33}, default_branch='main', permissions={'push':True})
        self.repos[key]=value
        if self.fail_create: raise WorkError('Lost creation response')
        return copy.deepcopy(value)
    def push(self, *args):
        super().push(*args)
        if self.fail_push: raise WorkError('Lost push response')

class SetupTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixture_module.GitHubHandoffTests('test_only_plain_known_github_remotes_are_accepted');self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.git=self.fixture.git; self.git('remote','remove','origin')
        self.target=self.fixture.target;self.work=self.fixture.work
        self.adapter=SetupGitHub(self.fixture.base); self.setup=GitHubSetup(self.work,self.adapter)
        self.state=self.work.state_path.read_bytes();self.head=self.git('rev-parse','HEAD');self.index=(self.target/'.git/index').read_bytes()
    def review(self, **kw):
        v=self.setup.review(kw.get('mode','create'),kw.get('repository','tester/new-project'),kw.get('visibility','private'))
        self.assertTrue(v['can_execute']);return v['review']
    def execute(self, review):return self.setup.execute(review['review_hash'],'Tester')
    def unchanged(self):
        self.assertEqual(self.state,self.work.state_path.read_bytes());self.assertEqual(self.index,(self.target/'.git/index').read_bytes());self.assertEqual(self.head,self.git('rev-parse','HEAD'))
    def test_create_private_baseline_and_connect_without_product_change(self):
        r=self.review();self.assertEqual(r['visibility'],'private');self.assertEqual(len(r['history']['commits']),2)
        result=self.execute(r);self.assertEqual(result['status'],'complete');self.assertEqual(self.adapter.mutations,[('create','tester/new-project'),('push','tester/new-project','main')]);self.assertEqual(self.git('remote','get-url','origin'),'https://github.com/tester/new-project.git');self.unchanged()
        with self.assertRaises(WorkError):self.execute(r)
    def test_public_is_explicit_reviewed_effect(self):
        r=self.review(visibility='public');self.execute(r);self.assertFalse(self.adapter.repos['tester/new-project']['private']);self.unchanged()
    def test_connect_matching_nonempty_does_not_push(self):
        r=self.review(mode='connect',repository='tester/project');self.assertFalse(r['seed']);self.execute(r);self.assertEqual(self.adapter.mutations,[]);self.unchanged()
    def test_connect_empty_publishes_reviewed_baseline(self):
        self.adapter.refs.pop(('tester/project','main'));r=self.review(mode='connect',repository='tester/project');self.assertTrue(r['seed']);self.execute(r);self.assertEqual(self.adapter.mutations,[('push','tester/project','main')])
    def test_foreign_creation_or_unrelated_history_refuses(self):
        with self.assertRaises(WorkError):self.review(repository='other/new-project')
        self.adapter.refs['tester/project','main']='a'*40
        with self.assertRaises(WorkError):self.review(mode='connect',repository='tester/project')
        self.assertEqual(self.adapter.mutations,[])
    def test_origin_never_replaced(self):
        self.git('remote','add','origin','https://github.com/tester/project.git')
        with self.assertRaises(WorkError):self.review()
        self.assertEqual(self.git('remote','get-url','origin'),'https://github.com/tester/project.git')
    def test_local_and_account_drift_before_creation_refuses(self):
        r=self.review();(self.target/'README.md').write_text('drift')
        with self.assertRaises(WorkError):self.execute(r)
        self.assertEqual(self.adapter.mutations,[])
    def test_account_drift_before_creation_refuses(self):
        r=self.review()
        with mock.patch.object(self.adapter,'account',return_value={'id':44,'login':'elsewhere'}):
            with self.assertRaises(WorkError):self.execute(r)
        self.assertEqual(self.adapter.mutations,[])
    def test_config_drift_refuses(self):
        r=self.review();self.git('config','test.unrelated','changed')
        with self.assertRaises(WorkError):self.execute(r)
        self.assertEqual(self.adapter.mutations,[])
    def test_lost_create_is_inspect_then_explicit_continue_without_second_create(self):
        r=self.review();self.adapter.fail_create=True
        with self.assertRaises(WorkError):self.execute(r)
        with self.assertRaises(WorkError):self.execute(r)
        v=self.setup.reconcile('Tester');self.assertTrue(v['can_execute']);self.assertEqual(self.adapter.mutations,[('create','tester/new-project')])
        self.execute(r);self.assertEqual([x[0] for x in self.adapter.mutations],['create','push']);self.unchanged()
    def test_lost_push_inspection_never_pushes_again(self):
        r=self.review();self.adapter.fail_push=True
        with self.assertRaises(WorkError):self.execute(r)
        self.setup.reconcile('Tester');self.execute(r)
        self.assertEqual([x[0] for x in self.adapter.mutations],['create','push']);self.unchanged()
    def test_visibility_drift_after_lost_create_refuses(self):
        r=self.review();self.adapter.fail_create=True
        with self.assertRaises(WorkError):self.execute(r)
        self.adapter.repos['tester/new-project']['private']=False
        with self.assertRaises(WorkError):self.setup.reconcile('Tester')
        self.assertEqual([x[0] for x in self.adapter.mutations],['create'])
    def test_remote_head_drift_before_connection_refuses(self):
        r=self.review(mode='connect',repository='tester/project');self.adapter.refs['tester/project','main']='b'*40
        with self.assertRaises(WorkError):self.execute(r)
        self.assertEqual(self.git('remote'),'');self.assertEqual(self.adapter.mutations,[])
    def test_config_lock_is_not_removed_or_overwritten(self):
        r=self.review();lock=self.target/'.git/config.lock';lock.write_text('owned by another Git operation')
        with self.assertRaises((WorkError,OSError)):self.execute(r)
        self.assertEqual(lock.read_text(),'owned by another Git operation');self.assertEqual(self.git('remote'),'')
    def test_new_config_lock_after_attachment_is_preserved(self):
        review=self.review();lock=self.target/'.git/config.lock'
        import os
        replace=os.replace
        def install(source,destination):
            replace(source,destination)
            if Path(source)==lock and Path(destination)==self.target/'.git/config':
                lock.write_text('a later independent Git operation')
        with mock.patch('delivery.github_setup.os.replace',side_effect=install):
            self.assertEqual(self.execute(review)['status'],'complete')
        self.assertEqual(lock.read_text(),'a later independent Git operation');self.unchanged()

    def test_explicit_local_close_keeps_uncertain_history_and_requires_fresh_review(self):
        review=self.review()
        with mock.patch.object(self.adapter,'create_repository',side_effect=WorkError('Denied')):
            with self.assertRaises(WorkError):self.execute(review)
        with self.assertRaises(WorkError):self.setup.reconcile('Tester')
        old_review=self.setup._record(self.setup.review_path);old_intent=self.setup._record(self.setup.intent_path)
        from delivery.work import digest
        with mock.patch.object(self.adapter,'lookup',side_effect=AssertionError('Local close must not query GitHub')):
            closed=self.setup.close_review(review['review_hash'],'Tester')
        self.assertTrue(closed['can_review']);self.assertFalse(closed['can_execute'])
        with self.assertRaises(WorkError):self.execute(review)
        self.assertEqual(self.setup._record(self.setup.directory/'history'/'intent'/(digest(old_intent)+'.json')),old_intent)
        self.assertEqual(self.setup._record(self.setup.directory/'history'/'review'/(digest(old_review)+'.json')),old_review)
        fresh=self.review();self.assertNotEqual(review['review_hash'],fresh['review_hash']);self.execute(fresh);self.unchanged()

    def test_closed_intent_cannot_be_reopened_by_reconciliation(self):
        review=self.review();self.adapter.fail_create=True
        with self.assertRaises(WorkError):self.execute(review)
        self.setup.close_review(review['review_hash'],'Tester')
        with mock.patch.object(self.adapter,'lookup',side_effect=AssertionError('Closed intent must not query GitHub')):
            with self.assertRaises(WorkError):self.setup.reconcile('Tester')
        with self.assertRaises(WorkError):self.execute(review)
        self.assertEqual(self.adapter.mutations,[('create','tester/new-project')])

    def test_no_network_for_view_or_receipt_reload(self):
        with mock.patch.object(self.adapter,'lookup',side_effect=AssertionError('view network')):
            self.assertTrue(self.setup.view()['can_review'])
        r=self.review();self.execute(r)
        with mock.patch.object(self.adapter,'lookup',side_effect=AssertionError('view network')):
            self.assertEqual(GitHubSetup(self.work,self.adapter).view()['status'],'complete')
    def test_tampered_review_refuses_without_effect(self):
        r=self.review();p=self.setup.review_path;d=json.loads(p.read_text());d['binding']['visibility']='public';p.write_text(json.dumps(d))
        with self.assertRaises(WorkError):self.execute(r)
        self.assertEqual(self.adapter.mutations,[])

if __name__=='__main__':unittest.main()
