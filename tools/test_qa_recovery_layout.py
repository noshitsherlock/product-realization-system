"""Recovery exit restores live DOM ownership; no model, browser install or product writes."""
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which('node')


@unittest.skipUnless(NODE, 'Node is required for JavaScript DOM ownership contracts')
class RecoveryLayoutTests(unittest.TestCase):
    def test_exit_restores_scope_form_and_host_without_cross_parent_anchors(self):
        script = r"""
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
class Element {
  constructor(name) { this.name=name; this.children=[]; this.parentElement=null; }
  append(...nodes) { for(const node of nodes) this.insertBefore(node,null); }
  insertBefore(node, anchor) {
    if(anchor!==null && anchor.parentElement!==this) throw new Error('Insertion anchor is not a child');
    if(node===anchor) return node;
    if(node.parentElement) {
      const old=node.parentElement; old.children.splice(old.children.indexOf(node),1);
    }
    this.children.splice(anchor===null?this.children.length:this.children.indexOf(anchor),0,node);
    node.parentElement=this; return node;
  }
}
const scope={}; vm.createContext(scope);
vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),scope);
for(const location of ['disclosure','capacity','review','secondary']) {
  const review=new Element('review'), details=new Element('disclosure');
  const capacity=new Element('capacity'), secondary=new Element('secondary');
  const scopeNode=new Element('scope'), criteria=new Element('criteria'), form=new Element('form');
  const revision=new Element('revision'), dependencies=new Element('dependencies');
  const host={panel:new Element('host'),controls:new Element('controls'),checks:new Element('checks'),evidence:new Element('evidence'),effects:new Element('effects')};
  host.panel.append(host.controls,host.checks,host.evidence,host.effects);
  review.append(host.panel,dependencies,scopeNode,criteria,form,revision);
  const machine=new Element('machine'), results=new Element('results'), legacy=new Element('legacy');
  machine.append(host.panel); results.append(host.checks,host.evidence,host.effects); host.controls.hidden=true;
  details.append(scopeNode,criteria);
  ({disclosure:details,capacity,review,secondary})[location].append(form);
  const fields={actor:'Synthetic reviewer',observation:'Unsaved notes must remain intact'}; form.fields=fields;
  const refs={panel:new Element('recovery'),scopeDetails:details,capacityFallback:capacity,machineControls:machine,machineResults:results,legacy};
  scope.state={refs:{review,scope:scopeNode,criteria,form,scopeRevision:{panel:revision},dependencies:{panel:dependencies},hostCheck:host}};
  scope.refs=refs;
  vm.runInContext('renderQARecovery(refs,{qa_recovery:{available:false}})',scope);
  assert.equal(refs.panel.hidden,true);
  assert.equal(scopeNode.parentElement,review); assert.equal(criteria.parentElement,review);
  assert.equal(form.parentElement,location==='secondary'?secondary:review);
  assert.equal(form.fields,fields); assert.equal(form.fields.observation,'Unsaved notes must remain intact');
  const order=review.children.map(node=>node.name);
  assert.ok(order.indexOf('scope')<order.indexOf('criteria'));
  if(location!=='secondary') assert.ok(order.indexOf('criteria')<order.indexOf('form'));
  assert.equal(host.panel.parentElement,review); assert.ok(order.indexOf('host')<order.indexOf('dependencies'));
  assert.equal(host.controls.hidden,false);
  for(const node of [host.checks,host.evidence,host.effects]) assert.equal(node.parentElement,host.panel);
  vm.runInContext('renderQARecovery(refs,{qa_recovery:{available:false}})',scope);
  assert.deepEqual(review.children.map(node=>node.name),order);
}
"""
        result = subprocess.run([NODE, '-e', script,
                                 str(ROOT / 'delivery/dashboard_assets/qa_recovery.js')],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_technical_checks_precede_preview_and_observation_navigation(self):
        script = r"""
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const scope={};vm.createContext(scope);vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),scope);
const base={qa_recovery:{available:true},event_observations:{enabled:true,can_record:false,ready:false},review_preview:{status:'ready',can_start:false,lan:{status:'enabled'}}};
for(const status of ['preparing','starting','ready','stopping']) {
 scope.run={...base,review_preview:{...base.review_preview,status}};
 assert.equal(vm.runInContext('qaRecoveryNextStep(run)',scope),'stop-preview-for-checks');
 assert.equal(vm.runInContext('guidanceNavigationLabel({target:"qa-recovery"},run)',scope),'Stop app before technical checks');
}
scope.run={...base,review_preview:{status:'stopped',can_start:true}};
assert.equal(vm.runInContext('qaRecoveryNextStep(run)',scope),'technical-checks');
scope.run={...scope.run,event_observations:{enabled:true,can_record:true,ready:false}};
assert.equal(vm.runInContext('qaRecoveryNextStep(run)',scope),'preview');
scope.run={...scope.run,review_preview:{status:'ready',can_start:false,lan:{status:'disabled',can_prepare:true}}};
assert.equal(vm.runInContext('qaRecoveryNextStep(run)',scope),'phone');
scope.run.review_preview.lan.status='enabled';
assert.equal(vm.runInContext('qaRecoveryNextStep(run)',scope),'event');
for(const flag of ['can_repair','can_prepare_capacity','can_approve_capacity']) {
 scope.run={...base,qa_recovery:{available:true,[flag]:true}};
 assert.equal(vm.runInContext('qaRecoveryNextStep(run)',scope),'recovery');
}
"""
        result = subprocess.run([NODE, '-e', script,
                                 str(ROOT / 'delivery/dashboard_assets/next_actions.js')],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
