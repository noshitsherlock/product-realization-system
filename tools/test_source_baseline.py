#!/usr/bin/env python3
"""Initial source evidence: synthetic roles, real Git/files, no provider calls."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]

from delivery.source_baseline import BASELINE, context, from_setup
from delivery.work import Coordinator, WorkError, source_fingerprint
from delivery.qa_evidence import checkpoint, gate
import test_work_coordinator as fixture
import test_project_setup as setup_fixture


class SourceBaselineTests(unittest.TestCase):
    def build(self):
        case = fixture.CoordinatorTests(); case.setUp(); self.addCleanup(case.doCleanups); case.start()
        return case

    def legacy_setup(self):
        case = setup_fixture.ProjectSetupTests(); case.setUp(); self.addCleanup(case.doCleanups)
        case.intake = case.create(); case.target = case.workspace / setup_fixture.FIELDS['slug']
        case.work = Coordinator(case.target, 'first-feature'); state = case.work.load()
        state.pop('source_baseline'); case.work.state_path.write_text(json.dumps(state)); (case.work.directory / BASELINE).unlink()
        case.work.source_baseline_provider = lambda value: from_setup(case.store, case.target, 'first-feature', value)
        return case

    def test_run_start_baseline_observes_exact_modified_added_deleted_files(self):
        case = self.build(); state = case.work.load(); first = context(case.work, state)
        self.assertEqual(first['status'], 'verified'); self.assertEqual(first['changes'], [])
        self.assertEqual(first['origin']['kind'], 'observed_at_run_creation')
        (case.target / 'README.md').unlink(); (case.target / 'added.txt').write_text('new')
        state['expected_fingerprint'] = source_fingerprint(case.target)
        changed = context(case.work, state)
        self.assertEqual(changed['added'], ['added.txt']); self.assertEqual(changed['deleted'], ['README.md'])
        self.assertNotEqual(first['fingerprint'], changed['fingerprint']); self.assertTrue(changed['complete'])

    def test_modified_bytes_and_modes_are_observed(self):
        case = self.build(); state = case.work.load(); (case.target / 'README.md').write_text('changed')
        (case.target / 'README.md').chmod(0o600); state['expected_fingerprint'] = source_fingerprint(case.target)
        value = context(case.work, state)
        self.assertEqual(value['modified'], ['README.md']); self.assertEqual(value['changes'][0]['after']['mode'], 0o600)

    def test_missing_tampered_baseline_or_stale_candidate_is_unavailable(self):
        for variant in ['missing', 'tampered', 'stale']:
            with self.subTest(variant=variant):
                case = self.build(); state = case.work.load(); path = case.work.directory / BASELINE
                if variant == 'missing': path.unlink()
                elif variant == 'tampered':
                    value = json.loads(path.read_text()); value['files'] = []; path.write_text(json.dumps(value))
                else: (case.target / 'README.md').write_text('unbound drift')
                self.assertEqual(context(case.work, state)['status'], 'unavailable')

    def test_unproven_legacy_run_never_backfills_from_current_source(self):
        case = self.build(); state = case.work.load(); state.pop('source_baseline')
        self.assertEqual(context(case.work, state)['status'], 'unavailable')

    def test_original_approved_setup_reconstructs_unborn_fingerprint(self):
        case = self.legacy_setup(); state = case.work.load(); value = context(case.work, state)
        self.assertEqual(value['status'], 'verified', value.get('reason'))
        self.assertEqual(value['origin']['kind'], 'verified_original_factory_setup')
        self.assertEqual(value['origin']['setup_hash'], case.intake['setup_hash'])
        self.assertEqual(value['changes'], [])
        (case.target / 'static' / 'app.js').write_text('changed static only')
        state['expected_fingerprint'] = source_fingerprint(case.target); value = context(case.work, state)
        self.assertEqual(value['modified'], ['static/app.js']); self.assertIn('app.py', value['unchanged'])

    def test_setup_hash_ownership_snapshot_and_original_fingerprint_must_match(self):
        for variant in ['setup', 'ownership', 'snapshot', 'initial']:
            with self.subTest(variant=variant):
                case = self.legacy_setup(); state = case.work.load()
                if variant == 'initial': state['attempts'][0]['source_before'] = '0'*64
                elif variant == 'ownership':
                    path = case.target / '.git' / 'delivery-starter' / 'owner.json'; data=json.loads(path.read_text()); data['nonce']='changed'; path.write_text(json.dumps(data))
                else:
                    path = case.store.intakes / (case.intake['id'] + '.json'); data=json.loads(path.read_text())
                    if variant == 'setup': data['approval']['setup_hash']='0'*64
                    else: data['snapshot']['files']['app.py']='YWx0ZXJlZA=='
                    path.write_text(json.dumps(data))
                self.assertEqual(context(case.work, state)['status'], 'unavailable')

    def test_new_source_evidence_permits_one_source_review_but_never_browser_omission(self):
        source = 'AC-13 Source review confirms only approved files changed.'
        browser = 'AC-01 The real phone opens the page.'
        previous = {'candidate': 'candidate', 'key': 'old', 'by_criterion': {source:'old'}, 'blocked_criteria':[source]}
        state = {'expected_fingerprint':'candidate', 'qa_evidence_checkpoint':previous}
        evidence = {'candidate':'candidate', 'has_host':True, 'coverage':[], 'key':'new', 'by_criterion':{source:'new'}, 'source_evidence_fingerprint':'verified-source'}
        self.assertIsNone(gate(state,evidence))
        state['qa_evidence_checkpoint'] = checkpoint(evidence, {'acceptance':[{'criterion':source,'verdict':'blocked'}]})
        self.assertIsNotNone(gate(state,evidence))
        state['qa_evidence_checkpoint'] = dict(previous, blocked_criteria=[source,browser])
        self.assertIn(browser, gate(state,evidence))
        self.assertEqual(evidence['coverage'], [])


if __name__ == '__main__': unittest.main()
