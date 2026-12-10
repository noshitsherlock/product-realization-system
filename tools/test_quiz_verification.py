#!/usr/bin/env python3
"""Trusted quiz setup contracts. Synthetic roles; no actual product dependency."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import subprocess
import struct
import zlib
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools'), str(ROOT / 'adapters/web')]

from delivery.browser_verification import BrowserVerification
from delivery.host_verification import HostVerification
from delivery.quiz_verification import CHECKS, JOIN_URL, MANUAL_CHECKS, QuizVerification
from delivery.work import WorkError, source_fingerprint
from jul_quiz_qr import decode_png
from jul_quiz_runner import independently_match, interpreter_runtime_root
import test_work_coordinator as fixture


class QuizVerificationTests(unittest.TestCase):
    def build(self):
        case = fixture.CoordinatorTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        # Interface markers are fixture data, not a purported runnable quiz.
        for name, text in {
            'app.py': '# def make_server( join_url db_path\n',
            'quiz.py': '# class Quiz def participant( def progress( def submit(\n',
            'qr.py': '# def png(\n',
            'static/index.html': 'guest-view join-template quiz-template',
            'static/host.html': 'join-qr join-link joined completed',
        }.items():
            path = case.target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        case.executor.overrides['qa'] = dict(copy.deepcopy(fixture.QA), verdict='blocked',
                                             blockers=['Actual browser observation remains missing.'])
        case.start()
        case.approve()
        self.assertEqual((case.work.load()['status'], case.work.load()['phase']), ('blocked', 'qa'))
        return case

    def ready(self):
        self.enterContext(mock.patch.object(BrowserVerification, 'eligible', return_value=True))
        self.enterContext(mock.patch('delivery.quiz_verification.toolkit_status', return_value={'available': True}))
        # Manual evidence behavior has its own independent contracts. This
        # fixture deliberately has no physical-device criteria or observations.
        self.enterContext(mock.patch('delivery.event_observations.EventObservations.require'))

    def test_reads_and_prepare_do_not_start_roles_edit_source_or_invent_manual_proof(self):
        case = self.build()
        self.ready()
        before = case.work.state_path.read_bytes()
        original = source_fingerprint(case.target)
        calls = list(case.executor.calls)
        setup = QuizVerification(case.work)
        view = setup.view()
        self.assertTrue(view['supported'])
        self.assertTrue(view['can_prepare'])
        self.assertEqual([x['status'] for x in view['manual_checks']], ['pending', 'pending'])
        result = setup.prepare(original, 'Synthetic setup reviewer')
        self.assertEqual(result['id'], 'jul-quiz-browser-v1')
        self.assertTrue(result['can_run'])
        self.assertEqual(case.work.state_path.read_bytes(), before)
        self.assertEqual(source_fingerprint(case.target), original)
        self.assertEqual(case.executor.calls, calls)
        host = HostVerification(case.work)
        frozen = host._recipe()['definition']
        self.assertNotIn('spec.json', frozen['files'])
        self.assertEqual(set(frozen['files']), {'quiz-spec.json', 'jul_quiz_runner.py', 'jul_quiz_qr.py', 'runner.py'})
        self.assertEqual(frozen['argv'][1], '{recipe_root}/jul_quiz_runner.py')
        self.assertEqual(len(frozen['checks']), len(CHECKS))
        self.assertTrue(all(x['id'] not in {'event-phone', 'projector-brand'} for x in frozen['checks']))
        self.assertEqual(frozen['timeout_seconds'], 480)
        spec = json.loads((setup.directory / 'quiz-spec.json').read_text())
        self.assertEqual(spec['join_url'], JOIN_URL)
        self.assertEqual(spec['candidate'], original)
        self.assertTrue(all(not name.startswith('.local/') for name in (x['path'] for x in spec['manifest'])))

    def test_unknown_interface_and_nonstarter_refuse_without_preparing_recipe(self):
        case = self.build()
        self.assertFalse(QuizVerification(case.work).view()['supported'])
        self.ready()
        (case.target / 'app.py').write_text('# unrelated app')
        with self.assertRaises(WorkError):
            QuizVerification(case.work).prepare(case.work.load()['expected_fingerprint'], 'Synthetic reviewer')
        self.assertFalse(HostVerification(case.work).configured)

    def test_candidate_actor_and_toolkit_refusal_preserve_state_and_calls(self):
        for mode in ('stale', 'source', 'empty-actor', 'control-actor', 'toolkit'):
            with self.subTest(mode=mode):
                case = self.build()
                with mock.patch.object(BrowserVerification, 'eligible', return_value=True), mock.patch(
                        'delivery.quiz_verification.toolkit_status', return_value={'available': mode != 'toolkit'}):
                    before = case.work.state_path.read_bytes()
                    calls = list(case.executor.calls)
                    candidate = case.work.load()['expected_fingerprint']
                    actor = '' if mode == 'empty-actor' else 'bad\nactor' if mode == 'control-actor' else 'Synthetic reviewer'
                    if mode == 'source':
                        (case.target / 'feature.txt').write_text('changed')
                    with self.assertRaises(WorkError):
                        QuizVerification(case.work).prepare('0' * 64 if mode == 'stale' else candidate, actor)
                    self.assertEqual(case.work.state_path.read_bytes(), before)
                    self.assertEqual(case.executor.calls, calls)
                    self.assertFalse(HostVerification(case.work).configured)

    def test_tracked_runtime_is_not_copied_and_database_or_private_source_refuses(self):
        for name in ('.local/quiz.sqlite3', 'export.sqlite3', 'secret.key', 'auth.json'):
            with self.subTest(name=name):
                case = self.build()
                self.ready()
                path = case.target / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b'ORIGINAL USER DATA MUST NOT ENTER VERIFIER')
                subprocess.run(['git', '-C', str(case.target), 'add', '-f', name], check=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                # Set up a fresh fixture run against this pre-existing source;
                # do not mutate a protected candidate to manufacture eligibility.
                from delivery.work import Coordinator
                work = Coordinator(case.target, 'runtime-safety', case.executor)
                work.create('Synthetic source-safety fixture.', case.checks)
                state = work.load()
                work.approve(work.scope_digest(state), 'Synthetic scope reviewer')
                source = source_fingerprint(case.target)
                setup = QuizVerification(work)
                if name.startswith('.local/'):
                    setup.prepare(source, 'Synthetic reviewer')
                    spec = json.loads((setup.directory / 'quiz-spec.json').read_text())
                    self.assertNotIn(name, [x['path'] for x in spec['manifest']])
                else:
                    with self.assertRaises(WorkError):
                        setup.prepare(source, 'Synthetic reviewer')
                    self.assertFalse(HostVerification(work).configured)
                self.assertEqual(path.read_bytes(), b'ORIGINAL USER DATA MUST NOT ENTER VERIFIER')

    def test_source_and_spec_symlinks_refuse(self):
        for mode in ('source', 'spec'):
            with self.subTest(mode=mode):
                case = self.build()
                self.ready()
                setup = QuizVerification(case.work)
                if mode == 'source':
                    (case.target / 'app.py').unlink()
                    (case.target / 'app.py').symlink_to(case.target / 'README.md')
                else:
                    setup.directory.mkdir()
                    (setup.directory / 'quiz-spec.json').symlink_to(case.target / 'README.md')
                with self.assertRaises((WorkError, OSError)):
                    setup.prepare(case.work.load()['expected_fingerprint'], 'Synthetic reviewer')
                self.assertFalse(HostVerification(case.work).configured)

    def test_independent_scoring_does_not_import_candidate_matching(self):
        responses = [[0] * 20, [0] * 19 + [1], [1] * 20, [1] * 18 + [0, 0], [0] * 10 + [1] * 10]
        self.assertEqual(independently_match(responses), [[0, 1, 4], [2, 3]])
        self.assertEqual(independently_match([[0] * 20 for _ in range(4)]), [[0, 1], [2, 3]])

    def test_frozen_child_prefix_is_independent_of_resolved_outer_python(self):
        prefix = ROOT / '.venv'
        with mock.patch('jul_quiz_runner.subprocess.check_output', return_value=str(prefix) + '\n') as query:
            self.assertEqual(interpreter_runtime_root('/managed/.venv/bin/python', {'OWNED': 'yes'}), prefix.resolve())
        query.assert_called_once_with(
            ['/managed/.venv/bin/python', '-I', '-c', 'import sys; print(sys.prefix)'],
            env={'OWNED': 'yes'}, text=True, timeout=5)

    def test_fixed_png_exact_payload_and_independent_ecc_corruption(self):
        expected = {1: 'http://10.0.0.1/', 2: 'http://192.168.53.20:59731/', 3: JOIN_URL}
        for version, payload in expected.items():
            with self.subTest(version=version):
                raw = (ROOT / f'tools/fixtures/jul-quiz-join-v{version}.png').read_bytes()
                self.assertEqual(decode_png(raw), payload)
                chunks, offset, pixels, width = [], 8, b'', 0
                while offset < len(raw):
                    size, kind = struct.unpack_from('>I4s', raw, offset)
                    data = raw[offset + 8:offset + 8 + size]
                    chunks.append((kind, data))
                    if kind == b'IHDR':
                        width = struct.unpack_from('>I', data)[0]
                    if kind == b'IDAT':
                        pixels += data
                    offset += size + 12
                decoded = bytearray(zlib.decompress(pixels))
                # Bottom-right data module, outside finder/alignment/format regions.
                for y in range(width - 40, width - 32):
                    for x in range(width - 40, width - 32):
                        decoded[y * (width + 1) + x + 1] ^= 255
                def chunk(kind, data):
                    return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
                altered, inserted = raw[:8], False
                for kind, data in chunks:
                    if kind == b'IDAT':
                        if inserted:
                            continue
                        data, inserted = zlib.compress(decoded), True
                    altered += chunk(kind, data)
                with self.assertRaisesRegex(ValueError, 'correction|syndrome|ECC|Reed'):
                    decode_png(altered)
                invalid_crc = bytearray(raw)
                invalid_crc[29] ^= 1
                with self.assertRaisesRegex(ValueError, 'checksum'):
                    decode_png(bytes(invalid_crc))

    def test_decoder_refuses_nonimages_and_unsupported_dimensions(self):
        for value in (b'', b'not png', b'\x89PNG\r\n\x1a\n', b'\x89PNG\r\n\x1a\n' + b'X' * (1024 * 1024)):
            with self.subTest(length=len(value)), self.assertRaises(ValueError):
                decode_png(value)


if __name__ == '__main__':
    unittest.main()
