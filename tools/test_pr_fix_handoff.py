#!/usr/bin/env python3
"""Disposable accepted fixes and controlled existing-PR publication; no live writes."""
from pathlib import Path
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tools')]
from delivery.accepted_handoff import AcceptedHandoff
from delivery.github_handoff import GitHubHandoff
from delivery.pr_fix_handoff import PRFixCLI, PRFixHandoff
from delivery.pr_readiness import PRReadiness
from delivery.project_tasks import TaskStore
from delivery.work import Coordinator, WorkError, source_fingerprint
import test_github_handoff as handoff_fixtures
from test_work_coordinator import FixtureExecutor


class PRFixFixture:
    """Real accepted local commits with a scripted remote and immutable source receipt."""
    def __init__(self, case, *, fork=False):
        self.source = handoff_fixtures.GitHubHandoffTests(methodName='runTest')
        self.source.setUp(); case.addCleanup(self.source.doCleanups)
        self.target, self.adapter = self.source.target, self.source.adapter
        if fork:
            self.source.git('remote', 'add', 'fork', handoff_fixtures.GITHUB_FIXTURE_URLS['fork_ssh'])
        review = self.source.review(push_repository='tester/project' if fork else 'team/project')
        self.source.publish(review)
        self.binding = PRReadiness(self.source.work)._binding()
        self.source_receipt = self.source.handoff.receipt_path.read_bytes()
        self.old = self.source.git('rev-parse', 'HEAD')
        (self.target/'README.md').write_text('Accepted fix for the exact feedback\n')
        self.work = Coordinator(self.target, 'feedback-fix', FixtureExecutor(self.target))
        state = self.work.create('Synthetic PR feedback fix', [[sys.executable, '-c', 'pass']])
        state = self.work.approve(self.work.scope_digest(state), 'Tester')
        self.work.accept(state['expected_fingerprint'], 'Tester')
        local = AcceptedHandoff(self.work); saved = local.review('Accepted fix', 'Test', 'test@example.test')
        local.commit(saved['review_hash'], saved['candidate'], 'Tester')
        self.new = self.source.git('rev-parse', 'HEAD')
        self.origin = dict(source_run_id=self.source.work.run_id, feedback_hash='a'*64, binding=self.binding,
            head_sha=self.old, base_sha=self.adapter.base, at='2026-12-07T10:00:00Z', actor='Tester')
        self.patch = mock.patch.object(TaskStore, 'pr_feedback_origin', side_effect=lambda run_id:
            copy.deepcopy(self.origin) if run_id == self.work.run_id else None)
        self.patch.start(); case.addCleanup(self.patch.stop)
        self.fail_before = self.fail_after = self.race = False
        self.update_calls = []
        self.adapter.push_update = self.push_update
        self.handoff = PRFixHandoff(self.work, self.adapter)

    def push_update(self, local, commit, repository, branch, expected_head):
        self.update_calls.append((str(local), commit, repository, branch, expected_head))
        if self.fail_before:
            raise WorkError('Controlled lost result before push')
        if self.race:
            self.adapter.refs[repository, branch] = 'f'*40
        if self.adapter.refs.get((repository, branch)) != expected_head:
            raise WorkError('Controlled exact expected-old-head refusal')
        self.adapter.mutations.append(('update', repository, branch, expected_head, commit))
        self.adapter.refs[repository, branch] = commit
        self.adapter.prs[0]['head']['sha'] = commit
        if self.fail_after:
            raise WorkError('Controlled lost result after push')


