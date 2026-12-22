#!/usr/bin/env python3
"""Independent reviewed-continuation guards; real owned subprocess evidence.

Roles and observations are explicitly synthetic. These tests establish factory
authority/dispatch behavior, not a native GUI or product/provider integration.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]

from delivery.automatic_continuation import AutomaticContinuation
from delivery.host_verification import HostVerification
from delivery.work import WorkError, source_fingerprint
import test_host_verification as host_fixture
import test_work_coordinator as coordinator_fixture

HELPER = '''import json,sys
from pathlib import Path
out=Path(sys.argv[1])
(out/'proof.txt').write_text('Synthetic independent continuation observation; not product GUI evidence.\\n')
(out/'report.json').write_text(json.dumps({'status':'passed','summary':'Synthetic owned subprocess passed.',
 'observations':[{'id':'native-case','status':'passed','evidence':'Actual owned proof file, explicitly synthetic.'}],
 'artifacts':[{'path':'proof.txt','description':'Synthetic continuation authority proof.'}]}))
'''


class AutomaticIndependent(unittest.TestCase):
    def build(self, recipe=True):
        case = host_fixture.HostVerificationTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.helper.write_text(HELPER)
        if recipe:
            self.register(case)
        case.automatic = AutomaticContinuation(case.work, session='independent-launch', active=lambda: True)
        return case

    def register(self, case, title='Synthetic independent continuation verifier'):
        return case.host.register({'schema_version':1,'id':'gui-filter-preferences-v1','title':title,
            'description':'Synthetic real subprocess for continuation authority; no native app tested.',
            'effects':['Write an owned synthetic observation file.'],
            'checks':[{'id':'native-case','title':'Observe the synthetic owned fixture.'}],
            'argv':[sys.executable,'{recipe_root}/helper.py','{output}'],
            'files':[{'source':str(case.helper),'path':'helper.py'}],'timeout_seconds':10},
            'Independent synthetic registration reviewer')

    def snapshot(self, case):
        return {'state':case.work.state_path.read_bytes(),'calls':list(case.executor.calls),
                'source':source_fingerprint(case.target)}

    def reserve(self, case):
        candidate = case.work.load()['expected_fingerprint']
        review = case.automatic.prepare(candidate)
        journal = case.automatic.reserve(candidate, review['review_hash'], 'Independent automatic reviewer', True)
        return review,journal

    def test_exact_consent_and_review_are_required_before_any_dispatch(self):
        case = self.build()
        before = self.snapshot(case)
        candidate = case.work.load()['expected_fingerprint']
        review = case.automatic.prepare(candidate)
        self.assertEqual(self.snapshot(case), before)
        self.assertEqual(review['binding']['operation'], 'verify_then_qa')
        for actor,confirmed,source,review_hash in [
            ('',True,candidate,review['review_hash']),
            ('Reviewer',False,candidate,review['review_hash']),
            ('Reviewer','true',candidate,review['review_hash']),
            ('Reviewer',True,'0'*64,review['review_hash']),
            ('Reviewer',True,candidate,'0'*64),
        ]:
            with self.subTest(actor=actor,confirmed=confirmed,source=source):
                with self.assertRaises(WorkError):
                    case.automatic.reserve(source,review_hash,actor,confirmed)
        self.assertEqual(self.snapshot(case), before)
        self.assertFalse((case.host.directory/'journal.json').exists())
        self.assertFalse((case.automatic.directory/'journal.json').exists())

    def test_one_explicit_start_runs_exact_verifier_then_one_qa_and_never_accepts(self):
        case = self.build()
        before = self.snapshot(case)
        _,journal = self.reserve(case)
        self.assertEqual(self.snapshot(case), before)
        self.assertFalse((case.host.directory/'journal.json').exists())
        case.executor.overrides.pop('qa')
        result = case.automatic.perform()
        self.assertEqual(result['status'], 'completed', result)
        state = case.work.load()
        self.assertEqual(state['status'], 'awaiting_acceptance')
        self.assertIsNone(state.get('acceptance'))
        self.assertEqual(case.executor.calls, before['calls']+['qa'])
        self.assertEqual(state['fix_rounds'], json.loads(before['state'])['fix_rounds'])
        self.assertEqual(state.get('extensions', []), json.loads(before['state']).get('extensions', []))
        self.assertEqual(source_fingerprint(case.target), before['source'])
        self.assertTrue(case.host.view()['configured'])
        saved = (case.automatic.directory/'journal.json').read_bytes()
        with self.assertRaises(WorkError):
            case.automatic.perform()
        self.assertEqual((case.automatic.directory/'journal.json').read_bytes(), saved)
        self.assertEqual(case.executor.calls, before['calls']+['qa'])
        self.assertEqual(result['id'], journal['id'])

    def test_changed_source_or_registered_helper_refuses_the_saved_review(self):
        for change in ('source','recipe'):
            with self.subTest(change=change):
                case = self.build()
                candidate = case.work.load()['expected_fingerprint']
                review = case.automatic.prepare(candidate)
                if change == 'source':
                    (case.target/'README.md').write_text('An independently changed fixture source.\n')
                else:
                    self.register(case,title='Different reviewed helper identity')
                calls = list(case.executor.calls)
                with self.assertRaises(WorkError):
                    case.automatic.reserve(candidate,review['review_hash'],'Independent reviewer',True)
                self.assertEqual(case.executor.calls,calls)
                self.assertFalse((case.host.directory/'journal.json').exists())

    def test_missing_or_interactive_recipe_cannot_gain_execution_authority(self):
        case = self.build(recipe=False)
        candidate = case.work.load()['expected_fingerprint']
        before = self.snapshot(case)
        with self.assertRaises(WorkError):
            case.automatic.prepare(candidate)
        case.host.register({'schema_version':1,'id':'native-manual-observation-v1','title':'Manual user observation',
            'description':'A deliberately unsupported human-input fixture.', 'effects':['Synthetic fixture.'],
            'checks':[{'id':'native-case','title':'Observe fixture'}],
            'argv':[sys.executable,'{recipe_root}/helper.py','{output}'],
            'files':[{'source':str(case.helper),'path':'helper.py'}],'timeout_seconds':10},'Synthetic reviewer')
        with self.assertRaises(WorkError):
            case.automatic.prepare(candidate)
        self.assertEqual(self.snapshot(case), before)
        self.assertFalse((case.host.directory/'journal.json').exists())

    def test_stop_after_verification_preserves_receipt_without_dispatching_qa(self):
        case = self.build()
        before = self.snapshot(case)
        _,journal = self.reserve(case)
        original = HostVerification.perform
        def finish_current_operation(host):
            result = original(host)
            case.automatic.pause(journal['id'],'Independent stop requester')
            return result
        with mock.patch.object(HostVerification,'perform',finish_current_operation):
            result = case.automatic.perform()
        self.assertEqual(result['status'],'paused',result)
        self.assertEqual(self.snapshot(case),before)
        self.assertTrue(case.host.view()['can_continue'])
        self.assertIn('QA',result['reason'])

    def test_restart_and_duplicate_reservations_cannot_replay_work(self):
        case = self.build()
        before = self.snapshot(case)
        review,journal = self.reserve(case)
        with self.assertRaises(WorkError):
            case.automatic.reserve(before_candidate := case.work.load()['expected_fingerprint'],review['review_hash'],'Another reviewer',True)
        restarted = AutomaticContinuation(case.work, session='independent-next-launch', active=lambda:False)
        view = restarted.view()
        self.assertEqual(view['status'],'interrupted')
        with self.assertRaises(WorkError):
            restarted.perform()
        self.assertEqual(self.snapshot(case),before)
        self.assertFalse((case.host.directory/'journal.json').exists())
        # A fresh explicit review may be prepared, but merely rendering one
        # neither resumes the saved reservation nor changes its identity.
        self.assertEqual(case.automatic._record('journal.json')['id'],journal['id'])

    def test_changed_checkpoint_after_helper_pauses_before_any_qa(self):
        case=self.build()
        before=self.snapshot(case)
        self.reserve(case)
        original=HostVerification.perform
        def finish_with_external_checkpoint(host):
            result=original(host)
            with case.work.locked():
                state=case.work.load()
                case.work.save(state,'independent.fixture_checkpoint',{'notice':'A separate operator checkpoint occurred.'})
            return result
        with mock.patch.object(HostVerification,'perform',finish_with_external_checkpoint):
            result=case.automatic.perform()
        self.assertIn(result['status'],{'failed','paused'})
        self.assertEqual(case.executor.calls,before['calls'])
        self.assertEqual(source_fingerprint(case.target),before['source'])
        self.assertIsNone(case.work.load().get('acceptance'))
        self.assertFalse(case.host.view()['can_continue'])
        self.assertEqual(len(list((case.host.directory/'attempts').iterdir())),1)
        self.assertTrue(any((case.host.directory/'attempts').rglob('receipt.json')))


if __name__ == '__main__':
    unittest.main()
