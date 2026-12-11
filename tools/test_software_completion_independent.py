#!/usr/bin/env python3
"""Independent contracts; actors, role replies and physical reports are synthetic."""
from pathlib import Path
import copy,json,sys,unittest
from unittest import mock
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from delivery.software_completion import SoftwareCompletion
from delivery.work import WorkError,source_fingerprint
import test_qa_recovery_independent as fixtures
ORIGINAL=(ROOT/'docs/software-completion-event-readiness-scope.md').read_text().split('> AC-09. ',1)[1].split('\n',1)[0]
ORIGINAL='AC-09. '+ORIGINAL
class IndependentSoftwareCompletionTests(unittest.TestCase):
 def build(self,dashboard=False):
  suite=fixtures.EventObservationsIndependentTests();self.addCleanup(suite.doCleanups)
  with mock.patch.object(fixtures,'EVENT_CRITERIA',[fixtures.EVENT_CRITERIA[0],ORIGINAL]):c,h,e,r=suite.build(dashboard=dashboard)
  p=mock.patch('delivery.review_preview.review_interface',return_value='jul-quiz-v1');p.start();self.addCleanup(p.stop)
  return c,h,e,r,SoftwareCompletion(c.work)
 def original(self,c):
  return {str(p.relative_to(c.work.directory)):p.read_bytes() for p in c.work.directory.rglob('*') if p.is_file() and 'checks-history' not in p.parts and (p.name in {'scope.md','scope.json','brief.md','plan.md','definition.json'} or '/reports/' in str(p))}
 def test_exact_explicit_amendment_preserves_original_scope_reports_source_budget(self):
  c,h,e,r,s=self.build();original=self.original(c);state=copy.deepcopy(c.work.load());calls=list(c.executor.calls);candidate=state['expected_fingerprint']
  self.assertIn(ORIGINAL,s.criteria(state));review=s.review(candidate,'Synthetic independent reviewer')
  self.assertIn(ORIGINAL,s.criteria(c.work.load()));s.approve(review['review_hash'],candidate,'Synthetic independent reviewer');current=c.work.load()
  self.assertNotIn(ORIGINAL,s.criteria(current));self.assertEqual(self.original(c),original)
  for key in ('approval','definition','definition_digest','proposal','attempts','fix_rounds','check_results','qa_evidence_checkpoint'):self.assertEqual(current.get(key),state.get(key),key)
  self.assertEqual(source_fingerprint(c.target),candidate);self.assertEqual(c.executor.calls,calls);self.assertFalse(current.get('acceptance'));self.assertTrue(s.approved(current))
  with self.assertRaises(WorkError):s.approve(review['review_hash'],candidate,'Synthetic independent reviewer')
 def test_wrong_actor_candidate_source_and_tampered_review_reject(self):
  c,h,e,r,s=self.build();candidate=c.work.load()['expected_fingerprint']
  for actor in ('',' ','bad\nactor','a'*121):
   with self.assertRaises(WorkError):s.review(candidate,actor)
  with self.assertRaises(WorkError):s.review('0'*64,'QA')
  review=s.review(candidate,'QA');before=c.work.state_path.read_bytes()
  for actor in ('Other actor',''):
   with self.assertRaises(WorkError):s.approve(review['review_hash'],candidate,actor)
  path=s.directory/('review-'+review['review_hash']+'.json');saved=path.read_bytes();value=json.loads(saved);value['binding']['revised_criterion']='Widen all requirements';path.write_text(json.dumps(value))
  with self.assertRaises(WorkError):s.approve(review['review_hash'],candidate,'QA')
  path.write_bytes(saved);source=c.target/'feature.txt';old=source.read_bytes();source.write_text('Source drift')
  with self.assertRaises(WorkError):s.approve(review['review_hash'],candidate,'QA')
  source.write_bytes(old);self.assertEqual(c.work.state_path.read_bytes(),before);self.assertFalse((s.directory/'approved.json').exists())
 def test_approved_amendment_tampering_is_not_trusted(self):
  c,h,e,r,s=self.build();candidate=c.work.load()['expected_fingerprint'];review=s.review(candidate,'QA');s.approve(review['review_hash'],candidate,'QA')
  path=s.directory/'approved.json';value=json.loads(path.read_text());value['binding']['actor']='Forged';path.write_text(json.dumps(value))
  with self.assertRaises(WorkError):s.criteria(c.work.load())
  self.assertFalse(s.view().get('can_review'))
 def test_read_only_http_and_history_start_no_worker_or_roles(self):
  c,h,e,r,s=self.build(dashboard=True);before=c.work.state_path.read_bytes();calls=list(c.executor.calls);source=source_fingerprint(c.target)
  for _ in range(3):c.detail();s.view();e.view();h.view()
  self.assertEqual(c.work.state_path.read_bytes(),before);self.assertEqual(c.executor.calls,calls);self.assertEqual(source_fingerprint(c.target),source);self.assertIsNone(c.server.dashboard._future)
 def test_computer_history_does_not_authorize_event_or_missing_phone(self):
  c,h,e,r,s=self.build();payload=fixtures.EventObservationsIndependentTests.payload(c,r,'projector-brand')
  payload['observation']='Synthetic personal computer report at 1440 pixels; no event projector or intended venue distance tested.'
  e.record(**payload);historical={str(p):p.read_bytes() for p in e.directory.glob('observation-*.json')}
  candidate=c.work.load()['expected_fingerprint'];review=s.review(candidate,'QA');s.approve(review['review_hash'],candidate,'QA')
  self.assertIn('phone',e.gate(c.work.load()).lower())
  self.assertEqual(e.context(c.work.load())['event_readiness'],'pending')
  self.assertFalse(e.view()['ready'])
  e.record(**fixtures.EventObservationsIndependentTests.payload(c,r,'event-phone'))
  self.assertIn('proof',e.gate(c.work.load()).lower())
  self.assertEqual(e.context(c.work.load())['event_readiness'],'pending')
  for path,raw in historical.items():self.assertEqual(Path(path).read_bytes(),raw)
 def amend(self,c,s):
  candidate=c.work.load()['expected_fingerprint'];review=s.review(candidate,'QA');s.approve(review['review_hash'],candidate,'QA');return candidate
 def test_fixed_technical_retest_is_real_and_keeps_original_authority(self):
  from delivery.checks_history import ChecksHistory
  c,h,e,r,s=self.build();candidate=self.amend(c,s);owner=ChecksHistory(c.work)
  before=c.work.state_path.read_bytes();original=self.original(c);calls=list(c.executor.calls)
  review=owner.review(candidate,'technical','QA');owner.reserve(review['review_hash'],candidate,'technical','QA');result=owner.perform(review['review_hash'])
  self.assertEqual(result['status'],'passed',result.get('error'))
  self.assertTrue(result['evidence']);self.assertEqual(self.original(c),original);after=c.work.load();prior=json.loads(before)
  for key in ('approval','acceptance','definition','proposal','attempts','fix_rounds','check_results','qa_evidence_checkpoint'):self.assertEqual(after.get(key),prior.get(key),key)
  self.assertEqual(after['events'][:len(prior['events'])],prior['events']);self.assertEqual(c.executor.calls,calls)
  with self.assertRaises(WorkError):owner.reserve(review['review_hash'],candidate,'technical','QA')
 def test_hash_correct_technical_result_cannot_be_rebound_as_event_pass(self):
  from delivery.checks_history import ChecksHistory
  from delivery.work import digest
  c,h,e,r,s=self.build();candidate=self.amend(c,s);owner=ChecksHistory(c.work)
  review=owner.review(candidate,'technical','QA');owner.reserve(review['review_hash'],candidate,'technical','QA');owner.perform(review['review_hash'])
  path=owner.directory/('result-'+review['review_hash']+'.json');value=json.loads(path.read_text())
  value['binding'].update(check_id='event-projector',status='passed',error=None,runtime_authority={'synthetic':'owned-runtime'})
  value['hash']=digest(value['binding']);path.write_text(json.dumps(value))
  with mock.patch('delivery.guided_verification.current_review_runtime',return_value={'synthetic':'owned-runtime'}):view=owner.view()
  self.assertFalse(any(row['id']=='event-projector' and row['status']=='passed' for row in view['checks']),view)
 def test_http_new_actions_enforce_session_origin_exact_fields_and_explicit_retest(self):
  c,h,e,r,s=self.build(dashboard=True);candidate=c.work.load()['expected_fingerprint'];path='/api/projects/project-1/runs/feature-1/actions'
  body={'action':'review-software-completion','candidate':candidate,'actor':'Synthetic HTTP QA'}
  self.assertEqual(c.request(path,body,headers={'X-Delivery-Token':''})[0],401)
  self.assertEqual(c.request(path,body,headers={'Origin':''})[0],403)
  self.assertEqual(c.action(**dict(body,command='unsafe'))[0],409)
  status,reply=c.action(**body);self.assertEqual(status,200,reply);review=reply['review']
  status,reply=c.action(action='approve-software-completion',candidate=candidate,actor=body['actor'],review_hash=review['review_hash']);self.assertEqual(status,200,reply)
  before=c.work.state_path.read_bytes();calls=list(c.executor.calls)
  for _ in range(3):c.detail()
  self.assertEqual(c.work.state_path.read_bytes(),before);self.assertEqual(c.executor.calls,calls)
  bad={'action':'review-checks-retest','candidate':candidate,'actor':body['actor'],'check_id':'arbitrary-command'}
  self.assertEqual(c.action(**bad)[0],409)
  bad['check_id']='technical';status,reply=c.action(**bad);self.assertEqual(status,200,reply)
  run={'action':'run-checks-retest','candidate':candidate,'actor':body['actor'],'check_id':'technical','review_hash':reply['review']['review_hash']}
  self.assertEqual(c.action(**dict(run,environment='unsafe'))[0],409)
  self.assertEqual(c.action(**dict(run,check_id='event-projector'))[0],409)
  self.assertEqual(c.action(**run)[0],202);self.assertEqual(c.wait_job()['status'],'completed');self.assertEqual(c.action(**run)[0],409)
  self.assertEqual(c.executor.calls,calls)
 def test_valid_bound_phone_proof_survives_exact_amendment_then_postacceptance_retest(self):
  import test_guided_verification_independent as guided
  from delivery.checks_history import ChecksHistory
  q=guided.GuidedIndependentTests();self.addCleanup(q.doCleanups)
  with mock.patch.object(fixtures,'EVENT_CRITERIA',[fixtures.EVENT_CRITERIA[0],ORIGINAL]):c,h,e,r,owner,manager,record,helper=q.build()
  candidate=c.work.load()['expected_fingerprint'];draft=owner.save_draft(candidate,q.notes());owner.finish(candidate,draft['draft_hash'])
  self.assertIsNone(e.gate(c.work.load()));old_observations={str(p):p.read_bytes() for p in e.directory.glob('observation-*.json')}
  s=SoftwareCompletion(c.work);self.amend(c,s);self.assertIsNone(e.gate(c.work.load()))
  criteria=s.criteria(c.work.load());c.executor.overrides['qa']={'verdict':'accept','summary':'Synthetic fixture QA only','findings':[],'acceptance':[{'criterion':x,'verdict':'pass','evidence':'Synthetic fixture controlled report; no actual human proof'} for x in criteria],'blockers':[]}
  c.work.resume('Synthetic QA fixture',verification_receipt=r['receipt_hash']);self.assertEqual(c.work.load()['status'],'awaiting_acceptance')
  c.work.accept(candidate,'Synthetic approver');accepted=copy.deepcopy(c.work.load()['acceptance']);original=self.original(c);calls=list(c.executor.calls)
  checks=ChecksHistory(c.work);review=checks.review(candidate,'technical','QA');checks.reserve(review['review_hash'],candidate,'technical','QA');result=checks.perform(review['review_hash'])
  self.assertEqual(result['status'],'passed',result.get('error'));self.assertEqual(c.work.load()['acceptance'],accepted);self.assertEqual(self.original(c),original);self.assertEqual(c.executor.calls,calls)
  self.assertEqual(e.context(c.work.load())['event_readiness'],'pending')
  for path,raw in old_observations.items():self.assertEqual(Path(path).read_bytes(),raw)
  manager.active.return_value=True;manager.status.return_value=dict(record,status='ready')
  checks=ChecksHistory(c.work,manager,'project-1');review=checks.review(candidate,'event-projector','QA')
  with self.assertRaises(WorkError):checks.reserve(review['review_hash'],candidate,'event-projector','Other actor',q.notes(actor='Other actor'))
  with self.assertRaises(WorkError):checks.reserve(review['review_hash'],candidate,'event-projector','QA',q.notes(actor='QA',environment_url='http://192.168.53.20:12346/'))
  with self.assertRaises(WorkError):checks.reserve(review['review_hash'],candidate,'event-projector','QA',q.notes(actor='QA',display_confirmed=False))
  checks.reserve(review['review_hash'],candidate,'event-projector','QA',q.notes(actor='QA'));event_result=checks.perform(review['review_hash'])
  self.assertEqual(event_result['status'],'passed',event_result.get('error'))
  self.assertEqual(c.work.load()['acceptance'],accepted);self.assertEqual(self.original(c),original);self.assertEqual(c.executor.calls,calls)
  self.assertEqual(next(row for row in checks.view()['checks'] if row['id']=='event-projector')['status'],'passed')
  with mock.patch('delivery.guided_verification.current_review_runtime',return_value={'different':'runtime'}):
   changed=checks.view();self.assertEqual(next(row for row in changed['checks'] if row['id']=='event-projector')['status'],'pending')
  manager.active.return_value=True;review=checks.review(candidate,'event-projector','QA')
  checks.reserve(review['review_hash'],candidate,'event-projector','QA',q.notes(actor='QA'))
  with mock.patch('delivery.preview_capture.capture_preview',side_effect=WorkError('Synthetic capture failure')):failed=checks.perform(review['review_hash'])
  self.assertEqual(failed['status'],'failed');self.assertIn('Synthetic capture failure',failed['error'])
  self.assertEqual(next(row for row in checks.view()['checks'] if row['id']=='event-projector')['status'],'failed')
  self.assertEqual(c.work.load()['acceptance'],accepted);self.assertEqual(self.original(c),original);self.assertEqual(c.executor.calls,calls)


 def test_unfinished_retest_is_retained_and_never_replayed_by_get(self):
  from delivery.checks_history import ChecksHistory
  c,h,e,r,s=self.build(dashboard=True);candidate=self.amend(c,s);checks=ChecksHistory(c.work)
  review=checks.review(candidate,'technical','QA');checks.reserve(review['review_hash'],candidate,'technical','QA')
  before=c.work.state_path.read_bytes();calls=list(c.executor.calls);source=source_fingerprint(c.target)
  with mock.patch.object(checks,'perform',side_effect=AssertionError('GET attempted replay')):
   for _ in range(3):
    view=checks.view();c.detail()
    self.assertTrue(view['incomplete_operations']);self.assertFalse(any(x['can_retest'] for x in view['checks']))
  self.assertEqual(c.work.state_path.read_bytes(),before);self.assertEqual(c.executor.calls,calls);self.assertEqual(source_fingerprint(c.target),source)
  with self.assertRaises(WorkError):checks.reserve(review['review_hash'],candidate,'technical','QA')
if __name__=='__main__':unittest.main()
