#!/usr/bin/env python3
"""Reviewed merge contracts: disposable Git and provider-shaped fakes, no network."""
from __future__ import annotations
import copy
from pathlib import Path
import sys
import unittest
from unittest import mock
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from delivery.pr_merge import PRMerge,PRMergeCLI,MERGE_MUTATION,READY_MUTATION,OBSERVE_QUERY
from delivery.work import WorkError,source_fingerprint
import test_pr_readiness as fixtures


class MergeAdapter:
    available=True
    def __init__(self,payload):
        self.payload=copy.deepcopy(payload);self.calls=[];self.effects=[];self.lost_reply=False;self.reject=False;self.on_perform=None;self.base_race=None
    def pr(self):return self.payload['data']['repository']['pullRequest']
    def observe(self,repository,number):
        self.calls.append(('read',repository,number));return copy.deepcopy(self.payload)
    def perform(self,operation,node_id,expected_head,email,mutation_id):
        self.calls.append(('request',operation,node_id,expected_head,email,mutation_id))
        if self.on_perform:self.on_perform()
        if self.reject:raise WorkError('Fixture server rejection before effect')
        pr=self.pr()
        if expected_head!=pr['headRefOid']:raise WorkError('Fixture expected-head rejection')
        self.effects.append(operation)
        if operation=='ready':pr.update(isDraft=False,mergeStateStatus='CLEAN')
        else:
            parent=self.base_race or pr['baseRefOid']
            pr.update(state='MERGED',merged=True,isDraft=False,mergedAt='2026-12-22T12:00:00Z',mergedBy={'login':self.payload['data']['viewer']['login']},
                      mergeCommit={'oid':'a'*40,'author':{'name':'Fixture author','email':email},
                                   'parents':{'totalCount':2,'nodes':[{'oid':parent},{'oid':expected_head}]}})
            pr['baseRef']['target']['oid']='a'*40
        if self.lost_reply:raise WorkError('Fixture lost response after effect')
        return {'data':{'operation':{'clientMutationId':mutation_id,'pullRequest':{'id':node_id}}}}


