"""Independent scope-revision QA: disposable repos and synthetic role reports only."""
from pathlib import Path
import json
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from delivery.work import Coordinator, WorkError, source_fingerprint, digest
import test_work_coordinator as coordinator_fixtures
import test_dashboard as dashboard_fixtures
import test_execution_readiness as readiness_fixtures


FEEDBACK = 'Keep the original checks.\nMake the proposed feature smaller and clarify its outcome.'


class IndependentRevisionTests(unittest.TestCase):
    def setUp(self):
        self.fixture = coordinator_fixtures.CoordinatorTests('test_wrong_scope_hash_cannot_authorize_engineer')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.work = self.fixture.work
        self.executor = self.fixture.executor

    def test_identical_output_still_requires_fresh_approval_and_preserves_history(self):
        initial = self.fixture.start()
        old_hash = self.work.scope_digest(initial)
        old_bytes = {name: (self.work.directory / name).read_bytes()
                     for name in ('scope.md', 'scope.json', 'brief.md', 'plan.md')}
        source = source_fingerprint(self.fixture.target)
        revised = self.work.revise_scope(old_hash, 'Independent reviewer', FEEDBACK)
        self.assertEqual(self.executor.calls, ['product_lead', 'product_lead'])
        self.assertEqual(revised['proposal'], initial['proposal'])
        self.assertEqual(revised['status'], 'awaiting_scope')
        self.assertIsNone(revised['approval'])
        self.assertNotEqual(self.work.scope_digest(revised), old_hash)
        self.assertEqual(revised['definition'], initial['definition'])
        self.assertEqual(revised['definition_digest'], initial['definition_digest'])
        self.assertEqual(source_fingerprint(self.fixture.target), source)
        self.assertFalse((self.fixture.target / 'feature.txt').exists())
        prompt = self.executor.prompts[-1][1]
        self.assertIn(json.dumps(FEEDBACK), prompt)
        self.assertIn(initial['proposal']['scope'], prompt)
        history = self.work.scope_revision_view()['history']
        self.assertEqual(history[-1]['actor'], 'Independent reviewer')
        self.assertEqual(history[-1]['feedback'], FEEDBACK)
        self.assertEqual(history[-1]['parent_scope_hash'], old_hash)
        archived = self.work.directory / 'scope-revisions'
        for name, content in old_bytes.items():
            self.assertTrue(any(p.read_bytes() == content for p in archived.rglob(name)), name)
        restarted = Coordinator(self.fixture.target, self.work.run_id, self.executor)
        self.assertEqual(restarted.scope_revision_view()['history'], history)
        before = self.work.state_path.read_bytes()
        with self.assertRaises(WorkError):
            restarted.approve(old_hash, 'Independent reviewer')
        self.assertEqual(self.work.state_path.read_bytes(), before)
        accepted = restarted.approve(restarted.scope_digest(restarted.load()), 'Independent reviewer')
        self.assertEqual(accepted['status'], 'awaiting_acceptance')
        self.assertEqual(self.executor.calls, ['product_lead', 'product_lead', 'engineer', 'qa'])

    def test_invalid_or_duplicate_requests_do_not_spend_or_mutate(self):
        initial = self.fixture.start()
        scope_hash = self.work.scope_digest(initial)
        for target_hash, actor, feedback in ((scope_hash, '', FEEDBACK),
                                             (scope_hash, 'Reviewer', '   '),
                                             ('0' * 64, 'Reviewer', FEEDBACK)):
            before = self.work.state_path.read_bytes()
            with self.assertRaises(WorkError):
                self.work.revise_scope(target_hash, actor, feedback)
            self.assertEqual(self.work.state_path.read_bytes(), before)
            self.assertEqual(self.executor.calls, ['product_lead'])
        self.work.revise_scope(scope_hash, 'Reviewer', FEEDBACK)
        before = self.work.state_path.read_bytes()
        with self.assertRaises(WorkError):
            self.work.revise_scope(scope_hash, 'Reviewer', FEEDBACK)
        self.assertEqual(self.work.state_path.read_bytes(), before)
        self.assertEqual(self.executor.calls, ['product_lead', 'product_lead'])

    def test_exhausted_capacity_preserves_current_review(self):
        state = self.fixture.start(max_invocations=1)
        before = self.work.state_path.read_bytes()
        scope = (self.work.directory / 'scope.md').read_bytes()
        with self.assertRaises(WorkError):
            self.work.revise_scope(self.work.scope_digest(state), 'Reviewer', FEEDBACK)
        self.assertEqual(self.work.state_path.read_bytes(), before)
        self.assertEqual((self.work.directory / 'scope.md').read_bytes(), scope)
        self.assertEqual(self.executor.calls, ['product_lead'])

    def test_source_and_review_artifact_drift_refuse_before_call(self):
        state = self.fixture.start()
        scope_hash = self.work.scope_digest(state)
        source = self.fixture.target / 'README.md'
        original = source.read_bytes()
        source.write_text('Source changed after proposal')
        with self.assertRaises(WorkError):
            self.work.revise_scope(scope_hash, 'Reviewer', FEEDBACK)
        source.write_bytes(original)
        (self.work.directory / 'scope.md').write_text('Tampered review')
        with self.assertRaises(WorkError):
            self.work.revise_scope(scope_hash, 'Reviewer', FEEDBACK)
        self.assertEqual(self.executor.calls, ['product_lead'])

    def test_interruption_and_reload_never_replay_reserved_call(self):
        state = self.fixture.start()
        self.executor.crash = 'product_lead'
        try:
            self.work.revise_scope(self.work.scope_digest(state), 'Reviewer', FEEDBACK)
        except (RuntimeError, WorkError):
            pass
        self.assertEqual(self.executor.calls, ['product_lead', 'product_lead'])
        restarted = Coordinator(self.fixture.target, self.work.run_id, self.executor)
        for _ in range(3):
            current = restarted.load()
            view = restarted.scope_revision_view()
        self.assertNotEqual(current['status'], 'awaiting_scope')
        self.assertFalse(view['can_revise'])
        self.assertTrue(view['history'])
        self.assertEqual(view['history'][-1]['feedback'], FEEDBACK)
        with self.assertRaises(WorkError):
            restarted.revise_scope(self.work.scope_digest(state), 'Reviewer', FEEDBACK)
        self.assertEqual(self.executor.calls, ['product_lead', 'product_lead'])

    def test_approved_candidate_cannot_be_revised(self):
        state = self.fixture.start()
        state = self.work.approve(self.work.scope_digest(state), 'Reviewer')
        before = self.work.state_path.read_bytes()
        with self.assertRaises(WorkError):
            self.work.revise_scope(self.work.scope_digest(state), 'Reviewer', FEEDBACK)
        self.assertEqual(self.work.state_path.read_bytes(), before)
        self.assertEqual(self.executor.calls, ['product_lead', 'engineer', 'qa'])

    def test_legacy_digest_and_saved_execution_route_survive_revision(self):
        legacy = self.fixture.start()
        self.assertEqual(self.work.scope_digest(legacy), digest({
            'target': legacy['target'], 'run_id': self.work.run_id,
            'definition_digest': legacy['definition_digest'], 'proposal': legacy['proposal'],
            'source': legacy.get('scope_source', legacy['expected_fingerprint'])}))
        executor = readiness_fixtures.HookedFixture(self.fixture.target)
        work = Coordinator(self.fixture.target, 'bound-route-fixture', executor)
        state = work.create('Use the saved route for revised scope.', self.fixture.checks)
        binding = state['definition']['execution_profile']
        revised = work.revise_scope(work.scope_digest(state), 'Reviewer', FEEDBACK)
        self.assertEqual(revised['definition']['execution_profile'], binding)
        self.assertEqual(executor.calls, ['product_lead', 'product_lead'])
        self.assertEqual(len(revised['attempts']), 2)
        self.assertEqual(work.effective_limits(revised)['max_invocations'], 7)


