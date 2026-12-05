"""Independent project-delivery QA; disposable Git and controlled forge only."""
from pathlib import Path
import copy
import http.client
import json
import sys
import threading
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from delivery.github_handoff import GitHubHandoff
from delivery.github_sync import GitHubSync
from delivery.accepted_handoff import AcceptedHandoff
from delivery.work import Coordinator, WorkError
import test_github_sync_independent as fixtures
from test_work_coordinator import FixtureExecutor, ENGINEER


class NumberedSyncForge(fixtures.SyncForge):
    """Use a distinct controlled PR identity while retaining real local fetches."""
    number = 2

    def create_pull(self, upstream, payload):
        super().create_pull(upstream, payload)
        record = self.prs.pop(1)
        record.update(number=self.number, html_url=f'https://github.com/{upstream}/pull/{self.number}')
        record['base']['repo']['full_name'] = upstream
        self.prs[self.number] = record
        return {'number': self.number}


class MultiDeliveryFixture:
    """A merged old PR, newer draft PR, unchecked PR, then uncommitted acceptance."""
    def __init__(self):
        self.fixture = fixtures.GitHubSyncIndependentTests()
        self.fixture.setUp()
        self.target = self.fixture.target
        self.fixture.record_merged_pr()
        review = self.fixture.review()
        self.fixture.sync.update(review['review_hash'], 'Independent controlled update')
        self.works = {'merged': self.fixture.work}
        self.executors = [self.fixture.fixture.executor]
        self.forges = [self.fixture.fixture.forge, self.fixture.forge]
        for number, name, checked in ((2, 'newer-draft', True), (3, 'unchecked-publication', False)):
            work = self.accept(name)
            local = AcceptedHandoff(work)
            review = local.review('Independent '+name, 'QA', 'qa@example.test')
            local.commit(review['review_hash'], review['candidate'], 'Independent fixture commit')
            forge = NumberedSyncForge(self.fixture.incoming, self.fixture.remote, self.fixture.incoming)
            forge.number = number
            service = GitHubHandoff(work, forge)
            review = service.review('upstream/inspector', 'daniel/inspector', 'main',
                'factory/'+name, 'Synthetic '+name, 'Controlled fixture only')['review']
            service.publish(review['review_hash'], review['candidate'], 'Independent fixture publication')
            if checked:
                GitHubSync(work, forge).check()
            self.forges.append(forge)
            self.works[name] = work
        self.works['newest-uncommitted'] = self.accept('newest-uncommitted')

    def accept(self, name):
        executor = FixtureExecutor(self.target)
        path = name+'.txt'
        executor.on_role = lambda request: (self.target/path).write_text('Synthetic '+name) if request.role == 'engineer' else None
        executor.overrides['engineer'] = dict(ENGINEER, changed_files=['feature.txt', path])
        work = Coordinator(self.target, name, executor)
        state = work.create('Task: Synthetic '+name, [[sys.executable, '-c', 'pass']])
        state = work.approve(work.scope_digest(state), 'Independent fixture scope')
        work.accept(state['expected_fingerprint'], 'Independent fixture acceptance')
        self.executors.append(executor)
        return work

    def close(self):
        self.fixture.doCleanups()

    def snapshot(self):
        value = self.fixture.snapshot()
        value['states'] = {name: work.state_path.read_bytes() for name, work in self.works.items()}
        value['calls'] = [list(executor.calls) for executor in self.executors]
        value['network'] = [(copy.deepcopy(forge.reads), copy.deepcopy(forge.effects),
                             copy.deepcopy(getattr(forge, 'fetches', []))) for forge in self.forges]
        return value


class HistoricalDeliveryIndependentTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.GitHubSyncIndependentTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.work = self.fixture.work
        self.publication = GitHubHandoff(self.work, self.fixture.fixture.forge)

    def test_published_receipt_survives_explicit_update_as_network_free_history(self):
        f = self.fixture
        f.record_merged_pr()
        receipt_bytes = self.publication.receipt_path.read_bytes()
        receipt = self.publication.view()['receipt']
        review = f.review()
        f.sync.update(review['review_hash'], 'Independent explicitly reviewed update')
        self.assertNotEqual(f.git('rev-parse', 'HEAD'), receipt['commit'])
        before = f.snapshot()
        calls = list(f.fixture.executor.calls)
        reads = list(f.fixture.forge.reads)
        effects = list(f.fixture.forge.effects)
        for _ in range(3):
            value = self.publication.view()
            self.assertEqual(value['status'], 'published', value)
            self.assertTrue(value['historical'])
            self.assertIn('history', value['notice'])
            self.assertNotIn('Source or HEAD changed', value.get('reason') or '')
            self.assertEqual(value['receipt'], receipt)
            self.assertFalse(value['can_publish'])
            self.assertFalse(value['can_review'])
        self.assertEqual(self.publication.receipt_path.read_bytes(), receipt_bytes)
        self.assertEqual(f.snapshot(), before)
        self.assertEqual(f.fixture.executor.calls, calls)
        self.assertEqual(f.fixture.forge.reads, reads)
        self.assertEqual(f.fixture.forge.effects, effects)
        with self.assertRaises(WorkError):
            self.publication.review('upstream/inspector', 'daniel/inspector', 'main',
                'factory/stale-new-publication', 'Old candidate must not republish', 'Not authorized by history')
        self.assertEqual(f.fixture.forge.effects, effects)

    def test_unpublished_old_candidate_stays_ineligible_after_explicit_update(self):
        f = self.fixture
        review = self.publication.review('upstream/inspector', 'daniel/inspector', 'main',
            'factory/unpublished-old-candidate', 'Original accepted candidate', 'Controlled fixture only')['review']
        sync_review = f.review()
        f.sync.update(sync_review['review_hash'], 'Independent explicitly reviewed update')
        before = f.snapshot()
        effects = list(f.fixture.forge.effects)
        value = self.publication.view()
        self.assertFalse(value['can_publish'])
        self.assertFalse(value['can_review'])
        self.assertIsNone(value['receipt'])
        with self.assertRaises(WorkError):
            self.publication.publish(review['review_hash'], review['candidate'], 'Independent stale publication probe')
        self.assertEqual(f.snapshot(), before)
        self.assertEqual(f.fixture.forge.effects, effects)


