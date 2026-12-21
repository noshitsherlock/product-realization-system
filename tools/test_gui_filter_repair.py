#!/usr/bin/env python3
"""Bounded native-filter repair authority; synthetic roles, real owned Git/checks."""
from __future__ import annotations

import copy
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
import test_work_coordinator as fixtures
from delivery.work import WorkError, source_fingerprint, git
from delivery.qa_corrections import QACorrections
from delivery.gui_filter_verification import GuiFilterVerification, DRIVER, BASELINE, TEST_NAME

CRITERIA=[f'AC-{i:02d}: observe fixture criterion {i}.' for i in range(1,11)]
REPORT={'verdict':'blocked','summary':'Observed source findings and missing native evidence.',
    'findings':[{'severity':'medium','description':'The owned preferences source needs bounded input handling.','path':'src/gui/preferences.rs:1'},
                {'severity':'low','description':'The owned preferences source needs filesystem protections.','path':'src/gui/preferences.rs:1'}],
    'acceptance':[{'criterion':criterion,'verdict':'pass' if i<4 else 'blocked',
                   'evidence':'Synthetic observed source finding or missing native evidence.'} for i,criterion in enumerate(CRITERIA)],
    'blockers':['Controlled native GUI evidence is not yet available.']}


class GuiFilterRepairTests(unittest.TestCase):
    def build(self,report=None):
        case=fixtures.CoordinatorTests();case.setUp();self.addCleanup(case.doCleanups)
        (case.target/'src/gui').mkdir(parents=True)
        (case.target/'src/gui.rs').write_text('Synthetic GUI source baseline.\n')
        (case.target/'src/gui/preferences.rs').write_text('baseline\n')
        subprocess.run(['git','-C',str(case.target),'add','.'],check=True)
        subprocess.run(['git','-C',str(case.target),'-c','user.name=Synthetic fixture','-c','user.email=fixture@local.invalid','commit','-qm','Fixture baseline'],check=True)
        case.executor.write_feature=False
        case.executor.overrides['product_lead']=dict(copy.deepcopy(fixtures.LEAD),acceptance_criteria=list(CRITERIA))
        case.executor.overrides['qa']=copy.deepcopy(report or REPORT)
        case.executor.overrides['engineer']=dict(copy.deepcopy(fixtures.ENGINEER),changed_files=['src/gui/preferences.rs'])
        def write_source(request):
            if request.role=='engineer':
                count=case.executor.calls.count('engineer')
                (case.target/'src/gui/preferences.rs').write_text('first-failure' if count==1 else 'insecure' if count==2 else 'secure')
        case.executor.on_role=write_source
        cargo=case.target.parent/'cargo'
        cargo.write_text('#!'+sys.executable+'\nfrom pathlib import Path\nassert Path("src/gui/preferences.rs").read_text()!="first-failure"\nprint("Synthetic approved frozen check passed; no real Cargo")\n')
        cargo.chmod(0o755)
        checks=[[str(cargo),'fmt','--check'],[str(cargo),'clippy','--locked','--offline','--all-targets','--','-D','warnings'],
                [str(cargo),'test','--locked','--offline']]
        initial=case.work.create('Repair and verify owned GUI-filter fixture only.',checks,max_invocations=5,fix_limit=1)
        state=case.work.approve(case.work.scope_digest(initial),'Synthetic scope reviewer')
        self.assertEqual((len(state['attempts']),state['fix_rounds'],state['status'],state['phase']),(4,1,'blocked','qa'))
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup);core=Path(temporary.name).resolve()
        for name in (DRIVER,BASELINE):
            path=core/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('Synthetic fixed toolkit fixture only.\n')
        patch=mock.patch('delivery.gui_filter_verification.CORE',core);patch.start();self.addCleanup(patch.stop)
        case.contract={'schema_version':1,'baseline_commit':git(case.target,'rev-parse','HEAD'),
            'harness_instructions':'Drive owned synthetic controls; no real desktop claim.', 'test_name':TEST_NAME,
            'toolkit_files':[{'path':name,'sha256':hashlib.sha256((core/name).read_bytes()).hexdigest()} for name in (DRIVER,BASELINE)],
            'effects':['Write owned synthetic test evidence; no real GUI, network or process control.']}
        case.service=GuiFilterVerification(case.work);case.fake_core=core
        return case

    def prepare(self,case,approve=True):
        candidate=case.work.load()['expected_fingerprint']
        review=case.service.prepare_contract(candidate,case.contract)
        capacity=case.service.prepare_capacity(candidate,review['contract_hash'])
        if approve:case.work.approve_extension(capacity['extension_hash'],'Synthetic allowance reviewer')
        return candidate,review,capacity

    def test_blocked_material_findings_route_but_evidence_only_and_low_only_do_not(self):
        case=self.build();state=case.work.load()
        self.assertTrue(QACorrections.applicable(state));self.assertTrue(QACorrections(case.work).view()['findings'])
        for findings in ([],[REPORT['findings'][1]]):
            changed=copy.deepcopy(state);changed['reports']['qa']['findings']=findings
            self.assertFalse(QACorrections.applicable(changed))

    def test_exact_capacity_then_engineer_checks_pause_before_any_final_qa(self):
        case=self.build();before=copy.deepcopy(case.work.load());old_qa=(case.work.directory/'reports/04-qa.json').read_bytes()
        candidate,review,pending=self.prepare(case,approve=False)
        proposed=case.work.load();self.assertEqual(case.work.effective_limits(proposed),{'max_invocations':5,'fix_limit':1})
        self.assertEqual(len(proposed['attempts']),4);self.assertEqual(proposed['fix_rounds'],1)
        approved=case.work.approve_extension(pending['extension_hash'],'Synthetic allowance reviewer')
        self.assertEqual(case.work.effective_limits(approved),{'max_invocations':6,'fix_limit':2})
        self.assertEqual((approved['status'],approved['phase'],approved['fix_rounds']),('blocked','qa',1))
        result=case.service.request_repair(candidate,review['contract_hash'],'Synthetic repair operator')
        self.assertEqual((result['status'],result['phase'],result['fix_rounds']),('blocked','qa',2))
        self.assertEqual(case.executor.calls,['product_lead','engineer','engineer','qa','engineer'])
        self.assertTrue(all(c['returncode']==0 for c in result['check_results']))
        self.assertFalse(result.get('acceptance'));self.assertEqual(result['proposal']['acceptance_criteria'],CRITERIA)
        self.assertEqual(result['approval'],before['approval']);self.assertEqual((case.work.directory/'reports/04-qa.json').read_bytes(),old_qa)
        result=case.work.resume('Synthetic explanation cannot replace native proof.')
        self.assertEqual(len(result['attempts']),5);self.assertIn('verification',result['reason'].lower())
        self.assertIn('native_filter_verification',case.executor.prompts[-1][1])
        with case.work.locked():
            state=case.work.load();self.assertIsNone(case.work._execute_role(state,'engineer'))
        self.assertEqual(len(case.executor.calls),5)

    def test_wrong_hash_actor_and_unapproved_limits_refuse_without_calls(self):
        case=self.build();candidate,review,_=self.prepare(case,approve=False);before=case.work.state_path.read_bytes()
        for actor,contract_hash in [('Synthetic operator',review['contract_hash']),('',review['contract_hash']),('Synthetic operator','0'*64)]:
            with self.assertRaises(WorkError):case.service.request_repair(candidate,contract_hash,actor)
            self.assertEqual(case.work.state_path.read_bytes(),before)
        self.assertEqual(len(case.executor.calls),4)

    def test_prepared_contract_blocks_generic_correction_and_resume_before_typed_repair(self):
        case=self.build();candidate,review,pending=self.prepare(case,approve=False)
        correction=QACorrections(case.work).view();before=case.work.state_path.read_bytes()
        self.assertFalse(correction['can_request'])
        with self.assertRaises(WorkError):
            QACorrections(case.work).request(correction['qa_hash'],candidate,'Synthetic generic correction operator')
        with self.assertRaises(WorkError):case.work.resume('A generic explanation cannot bypass the prepared repair.')
        self.assertEqual(case.work.state_path.read_bytes(),before)
        approved=case.work.approve_extension(pending['extension_hash'],'Synthetic allowance reviewer')
        self.assertEqual(len(approved['attempts']),4);self.assertEqual(approved['fix_rounds'],1)

    def test_approved_prepared_contract_still_blocks_generic_routes(self):
        case=self.build();candidate,review,_=self.prepare(case)
        correction=QACorrections(case.work).view();before=case.work.state_path.read_bytes()
        with self.assertRaises(WorkError):QACorrections(case.work).request(correction['qa_hash'],candidate,'Synthetic generic operator')
        self.assertEqual(case.work.state_path.read_bytes(),before)
        with self.assertRaises(WorkError):case.work.resume('Do not spend QA before the typed source repair.')
        self.assertEqual(case.work.state_path.read_bytes(),before);state=case.work.load()
        self.assertEqual(len(state['attempts']),4);self.assertEqual(state['fix_rounds'],1)
        self.assertFalse(state.get('gui_filter_verification_active'))

    def test_toolkit_or_source_drift_invalidates_exact_contract(self):
        case=self.build();candidate,review,_=self.prepare(case)
        path=case.fake_core/DRIVER;data=path.read_bytes();path.write_bytes(data+b'changed')
        with self.assertRaises(WorkError):case.service.request_repair(candidate,review['contract_hash'],'Synthetic operator')
        path.write_bytes(data);(case.target/'src/gui.rs').write_text('external change')
        with self.assertRaises(WorkError):case.service.request_repair(candidate,review['contract_hash'],'Synthetic operator')
        self.assertEqual(len(case.executor.calls),4)

    def test_repair_outside_three_files_blocks_before_checks_or_qa(self):
        case=self.build();candidate,review,_=self.prepare(case);normal=case.executor.on_role
        def outside(request):
            normal(request)
            if request.role=='engineer':(case.target/'unexpected.rs').write_text('outside approved repair files')
        case.executor.on_role=outside;checks=len(case.executor.check_modes)
        result=case.service.request_repair(candidate,review['contract_hash'],'Synthetic operator')
        self.assertEqual(result['blocked_kind'],'integrity');self.assertEqual(len(result['attempts']),5)
        self.assertEqual(len(case.executor.check_modes),checks);self.assertFalse(result.get('acceptance'))

    def test_verifier_review_registration_is_exact_and_starts_no_process_or_qa(self):
        case=self.build();candidate,review,_=self.prepare(case)
        repaired=case.service.request_repair(candidate,review['contract_hash'],'Synthetic operator');candidate=repaired['expected_fingerprint']
        fake_codex=case.target.parent/'codex';fake_codex.write_text('#!/bin/sh\nexit 0\n');fake_codex.chmod(0o755)
        home=(case.target.parent/'fake-home').resolve();(home/'.cargo').mkdir(parents=True)
        before_calls=list(case.executor.calls);before_source=source_fingerprint(case.target)
        with mock.patch('delivery.gui_filter_verification.shutil.which',return_value=str(fake_codex)), mock.patch('delivery.gui_filter_verification.Path.home',return_value=home):
            verification=case.service.prepare_verification(candidate)
            self.assertEqual(verification['spec']['test_name'],TEST_NAME)
            self.assertEqual(verification['spec']['frozen_checks'][0]['returncode'],0)
            self.assertEqual(verification['spec']['original_git'],str(case.work.root.parent))
            with self.assertRaises(WorkError):case.service.register_verification(candidate,'0'*64,'Synthetic operator')
            result=case.service.register_verification(candidate,verification['review_hash'],'Synthetic registration operator')
            self.assertEqual(result['status'],'registered')
            self.assertFalse((case.work.directory/'verification/journal.json').exists())
            self.assertTrue(case.service.gate(case.work.load()))
            with self.assertRaises(WorkError):case.work.resume('A text explanation cannot replace the registered proof.')
        self.assertEqual(case.executor.calls,before_calls);self.assertEqual(source_fingerprint(case.target),before_source)

    def test_completed_and_closed_read_models_do_not_claim_repair_is_blocked(self):
        case=self.build();candidate,review,_=self.prepare(case)
        case.service.request_repair(candidate,review['contract_hash'],'Synthetic operator')
        original=case.work.load();before=case.work.state_path.read_bytes()
        for status in ('awaiting_acceptance','accepted','closed_not_accepted'):
            state=copy.deepcopy(original);state.update(status=status,phase='handoff')
            with mock.patch.object(case.work,'load',return_value=state):view=case.service.view()
            self.assertEqual(view['status'],'historical' if status=='closed_not_accepted' else 'completed')
            self.assertFalse(any(value for key,value in view.items() if key.startswith('can_')))
        self.assertEqual(case.work.state_path.read_bytes(),before)

    def test_running_engineer_source_writes_do_not_show_a_false_integrity_error(self):
        case=self.build();candidate,review,_=self.prepare(case);normal=case.executor.on_role;observed=[]
        def while_writing(request):
            normal(request)
            if request.role=='engineer':
                view=case.service.view();observed.append(view)
                self.assertEqual(view['status'],'repair_running',view)
                self.assertNotIn('changed outside',view.get('reason') or '')
                self.assertFalse(any(value for key,value in view.items() if key.startswith('can_')))
        case.executor.on_role=while_writing
        result=case.service.request_repair(candidate,review['contract_hash'],'Synthetic operator')
        self.assertEqual(len(observed),1);self.assertEqual((result['status'],result['phase']),('blocked','qa'))

    def test_reviewed_toolkit_correction_preserves_original_contract_and_invalidates_old_helper_review(self):
        case=self.build();candidate,contract,_=self.prepare(case)
        repaired=case.service.request_repair(candidate,contract['contract_hash'],'Synthetic operator');candidate=repaired['expected_fingerprint']
        fake_codex=case.target.parent/'codex';fake_codex.write_text('#!/bin/sh\nexit 0\n');fake_codex.chmod(0o755)
        home=(case.target.parent/'fake-home').resolve();(home/'.cargo').mkdir(parents=True)
        original=(case.service.directory/'contract.json').read_bytes();before=case.work.state_path.read_bytes();source=source_fingerprint(case.target)
        with mock.patch('delivery.gui_filter_verification.shutil.which',return_value=str(fake_codex)), mock.patch('delivery.gui_filter_verification.Path.home',return_value=home):
            old_review=case.service.prepare_verification(candidate)
            for name in (DRIVER,BASELINE):(case.fake_core/name).write_text('Synthetic corrected fixed helper bytes.\n')
            toolkit=[{'path':name,'sha256':hashlib.sha256((case.fake_core/name).read_bytes()).hexdigest()} for name in (DRIVER,BASELINE)]
            for value,sha,files in [('0'*64,contract['contract_hash'],toolkit),(candidate,'0'*64,toolkit),
                                   (candidate,contract['contract_hash'],case.contract['toolkit_files'])]:
                with self.assertRaises(WorkError):case.service.review_toolkit_correction(value,sha,files,'Correct the owned fixed-schema fixture.','Synthetic operator')
                self.assertEqual(case.work.state_path.read_bytes(),before)
            correction=case.service.review_toolkit_correction(candidate,contract['contract_hash'],toolkit,
                'Correct the driver inventory schema and align the baseline controlled snapshot.','Synthetic reviewed-helper operator')
            self.assertEqual((case.service.directory/'contract.json').read_bytes(),original)
            self.assertTrue(list(case.service.directory.glob('contract-original-*.json')))
            self.assertTrue(list(case.service.directory.glob('verification-review-*.json')))
            self.assertEqual(case.work.state_path.read_bytes(),before);self.assertEqual(source_fingerprint(case.target),source)
            self.assertEqual(case.service.context(case.work.load())['contract_hash'],contract['contract_hash'])
            with self.assertRaises(WorkError):case.service.register_verification(candidate,old_review['review_hash'],'Synthetic operator')
            self.assertFalse((case.work.directory/'verification/recipe.json').exists())
            current=case.service.prepare_verification(candidate)
            self.assertEqual(current['spec']['toolkit_correction_hash'],correction['correction_hash'])
            self.assertEqual(current['spec']['contract']['toolkit_files'],toolkit)
            case.service.register_verification(candidate,current['review_hash'],'Synthetic registration operator')
            with self.assertRaises(WorkError):case.service.review_toolkit_correction(candidate,contract['contract_hash'],toolkit,'Too late after registration.','Synthetic operator')
        self.assertEqual(case.executor.calls,['product_lead','engineer','engineer','qa','engineer'])

    def test_toolkit_correction_cannot_authorize_unreviewed_later_helper_bytes(self):
        case=self.build();candidate,contract,_=self.prepare(case)
        repaired=case.service.request_repair(candidate,contract['contract_hash'],'Synthetic operator');candidate=repaired['expected_fingerprint']
        (case.fake_core/DRIVER).write_text('Synthetic reviewed helper correction.\n')
        toolkit=[{'path':name,'sha256':hashlib.sha256((case.fake_core/name).read_bytes()).hexdigest()} for name in (DRIVER,BASELINE)]
        case.service.review_toolkit_correction(candidate,contract['contract_hash'],toolkit,'Correct the fixed owned helper schema.','Synthetic operator')
        (case.fake_core/DRIVER).write_text('Unreviewed subsequent helper changes.\n')
        with self.assertRaises(WorkError):case.service.context(case.work.load())
        self.assertEqual(len(case.executor.calls),5)


if __name__=='__main__':unittest.main()
