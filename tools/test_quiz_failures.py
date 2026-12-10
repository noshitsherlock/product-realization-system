#!/usr/bin/env python3
"""Failed-quiz review contracts using synthetic reports and owned subprocesses."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from delivery.host_verification import HostVerification
from delivery.quiz_failures import QuizFailures
from delivery.work import WorkError
import test_work_coordinator as fixtures

CRITERIA = ['AC-01. Observe the synthetic join fixture.', 'AC-09. Observe the synthetic display fixture.']
QA = {'verdict': 'changes_requested', 'summary': 'Synthetic failure needs source review.',
      'findings': [{'severity': 'medium', 'path': 'feature.txt', 'description': 'The synthetic feature failed its recorded observation.'}],
      'acceptance': [{'criterion': item, 'verdict': 'blocked', 'evidence': 'Actual fixture observation is pending.'} for item in CRITERIA],
      'blockers': ['Synthetic technical observations are missing.']}
HELPER = '''import json,subprocess,sys
from pathlib import Path
out=Path(sys.argv[1]);candidate=sys.argv[2];mode=sys.argv[3]
child=subprocess.run([sys.executable,'-c','pass'],timeout=3)
observations=[{'id':'synthetic-case','status':'failed','evidence':'Synthetic assertion failed after actual child cleanup.'},
 {'id':'browser-integrity','status':'passed','evidence':'Synthetic protocol fixture; no real browser/product claim.'}]
machine={'observations':observations,'source_candidate':candidate,'source_unchanged':True,
 'failure_kind':'observed_assertions','cleanup_verified':child.returncode==0,'owned_children_stopped':1,'cleanup_errors':[]}
if mode=='setup':machine['failure_kind']='setup_or_incomplete'
if mode=='cleanup':machine['cleanup_verified']=False
(out/'quiz-observations.json').write_text(json.dumps(machine))
(out/'proof.txt').write_text('Actual owned synthetic child exited; this is not Jul-quiz product evidence.')
report={'status':'failed','summary':'Synthetic failed-verifier contract fixture.','observations':observations,
'artifacts':[{'path':'quiz-observations.json','description':'Synthetic protocol metadata'}, {'path':'proof.txt','description':'Owned child fixture outcome'}]}
(out/'report.json').write_text(json.dumps(report))
'''


class QuizFailureTests(unittest.TestCase):
    def build(self, maximum=7, mode='assertion'):
        case = fixtures.CoordinatorTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.executor.overrides['product_lead'] = dict(copy.deepcopy(fixtures.LEAD), acceptance_criteria=list(CRITERIA))
        case.executor.overrides['qa'] = copy.deepcopy(QA)
        case.work.create('Synthetic scope for failed-verifier review only.',
                         [[sys.executable, '-c', "from pathlib import Path; assert Path('feature.txt').exists()"]], max_invocations=maximum)
        state = case.work.load()
        case.work.approve(case.work.scope_digest(state), 'Fixture scope operator')
        state = case.work.load()
        helper = (case.target.parent / 'failed-helper.py').resolve()
        helper.write_text(HELPER)
        host = HostVerification(case.work)
        recipe = host.register({'schema_version': 1, 'id': 'jul-quiz-browser-v1', 'title': 'Synthetic quiz failure',
            'description': 'Synthetic contract only; actual child lifecycle, no real product/browser evidence.',
            'effects': ['Run one owned disposable subprocess and write synthetic observations.'],
            'checks': [{'id': 'synthetic-case', 'title': 'Synthetic assertion'}, {'id': 'browser-integrity', 'title': 'Synthetic isolation record'}],
            'argv': [sys.executable, '{recipe_root}/helper.py', '{output}', state['expected_fingerprint'], mode],
            'files': [{'source': str(helper), 'path': 'helper.py'}], 'timeout_seconds': 10}, 'Fixture verifier operator')
        # The candidate is the post-engineer source, not the pre-approval copy.
        if recipe['candidate'] != recipe['argv'][3]:
            raise AssertionError('Fixture candidate binding mismatch')
        host.reserve(recipe['recipe_hash'], recipe['candidate'], 'Fixture verifier operator')
        result = host.perform()
        self.assertEqual(result['status'], 'failed', result)
        return case, host

    def test_exact_failure_review_is_read_only_until_one_separate_qa(self):
        case, host = self.build()
        failures = QuizFailures(case.work)
        before, calls = case.work.state_path.read_bytes(), list(case.executor.calls)
        view = failures.view()
        self.assertTrue(view['can_review'], view)
        self.assertEqual(case.work.state_path.read_bytes(), before)
        self.assertEqual(case.executor.calls, calls)
        state = failures.review(view['failure_hash'], view['candidate'], 'Fixture failed-check reviewer')
        self.assertEqual(case.executor.calls, calls + ['qa'])
        self.assertEqual((state['status'], state['phase']), ('blocked', 'qa'))
        self.assertFalse(state.get('acceptance'))
        self.assertTrue(any(event['event'] == 'quiz.failure_review_requested' and event['detail']['actor'] == 'Fixture failed-check reviewer' for event in state['events']))
        frozen = case.work.state_path.read_bytes()
        with self.assertRaises(WorkError):
            failures.review(view['failure_hash'], view['candidate'], 'Fixture replay')
        self.assertEqual(case.work.state_path.read_bytes(), frozen)

    def test_model_accept_cannot_convert_failed_observations_into_handoff(self):
        case, host = self.build()
        case.executor.overrides['qa'] = {'verdict': 'accept', 'summary': 'Synthetic false accept.', 'findings': [], 'blockers': [],
            'acceptance': [{'criterion': item, 'verdict': 'pass', 'evidence': 'Synthetic reviewer claim.'} for item in CRITERIA]}
        view = QuizFailures(case.work).view()
        calls = list(case.executor.calls)
        state = QuizFailures(case.work).review(view['failure_hash'], view['candidate'], 'Fixture reviewer')
        self.assertEqual(case.executor.calls, calls + ['qa'])
        self.assertEqual(state['status'], 'blocked')
        self.assertIn('cannot authorize handoff', state['reason'])
        self.assertFalse(state.get('acceptance'))

    def test_actor_source_and_artifact_tampering_refuse_before_a_call(self):
        case, host = self.build()
        failures = QuizFailures(case.work)
        view = failures.view()
        calls = list(case.executor.calls)
        before = case.work.state_path.read_bytes()
        for actor in ['', 'bad\nactor']:
            with self.assertRaises(WorkError):
                failures.review(view['failure_hash'], view['candidate'], actor)
        with self.assertRaises(WorkError):
            failures.review('0' * 64, view['candidate'], 'Fixture operator')
        self.assertEqual(case.work.state_path.read_bytes(), before)
        journal = host._read_json(host.directory / 'journal.json')
        (host._attempt(journal['attempt_id']) / 'proof.txt').write_text('Altered proof')
        self.assertFalse(failures.view()['can_review'])
        with self.assertRaises(WorkError):
            failures.review(view['failure_hash'], view['candidate'], 'Fixture operator')
        self.assertEqual(case.executor.calls, calls)

    def test_setup_or_unclean_failures_cannot_be_sent_as_observed_assertions(self):
        for mode in ['setup', 'cleanup']:
            with self.subTest(mode=mode):
                case, host = self.build(mode=mode)
                self.assertFalse(QuizFailures(case.work).view()['can_review'])
                self.assertEqual(len(case.executor.calls), 3)


if __name__ == '__main__':
    unittest.main()