class PRMergeTests(unittest.TestCase):
    def test_static_query_contains_the_documented_fields_after_all_replacements(self):
        for field in ('FactoryPullRequestMergeReview','viewer { databaseId login name }','viewerPermission isPrivate mergeCommitAllowed',
                      'id number url state merged isDraft viewerCanUpdate','baseRef { name target { oid } branchProtectionRule',
                      'autoMergeRequest { enabledAt } mergeQueue { __typename }','mergedBy { login }','parents(first: 2)'):
            self.assertIn(field,OBSERVE_QUERY)
        self.assertIn('statusCheckRollup',OBSERVE_QUERY);self.assertIn('reviews(first: 100)',OBSERVE_QUERY)

    def build(self,draft=False):
        fixture=fixtures.PRReadinessTests();fixture.setUp();self.addCleanup(fixture.doCleanups)
        self.work=fixture.work
        payload=copy.deepcopy(fixture.adapter.payload)
        repository=payload['data']['repository'];repository.update(viewerPermission='WRITE',isPrivate=False,mergeCommitAllowed=True)
        payload['data']['viewer']['name']='Fixture author'
        pr=repository['pullRequest'];pr.update(id='PR-reviewed-node',viewerCanUpdate=True,isDraft=draft,
            mergeStateStatus='DRAFT' if draft else 'CLEAN',autoMergeRequest=None,mergeQueue=None,mergedAt=None,mergedBy=None,mergeCommit=None)
        pr['baseRef']={'name':pr['baseRefName'],'target':{'oid':pr['baseRefOid']},'branchProtectionRule':None}
        self.adapter=MergeAdapter(payload);self.service=PRMerge(self.work,self.adapter)
        self.before=(source_fingerprint(self.work.target),self.work.state_path.read_bytes())
        return self.service
    def review(self,operation='merge',email='explicit@example.test'):
        value=self.service.review('' if operation=='ready' else email,operation)
        return value['review']
    def unchanged(self):self.assertEqual((source_fingerprint(self.work.target),self.work.state_path.read_bytes()),self.before)

    def test_passive_views_and_exact_review_never_mutate_remote_or_product(self):
        self.build();self.assertTrue(self.service.view()['can_review']);self.assertEqual(self.adapter.calls,[])
        review=self.review();self.assertEqual(review['email'],'explicit@example.test');self.assertEqual(self.adapter.effects,[])
        calls=list(self.adapter.calls);self.assertTrue(self.service.view()['can_execute']);self.assertEqual(self.adapter.calls,calls);self.unchanged()

    def test_ready_then_merge_require_distinct_reviews_and_confirm_exact_emitted_metadata(self):
        self.build(draft=True)
        with self.assertRaises(WorkError):self.review()
        ready=self.review('ready');value=self.service.execute(ready['review_hash'],'Technical operator')
        self.assertEqual(value['receipt']['outcome']['state'],'ready');self.assertEqual(self.adapter.effects,['ready'])
        merged=self.review();self.assertNotEqual(ready['review_hash'],merged['review_hash']);self.assertTrue(self.service.view()['can_execute'])
        value=self.service.execute(merged['review_hash'],'Technical operator')
        self.assertEqual(value['receipt']['outcome']['state'],'merged');self.assertEqual(self.adapter.effects,['ready','merge'])
        self.assertEqual(value['receipt']['outcome']['merge_commit']['author']['email'],'explicit@example.test')
        self.assertEqual(self.service.execute(merged['review_hash'],'Technical operator')['receipt'],value['receipt']);self.assertEqual(self.adapter.effects,['ready','merge']);self.unchanged()

    def test_explicit_email_and_actor_and_review_hash_are_required(self):
        self.build()
        for email in ('','bad-email','name\n@example.test'):
            with self.subTest(email=email),self.assertRaises(WorkError):self.review(email=email)
        review=self.review()
        for token,actor in ((review['review_hash'],''),('0'*64,'Operator')):
            with self.assertRaises(WorkError):self.service.execute(token,actor)
        self.assertEqual(self.adapter.effects,[]);self.unchanged()

    def test_material_identity_policy_and_observation_drift_refuse_before_effect(self):
        for kind in ('head','base','account','visibility','permission','checks','requested','conflict','queue','automerge'):
            with self.subTest(kind=kind):
                self.build();review=self.review();payload=self.adapter.payload;pr=self.adapter.pr();repo=payload['data']['repository']
                if kind=='head':pr['headRefOid']='b'*40
                elif kind=='base':pr['baseRefOid']='b'*40;pr['baseRef']['target']['oid']='b'*40
                elif kind=='account':payload['data']['viewer']['databaseId']+=1
                elif kind=='visibility':repo['isPrivate']=True
                elif kind=='permission':repo['viewerPermission']='READ'
                elif kind=='checks':pr['commits']['nodes'][0]['commit']['statusCheckRollup']['state']='PENDING'
                elif kind=='requested':pr['reviewDecision']='CHANGES_REQUESTED'
                elif kind=='conflict':pr.update(mergeable='CONFLICTING',mergeStateStatus='DIRTY')
                elif kind=='queue':pr['mergeQueue']={'__typename':'MergeQueue'}
                else:pr['autoMergeRequest']={'enabledAt':'2026-12-22T00:00:00Z'}
                with self.assertRaises(WorkError):self.service.execute(review['review_hash'],'Operator')
                self.assertEqual(self.adapter.effects,[]);self.assertIsNone(self.service.record('intent.json'));self.unchanged()

    def test_no_hosted_ci_or_required_review_is_not_mislabeled_as_pass(self):
        self.build();pr=self.adapter.pr();pr['commits']['nodes'][0]['commit']['statusCheckRollup']=None
        pr['reviewDecision']=None;pr['reviews'].update(totalCount=0,nodes=[])
        review=self.review();self.assertEqual(review['observed']['checks']['status'],'none');self.assertEqual(review['observed']['reviews']['status'],'none')
        pr['baseRef']['branchProtectionRule']={key:False for key in ('requiresApprovingReviews','requiresStatusChecks','requiresStrictStatusChecks','requiresLinearHistory','lockBranch')}
        pr['baseRef']['branchProtectionRule']['requiresStatusChecks']=True
        with self.assertRaises(WorkError):self.review()
        self.assertEqual(self.adapter.effects,[])

    def test_durable_intent_precedes_effect_and_uncertain_response_requires_read_only_reconciliation(self):
        self.build();review=self.review();self.adapter.lost_reply=True
        self.adapter.on_perform=lambda:self.assertEqual(self.service.record('intent.json')['status'],'pending')
        with self.assertRaises(WorkError):self.service.execute(review['review_hash'],'Operator')
        self.assertEqual(self.adapter.effects,['merge']);restored=PRMerge(self.work,self.adapter)
        self.assertTrue(restored.view()['can_reconcile']);self.assertFalse(restored.view()['can_execute'])
        with self.assertRaises(WorkError):restored.execute(review['review_hash'],'Operator')
        value=restored.reconcile('Inspection operator');self.assertEqual(value['receipt']['outcome']['state'],'merged')
        self.assertEqual(self.adapter.effects,['merge']);self.unchanged()

    def test_rejected_operation_needs_inspection_and_new_explicit_review_not_replay(self):
        self.build();review=self.review();self.adapter.reject=True
        with self.assertRaises(WorkError):self.service.execute(review['review_hash'],'Operator')
        self.assertEqual(self.adapter.effects,[]);self.service.reconcile('Inspection operator')
        with self.assertRaises(WorkError):self.service.execute(review['review_hash'],'Operator')
        self.adapter.reject=False;fresh=self.review();self.assertTrue(self.service.view()['can_execute'])
        self.service.execute(fresh['review_hash'],'Operator');self.assertEqual(self.adapter.effects,['merge']);self.unchanged()

    def test_base_race_records_actual_two_parents_without_claiming_atomic_base_freeze(self):
        self.build();review=self.review();self.adapter.base_race='c'*40
        value=self.service.execute(review['review_hash'],'Operator');outcome=value['receipt']['outcome']
        self.assertTrue(outcome['base_advanced']);self.assertEqual(outcome['merge_commit']['parents']['nodes'][0]['oid'],'c'*40)
        self.assertEqual(outcome['merge_commit']['parents']['nodes'][1]['oid'],review['observed']['pr']['head_sha']);self.unchanged()

    def test_cli_emits_only_exact_normal_merge_or_separate_ready_payload(self):
        cli=PRMergeCLI()
        with mock.patch.object(cli,'_api',return_value={}) as api:
            cli.perform('merge','PR-node','a'*40,'chosen@example.test','mutation-one')
            payload=api.call_args.kwargs['payload'];self.assertEqual(payload['query'],MERGE_MUTATION)
            self.assertEqual(payload['variables']['input'],{'pullRequestId':'PR-node','clientMutationId':'mutation-one','expectedHeadOid':'a'*40,'mergeMethod':'MERGE','authorEmail':'chosen@example.test'})
            cli.perform('ready','PR-node','a'*40,'','mutation-two')
            self.assertEqual(api.call_args.kwargs['payload'],{'query':READY_MUTATION,'variables':{'input':{'pullRequestId':'PR-node','clientMutationId':'mutation-two'}}})


if __name__=='__main__':unittest.main()