class PRFixHandoffTests(unittest.TestCase):
    def setUp(self):
        self.fixture = PRFixFixture(self)
        self.handoff, self.adapter = self.fixture.handoff, self.fixture.adapter
        self.initial_mutations = list(self.adapter.mutations)

    def review(self):
        return self.handoff.review()['review']

    def publish(self, review):
        return self.handoff.publish(review['review_hash'], review['candidate'], 'Tester')

    def test_view_and_review_are_offline_and_read_only_until_explicit_review(self):
        with mock.patch.object(self.adapter, 'account', side_effect=AssertionError('view network')):
            view = self.handoff.view()
        self.assertTrue(view['is_fix']); self.assertTrue(view['can_review']); self.assertFalse(view['can_publish'])
        review = self.review()
        self.assertEqual(review['expected_head'], self.fixture.old)
        self.assertEqual(review['commit'], self.fixture.new)
        self.assertEqual(review['number'], 1)
        self.assertEqual(review['branch'], self.fixture.binding['head_ref'])
        self.assertEqual(len(review['commits']), 1); self.assertTrue(review['files'])
        self.assertEqual(self.adapter.mutations, self.initial_mutations)

    def test_exact_existing_branch_update_is_idempotent_and_preserves_history_and_source(self):
        review = self.review(); before = source_fingerprint(self.fixture.target)
        state = self.fixture.work.state_path.read_bytes(); index = (self.fixture.target/'.git/index').read_bytes()
        result = self.publish(review)
        self.assertEqual(result['status'], 'published'); self.assertEqual(result['receipt']['commit'], self.fixture.new)
        self.assertEqual(len(self.fixture.update_calls), 1)
        self.assertEqual(self.fixture.update_calls[0][-1], self.fixture.old)
        self.assertEqual(self.publish(review)['receipt'], result['receipt'])
        self.assertEqual(len(self.fixture.update_calls), 1)
        self.assertEqual(self.fixture.source.handoff.receipt_path.read_bytes(), self.fixture.source_receipt)
        self.assertEqual(source_fingerprint(self.fixture.target), before)
        self.assertEqual(self.fixture.work.state_path.read_bytes(), state)
        self.assertEqual((self.fixture.target/'.git/index').read_bytes(), index)
        self.assertEqual([item[0] for item in self.adapter.mutations[len(self.initial_mutations):]], ['update'])

    def test_generic_new_pr_creation_is_blocked_for_feedback_run(self):
        generic = GitHubHandoff(self.fixture.work, self.adapter)
        with self.assertRaisesRegex(WorkError, 'existing PR'):
            generic.review('team/project', 'team/project', 'main', 'factory/other', 'Another', '')
        with self.assertRaisesRegex(WorkError, 'existing PR'):
            generic.publish('0'*64, '0'*64, 'Tester')
        self.assertEqual(self.adapter.mutations, self.initial_mutations)

    def test_changed_local_source_staging_or_remote_cannot_publish(self):
        original_url = self.fixture.source.handoff._remotes()[0]['url']
        for change in ('source', 'index', 'remote'):
            with self.subTest(change=change):
                review = self.review()
                if change == 'source':
                    (self.fixture.target/'README.md').write_text('Unaccepted change\n')
                elif change == 'index':
                    self.fixture.source.git('update-index', '--assume-unchanged', 'README.md')
                else:
                    self.fixture.source.git('remote', 'remove', 'origin')
                with self.assertRaises(WorkError): self.publish(review)
                self.assertEqual(self.fixture.update_calls, [])
                if change == 'source': self.fixture.source.git('checkout', '--', 'README.md')
                elif change == 'index': self.fixture.source.git('update-index', '--no-assume-unchanged', 'README.md')
                else: self.fixture.source.git('remote', 'add', 'origin', original_url)

    def test_changed_remote_head_or_closed_pr_refuses_before_push(self):
        review = self.review(); key = (review['origin']['binding']['push_repository'], review['branch'])
        self.adapter.refs[key] = 'f'*40
        with self.assertRaises(WorkError): self.publish(review)
        self.adapter.refs[key] = self.fixture.old; self.adapter.prs[0]['state'] = 'closed'
        with self.assertRaises(WorkError): self.publish(review)
        self.assertEqual(self.fixture.update_calls, [])

    def test_concurrent_update_loses_lease_without_retry_or_rewrite(self):
        review = self.review(); self.fixture.race = True
        with self.assertRaisesRegex(WorkError, 'inspection'): self.publish(review)
        self.assertEqual(len(self.fixture.update_calls), 1)
        self.assertTrue(self.handoff.view()['can_reconcile'])
        with self.assertRaisesRegex(WorkError, 'different work'):
            self.handoff.reconcile(review['review_hash'], 'Tester')
        self.assertEqual(self.adapter.mutations, self.initial_mutations)

    def test_lost_push_response_reconciles_read_only_to_exact_success(self):
        review = self.review(); self.fixture.fail_after = True
        with self.assertRaises(WorkError): self.publish(review)
        with self.assertRaisesRegex(WorkError, 'Reconcile'): self.publish(review)
        result = self.handoff.reconcile(review['review_hash'], 'Tester')
        self.assertEqual(result['status'], 'published'); self.assertEqual(result['receipt']['commit'], self.fixture.new)
        self.assertEqual(len(self.fixture.update_calls), 1)

    def test_absent_update_needs_explicit_retry_after_read_only_reconciliation(self):
        review = self.review(); self.fixture.fail_before = True
        with self.assertRaises(WorkError): self.publish(review)
        result = self.handoff.reconcile(review['review_hash'], 'Tester')
        self.assertEqual(result['status'], 'reviewed'); self.assertIsNone(result['receipt'])
        self.assertEqual(self.adapter.mutations, self.initial_mutations)
        self.fixture.fail_before = False
        self.assertEqual(self.publish(review)['status'], 'published')

    def test_wrong_repository_identity_or_changed_account_never_pushes(self):
        review = self.review(); self.adapter.repos['team/project']['id'] = 999
        with self.assertRaises(WorkError): self.publish(review)
        self.adapter.repos['team/project']['id'] = 11
        with mock.patch.object(self.adapter, 'account', return_value=dict(id=44, login='other')):
            with self.assertRaisesRegex(WorkError, 'account'): self.publish(review)
        self.assertEqual(self.fixture.update_calls, [])

    def test_non_descendant_head_never_gets_a_publication_review(self):
        unrelated = self.fixture.source.git('commit-tree', self.fixture.old+'^{tree}', '-m', 'Unrelated')
        self.fixture.origin['head_sha'] = unrelated
        binding = self.fixture.binding
        self.adapter.refs[binding['push_repository'], binding['head_ref']] = unrelated
        self.adapter.prs[0]['head']['sha'] = unrelated
        with self.assertRaisesRegex(WorkError, 'fast-forward'): self.review()
        self.assertEqual(self.fixture.update_calls, [])

    def test_fix_history_is_normalized_for_readiness_without_source_receipt_rewrite(self):
        review = self.review(); self.publish(review)
        binding = PRReadiness(self.fixture.work)._binding()
        self.assertEqual(binding['number'], self.fixture.binding['number'])
        self.assertEqual(binding['commit'], self.fixture.new)
        self.assertEqual(binding['upstream_id'], self.fixture.binding['upstream_id'])
        (self.fixture.target/'README.md').write_text('Later source\n')
        self.fixture.source.git('add', 'README.md'); self.fixture.source.git('commit', '-qm', 'Later change')
        with mock.patch.object(self.adapter, 'account', side_effect=AssertionError('historical view network')):
            self.assertEqual(self.handoff.view()['status'], 'published')
            self.assertEqual(GitHubHandoff(self.fixture.work, self.adapter).view()['status'], 'published')
        self.assertEqual(self.fixture.source.handoff.receipt_path.read_bytes(), self.fixture.source_receipt)

    def test_fork_update_uses_original_fork_without_new_pr(self):
        self.fixture.patch.stop()
        fork = PRFixFixture(self, fork=True)
        review = fork.handoff.review()['review']
        fork.handoff.publish(review['review_hash'], review['candidate'], 'Tester')
        self.assertEqual(fork.update_calls[0][2], 'tester/project')
        self.assertEqual(len(fork.adapter.prs), 1)

    def test_isolated_transport_enforces_real_expected_head_lease(self):
        with tempfile.TemporaryDirectory() as temporary:
            remote = Path(temporary)/'remote.git'
            self.fixture.source.git('clone', '--bare', '--no-hardlinks', str(self.fixture.target), str(remote))
            branch = self.fixture.binding['head_ref']
            subprocess.run(['git', '--git-dir='+str(remote), 'update-ref', 'refs/heads/'+branch, self.fixture.old], check=True)
            original_run = subprocess.run
            captured = []
            def confined_run(argv, **kwargs):
                if 'push' in argv:
                    captured.append(list(argv))
                    argv = list(argv)
                    argv[-2] = str(remote)  # Test transport only: never contact GitHub.
                return original_run(argv, **kwargs)
            adapter = PRFixCLI(); adapter.executable = '/usr/bin/true'
            with mock.patch('delivery.pr_fix_handoff.subprocess.run', side_effect=confined_run):
                adapter.push_update(self.fixture.target, self.fixture.new, 'team/project', branch, self.fixture.old)
            head = subprocess.check_output(['git', '--git-dir='+str(remote), 'rev-parse', 'refs/heads/'+branch]).decode().strip()
            self.assertEqual(head, self.fixture.new)
            self.assertEqual(len(captured), 1)
            self.assertIn('--force-with-lease=refs/heads/'+branch+':'+self.fixture.old, captured[0])
            self.assertNotIn('--force', captured[0]); self.assertNotIn('--all', captured[0])
            # A second writer has advanced the real remote. The stale lease must
            # fail even though the proposed commit still has valid ancestry.
            other = self.fixture.source.git('commit-tree', self.fixture.new+'^{tree}', '-p', self.fixture.old, '-m', 'Concurrent fix')
            subprocess.run(['git', '--git-dir='+str(remote), 'fetch', str(self.fixture.target), other], check=True, capture_output=True)
            subprocess.run(['git', '--git-dir='+str(remote), 'update-ref', 'refs/heads/'+branch, other], check=True)
            with mock.patch('delivery.pr_fix_handoff.subprocess.run', side_effect=confined_run):
                with self.assertRaises(WorkError):
                    adapter.push_update(self.fixture.target, self.fixture.new, 'team/project', branch, self.fixture.old)
            self.assertEqual(subprocess.check_output(['git', '--git-dir='+str(remote), 'rev-parse', 'refs/heads/'+branch]).decode().strip(), other)

    def test_local_graft_cannot_forge_transport_fast_forward_proof(self):
        orphan = self.fixture.source.git('commit-tree', self.fixture.new+'^{tree}', '-m', 'Unrelated proposed commit')
        grafts = self.fixture.target/'.git/info/grafts'
        grafts.write_text(orphan+' '+self.fixture.old+'\n')
        self.addCleanup(grafts.unlink, missing_ok=True)
        original_run = subprocess.run
        writes = []
        def watch(argv, **kwargs):
            if 'push' in argv:
                writes.append(argv)
                raise AssertionError('No push may follow a forged local ancestry proof')
            return original_run(argv, **kwargs)
        adapter = PRFixCLI(); adapter.executable = '/usr/bin/true'
        with mock.patch('delivery.pr_fix_handoff.subprocess.run', side_effect=watch):
            with self.assertRaises(WorkError):
                adapter.push_update(self.fixture.target, orphan, 'team/project', self.fixture.binding['head_ref'], self.fixture.old)
        self.assertEqual(writes, [])


if __name__ == '__main__':
    unittest.main()
