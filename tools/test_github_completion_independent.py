#!/usr/bin/env python3
"""Independent adversarial checks: disposable Git repositories and fake providers only."""
from pathlib import Path
import copy
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from delivery.github_setup import GitHubSetup
from delivery.pr_merge import PRMerge
from delivery.work import WorkError
import test_github_setup as setup_fixtures
import test_pr_merge as merge_fixtures


class IndependentCompletionTests(unittest.TestCase):
    def setup_fixture(self):
        fixture = setup_fixtures.SetupTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        return fixture

    def merge_fixture(self, draft=False):
        fixture = merge_fixtures.PRMergeTests()
        fixture.build(draft=draft)
        self.addCleanup(fixture.doCleanups)
        return fixture

    def test_deleted_secret_path_in_history_is_refused(self):
        f = self.setup_fixture()
        secret = f.target / '.env'
        secret.write_text('FAKE_TEST_VALUE=not-a-secret\n')
        f.git('add', '.env'); f.git('commit', '-qm', 'Fixture historical path')
        f.git('rm', '.env'); f.git('commit', '-qm', 'Remove fixture path')
        with self.assertRaises(WorkError): f.setup._history(f.git('rev-parse', 'HEAD'))
        self.assertEqual(f.adapter.mutations, [])

    def test_historical_symlink_is_refused_even_when_deleted(self):
        f = self.setup_fixture()
        link = f.target / 'old-link'; link.symlink_to('README.md')
        f.git('add', 'old-link'); f.git('commit', '-qm', 'Fixture historical symlink')
        f.git('rm', 'old-link'); f.git('commit', '-qm', 'Remove fixture link')
        with self.assertRaises(WorkError): f.setup._history(f.git('rev-parse', 'HEAD'))
        self.assertEqual(f.adapter.mutations, [])

    def test_history_discloses_deleted_plaintext_version_and_attribution(self):
        f = self.setup_fixture()
        path = f.target / 'historical.txt'; path.write_text('A reviewed historical version\n')
        f.git('add', 'historical.txt'); f.git('commit', '-qm', 'Fixture historical text')
        old_blob = f.git('rev-parse', 'HEAD:historical.txt')
        f.git('rm', 'historical.txt'); f.git('commit', '-qm', 'Remove fixture text')
        history = f.setup._history(f.git('rev-parse', 'HEAD'))
        self.assertTrue(any(x['path'] == 'historical.txt' and x['object'] == old_blob for x in history['files']))
        self.assertTrue(all('email' in x and 'committer_email' in x for x in history['commits']))
        self.assertEqual(len(history['commits']), 4)
        self.assertEqual(f.adapter.mutations, [])

    def test_setup_visibility_review_and_effect_are_exact(self):
        for visibility in ('private', 'public'):
            with self.subTest(visibility=visibility):
                f = self.setup_fixture()
                r = f.review(visibility=visibility)
                self.assertEqual(r['visibility'], visibility)
                self.assertEqual(f.adapter.mutations, [])
                f.execute(r)
                self.assertEqual(f.adapter.repos['tester/new-project']['private'], visibility == 'private')
                f.unchanged()

    def test_connect_public_visibility_is_observed_before_consent(self):
        f = self.setup_fixture()
        f.adapter.repos['tester/project']['private'] = False
        r = f.review(mode='connect', repository='tester/project', visibility='private')
        self.assertEqual(r['visibility'], 'public')
        self.assertEqual(f.adapter.mutations, [])
        f.execute(r)
        self.assertEqual(f.adapter.mutations, [])

    def test_lost_create_then_missing_lookup_never_permits_replay(self):
        f = self.setup_fixture(); r = f.review(); f.adapter.fail_create = True
        with self.assertRaises(WorkError): f.execute(r)
        with mock.patch.object(f.adapter, 'lookup', return_value=None):
            with self.assertRaises(WorkError): f.setup.reconcile('Independent QA')
        self.assertEqual(f.setup.view()['status'], 'needs_inspection')
        with self.assertRaises(WorkError): f.execute(r)
        with self.assertRaises(WorkError): f.review()
        self.assertEqual(f.adapter.mutations, [('create', 'tester/new-project')])
        self.assertEqual(f.git('remote'), '')

    def test_lost_creation_foreign_marker_cannot_be_attributed(self):
        f = self.setup_fixture(); r = f.review(); f.adapter.fail_create = True
        with self.assertRaises(WorkError): f.execute(r)
        f.adapter.repos['tester/new-project']['description'] = 'unrelated repository'
        with self.assertRaises(WorkError): f.setup.reconcile('Independent QA')
        self.assertEqual(f.adapter.mutations, [('create', 'tester/new-project')])
        self.assertEqual(f.git('remote'), '')

    def test_lost_push_reconciles_without_second_push(self):
        f = self.setup_fixture(); r = f.review(); f.adapter.fail_push = True
        with self.assertRaises(WorkError): f.execute(r)
        restored = GitHubSetup(f.work, f.adapter)
        self.assertFalse(restored.view()['can_execute'])
        restored.reconcile('Independent QA')
        restored.execute(r['review_hash'], 'Independent QA')
        self.assertEqual([x[0] for x in f.adapter.mutations], ['create', 'push'])
        self.assertEqual(restored.view()['status'], 'complete')
        f.unchanged()

    def test_tags_or_notes_prevent_empty_repository_seed_review(self):
        for ref in ('refs/tags/release', 'refs/notes/commits'):
            with self.subTest(ref=ref):
                f = self.setup_fixture(); f.adapter.refs.pop(('tester/project', 'main'))
                with mock.patch.object(f.adapter, 'references', return_value=[ref]):
                    with self.assertRaises(WorkError): f.review(mode='connect', repository='tester/project')
                self.assertEqual(f.adapter.mutations, [])

    def test_new_nonbranch_ref_after_review_blocks_seed(self):
        f = self.setup_fixture(); f.adapter.refs.pop(('tester/project', 'main'))
        r = f.review(mode='connect', repository='tester/project')
        with mock.patch.object(f.adapter, 'references', return_value=['refs/tags/race']):
            with self.assertRaises(WorkError): f.execute(r)
        self.assertEqual(f.adapter.mutations, [])
        self.assertEqual(f.git('remote'), '')

    def test_connect_identity_visibility_and_default_branch_drift(self):
        for field, value in (('id', 12345), ('private', True), ('default_branch', 'other')):
            with self.subTest(field=field):
                f = self.setup_fixture(); r = f.review(mode='connect', repository='tester/project')
                f.adapter.repos['tester/project'][field] = value
                with self.assertRaises(WorkError): f.execute(r)
                self.assertEqual(f.adapter.mutations, [])
                self.assertEqual(f.git('remote'), '')

    def test_existing_config_lock_survives_attachment_refusal(self):
        f = self.setup_fixture(); r = f.review(mode='connect', repository='tester/project')
        lock = f.target / '.git/config.lock'; lock.write_bytes(b'other operation\n')
        with self.assertRaises((WorkError, OSError)): f.execute(r)
        self.assertEqual(lock.read_bytes(), b'other operation\n')
        self.assertEqual(f.git('remote'), '')
        self.assertEqual(f.adapter.mutations, [])

    def test_offline_views_never_observe_provider(self):
        f = self.setup_fixture(); m = self.merge_fixture()
        with mock.patch.object(f.adapter, 'lookup', side_effect=AssertionError('network')):
            self.assertTrue(GitHubSetup(f.work, f.adapter).view()['can_review'])
        with mock.patch.object(m.adapter, 'observe', side_effect=AssertionError('network')):
            self.assertTrue(PRMerge(m.work, m.adapter).view()['can_review'])
        self.assertEqual(m.adapter.calls, [])

    def test_merge_remote_accepted_head_preserves_dirty_local_source(self):
        f = self.merge_fixture()
        local = f.work.target / 'local-uncommitted.txt'
        local.write_text('Uncommitted work must stay local\n')
        before = merge_fixtures.source_fingerprint(f.work.target)
        state = f.work.state_path.read_bytes()
        r = f.review()
        f.service.execute(r['review_hash'], 'Independent QA')
        self.assertEqual(f.adapter.effects, ['merge'])
        self.assertEqual(merge_fixtures.source_fingerprint(f.work.target), before)
        self.assertEqual(f.work.state_path.read_bytes(), state)
        self.assertEqual(local.read_text(), 'Uncommitted work must stay local\n')

    def test_changed_publication_binding_refuses_remote_mutation(self):
        f = self.merge_fixture(); r = f.review()
        changed = copy.deepcopy(f.service.binding()); changed['unexpected_drift'] = True
        with mock.patch.object(f.service, 'binding', return_value=changed):
            with self.assertRaises(WorkError): f.service.execute(r['review_hash'], 'Independent QA')
        self.assertEqual(f.adapter.effects, [])
        f.unchanged()

    def test_merge_needs_distinct_ready_then_merge_reviews(self):
        f = self.merge_fixture(draft=True)
        with self.assertRaises(WorkError): f.review()
        ready = f.review(operation='ready')
        f.service.execute(ready['review_hash'], 'Independent QA')
        self.assertEqual(f.adapter.effects, ['ready'])
        merge = f.review()
        self.assertNotEqual(ready['review_hash'], merge['review_hash'])
        self.assertEqual(f.adapter.effects, ['ready'])
        f.service.execute(merge['review_hash'], 'Independent QA')
        self.assertEqual(f.adapter.effects, ['ready', 'merge'])
        f.unchanged()

    def test_merge_rejects_empty_or_injected_email(self):
        for email in ('', 'bad', 'a@example.test\nBcc: other@example.test'):
            with self.subTest(email=email):
                f = self.merge_fixture()
                with self.assertRaises(WorkError): f.review(email=email)
                self.assertEqual(f.adapter.effects, [])

    def test_merge_review_drift_refuses_before_mutation(self):
        mutations = (
            lambda p: p['data']['viewer'].update(login='other-account'),
            lambda p: p['data']['repository'].update(isPrivate=True),
            lambda p: p['data']['repository']['pullRequest'].update(headRefOid='c'*40),
            lambda p: p['data']['repository']['pullRequest'].update(baseRefOid='d'*40),
        )
        for mutate in mutations:
            f = self.merge_fixture(); review = f.review(); mutate(f.adapter.payload)
            with self.assertRaises(WorkError): f.service.execute(review['review_hash'], 'Independent QA')
            self.assertEqual(f.adapter.effects, [])
            f.unchanged()

    def test_merge_lost_reply_reload_and_duplicate_do_not_replay(self):
        f = self.merge_fixture(); r = f.review(); f.adapter.lost_reply = True
        with self.assertRaises(WorkError): f.service.execute(r['review_hash'], 'Independent QA')
        restored = PRMerge(f.work, f.adapter)
        self.assertTrue(restored.view()['can_reconcile'])
        with self.assertRaises(WorkError): restored.execute(r['review_hash'], 'Independent QA')
        restored.reconcile('Independent QA')
        restored.execute(r['review_hash'], 'Independent QA')
        self.assertEqual(f.adapter.effects, ['merge'])
        self.assertEqual(restored.view()['receipt']['outcome']['state'], 'merged')
        f.unchanged()

    def test_merge_uncertain_wrong_author_is_not_a_success(self):
        f = self.merge_fixture(); r = f.review(); f.adapter.lost_reply = True
        with self.assertRaises(WorkError): f.service.execute(r['review_hash'], 'Independent QA')
        f.adapter.pr()['mergeCommit']['author']['email'] = 'someone-else@example.test'
        with self.assertRaises(WorkError): f.service.reconcile('Independent QA')
        self.assertIsNone(f.service.view()['receipt'])
        self.assertTrue(f.service.view()['can_reconcile'])
        self.assertEqual(f.adapter.effects, ['merge'])

    def test_pending_checks_and_unknown_review_never_pass(self):
        for kind in ('checks', 'reviews'):
            f = self.merge_fixture(); pr = f.adapter.pr()
            if kind == 'checks':
                pr['commits']['nodes'][0]['commit']['statusCheckRollup'] = {'state': 'PENDING', 'contexts': {'nodes': [], 'pageInfo': {'hasNextPage': False}}}
            else:
                pr['reviewDecision'] = 'REVIEW_REQUIRED'
            with self.assertRaises(WorkError): f.review()
            self.assertEqual(f.adapter.effects, [])


if __name__ == '__main__':
    unittest.main()
