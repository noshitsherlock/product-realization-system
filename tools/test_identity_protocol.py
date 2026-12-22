#!/usr/bin/env python3
"""Identity guard keeps exact package protocol identifiers distinct from owners.

Raw negative examples live in the existing explicit fixture-data allowlist;
no test case is encoded or split to evade the production scanner.
"""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import check_identity


class ProtocolIdentityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.examples = json.loads((ROOT / 'tools/fixtures/identity-protocol/cases.json').read_text())

    def test_exact_canonical_protocol_tokens_are_allowed(self):
        for line in self.examples['allowed']:
            with self.subTest(line=line):
                self.assertEqual(check_identity.line_identity_violations(line), [])

    def test_lookalikes_other_repositories_and_owners_still_fail(self):
        for line in self.examples['rejected']:
            with self.subTest(line=line):
                self.assertTrue(check_identity.line_identity_violations(line))

    def test_real_scanner_accepts_protocol_but_rejects_mixed_line_and_owner(self):
        with tempfile.TemporaryDirectory() as name:
            target = Path(name)
            (target / 'core').mkdir()
            source = target / 'core/registry.env'
            source.write_text(self.examples['allowed'][1] + '\n')
            with mock.patch.object(check_identity, 'ROOT', target):
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertEqual(check_identity.main(), 0)
                for line in self.examples['rejected']:
                    source.write_text(line + '\n')
                    with self.subTest(line=line), contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(check_identity.main(), 1)

    def test_existing_explicit_fixture_allowlist_is_unchanged(self):
        self.assertTrue(check_identity.is_allowed('tools/fixtures/identity-protocol/cases.json'))
        self.assertFalse(check_identity.is_allowed('delivery/identity-protocol.py'))
        self.assertFalse(check_identity.is_allowed('tools/test_identity_protocol.py'))
        self.assertEqual(len(check_identity.CANONICAL_PROTOCOL_IDENTIFIERS), 1)


if __name__ == '__main__':
    unittest.main()
