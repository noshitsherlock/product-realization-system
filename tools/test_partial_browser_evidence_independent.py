#!/usr/bin/env python3
"""Independent partial-evidence gate contracts on explicit preverified-view fixtures.

These unit inputs exercise eligibility, never fabricate or save a real receipt.
Actual receipt integrity is separately exercised by owned managed-recipe tests.
"""
from __future__ import annotations
import copy,json,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from delivery.qa_evidence import gate,checkpoint,snapshot,_semantic_browser
from delivery.work import WorkError
import test_partial_browser_evidence as managed_fixture
from delivery.work import digest
CRITERION='Native controls and narrow layout are observable.'

class PartialEvidenceIndependent(unittest.TestCase):
    def build(self):
        candidate='c'*64;definition='d'*64;receipt='r'*64
        state={'expected_fingerprint':candidate,'definition_digest':definition,'host_verification_receipt':receipt}
        prior={'candidate':candidate,'key':'old','by_criterion':{CRITERION:'old-semantic'},'blocked_criteria':[CRITERION],'browser_observation_fingerprints':{CRITERION:'prior-facts'}}
        state['qa_evidence_checkpoint']=prior
        evidence={'candidate':candidate,'key':'new','has_host':True,'has_mapping':True,'coverage':[{'criterion':CRITERION,'status':'partial','case_ids':['keyboard'],'reason':'The plan does not itself assert every native-control or focus requirement.'}],'by_criterion':{CRITERION:'new-semantic'},'browser_observation_fingerprints':{CRITERION:'new-facts'},'verified_browser_observations':{CRITERION:{'candidate':candidate,'definition_digest':definition,'receipt_hash':receipt,'fingerprint':'new-facts','viewports':['desktop','narrow'],'case_ids':['keyboard']}}}
        return state,evidence
    def test_new_bound_partial_observations_only_permit_assessment_once(self):
        state,evidence=self.build();before=copy.deepcopy((state,evidence));self.assertIsNone(gate(state,evidence));self.assertEqual((state,evidence),before)
        self.assertEqual(evidence['coverage'][0]['status'],'partial');self.assertIn('does not itself assert',evidence['coverage'][0]['reason'])
        state['qa_evidence_checkpoint']=checkpoint(evidence,{'acceptance':[{'criterion':CRITERION,'verdict':'blocked'}]})
        repeated=copy.deepcopy(evidence);repeated['key']='receipt-and-time-changed';repeated['by_criterion'][CRITERION]='volatile-fields-changed'
        self.assertIsNotNone(gate(state,repeated))
        changed=copy.deepcopy(repeated);changed['browser_observation_fingerprints'][CRITERION]='actually-different-measured-facts';changed['verified_browser_observations'][CRITERION]['fingerprint']='actually-different-measured-facts'
        self.assertIsNone(gate(state,changed));self.assertEqual(changed['coverage'][0]['status'],'partial')
    def test_missing_unmapped_stale_or_mismatched_proof_is_not_new_evidence(self):
        mutations=[lambda s,e:e.pop('verified_browser_observations'),lambda s,e:e.pop('browser_observation_fingerprints'),lambda s,e:e['coverage'][0].update(case_ids=[],status='not_covered'),lambda s,e:e['coverage'][0].update(status='unknown'),lambda s,e:e['verified_browser_observations'][CRITERION].update(candidate='x'*64),lambda s,e:e['verified_browser_observations'][CRITERION].update(definition_digest='x'*64),lambda s,e:e['verified_browser_observations'][CRITERION].update(receipt_hash='x'*64),lambda s,e:e['verified_browser_observations'][CRITERION].update(fingerprint='different'),lambda s,e:e['verified_browser_observations'][CRITERION].update(case_ids=['unmapped']),lambda s,e:e['verified_browser_observations'][CRITERION].update(viewports=['desktop']),lambda s,e:s.update(host_verification_receipt=None)]
        for number,change in enumerate(mutations):
            with self.subTest(case=number):
                state,evidence=self.build();change(state,evidence);before=copy.deepcopy((state,evidence));self.assertIsNotNone(gate(state,evidence));self.assertEqual((state,evidence),before)
    def test_capture_provenance_changes_do_not_change_semantic_facts(self):
        first={'status':'passed','steps':[{'action':'press','key':'Tab','status':'passed','url':'http://127.0.0.1:12345/','elapsed_ms':1,'screenshot':'/tmp/first.png'}],'metrics':{'viewport_width':320,'scroll_width':320,'focus':[{'tag':'BUTTON','label':'Increment','focus_visible':True,'timestamp':1,'path':'/tmp/a','receipt_hash':'a'}]},'attempt_id':'one','recorded_at':'yesterday'}
        second=copy.deepcopy(first);second.update(attempt_id='two',recorded_at='today');second['steps'][0].update(url='http://127.0.0.1:54321/',elapsed_ms=999,screenshot='/tmp/second.png');second['metrics']['focus'][0].update(timestamp=100,path='/private/tmp/b',receipt_hash='b')
        self.assertEqual(digest(_semantic_browser(first)),digest(_semantic_browser(second)))
        second['metrics']['focus'][0]['focus_visible']=False
        self.assertNotEqual(digest(_semantic_browser(first)),digest(_semantic_browser(second)))
    def test_negative_measurements_are_facts_not_automatic_criterion_success(self):
        state,evidence=self.build();evidence['verified_browser_observations'][CRITERION]['fingerprint']='new-negative-focus-fact';evidence['browser_observation_fingerprints'][CRITERION]='new-negative-focus-fact'
        self.assertIsNone(gate(state,evidence));self.assertEqual(evidence['coverage'][0]['status'],'partial');self.assertNotIn('acceptance',evidence)

    def managed(self):
        helper=managed_fixture.PartialBrowserEvidenceTests();helper.setUp();self.addCleanup(helper.doCleanups);return helper
    def test_hash_verified_managed_partial_receipts_allow_one_assessment_and_reject_legacy_replay(self):
        h=self.managed();old=h.baseline();calls=list(h.executor.calls)
        state,evidence=h.capture(old);before=h.work.state_path.read_bytes()
        self.assertIsNone(gate(state,evidence));self.assertEqual(h.work.state_path.read_bytes(),before)
        self.assertEqual(evidence['coverage'][0]['status'],'partial');self.assertTrue(evidence['coverage'][0]['reason'])
        self.assertFalse(h.work.load().get('acceptance'));self.assertEqual(h.executor.calls,calls)
        current=checkpoint(evidence,h.executor.overrides['qa']);state2,repeated=h.capture(current)
        self.assertNotEqual(state['host_verification_receipt'],state2['host_verification_receipt'])
        self.assertEqual(evidence['browser_observation_fingerprints'],repeated['browser_observation_fingerprints'])
        self.assertIsNotNone(gate(state2,repeated))
        legacy=copy.deepcopy(current);legacy.pop('browser_observation_fingerprints')
        state3,legacy_repeat=h.capture(legacy);self.assertIsNotNone(gate(state3,legacy_repeat))
        self.assertEqual(h.executor.calls,calls)
    def test_managed_missing_artifacts_mapping_binding_and_forged_bytes_cannot_enable_assessment(self):
        h=self.managed();old=h.baseline();calls=list(h.executor.calls)
        unmapped=managed_fixture.plan_v3();unmapped['coverage'][0]['case_ids']=[]
        for options in [{'observed':False},{'screenshots':False},{'binding':False},{'plan':unmapped}]:
            with self.subTest(options=options):
                state,evidence=h.capture(old,**options);self.assertIsNotNone(gate(state,evidence))
        state,evidence=h.capture(old);journal=json.loads((h.host.directory/'journal.json').read_text());image=h.host._attempt(journal['attempt_id'])/'desktop-case-1.png';original=image.read_bytes()
        image.write_bytes(b'Independent forged screenshot bytes')
        with self.assertRaises(WorkError):snapshot(h.work,state)
        image.write_bytes(original);(h.target/'README.md').write_text('Independent external source edit after receipt')
        with self.assertRaises(WorkError):snapshot(h.work,state)
        self.assertEqual(h.executor.calls,calls);self.assertFalse(h.work.load().get('acceptance'))

if __name__=='__main__':unittest.main(verbosity=2)
