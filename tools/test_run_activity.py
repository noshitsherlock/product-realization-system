#!/usr/bin/env python3
"""Observed activity projection over disposable local logs; no provider invocation."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from delivery.run_activity import OUTPUT_BYTES, TAIL_BYTES, project_activity


class ActivityTests(unittest.TestCase):
    def capacity_notice(self):
        return {'type': 'error', 'message': 'Reconnecting... 2/5 (Selected model is at capacity. Please try a different model.)'}

    def test_live_capacity_notice_is_sanitized_waiting_without_mutation(self):
        self.write({'type': 'thread.started', 'thread_id': 'synthetic'}, {'type': 'turn.started'}, self.capacity_notice())
        before_state = json.dumps(self.state, sort_keys=True); before_log = self.log.read_bytes()
        view = project_activity(self.root, self.state, live=True)
        self.assertEqual(view['current']['status'], 'waiting')
        self.assertEqual(view['current']['label'], 'Waiting for AI capacity')
        self.assertEqual(view['current']['provider_wait'], {'reason': 'capacity', 'retrying': True})
        self.assertTrue(view['current']['live']); self.assertEqual(self.state['status'], 'running')
        self.assertNotIn('Reconnecting...', json.dumps(view))
        self.assertEqual(before_state, json.dumps(self.state, sort_keys=True)); self.assertEqual(before_log, self.log.read_bytes())

    def test_capacity_wait_clears_on_current_tool_progress_without_exposing_arguments(self):
        secret = 'never-project-tool-secret-or-reasoning'
        self.write(self.capacity_notice(), {'type': 'item.started', 'item': {'id': 'tool-current', 'type': 'tool_call', 'tool': 'exec', 'arguments': {'private': secret}}})
        view = project_activity(self.root, self.state, live=True)
        self.assertIsNone(view['current']['provider_wait']); self.assertEqual(view['current']['status'], 'running')
        self.assertNotIn(secret, json.dumps(view)); self.assertTrue(any(item['label'] == 'Agent used a tool' for item in view['items']))
        self.write(self.capacity_notice(), {'type': 'item.started', 'item': {'id': 'reasoning-current', 'type': 'reasoning', 'text': secret}})
        view = project_activity(self.root, self.state, live=True)
        self.assertIsNone(view['current']['provider_wait']); self.assertNotIn(secret, json.dumps(view))

    def test_saved_capacity_or_unknown_errors_do_not_claim_active_wait(self):
        self.write(self.capacity_notice())
        view = project_activity(self.root, self.state, live=False)
        self.assertIsNone(view['current']['provider_wait']); self.assertFalse(view['current']['live'])
        self.assertEqual(view['items'][-1]['status'], 'recorded')
        self.write(self.capacity_notice(), {'type': 'turn.completed', 'usage': {}})
        view = project_activity(self.root, self.state, live=True); self.assertIsNone(view['current']['provider_wait'])
        self.write({'type': 'error', 'message': 'unknown private error token=do-not-project'})
        view = project_activity(self.root, self.state, live=True)
        self.assertIsNone(view['current']['provider_wait']); self.assertNotIn('do-not-project', json.dumps(view))

    def test_revision_planning_does_not_inherit_the_previous_completed_stage(self):
        self.state['events'].extend([
            {'event': 'scope.requested'}, {'event': 'scope.revision_requested'},
        ])
        result = project_activity(self.root, self.state, live=True)
        stages = {item['id']: item['status'] for item in result['stages']}
        self.assertEqual(stages['planning'], 'running')
        self.assertEqual(stages['scope'], 'pending')
        self.state['events'].append({'event': 'scope.requested'})
        self.state['status'] = 'awaiting_scope'
        stages = {item['id']: item['status'] for item in project_activity(self.root, self.state)['stages']}
        self.assertEqual(stages['planning'], 'completed')
        self.assertEqual(stages['scope'], 'waiting')

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.relative = 'attempts/01-product_lead'
        self.directory = self.root / self.relative
        self.directory.mkdir(parents=True)
        self.log = self.directory / 'stdout.jsonl'
        self.state = {'phase': 'lead', 'status': 'running', 'proposal': None, 'approval': None,
                      'attempts': [{'number': 1, 'role': 'product_lead', 'directory': self.relative}],
                      'inflight': {'role': 'product_lead', 'directory': self.relative, 'started_at': '2026-11-25T10:00:00+00:00'},
                      'events': [{'at': '2026-11-25T10:00:00+00:00', 'event': 'execution.started', 'detail': {'role': 'product_lead', 'attempt': 1}}],
                      'updated_at': '2026-11-25T10:00:00+00:00', 'check_results': []}

    def write(self, *events):
        self.log.write_text(''.join(json.dumps(event) + '\n' for event in events))

    def command(self, status='in_progress', output='', exit_code=None):
        return {'type': 'item.started' if status == 'in_progress' else 'item.completed', 'item': {
            'id': 'command-1', 'type': 'command_execution', 'command': 'rg --files src',
            'aggregated_output': output, 'exit_code': exit_code, 'status': status}}

    def test_growing_log_updates_without_mutation_and_ignores_incomplete_line(self):
        self.write(self.command())
        before = self.log.read_bytes()
        result = project_activity(self.root, self.state, live=True)
        self.assertTrue(result['current']['live'])
        self.assertEqual(result['current']['started_at'], self.state['inflight']['started_at'])
        self.assertEqual(result['items'][0]['status'], 'running')
        self.assertEqual(self.log.read_bytes(), before)
        with self.log.open('ab') as stream:
            stream.write((json.dumps(self.command('completed', 'src/main.rs', 0)) + '\n').encode())
            stream.write(b'{"type":"item.completed","item": {"text":"unfinished\xf0\x9f')
        result = project_activity(self.root, self.state, live=True)
        self.assertEqual(len(result['items']), 1)
        self.assertEqual(result['items'][0]['status'], 'completed')
        self.assertEqual(result['items'][0]['output'], 'src/main.rs')
        self.assertNotIn('unfinished', json.dumps(result))

    def test_only_allowlisted_observations_not_private_context(self):
        self.write({'type': 'item.completed', 'item': {'type': 'reasoning', 'text': 'REASONING_SENTINEL'}},
                   {'type': 'prompt', 'text': 'PROMPT_SENTINEL'},
                   {'type': 'item.completed', 'item': {'id': 'tool', 'type': 'mcp_tool_call', 'status': 'completed',
                    'arguments': {'env': 'SECRET_SENTINEL'}, 'result': 'PRIVATE_RESULT'}},
                   {'type': 'item.completed', 'item': {'id': 'message', 'type': 'agent_message',
                    'text': json.dumps({'summary': 'Observed user-facing summary', 'scope': 'PRIVATE_SCOPE'})}})
        (self.directory / 'prompt.txt').write_text('PRIVATE_PROMPT')
        (self.directory / 'stderr.txt').write_text('PRIVATE_STDERR')
        result = project_activity(self.root, self.state)
        text = json.dumps(result)
        for forbidden in ('REASONING_SENTINEL', 'PROMPT_SENTINEL', 'SECRET_SENTINEL', 'PRIVATE_RESULT', 'PRIVATE_SCOPE', 'PRIVATE_PROMPT', 'PRIVATE_STDERR'):
            self.assertNotIn(forbidden, text)
        self.assertIn('Observed user-facing summary', text)
        self.assertFalse(result['current']['live'])
        self.assertEqual(result['current']['status'], 'waiting')
        self.assertIn('cannot confirm', result['notice'])

    def test_bounded_tail_items_events_and_total_output(self):
        self.state['events'] *= 300
        events = [dict(self.command('completed', str(n) + 'X' * 9000, 0), item={**self.command('completed', str(n) + 'X' * 9000, 0)['item'], 'id': str(n)}) for n in range(100)]
        self.write(*events)
        self.assertGreater(self.log.stat().st_size, TAIL_BYTES)
        result = project_activity(self.root, self.state)
        self.assertLessEqual(len(result['events']), 50)
        self.assertLessEqual(len(result['items']), 30)
        self.assertLessEqual(sum(len(item.get('output', '').encode()) for item in result['items']), OUTPUT_BYTES)
        self.assertTrue(result['truncated'])
        self.assertLess(len(json.dumps(result)), 55000)

    def test_symlink_parents_leaf_fifo_and_traversal_are_not_read(self):
        secret = self.root / 'secret'
        secret.write_text(json.dumps(self.command('completed', 'FORBIDDEN', 0)) + '\n')
        self.log.symlink_to(secret)
        self.assertEqual(project_activity(self.root, self.state)['items'], [])
        self.log.unlink()
        os.mkfifo(self.log)
        self.assertEqual(project_activity(self.root, self.state)['items'], [])
        self.log.unlink()
        self.directory.rmdir()
        self.directory.symlink_to(self.root)
        self.assertEqual(project_activity(self.root, self.state)['items'], [])
        state = copy.deepcopy(self.state)
        state['attempts'][0]['directory'] = '../secret'
        self.assertEqual(project_activity(self.root, state)['items'], [])

    def test_current_check_output_and_failure_preserve_actual_verdict(self):
        directory = self.root / 'checks/0003-0'
        directory.mkdir(parents=True)
        (directory / 'stdout.txt').write_text('old\n' * 4000 + 'NEWEST CHECK OUTPUT\n')
        (directory / 'stderr.txt').write_text('Observed compiler error')
        self.state.update(phase='checks', inflight={'role': 'checks', 'directory': 'checks/0003-0'})
        running = project_activity(self.root, self.state, live=True)
        self.assertIn('NEWEST CHECK OUTPUT', running['items'][-1]['output'])
        self.assertIn('Observed compiler error', running['items'][-1]['output'])
        self.state.update(status='blocked', inflight=None, check_results=[{'directory': 'checks/0003-0', 'returncode': 1, 'guest_started': True}])
        result = project_activity(self.root, self.state)
        self.assertEqual(result['items'][-1]['status'], 'failed')
        self.assertEqual(result['stages'][3]['status'], 'blocked')

    def test_malformed_provider_values_and_prior_fix_evidence_are_not_current_success(self):
        self.write({"type": []}, {"type": "item.completed", "item": {"type": []}},
                   {"type": "item.completed", "item": {"id": "bad-values", "type": "command_execution",
                    "command": {"secret": "PRIVATE"}, "aggregated_output": 7, "status": []}})
        result = project_activity(self.root, self.state)
        self.assertEqual(result['items'][0]['command'], '')
        self.assertEqual(result['items'][0]['output'], '')
        self.state['events'].extend({'event': name, 'detail': {}} for name in ('scope.requested', 'scope.approved', 'implementation.submitted', 'checks.passed', 'fix.requested'))
        self.state.update(phase='engineer')
        result = project_activity(self.root, self.state, live=True)
        self.assertEqual(result['stages'][2]['status'], 'running')
        self.assertEqual(result['stages'][3]['status'], 'pending')
        self.assertEqual(result['stages'][4]['status'], 'pending')

    def test_human_gates_and_accepted_stages(self):
        self.state['events'].append({'event': 'scope.requested', 'detail': {}})
        self.state.update(status='awaiting_scope', inflight=None, proposal={'summary': 'Ready'})
        result = project_activity(self.root, self.state)
        self.assertEqual(result['stages'][0]['status'], 'completed')
        self.assertEqual(result['stages'][1]['status'], 'waiting')
        self.assertEqual(result['stages'][2]['status'], 'pending')
        self.state['events'].extend({'event': name, 'detail': {}} for name in ('scope.approved', 'implementation.submitted', 'checks.passed', 'handoff.ready'))
        self.state.update(status='awaiting_acceptance', phase='handoff', approval={'actor': 'fixture'})
        result = project_activity(self.root, self.state)
        self.assertEqual(result['stages'][-1]['status'], 'waiting')
        self.state['status'] = 'accepted'
        self.state['events'].append({'event': 'handoff.accepted', 'detail': {}})
        self.assertTrue(all(stage['status'] == 'completed' for stage in project_activity(self.root, self.state)['stages']))


if __name__ == '__main__':
    unittest.main()
