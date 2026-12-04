#!/usr/bin/env python3
"""Independent PR26 regression checks: saved contracts and nonaccepting retirement."""
from pathlib import Path
import copy
import json
import sys
import unittest
from unittest import mock
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
import test_browser_verification as browser_fixtures
import test_run_closure as closure_fixtures
from delivery.browser_verification import validate_plan
from delivery.work import WorkError,digest,source_fingerprint


class SavedBrowserContractTests(unittest.TestCase):
    def setUp(self):
        self.fixture=browser_fixtures.BrowserPlanTests();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.fixture.prepare()
        self.browser=self.fixture.browser
    def save_historical_plan(self,plan):
        # Simulate a genuinely valid older saved contract, not a new planner reply.
        validate_plan(plan)
        record=json.loads(self.browser.path.read_text())
        record['binding']['plan']=plan;record['plan_hash']=digest(record['binding'])
        self.browser.path.write_text(json.dumps(record))
        self.assertEqual(self.browser._record()['binding']['plan'],plan)
    def test_saved_v1_and_v2_contracts_are_not_falsely_reported_as_failed_new_plans(self):
        for version in (1,2):
            plan=copy.deepcopy(browser_fixtures.PLAN);plan['schema_version']=version
            if version==1:plan.pop('coverage')
            self.save_historical_plan(plan)
            before=self.fixture.work.state_path.read_bytes();calls=list(self.fixture.executor.calls)
            with self.subTest(version=version):
                view=self.browser.view()
                self.assertEqual(view['status'],'review');self.assertTrue(view['can_review'])
                self.assertFalse(view.get('plan_problem'),view.get('plan_problem'))
                self.assertFalse(view.get('already_failed'))
                self.assertEqual(self.fixture.work.state_path.read_bytes(),before)
                self.assertEqual(self.fixture.executor.calls,calls)
    def test_previously_saved_timed_v3_plan_does_not_acquire_new_generation_failure(self):
        plan=copy.deepcopy(browser_fixtures.PLAN)
        plan['cases'][0]['steps']=[browser_fixtures.step('clock_install'),browser_fixtures.step('visit',path='/'),
            browser_fixtures.step('clock_advance',count=1000),browser_fixtures.step('assert_visible',target={'by':'role','role':'heading','name':'Notes'})]
        self.save_historical_plan(plan)
        with self.assertRaises(WorkError):validate_plan(plan,generating=True)
        view=self.browser.view();self.assertEqual(view['status'],'review');self.assertTrue(view['can_review'])
        self.assertFalse(view.get('plan_problem'),view.get('plan_problem'));self.assertFalse(view.get('already_failed'))
    def test_consumed_failure_reader_requires_matching_bounded_evidence_records(self):
        record=self.browser._record();candidate=record['binding']['candidate'];plan_hash=record['plan_hash']
        report={'status':'failed','summary':'Synthetic reader contract; no native execution'}
        proof={'candidate':candidate,'plan_hash':plan_hash,'report':report,'report_hash':digest(report)}
        identity=digest(proof);proof_path=self.browser.directory/('failure-'+identity+'.json')
        marker_path=self.browser.directory/('failure-'+identity+'.consumed.json')
        marker={'failure_hash':identity,'candidate':candidate,'qa_attempt':4}
        proof_path.write_text(json.dumps(proof));marker_path.write_text(json.dumps(marker))
        self.assertEqual(self.browser.view()['already_failed'],1)
        variants=[([],proof),(marker,[]),(dict(marker,failure_hash='0'*64),proof),
                  (dict(marker,candidate='0'*64),proof),(dict(marker,qa_attempt=0),proof),
                  (marker,dict(proof,extra='Changed digest')),
                  (marker,dict(proof,report_hash='0'*64))]
        for bad_marker,bad_proof in variants:
            with self.subTest(marker=bad_marker,proof=bad_proof):
                marker_path.write_text(json.dumps(bad_marker));proof_path.write_text(json.dumps(bad_proof))
                view=self.browser.view();self.assertEqual(view['status'],'review')
                self.assertEqual(view['already_failed'],0)
        proof_path.write_text(json.dumps(proof));marker_path.write_text(json.dumps(marker))
        self.assertEqual(self.browser.view()['already_failed'],1)
    def test_invalid_frozen_runtime_contract_still_blocks_even_without_generation_revalidation(self):
        record=json.loads(self.browser.path.read_text());record['binding']['plan']['cases'][0]['steps'][0]['action']='evaluate'
        record['plan_hash']=digest(record['binding']);self.browser.path.write_text(json.dumps(record))
        view=self.browser.view();self.assertEqual(view['status'],'failed');self.assertFalse(view['can_review'])


