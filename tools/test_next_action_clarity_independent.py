"""Independent presentation contracts; no models, product state or network."""
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which('node')


@unittest.skipUnless(NODE, 'Node is required for JavaScript presentation contracts')
class NextActionClarityIndependentTests(unittest.TestCase):
    def check_javascript(self, assertions):
        script = """
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const scope = { assert };
vm.createContext(scope);
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), scope);
vm.runInContext(process.argv[2], scope);
"""
        result = subprocess.run([NODE, '-e', script,
            str(ROOT / 'delivery/dashboard_assets/next_actions.js'), assertions],
            capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_navigation_labels_distinguish_review_from_execution(self):
        self.check_javascript("""
for (const [target, run, expected] of [
 ['review',{status:'awaiting_scope'},'Review scope'],
 ['review',{status:'awaiting_acceptance'},'Review candidate'],
 ['review',{status:'blocked',blocked_kind:'limit'},'Review capacity'],
 ['review',{status:'blocked',blocked_kind:'handoff'},'Review correction'],
 ['review',{status:'blocked',blocked_kind:'prerequisite'},'Review continuation'],
 ['plan',{},'Review planning'], ['handoff',{},'Review accepted version'],
 ['history',{},'Inspect saved execution'], ['unknown',{},'Review next action']]) {
 assert.equal(guidanceNavigationLabel({target,action:'RUN NOW'},run), expected);
}
assert.equal(guidanceNavigationLabel({target:'host',action:'Continue QA'},{}),'Review QA continuation');
assert.equal(nextStepNavigationLabel({kind:'add_task'}),'Find your next task');
assert.equal(nextStepNavigationLabel({kind:'profile'}),'Review project checks');
assert.equal(nextStepNavigationLabel({kind:'task',owner:'You'}),'Open recommended task');
assert.equal(nextStepNavigationLabel({kind:'run',owner:'Factory'}),'View current work');
""")

    def test_finished_notices_require_the_actual_owning_context(self):
        self.check_javascript("""
const job={id:'one',status:'completed',project_id:'project-A',run_id:'run-A'};
const owner={view:'project',projectId:'project-A',selection:'run',runId:'run-A'};
assert.equal(jobNoticeContext(job,owner).visible,true);
assert.equal(jobNoticeContext(job,{...owner,runId:'run-B'}).visible,false);
assert.equal(jobNoticeContext(job,{...owner,projectId:'project-B'}).visible,false);
assert.equal(jobNoticeContext(job,{...owner,selection:'project'}).visible,true);
assert.equal(jobNoticeContext(job,{...owner,selection:'task',taskRunIds:['run-A']}).visible,true);
assert.equal(jobNoticeContext(job,{...owner,selection:'task',taskRunIds:['run-B']}).visible,false);
assert.equal(jobNoticeContext(job,{view:'intake',intakeId:'setup-A'}).visible,false);
const failed={...job,status:'failed',error:'Observed owned operation failure'};
assert.equal(jobNoticeContext(failed,owner).visible,true);
assert.equal(jobNoticeContext(failed,{...owner,runId:'other'}).visible,false);
assert.equal(job.error,undefined);
""")

    def test_visible_effect_keeps_navigation_free_and_explains_downstream_calls(self):
        self.check_javascript("""
for (const [guide,run,expected] of [
 [{target:'plan'},null,'one AI planning reply'],
 [{target:'review'},{status:'awaiting_scope'},'engineering and QA'],
 [{target:'review'},{status:'awaiting_acceptance'},'local decision with no AI call'],
 [{target:'review'},{status:'blocked',blocked_kind:'limit'},'resuming work are separate'],
 [{target:'review'},{status:'blocked',blocked_kind:'prerequisite'},'remaining approved AI allowance']]) {
 const before=JSON.stringify([guide,run]);
 const immediate=guidanceNavigationEffect(guide,run);
 const later=guidanceDecisionEffect(guide,run);
 assert.ok(immediate.includes('This button starts no AI work.'));
 assert.ok(later.includes(expected),later);
 assert.equal(immediate.includes(expected),false);
 assert.equal(JSON.stringify([guide,run]),before);
}
assert.equal(guidanceDecisionEffect({target:'host',consequence:'Preserved observed verification consequence'},{}),'Preserved observed verification consequence');
""")

    def test_setup_and_conversation_notices_do_not_leak_into_other_work(self):
        self.check_javascript("""
const setup={id:'setup-job',status:'completed',intake_id:'setup-A',project_id:'project-A',run_id:'first-run'};
assert.equal(jobNoticeContext(setup,{view:'intake',intakeId:'setup-A'}).visible,true);
assert.equal(jobNoticeContext(setup,{view:'intake',intakeId:'setup-B'}).visible,false);
assert.equal(jobNoticeContext(setup,{view:'project',projectId:'project-A',selection:'run',runId:'first-run'}).visible,true);
const discussion={id:'discussion-job',status:'completed',project_id:'project-A',discussion_id:'thread-A'};
assert.equal(jobNoticeContext(discussion,{view:'project',projectId:'project-A',selection:'discussion',discussionId:'thread-A'}).visible,true);
assert.equal(jobNoticeContext(discussion,{view:'project',projectId:'project-A',selection:'discussion',discussionId:'thread-B'}).visible,false);
assert.equal(jobNoticeContext(discussion,{view:'project',projectId:'project-A',selection:'run',runId:'first-run'}).visible,false);
assert.equal(jobNoticeContext(discussion,{view:'project',projectId:'project-B',selection:'project'}).visible,false);
""")

    def test_active_work_remains_visible_and_new_outcomes_have_distinct_identity(self):
        self.check_javascript("""
for (const provenance of [{project_id:'project-A',run_id:'run-A'},{intake_id:'setup-A'},{project_id:'project-A',discussion_id:'thread-A'}]) {
 const job={id:'active',status:'running',...provenance};
 const result=jobNoticeContext(job,{view:'intake',intakeId:'unrelated'});
 assert.equal(result.visible,true);assert.equal(result.active,true);assert.ok(result.source);
}
assert.equal(jobNoticeContext({id:'unowned',status:'running'},{view:'project'}).visible,false);
assert.equal(jobNoticeContext(null,{}).visible,false);
const completed={id:'job-A',status:'completed',finished_at:'2026-12-05',error:null};
const identity=jobNoticeIdentity(completed);
assert.equal(jobNoticeIdentity({...completed}),identity);
for(const changed of [{id:'job-B'},{status:'failed',error:'failure'},{finished_at:'2026-12-06'}]) {
 assert.notEqual(jobNoticeIdentity({...completed,...changed}),identity);
}
""")


if __name__ == '__main__':
    unittest.main()
