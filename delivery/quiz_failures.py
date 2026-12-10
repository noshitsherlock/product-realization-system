"""One explicit QA review of exact, safely completed failed quiz observations."""
from __future__ import annotations

import json
from pathlib import Path
import re

from delivery.host_verification import HostVerification, blocker_digest
from delivery.project_setup import _directory
from delivery.qa_dispositions import QADispositions
from delivery.work import WorkError, atomic_json, digest

RECIPE_ID = 'jul-quiz-browser-v1'
KIND = 'jul_quiz_failure'


def _actor(value):
    if (not isinstance(value, str) or not value.strip() or len(value.encode()) > 200
            or any(ord(char) < 32 or ord(char) == 127 for char in value)):
        raise WorkError('Name the operator requesting this exact failed-check review.')
    return value.strip()


class QuizFailures:
    def __init__(self, work):
        self.work = work
        self.directory = work.directory / 'quiz-failures'

    def _eligible(self, state):
        if (state['status'] != 'blocked' or state['phase'] != 'qa'
                or state.get('blocked_kind') != 'prerequisite' or state.get('inflight')):
            raise WorkError('Review failed technical observations only on stopped QA work.')
        self.work._assert_source(state)
        return QADispositions(self.work)._scope(state)

    def _facts(self, state, *, fresh):
        self.work._assert_source(state)
        host = HostVerification(self.work)
        recipe = host._recipe()  # Revalidates every frozen helper and executable digest.
        definition = recipe['definition']
        if (definition['id'] != RECIPE_ID or definition['candidate'] != state['expected_fingerprint']
                or definition['definition_digest'] != state['definition_digest']):
            raise WorkError('The failed quiz verifier belongs to a different candidate or scope.')
        journal = host._read_json(host.directory / 'journal.json')
        if (journal.get('status') != 'failed' or journal.get('error') or journal.get('returncode') != 0
                or journal.get('recipe_hash') != recipe['recipe_hash']
                or journal.get('candidate') != state['expected_fingerprint']
                or journal.get('blocker_hash') != definition['blocker_hash']
                or not isinstance(journal.get('report'), dict)):
            raise WorkError('The current quiz check did not produce safely completed failed observations. Inspect its setup diagnostics.')
        if fresh and journal['blocker_hash'] != blocker_digest(state):
            raise WorkError('The failed check checkpoint changed. Run the reviewed checks for the current checkpoint.')
        attempt = host._attempt(journal['attempt_id'])
        report = host._report(attempt, recipe)
        if report['status'] != 'failed' or report != journal['report']:
            raise WorkError('The failed quiz report or its artifacts changed.')
        machine = host._read_json(attempt / 'quiz-observations.json')
        if (machine.get('source_candidate') != state['expected_fingerprint']
                or machine.get('failure_kind') != 'observed_assertions'
                or machine.get('source_unchanged') is not True or machine.get('cleanup_verified') is not True
                or type(machine.get('owned_children_stopped')) is not int or machine['owned_children_stopped'] < 1
                or machine.get('cleanup_errors') != []
                or machine.get('observations') != report['observations']
                or not any(item['id'] == 'browser-integrity' and item['status'] == 'passed' for item in report['observations'])
                or not any(item['status'] == 'failed' for item in report['observations'])):
            raise WorkError('Only observed assertion failures with unchanged source and verified owned cleanup can be reviewed by QA.')
        checks = state.get('check_results', [])
        if ([item.get('argv') for item in checks] != state['definition']['checks']
                or any(item.get('candidate') != state['expected_fingerprint'] or item.get('returncode') != 0
                       or item.get('guest_started') is not True for item in checks)):
            raise WorkError('Frozen host checks must pass on the same candidate before reviewing failed browser observations.')
        scope_hash = QADispositions(self.work)._scope(state)
        return {'schema_version': 1, 'kind': KIND, 'target': str(self.work.target), 'run_id': self.work.run_id,
                'candidate': state['expected_fingerprint'], 'definition_digest': state['definition_digest'],
                'scope_hash': scope_hash, 'checks_digest': digest(checks), 'recipe_hash': recipe['recipe_hash'],
                'blocker_hash': journal['blocker_hash'], 'attempt_id': journal['attempt_id'],
                'report_hash': digest(report), 'report': report, 'machine_hash': digest(machine)}

    def view(self):
        result = {'can_review': False, 'failure_hash': None, 'candidate': None, 'reason': None,
                  'summary': None, 'requires_capacity': False, 'remaining': None}
        try:
            state = self.work.load()
            self._eligible(state)
            proof = self._facts(state, fresh=True)
            identity = digest(proof)
            marker = self.work.directory / 'browser-plan' / f'failure-{identity}.consumed.json'
            if marker.exists() or marker.is_symlink():
                raise WorkError('This exact failed check was already sent to QA; it cannot be replayed.')
            remaining = max(0, self.work.effective_limits(state)['max_invocations'] - len(state['attempts']))
            summary = proof['report']['summary'] + '\n' + '\n'.join(
                str(item['evidence'])[:1000] for item in proof['report']['observations'] if item['status'] == 'failed')
            result.update(can_review=True, failure_hash=identity, candidate=proof['candidate'], summary=summary[:4000],
                          requires_capacity=remaining == 0, remaining=remaining)
            if remaining == 0:
                result['reason'] = 'No approved QA step remains. Requesting this review saves its pending checkpoint; a separate exact capacity approval is required before QA starts.'
        except (WorkError, OSError, ValueError, TypeError, KeyError) as error:
            result['reason'] = str(error)
        return result

    def review(self, failure_hash, candidate, actor):
        actor = _actor(actor)
        if self.work.executor is None:
            raise WorkError('Connect the saved QA execution route before requesting a review.')
        with self.work.locked():
            state = self.work.load()
            self._eligible(state)
            proof = self._facts(state, fresh=True)
            if failure_hash != digest(proof) or candidate != proof['candidate']:
                raise WorkError('The failed checks changed. Review the current exact observations.')
            marker = self.work.directory / 'browser-plan' / f'failure-{failure_hash}.consumed.json'
            if marker.exists() or marker.is_symlink():
                raise WorkError('This exact failed check was already sent to QA; it cannot be replayed.')
            _directory(self.directory, create=True)
            _directory(marker.parent, create=True)
            path = self.directory / f'failure-{failure_hash}.json'
            if path.exists() or path.is_symlink():
                raise WorkError('A saved failed-check review already exists; inspect its pending state instead of replaying it.')
            request = {'failure_hash': failure_hash, 'candidate': candidate, 'actor': actor}
            request_path = self.directory / f'request-{failure_hash}.json'
            if request_path.exists() or request_path.is_symlink():
                raise WorkError('A saved failed-check operator decision already exists; inspect it before continuing.')
            atomic_json(path, proof)
            atomic_json(request_path, {'binding': request, 'hash': digest(request)})
            self.work.save(state, 'quiz.failure_review_requested', dict(request, review_hash=digest(request)))
        return self.work.resume(browser_failure_evidence=failure_hash)

    def evidence(self, state, failure_hash, *, allow_consumed=False):
        if not isinstance(failure_hash, str) or not re.fullmatch('[a-f0-9]{64}', failure_hash):
            raise WorkError('A current recorded quiz failure is required.')
        raw, _ = self.work._read_owned(f'quiz-failures/failure-{failure_hash}.json', 4 * 1024 * 1024)
        proof = json.loads(raw)
        if (digest(proof) != failure_hash or proof.get('kind') != KIND
                or proof.get('target') != str(self.work.target) or proof.get('run_id') != self.work.run_id
                or proof.get('candidate') != state['expected_fingerprint']
                or proof.get('definition_digest') != state['definition_digest']):
            raise WorkError('The saved quiz failure belongs to different source or scope.')
        current = self._facts(state, fresh=False)
        if current != proof:
            raise WorkError('The saved quiz failure, helper, checks or artifacts changed.')
        matching = [event for event in state['events'] if event.get('event') == 'quiz.failure_review_requested'
                    and event.get('detail', {}).get('failure_hash') == failure_hash
                    and event.get('detail', {}).get('candidate') == proof['candidate']]
        if len(matching) != 1:
            raise WorkError('The quiz failure has no unique explicit operator review request.')
        _actor(matching[0]['detail'].get('actor'))
        raw, _ = self.work._read_owned(f'quiz-failures/request-{failure_hash}.json', 1024 * 1024)
        request = json.loads(raw)
        if (request.get('hash') != digest(request.get('binding'))
                or matching[0]['detail'] != dict(request.get('binding') or {}, review_hash=request.get('hash'))):
            raise WorkError('The exact failed-check operator decision changed.')
        marker = self.work.directory / 'browser-plan' / f'failure-{failure_hash}.consumed.json'
        if marker.exists() or marker.is_symlink():
            raw, _ = self.work._read_owned(f'browser-plan/failure-{failure_hash}.consumed.json', 1024 * 1024)
            consumed = json.loads(raw)
            if (not allow_consumed or state.get('browser_failure_review_active') != failure_hash
                    or consumed.get('failure_hash') != failure_hash or consumed.get('candidate') != proof['candidate']
                    or type(consumed.get('qa_attempt')) is not int):
                raise WorkError('This quiz failure was already sent to QA; it cannot be replayed.')
            review_events = [i for i, event in enumerate(state['events'])
                             if event.get('event') == 'browser.failure.review_started'
                             and event.get('detail', {}).get('failure_hash') == failure_hash]
            if len(review_events) != 1:
                raise WorkError('The failed quiz review has no unique reserved QA event.')
            execution = next((event for event in state['events'][review_events[0] + 1:]
                              if event.get('event') == 'execution.started'), None)
            reserved = execution.get('detail', {}).get('attempt') if execution else self.work.next_attempt_number(state)
            if consumed['qa_attempt'] != reserved or (execution and execution.get('detail', {}).get('role') != 'qa'):
                raise WorkError('The failed quiz QA reservation changed.')
        elif allow_consumed:
            raise WorkError('The quiz failure has no reserved QA review marker.')
        return proof
