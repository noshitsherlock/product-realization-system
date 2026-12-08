#!/usr/bin/env python3
"""Presentation contracts for observed work and plain-language navigation."""
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which('node')


@unittest.skipUnless(NODE, 'Node is required for dashboard presentation checks')
class JourneyPresentationTests(unittest.TestCase):
    def javascript(self, assertions):
        source = "const fs=require('node:fs'),vm=require('node:vm'); const scope={assert:require('node:assert/strict')}; vm.createContext(scope); vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),scope); vm.runInContext(process.argv[2],scope);"
        result = subprocess.run([NODE, '-e', source,
            str(ROOT / 'delivery/dashboard_assets/next_actions.js'), assertions],
            capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_running_requires_observed_activity_or_coordinator_live_presentation(self):
        self.javascript("""
assert.equal(journeyRunKind({status:'running'}),'blocked');
assert.equal(journeyRunKind({status:'running',presentation:{section:'needs_decision'}}),'blocked');
assert.equal(journeyRunKind({status:'running',presentation:{section:'in_progress'}}),'working');
assert.equal(journeyRunKind({status:'blocked',activity:{current:{live:true,status:'running'}}}),'working');
assert.equal(journeyRunKind({status:'accepted',activity:{current:{live:true,status:'running'}}}),'done');
assert.equal(journeyRunKind({status:'closed_not_accepted'}),'closed');
""")

    def test_task_words_never_invent_an_error_or_running_state(self):
        self.javascript("""
assert.equal(journeyItemKind({status_label:'Unlimited saved ideas'},'up_next'),'idle');
assert.equal(journeyItemKind({status_label:'Review interrupted upload copy'},'needs_decision'),'you');
assert.equal(journeyItemKind({status_label:'Passed limit validation'},'done'),'done');
assert.equal(journeyItemKind({},'in_progress',{status:'running',presentation:{section:'needs_decision'}}),'blocked');
assert.equal(journeyItemKind({},'up_next',{status:'blocked',blocked_kind:'limit'}),'blocked');
assert.equal(journeyItemKind({},'unknown'),'idle');
""")

    def test_verification_recovery_and_navigation_keep_separate_authority(self):
        self.javascript("""
const run={status:'blocked',blocked_kind:'limit',verification_needs:{},presentation:{guidance:{target:'evidence'}}};
const before=JSON.stringify(run);
assert.equal(journeyRunKind(run),'you');
assert.equal(journeyRunKind({...run,presentation:{guidance:{target:'review'}}}),'blocked');
assert.equal(JSON.stringify(run),before);
assert.match(guidanceDecisionEffect({target:'review'},{status:'awaiting_scope',dependency_update:{}}),/separate review/);
assert.match(guidanceDecisionEffect({target:'review'},{status:'awaiting_acceptance'}),/local decision with no AI call/);
assert.match(guidanceNavigationEffect({target:'review'},run),/button starts no AI work/);
""")


if __name__ == '__main__':
    unittest.main()
