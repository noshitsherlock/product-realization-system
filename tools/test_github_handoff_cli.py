"""CLI publication is model-free and leaves external effects to explicit actions."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tools')]
from delivery.cli import cmd_work
from delivery.work_cli import register_work_parser


class GitHubCLITests(unittest.TestCase):
    def parser(self):
        parser = argparse.ArgumentParser()
        register_work_parser(parser.add_subparsers(), cmd_work)
        return parser

    def test_handoff_and_retirement_actions_are_model_free(self):
        actions = [('github-status', []),
            ('review-github', ['--upstream', 'owner/app', '--push-repository', 'contributor/app',
                '--branch', 'factory/feature', '--title', 'Feature', '--body-file', '/outside/body.txt']),
            ('publish-github', ['--review-hash', 'a'*64, '--candidate', 'b'*64, '--actor', 'Reviewer']),
            ('reconcile-github', ['--review-hash', 'a'*64, '--actor', 'Reviewer']),
            ('github-sync-status', []), ('github-sync-check', []), ('github-sync-review', []),
            ('github-sync-update', ['--review-hash', 'a'*64, '--actor', 'Reviewer']),
            ('github-sync-reconcile', ['--actor', 'Reviewer']),
            ('retire', ['--candidate', 'b'*64, '--actor', 'Reviewer', '--reason', 'Stopped work is superseded'])]
        for action, extra in actions:
            with self.subTest(action=action):
                args = self.parser().parse_args(['work', action, '--target', '/product', '--id', 'feature-1', *extra])
                with mock.patch('delivery.work_cli.handle_work', return_value=0) as handler, \
                        mock.patch('adapters.codex.executor.CodexExecutor', side_effect=AssertionError('No model runtime')):
                    self.assertEqual(cmd_work(args), 0)
                    handler.assert_called_once_with(args, None)

    def test_publication_requires_exact_review_and_actor(self):
        with self.assertRaises(SystemExit), mock.patch('sys.stderr'):
            self.parser().parse_args(['work', 'publish-github', '--target', '/product', '--id', 'feature-1'])


if __name__ == '__main__': unittest.main()
