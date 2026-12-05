#!/usr/bin/env python3
"""Synthetic GraphQL and disposable recorded PRs; no actual GitHub reads/writes."""
from pathlib import Path
import copy
import hashlib
import json
import subprocess
import sys
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
GITHUB_FIXTURE_URLS=json.loads((ROOT/'tools/fixtures/github_handoff_urls.json').read_text())
from delivery.pr_readiness import PRReadiness, PRReadinessCLI, QUERY, safe_url
from delivery.github_handoff import GitHubCLI
from delivery.work import WorkError, digest, now, source_fingerprint
import test_github_handoff as publication_fixtures


def payload_for(review,receipt):
    """Provider-shaped fixture data only; never a genuine review or CI result."""
    head=receipt['commit'];at=now()
    return {'data':{'viewer':{'databaseId':33,'login':'tester'},'repository':{
        'databaseId':review['upstream']['id'],'nameWithOwner':receipt['upstream'],'pullRequest':{
            'number':receipt['number'],'url':receipt['url'],'state':'OPEN','merged':False,'isDraft':False,
            'headRefName':receipt['branch'],'baseRefName':receipt['base'],'headRefOid':head,'baseRefOid':receipt['base_sha'],
            'headRepository':{'databaseId':review['push_repository']['id'],'nameWithOwner':receipt['push_repository']},
            'baseRepository':{'databaseId':review['upstream']['id'],'nameWithOwner':receipt['upstream']},
            'mergeable':'MERGEABLE','mergeStateStatus':'CLEAN','reviewDecision':'APPROVED',
            'reviews':{'totalCount':1,'pageInfo':{'hasNextPage':False,'hasPreviousPage':False},'nodes':[
                {'id':'R1','author':{'login':'alice'},'state':'APPROVED','submittedAt':at,'commit':{'oid':head},'url':receipt['url']+'#pullrequestreview-1'}]},
            'commits':{'nodes':[{'commit':{'oid':head,'statusCheckRollup':{'state':'SUCCESS','contexts':{
                'totalCount':1,'pageInfo':{'hasNextPage':False,'hasPreviousPage':False},'nodes':[
                    {'__typename':'CheckRun','id':'C1','name':'CI','status':'COMPLETED','conclusion':'SUCCESS',
                     'detailsUrl':'https://github.com/'+receipt['upstream']+'/actions/runs/123',
                     'checkSuite':{'commit':{'oid':head}}}]}}}}]}}}}}


class FakeReadiness:
    available=True
    def __init__(self,payload):self.payload=payload;self.calls=[];self.failure=None;self.on_read=None
    def readiness(self,repository,number):
        self.calls.append((repository,number))
        if self.on_read:self.on_read()
        if self.failure:raise self.failure
        return copy.deepcopy(self.payload)


