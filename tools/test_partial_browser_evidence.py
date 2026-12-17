#!/usr/bin/env python3
"""Synthetic frozen browser artifacts: assessment permission is never a QA pass."""
import copy
import json
from pathlib import Path
import sys
import unittest

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from test_first_run_reliability import EvidenceReliabilityTests, plan_v3, CRITERION
from delivery.qa_evidence import checkpoint, snapshot, gate
from delivery.work import digest, WorkError

HELPER = r'''import json,sys,time
from pathlib import Path
spec=json.loads(Path(sys.argv[1]).read_text()); out=Path(sys.argv[2])
artifacts=[]
for name,width in [('desktop',1440),('narrow',320)]:
 cases=[]
 for index,case in enumerate(spec['plan']['cases'],1):
  cases.append(dict(id=case['id'],status='passed',timestamp=time.time_ns(),steps=[dict(action='click',status='passed',url='http://127.0.0.1:'+str(time.time_ns()%50000+10000))],metrics=dict(viewport_width=width,document_width=width,keyboard_focus=[dict(text='Increment',focus_visible=spec['focus'],outline='2px solid')],buttons=[dict(text='Increment',height=44)])))
  screenshot=f'{name}-case-{index}.png'
  if spec['screenshots']:
   (out/screenshot).write_bytes(b'SYNTHETIC PNG FIXTURE NOT ACTUAL BROWSER PROOF')
   artifacts.append(dict(path=screenshot,description='Synthetic screenshot fixture'))
 path=name+'-observations.json'
 (out/path).write_text(json.dumps(dict(cases=cases if spec['observed'] else [])))
 artifacts.append(dict(path=path,description='Synthetic viewport fixture'))
(out/'report.json').write_text(json.dumps(dict(status='passed',summary='Synthetic fixture '+str(time.time_ns()),observations=[dict(id='case-1',status='passed',evidence='Synthetic facts only')],artifacts=artifacts)))
'''

class PartialBrowserEvidenceTests(EvidenceReliabilityTests):
    # Reuse setup/real HostVerification, not the inherited test cases.
    def register(self, plan=None, focus=True, screenshots=True, observed=True, binding=True):
        state = self.work.load()
        plan = copy.deepcopy(plan or plan_v3())
        if plan.get('coverage'):
            plan['coverage'][0]['not_covered_reason'] = 'Synthetic partial focus/layout assertions; QA must assess facts.'
        spec = dict(target=str(self.target), run_id=self.work.run_id,
                    candidate=state['expected_fingerprint'], definition_digest=state['definition_digest'], plan=plan)
        spec['plan_hash'] = digest(spec)
        if not binding:
            spec['plan_hash'] = 'forged'
        spec.update(focus=focus, screenshots=screenshots, observed=observed)
        source = self.base / 'partial-spec.json'
        source.write_text(json.dumps(spec))
        self.helper.write_text(HELPER)
        self.recipe_sequence = getattr(self, 'recipe_sequence', 0) + 1
        return self.host.register(dict(schema_version=1,id='local-web-browser-v1',
            title='Synthetic browser proof '+str(self.recipe_sequence),
            description='Synthetic fixture only; no real browser or model.',effects=['Write synthetic artifacts'],
            checks=[dict(id='case-1',title='Synthetic case')],
            argv=[sys.executable,'{recipe_root}/helper.py','{recipe_root}/spec.json','{output}'],
            files=[dict(source=str(self.helper),path='helper.py'),dict(source=str(source),path='spec.json')],
            timeout_seconds=10), 'fixture-only')

    def baseline(self):
        state=self.work.load()
        return checkpoint(snapshot(self.work,state), self.executor.overrides['qa'])

    def capture(self, previous, **kw):
        self.register(**kw)
        state=self.observe()
        state['qa_evidence_checkpoint']=previous
        return state,snapshot(self.work,state)

    def test_partial_facts_allow_assessment_once_without_passing(self):
        old=self.baseline()
        state,evidence=self.capture(old)
        self.assertIsNone(gate(state,evidence))
        self.assertEqual(evidence['coverage'][0]['status'],'partial')
        current=checkpoint(evidence,self.executor.overrides['qa'])
        state,repeated=self.capture(current)
        self.assertIsNotNone(gate(state,repeated))
        self.assertEqual(evidence['browser_observation_fingerprints'],repeated['browser_observation_fingerprints'])
        state,negative=self.capture(current,focus=False)
        self.assertIsNone(gate(state,negative))
        self.assertEqual(negative['coverage'][0]['status'],'partial')

    def test_missing_proof_cannot_reopen(self):
        old=self.baseline()
        for kw in [dict(screenshots=False),dict(observed=False),dict(binding=False)]:
            with self.subTest(kw=kw):
                state,evidence=self.capture(old,**kw)
                self.assertIsNotNone(gate(state,evidence))
                self.assertFalse(evidence['browser_observation_fingerprints'])
        for plan in [dict(plan_v3(),coverage=[]),dict(plan_v3(),coverage=[dict(criterion=CRITERION,case_ids=[],not_covered_reason='Unmapped')])]:
            state,evidence=self.capture(old,plan=plan)
            self.assertIsNotNone(gate(state,evidence))

    def test_legacy_observed_checkpoint_does_not_reopen_on_metadata(self):
        state,evidence=self.capture(self.baseline())
        old=checkpoint(evidence,self.executor.overrides['qa'])
        old.pop('browser_observation_fingerprints')
        state,repeated=self.capture(old)
        self.assertIsNotNone(gate(state,repeated))

    def test_context_retains_viewports_and_approved_artifact_paths(self):
        state,evidence=self.capture(self.baseline())
        context=evidence['context']['text']
        for item in ['desktop-case-1.png','narrow-case-1.png','1440','320','keyboard_focus','focus_visible','document_width','artifact_root']:
            self.assertIn(item,context)
        self.assertLessEqual(len(context.encode()),24000)

    def test_source_and_screenshot_tampering_rejected(self):
        state,evidence=self.capture(self.baseline())
        journal=json.loads((self.host.directory/'journal.json').read_text())
        path=self.host._attempt(journal['attempt_id'])/'desktop-case-1.png'
        original=path.read_bytes()
        path.write_bytes(b'TAMPERED')
        with self.assertRaises(WorkError): snapshot(self.work,state)
        path.write_bytes(original)
        (self.target/'README.md').write_text('changed')
        with self.assertRaises(WorkError): snapshot(self.work,state)

# Parent fixture methods are separately covered by their own suite.
for name in list(vars(EvidenceReliabilityTests)):
    if name.startswith('test_'):
        setattr(PartialBrowserEvidenceTests,name,None)

del EvidenceReliabilityTests

if __name__ == '__main__': unittest.main()
