"""Independent read-only PR-readiness QA with controlled remote observations."""
import copy
import http.client
import json
from pathlib import Path
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
GITHUB_FIXTURE_URLS=json.loads((ROOT/'tools/fixtures/github_handoff_urls.json').read_text())
from delivery.work import WorkError, source_fingerprint
import test_github_handoff_independent as publication_fixtures


class IndependentReadinessAdapter:
    available=True
    def __init__(self):
        self.raw=None
        self.calls=[]
        self.failure=None
    def readiness(self,repository,number):
        self.calls.append((repository,number))
        if self.failure:
            raise self.failure
        return copy.deepcopy(self.raw)


def observed_pr(fixture):
    """Independent controlled GraphQL evidence for the published fixture's exact PR."""
    sha=fixture.commit
    checks={'totalCount':1,'pageInfo':{'hasNextPage':False,'hasPreviousPage':False},'nodes':[
        {'__typename':'CheckRun','id':'CI-1','name':'Independent CI','status':'COMPLETED',
         'conclusion':'SUCCESS','detailsUrl':GITHUB_FIXTURE_URLS['inspector_check_run'],
         'checkSuite':{'commit':{'oid':sha}}}]}
    reviews={'totalCount':1,'pageInfo':{'hasNextPage':False,'hasPreviousPage':False},'nodes':[
        {'id':'REVIEW-1','author':{'login':'independent-reviewer'},'state':'APPROVED',
         'submittedAt':'2026-12-05T12:00:00Z','commit':{'oid':sha},
         'url':GITHUB_FIXTURE_URLS['inspector_review_one']}]}
    pr={'number':1,'url':GITHUB_FIXTURE_URLS['inspector_pr_one'],'state':'OPEN','merged':False,
        'isDraft':False,'headRefName':'factory/qa-check','baseRefName':'main','headRefOid':sha,
        'baseRefOid':fixture.base,'headRepository':{'databaseId':202,'nameWithOwner':'daniel/inspector'},
        'baseRepository':{'databaseId':101,'nameWithOwner':'upstream/inspector'},
        'mergeable':'MERGEABLE','mergeStateStatus':'CLEAN','reviewDecision':'APPROVED','reviews':reviews,
        'commits':{'nodes':[{'commit':{'oid':sha,'statusCheckRollup':{'state':'SUCCESS','contexts':checks}}}]}}
    return {'data':{'viewer':{'databaseId':303,'login':'daniel'},'repository':{
        'databaseId':101,'nameWithOwner':'upstream/inspector','pullRequest':pr}}}


