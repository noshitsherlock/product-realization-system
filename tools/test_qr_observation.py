#!/usr/bin/env python3
"""Pure decoder parity preserves the immutable already-reviewed technical helper."""
from pathlib import Path
import hashlib
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from delivery.qr_observation import decode_png

LEGACY_SHA256 = '423dc5681647e773d78e649f94663d1fa6b342941dea64e643cd40cbd8c74e54'


class QRCompatibilityTests(unittest.TestCase):
    def test_core_utility_is_identical_to_frozen_legacy_decoder(self):
        legacy = (ROOT / 'adapters/web/jul_quiz_qr.py').read_bytes()
        core = (ROOT / 'delivery/qr_observation.py').read_bytes()
        self.assertEqual(hashlib.sha256(legacy).hexdigest(), LEGACY_SHA256)
        self.assertEqual(core, legacy)

    def test_core_decoder_reads_frozen_public_url_fixtures(self):
        for name, url in [('guided-private-join.png', 'http://192.168.10.2:45678/'),
                          ('guided-loopback-join.png', 'http://127.0.0.1:45679/')]:
            with self.subTest(name=name):
                self.assertEqual(decode_png((ROOT / 'tools/fixtures' / name).read_bytes()), url)
        for invalid in (b'not PNG', b'\x89PNG\r\n\x1a\n', b'x' * (1024 * 1024 + 1)):
            with self.assertRaises(ValueError):
                decode_png(invalid)


if __name__ == '__main__':
    unittest.main()
