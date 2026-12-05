#!/usr/bin/env python3
"""Project ledger contracts over disposable Git and explicitly synthetic facts."""
from pathlib import Path
import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
GITHUB_FIXTURE_URLS=json.loads((ROOT/'tools/fixtures/github_handoff_urls.json').read_text())
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from delivery.accepted_handoff import AcceptedHandoff
from delivery.github_handoff import GitHubCLI
from delivery.github_sync import GitHubSync
from delivery.project_delivery import ProjectDelivery
from delivery.work import Coordinator, digest, now, source_fingerprint
import test_github_handoff as publication_fixtures
import test_github_sync as sync_fixtures
from test_work_coordinator import FixtureExecutor


class ProjectDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.fixture=publication_fixtures.GitHubHandoffTests();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.target,self.work=self.fixture.target,self.fixture.work
    def ledger(self,annotations=None):return ProjectDelivery(self.target).view(annotations)
    def publish(self):
        review=self.fixture.review();self.fixture.publish(review);return self.fixture.handoff._record(self.fixture.handoff.receipt_path),review
    def snapshot(self):
        return {str(path.relative_to(self.target)):hashlib.sha256(path.read_bytes()).hexdigest()
            for path in self.target.rglob('*') if path.is_file() and not path.is_symlink()}
    def synthetic_check(self,state='merged'):
        """Controlled saved observation, not an actual GitHub merge or API check."""
        receipt,review=self.publish();sync=GitHubSync(self.work)
        check=dict(pr=dict(number=receipt['number'],url=receipt['url'],state=state,merged_at=now() if state=='merged' else None),
            repository=review['upstream'],remote_branch=review['base'],checked_at=now(),local=sync._local(),
            remotes_hash=digest(self.fixture.handoff._remotes()))
        sync._save(sync.check_path,check)
        return sync,receipt
    def test_accepted_local_commit_has_no_invented_pr_or_merge(self):
        value=self.ledger();self.assertEqual(len(value['items']),1)
        row=value['items'][0];self.assertEqual(row['run_id'],'feature')
        self.assertEqual(row['commit']['sha'],self.fixture.git('rev-parse','HEAD'))
        self.assertIsNone(row['pull_request']);self.assertIsNone(row['update'])
        self.assertEqual([stage['id'] for stage in row['stages']],['accepted','commit','pull_request','merged','updated'])
        self.assertEqual(row['stages'][3]['status'],'not_recorded')
        self.assertEqual(row['next_action']['target'],'publish');self.assertEqual(row['issues'],[])
        self.assertTrue(value['local']['clean']);self.assertNotIn('selected_run',value)
    def test_receipt_alone_is_not_checked_not_live_draft_or_merged(self):
        receipt,_=self.publish();before=self.snapshot()
        with mock.patch.object(GitHubCLI,'_api',side_effect=AssertionError('No network during ledger rendering')):
            row=self.ledger()['items'][0]
        self.assertEqual(row['pull_request']['number'],receipt['number'])
        self.assertEqual(row['pull_request']['state'],'not_checked');self.assertTrue(row['pull_request']['stale'])
        self.assertIsNone(row['pull_request']['checked_at']);self.assertEqual(row['stages'][3]['status'],'not_recorded')
        self.assertEqual(self.snapshot(),before)
    def test_saved_matching_observation_is_timestamped_and_remote_change_makes_it_stale(self):
        self.synthetic_check('merged')
        row=self.ledger()['items'][0];self.assertEqual(row['pull_request']['state'],'merged')
        self.assertFalse(row['pull_request']['stale']);self.assertTrue(row['pull_request']['checked_at'])
        self.assertEqual(row['stages'][3]['status'],'complete');self.assertIsNone(row['update'])
        self.fixture.git('remote','set-url','origin',GITHUB_FIXTURE_URLS['other_repository'])
        changed=self.ledger()['items'][0]
        self.assertEqual(changed['pull_request']['state'],'merged');self.assertTrue(changed['pull_request']['stale'])
    def test_mismatched_cached_pr_cannot_mark_recorded_pr_merged(self):
        sync,_=self.synthetic_check('merged');check=sync._record(sync.check_path)
        check['pr']['number']=999;sync._save(sync.check_path,check)
        row=self.ledger()['items'][0]
        self.assertEqual(row['pull_request']['state'],'not_checked')
        self.assertEqual(row['stages'][3]['status'],'not_recorded');self.assertTrue(row['issues'])
    def test_multiple_records_keep_explicit_identity_and_newest_uncommitted_is_separate(self):
        receipt,_=self.publish()
        executor=FixtureExecutor(self.target)
        executor.on_role=lambda request: (self.target/'second.txt').write_text('Second feature') if request.role=='engineer' else None
        newer=Coordinator(self.target,'newer',executor);state=newer.create('Second accepted task',[[sys.executable,'-c','pass']])
        state=newer.approve(newer.scope_digest(state),'Tester');newer.accept(state['expected_fingerprint'],'Tester')
        calls=copy.deepcopy(executor.calls)
        annotation={'feature':{'title':'Old pull request','task_id':'task-old','canonical':True},'newer':{'title':'New accepted work','task_id':'task-new','canonical':True}}
        value=ProjectDelivery(self.target,coordinator_factory=lambda run_id:Coordinator(self.target,run_id)).view(annotation)
        self.assertEqual([item['run_id'] for item in value['items']],['newer','feature'])
        rows={item['run_id']:item for item in value['items']}
        self.assertIsNone(rows['newer']['commit']);self.assertIsNone(rows['newer']['pull_request'])
        self.assertEqual(rows['newer']['next_action']['target'],'local')
        self.assertEqual(rows['feature']['pull_request']['url'],receipt['url']);self.assertTrue(rows['feature']['canonical'])
        self.assertEqual(rows['feature']['title'],'Old pull request');self.assertEqual(rows['newer']['task_id'],'task-new')
        self.assertFalse(value['local']['clean']);self.assertEqual(executor.calls,calls)
    def test_malformed_receipt_or_state_is_reported_without_false_completion(self):
        self.fixture.local.receipt_path.write_text('{}')
        row=self.ledger()['items'][0];self.assertIsNone(row['commit']);self.assertTrue(row['issues'])
        self.assertEqual(row['stages'][1]['status'],'not_recorded')
        bad=self.work.root/'malformed';bad.mkdir();(bad/'state.json').write_text('{not JSON')
        value=self.ledger();self.assertEqual(len(value['items']),1)
        self.assertTrue(any('malformed' in issue for issue in value['issues']))
    def test_repeated_render_is_byte_stable_with_no_network_or_publishing(self):
        self.synthetic_check('draft');before=self.snapshot()
        with mock.patch.object(GitHubCLI,'_api',side_effect=AssertionError('No GitHub API')), \
                mock.patch.object(GitHubCLI,'push',side_effect=AssertionError('No publication')):
            first=self.ledger();second=self.ledger()
        self.assertEqual(first['items'],second['items']);self.assertEqual(self.snapshot(),before)
        self.assertEqual(first['items'][0]['pull_request']['state'],'draft')
    def test_real_disposable_fast_forward_is_local_receipt_not_global_up_to_date(self):
        fixture=sync_fixtures.GitHubSyncTests();fixture.setUp();self.addCleanup(fixture.doCleanups)
        incoming=fixture.incoming();review=fixture.review();fixture.update(review)
        value=ProjectDelivery(fixture.target).view();row=value['items'][0]
        self.assertEqual(row['update']['new_head'],incoming);self.assertTrue(row['update']['matches_local'])
        self.assertIsNone(row['pull_request']);self.assertEqual(row['stages'][3]['status'],'not_recorded')
        self.assertTrue(any('no newer' in text for text in value['limitations']))
        (fixture.target/'another.txt').write_text('Later local work')
        fixture.git('add','another.txt');fixture.git('commit','-qm','New local version')
        later=ProjectDelivery(fixture.target).view()['items'][0]
        self.assertFalse(later['update']['matches_local']);self.assertEqual(later['stages'][4]['status'],'historical')
    def test_empty_project_view_does_not_create_delivery_state(self):
        with tempfile.TemporaryDirectory() as name:
            target=Path(name);subprocess.run(['git','init','-q',str(target)],check=True)
            before={str(p.relative_to(target)) for p in target.rglob('*')}
            value=ProjectDelivery(target).view()
            self.assertEqual(value['items'],[]);self.assertFalse((target/'.git/delivery-work').exists())
            self.assertEqual({str(p.relative_to(target)) for p in target.rglob('*')},before)
    def test_linked_state_not_followed_and_pending_operation_keeps_inspection_action(self):
        self.publish();intent=self.fixture.handoff._record(self.fixture.handoff.intent_path)
        self.fixture.handoff._save(self.fixture.handoff.intent_path,dict(intent,status='uncertain'))
        outside=self.fixture.target.parent/'outside-state.json';outside.write_text('private sentinel')
        linked=self.work.root/'linked';linked.mkdir();(linked/'state.json').symlink_to(outside)
        value=self.ledger();row=value['items'][0]
        self.assertTrue(value['issues']);self.assertTrue(row['issues'])
        self.assertEqual(row['next_action']['target'],'publish');self.assertEqual(outside.read_text(),'private sentinel')


if __name__=='__main__':unittest.main()
