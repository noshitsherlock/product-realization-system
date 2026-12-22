#!/usr/bin/env python3
"""Bounded browser plans and coordinator evidence contracts; model replies are fixtures."""
from __future__ import annotations
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from delivery.browser_verification import BrowserVerification, validate_plan, source_files
from delivery.host_verification import HostVerification
from delivery.work import Coordinator, WorkError, source_fingerprint
from test_work_coordinator import FixtureExecutor, QA, CRITERION


def step(action, **fields):
    return dict(action=action, target=None, value=None, path=None, count=None) | fields


PLAN = {'schema_version': 3, 'coverage': [{'criterion': CRITERION, 'case_ids': ['heading'], 'not_covered_reason': ''}], 'summary': 'Observe a fixture heading.', 'cases': [
    {'id': 'heading', 'title': 'Heading is visible', 'steps': [step('visit', path='/'),
     step('assert_visible', target={'by': 'role', 'role': 'heading', 'name': 'Notes'})]}]}


class BrowserPlanTests(unittest.TestCase):
    def test_long_same_page_sequence_redistributes_but_does_not_expand_total_budget(self):
        from delivery.browser_verification import PLAN_SCHEMA, VERSION_TWO_PLAN_SCHEMA, MAX_ACTIONS
        self.assertEqual(PLAN_SCHEMA['properties']['cases']['maxItems'], 12)
        self.assertEqual(PLAN_SCHEMA['properties']['cases']['items']['properties']['steps']['maxItems'], 12)
        self.assertEqual(VERSION_TWO_PLAN_SCHEMA['properties']['cases']['items']['properties']['steps']['maxItems'], 8)
        self.assertEqual(MAX_ACTIONS, 96)
        inc = {'by': 'role', 'role': 'button', 'name': 'Increment'}
        reset = {'by': 'role', 'role': 'button', 'name': 'Reset'}
        count = {'by': 'role', 'role': 'status', 'name': 'Count'}
        steps = [step('visit', path='/'), step('click', target=inc), step('click', target=inc), step('click', target=inc),
                 step('assert_text', target=count, value='3'), step('click', target=reset), step('assert_text', target=count, value='0'),
                 step('click', target=reset), step('assert_text', target=count, value='0'), step('click', target=inc), step('assert_text', target=count, value='1')]
        self.assertEqual(len(steps), 11)
        plan = copy.deepcopy(PLAN); plan['cases'][0]['steps'] = steps
        self.assertEqual(validate_plan(plan, generating=True), plan)
        # Ten actions also fit, while retaining both observed reset results.
        plan['cases'][0]['steps'] = steps[:4] + steps[5:]
        self.assertEqual(len(plan['cases'][0]['steps']), 10)
        self.assertEqual(validate_plan(plan, generating=True), plan)
        plan['cases'][0]['steps'] = steps + [step('assert_text', target=count, value='1')] * 2
        with self.assertRaises(WorkError): validate_plan(plan, generating=True)
        plan = copy.deepcopy(PLAN); plan['cases'] = []
        for number, length in enumerate([12] * 7 + [11, 2]):
            plan['cases'].append({'id': f'case-{number}', 'title': 'Bounded fixture',
                'steps': [step('visit', path='/')] + [step('assert_visible', target=inc)] * (length - 1)})
        plan['coverage'][0]['case_ids'] = [case['id'] for case in plan['cases']]
        self.assertEqual(sum(len(case['steps']) for case in plan['cases']), 97)
        with self.assertRaises(WorkError): validate_plan(plan, generating=True)

    def test_fresh_plan_keeps_previous_review_immutable_and_states_bounds(self):
        first = self.prepare(); old = self.browser.path.read_bytes()
        second = self.prepare()
        archived = list((self.browser.directory / 'history').glob('*.json'))
        self.assertEqual(len(archived), 1); self.assertEqual(archived[0].read_bytes(), old)
        self.assertEqual(json.loads(old)['plan_hash'], first['plan_hash'])
        self.assertTrue(second['can_review'])
        prompt = self.executor.prompts[-1][1]
        self.assertIn('12 steps per case maximum, 96 total steps maximum', prompt)
        self.assertIn('entire sequence and its intermediate assertions in one case on the same page', prompt)
        self.assertIn('Do not claim a compound sequence fully covered by splitting it across fresh pages', prompt)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.target = Path(self.temp.name).resolve() / 'product'
        self.target.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.target)], check=True)
        (self.target / 'README.md').write_text('Preserved source\n')
        (self.target / 'app.py').write_text('print("not used as browser evidence")\n')
        self.executor = FixtureExecutor(self.target)
        self.executor.overrides['qa'] = dict(QA, verdict='blocked', blockers=['Browser observation missing.'])
        self.work = Coordinator(self.target, 'browser-fixture', self.executor)
        state = self.work.create('Observe browser fixture', [[sys.executable, '-c', 'pass']])
        self.work.approve(self.work.scope_digest(state), 'fixture-only')
        self.browser = BrowserVerification(self.work, lambda record: self.recipe(record))
        self.eligible = patch.object(self.browser, 'eligible', return_value=True)
        self.eligible.start()
        self.addCleanup(self.eligible.stop)

    def prepare(self):
        self.executor.overrides['product_lead'] = copy.deepcopy(PLAN)
        return self.browser.prepare(self.executor)

    def recipe(self, record):
        helper = Path(self.temp.name).resolve() / 'helper.py'
        helper.write_text('''import json,sys
from pathlib import Path
out=Path(sys.argv[1]); spec=json.loads(Path(sys.argv[2]).read_text())
machine=dict(candidate=spec['candidate'],plan_hash=spec['plan_hash'],failure_kind='assertion',source_unchanged=True,cleanup_verified=True,cleanup=[dict(pid=123,returncode=0)])
(out/'host-observations.json').write_text(json.dumps(machine))
(out/'report.json').write_text(json.dumps(dict(status='failed',summary='Synthetic assertion failure',observations=[dict(id='heading',status='failed',evidence='Synthetic failure for coordinator contract.')],artifacts=[dict(path='host-observations.json',description='Synthetic machine evidence') ])))
raise SystemExit(1)
''')
        return dict(schema_version=1, id='local-web-browser-v1', title='Synthetic browser fixture',
                    description='Fixture process, not actual browser evidence.', effects=['Write fixture evidence.'],
                    checks=[dict(id='heading', title='Heading is visible')],
                    argv=[sys.executable, '{recipe_root}/helper.py', '{output}', '{recipe_root}/spec.json'],
                    files=[dict(source=str(helper), path='helper.py'), dict(source=record['spec_path'], path='spec.json')],
                    timeout_seconds=10)

    def test_profile_eligibility_and_frozen_browser_runtime(self):
        from types import SimpleNamespace
        directory = self.work.root.parent / 'delivery-starter'
        directory.mkdir()
        helper = directory / 'recipe.py'
        helper.write_text('# trusted fixture helper; not executed\n')
        manifest = directory / 'manifest.json'
        dependencies = directory / 'dependencies.json'
        dependencies.write_text('{}')
        fake = SimpleNamespace(root=self.work.root, target=self.target, directory=self.work.directory,
            load=lambda: {'definition': {'checks': [[sys.executable, str(helper), phase] for phase in ('compile', 'unit', 'smoke')]}})
        for profile, expected in [('local-web-v1', True), ('react-ts-v1', True), ('next-ts-v1', True),
                                  ('rust-cli-v1', False), ('node-api-ts-v1', False)]:
            manifest.write_text(json.dumps({'starter_id': profile}))
            self.assertEqual(BrowserVerification(fake).eligible(), expected, profile)
        manifest.write_text(json.dumps({'starter_id': 'react-ts-v1'}))
        def frozen_fixture(record):
            value = self.recipe(record)
            return value | {"files": value["files"] + record.get("starter_files", []), "timeout_seconds": 600}
        self.browser.recipe_factory = frozen_fixture
        view = self.prepare()
        registered = self.browser.register(view['plan_hash'], view['candidate'], 'fixture-only')
        spec = json.loads((self.browser.directory / f"spec-{view['plan_hash']}.json").read_text())
        self.assertEqual(spec['starter_runtime']['id'], 'react-ts-v1')
        self.assertEqual({item['path'] for item in spec['starter_runtime']['files']},
                         {'recipe.py', 'manifest.json', 'dependencies.json'})
        self.assertEqual(registered['timeout_seconds'], 600)

    def test_strict_declarative_plan(self):
        self.assertEqual(validate_plan(PLAN), PLAN)
        for bad in [step('visit', path='https://example.com/'), step('visit', path='//example.com/'),
                    step('visit', path='/../private'), step('press', value='Meta+Q'),
                    step('evaluate', value='fetch("https://example.com")'),
                    step('click', target={'by': 'css', 'name': '*', 'role': None})]:
            plan = copy.deepcopy(PLAN)
            plan['cases'][0]['steps'][0] = bad
            with self.subTest(bad=bad), self.assertRaises(WorkError):
                validate_plan(plan)
        plan = copy.deepcopy(PLAN)
        plan['cases'] *= 2
        with self.assertRaises(WorkError):
            validate_plan(plan)

    def test_null_text_target_means_body_but_element_actions_need_targets(self):
        for action in ('assert_text', 'assert_contains'):
            plan = copy.deepcopy(PLAN)
            plan['cases'][0]['steps'] = [step('visit', path='/health'), step(action, value='status')]
            self.assertEqual(validate_plan(plan), plan)
        for invalid in [step('click'), step('fill', value='value'), step('assert_visible'),
                        step('assert_value', value='value'), step('assert_count', count=1)]:
            plan = copy.deepcopy(PLAN)
            plan['cases'][0]['steps'].append(invalid)
            with self.subTest(action=invalid['action']), self.assertRaises(WorkError):
                validate_plan(plan)

    def test_assertion_is_required_and_invalid_plan_consumes_call(self):
        plan = copy.deepcopy(PLAN)
        plan['cases'][0]['steps'] = [step('visit', path='/')]
        with self.assertRaises(WorkError):
            validate_plan(plan)
        before = len(self.work.load()['attempts'])
        self.executor.overrides['product_lead'] = plan
        view = self.browser.prepare(self.executor)
        self.assertEqual(len(self.work.load()['attempts']), before + 1)
        self.assertEqual(view['status'], 'failed')
        self.assertFalse(view['can_review'])

    def test_mutating_plan_reply_blocks_integrity(self):
        self.executor.overrides['product_lead'] = copy.deepcopy(PLAN)
        self.executor.mutate_role = 'product_lead'
        self.browser.prepare(self.executor)
        self.assertEqual(self.work.load()['blocked_kind'], 'integrity')
        self.assertFalse(self.browser.view()['can_review'])

    def test_source_manifest_excludes_private_data_and_rejects_symlink(self):
        (self.target / '.env').write_text('private')
        (self.target / '.local').mkdir()
        (self.target / '.local' / 'notes.json').write_text('private')
        names = {item['path'] for item in source_files(self.target)}
        self.assertIn('app.py', names)
        self.assertNotIn('.env', names)
        self.assertNotIn('.local/notes.json', names)
        (self.target / 'linked').symlink_to(self.target / 'README.md')
        with self.assertRaises(WorkError):
            source_files(self.target)

    def test_plan_consumes_same_budget_without_replaying_qa(self):
        before = self.work.load()
        fingerprint = source_fingerprint(self.target)
        view = self.prepare()
        after = self.work.load()
        self.assertEqual(len(after['attempts']), len(before['attempts']) + 1)
        self.assertEqual(after['attempts'][-1]['purpose'], 'browser_plan')
        self.assertEqual(after['proposal'], before['proposal'])
        self.assertEqual(after['reports']['qa'], before['reports']['qa'])
        self.assertEqual(after['status'], 'blocked')
        self.assertEqual(source_fingerprint(self.target), fingerprint)
        self.assertTrue(view['can_review'])
        self.assertTrue((HostVerification(self.work).directory / 'required.json').exists())

    def test_cap_creates_browser_extension_without_role_call(self):
        while self.browser.view()['remaining_calls']:
            self.prepare()
        before = list(self.executor.calls)
        with self.assertRaises(WorkError):
            self.prepare()
        state = self.work.load()
        self.assertEqual(self.executor.calls, before)
        self.assertEqual(state.get('limit_pending', {}).get('action'), 'browser_plan')
        self.assertTrue((HostVerification(self.work).directory / 'required.json').exists())
        limits = self.work.effective_limits(state)
        state = self.work.extend(max_invocations=limits['max_invocations'] + 2,
                                 fix_limit=limits['fix_limit'], reason='Fixture capacity review')
        state = self.work.approve_extension(self.work.extension_digest(state), 'fixture-only')
        self.assertEqual(self.executor.calls, before)
        self.assertEqual(state['blocked_kind'], 'prerequisite')
        self.prepare()
        self.assertEqual(len(self.executor.calls), len(before) + 1)

    def test_failure_artifact_tamper_cannot_reach_qa(self):
        view = self.prepare()
        self.browser.register(view['plan_hash'], view['candidate'], 'fixture-only')
        host = HostVerification(self.work)
        host.reserve(host.view()['recipe_hash'], view['candidate'], 'fixture-only')
        host.perform()
        view = self.browser.view()
        self.assertTrue(view['can_review_failure'])
        machine = next(host.directory.rglob('host-observations.json'))
        machine.write_text(machine.read_text() + ' ')
        before = list(self.executor.calls)
        with self.assertRaises(WorkError):
            self.browser.review_failure(view['plan_hash'], view['candidate'], 'fixture-only', view['failure_hash'])
        self.assertEqual(self.executor.calls, before)
        self.assertFalse(self.browser.view()['can_review_failure'])

    def test_exhausted_failure_review_extends_exact_qa_without_replanning(self):
        while self.browser.view()['remaining_calls']:
            view = self.prepare()
        self.assertEqual(view['remaining_calls'], 0)
        self.assertFalse(view['can_prepare'])
        self.assertTrue(view['can_review'])
        self.assertIn('existing reviewed plan uses no AI call', view['error'])
        self.browser.register(view['plan_hash'], view['candidate'], 'fixture-only')
        host = HostVerification(self.work)
        host.reserve(host.view()['recipe_hash'], view['candidate'], 'fixture-only')
        host.perform()
        view = self.browser.view()
        self.assertTrue(view['can_review_failure'])
        failure_hash = view['failure_hash']
        before = list(self.executor.calls)
        state = self.browser.review_failure(view['plan_hash'], view['candidate'], 'fixture-only', failure_hash)
        self.assertEqual(self.executor.calls, before)
        self.assertEqual(state['blocked_kind'], 'limit')
        self.assertEqual(state['limit_pending'], {'action': 'role', 'role': 'qa', 'phase': 'qa'})
        self.assertEqual(state['browser_failure_pending'], failure_hash)
        self.assertFalse((self.browser.directory / f'failure-{failure_hash}.consumed.json').exists())
        limits = self.work.effective_limits(state)
        state = self.work.extend(max_invocations=limits['max_invocations'] + 1,
                                 fix_limit=limits['fix_limit'], reason='Review exact failed observation')
        self.work.approve_extension(self.work.extension_digest(state), 'fixture-only')
        self.assertEqual(self.executor.calls, before)
        self.executor.overrides.pop('qa')
        state = self.work.resume()
        self.assertEqual(self.executor.calls, before + ['qa'])
        self.assertEqual(state['status'], 'blocked')
        self.assertEqual(state['browser_failure_review_active'], failure_hash)
        consumed = json.loads((self.browser.directory / f'failure-{failure_hash}.consumed.json').read_text())
        self.assertEqual(consumed['failure_hash'], failure_hash)
        self.assertIn('cannot authorize handoff', state['reason'])

    def test_failed_browser_accept_reply_cannot_handoff_or_replay_failure(self):
        view = self.prepare()
        self.browser.register(view['plan_hash'], view['candidate'], 'fixture-only')
        host = HostVerification(self.work)
        host.reserve(host.view()['recipe_hash'], view['candidate'], 'fixture-only')
        host.perform()
        view = self.browser.view()
        self.assertTrue(view['can_review_failure'], view)
        with self.assertRaises(WorkError):
            self.browser.review_failure(view['plan_hash'], view['candidate'], 'fixture-only', '0' * 64)
        self.executor.overrides.pop('qa')
        state = self.browser.review_failure(view['plan_hash'], view['candidate'], 'fixture-only', view['failure_hash'])
        self.assertEqual(state['status'], 'blocked')
        self.assertNotIn(state['status'], {'awaiting_acceptance', 'accepted'})
        with self.assertRaises(WorkError):
            self.browser.review_failure(view['plan_hash'], view['candidate'], 'fixture-only', view['failure_hash'])


if __name__ == '__main__':
    unittest.main()