class PRReadinessIndependentTests(unittest.TestCase):
    def setUp(self):
        from delivery.pr_readiness import PRReadiness
        self.fixture=publication_fixtures.GitHubIndependentTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        review=self.fixture.review()
        self.fixture.publish(review)
        self.work=self.fixture.work
        self.adapter=IndependentReadinessAdapter()
        self.adapter.raw=observed_pr(self.fixture)
        self.service=PRReadiness(self.work,self.adapter)

    def protected_snapshot(self):
        f=self.fixture
        return {'state':self.work.state_path.read_bytes(),'source':source_fingerprint(f.target),
            'head':f.git('rev-parse','HEAD'),'index':(f.target/'.git/index').read_bytes(),
            'config':(f.target/'.git/config').read_bytes(),
            'local_receipt':f.handoff.local.receipt_path.read_bytes(),
            'publication_receipt':f.handoff.receipt_path.read_bytes(),
            'model_calls':list(f.executor.calls),'remote_effects':copy.deepcopy(f.forge.effects)}

    def test_legacy_record_view_does_not_dispatch_or_mutate_any_authority(self):
        before=self.protected_snapshot()
        for _ in range(3):
            value=self.service.view()
            self.assertEqual(value['status'],'not_checked')
            self.assertIsNone(value['snapshot'])
            self.assertTrue(value['can_check'])
        self.assertEqual(self.adapter.calls,[])
        self.assertEqual(self.protected_snapshot(),before)

    def test_explicit_check_binds_exact_pr_and_cached_reads_are_offline(self):
        from delivery.pr_readiness import PRReadiness
        before=self.protected_snapshot()
        self.service.check()
        value=self.service.view()
        self.assertEqual(self.adapter.calls,[('upstream/inspector',1)])
        self.assertEqual(value['status'],'observed')
        snapshot=value['snapshot']
        self.assertTrue(snapshot['complete'])
        self.assertEqual(snapshot['status'],'no_observed_blockers')
        self.assertEqual(snapshot['pr']['head_sha'],self.fixture.commit)
        self.assertEqual(snapshot['pr']['number'],1)
        self.assertEqual(snapshot['next_action']['url'],GITHUB_FIXTURE_URLS['inspector_pr_one'])
        self.assertIn('github',snapshot['next_action']['label'].lower())
        self.assertTrue(any(word in snapshot['next_action']['label'].lower() for word in ('confirm','review')))
        self.assertNotIn('ready to merge',snapshot['next_action']['label'].lower())
        self.assertTrue(snapshot['checked_at'])
        for _ in range(3):
            self.assertEqual(PRReadiness(self.work,self.adapter).view()['snapshot'],snapshot)
        self.assertEqual(len(self.adapter.calls),1)
        self.assertEqual(self.protected_snapshot(),before)

    def test_incomplete_or_blocked_dimensions_never_become_positive_readiness(self):
        baseline=observed_pr(self.fixture)
        before=self.protected_snapshot()
        for case in ('running','failed','absent','review-waiting','old-head-review','draft',
                     'conflicts','unknown-mergeability','behind','check-pages','review-pages','partial-permission'):
            with self.subTest(case=case):
                raw=copy.deepcopy(baseline)
                pr=raw['data']['repository']['pullRequest']
                contexts=pr['commits']['nodes'][0]['commit']['statusCheckRollup']['contexts']
                if case=='running':contexts['nodes'][0].update(status='IN_PROGRESS',conclusion=None)
                elif case=='failed':contexts['nodes'][0]['conclusion']='FAILURE'
                elif case=='absent':pr['commits']['nodes'][0]['commit']['statusCheckRollup']=None
                elif case=='review-waiting':
                    pr['reviewDecision']='REVIEW_REQUIRED';pr['reviews'].update(totalCount=0,nodes=[])
                elif case=='old-head-review':pr['reviews']['nodes'][0]['commit']['oid']='a'*40
                elif case=='draft':pr['isDraft']=True
                elif case=='conflicts':pr.update(mergeable='CONFLICTING',mergeStateStatus='DIRTY')
                elif case=='unknown-mergeability':pr.update(mergeable='UNKNOWN',mergeStateStatus='UNKNOWN')
                elif case=='behind':pr['mergeStateStatus']='BEHIND'
                elif case=='check-pages':contexts.update(totalCount=101,pageInfo={'hasNextPage':True,'hasPreviousPage':False})
                elif case=='review-pages':pr['reviews'].update(totalCount=101,pageInfo={'hasNextPage':True,'hasPreviousPage':False})
                elif case=='partial-permission':
                    raw['errors']=[{'message':'Controlled review permission denial','path':['repository','pullRequest','reviews']}]
                    pr['reviews']=None
                self.adapter.raw=raw
                self.service.check()
                view=self.service.view()
                self.assertIsNotNone(view['snapshot'])
                snapshot=view['snapshot']
                self.assertNotEqual(snapshot['status'],'no_observed_blockers',snapshot)
                if case in ('check-pages','review-pages','partial-permission'):
                    self.assertFalse(snapshot['complete'])
                    self.assertTrue(snapshot['issues'])
                if case=='partial-permission':
                    self.assertEqual(snapshot['checks']['status'],'passing')
                self.assertEqual(self.protected_snapshot(),before)

    def test_changed_head_cannot_reuse_old_checks_or_review_approval(self):
        self.service.check()
        original=self.service.view()['snapshot']
        self.assertEqual(original['status'],'no_observed_blockers')
        raw=copy.deepcopy(self.adapter.raw)
        pr=raw['data']['repository']['pullRequest']
        pr['headRefOid']='b'*40
        pr['commits']['nodes'][0]['commit']['oid']='b'*40
        # CI and the review deliberately still name the prior accepted head.
        self.adapter.raw=raw
        self.service.check()
        view=self.service.view()
        snapshot=view['snapshot']
        self.assertEqual(snapshot['pr']['head_sha'],'b'*40)
        self.assertFalse(snapshot['pr']['candidate_matches'])
        self.assertNotEqual(snapshot['status'],'no_observed_blockers')
        self.assertNotEqual(snapshot['checks']['status'],'passing')
        self.assertNotEqual(snapshot['reviews']['status'],'approved')

    def test_terminal_pr_guidance_is_not_an_invitation_to_merge(self):
        for state in ('MERGED','CLOSED'):
            with self.subTest(state=state):
                raw=observed_pr(self.fixture)
                raw['data']['repository']['pullRequest'].update(state=state,merged=state=='MERGED')
                self.adapter.raw=raw
                self.service.check()
                snapshot=self.service.view()['snapshot']
                self.assertEqual(snapshot['status'],state.lower())
                self.assertNotIn('ready to merge',snapshot['next_action']['label'].lower())
                self.assertEqual(snapshot['next_action']['url'],GITHUB_FIXTURE_URLS['inspector_pr_one'])

    def test_wrong_remote_identity_produces_unknown_not_current_positive_evidence(self):
        before=self.protected_snapshot()
        for case in ('repository-id','repository-name','pr-number','pr-url','head-repository','head-ref'):
            with self.subTest(case=case):
                raw=observed_pr(self.fixture)
                repo=raw['data']['repository'];pr=repo['pullRequest']
                if case=='repository-id':repo['databaseId']=999
                elif case=='repository-name':repo['nameWithOwner']='different/project'
                elif case=='pr-number':pr['number']=7
                elif case=='pr-url':pr['url']=GITHUB_FIXTURE_URLS['unrelated_pr_one']
                elif case=='head-repository':pr['headRepository']['databaseId']=999
                elif case=='head-ref':pr['headRefName']='factory/unrelated-source'
                self.adapter.raw=raw
                self.service.check()
                snapshot=self.service.view()['snapshot']
                self.assertFalse(snapshot['complete'])
                self.assertEqual(snapshot['status'],'unknown')
                self.assertTrue(snapshot['issues'])
                self.assertEqual(snapshot['pr']['url'],GITHUB_FIXTURE_URLS['inspector_pr_one'])
                self.assertEqual(self.protected_snapshot(),before)

    def test_tampered_cache_is_unavailable_without_remote_refresh(self):
        self.service.check()
        original=self.service.snapshot_path.read_bytes()
        calls=list(self.adapter.calls)
        record=json.loads(original)
        record['binding']['pr']['url']=GITHUB_FIXTURE_URLS['unrelated_pr_99']
        self.service.snapshot_path.write_text(json.dumps(record))
        view=self.service.view()
        self.assertEqual(view['status'],'unavailable')
        self.assertIsNone(view['snapshot'])
        self.assertFalse(view['can_check'])
        self.assertEqual(self.adapter.calls,calls)
        self.service.snapshot_path.write_bytes(original)
        self.assertEqual(self.service.view()['status'],'observed')
        self.assertEqual(self.adapter.calls,calls)

    def test_read_failure_preserves_existing_sync_and_publication_evidence(self):
        from delivery.github_sync import GitHubSync
        import test_github_sync_independent as sync_fixtures
        forge=sync_fixtures.SyncForge(self.fixture.base,self.fixture.target,self.fixture.commit)
        forge.prs=copy.deepcopy(self.fixture.forge.prs)
        forge.prs[1]['base']['repo']['full_name']='upstream/inspector'
        sync=GitHubSync(self.work,forge)
        sync.check()
        sync_bytes=sync.check_path.read_bytes()
        before=self.protected_snapshot()
        self.service.check()
        first=self.service.view()['snapshot']
        self.assertEqual(first['status'],'no_observed_blockers')
        for failure in (TimeoutError('Controlled readiness read timeout'),
                        subprocess.TimeoutExpired(['controlled-read-only-query'],30),
                        WorkError('Controlled permission refusal')):
            with self.subTest(failure=type(failure).__name__):
                self.adapter.failure=None
                self.service.check()
                self.assertEqual(self.service.view()['snapshot']['status'],'no_observed_blockers')
                self.adapter.failure=failure
                self.service.check()
                result=self.service.view()
                self.assertEqual(result['snapshot']['status'],'unknown')
                self.assertFalse(result['snapshot']['complete'])
                self.assertTrue(result['snapshot']['issues'])
                self.assertEqual(sync.check_path.read_bytes(),sync_bytes)
                self.assertIsNotNone(sync.view()['check'])
                self.assertEqual(self.protected_snapshot(),before)
        # The prior bounded observation remains on disk as history; no retry is implied.
        history=list((self.service.directory/'history').glob('*.json'))
        self.assertTrue(any(json.loads(path.read_text())['binding'].get('checked_at')==first['checked_at']
                            for path in history))

    def test_latest_readiness_updates_only_observed_pr_state_not_sync_authority(self):
        from delivery.github_sync import GitHubSync
        from delivery.project_delivery import ProjectDelivery
        import test_github_sync_independent as sync_fixtures
        forge=sync_fixtures.SyncForge(self.fixture.base,self.fixture.target,self.fixture.commit)
        forge.prs=copy.deepcopy(self.fixture.forge.prs)
        forge.prs[1]['base']['repo']['full_name']='upstream/inspector'
        sync=GitHubSync(self.work,forge)
        sync.check()
        sync_bytes=sync.check_path.read_bytes()
        sync_before=sync.view()
        before=self.protected_snapshot()
        self.adapter.raw['data']['repository']['pullRequest'].update(state='MERGED',merged=True)
        self.service.check()
        observed=self.service.view()['snapshot']
        calls=list(self.adapter.calls)
        with mock.patch('delivery.github_handoff.GitHubCLI._api',side_effect=AssertionError('Ledger render must not query GitHub')) as api, \
                mock.patch('delivery.github_sync.GitHubSyncCLI.fetch',side_effect=AssertionError('Ledger render must not fetch')) as fetch:
            for _ in range(2):
                record=ProjectDelivery(self.fixture.target).view()['items'][0]
                self.assertEqual(record['pull_request']['state'],'merged')
                self.assertEqual(record['pull_request']['checked_at'],observed['checked_at'])
            api.assert_not_called();fetch.assert_not_called()
        self.assertEqual(self.adapter.calls,calls)
        self.assertEqual(sync.check_path.read_bytes(),sync_bytes)
        self.assertEqual(sync.view(),sync_before)
        self.assertEqual(self.protected_snapshot(),before)

        # A newer remote head must not turn a different candidate into a merged
        # accepted version, even if the remote PR itself is marked MERGED.
        pr=self.adapter.raw['data']['repository']['pullRequest']
        pr['headRefOid']='b'*40
        pr['commits']['nodes'][0]['commit']['oid']='b'*40
        self.service.check()
        record=ProjectDelivery(self.fixture.target).view()['items'][0]
        self.assertNotEqual(record['pull_request']['state'],'merged')
        self.assertTrue(record['pull_request']['stale'])
        self.assertTrue(record['issues'])
        self.assertEqual(sync.check_path.read_bytes(),sync_bytes)
        self.assertEqual(sync.view(),sync_before)
        self.assertEqual(self.protected_snapshot(),before)

    def test_http_action_is_exact_authenticated_read_only_and_preview_compatible(self):
        from delivery.dashboard import DashboardServer
        from delivery.pr_readiness import PRReadiness
        from delivery.github_sync import GitHubSync
        import test_github_sync_independent as sync_fixtures
        forge=sync_fixtures.SyncForge(self.fixture.base,self.fixture.target,self.fixture.commit)
        forge.prs=copy.deepcopy(self.fixture.forge.prs)
        forge.prs[1]['base']['repo']['full_name']='upstream/inspector'
        sync=GitHubSync(self.work,forge);sync.check()
        sync_bytes=sync.check_path.read_bytes()
        before=self.protected_snapshot()
        server=DashboardServer({'Independent readiness HTTP':self.fixture.target},port=0)
        thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.01},daemon=True);thread.start()
        def close_server():
            server.shutdown();thread.join(timeout=3);server.server_close()
        self.addCleanup(close_server)
        path=f'/api/projects/project-1/runs/{self.work.run_id}/actions'
        def request(body=None,*,token=True,origin=True,path=path):
            headers={'X-Delivery-Token':server.token} if token else {}
            if body is not None:
                headers['Content-Type']='application/json'
                headers['Origin']=server.origin if origin else 'https://attacker.invalid'
            connection=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=4)
            try:
                connection.request('POST' if body is not None else 'GET',path,
                    body=json.dumps(body).encode() if body is not None else None,headers=headers)
                response=connection.getresponse();return response.status,json.loads(response.read())
            finally:connection.close()
        with mock.patch('delivery.dashboard.PRReadiness',lambda work:PRReadiness(work,self.adapter)), \
                mock.patch.object(server.dashboard,'_preview_busy',return_value=True):
            body={'action':'check-pr-readiness'}
            self.assertEqual(request(body,token=False)[0],401)
            self.assertEqual(request(body,origin=False)[0],403)
            self.assertEqual(request(dict(body,repository='unrelated/project'))[0],409)
            self.assertEqual(self.adapter.calls,[])
            status,response=request(body)
            self.assertEqual(status,202,response)
            owned=response['job']['id'];job=None;deadline=time.monotonic()+5
            while time.monotonic()<deadline:
                _,value=request(path='/api/job');job=value['job']
                if job and job['id']==owned and job['status']!='running':break
                time.sleep(.01)
            self.assertEqual(job['status'],'completed',job)
        self.assertEqual(self.adapter.calls,[('upstream/inspector',1)])
        self.assertEqual(sync.check_path.read_bytes(),sync_bytes)
        self.assertEqual(self.protected_snapshot(),before)



if __name__=='__main__':
    unittest.main()
