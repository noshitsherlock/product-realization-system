#!/usr/bin/env python3
"""Bounded regression for nested accepted-run context reads during fix chat."""
from pathlib import Path
import queue
import sys
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]

from delivery.dashboard import Dashboard
import test_pr_feedback_independent as fixtures
import test_task_discussions as chat_fixtures


class FeedbackConversationContextTests(unittest.TestCase):
    def test_seeded_chat_with_accepted_source_completes_one_turn_without_deadlock(self):
        fixture = fixtures.PRFeedbackIndependentTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        discussion = fixture.seed()
        before = fixture.protected()
        reply = chat_fixtures.ReplyFixture()
        dashboard = Dashboard({'Feedback project': fixture.fixture.target},
                              executor_factory=lambda target: reply)
        self.addCleanup(dashboard.close)
        result = queue.Queue()

        def send():
            try:
                result.put(dashboard.discussion_action('project-1', discussion['id'], {
                    'action': 'send', 'revision': discussion['revision'],
                    'message': 'Explain a small fix before changing the scope.'}))
            except BaseException as error:
                result.put(error)

        # A non-reentrant job mutex previously deadlocked while reading this
        # accepted source run's owned handoff progress. Bound the failure too.
        sender = threading.Thread(target=send, daemon=True)
        sender.start()
        try:
            response = result.get(timeout=8)
        except queue.Empty:
            self.fail('Fix conversation deadlocked while reading accepted project context.')
        if isinstance(response, BaseException):
            raise response
        self.assertEqual(response[0], 202)
        dashboard._future.result(timeout=8)
        sender.join(timeout=1)
        self.assertFalse(sender.is_alive())
        self.assertEqual(dashboard.job()['status'], 'completed')
        self.assertEqual(len(reply.calls), 1)
        self.assertEqual(fixture.protected(), before)
        saved = dashboard.discussion('project-1', discussion['id'])
        self.assertEqual(saved['revision'], discussion['revision'] + 2)
        self.assertIn('source_pr_feedback', saved)


if __name__ == '__main__':
    unittest.main()
