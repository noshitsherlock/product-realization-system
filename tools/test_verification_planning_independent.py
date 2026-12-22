#!/usr/bin/env python3
"""Independent planning contracts; disposable Git and scripted roles, no provider."""
from pathlib import Path
import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tools')]
from delivery.verification_planning import VerificationPlanning, schema
from delivery.work import Coordinator, WorkError, digest, LEAD_SCHEMA
import test_work_coordinator as fixtures


class PlanningExecutor(fixtures.FixtureExecutor):
    def __init__(self, target):
        super().__init__(target)
        self.work = None
        self.transform = None

    def execute(self, request):
        if request.role == 'product_lead' and 'verification_plan' in request.output_schema['properties']:
            state = json.loads(self.work.state_path.read_text())
            context = VerificationPlanning(self.work).prompt_context(state)
            report = copy.deepcopy(fixtures.LEAD)
            report['verification_plan'] = {key: context[key] for key in ('schema_version', 'candidate', 'definition_digest', 'capability_hash')}
            report['verification_plan']['criteria'] = [dict(criterion=fixtures.CRITERION,
                method='frozen_checks', assertion='The frozen check exits zero after reading feature.txt as implemented.',
                prerequisites=[], check_indexes=[0], capabilities=['check.0'])]
            if self.transform:
                self.transform(report)
            self.overrides['product_lead'] = report
        return super().execute(request)


class IndependentPlanningTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.target = Path(self.temp.name)/'product'; self.target.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.target)], check=True)
        (self.target/'README.md').write_text('Preserve the synthetic baseline.\n')
        self.executor = PlanningExecutor(self.target)
        self.work = Coordinator(self.target, 'independent-plan', self.executor)
        self.executor.work = self.work
        self.checks = [[sys.executable, '-c', "from pathlib import Path; assert Path('feature.txt').read_text() == 'implemented'"]]
        self.service = VerificationPlanning(self.work)

    def start(self, enabled=True, **kwargs):
        return self.work.create('Synthetic one-file change.', self.checks, verification_planning=enabled, **kwargs)

    def changed(self, state, mutate):
        state = copy.deepcopy(state); mutate(state['proposal']['verification_plan']); return state

    def assert_refused(self, state):
        value = self.service.view(state)
        self.assertFalse(value['approval_allowed']); self.assertTrue(value['issues'])
        with self.assertRaises(WorkError): self.service.assert_approvable(state)
        return value

    def test_new_planner_prompt_uses_only_project_specific_capabilities(self):
        self.start()
        prompt = self.executor.prompts[0][1]
        context = json.loads(prompt.split('PROJECT CONTEXT:\n', 1)[1].split('\n\nROLE GUIDANCE:', 1)[0])
        self.assertIn('verification_planning', context)
        self.assertNotIn('verification_capabilities', context)
        self.assertFalse(any(item['method'] == 'browser' for item in context['verification_planning']['catalog']))

    def test_strict_schema_is_optin_and_does_not_mutate_legacy_schema(self):
        before = copy.deepcopy(LEAD_SCHEMA); strict = schema(LEAD_SCHEMA)
        self.assertEqual(LEAD_SCHEMA, before)
        self.assertNotIn('verification_plan', LEAD_SCHEMA['properties'])
        self.assertIn('verification_plan', strict['required'])
        self.assertFalse(strict['properties']['verification_plan']['additionalProperties'])
        self.assertFalse(strict['properties']['verification_plan']['properties']['criteria']['items']['additionalProperties'])

    def test_legacy_proposal_hash_and_approval_preserved(self):
        state = self.start(enabled=False)
        self.assertNotIn('verification_planning', state['definition'])
        self.assertNotIn('verification_plan', state['proposal'])
        prompt = self.executor.prompts[0][1]
        context = json.loads(prompt.split('PROJECT CONTEXT:\n', 1)[1].split('\n\nROLE GUIDANCE:', 1)[0])
        self.assertIn('verification_capabilities', context)
        self.assertNotIn('verification_planning', context)
        self.assertEqual(self.service.view(state), {'enabled': False})
        expected = digest(dict(target=state['target'], run_id=state['run_id'], definition_digest=state['definition_digest'], proposal=state['proposal'], source=state['expected_fingerprint']))
        self.assertEqual(self.work.scope_digest(state), expected)
        completed = self.work.approve(expected, 'Synthetic independent reviewer')
        self.assertEqual(completed['status'], 'awaiting_acceptance')
        self.assertEqual(self.executor.calls, ['product_lead', 'engineer', 'qa'])

    def test_bound_plan_view_is_offline_readonly_and_not_passing_evidence(self):
        state = self.start(); before = self.work.state_path.read_bytes(); calls = list(self.executor.calls)
        value = self.service.view(); self.service.assert_approvable(state)
        self.assertTrue(value['enabled']); self.assertTrue(value['approval_allowed'])
        self.assertEqual(value['rows'][0]['status'], 'plannable')
        self.assertNotIn('passed', value['rows'][0]); self.assertNotIn('evidence', value['rows'][0])
        self.assertEqual(self.work.state_path.read_bytes(), before); self.assertEqual(self.executor.calls, calls)
        self.assertEqual(state['definition']['verification_planning'], 1)

    def test_missing_extra_and_duplicate_criteria_refuse(self):
        original = self.start()
        transforms = (
            lambda p: p.update(criteria=[]),
            lambda p: p['criteria'].append(dict(p['criteria'][0], criterion='Invented criterion')),
            lambda p: p['criteria'].append(copy.deepcopy(p['criteria'][0])),
        )
        for mutate in transforms:
            self.assert_refused(self.changed(original, mutate))

    def test_binding_drift_refuses_exact_plan(self):
        original = self.start()
        for key in ('candidate', 'definition_digest', 'capability_hash', 'schema_version'):
            with self.subTest(key=key):
                self.assert_refused(self.changed(original, lambda p: p.update({key: 'stale'})))

    def test_blank_assertion_or_prerequisite_refuses(self):
        original = self.start()
        for field, value in (('assertion', '  '), ('prerequisites', [' '])):
            self.assert_refused(self.changed(original, lambda p: p['criteria'][0].update({field: value})))

    def test_fake_or_wrong_method_capability_refuses(self):
        original = self.start()
        for capabilities in (['imaginary.full_automation'], ['source.static'], ['check.0', 'check.0']):
            self.assert_refused(self.changed(original, lambda p: p['criteria'][0].update(capabilities=capabilities)))

    def test_invalid_frozen_check_indexes_cannot_be_approved(self):
        original = self.start()
        for indexes in ([], [-1], [1], [0, 0], [True]):
            self.assert_refused(self.changed(original, lambda p: p['criteria'][0].update(check_indexes=indexes)))

    def test_manual_device_observation_is_explicit_deferred_not_passed(self):
        def manual(report):
            report['verification_plan']['criteria'][0].update(method='manual',
                assertion='Human reads the exact displayed name on the target phone.',
                prerequisites=['Human reviewer and target phone are required.'], check_indexes=[], capabilities=['human.observation'])
        self.executor.transform = manual
        state = self.start(); value = self.service.view(state)
        self.assertTrue(value['approval_allowed']); self.assertEqual(value['rows'][0]['status'], 'manual')
        self.assertNotIn('passed', value['rows'][0])
        self.assertEqual(self.executor.calls, ['product_lead'])
        self.assertEqual(value['budget']['minimum_remaining'], 2)

    def test_manual_plan_can_be_approved_without_marking_observation_passed(self):
        def manual(report):
            report['verification_plan']['criteria'][0].update(method='manual',
                prerequisites=['Human reviewer uses the target phone.'], check_indexes=[], capabilities=['human.observation'])
        self.executor.transform = manual
        state = self.start()
        with mock.patch.object(self.work, '_advance', side_effect=lambda saved: saved):
            approved = self.work.approve(self.work.scope_digest(state), 'Synthetic reviewer')
        self.assertIsNotNone(approved['approval'])
        self.assertEqual(self.executor.calls, ['product_lead'])
        self.assertEqual(approved['check_results'], [])
        self.assertNotIn('passed', approved['proposal']['verification_plan']['criteria'][0])

    def test_unknown_method_is_charged_structural_refusal_without_retry(self):
        self.executor.transform = lambda report: report['verification_plan']['criteria'][0].update(method='invented_automatic_route')
        state = self.start()
        self.assertEqual(state['status'], 'blocked')
        self.assertEqual(len(state['attempts']), 1)
        self.assertIsNone(state['approval'])
        self.assertEqual(self.executor.calls, ['product_lead'])

    def test_missing_plan_field_is_charged_structural_refusal_without_retry(self):
        self.executor.transform = lambda report: report['verification_plan'].pop('capability_hash')
        state = self.start()
        self.assertEqual(state['status'], 'blocked')
        self.assertEqual(len(state['attempts']), 1)
        self.assertIsNone(state['approval'])
        self.assertEqual(self.executor.calls, ['product_lead'])

    def test_manual_missing_human_prerequisite_refuses(self):
        state = self.start()
        state['proposal']['verification_plan']['criteria'][0].update(method='manual', prerequisites=[], check_indexes=[], capabilities=['human.observation'])
        self.assert_refused(state)

    def test_source_review_never_claims_runtime_evidence(self):
        state = self.start(); row = state['proposal']['verification_plan']['criteria'][0]
        row.update(method='source_review', assertion='Source text contains the expected literal.', check_indexes=[], capabilities=['source.static'])
        value = self.service.view(state)
        self.assertTrue(value['approval_allowed']); self.assertEqual(value['rows'][0]['status'], 'plannable')
        entry = next(x for x in value['catalog'] if x['id'] == 'source.static')
        self.assertIn('cannot establish runtime', entry['description'])
        self.assertNotIn('passed', row); self.assertNotIn('evidence', row)

    def test_unresolved_or_unavailable_browser_route_refuses(self):
        original = self.start()
        for method, caps in (('unresolved', []), ('browser', ['browser.click'])):
            state = copy.deepcopy(original)
            state['proposal']['verification_plan']['criteria'][0].update(method=method, check_indexes=[], capabilities=caps)
            self.assert_refused(state)

    def test_semantically_unmapped_proposal_stays_revisable_and_server_blocks_approval(self):
        self.executor.transform = lambda report: report['verification_plan'].update(criteria=[])
        state = self.start(); before = self.work.state_path.read_bytes(); scope = self.work.scope_digest(state)
        self.assertEqual(state['status'], 'awaiting_scope')
        self.assertTrue(self.work.scope_revision_view()['can_revise'])
        with self.assertRaises(WorkError): self.work.approve(scope, 'Synthetic independent reviewer')
        self.assertEqual(self.work.state_path.read_bytes(), before)
        self.assertEqual(self.executor.calls, ['product_lead'])

    def test_scope_revision_preserves_definition_and_requires_new_plan_hash(self):
        self.executor.transform = lambda report: report['verification_plan'].update(criteria=[])
        first = self.start(); old = self.work.scope_digest(first)
        self.executor.transform = None
        revised = self.work.revise_scope(old, 'Synthetic reviewer', 'Map the exact criterion to the frozen check.')
        self.assertTrue(self.service.view(revised)['approval_allowed'])
        self.assertNotEqual(self.work.scope_digest(revised), old)
        self.assertEqual(first['definition'], revised['definition'])
        with self.assertRaises(WorkError): self.work.approve(old, 'Synthetic reviewer')
        self.assertEqual(self.executor.calls, ['product_lead', 'product_lead'])
        self.assertEqual(self.service.view(revised)['budget']['used'], 2)

    def test_low_allowance_is_advisory_and_does_not_mutate_or_extend(self):
        state = self.start(max_invocations=1); before = self.work.state_path.read_bytes()
        value = self.service.view(state)
        self.assertTrue(value['approval_allowed'])
        self.assertEqual((value['budget']['used'], value['budget']['limit'], value['budget']['remaining']), (1, 1, 0))
        self.assertEqual(value['budget']['shortfall'], 2)
        self.assertEqual(self.work.state_path.read_bytes(), before)
        self.assertEqual(self.executor.calls, ['product_lead'])

    def test_capacity_uses_approved_effective_allowance_without_changing_definition(self):
        state = self.start(max_invocations=7); before = copy.deepcopy(state)
        with mock.patch.object(self.work, 'effective_limits', return_value={'max_invocations': 10, 'fix_limit': 2}):
            value = self.service.view(state)
        self.assertEqual(value['budget']['limit'], 10)
        self.assertEqual(value['budget']['remaining'], 9)
        self.assertEqual(state, before)

    def test_trusted_browser_route_counts_planner_and_followup_qa(self):
        state = self.start()
        directory = self.work.root.parent/'delivery-starter'; directory.mkdir()
        raw = (ROOT/'starters/local-web/recipe.py').read_bytes(); recipe = directory/'recipe.py'; recipe.write_bytes(raw)
        (directory/'manifest.json').write_text(json.dumps({'starter_id': 'local-web-v1', 'recipe_hash': hashlib.sha256(raw).hexdigest()}))
        state['definition'].update(check_network='loopback', checks=[[sys.executable, str(recipe), phase] for phase in ('compile', 'unit', 'smoke')])
        state['definition_digest'] = digest(state['definition'])
        context = self.service.prompt_context(state)
        browser = next(x for x in context['catalog'] if x['method'] == 'browser')
        state['proposal']['verification_plan'].update({key: context[key] for key in ('candidate', 'definition_digest', 'capability_hash')})
        state['proposal']['verification_plan']['criteria'][0].update(method='browser', check_indexes=[], capabilities=[browser['id']])
        value = self.service.view(state)
        self.assertTrue(value['approval_allowed']); self.assertEqual(value['budget']['minimum_remaining'], 4)
        recipe.write_bytes(raw + b'\n# Changed fixture recipe\n')
        self.assert_refused(state)
        recipe.write_bytes(raw)
        elsewhere = Path(self.temp.name)/'external-starter'
        directory.rename(elsewhere); directory.symlink_to(elsewhere, target_is_directory=True)
        self.assertFalse(any(item['method'] == 'browser' for item in self.service.prompt_context(state)['catalog']))
        self.assert_refused(state)


if __name__ == '__main__':
    unittest.main()