class IndependentRevisionHTTPTests(unittest.TestCase):
    def setUp(self):
        self.fixture = dashboard_fixtures.DashboardTests('test_exact_local_commit_handoff_is_model_free_and_preserves_acceptance')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.state = self.fixture.start()

    def test_http_security_strict_fields_and_stale_submission(self):
        f = self.fixture
        path = '/api/projects/project-1/runs/feature-1/actions'
        payload = dict(action='revise-scope', scope_hash=f.work.scope_digest(self.state),
                       actor='HTTP independent reviewer', feedback=FEEDBACK)
        self.assertEqual(f.request(path, payload, token=False)[0], 401)
        self.assertEqual(f.request(path, payload, origin=False)[0], 403)
        self.assertEqual(f.action(**dict(payload, max_invocations=20))[0], 409)
        self.assertEqual(f.executor.calls, ['product_lead'])
        self.assertIn('revise-scope', f.detail()['actions'])
        self.assertTrue(f.detail()['scope_revision']['can_revise'])
        self.assertEqual(f.action(**payload)[0], 202)
        self.assertEqual(f.wait_job()['status'], 'completed')
        self.assertEqual(f.executor.calls, ['product_lead', 'product_lead'])
        self.assertEqual(f.action(**payload)[0], 202)
        self.assertEqual(f.wait_job()['status'], 'failed')
        self.assertEqual(f.executor.calls, ['product_lead', 'product_lead'])
        self.assertEqual(f.work.load()['status'], 'awaiting_scope')


if __name__ == '__main__':
    unittest.main()