class ProjectDeliveryAggregationIndependentTests(unittest.TestCase):
    def test_delivery_http_is_protected_read_only_and_returns_every_record(self):
        from delivery.dashboard import DashboardServer
        fixture = MultiDeliveryFixture()
        self.addCleanup(fixture.close)
        server = DashboardServer({'Independent delivery HTTP': fixture.target}, port=0)
        thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .01}, daemon=True)
        thread.start()

        def close_server():
            server.shutdown()
            thread.join(timeout=3)
            server.server_close()
        self.addCleanup(close_server)

        def request(*, token=True, host=None, origin=None):
            headers = {'X-Delivery-Token': server.token} if token else {}
            if host:
                headers['Host'] = host
            if origin:
                headers['Origin'] = origin
            connection = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=5)
            try:
                connection.request('GET', '/api/projects/project-1/delivery', headers=headers)
                response = connection.getresponse()
                return response.status, json.loads(response.read()), dict(response.getheaders())
            finally:
                connection.close()

        before = fixture.snapshot()
        with mock.patch('delivery.github_handoff.GitHubCLI._api', side_effect=AssertionError('GET must not query GitHub')) as api, \
                mock.patch('delivery.github_handoff.GitHubCLI.push', side_effect=AssertionError('GET must not push')) as push, \
                mock.patch('delivery.github_sync.GitHubSyncCLI.fetch', side_effect=AssertionError('GET must not fetch')) as fetch:
            self.assertEqual(request(token=False)[0], 401)
            self.assertEqual(request(host='attacker.invalid')[0], 403)
            self.assertEqual(request(origin='https://attacker.invalid')[0], 403)
            for _ in range(2):
                status, payload, headers = request()
                self.assertEqual(status, 200, payload)
                self.assertEqual(headers['Cache-Control'], 'no-store')
                self.assertEqual({item['run_id'] for item in payload['delivery']['items']},
                                 {work.run_id for work in fixture.works.values()})
            api.assert_not_called()
            push.assert_not_called()
            fetch.assert_not_called()
        self.assertEqual(fixture.snapshot(), before)

    def test_multiple_publications_remain_distinct_with_stale_and_unknown_observations(self):
        from delivery.project_delivery import ProjectDelivery
        fixture = MultiDeliveryFixture()
        self.addCleanup(fixture.close)
        before = fixture.snapshot()
        annotations = {work.run_id: {'title': 'Operator title '+name, 'task_id': 'task-'+name,
                                    'canonical': name != 'merged'}
                       for name, work in fixture.works.items()}
        with mock.patch('delivery.github_handoff.GitHubCLI._api', side_effect=AssertionError('Rendering must not query GitHub')) as api, \
                mock.patch('delivery.github_handoff.GitHubCLI.push', side_effect=AssertionError('Rendering must not push')) as push, \
                mock.patch('delivery.github_sync.GitHubSyncCLI.fetch', side_effect=AssertionError('Rendering must not fetch')) as fetch:
            for _ in range(2):
                value = ProjectDelivery(fixture.target).view(annotations)
                records = {item['run_id']: item for item in value['items']}
                self.assertEqual(set(records), {work.run_id for work in fixture.works.values()})
                merged = records[fixture.works['merged'].run_id]
                self.assertEqual(merged['pull_request']['number'], 1)
                self.assertEqual(merged['pull_request']['state'], 'merged')
                self.assertTrue(merged['pull_request']['checked_at'])
                self.assertTrue(merged['pull_request']['stale'])
                self.assertEqual(merged['update']['new_head'], fixture.fixture.incoming)
                self.assertFalse(merged['update']['matches_local'])
                draft = records['newer-draft']
                self.assertEqual(draft['pull_request']['number'], 2)
                self.assertEqual(draft['pull_request']['state'], 'draft')
                self.assertTrue(draft['pull_request']['stale'])
                unchecked = records['unchecked-publication']['pull_request']
                self.assertEqual(unchecked['number'], 3)
                self.assertEqual(unchecked['state'], 'not_checked')
                self.assertIsNone(unchecked['checked_at'])
                newest = records['newest-uncommitted']
                self.assertIsNone(newest['commit'])
                self.assertIsNone(newest['pull_request'])
                self.assertEqual(newest['next_action']['target'], 'local')
                self.assertFalse(value['local']['clean'])
                for name, work in fixture.works.items():
                    item = records[work.run_id]
                    self.assertEqual(item['title'], 'Operator title '+name)
                    self.assertEqual(item['task_id'], 'task-'+name)
                    self.assertEqual(item['canonical'], name != 'merged')
                    self.assertTrue(item['stages'])
            api.assert_not_called()
            push.assert_not_called()
            fetch.assert_not_called()
        self.assertEqual(fixture.snapshot(), before)


if __name__ == '__main__':
    unittest.main()
