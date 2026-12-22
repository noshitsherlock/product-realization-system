"""Owner checks for opt-in verification planning; no provider or product network."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from delivery.work import Coordinator, WorkError, LEAD_SCHEMA
from delivery.verification_planning import VerificationPlanning, schema
from tools.test_work_coordinator import FixtureExecutor


class PlanningTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.target = Path(self.temp.name) / 'product'
        self.target.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.target)], check=True)
        (self.target / 'README.md').write_text('Original\n')
        self.executor = FixtureExecutor(self.target)
        self.work = Coordinator(self.target, 'plan', self.executor)
        self.checks = [[sys.executable, '-c', 'print("check")']]

    def start(self, enabled=True, **kw):
        return self.work.create('One feature', self.checks, verification_planning=enabled, **kw)

    def change(self, mutate):
        state = self.work.load()
        mutate(state['proposal']['verification_plan'])
        self.work.save(state, 'test.proposal')
        self.work._write_proposal_artifacts(state)
        return state

    def test_strict_schema_does_not_change_legacy(self):
        before = copy.deepcopy(LEAD_SCHEMA)
        fresh = schema(LEAD_SCHEMA)
        self.assertEqual(before, LEAD_SCHEMA)
        self.assertIn('verification_plan', fresh['required'])
        self.assertFalse(fresh['properties']['verification_plan']['additionalProperties'])

    def test_optin_and_readonly_view(self):
        state = self.start()
        self.assertEqual('awaiting_scope', state['status'])
        before = (self.work.directory / 'state.json').read_bytes()
        view = VerificationPlanning(self.work).view()
        self.assertTrue(view['approval_allowed'])
        self.assertEqual('plannable', view['rows'][0]['status'])
        self.assertEqual(before, (self.work.directory / 'state.json').read_bytes())
        self.assertEqual(1, len(self.executor.calls))

    def test_legacy_has_no_new_definition_or_proposal(self):
        state = self.start(False)
        self.assertNotIn('verification_planning', state['definition'])
        self.assertNotIn('verification_plan', state['proposal'])
        self.assertEqual({'enabled': False}, VerificationPlanning(self.work).view())

    def test_duplicate_missing_and_unknown_block_direct_approval(self):
        self.start()
        state = self.change(lambda plan: plan['criteria'].append(copy.deepcopy(plan['criteria'][0])))
        self.assertFalse(VerificationPlanning(self.work).view()['approval_allowed'])
        with self.assertRaisesRegex(WorkError, 'exactly once'):
            self.work.approve(self.work.scope_digest(state), 'owner')
        self.assertEqual('awaiting_scope', self.work.load()['status'])
        self.assertEqual(1, len(self.executor.calls))

    def test_manual_is_deferred_and_budget_is_only_advisory(self):
        self.start(max_invocations=1)
        def manual(plan):
            plan['criteria'][0].update(method='manual', capabilities=['human.observation'], prerequisites=['Human and target device'])
        state = self.change(manual)
        view = VerificationPlanning(self.work).view()
        self.assertTrue(view['approval_allowed'])
        self.assertEqual('manual', view['rows'][0]['status'])
        self.assertEqual(2, view['budget']['shortfall'])
        VerificationPlanning(self.work).assert_approvable(state)

    def test_binding_drift_and_unresolved_are_visible(self):
        self.start()
        self.change(lambda plan: plan.update(candidate='wrong'))
        view = VerificationPlanning(self.work).view()
        self.assertFalse(view['approval_allowed'])
        self.assertIn('candidate', view['issues'][0])

    def test_idea_does_not_invent_browser_or_native_capabilities(self):
        state = self.start()
        ids = [row['id'] for row in VerificationPlanning(self.work).view()['catalog']]
        self.assertEqual(['source.static', 'human.observation', 'check.0'], ids)
        self.assertNotIn('Browser', json.dumps(state['proposal']['verification_plan']))

    def test_browser_requires_exact_trusted_recipe_and_exposes_limits(self):
        import hashlib
        self.start()
        directory = self.work.root.parent / 'delivery-starter'
        directory.mkdir()
        raw = (Path(__file__).resolve().parent.parent / 'starters/local-web/recipe.py').read_bytes()
        recipe = directory / 'recipe.py'
        recipe.write_bytes(raw)
        (directory / 'manifest.json').write_text(json.dumps({'recipe_hash': hashlib.sha256(raw).hexdigest()}))
        state = self.work.load()
        state['definition']['checks'] = [[sys.executable, str(recipe), phase] for phase in ('compile', 'unit', 'smoke')]
        state['definition']['check_network'] = 'loopback'
        context = VerificationPlanning(self.work).prompt_context(state)
        capabilities = {item['id']: item for item in context['catalog']}
        self.assertIn('browser.storage_readonly', capabilities)
        self.assertIn('never inspect browser localStorage', capabilities['browser.storage_readonly']['description'])
        self.assertIn('never access OS clipboard', capabilities['browser.clipboard_mode']['description'])
        self.assertEqual(96, context['browser_bounds']['total_steps'])
        recipe.write_bytes(raw + b'\n# drift\n')
        changed = VerificationPlanning(self.work).prompt_context(state)
        self.assertNotEqual(context['capability_hash'], changed['capability_hash'])
        self.assertFalse(any(item['method'] == 'browser' for item in changed['catalog']))


if __name__ == '__main__':
    unittest.main()
