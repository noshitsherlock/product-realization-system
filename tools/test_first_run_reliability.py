#!/usr/bin/env python3
"""Independent reliability contracts; all runtime/model replies are controlled fixtures.

These tests dispatch no live model and do not claim the colleague's private run
or unavailable sandbox patch was replayed.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]

from delivery.browser_verification import BrowserVerification, PLAN_SCHEMA, validate_plan
from delivery.execution.port import ExecutionNotStarted
from delivery.execution.settings import ExecutionSettings
from delivery.work import Coordinator, WorkError, digest
from test_work_coordinator import FixtureExecutor, CRITERION, QA


def step(action='assert_contains', **values):
    return {'action': action, 'target': None, 'value': 'Observed fixture', 'path': None, 'count': None} | values


def plan_v1():
    return {'schema_version': 1, 'summary': 'Legacy reviewed browser fixture.',
            'cases': [{'id': 'case-1', 'title': 'Observe fixture', 'steps': [step()]}]}


def plan_v2():
    return dict(plan_v1(), schema_version=2,
                coverage=[{'criterion': CRITERION, 'case_ids': ['case-1'], 'not_covered_reason': ''}])


def plan_v3():
    return dict(plan_v2(), schema_version=3)


class ControlledExecutor(FixtureExecutor):
    def __init__(self, target):
        super().__init__(target)
        self.failure = None
        self.entries = []

    def execute(self, request):
        self.entries.append(request)
        mode = self.failure
        self.failure = None
        if mode == 'positive':
            raise ExecutionNotStarted('Fixture runtime failed before role dispatch.', code='fixture_not_started')
        if mode == 'marker-conflict':
            request.output_dir.mkdir(parents=True)
            (request.output_dir / 'process.json').write_text('{}')
            raise ExecutionNotStarted('Fixture contradictory nondispatch signal.')
        if mode == 'source-conflict':
            (self.target / 'unexpected-source.txt').write_text('Changed before contradictory signal\n')
            raise ExecutionNotStarted('Fixture contradictory nondispatch signal.')
        if mode == 'ambiguous':
            raise RuntimeError('Fixture exception with unknown dispatch status.')
        return super().execute(request)


class ManagedFixture(ControlledExecutor):
    """Exercise the public readiness port without launching a provider executable."""
    def __init__(self, target, provider='claude-login'):
        super().__init__(target)
        self.settings = ExecutionSettings(provider=provider)
        self.ready = True
        self.execution_explicit = True
        self.probes = []

    def execution_binding(self):
        return self.settings.binding_view()

    def preflight(self, *, checks_only=False):
        self.probes.append(checks_only)
        return {'ready': self.ready, 'code': 'fixture_ready' if self.ready else 'fixture_bun_blocked',
                'message': 'Fixture confined runtime is ready.' if self.ready else 'Fixture Bun crash under confinement.',
                'remediation': '' if self.ready else 'Inspect the selected runtime with doctor.'}


class FirstRunReliabilityTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.target = Path(self.temporary.name).resolve() / 'product'
        self.target.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.target)], check=True)
        (self.target / 'README.md').write_text('Independent reliability fixture\n')
        self.executor = ControlledExecutor(self.target)
        self.work = Coordinator(self.target, 'reliability-fixture', self.executor)
        self.checks = [[sys.executable, '-c', "from pathlib import Path; assert Path('feature.txt').read_text() == 'implemented'"]]

    def create(self, **limits):
        return self.work.create('Implement the bounded fixture.', self.checks, **limits)

    def approve(self, state):
        return self.work.approve(self.work.scope_digest(state), 'synthetic scope actor')

    def browser_gate(self):
        (self.target / 'app.py').write_text('print("fixture only, never launched here")\n')
        self.executor.overrides['qa'] = dict(QA, verdict='blocked',
            acceptance=[{'criterion': CRITERION, 'verdict': 'blocked', 'evidence': 'Browser observation missing.'}],
            blockers=['Browser observation missing.'])
        state = self.approve(self.create())
        self.assertEqual(state['phase'], 'qa')
        self.assertEqual(state['status'], 'blocked')
        browser = BrowserVerification(self.work)
        eligible = mock.patch.object(browser, 'eligible', return_value=True)
        eligible.start()
        self.addCleanup(eligible.stop)
        return browser

    def test_preflight_failure_is_before_reservation_and_public_profile_is_pinned(self):
        executor = ManagedFixture(self.target)
        executor.ready = False
        self.work.executor = executor
        state = self.create()
        self.assertEqual(state['status'], 'blocked')
        self.assertEqual(state['blocked_kind'], 'execution_readiness')
        self.assertEqual(state['attempts'], [])
        self.assertEqual(executor.entries, [])
        self.assertEqual(executor.probes, [False])
        self.assertEqual(state['definition']['execution_profile'], executor.execution_binding())
        self.assertFalse(state['execution_readiness']['model_verified'])
        definition = copy.deepcopy(state['definition'])
        executor.ready = True
        state = self.work.resume()
        self.assertEqual(state['status'], 'awaiting_scope')
        self.assertEqual(state['definition'], definition)
        self.assertEqual(executor.calls, ['product_lead'])
        self.assertEqual(len(state['attempts']), 1)

    def test_profile_conflict_refuses_before_new_dispatch_and_checks_probe_is_present(self):
        original = ManagedFixture(self.target)
        self.work.executor = original
        state = self.create()
        conflicting = ManagedFixture(self.target, provider='codex-login')
        self.work.executor = conflicting
        blocked = self.approve(state)
        self.assertEqual(blocked['blocked_kind'], 'execution_readiness')
        self.assertEqual(blocked['execution_readiness']['code'], 'execution_profile_mismatch')
        self.assertEqual(len(blocked['attempts']), 1)
        self.assertEqual(conflicting.entries, [])
        self.work.executor = original
        finished = self.work.resume()
        self.assertEqual(finished['status'], 'awaiting_acceptance')
        self.assertIn(True, original.probes)
        self.assertEqual(original.check_modes, ['none'])
        self.assertEqual(original.calls, ['product_lead', 'engineer', 'qa'])
        self.assertEqual(finished['definition']['execution_profile']['provider'], 'claude-login')

    def test_legacy_definition_is_unchanged_and_requires_explicit_managed_route(self):
        state = self.create()
        before = copy.deepcopy(state['definition'])
        self.assertNotIn('execution_profile', before)
        selected = ManagedFixture(self.target, provider='codex-login')
        selected.execution_explicit = False
        self.work.executor = selected
        state = self.approve(state)
        self.assertEqual(state['execution_readiness']['code'], 'execution_profile_unbound')
        self.assertEqual(selected.entries, [])
        self.assertEqual(state['definition'], before)
        selected.execution_explicit = True
        state = self.work.resume()
        self.assertEqual(state['status'], 'awaiting_acceptance')
        self.assertEqual(state['definition'], before)
        self.assertTrue(state['execution_readiness']['legacy_unbound'])

    def test_positive_not_started_is_audited_uncharged_and_attempt_paths_remain_unique(self):
        self.executor.failure = 'positive'
        state = self.create(max_invocations=3)
        self.assertEqual(state['attempts'], [])
        self.assertEqual(len(state['not_started_attempts']), 1)
        audit = state['not_started_attempts'][0]
        self.assertEqual(audit['status'], 'not_started')
        self.assertIs(audit['charged'], False)
        self.assertEqual(audit['number'], 1)
        state = self.work.resume()
        self.assertEqual(state['status'], 'awaiting_scope')
        state = self.approve(state)
        self.assertEqual(state['status'], 'awaiting_acceptance')
        self.assertEqual([item['number'] for item in state['attempts']], [2, 3, 4])
        self.assertEqual(len(state['attempts']), state['definition']['max_invocations'])
        paths = [item['directory'] for item in state['attempts'] + state['not_started_attempts']]
        self.assertEqual(len(paths), len(set(paths)))
        self.assertIn('Role calls consumed: 3', (self.work.directory / 'handoff.md').read_text())

    def test_ambiguous_dispatch_stays_charged_without_any_process_directory(self):
        self.executor.failure = 'ambiguous'
        with self.assertRaises(RuntimeError):
            self.create()
        state = self.work.load()
        self.assertEqual(len(state['attempts']), 1)
        self.assertEqual(state['attempts'][0]['status'], 'dispatch_uncertain')
        self.assertEqual(state.get('not_started_attempts', []), [])
        self.assertFalse((self.work.directory / state['attempts'][0]['directory']).exists())
        self.work.resume('An operator reason is not proof of nondispatch.')
        self.assertEqual(len(self.executor.entries), 1)
        self.assertEqual(len(self.work.load()['attempts']), 1)

    def test_conflicting_process_or_source_evidence_prevents_a_nondispatch_refund(self):
        for index, mode in enumerate(('marker-conflict', 'source-conflict')):
            with self.subTest(mode=mode):
                executor = ControlledExecutor(self.target)
                executor.failure = mode
                work = Coordinator(self.target, 'conflict-' + str(index), executor)
                state = work.create('Contradictory fixture signal.', self.checks)
                self.assertEqual(len(state['attempts']), 1)
                self.assertEqual(state['attempts'][0]['status'], 'dispatch_uncertain')
                self.assertEqual(state.get('not_started_attempts', []), [])

    def test_prompt_validation_happens_before_an_engineering_reservation(self):
        state = self.create()
        with mock.patch.object(self.work, '_prompt', side_effect=WorkError('Fixture prompt evidence is unavailable.')):
            try:
                self.approve(state)
            except WorkError:
                pass
        saved = self.work.load()
        self.assertEqual(len(saved['attempts']), 1)
        self.assertIsNone(saved['inflight'])
        self.assertEqual(self.executor.calls, ['product_lead'])

    def test_new_generation_is_structurally_bounded_but_legacy_plan_identity_is_unchanged(self):
        cases = PLAN_SCHEMA['properties']['cases']
        self.assertEqual(cases['maxItems'], 12)
        self.assertEqual(cases['items']['properties']['steps']['maxItems'], 12)
        bounded = plan_v3()
        bounded['cases'] = [dict(id=f'case-{i + 1}', title='Synthetic bound case',
                                 steps=[step() for _ in range(12)]) for i in range(8)]
        self.assertEqual(validate_plan(bounded, generating=True), bounded)
        bounded['cases'].append(dict(id='case-9', title='Exceeds cumulative limit', steps=[step()]))
        with self.assertRaises(WorkError):
            validate_plan(bounded, generating=True)
        self.assertEqual(PLAN_SCHEMA['properties']['schema_version']['const'], 3)
        self.assertIn('coverage', PLAN_SCHEMA['required'])
        plan = plan_v1()
        plan['cases'][0]['steps'] = [step() for _ in range(90)]
        before = digest(plan)
        self.assertEqual(validate_plan(plan), plan)
        self.assertEqual(digest(plan), before)
        with self.assertRaises(WorkError):
            validate_plan(plan, generating=True)
        previous = plan_v2()
        previous_hash = digest(previous)
        self.assertEqual(validate_plan(previous), previous)
        self.assertEqual(digest(previous), previous_hash)
        with self.assertRaises(WorkError):
            validate_plan(previous, generating=True)

    def test_plan_failures_name_counts_locations_and_coverage_errors_without_trimming(self):
        oversized = plan_v1()
        oversized['cases'] = [{'id': 'case-' + str(i), 'title': 'Fixture ' + str(i),
                               'steps': [step() for _ in range(55)]} for i in range(2)]
        before = copy.deepcopy(oversized)
        with self.assertRaises(WorkError) as error:
            validate_plan(oversized)
        self.assertIn('110', str(error.exception))
        self.assertIn('96', str(error.exception))
        self.assertEqual(oversized, before)
        valid = plan_v3()
        self.assertEqual(validate_plan(valid, generating=True, criteria=[CRITERION]), valid)
        for coverage in ([{'criterion': 'Unknown criterion', 'case_ids': ['case-1'], 'not_covered_reason': ''}],
                         [{'criterion': CRITERION, 'case_ids': ['unknown-case'], 'not_covered_reason': ''}],
                         [{'criterion': CRITERION, 'case_ids': [], 'not_covered_reason': ''}]):
            with self.subTest(coverage=coverage), self.assertRaises(WorkError):
                validate_plan(dict(valid, coverage=coverage), criteria=[CRITERION])
        partial = dict(valid, coverage=[{'criterion': CRITERION, 'case_ids': ['case-1'], 'not_covered_reason': 'Narrow width not asserted.'}])
        self.assertEqual(validate_plan(partial, generating=True, criteria=[CRITERION]), partial)
        clock = step('clock_install', value=None)
        visit = step('visit', value=None, path='/')
        advance = step('clock_advance', value=None, count=1000)
        raced = dict(valid, cases=[{'id': 'case-1', 'title': 'Countdown', 'steps': [clock, visit, advance, step()]}])
        with self.assertRaises(WorkError) as error:
            validate_plan(raced, generating=True, criteria=[CRITERION])
        self.assertIn('Assert the resulting visible state first', str(error.exception))
        settled = dict(valid, cases=[{'id': 'case-1', 'title': 'Countdown', 'steps': [clock, visit, step(), advance, step()]}])
        self.assertEqual(validate_plan(settled, generating=True, criteria=[CRITERION]), settled)
        bad = plan_v2()
        bad['cases'][0]['steps'][0]['action'] = 'evaluate'
        with self.assertRaises(WorkError) as error:
            validate_plan(bad, criteria=[CRITERION])
        self.assertIn('action', str(error.exception))
        self.assertLessEqual(len(str(error.exception)), 1500)

    def test_invalid_browser_reply_keeps_its_specific_error_and_consumes_one_dispatched_call(self):
        browser = self.browser_gate()
        oversized = plan_v3()
        oversized['cases'] = [{'id': 'case-' + str(i), 'title': 'Fixture ' + str(i),
                               'steps': [step() for _ in range(11)]} for i in range(10)]
        self.executor.overrides['product_lead'] = oversized
        before = len(self.work.load()['attempts'])
        calls = len(self.executor.calls)
        result = browser.prepare(self.executor)
        self.assertIn('110', result['error'])
        self.assertIn('96', result['error'])
        self.assertEqual(len(self.work.load()['attempts']), before + 1)
        self.assertEqual(len(self.executor.calls), calls + 1)
        self.assertNotEqual(result.get('status'), 'review')

    def test_positive_browser_nondispatch_retains_its_distinct_audit_status(self):
        browser = self.browser_gate()
        before = len(self.work.load()['attempts'])
        self.executor.failure = 'positive'
        browser.prepare(self.executor)
        state = self.work.load()
        self.assertEqual(len(state['attempts']), before)
        self.assertEqual(len(state['not_started_attempts']), 1)
        self.assertEqual(state['not_started_attempts'][0]['status'], 'not_started')
        self.assertIs(state['not_started_attempts'][0]['charged'], False)


class EvidenceReliabilityTests(unittest.TestCase):
    """Real frozen recipes and hash-checked synthetic subprocess artifacts."""

    def setUp(self):
        from delivery.host_verification import HostVerification
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.target = self.base / 'product'
        self.target.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.target)], check=True)
        (self.target / 'README.md').write_text('Synthetic evidence fixture only\n')
        self.executor = FixtureExecutor(self.target)
        self.executor.overrides['qa'] = dict(QA, verdict='blocked',
            blockers=['Synthetic observed evidence required.'],
            acceptance=[{'criterion': CRITERION, 'verdict': 'blocked', 'evidence': 'Missing observation.'}])
        self.work = Coordinator(self.target, 'evidence-fixture', self.executor)
        state = self.work.create('Observe synthetic evidence', [[sys.executable, '-c', 'pass']], max_invocations=10)
        self.work.approve(self.work.scope_digest(state), 'fixture-only')
        self.host = HostVerification(self.work, active=lambda: True)
        self.helper = self.base / 'helper.py'
        self.helper.write_text(OBSERVATION_HELPER)

    def register(self, plan=None, size=1):
        state = self.work.load()
        spec = self.base / 'spec.json'
        spec.write_text(json.dumps({'target': str(self.target), 'run_id': self.work.run_id,
            'candidate': state['expected_fingerprint'], 'definition_digest': state['definition_digest'],
            'plan': plan or plan_v2(), 'size': size}))
        self.recipe_sequence = getattr(self, 'recipe_sequence', 0) + 1
        return self.host.register({'schema_version': 1, 'id': 'local-web-browser-v1',
            # Use the recognized spec envelope; observations remain explicitly synthetic.
            'title': 'Synthetic observations ' + str(getattr(self, 'recipe_sequence', 0)), 'description': 'Tests evidence handling only; no browser or model.',
            'effects': ['Local synthetic observation subprocess'],
            'checks': [{'id': 'case-1', 'title': 'Synthetic observation'}],
            'argv': [sys.executable, '{recipe_root}/helper.py', '{recipe_root}/spec.json', '{output}'],
            'files': [{'source': str(self.helper), 'path': 'helper.py'}, {'source': str(spec), 'path': 'spec.json'}],
            'timeout_seconds': 10}, 'fixture-only')

    def observe(self):
        view = self.host.view()
        self.host.reserve(view['recipe_hash'], self.work.load()['expected_fingerprint'], 'fixture-only')
        self.host.perform()
        view = self.host.view()
        state = self.work.load()
        state['host_verification_receipt'] = view['receipt_hash']
        return state

    def test_verified_frozen_spec_and_receipt_changes_do_not_manufacture_progress(self):
        from delivery.qa_evidence import snapshot, gate, checkpoint
        self.register()
        first_state = self.observe()
        first = snapshot(self.work, first_state)
        self.assertTrue(first['has_host'])
        self.assertEqual(first['coverage'][0]['status'], 'declared')
        self.assertIn('Synthetic observed', first['context']['text'])
        # A newer unexecuted planner artifact must not change verified coverage.
        browser = BrowserVerification(self.work)
        browser.directory.mkdir(parents=True, exist_ok=True)
        (browser.directory / 'plan.json').write_text(json.dumps(dict(plan_v2(), coverage=[])))
        self.assertEqual(snapshot(self.work, first_state)['key'], first['key'])
        self.register()  # A newly reviewed recipe receipt is still not new evidence.
        second_state = self.observe()
        second = snapshot(self.work, second_state)
        self.assertNotEqual(first_state['host_verification_receipt'], second_state['host_verification_receipt'])
        self.assertEqual(first['key'], second['key'])
        second_state['qa_evidence_checkpoint'] = checkpoint(first, self.executor.overrides['qa'])
        self.assertIn('No new substantive evidence', gate(second_state, second))
        # New reviewed assertion with matching observations allows review, never acceptance.
        changed = plan_v2()
        changed['cases'][0]['steps'][0]['value'] = 'New reviewed assertion'
        self.register(changed)
        changed_state = self.observe()
        changed_state['qa_evidence_checkpoint'] = second_state['qa_evidence_checkpoint']
        self.assertIsNone(gate(changed_state, snapshot(self.work, changed_state)))

    def test_dashboard_only_projects_current_blocked_candidate_evidence_gate(self):
        from delivery.dashboard import Dashboard
        dashboard = Dashboard({'Fixture': self.target}, executor_factory=lambda target: self.executor)
        self.addCleanup(dashboard.close)
        original = self.work.state_path.read_bytes()
        before = list(self.executor.calls)
        state = self.work.load()
        state['qa_evidence_gate'] = {'candidate': state['expected_fingerprint'],
            'message': 'Synthetic unresolved evidence.', 'coverage': []}
        with mock.patch.object(Coordinator, 'load', return_value=state):
            self.assertEqual(dashboard.detail('project-1', self.work.run_id)['qa_evidence_gate'], state['qa_evidence_gate'])
            state['qa_evidence_gate']['candidate'] = 'historical-candidate'
            self.assertIsNone(dashboard.detail('project-1', self.work.run_id)['qa_evidence_gate'])
            state['qa_evidence_gate']['candidate'] = state['expected_fingerprint']
            state['status'] = 'running'
            self.assertIsNone(dashboard.detail('project-1', self.work.run_id)['qa_evidence_gate'])
        self.assertEqual(self.work.state_path.read_bytes(), original)
        self.assertEqual(self.executor.calls, before)

    def test_coordinator_refuses_identical_verified_observations_without_another_role(self):
        self.register()
        first = self.observe()
        before = len(self.executor.calls)
        state = self.work.resume(verification_receipt=first['host_verification_receipt'])
        self.assertEqual(len(self.executor.calls), before + 1)
        self.assertEqual(state['blocked_kind'], 'prerequisite')
        self.assertIn('qa_evidence_checkpoint', state)
        self.register()
        second = self.observe()
        before = len(self.executor.calls)
        charged = len(self.work.load()['attempts'])
        state = self.work.resume(verification_receipt=second['host_verification_receipt'])
        self.assertEqual(len(self.executor.calls), before)
        self.assertEqual(len(state['attempts']), charged)
        self.assertIn('No new substantive evidence', state['qa_evidence_gate']['message'])
        self.assertEqual(state['status'], 'blocked')

    def test_verified_artifact_tamper_is_rejected_and_excerpt_is_byte_bounded(self):
        from delivery.qa_evidence import snapshot, MAX_EXCERPT
        self.register(size=40000)
        state = self.observe()
        evidence = snapshot(self.work, state)
        self.assertTrue(evidence['context']['truncated'])
        self.assertLessEqual(len(evidence['context']['text'].encode()), MAX_EXCERPT)
        journal = json.loads((self.host.directory / 'journal.json').read_text())
        observed = self.host._attempt(journal['attempt_id']) / 'desktop-observations.json'
        observed.write_text(observed.read_text() + ' ')
        with self.assertRaises(WorkError):
            snapshot(self.work, state)

    def test_legacy_coverage_stays_unknown_and_explicit_omission_blocks_retry(self):
        from delivery.qa_evidence import snapshot, gate, checkpoint
        self.register(plan_v1())
        state = self.observe()
        original = snapshot(self.work, state)
        self.assertFalse(original['has_mapping'])
        self.assertEqual(original['coverage'][0]['status'], 'unknown')
        omission = plan_v2()
        omission['coverage'][0].update(case_ids=[], not_covered_reason='Requires an unavailable manual observation.')
        self.register(omission)
        next_state = self.observe()
        next_state['qa_evidence_checkpoint'] = checkpoint(original, self.executor.overrides['qa'])
        message = gate(next_state, snapshot(self.work, next_state))
        self.assertIn(CRITERION, message)
        self.assertIn('does not cover', message)


OBSERVATION_HELPER = r'''import json,sys,time
from pathlib import Path
spec=json.loads(Path(sys.argv[1]).read_text()); out=Path(sys.argv[2])
observed='Synthetic observed λ' * spec['size']
cases=[dict(id='case-1',status='passed',steps=[dict(action='assert_contains',status='passed',observed=observed,url='http://127.0.0.1:'+str(time.time_ns()%50000+10000))])]
(out/'desktop-observations.json').write_text(json.dumps(dict(cases=cases),ensure_ascii=False))
(out/'report.json').write_text(json.dumps(dict(status='passed',summary='Synthetic receipt '+str(time.time_ns()),observations=[dict(id='case-1',status='passed',evidence='Synthetic assertion observed.')],artifacts=[dict(path='desktop-observations.json',description='Synthetic observations only') ])))
'''


if __name__ == '__main__':
    unittest.main()
