#!/usr/bin/env python3
"""Independent trusted driver boundaries; no native, model or live coordinator work."""
import copy
import hashlib
import json
import os
from pathlib import Path
import runpy
import tempfile
import time
import unittest
from unittest import mock
ROOT=Path(__file__).resolve().parents[1]
class DriverBoundaries(unittest.TestCase):
 def setUp(self):
  self.driver=runpy.run_path(str(ROOT/'adapters/native/gui_filter_preferences.py'))
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name).resolve()
 def test_regular_rejects_fifo_symlink_oversize_and_directory_without_hanging(self):
  regular=self.driver['regular']; normal=self.root/'normal';normal.write_bytes(b'abc');self.assertEqual(regular(normal,3),b'abc')
  fifo=self.root/'pipe';os.mkfifo(fifo);linked=self.root/'linked';linked.symlink_to(normal)
  for path,limit in [(fifo,100),(linked,100),(normal,2),(self.root,100)]:
   with self.subTest(path=path.name):
    start=time.monotonic()
    with self.assertRaises((ValueError,OSError)):regular(path,limit)
    self.assertLess(time.monotonic()-start,1)
 def test_manifest_paths_links_hash_size_and_duplicates_refuse(self):
  source=self.root/'source';source.mkdir();dest=self.root/'dest';dest.mkdir();(source/'ok').write_bytes(b'abc')
  item={'path':'ok','bytes':3,'sha256':hashlib.sha256(b'abc').hexdigest(),'mode':'100644'}
  for name in ['../outside','/absolute','.git/config','nested/../outside','./ok','back\\slash']:
   with self.subTest(path=name),self.assertRaises(ValueError):self.driver['relative'](name)
  for changes in [{'sha256':'0'*64},{'bytes':2}]:
   with self.subTest(changes=changes),self.assertRaises(ValueError):self.driver['candidate_copy']({'target':str(source),'source_manifest':[dict(item,**changes)]},dest)
  with self.assertRaises(ValueError):self.driver['candidate_copy']({'target':str(source),'source_manifest':[item,item]},dest)
  (source/'link').symlink_to(source/'ok')
  with self.assertRaises((ValueError,OSError)):self.driver['candidate_copy']({'target':str(source),'source_manifest':[dict(item,path='link')]},dest)
  outside=self.root/'outside';outside.mkdir();(outside/'ok').write_bytes(b'abc');(source/'parent').symlink_to(outside,target_is_directory=True)
  with self.assertRaises((ValueError,OSError)):self.driver['candidate_copy']({'target':str(source),'source_manifest':[dict(item,path='parent/ok')]},dest)
 def test_baseline_large_blob_refuses_before_read(self):
  method=self.driver['baseline_copy'];calls=[];tree='1'*40
  def fake(spec,*args):
   calls.append(args)
   if args[0]=='rev-parse':return tree.encode()
   if args[0]=='ls-tree':return b'100644 blob '+b'2'*40+b' '+str(self.driver['SOURCE_LIMIT']+1).encode()+b'\tbig\0'
   raise AssertionError('Oversized baseline blob must not be read')
  with mock.patch.dict(method.__globals__,git_read=fake):
   with self.assertRaises(ValueError):method({'baseline_commit':'3'*40,'baseline_tree':tree},self.root)
  self.assertEqual(len(calls),2)
 def test_sandbox_is_offline_isolated_and_denies_actual_preferences(self):
  stage=self.root/'stage';stage.mkdir();source=stage/'source';source.mkdir();reports=stage/'reports';reports.mkdir()
  spec={'target':'/owned/original-source','original_git':'/owned/original-git','core':'/owned/core','cargo':{'path':'/reviewed/cargo','cargo_home':str(self.root/'cargo-home')},'codex':{'path':'/reviewed/codex'},'executable':{'path':'/reviewed/python'}}
  command=self.driver['sandbox_command'](spec,stage,source,reports,reports/'marker',self.driver['CANDIDATE_TEST'])
  profile=next(v for v in command if 'permissions.gui-filter-verification=' in v)
  self.assertIn('network={enabled=false}',profile);self.assertIn('Library/Application Support/noshitsherlock',profile);self.assertIn('Library/Keychains',profile)
  self.assertIn('--locked',command);self.assertIn('--offline',command);self.assertIn('--ignored',command);self.assertIn('--exact',command)
  (source/'.cargo').mkdir();(source/'.cargo/config.toml').write_text('unexpected override')
  with self.assertRaises(ValueError):self.driver['sandbox_command'](spec,stage,source,reports,reports/'marker',self.driver['CANDIDATE_TEST'])
 @staticmethod
 def synthetic_baseline_report():
  defaults={'display':'projects','scope':'development','runtime':None,'purpose':None}
  desired=dict(defaults,scope='listeners',runtime='node',purpose='watcher')
  cases=[]
  for viewport in ([1440,960],[900,760]):
   controls=copy.deepcopy(defaults);actions=[]
   for control in ('scope','runtime','purpose'):
    before=copy.deepcopy(controls);controls[control]=desired[control]
    actions.append({'control':control,'phase':'after_relaunch','input':'pointer','before':before,'after':copy.deepcopy(controls)})
   cases.append({'id':'baseline-restore','viewport':viewport,'status':'passed','actions':actions,'controls':desired,'visible_ids':[991201],'storage':{},'observations':['Synthetic validator fixture only; not native product evidence.'],'manual_filter_changes':3,'first_inventory_after_relaunch':{'controls':defaults,'visible_ids':[991201,991202,991203,991204],'paint':[{'text':'Synthetic fixture'}]}})
  return {'schema_version':1,'kind':'baseline','inventory':{'pids':[991201,991202,991203,991204]},'cases':cases}
 def test_baseline_validator_rejects_missing_defaults_paint_cases_counts_and_inventory(self):
  report=self.synthetic_baseline_report();self.driver['validate_report'](report,'baseline')
  mutations=[
   lambda d:d['cases'][0].pop('first_inventory_after_relaunch'),
   lambda d:d['cases'][0]['first_inventory_after_relaunch'].update(paint=[]),
   lambda d:d['cases'][0]['first_inventory_after_relaunch']['controls'].update(scope='listeners'),
   lambda d:d['cases'][0]['first_inventory_after_relaunch'].update(visible_ids=[]),
   lambda d:d['cases'].pop(),
   lambda d:d['cases'][0].update(manual_filter_changes=2),
   lambda d:d['cases'][0].update(viewport=[320,960]),
   lambda d:d['inventory'].update(pids=[]),
  ]
  for index,mutate in enumerate(mutations):
   with self.subTest(mutation=index):
    bad=copy.deepcopy(report);mutate(bad)
    with self.assertRaises(ValueError):self.driver['validate_report'](bad,'baseline')
 @classmethod
 def synthetic_candidate_report(cls):
  base=cls.synthetic_baseline_report();cases=[]
  desired={'display':'projects','scope':'listeners','runtime':'node','purpose':'watcher'}
  for viewport in ([1440,960],[900,760]):
   for number in (1,2,3,4,5,6,7,8,10):
    case=copy.deepcopy(base['cases'][0]);case.update(id=f'AC-{number:02d}',viewport=viewport,controls=desired,visible_ids=[991201],actions=[])
    case['first_inventory_after_relaunch']={'controls':desired,'visible_ids':[991201],'paint':[{'text':'Synthetic fixture'}]}
    case['manual_filter_changes_after_relaunch']=0;cases.append(case)
  return {'schema_version':1,'kind':'candidate','inventory':{'entries':[{'pid':pid} for pid in (991201,991202,991203,991204)]},'cases':cases}
 def test_candidate_canonical_entries_schema_accepts_only_exact_fixture_ids(self):
  report=self.synthetic_candidate_report();observed=self.driver['validate_report'](report,'candidate');self.assertEqual(len(observed),18)
  with_pids=copy.deepcopy(report);with_pids['inventory']['pids']=[991201,991202,991203,991204];self.driver['validate_report'](with_pids,'candidate')
  mutations=[
   lambda d:d['inventory']['entries'][0].update(pid=0),
   lambda d:d['inventory']['entries'][1].update(pid=991201),
   lambda d:d['inventory']['entries'].pop(),
   lambda d:d['inventory']['entries'].reverse(),
   lambda d:d['inventory']['entries'][0].pop('pid'),
   lambda d:d['inventory'].update(pids=[991201]),
  ]
  for index,mutate in enumerate(mutations):
   with self.subTest(mutation=index):
    bad=copy.deepcopy(report);mutate(bad)
    with self.assertRaises(ValueError):self.driver['validate_report'](bad,'candidate')
 def test_actual_baseline_archive_and_observations_when_available(self):
  evidence=ROOT/'.git/operator-preflight/gui-filter-automated-verification-001/baseline-prototype'
  if not all((evidence/name).is_file() for name in ('baseline-filter-verification.json','instrumentation.json')):
   self.skipTest('Private local baseline execution archive is unavailable in clean checkouts; deterministic validator boundaries run separately.')
  report=json.loads((evidence/'baseline-filter-verification.json').read_text());self.driver['validate_report'](report,'baseline')
  instrumentation=json.loads((evidence/'instrumentation.json').read_text())['instrumentation']
  helper=ROOT/'adapters/native/gui_filter_baseline.rs'
  if hashlib.sha256(helper.read_bytes()).hexdigest()!=instrumentation['helper_sha256']:
   # The immutable original prototype predates a separately reviewed toolkit correction.
   helper=evidence.parent/'toolkit-before-correction/gui_filter_baseline.rs'
   self.assertTrue(helper.is_file(),'Original executed helper must remain archived after toolkit correction.')
  self.assertEqual(instrumentation['helper_sha256'],hashlib.sha256(helper.read_bytes()).hexdigest())
  self.assertEqual(instrumentation['baseline'],'e770419f867ee25b0e2c00a09e2c87a5fbb825d4')
  for case in report['cases']:
   initial=case['first_inventory_after_relaunch'];self.assertEqual(initial['controls'],{'display':'projects','scope':'development','runtime':None,'purpose':None});self.assertEqual(initial['visible_ids'],self.driver['PIDS']);self.assertTrue(initial['paint'])
   changes=[a for a in case['actions'] if a['phase']=='after_relaunch'];self.assertEqual([a['control'] for a in changes],['scope','runtime','purpose']);self.assertTrue(all(a['input']=='pointer' and a['before']!=a['after'] for a in changes));self.assertEqual(case['visible_ids'],[991201])
if __name__=='__main__':unittest.main()
