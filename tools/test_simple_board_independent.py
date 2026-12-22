#!/usr/bin/env python3
"""Independent backlog/board contracts using owned Git and real local HTTP.

Every role is the repository's labelled synthetic executor. No user's project,
provider account, clipboard, publication or running dashboard is touched.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]

from delivery.project_tasks import TaskStore
from delivery.project_board import project_board
from delivery.project_overview import present_run
from delivery.work import WorkError, source_fingerprint
import test_dashboard as dashboard_fixture
import test_project_tasks as tasks_fixture


class SimpleBoardIndependent(unittest.TestCase):
    def http(self):
        case = dashboard_fixture.DashboardTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        return case

    def store(self):
        case = tasks_fixture.ProjectTaskTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        return case

    def snapshot(self, case):
        return {'source': source_fingerprint(case.target),
                'calls': list(case.executor.calls),
                'runs': sorted(p.name for p in (case.target / '.git' / 'delivery-work').glob('*'))}

    def test_title_only_http_capture_is_durable_and_spends_no_role(self):
        case = self.http()
        before = self.snapshot(case)
        prefix = '/api/projects/project-1/tasks'
        status, response, _ = case.request(prefix, {'action':'capture', 'title':'  My Swedish idea åäö  '})
        self.assertEqual(status, 201, response)
        task = response['task']
        self.assertEqual(task['fields'], {'title':'My Swedish idea åäö', 'problem':'', 'outcome':'', 'priority':'normal'})
        self.assertEqual(task['run_ids'], [])
        self.assertIsNone(task['canonical_run_id'])
        self.assertEqual(self.snapshot(case), before)
        recovered = TaskStore(case.target).get(task['id'])
        self.assertEqual(recovered['fields'], task['fields'])
        status, response, _ = case.request(prefix)
        self.assertEqual(status, 200, response)
        board = response['overview']['board']
        self.assertEqual([column['id'] for column in board['columns']],
                         ['backlog','planning','building','verification','accepted'])
        backlog = board['columns'][0]['items']
        found = next(item for item in backlog if item['id'] == task['id'])
        self.assertEqual(found['stage'], 'backlog')
        self.assertFalse(found['needs_attention'])
        self.assertEqual(self.snapshot(case), before)

    def test_capture_validation_and_http_guard_leave_no_ghost_tasks(self):
        case = self.http()
        prefix = '/api/projects/project-1/tasks'
        before = self.snapshot(case)
        invalid = [
            {'action':'capture','title':''},
            {'action':'capture','title':' \n\t '},
            {'action':'capture','title':'x'*121},
            {'action':'capture','title':'Idea','notes':'x'*4001},
            {'action':'capture','title':'Idea','priority':'urgent'},
            {'action':'capture','title':'Idea','command':['unsafe']},
            {'action':'capture','title':'Idea','outcome':'Unreviewed extra field'},
        ]
        for body in invalid:
            with self.subTest(body=body):
                status, response, _ = case.request(prefix, body)
                self.assertEqual(status, 409, response)
        self.assertEqual(case.request(prefix, {'action':'capture','title':'Idea'}, origin=False)[0], 403)
        self.assertEqual(case.request(prefix, {'action':'capture','title':'Idea'}, token=False)[0], 401)
        self.assertEqual(TaskStore(case.target).list(), [])
        self.assertEqual(self.snapshot(case), before)

    def test_incomplete_capture_cannot_plan_even_after_profile_adoption(self):
        case = self.store()
        profile = case.adopted()
        task = case.store.capture('Quick idea', notes='A problem, without a promised outcome')
        before = self.snapshot(case)
        with self.assertRaises(WorkError):
            case.store.reserve_plan(task['id'], task['revision'], profile['profile_hash'])
        self.assertEqual(self.snapshot(case), before)
        self.assertIsNone(case.store.get(task['id'])['planning'])
        fields = dict(task['fields'], problem='Concrete problem', outcome='Observable result')
        saved = case.store.save(fields, task['id'], task['revision'])
        reserved = case.store.reserve_plan(saved['id'], saved['revision'], profile['profile_hash'])
        self.assertTrue(reserved['run_id'])
        # Reserving is durable intent, not execution; no synthetic model role yet.
        self.assertEqual(case.executor.calls, before['calls'])

    def test_prioritize_is_durable_optimistic_and_never_mutates_frozen_work(self):
        case = self.store()
        profile = case.adopted()
        first = case.store.capture('First idea')
        second = case.store.capture('Second idea')
        third = case.store.capture('Third idea', priority='low')
        before = self.snapshot(case)
        promoted = case.store.prioritize(second['id'], second['revision'], 'high')
        self.assertEqual(promoted['fields']['priority'], 'high')
        self.assertGreater(promoted['revision'], second['revision'])
        self.assertEqual([task['id'] for task in TaskStore(case.target).list()], [second['id'],first['id'],third['id']])
        with self.assertRaises(WorkError):
            case.store.prioritize(second['id'], second['revision'], 'low')
        with self.assertRaises(WorkError):
            case.store.prioritize(third['id'], third['revision'], 'invalid')
        complete = case.store.save(dict(promoted['fields'], problem='A concrete problem', outcome='A verifiable outcome'),
                                   promoted['id'], promoted['revision'])
        frozen = case.store.reserve_plan(complete['id'], complete['revision'], profile['profile_hash'])
        frozen_task = case.store.get(complete['id'])
        with self.assertRaises(WorkError):
            case.store.prioritize(frozen_task['id'], frozen_task['revision'], 'low')
        self.assertEqual(self.snapshot(case), before)
        self.assertEqual(case.store.get(complete['id'])['run_id'], frozen['run_id'])

    def test_legacy_full_task_save_stays_strict_and_xss_is_literal_data(self):
        case = self.http()
        prefix = '/api/projects/project-1/tasks'
        self.assertEqual(case.request(prefix, {'title':'A partial legacy save'})[0], 409)
        title = '<img src=x onerror=alert(1)>'
        status, response, _ = case.request(prefix, {'action':'capture','title':title, 'notes':'<script>unsafe()</script>'})
        self.assertEqual(status, 201, response)
        task = response['task']
        self.assertEqual(task['fields']['title'], title)
        self.assertEqual(task['fields']['problem'], '<script>unsafe()</script>')
        self.assertEqual(case.executor.calls, [])

    def test_lifecycle_and_attention_are_independent_and_closed_is_not_accepted(self):
        cases = [
            ('lead-running','running','lead',True,'planning',False),
            ('scope-review','awaiting_scope','lead',False,'planning',True),
            ('engineering-ready','ready','engineer',False,'building',True),
            ('engineering-running','running','engineer',True,'building',False),
            ('checks-running','running','checks',True,'verification',False),
            ('qa-running','running','qa',True,'verification',False),
            ('qa-blocked','blocked','qa',False,'verification',True),
            ('candidate-review','awaiting_acceptance','handoff',False,'verification',True),
            ('stale-worker','running','engineer',False,'building',True),
        ]
        runs = []
        for name,status,phase,live,_,_ in cases:
            state = {'run_id':name,'status':status,'phase':phase,'events':[],
                     'expected_fingerprint':'fixture-candidate',
                     'definition':{'request':'Task: '+name,'checks':[]}}
            presentation = present_run(state, live=live)
            runs.append(dict(id=name,status=status,phase=phase,presentation=presentation,
                             activity={'current':{'live':live}}))
        closed_state = dict(state, run_id='closed-attempt', status='closed_not_accepted')
        runs.append(dict(id='closed-attempt',status='closed_not_accepted',phase='qa',
                         presentation=present_run(closed_state)))
        unconfirmed = dict(state, run_id='unconfirmed-acceptance', status='accepted', phase='handoff')
        runs.append(dict(id='unconfirmed-acceptance',status='accepted',phase='handoff',
                         presentation=present_run(unconfirmed)))
        board = project_board([], runs)
        cards = {card['id']:card for column in board['columns'] for card in column['items']}
        for name,_,_,_,stage,attention in cases:
            with self.subTest(name=name):
                self.assertEqual(cards[name]['stage'], stage)
                self.assertEqual(cards[name]['needs_attention'], attention)
                self.assertEqual(cards[name]['owner'], 'You' if attention else 'Factory')
        self.assertNotEqual(cards['unconfirmed-acceptance']['stage'], 'accepted')
        self.assertNotIn('closed-attempt', cards)
        self.assertEqual([card['id'] for card in board['closed']], ['closed-attempt'])
        self.assertEqual(board['attention_count'], sum(card['needs_attention'] for card in cards.values()))

    def test_canonical_task_is_not_duplicated_as_an_unlinked_run(self):
        state = {'run_id':'first-feature','status':'awaiting_scope','phase':'lead','events':[],
                 'expected_fingerprint':'fixture-candidate',
                 'definition':{'request':'Original immutable proposal','checks':[]}}
        run = dict(id='first-feature',status=state['status'],phase=state['phase'],presentation=present_run(state))
        task = {'id':'a'*24,'fields':{'title':'Human task title','problem':'P','outcome':'O','priority':'high'},
                'revision':3,'run_ids':['old-attempt','first-feature'],'canonical_run_id':'first-feature',
                'presentation':dict(run['presentation'], title='Human task title')}
        before = copy.deepcopy((task,run))
        board = project_board([task], [run])
        cards = [card for column in board['columns'] for card in column['items']]
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]['title'], 'Human task title')
        self.assertEqual(cards[0]['id'], task['id'])
        self.assertEqual(cards[0]['priority'], 'high')
        self.assertEqual(cards[0]['stage'], 'planning')
        self.assertTrue(cards[0]['needs_attention'])
        self.assertEqual((task,run), before)

    def test_observed_automatic_worker_owns_attention_until_it_stops(self):
        state = {'run_id':'automatic-checkpoint','status':'blocked','phase':'qa','blocked_kind':'prerequisite',
                 'events':[],'expected_fingerprint':'fixture-candidate',
                 'definition':{'request':'Task: Observe automatic continuation','checks':[]}}
        run = dict(id=state['run_id'],status=state['status'],phase=state['phase'],presentation=present_run(state))
        for status in ('reserved','dispatching','running','pause_requested'):
            with self.subTest(status=status):
                projected = dict(run, automatic_continuation={'status':status,'journal':{'current_step':'Running reviewed verifier'}})
                card=next(card for column in project_board([], [projected])['columns'] for card in column['items'])
                self.assertEqual(card['stage'],'verification')
                self.assertEqual(card['owner'],'Factory')
                self.assertFalse(card['needs_attention'])
                self.assertEqual(card['activity'],'Running reviewed verifier')
        for status in ('paused','failed','interrupted'):
            with self.subTest(status=status):
                projected=dict(run,automatic_continuation={'status':status,'journal':{'current_step':'Historical worker'}})
                card=next(card for column in project_board([], [projected])['columns'] for card in column['items'])
                self.assertEqual(card['owner'],'You')
                self.assertTrue(card['needs_attention'])


if __name__ == '__main__':
    unittest.main()
