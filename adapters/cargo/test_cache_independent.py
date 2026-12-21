"""Independent fixed-fetch boundary checks; no sandbox, Cargo or network is run."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import tempfile
import tomllib
import unittest
from unittest import mock
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from adapters.cargo import cache


class CacheBoundaryIndependent(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        target = self.base / 'owned-output/source'
        target.mkdir(parents=True)
        home = self.base / 'cargo-home'
        home.mkdir()
        binary = self.base / 'cargo'
        binary.write_text('Synthetic executable bytes; never run.\n')
        core = self.base / 'core'
        core.mkdir()
        (core / 'delivery').mkdir()
        (core / 'README.md').write_text('Synthetic core source.\n')
        (target / 'Cargo.toml').write_text('[package]\nname="fixture"\nversion="0.1.0"\n')
        (target / 'Cargo.lock').write_text('version=4\n')
        self.spec = dict(target=str(target), output=str(target.parent),
            original=str(self.base / 'original-product'), original_git=str(self.base / 'original-git'),
            core=str(core), review_hash='a' * 64,
            cargo=dict(cargo_home=str(home), cargo=str(binary),
                       manifest_sha256=self.sha(target / 'Cargo.toml'),
                       lock_sha256=self.sha(target / 'Cargo.lock'),
                       cargo_sha256=self.sha(binary),
                       worker_sha256=self.sha(Path(cache.__file__))))

    @staticmethod
    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def test_command_is_fixed_locked_fetch_under_a_registry_only_readonly_source_profile(self):
        command = cache.sandbox_command(self.spec, binary='fixture-codex-not-executed')
        self.assertEqual(command[0], 'fixture-codex-not-executed')
        self.assertEqual(command[-5:], [self.spec['cargo']['cargo'], 'fetch', '--locked', '--manifest-path',
                                       str(Path(self.spec['target']) / 'Cargo.toml')])
        self.assertEqual(command[command.index('-C') + 1], self.spec['target'])
        profile = tomllib.loads(command[command.index('-c') + 1])['permissions']['delivery-cache']
        self.assertEqual(profile['extends'], ':read-only')
        network = profile['network']
        self.assertTrue(network['enabled'])
        self.assertFalse(network['allow_local_binding'])
        self.assertFalse(network['allow_upstream_proxy'])
        self.assertEqual(network['domains'], {'index.crates.io': 'allow', 'static.crates.io': 'allow'})
        files = profile['filesystem']
        for key in ('original', 'original_git'):
            self.assertEqual(files[self.spec[key]], 'deny')
        for entry in Path(self.spec['core']).iterdir():
            self.assertEqual(files[str(entry)], 'deny')
        self.assertEqual(files[self.spec['target']], 'read')
        home = self.spec['cargo']['cargo_home']
        self.assertEqual(files[home], 'read')
        self.assertEqual(files[str(Path(home) / 'registry')], 'write')
        for name in ('credentials', 'credentials.toml', 'config', 'config.toml'):
            self.assertEqual(files[str(Path(home) / name)], 'deny')

    def test_reviewed_input_changes_are_rejected_before_fetch(self):
        cache._validate(self.spec)
        for field in ('manifest_sha256', 'lock_sha256', 'cargo_sha256', 'worker_sha256'):
            spec = copy.deepcopy(self.spec)
            spec['cargo'][field] = '0' * 64
            with self.subTest(field=field), self.assertRaises(ValueError):
                cache._validate(spec)

    def test_snapshot_ancestor_home_configuration_and_linked_cache_are_rejected(self):
        target, home = Path(self.spec['target']), Path(self.spec['cargo']['cargo_home'])
        for path in (target / '.cargo/config.toml', target.parent / 'rust-toolchain.toml', home / 'config.toml'):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('Synthetic unsupported override')
            with self.subTest(path=path), self.assertRaises(ValueError):
                cache._validate(self.spec)
            path.unlink()
        outside = self.base / 'outside-cache'
        outside.mkdir()
        (home / 'registry').symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ValueError):
            cache._validate(self.spec)

    def test_cache_size_reader_does_not_follow_links_or_remove_existing_data(self):
        root = self.base / 'registry'
        root.mkdir()
        outside = self.base / 'outside'
        outside.mkdir()
        (outside / 'private.txt').write_bytes(b'x' * 100)
        (root / 'owned.crate').write_bytes(b'12345')
        (root / 'linked-dir').symlink_to(outside, target_is_directory=True)
        (root / 'linked-file').symlink_to(outside / 'private.txt')
        self.assertEqual(cache._cache_bytes(root), 5)
        self.assertEqual((root / 'owned.crate').read_bytes(), b'12345')
        self.assertEqual((outside / 'private.txt').read_bytes(), b'x' * 100)


if __name__ == '__main__':
    unittest.main()
