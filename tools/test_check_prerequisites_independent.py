#!/usr/bin/env python3
"""Independent cache-recovery contracts: synthetic Cargo output, no provider/network.

Temporary Git targets and coordinator checks are real. The cargo-named executable
below only emits explicit fixture diagnostics; it never downloads or builds Rust.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from delivery.work import Coordinator, WorkError, source_fingerprint
from test_work_coordinator import FixtureExecutor


DIAGNOSTIC = "error: failed to download `ab_glyph v0.2.32`\n\nCaused by:\n  attempting to make an HTTP request, but --offline was specified\n"
MANIFEST = '''[package]
name = "independent-cache-fixture"
version = "0.1.0"
edition = "2021"

[dependencies]
ab_glyph = "=0.2.32"
'''
LOCK = '''version = 4

[[package]]
name = "independent-cache-fixture"
version = "0.1.0"
dependencies = ["ab_glyph"]

[[package]]
name = "ab_glyph"
version = "0.2.32"
source = "registry+https://github.com/rust-lang/crates.io-index"
checksum = "01c0457472c38ea5bd1c3b5ada5e368271cb550be7a4ca4a0b4634e9913f6cc2"
'''


class CheckPrerequisitesIndependent(unittest.TestCase):
    def build(self, *, legacy=False, diagnostic=DIAGNOSTIC, manifest=MANIFEST, lock=LOCK, config=None, tool_name='cargo'):
        from delivery.check_prerequisites import CheckPrerequisites
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name).resolve()
        target = base / 'product'
        target.mkdir()
        subprocess.run(['git', 'init', '-q', str(target)], check=True)
        (target / 'README.md').write_text('Synthetic independent recovery fixture.\n')
        (target / 'Cargo.toml').write_text(manifest)
        (target / 'Cargo.lock').write_text(lock)
        (target / 'src').mkdir()
        (target / 'src/main.rs').write_text('fn main() {}\n')
        if config is not None:
            (target / '.cargo').mkdir()
            (target / '.cargo/config.toml').write_text(config)
        cargo = base / tool_name
        ready = base / 'fixture-cache-ready'
        cargo.write_text('#!' + str(Path(sys.executable).resolve()) + '\n'
            'from pathlib import Path\nimport sys\n'
            f'if sys.argv[1] != "fmt" and not Path({str(ready)!r}).exists():\n'
            f' sys.stderr.write({diagnostic!r}); raise SystemExit(101)\n'
            'print("Synthetic frozen check passed; no real Cargo invoked.")\n')
        cargo.chmod(0o755)
        executor = FixtureExecutor(target)
        work = Coordinator(target, 'cache-fixture', executor)
        checks = [[str(cargo), 'fmt', '--check'],
                  [str(cargo), 'clippy', '--locked', '--offline', '--all-targets', '--', '-D', 'warnings'],
                  [str(cargo), 'test', '--locked', '--offline']]
        planned = work.create('Independent fixture feature; no real product or download.', checks,
                              max_invocations=5, fix_limit=1, check_network='loopback')
        if legacy:
            # Reproduce the old coordinator behavior through normal calls, with
            # only the newly added classifier disabled on this owned fixture.
            with mock.patch('delivery.check_prerequisites.offline_cargo_failure', return_value=None):
                work.approve(work.scope_digest(planned), 'Synthetic fixture scope reviewer')
        else:
            work.approve(work.scope_digest(planned), 'Synthetic fixture scope reviewer')
        return type('Case', (), dict(base=base, target=target, cargo=cargo, ready=ready,
                                    executor=executor, work=work, service=CheckPrerequisites(work)))()

    @staticmethod
    def snapshot(case):
        return {'state': case.work.state_path.read_bytes(), 'source': source_fingerprint(case.target),
                'roles': list(case.executor.calls),
                'manifest': (case.target / 'Cargo.toml').read_bytes(),
                'lock': (case.target / 'Cargo.lock').read_bytes()}

    def attach(self, case):
        import test_blocked_run_recovery_independent as http_fixture
        helper = http_fixture.RecoveryIndependent()
        self.addCleanup(helper.doCleanups)
        return helper.attach(case)

    def detail(self, case):
        status, response, _ = case.request('/api/projects/project-1/runs/cache-fixture')
        self.assertEqual(status, 200, response)
        return response['run']

    def post(self, case, body):
        return case.request('/api/projects/project-1/runs/cache-fixture/actions', body)

    def wait_job(self, case):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            status, response, _ = case.request('/api/job')
            self.assertEqual(status, 200, response)
            job = response.get('job')
            if job and job['status'] != 'running':
                return job
            time.sleep(.02)
        self.fail('Owned prerequisite fixture job did not finish in its bound.')

    def test_exact_failure_stops_before_repair_and_view_is_read_only(self):
        case = self.build()
        state = case.work.load()
        self.assertEqual((state['status'], state['phase'], state['blocked_kind']),
                         ('blocked', 'checks', 'prerequisite'))
        self.assertEqual(case.executor.calls, ['product_lead', 'engineer'])
        self.assertEqual(state['fix_rounds'], 0)
        before = self.snapshot(case)
        value = case.service.view()
        self.assertTrue(value['available'], value)
        self.assertTrue(value['can_prepare'])
        self.assertFalse(value['can_restore'])
        self.assertEqual((value['package'], value['version']), ('ab_glyph', '0.2.32'))
        self.assertEqual(value['packages_count'], 1)
        self.assertEqual(self.snapshot(case), before)

    def test_current_legacy_limit_case_gets_review_without_refunding_history(self):
        case = self.build(legacy=True)
        state = case.work.load()
        self.assertEqual((state['status'], state['phase'], state['blocked_kind']),
                         ('blocked', 'checks', 'limit'))
        self.assertEqual(len(state['attempts']), 3)
        self.assertEqual(state['fix_rounds'], 1)
        before = self.snapshot(case)
        review = case.service.review(state['expected_fingerprint'])
        value = case.service.view()
        self.assertEqual(value['review']['review_hash'], review['review_hash'])
        self.assertTrue(value['can_restore'])
        self.assertEqual(self.snapshot(case), before)
        self.assertIn('no build', review['effects'])
        self.assertNotIn('acceptance', state)

    def test_restore_needs_exact_review_actor_candidate_and_unchanged_binary(self):
        for variant in ('hash', 'candidate', 'actor', 'binary', 'source'):
            with self.subTest(variant=variant):
                case = self.build(legacy=True)
                candidate = case.work.load()['expected_fingerprint']
                review = case.service.review(candidate)
                token, actor = review['review_hash'], 'Synthetic reviewed cache operator'
                if variant == 'hash': token = '0' * 64
                elif variant == 'candidate': candidate = '0' * 64
                elif variant == 'actor': actor = ' '
                elif variant == 'binary': case.cargo.write_text(case.cargo.read_text() + '\n# changed executable\n')
                elif variant == 'source': (case.target / 'src/main.rs').write_text('fn main() { println!("changed"); }\n')
                before = self.snapshot(case)
                with mock.patch.object(case.service, '_run_fetch') as fetch:
                    with self.assertRaises((WorkError, OSError, ValueError)):
                        case.service.restore(candidate, token, actor)
                    fetch.assert_not_called()
                self.assertEqual(self.snapshot(case), before)

    def test_unknown_or_mixed_diagnostic_does_not_offer_cache_recovery(self):
        from delivery.check_prerequisites import offline_cargo_failure
        for output in (DIAGNOSTIC + 'error[E0308]: source mismatch\n',
                       'error: failed to download `ab_glyph v0.2.32`\nnetwork unavailable\n',
                       DIAGNOSTIC.replace('ab_glyph', 'other_crate'),
                       'error[E0308]: this is a source defect\n'):
            with self.subTest(output=output):
                case = self.build(diagnostic=output)
                value = case.service.view()
                self.assertFalse(value['can_prepare'], value)
                self.assertFalse(value['can_restore'], value)
                if 'other_crate' not in output:
                    self.assertIsNone(offline_cargo_failure(case.work, case.work.load()))
                    self.assertEqual(len(case.executor.calls), 3)
                    self.assertEqual(case.work.load()['fix_rounds'], 1)

    def test_same_text_from_non_cargo_frozen_tool_does_not_gain_recovery(self):
        from delivery.check_prerequisites import offline_cargo_failure
        case = self.build(tool_name='not-cargo')
        self.assertIsNone(offline_cargo_failure(case.work, case.work.load()))
        self.assertFalse(case.service.view()['available'])
        self.assertEqual(len(case.executor.calls), 3)
        self.assertEqual(case.work.load()['fix_rounds'], 1)

    def test_stale_log_artifact_or_record_is_not_prerequisite_proof(self):
        from delivery.check_prerequisites import offline_cargo_failure
        for variant in ('stderr', 'stdout', 'candidate', 'argv', 'no_event'):
            with self.subTest(variant=variant):
                case = self.build(legacy=True)
                state = case.work.load()
                record = state['check_results'][1]
                if variant in ('stderr', 'stdout'):
                    (case.work.directory / record['directory'] / (variant + '.txt')).write_text('forged fixture text')
                elif variant == 'candidate': record['candidate'] = '0' * 64
                elif variant == 'argv': record['argv'] = [str(case.cargo), 'test']
                elif variant == 'no_event': state['events'] = [e for e in state['events'] if not (e.get('event') == 'check.finished' and e.get('detail') == record)]
                self.assertIsNone(offline_cargo_failure(case.work, state))

    def test_custom_source_graph_or_configuration_stays_outside_cache_restore(self):
        variants = [
            (MANIFEST + '\n[workspace]\n', LOCK),
            (MANIFEST.replace('ab_glyph = "=0.2.32"', 'ab_glyph = { path = "../outside" }'), LOCK),
            (MANIFEST, LOCK.replace('registry+https://github.com/rust-lang/crates.io-index', 'git+https://example.test/other')),
            (MANIFEST, LOCK.replace('01c0457472c38ea5bd1c3b5ada5e368271cb550be7a4ca4a0b4634e9913f6cc2', 'missing-checksum')),
        ]
        for manifest, lock in variants:
            with self.subTest(manifest=manifest, lock=lock):
                case = self.build(manifest=manifest, lock=lock)
                before = self.snapshot(case)
                self.assertFalse(case.service.view()['can_prepare'])
                self.assertFalse(case.service.view()['can_restore'])
                with self.assertRaises((WorkError, ValueError)):
                    case.service.review(case.work.load()['expected_fingerprint'])
                self.assertEqual(self.snapshot(case), before)

    def test_retry_unchanged_legacy_candidate_runs_no_role_or_repair_and_pauses_qa(self):
        case = self.build(legacy=True)
        before = copy.deepcopy(case.work.load())
        case.ready.touch()  # Explicit synthetic cache fixture, never a package download.
        roles = list(case.executor.calls)
        result = case.service.retry(before['expected_fingerprint'], 'Synthetic prerequisite resolved operator')
        after = case.work.load()
        self.assertTrue(result['passed'])
        self.assertEqual((result['AI_steps'], result['repair_rounds']), (0, 0))
        self.assertEqual(case.executor.calls, roles)
        self.assertEqual(after['attempts'], before['attempts'])
        self.assertEqual(after['fix_rounds'], before['fix_rounds'])
        self.assertEqual((after['status'], after['phase'], after['blocked_kind']), ('blocked', 'qa', 'prerequisite'))
        self.assertEqual(after['approval'], before['approval'])
        self.assertEqual(after.get('acceptance'), before.get('acceptance'))
        self.assertTrue(all(c['returncode'] == 0 for c in after['check_results']))
        self.assertEqual(after['definition'], before['definition'])

    def test_retry_still_missing_cache_does_not_repeat_engineering(self):
        case = self.build(legacy=True)
        before = copy.deepcopy(case.work.load())
        result = case.service.retry(before['expected_fingerprint'], 'Synthetic retry operator')
        after = case.work.load()
        self.assertFalse(result['passed'])
        self.assertEqual((after['status'], after['phase']), ('blocked', 'checks'))
        self.assertEqual(after['attempts'], before['attempts'])
        self.assertEqual(after['fix_rounds'], before['fix_rounds'])
        self.assertEqual(len(case.executor.calls), 3)

    def test_exact_restore_uses_snapshot_and_requires_a_separate_check_retry(self):
        case = self.build(legacy=True)
        state = case.work.load()
        review = case.service.review(state['expected_fingerprint'])
        before = self.snapshot(case)
        fetched = []
        def fetch(spec, output):
            fetched.append(spec)
            self.assertNotEqual(spec['target'], str(case.target))
            self.assertEqual((Path(spec['target']) / 'Cargo.toml').read_bytes(), before['manifest'])
            self.assertEqual((Path(spec['target']) / 'Cargo.lock').read_bytes(), before['lock'])
            self.assertEqual(spec['review_hash'], review['review_hash'])
            self.assertEqual(spec['cargo']['packages'][0]['name'], 'ab_glyph')
            case.ready.touch()
            return {'returncode': 0, 'guest_started': True}
        with mock.patch.object(case.service, '_run_fetch', side_effect=fetch) as execute:
            view = case.service.restore(state['expected_fingerprint'], review['review_hash'], 'Synthetic download operator')
            self.assertEqual(execute.call_count, 1)
        self.assertEqual(view['status'], 'restored')
        self.assertTrue(view['can_retry'])
        self.assertEqual(self.snapshot(case), before)
        self.assertEqual(len(fetched), 1)
        with mock.patch.object(case.service, '_run_fetch') as execute:
            with self.assertRaises(WorkError):
                case.service.restore(state['expected_fingerprint'], review['review_hash'], 'Synthetic duplicate operator')
            execute.assert_not_called()
        self.assertEqual(self.snapshot(case), before)

    def test_interrupted_restore_is_visible_and_never_automatically_replayed(self):
        case = self.build(legacy=True)
        state = case.work.load()
        review = case.service.review(state['expected_fingerprint'])
        before = self.snapshot(case)
        with mock.patch.object(case.service, '_run_fetch', side_effect=KeyboardInterrupt('Synthetic controlled interruption')):
            with self.assertRaises(KeyboardInterrupt):
                case.service.restore(state['expected_fingerprint'], review['review_hash'], 'Synthetic interrupted operator')
        view = case.service.view()
        self.assertEqual(view['status'], 'interrupted')
        for key in ('can_prepare', 'can_restore', 'can_retry'):
            self.assertFalse(view[key], key)
        for action in (lambda: case.service.review(state['expected_fingerprint']),
                       lambda: case.service.retry(state['expected_fingerprint'], 'Synthetic retry operator'),
                       lambda: case.service.restore(state['expected_fingerprint'], review['review_hash'], 'Synthetic repeat operator')):
            with self.assertRaises(WorkError): action()
        self.assertEqual(self.snapshot(case), before)

    def test_custom_cargo_config_and_pending_extension_do_not_authorize_cache_actions(self):
        case = self.build(config='[source.crates-io]\nreplace-with = "unreviewed"\n')
        self.assertFalse(case.service.view()['can_prepare'])
        self.assertFalse(case.service.view()['can_restore'])
        before = self.snapshot(case)
        with self.assertRaises(WorkError):
            case.service.review(case.work.load()['expected_fingerprint'])
        self.assertEqual(self.snapshot(case), before)
        case = self.build(legacy=True)
        state = case.work.load()
        state['extensions'] = [{'approval': None}]
        with self.assertRaises(WorkError):
            case.service._eligible(state, state['expected_fingerprint'])

    def test_http_projects_verified_cache_failure_ahead_of_capacity_and_requires_consent(self):
        case = self.attach(self.build(legacy=True))
        before = self.snapshot(case)
        run = self.detail(case)
        self.assertTrue(run['check_prerequisites']['available'])
        self.assertEqual(run['recovery']['next']['target'], 'check-prerequisites')
        self.assertNotEqual(run['recovery']['next']['label'], 'Review capacity')
        status, response, _ = case.request('/api/projects/project-1/runs')
        self.assertEqual(status, 200, response)
        summary = next(item for item in response['runs'] if item['id'] == 'cache-fixture')
        self.assertEqual(summary['recovery']['next']['target'], 'check-prerequisites')
        self.assertEqual(summary['presentation']['guidance']['target'], 'check-prerequisites')
        status, response, _ = self.post(case, {'action': 'prepare-check-prerequisites', 'candidate': run['candidate']})
        self.assertEqual(status, 202, response)
        self.assertEqual(self.wait_job(case)['status'], 'completed')
        run = self.detail(case)
        review = run['check_prerequisites']['review']
        self.assertTrue(review['review_hash'])
        self.assertEqual(self.snapshot(case), before)
        body = dict(action='restore-check-prerequisites', candidate=run['candidate'],
                    review_hash=review['review_hash'], actor='Synthetic HTTP operator', confirmed=True)
        for variant in ('missing', 'false', 'string'):
            invalid = dict(body)
            if variant == 'missing': invalid.pop('confirmed')
            elif variant == 'false': invalid['confirmed'] = False
            else: invalid['confirmed'] = 'true'
            with self.subTest(variant=variant), mock.patch('delivery.check_prerequisites.CheckPrerequisites._run_fetch') as fetch:
                status, response, _ = self.post(case, invalid)
                self.assertIn(status, (400, 409), response)
                fetch.assert_not_called()
        self.assertEqual(self.snapshot(case), before)

    def test_http_busy_restore_blocks_duplicate_then_frozen_retry_stays_no_ai(self):
        case = self.attach(self.build(legacy=True))
        before = copy.deepcopy(case.work.load())
        review = case.service.review(before['expected_fingerprint'])
        entered, release = threading.Event(), threading.Event()
        def fetch(spec, output):
            entered.set()
            if not release.wait(5): raise RuntimeError('Synthetic fixture hold expired.')
            case.ready.touch()
            return {'returncode': 0, 'guest_started': True}
        body = dict(action='restore-check-prerequisites', candidate=before['expected_fingerprint'],
                    review_hash=review['review_hash'], actor='Synthetic HTTP operator', confirmed=True)
        with mock.patch('delivery.check_prerequisites.CheckPrerequisites._run_fetch', side_effect=fetch) as execute:
            try:
                status, response, _ = self.post(case, body)
                self.assertEqual(status, 202, response)
                self.assertTrue(entered.wait(3))
                status, response, _ = self.post(case, body)
                self.assertEqual(status, 409, response)
                self.assertEqual(execute.call_count, 1)
            finally:
                release.set()
            self.assertEqual(self.wait_job(case)['status'], 'completed')
        self.assertEqual(self.detail(case)['check_prerequisites']['status'], 'restored')
        self.assertEqual(case.work.load()['attempts'], before['attempts'])
        self.assertEqual(case.work.load()['check_results'], before['check_results'])
        status, response, _ = self.post(case, dict(action='retry-prerequisite-checks',
            candidate=before['expected_fingerprint'], actor='Synthetic check retry operator'))
        self.assertEqual(status, 202, response)
        self.assertEqual(self.wait_job(case)['status'], 'completed')
        after = case.work.load()
        self.assertEqual((after['status'], after['phase']), ('blocked', 'qa'))
        self.assertEqual(after['attempts'], before['attempts'])
        self.assertEqual(after['fix_rounds'], before['fix_rounds'])
        self.assertEqual(len(case.executor.calls), 3)
        self.assertEqual(after['definition'], before['definition'])


if __name__ == '__main__':
    unittest.main()