class PRReadinessTests(unittest.TestCase):
    def setUp(self):
        self.fixture=publication_fixtures.GitHubHandoffTests();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.work=self.fixture.work;self.review=self.fixture.review();self.fixture.publish(self.review)
        self.receipt=self.fixture.handoff._record(self.fixture.handoff.receipt_path)
        self.adapter=FakeReadiness(payload_for(self.review,self.receipt));self.service=PRReadiness(self.work,self.adapter)
    def pr(self):return self.adapter.payload['data']['repository']['pullRequest']
    def check_run(self):return self.pr()['commits']['nodes'][0]['commit']['statusCheckRollup']['contexts']['nodes'][0]
    def check(self):return self.service.check()['snapshot']
    def snapshot(self):
        return {'source':source_fingerprint(self.fixture.target),'state':self.work.state_path.read_bytes(),
            'index':(self.fixture.target/'.git/index').read_bytes(),
            'publication':{str(path.relative_to(self.fixture.handoff.directory)):hashlib.sha256(path.read_bytes()).hexdigest()
                for path in self.fixture.handoff.directory.rglob('*') if path.is_file()},
            'effects':copy.deepcopy(self.fixture.adapter.mutations)}
    def test_explicit_check_and_offline_view_do_not_change_source_publication_or_calls(self):
        before=self.snapshot();self.assertEqual(self.service.view()['status'],'not_checked');self.assertEqual(self.adapter.calls,[])
        result=self.service.check();observed=result['snapshot']
        self.assertEqual(observed['status'],'no_observed_blockers');self.assertTrue(observed['complete'])
        self.assertFalse(result['stale']);self.assertEqual(self.adapter.calls,[(self.receipt['upstream'],self.receipt['number'])])
        self.assertEqual(self.snapshot(),before);self.assertEqual(observed['pr']['head_sha'],self.receipt['commit'])
        with mock.patch.object(self.adapter,'readiness',side_effect=AssertionError('No automatic network read')):
            self.assertEqual(self.service.view()['snapshot'],observed)
        self.assertNotIn('can_merge',result);self.assertEqual(observed['next_action']['url'],self.receipt['url'])
    def test_clear_next_actions_for_draft_failures_reviews_conflicts_and_pending(self):
        cases=[('draft',lambda:self.pr().update(isDraft=True)),
            ('failing_checks',lambda:self.check_run().update(conclusion='FAILURE')),
            ('changes_requested',lambda:self.pr().update(reviewDecision='CHANGES_REQUESTED')),
            ('conflicts',lambda:self.pr().update(mergeable='CONFLICTING',mergeStateStatus='DIRTY')),
            ('pending_checks',lambda:self.check_run().update(status='IN_PROGRESS',conclusion=None)),
            ('review_required',lambda:self.pr().update(reviewDecision='REVIEW_REQUIRED')),
            ('behind',lambda:self.pr().update(mergeStateStatus='BEHIND'))]
        for expected,change in cases:
            with self.subTest(expected=expected):
                self.adapter.payload=payload_for(self.review,self.receipt);change();result=self.check()
                self.assertEqual(result['status'],expected);self.assertTrue(result['next_action']['label'])
    def test_changed_head_never_reuses_original_acceptance_or_ci(self):
        self.pr()['headRefOid']='a'*40
        snapshot=self.check();self.assertEqual(snapshot['status'],'changed_head')
        self.assertFalse(snapshot['pr']['candidate_matches']);self.assertFalse(snapshot['complete'])
        self.assertEqual(snapshot['pr']['accepted_head_sha'],self.receipt['commit'])
    def test_unknown_mergeability_pagination_partial_and_missing_review_policy_stay_unknown(self):
        cases=[lambda:self.pr().update(mergeable='UNKNOWN',mergeStateStatus='UNKNOWN'),
            lambda:self.pr()['reviews'].update(totalCount=101,pageInfo={'hasNextPage':True,'hasPreviousPage':False}),
            lambda:self.adapter.payload.update(errors=[{'message':'provider detail not persisted'}]),
            lambda:self.pr().update(reviewDecision=None)]
        for change in cases:
            self.adapter.payload=payload_for(self.review,self.receipt);change();snapshot=self.check()
            self.assertEqual(snapshot['status'],'unknown');self.assertFalse(snapshot['complete']);self.assertTrue(snapshot['issues'])
    def test_old_approval_commit_is_not_current_candidate_review(self):
        self.pr()['reviews']['nodes'][0]['commit']['oid']='a'*40
        snapshot=self.check();self.assertEqual(snapshot['reviews']['status'],'unknown')
        self.assertEqual(snapshot['status'],'unknown');self.assertFalse(snapshot['complete'])
    def test_latest_opinion_supersedes_earlier_approval_and_partial_cannot_look_green(self):
        review=self.pr()['reviews']['nodes'][0]
        later=dict(review,id='R2',state='CHANGES_REQUESTED',submittedAt='2099-01-01T00:00:00+00:00')
        self.pr()['reviews'].update(totalCount=2,nodes=[review,later])
        self.assertEqual(self.check()['status'],'changes_requested')
        self.adapter.payload=payload_for(self.review,self.receipt)
        self.pr()['reviews'].update(totalCount=101,pageInfo={'hasNextPage':True,'hasPreviousPage':False})
        self.assertEqual(self.check()['reviews']['status'],'unknown')

    def test_timeout_records_unknown_instead_of_leaving_old_positive_observation(self):
        self.check();self.adapter.failure=subprocess.TimeoutExpired('controlled read',30)
        snapshot=self.check();self.assertEqual(snapshot['status'],'unknown');self.assertFalse(snapshot['observed'])

    def test_unavailable_graphql_unknown_cache_replaces_prior_positive_snapshot(self):
        self.assertEqual(self.check()['status'],'no_observed_blockers')
        self.adapter.failure=WorkError('Controlled authentication failure')
        snapshot=self.check();self.assertEqual(snapshot['status'],'unknown');self.assertFalse(snapshot['observed'])
        self.assertTrue(snapshot['checked_at']);self.assertGreaterEqual(len(list((self.service.directory/'history').glob('*.json'))),2)
    def test_wrong_repository_or_pr_identity_never_records_trusted_live_status(self):
        for change in [lambda:self.adapter.payload['data']['repository'].update(databaseId=999),lambda:self.pr().update(number=999),
                lambda:self.pr().update(baseRefName='wrong-base')]:
            self.adapter.payload=payload_for(self.review,self.receipt);change();snapshot=self.check()
            self.assertEqual(snapshot['status'],'unknown');self.assertFalse(snapshot['observed'])
            self.assertEqual(snapshot['pr']['url'],self.receipt['url'])
    def test_cached_observation_becomes_stale_on_source_or_remote_change(self):
        self.check();(self.fixture.target/'README.md').write_text('new local work')
        self.assertTrue(self.service.view()['stale'])
        (self.fixture.target/'README.md').write_text('accepted update\n')
        self.fixture.git('remote','set-url','origin',GITHUB_FIXTURE_URLS['other_repository'])
        self.assertTrue(self.service.view()['stale']);self.assertEqual(len(self.adapter.calls),1)
    def test_unsafe_result_link_is_omitted_and_cannot_be_a_next_action(self):
        self.check_run()['detailsUrl']='javascript:alert(1)'
        snapshot=self.check();self.assertFalse(snapshot['complete']);self.assertEqual(snapshot['status'],'unknown')
        self.assertEqual(snapshot['checks']['items'],[]);self.assertEqual(snapshot['next_action']['url'],self.receipt['url'])
        for bad in ['https://user:password@github.com/ci','https://github.com/ci\n','data:text/html,test',GITHUB_FIXTURE_URLS['query_bearing_remote']]:
            self.assertIsNone(safe_url(bad))
    def test_cache_tamper_and_receipt_change_do_not_relabel_old_observation(self):
        self.check();value=json.loads(self.service.snapshot_path.read_text());value['binding']['status']='merged'
        self.service.snapshot_path.write_text(json.dumps(value));result=self.service.view()
        self.assertEqual(result['status'],'unavailable');self.assertIsNone(result['snapshot']);self.assertEqual(len(self.adapter.calls),1)
    def test_read_only_check_uses_own_lock_and_can_run_while_preview_target_is_locked(self):
        with self.work.locked():
            snapshot=self.check()
        self.assertEqual(snapshot['status'],'no_observed_blockers')
    def test_cli_adapter_uses_static_query_and_explicit_validated_variables(self):
        cli=PRReadinessCLI()
        with mock.patch.object(cli,'_api',return_value={'data':{}}) as api:
            cli.readiness('Team/Project',12)
        self.assertEqual(api.call_args.args,('graphql',))
        payload=api.call_args.kwargs['payload'];self.assertEqual(payload['variables'],{'owner':'team','name':'project','number':12})
        self.assertEqual(payload['query'],QUERY);self.assertNotIn('mutation',QUERY.lower())
    def _old_sync_observation(self):
        from delivery.github_sync import GitHubSync
        service=GitHubSync(self.work)
        check=dict(pr=dict(number=self.receipt['number'],url=self.receipt['url'],state='draft',merged_at=None),
            repository=self.review['upstream'],remote_branch=self.receipt['base'],checked_at='2000-01-01T00:00:00+00:00',
            local=service._local(),remotes_hash=digest(self.fixture.handoff._remotes()),relation='up_to_date',remote_sha=self.receipt['base_sha'])
        service._save(service.check_path,check)
        return service

    def test_newer_readiness_merge_updates_ledger_only_not_sync_or_local_update_authority(self):
        from delivery.project_delivery import ProjectDelivery
        sync=self._old_sync_observation();saved=sync.check_path.read_bytes();before=self.snapshot()
        original=ProjectDelivery(self.fixture.target).view()['items'][0]
        self.assertEqual(original['pull_request']['state'],'draft')
        self.pr().update(state='MERGED',merged=True);snapshot=self.check()
        with mock.patch.object(self.adapter,'readiness',side_effect=AssertionError('Ledger is offline')):
            row=ProjectDelivery(self.fixture.target).view()['items'][0]
        self.assertEqual(row['pull_request']['state'],'merged')
        self.assertEqual(row['pull_request']['observation_source'],'pr_readiness')
        self.assertEqual(row['pull_request']['checked_at'],snapshot['checked_at'])
        self.assertEqual(row['stages'][3]['status'],'complete');self.assertEqual(row['stages'][4]['status'],'not_recorded')
        self.assertIsNone(row['update']);self.assertEqual(sync.check_path.read_bytes(),saved)
        self.assertFalse(sync.view()['can_update']);self.assertEqual(self.snapshot(),before)

    def test_changed_head_or_unverified_identity_never_promotes_ledger_merge(self):
        from delivery.project_delivery import ProjectDelivery
        self._old_sync_observation()
        for change in (lambda:self.pr().update(headRefOid='a'*40),lambda:self.pr()['headRepository'].update(databaseId=999)):
            self.adapter.payload=payload_for(self.review,self.receipt);self.pr().update(state='MERGED',merged=True)
            change();self.check();row=ProjectDelivery(self.fixture.target).view()['items'][0]
            self.assertEqual(row['pull_request']['state'],'draft');self.assertEqual(row['pull_request']['observation_source'],'github_sync')
            self.assertNotEqual(row['stages'][3]['status'],'complete');self.assertIsNone(row['update'])

    def test_terminal_merged_and_closed_are_observations_not_local_updates(self):
        before=self.snapshot()
        self.pr().update(state='MERGED',merged=True);self.assertEqual(self.check()['status'],'merged')
        self.pr().update(state='CLOSED',merged=False);self.assertEqual(self.check()['status'],'closed')
        self.assertEqual(self.snapshot(),before)


if __name__=='__main__':unittest.main()