class RetirementSafetyTests(unittest.TestCase):
    def setUp(self):
        self.fixture=closure_fixtures.ClosureSurfaceTests();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.state=self.fixture.blocked_with_capacity();self.work=self.fixture.work
    def test_retirement_cannot_close_under_reserved_or_running_host_verification(self):
        directory=self.work.directory/'verification';directory.mkdir(exist_ok=True)
        before=self.work.state_path.read_bytes();source=source_fingerprint(self.fixture.target);calls=list(self.fixture.executor.calls)
        for status in ('reserved','running'):
            (directory/'journal.json').write_text(json.dumps({'status':status}))
            with self.subTest(status=status),self.assertRaisesRegex(WorkError,'host verification'):
                self.work.retire(self.state['expected_fingerprint'],'Synthetic operator','No longer needed')
            self.assertEqual(self.work.state_path.read_bytes(),before);self.assertEqual(source_fingerprint(self.fixture.target),source)
            self.assertEqual(self.fixture.executor.calls,calls)
    def test_retirement_preserves_original_unaccepted_evidence_after_source_drift(self):
        before=copy.deepcopy(self.state);calls=list(self.fixture.executor.calls)
        (self.fixture.target/'unrelated-user-file.txt').write_text('Preserve unadopted user work\n')
        source=source_fingerprint(self.fixture.target)
        result=self.work.retire(before['expected_fingerprint'],'Synthetic operator','Superseded after source drift')
        self.assertEqual(result['status'],'closed_not_accepted');self.assertEqual(result['closure']['binding']['trigger'],'retired')
        for key in ('expected_fingerprint','definition','proposal','reports','attempts','check_results','fix_rounds','approval'):
            self.assertEqual(result.get(key),before.get(key))
        self.assertFalse(result.get('acceptance'));self.assertEqual(source_fingerprint(self.fixture.target),source)
        self.assertEqual((self.fixture.target/'unrelated-user-file.txt').read_text(),'Preserve unadopted user work\n')
        self.assertEqual(self.fixture.executor.calls,calls)
        with self.assertRaises(WorkError):self.work.resume('Retired work must not resume')


class BrowserCaseOutcomeTests(unittest.TestCase):
    def test_case_that_passed_both_viewports_survives_later_case_failure(self):
        from adapters.web.runner import case_status,case_evidence
        views=[{'name':'narrow','results':{'early':{'status':'passed'},'later':{'status':'passed'}}},
               {'name':'desktop','results':{'early':{'status':'passed'},'later':{'status':'failed','error':'Observed later assertion failure'}}}]
        self.assertEqual(case_status('early',views),'passed')
        self.assertTrue(case_evidence('early',views,True,status='passed').startswith('semantic=passed'))
        self.assertEqual(case_status('later',views),'failed')
        evidence=case_evidence('later',views,False,status='failed')
        self.assertIn('desktop failed: Observed later assertion failure',evidence)
    def test_not_run_and_single_viewport_are_blocked_not_observed_failures(self):
        from adapters.web.runner import case_status,case_evidence
        views=[{'name':'narrow','results':{'first':{'status':'passed'}}},
               {'name':'desktop','results':{'first':{'status':'failed','error':'First case failed'}}}]
        self.assertEqual(case_status('never-run',views),'blocked')
        self.assertIn('not run',case_evidence('never-run',views,False,status='blocked'))
        self.assertEqual(case_status('first',[views[0]]),'blocked')
        self.assertIn('narrow only',case_evidence('first',[views[0]],False,status='blocked'))
    def test_integrity_or_cleanup_failure_blocks_otherwise_passed_case(self):
        from adapters.web.runner import case_status
        views=[{'name':'narrow','results':{'case':{'status':'passed'}}},
               {'name':'desktop','results':{'case':{'status':'passed'}}}]
        self.assertEqual(case_status('case',views,trustworthy=False),'blocked')


class ScannerRootTests(unittest.TestCase):
    def test_scanner_exclusions_do_not_skip_a_checkout_beneath_git_metadata(self):
        from tools import check_containment, check_identity
        root = Path('/tmp/scanner-fixture/.git/checkout')
        for scanner in (check_containment, check_identity):
            with self.subTest(scanner=scanner.__name__), mock.patch.object(scanner, 'ROOT', root):
                self.assertFalse(scanner.is_vendored(root/'delivery/work.py'))
                self.assertTrue(scanner.is_vendored(root/'.git/config'))
                self.assertTrue(scanner.is_vendored(root/'.venv/lib/dependency.py'))


if __name__=='__main__':unittest.main()
