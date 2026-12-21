#!/usr/bin/env python3
"""Independent exact native-filter authority; no real GUI/provider/product work.

Temporary Git/coordinator/check processes are real. Roles and the tiny Python
host helper are explicit fixtures, not evidence that native filters work.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import test_gui_filter_repair as fixture
import delivery.gui_filter_verification as filter_verification
from delivery.gui_filter_verification import GuiFilterVerification, DRIVER
from delivery.host_verification import HostVerification
from delivery.qa_corrections import QACorrections
from delivery.work import WorkError, source_fingerprint, digest

HOST_HELPER = '''import argparse,json
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--spec',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
spec=json.loads(a.spec.read_text());out=a.output
(out/'synthetic-authority-proof.txt').write_text('Synthetic core authority fixture only; no GUI was executed.\\n')
report=dict(status='passed',summary='Synthetic host authority proof; not native GUI verification.',
 observations=[dict(id='ac-%02d'%i,status='passed',evidence='Explicit synthetic authority fixture observation.') for i in range(1,len(spec['criteria'])+1)],
 artifacts=[dict(path='synthetic-authority-proof.txt',description='Synthetic core guard fixture, not product proof.')])
(out/'report.json').write_text(json.dumps(report))
'''


class GuiFilterVerificationIndependent(unittest.TestCase):
    def build(self, report=None, executable_fixture=False):
        helper = fixture.GuiFilterRepairTests()
        self.addCleanup(helper.doCleanups)
        case = helper.build(report)
        if executable_fixture:
            path = case.fake_core / DRIVER
            path.write_text(HOST_HELPER)
            for item in case.contract['toolkit_files']:
                if item['path'] == DRIVER:
                    item['sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
            codex = case.target.parent / 'codex'
            codex.write_text('#!/bin/sh\nexit 0\n')
            codex.chmod(0o755)
            home = (case.target.parent / 'owned-home').resolve()
            (home / '.cargo').mkdir(parents=True)
            real_which = filter_verification.shutil.which
            which = mock.patch.object(filter_verification.shutil, 'which', side_effect=lambda name, *args, **kwargs:
                str(codex) if name == 'codex' else real_which(name, *args, **kwargs))
            which.start(); self.addCleanup(which.stop)
            location = mock.patch.object(filter_verification.Path, 'home', return_value=home)
            location.start(); self.addCleanup(location.stop)
            case.fake_codex = codex
        return case

    @staticmethod
    def snapshot(case):
        return dict(state=case.work.state_path.read_bytes(), source=source_fingerprint(case.target),
                    calls=list(case.executor.calls), qa=(case.work.directory / 'reports/04-qa.json').read_bytes())

    def contract(self, case, approve=False):
        state = case.work.load()
        review = case.service.prepare_contract(state['expected_fingerprint'], case.contract)
        capacity = case.service.prepare_capacity(state['expected_fingerprint'], review['contract_hash'])
        if approve:
            case.work.approve_extension(capacity['extension_hash'], 'Independent synthetic allowance reviewer')
        return review, capacity

    def repair(self, case):
        review, capacity = self.contract(case, approve=True)
        state = case.service.request_repair(case.work.load()['expected_fingerprint'], review['contract_hash'],
                                            'Independent synthetic source-repair operator')
        return state, review, capacity

    def test_material_blocked_findings_are_actionable_but_missing_evidence_and_low_alone_are_not(self):
        case = self.build()
        before = self.snapshot(case)
        view = QACorrections(case.work).view()
        self.assertTrue(view['findings'])
        self.assertFalse(view['can_request'])  # Original five/one remains finite.
        self.assertEqual(self.snapshot(case), before)
        for finding in ([], [copy.deepcopy(fixture.REPORT['findings'][1])]):
            state = copy.deepcopy(case.work.load())
            state['reports']['qa']['findings'] = finding
            self.assertFalse(QACorrections.applicable(state))
        self.assertTrue(QACorrections.applicable(case.work.load()))

    def test_exact_capacity_review_and_approval_preserve_four_attempts_one_repair_and_scope(self):
        case = self.build()
        original = copy.deepcopy(case.work.load())
        original_report = (case.work.directory / 'reports/04-qa.json').read_bytes()
        review, capacity = self.contract(case)
        proposed = case.work.load()
        self.assertEqual(capacity['proposal']['proposed_limits'], dict(max_invocations=6, fix_limit=2))
        self.assertEqual(capacity['proposal']['used'], dict(max_invocations=4, fix_limit=1))
        self.assertEqual(case.work.effective_limits(proposed), dict(max_invocations=5, fix_limit=1))
        self.assertEqual(proposed['attempts'], original['attempts'])
        self.assertEqual(proposed['fix_rounds'], original['fix_rounds'])
        self.assertEqual(proposed['proposal'], original['proposal'])
        before_wrong = self.snapshot(case)
        with self.assertRaises(WorkError):
            case.work.approve_extension('0' * 64, 'Independent wrong-hash operator')
        self.assertEqual(self.snapshot(case), before_wrong)
        approved = case.work.approve_extension(capacity['extension_hash'], 'Independent exact allowance reviewer')
        self.assertEqual(case.work.effective_limits(approved), dict(max_invocations=6, fix_limit=2))
        self.assertEqual((approved['status'], approved['phase'], approved['fix_rounds']), ('blocked', 'qa', 1))
        self.assertEqual(approved['attempts'], original['attempts'])
        self.assertEqual(approved['approval'], original['approval'])
        self.assertEqual((case.work.directory / 'reports/04-qa.json').read_bytes(), original_report)
        self.assertEqual(len(case.executor.calls), 4)
        self.assertTrue(case.service.view()['can_request_repair'])
        self.assertEqual(review['binding']['criteria'], original['proposal']['acceptance_criteria'])

    def test_no_contract_repair_without_exact_scope_candidate_baseline_toolkit_and_actor(self):
        for variant in ('hash', 'candidate', 'actor', 'baseline', 'toolkit', 'source'):
            with self.subTest(variant=variant):
                case = self.build()
                review, _ = self.contract(case, approve=True)
                candidate, token, actor = case.work.load()['expected_fingerprint'], review['contract_hash'], 'Independent synthetic reviewer'
                if variant == 'hash': token = '0' * 64
                elif variant == 'candidate': candidate = '0' * 64
                elif variant == 'actor': actor = ''
                elif variant == 'baseline':
                    import subprocess
                    subprocess.run(['git', '-C', str(case.target), '-c', 'user.name=Fixture', '-c', 'user.email=fixture@local.invalid',
                                    'commit', '--allow-empty', '-qm', 'Unreviewed baseline movement'], check=True)
                elif variant == 'toolkit':
                    (case.fake_core / DRIVER).write_text('Unreviewed changed toolkit bytes.\n')
                elif variant == 'source':
                    (case.target / 'src/gui.rs').write_text('Unreviewed external source movement.\n')
                before = self.snapshot(case)
                with self.assertRaises(WorkError):
                    case.service.request_repair(candidate, token, actor)
                self.assertEqual(self.snapshot(case), before)
                self.assertEqual(len(case.executor.calls), 4)

    def test_engineer_five_and_frozen_checks_pause_even_without_prior_required_verifier(self):
        case = self.build()
        original = copy.deepcopy(case.work.load())
        self.assertFalse(HostVerification(case.work).required)
        state, _, _ = self.repair(case)
        self.assertEqual((state['status'], state['phase'], state['blocked_kind']), ('blocked', 'qa', 'prerequisite'))
        self.assertEqual((len(state['attempts']), state['fix_rounds']), (5, 2))
        self.assertEqual(case.executor.calls, ['product_lead', 'engineer', 'engineer', 'qa', 'engineer'])
        self.assertTrue(all(item['returncode'] == 0 for item in state['check_results']))
        self.assertEqual(state['proposal']['acceptance_criteria'], original['proposal']['acceptance_criteria'])
        self.assertEqual(state['approval'], original['approval'])
        self.assertFalse(state.get('acceptance'))
        self.assertTrue(case.service.view()['can_prepare_verification'])
        before_roles = list(case.executor.calls)
        state = case.work.resume('A typed explanation is not an observed verifier result.')
        self.assertEqual(case.executor.calls, before_roles)
        self.assertEqual(len(state['attempts']), 5)
        self.assertTrue(case.service.gate(state))

    def test_registration_needs_current_exact_review_and_starts_no_process_or_role(self):
        case = self.build(executable_fixture=True)
        state, _, _ = self.repair(case)
        candidate = state['expected_fingerprint']
        before = self.snapshot(case)
        review = case.service.prepare_verification(candidate)
        self.assertEqual(self.snapshot(case), before)
        self.assertEqual(review['spec']['criteria'], state['proposal']['acceptance_criteria'])
        self.assertEqual(review['spec']['baseline_commit'], case.contract['baseline_commit'])
        self.assertIn('--spec', review['command'])
        for wrong_candidate, wrong_hash, actor in [(candidate, '0' * 64, 'Independent operator'),
                                                   ('0' * 64, review['review_hash'], 'Independent operator'),
                                                   (candidate, review['review_hash'], '')]:
            with self.assertRaises(WorkError):
                case.service.register_verification(wrong_candidate, wrong_hash, actor)
            self.assertEqual(self.snapshot(case), before)
        case.service.register_verification(candidate, review['review_hash'], 'Independent synthetic registration reviewer')
        host = HostVerification(case.work)
        self.assertTrue(host.view()['can_run'])
        self.assertFalse((host.directory / 'journal.json').exists())
        self.assertEqual(self.snapshot(case), before)
        self.assertTrue(case.service.gate(case.work.load()))

    def test_synthetic_native_run_uses_no_role_then_separate_final_qa_uses_only_sixth(self):
        case = self.build(executable_fixture=True)
        state, _, _ = self.repair(case)
        candidate = state['expected_fingerprint']
        review = case.service.prepare_verification(candidate)
        case.service.register_verification(candidate, review['review_hash'], 'Independent synthetic registration reviewer')
        host = HostVerification(case.work)
        recipe = host.view()
        before = self.snapshot(case)
        host.reserve(recipe['recipe_hash'], candidate, 'Independent synthetic host operator')
        result = host.perform()
        self.assertEqual(result['status'], 'passed')
        self.assertEqual(self.snapshot(case), before)
        self.assertEqual(len(case.executor.calls), 5)
        receipt_hash = result['receipt_hash']
        fake_final = dict(verdict='accept', summary='Explicit synthetic final QA, not product verification.', findings=[], blockers=[],
                          acceptance=[dict(criterion=criterion, verdict='pass', evidence='Synthetic authority fixture only.')
                                      for criterion in state['proposal']['acceptance_criteria']])
        case.executor.overrides['qa'] = fake_final
        final = case.work.resume(verification_receipt=receipt_hash)
        self.assertEqual(len(final['attempts']), 6)
        self.assertEqual(final['attempts'][-1]['role'], 'qa')
        self.assertEqual((final['status'], final['fix_rounds']), ('awaiting_acceptance', 2))
        self.assertFalse(final.get('acceptance'))
        self.assertEqual(case.work.effective_limits(final), dict(max_invocations=6, fix_limit=2))

    def test_tampered_host_artifact_cannot_spend_the_reserved_final_qa_call(self):
        case = self.build(executable_fixture=True)
        state, _, _ = self.repair(case)
        candidate = state['expected_fingerprint']
        review = case.service.prepare_verification(candidate)
        case.service.register_verification(candidate, review['review_hash'], 'Independent fixture registration')
        host = HostVerification(case.work)
        recipe = host.view()
        host.reserve(recipe['recipe_hash'], candidate, 'Independent synthetic host operator')
        result = host.perform()
        artifact = host.directory / 'attempts' / result['attempt_id'] / 'synthetic-authority-proof.txt'
        artifact.write_text('Unreviewed mutated observation.\n')
        before = self.snapshot(case)
        with self.assertRaises(WorkError):
            case.work.resume(verification_receipt=result['receipt_hash'])
        self.assertEqual(self.snapshot(case), before)
        self.assertEqual(len(case.executor.calls), 5)

    def test_other_registered_passing_recipe_does_not_replace_exact_native_contract(self):
        case = self.build(executable_fixture=True)
        state, _, _ = self.repair(case)
        candidate = state['expected_fingerprint']
        review = case.service.prepare_verification(candidate)
        case.service.register_verification(candidate, review['review_hash'], 'Independent fixture registration')
        host = HostVerification(case.work)
        files = [dict(source=str(case.fake_core / item['path']), path=Path(item['path']).name)
                 for item in case.contract['toolkit_files']]
        files.append(dict(source=review['spec_path'], path='spec.json'))
        unrelated = dict(schema_version=1, id='unrelated-native-fixture', title='Unrelated synthetic authority recipe',
            description='Core rejection test only; no GUI or product proof.', effects=['Write owned synthetic fixture evidence only.'],
            checks=[dict(id=f'ac-{i:02d}', title=criterion) for i, criterion in enumerate(state['proposal']['acceptance_criteria'], 1)],
            argv=review['command'], files=files, timeout_seconds=30)
        host.register(unrelated, 'Independent unrelated recipe reviewer')
        recipe = host.view()
        host.reserve(recipe['recipe_hash'], candidate, 'Independent unrelated host operator')
        result = host.perform()
        self.assertEqual(result['status'], 'passed')
        final = case.work.resume(verification_receipt=result['receipt_hash'])
        self.assertEqual((final['status'], final['phase']), ('blocked', 'qa'))
        self.assertEqual(len(final['attempts']), 5)
        self.assertEqual(final['fix_rounds'], 2)
        self.assertTrue(case.service.gate(final))
        self.assertFalse(final.get('acceptance'))


    def test_operator_only_toolkit_correction_preserves_history_and_invalidates_unregistered_review(self):
        case=self.build(executable_fixture=True)
        state,contract,_=self.repair(case);candidate=state['expected_fingerprint']
        old_review=case.service.prepare_verification(candidate)
        original_contract=(case.service.directory/'contract.json').read_bytes()
        original=self.snapshot(case)
        (case.fake_core/DRIVER).write_text(HOST_HELPER+'\n# Explicit synthetic schema correction, not product work.\n')
        toolkit=copy.deepcopy(case.contract['toolkit_files'])
        for item in toolkit:
            item['sha256']=hashlib.sha256((case.fake_core/item['path']).read_bytes()).hexdigest()
        with self.assertRaises(WorkError):
            case.service.review_toolkit_correction(candidate,'0'*64,toolkit,'Synthetic fixed-schema correction.','Independent operator')
        self.assertEqual(self.snapshot(case),original)
        correction=case.service.review_toolkit_correction(candidate,contract['contract_hash'],toolkit,'Synthetic fixed-schema correction.','Independent operator')
        self.assertEqual(self.snapshot(case),original)
        self.assertEqual((case.service.directory/'contract.json').read_bytes(),original_contract)
        self.assertTrue(list(case.service.directory.glob('contract-original-*.json')))
        with self.assertRaises(WorkError):
            case.service.register_verification(candidate,old_review['review_hash'],'Independent stale-review operator')
        self.assertFalse((case.work.directory/'verification/recipe.json').exists())
        current=case.service.prepare_verification(candidate)
        self.assertEqual(current['spec']['toolkit_correction_hash'],correction['correction_hash'])
        case.service.register_verification(candidate,current['review_hash'],'Independent exact helper reviewer')
        with self.assertRaises(WorkError):
            case.service.review_toolkit_correction(candidate,contract['contract_hash'],toolkit,'Forbidden post-registration rewrite.','Independent operator')
        self.assertEqual(self.snapshot(case),original)
        self.assertEqual(len(case.executor.calls),5)


if __name__ == '__main__':
    unittest.main()
