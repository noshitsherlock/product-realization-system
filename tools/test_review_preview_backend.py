#!/usr/bin/env python3
"""Review preview source/check authority and shared manager dispatch contracts."""
from pathlib import Path
import copy
import sys
import tempfile
import subprocess
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from delivery.project_preview import PreviewManager
from delivery.review_preview import ReviewPreview, private_ipv4, network_check
from delivery.work import WorkError
import test_review_preview_independent as fixtures


class ReviewBackendTests(unittest.TestCase):
    def build(self):
        owner = fixtures.ReviewAuthorityIndependentTests()
        fixture = owner.build()
        self.addCleanup(owner.doCleanups)
        return fixture

    def test_exact_frozen_checks_are_needed_even_when_source_identity_matches(self):
        case, _, _, _, preview, *_ = self.build()
        state = case.work.load()
        candidate = state['expected_fingerprint']
        preview.authorize(candidate)
        for mutate in (
                lambda value: value['check_results'][0].update(returncode=1),
                lambda value: value['check_results'][0].update(candidate='0' * 64),
                lambda value: value['check_results'][0].update(argv=['unreviewed-command']),
                lambda value: value.update(check_results=[]),
                lambda value: value.update(events=[event for event in value['events'] if event['event'] != 'checks.passed']),
                lambda value: value.update(status='running'),
                lambda value: value.update(acceptance={'candidate': candidate})):
            changed = copy.deepcopy(state)
            mutate(changed)
            with mock.patch.object(case.work, 'load', return_value=changed), self.assertRaises(WorkError):
                preview.authorize(candidate)

    def test_changed_check_artifact_refuses_launch_but_owned_stop_is_available(self):
        case, _, _, _, preview, manager, _, record = self.build()
        state = case.work.load()
        before = copy.deepcopy(state)
        candidate = state['expected_fingerprint']
        output = case.work.directory / state['check_results'][0]['directory'] / 'stdout.txt'
        output.write_text('changed output after checks\n')
        with self.assertRaises(WorkError):
            preview.authorize(candidate)
        view = preview.view()
        self.assertFalse(view['can_start'])
        self.assertTrue(view['can_stop'])
        preview.stop(record['candidate'])
        manager.stop.assert_called_once()
        self.assertEqual(case.work.load(), before)

    def test_shared_manager_keeps_accepted_and_review_authority_separate(self):
        with tempfile.TemporaryDirectory() as temporary:
            accepted = mock.Mock(side_effect=WorkError('not accepted'))
            review = mock.Mock(side_effect=WorkError('not ready for review'))
            manager = PreviewManager(Path(temporary) / 'previews', accepted, authorize_review=review)
            self.addCleanup(manager.close)
            with mock.patch('delivery.project_preview.subprocess.Popen') as launch:
                with self.assertRaises(WorkError):
                    manager.start('project', 'run', '0' * 64)
                review.assert_not_called()
                with self.assertRaises(WorkError):
                    manager.start('project', 'run', '0' * 64, purpose='review')
                accepted.assert_called_once()
                review.assert_called_once()
                launch.assert_not_called()
            self.assertFalse((Path(temporary) / 'previews').exists())

    def test_owned_preview_lifetime_lock_requires_stop_before_observation_recording(self):
        case, _, event, _, preview, _, _, _ = self.build()
        before = case.work.state_path.read_bytes()
        manager = PreviewManager(case.work.directory / 'test-preview-lock', mock.Mock())
        self.addCleanup(manager.close)
        item = {'snapshot': {'target': str(case.target)},
                'record': {'run_id': case.work.run_id}}

        def observe_while_preview_owns_target(unused):
            with self.assertRaisesRegex(WorkError, 'Another coordinator'):
                event.record(case.work.load()['expected_fingerprint'], 'not-a-receipt',
                             'event-phone', 'Synthetic operator', 'http://192.168.1.1:1234/',
                             'Not recorded: simulated lock check', 'None', True)
            self.assertEqual(case.work.state_path.read_bytes(), before)

        with mock.patch.object(manager, '_perform_owned', side_effect=observe_while_preview_owns_target) as worker:
            manager._perform(item)
            worker.assert_called_once()
        with case.work.locked():
            self.assertEqual(case.work.state_path.read_bytes(), before)

    def test_private_interfaces_have_no_public_loopback_or_special_range(self):
        for address in ('127.0.0.1', '0.0.0.0', '169.254.1.1', '8.8.8.8', '224.0.0.1', '::1', None, '192.168.1.2:4000', 3232235777, True, '192.168.01.2'):
            self.assertFalse(private_ipv4(address), address)
        for address in ('10.0.0.1', '172.16.0.1', '172.31.255.254', '192.168.1.2'):
            self.assertTrue(private_ipv4(address), address)


class FirewallDiagnosticTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        version = self.root / 'Python.framework/Versions/3.15'
        self.python = version / 'bin/python3.15'
        self.python.parent.mkdir(parents=True)
        self.python.touch()
        self.application = version / 'Resources/Python.app'
        self.application.mkdir(parents=True)
        self.tool = self.root / 'socketfilterfw'
        self.tool.touch()
        self.runtime = {'tools': {'python': {'path': str(self.python)}}}
        for patcher in (mock.patch('delivery.review_preview.sys.platform', 'darwin'),
                        mock.patch('delivery.review_preview.FIREWALL_TOOL', self.tool)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def reply(self, text, code=0):
        return SimpleNamespace(returncode=code, stdout=text, stderr='')

    def test_exact_application_block_is_readonly_and_produces_specific_steps(self):
        replies = [self.reply('Firewall is enabled. (State = 1)'),
                   self.reply('Incoming connection to ' + str(self.application) + ' is blocked.')]
        with mock.patch('delivery.review_preview.subprocess.run', side_effect=replies) as run:
            value = network_check(self.runtime)
        self.assertEqual(value['status'], 'blocked')
        self.assertEqual(value['application_path'], str(self.application))
        self.assertIn(str(self.application), ' '.join(value['steps']))
        self.assertEqual([call.args[0] for call in run.call_args_list], [
            [str(self.tool), '--getglobalstate'], [str(self.tool), '--getappblocked', str(self.application)]])
        for call in run.call_args_list:
            self.assertEqual(call.kwargs['timeout'], 2)
            self.assertEqual(set(call.kwargs['env']), {'PATH', 'LANG', 'LC_ALL'})
            self.assertEqual(call.kwargs['stdin'], subprocess.DEVNULL)

    def test_allowed_unknown_disabled_and_nonmac_do_not_claim_blocked(self):
        scenarios = [
            ([self.reply('Firewall is enabled. (State = 1)'), self.reply('Incoming connection to ' + str(self.application) + ' is permitted.')], 'allowed'),
            ([self.reply('Firewall is disabled. (State = 0)')], 'not_applicable'),
            ([self.reply('unrecognized status')], 'unknown'),
            ([self.reply('Firewall is enabled. (State = 1)'), self.reply('Incoming connection to /unrelated/Python.app is blocked.')], 'unknown'),
            ([self.reply('', 1)], 'unknown'),
        ]
        for replies, expected in scenarios:
            with self.subTest(expected=expected), mock.patch('delivery.review_preview.subprocess.run', side_effect=replies):
                self.assertEqual(network_check(self.runtime)['status'], expected)
        with mock.patch('delivery.review_preview.subprocess.run', side_effect=subprocess.TimeoutExpired('socketfilterfw', 2)):
            self.assertEqual(network_check(self.runtime)['status'], 'unknown')
        with mock.patch('delivery.review_preview.sys.platform', 'linux'), mock.patch('delivery.review_preview.subprocess.run') as run:
            self.assertEqual(network_check(self.runtime)['status'], 'not_applicable')
            run.assert_not_called()

    def test_blocked_enable_refuses_before_stopping_owned_local_preview(self):
        owner = fixtures.ReviewAuthorityIndependentTests()
        case, _, _, _, preview, manager, addresses, record = owner.build()
        self.addCleanup(owner.doCleanups)
        candidate = case.work.load()['expected_fingerprint']
        before = case.work.state_path.read_bytes()
        reviewed = preview.prepare_phone(candidate, addresses[0]['address'])
        blocked = {'status': 'blocked', 'application_path': str(self.application),
                   'reason': 'Exact runtime app blocked.', 'steps': ['Allow this application.']}
        allowed = dict(blocked, status='allowed', reason='Allowed at prior view.')
        with mock.patch('delivery.review_preview.network_check', side_effect=[blocked, allowed, blocked]) as diagnostic:
            view = preview.view()
            self.assertFalse(view['lan']['can_enable'])
            self.assertTrue(view['can_stop'])
            self.assertTrue(preview.view()['lan']['can_enable'])
            with self.assertRaisesRegex(WorkError, 'Exact runtime app blocked'):
                preview.enable_phone(candidate, reviewed['review_hash'], 'Fixture operator', True)
            self.assertEqual(diagnostic.call_count, 3)
        manager.restart.assert_not_called()
        manager.stop.assert_not_called()
        self.assertFalse((preview.directory / 'phone-approval.json').exists())
        self.assertEqual(case.work.state_path.read_bytes(), before)


class ManagerCaptureIdentityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.manager = PreviewManager(Path(temporary.name).resolve() / 'previews', mock.Mock())
        self.addCleanup(self.manager.close)
        self.addCleanup(self.manager._owned.clear)
        self.record = {'status': 'ready', 'project_id': 'project-one', 'run_id': 'test-run',
            'candidate': 'a' * 64, 'preview_id': 'b' * 32, 'purpose': 'review',
            'review_interface': 'jul-quiz-v1', 'source_fingerprint': 'a' * 64,
            'starter_id': 'local-web-v1', 'kind': 'web', 'url': 'http://127.0.0.1:12345/',
            'host_url': 'http://127.0.0.1:12345/host', 'participant_url': 'http://192.168.10.2:45678/',
            'network_enabled': True, 'lan': {'address': '192.168.10.2', 'port': 45678},
            'logs': {'stdout': '', 'stderr': ''}, 'updated_at': 'before-monitor-update'}
        self.item = {'record': self.record, 'runtime': {'starter_id': 'local-web-v1', 'files': {'manifest.json': '00'}},
                     'ownership_hash': 'f' * 64, 'process': SimpleNamespace(pid=4242, poll=lambda: None)}
        self.manager._owned['project-one'] = self.item

    def identity(self):
        return self.manager.capture_identity('project-one', 'test-run', 'a' * 64, 'b' * 32)

    def test_normal_monitor_updates_are_not_owner_replacement(self):
        before = self.identity()
        for index in range(3):
            with self.manager._lock:
                self.record['logs'] = {'stdout': 'normal monitor output ' + str(index), 'stderr': ''}
                self.manager._save(self.record)
            self.assertEqual(self.identity(), before)
        self.assertNotEqual(self.record['updated_at'], 'before-monitor-update')
        self.assertNotIn('logs', before['record'])
        self.assertNotIn('updated_at', before['record'])
        self.assertNotIn('worker_identity', self.manager.status('project-one'))
        self.assertNotIn('f' * 64, self.manager._record_path('project-one').read_text())
        # Returned snapshots cannot mutate the manager's subsequent authority.
        detached = self.identity()
        detached['record']['lan']['port'] = 1
        detached['runtime']['files']['manifest.json'] = 'changed'
        self.assertEqual(self.identity(), before)

    def test_owner_links_nonce_runtime_and_live_worker_replacements_remain_detectable(self):
        before = self.identity()
        for field, value in (('url', 'http://127.0.0.1:12346/'),
                ('host_url', 'http://127.0.0.1:12346/host'),
                ('participant_url', 'http://192.168.10.2:45679/'),
                ('source_fingerprint', 'c' * 64), ('network_enabled', False),
                ('lan', {'address': '192.168.10.2', 'port': 45679})):
            with self.subTest(field=field):
                original = self.record[field]
                self.record[field] = value
                self.assertNotEqual(self.identity(), before)
                self.record[field] = original
        self.item['ownership_hash'] = 'e' * 64
        self.assertNotEqual(self.identity(), before)
        self.item['ownership_hash'] = 'f' * 64
        self.item['runtime']['files']['manifest.json'] = 'changed'
        self.assertNotEqual(self.identity(), before)
        self.item['runtime']['files']['manifest.json'] = '00'
        # A different live controller with the same reported PID is still different.
        self.item['process'] = SimpleNamespace(pid=4242, poll=lambda: None)
        self.assertNotEqual(self.identity(), before)

    def test_changed_exact_owner_or_dead_controller_refuses(self):
        for field, value in (('status', 'stopped'), ('project_id', 'other-project'),
                ('run_id', 'other-run'), ('candidate', 'c' * 64), ('preview_id', 'd' * 32),
                ('purpose', 'accepted'), ('review_interface', 'unreviewed-interface')):
            with self.subTest(field=field):
                original = self.record[field]
                self.record[field] = value
                with self.assertRaises(WorkError):
                    self.identity()
                self.record[field] = original
        self.item['process'] = SimpleNamespace(pid=4242, poll=lambda: 0)
        with self.assertRaises(WorkError):
            self.identity()


if __name__ == '__main__':
    unittest.main()
