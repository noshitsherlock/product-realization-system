"""Explicit, finite continuation of already approved work. No approval or replay authority.

The coordinator still owns source changes, checks, role accounting and QA. This
supervisor can bridge one reviewed noninteractive verification to ordinary QA.
It never registers helpers, approves scope/capacity, accepts or publishes work.
"""
from __future__ import annotations

import contextlib
import copy
import fcntl
import json
import os
from pathlib import Path
import secrets

from delivery.project_setup import _directory, _read
from delivery.work import WorkError, atomic_json, digest, now
from delivery.host_verification import HostVerification

AUTOMATIC_RECIPES = frozenset({'gui-filter-preferences-v1', 'local-web-browser-v1', 'jul-quiz-browser-v1'})
ACTIVE = {'reserved', 'dispatching', 'running', 'pause_requested'}


def actor_text(actor):
    if (not isinstance(actor, str) or not actor.strip() or len(actor.encode()) > 200
            or any(ord(c) < 32 or ord(c) == 127 for c in actor)):
        raise WorkError('Name the operator authorizing automatic continuation.')
    return actor.strip()


class AutomaticContinuation:
    def __init__(self, work, *, session=None, active=None):
        self.work = work
        self.directory = work.directory / 'automatic-continuation'
        self.session = session
        self.active = active or (lambda: False)
        self._reservation = None

    @contextlib.contextmanager
    def locked(self):
        _directory(self.directory, create=True)
        fd = os.open(self.directory / '.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'w') as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise WorkError('Another automatic-continuation decision is being saved.') from error
            try:
                yield
            finally:
                fcntl.flock(stream, fcntl.LOCK_UN)

    def _record(self, name):
        path = self.directory / name
        if not path.exists() and not path.is_symlink():
            return None
        value = json.loads(_read(path, 1024 * 1024))
        if not isinstance(value, dict):
            raise WorkError('The automatic-continuation record needs inspection.')
        return value

    def _save(self, name, value):
        _directory(self.directory, create=True)
        path = self.directory / name
        previous = self._record(name)
        if previous is not None:
            archive = self.directory / (Path(name).stem + '-' + digest(previous) + '.json')
            if not archive.exists() and not archive.is_symlink():
                archive.write_bytes(_read(path, 1024 * 1024))
        atomic_json(path, value)

    def _source_basis(self, state):
        self.work._assert_source(state)
        self.work._assert_approval(state)
        self.work._assert_pr_feedback()
        if state.get('inflight') or state.get('status') in {'running', 'interrupted'}:
            raise WorkError('Inspect or finish the recorded execution before reviewing automatic continuation.')
        limits = self.work.effective_limits(state)
        used = len(state.get('attempts', []))
        if used >= limits['max_invocations']:
            raise WorkError('No approved AI step remains. Review capacity separately; automation cannot increase it.')
        return {'target': str(self.work.target), 'run_id': self.work.run_id,
            'candidate': state['expected_fingerprint'], 'definition_digest': state['definition_digest'],
            'approval': copy.deepcopy(state['approval']), 'proposal_digest': digest(state['proposal']),
            'limits': limits, 'used_calls': used, 'used_repairs': state['fix_rounds'],
            'attempts_digest': digest(state.get('attempts', [])), 'events_digest': digest(state.get('events', [])),
            'checks_digest': digest(state.get('check_results', [])),
            'status': state['status'], 'phase': state['phase'],
            'blocked_kind': state.get('blocked_kind'), 'reason': state.get('reason')}

    def _basis(self, state):
        source = self._source_basis(state)
        host = HostVerification(self.work)
        effects = [
            'Continue only this approved scope and its existing cumulative AI-step and repair limits.',
            'Pause at missing evidence, access, source drift or any new scope, capacity, helper or human decision.',
            'Do not accept, commit, push, merge, deploy, install dependencies or approve a new helper.',
            'Pause after current operation is cooperative: it does not kill a running model, check or verifier.',
            'Reloading or restarting the dashboard never starts or replays this sequence.',
        ]
        binding = {'schema_version': 1, 'source': source, 'operation': None, 'steps': [], 'effects': effects,
                   'recipe': None, 'receipt_hash': None}
        if state['status'] == 'ready' and state['phase'] in {'engineer', 'checks', 'qa'}:
            if state.get('blocked_kind'):
                raise WorkError('Review the recorded blocker before automatic continuation.')
            if state['phase'] == 'qa' and host.required:
                raise WorkError('Review the exact registered verification result before requesting automatic QA.')
            binding.update(operation='resume_approved', steps=[
                'Continue the existing coordinator sequence through approved engineering, checks and independent QA as applicable.',
                'Stop when the coordinator needs a decision; a new verifier or changed candidate needs its own review.'])
            effects.append('One coordinator operation can include multiple approved phases and repairs; Pause takes effect after that bounded operation returns.')
            return binding
        if state['status'] != 'blocked' or state['phase'] != 'qa' or state.get('blocked_kind') != 'prerequisite':
            raise WorkError('Automatic continuation is available for approved ready work or a stopped QA run with reviewed verification.')
        current = host.view()
        if not current.get('configured'):
            raise WorkError('Prepare and register the missing verification first. Automation cannot invent or approve its setup.')
        if current.get('evidence_only') or current.get('can_record'):
            raise WorkError('This evidence-only checkpoint needs its separate evidence/capacity decision before QA.')
        recipe = host._recipe()
        definition = recipe['definition']
        if definition['id'] not in AUTOMATIC_RECIPES:
            raise WorkError('This verifier may need your interaction. Use its guided Run verification flow; automatic execution is not supported.')
        if current.get('can_continue'):
            operation = 'qa_from_receipt'
            host.receipt(state, current['receipt_hash'])
            binding.update(receipt_hash=current['receipt_hash'], steps=[
                'Validate the exact passing verification receipt, then request ordinary independent QA.',
                'Stop for candidate acceptance or the next recorded blocker.'])
        elif current.get('can_run') and current.get('status') == 'review':
            operation = 'verify_then_qa'
            binding['steps'] = ['Run the exact already registered automatic verifier once.',
                'If current-candidate evidence passes, request ordinary independent QA within the existing allowance.',
                'Stop for candidate acceptance, human observations or the next recorded blocker.']
        else:
            raise WorkError(current.get('error') or 'The verifier has prior or active work. Inspect its actual result; automatic continuation never retries an uncertain or failed attempt.')
        binding.update(operation=operation, recipe={
            'recipe_hash': recipe['recipe_hash'], 'id': definition['id'], 'title': definition['title'],
            'candidate': definition['candidate'], 'definition_digest': definition['definition_digest'],
            'blocker_hash': definition['blocker_hash'], 'effects': copy.deepcopy(definition['effects']),
            'timeout_seconds': definition['timeout_seconds'], 'checks': copy.deepcopy(definition['checks'])})
        return binding

    def prepare(self, candidate):
        with self.work.locked(), self.locked():
            state = self.work.load()
            if candidate != state['expected_fingerprint']:
                raise WorkError('The source changed. Review the current candidate before automatic continuation.')
            self._assert_not_live()
            binding = self._basis(state)
            review = {'binding': binding, 'review_id': secrets.token_hex(16), 'prepared_at': now()}
            review['review_hash'] = digest(review)
            self._save('review.json', review)
            return review

    def _review(self, state, candidate, review_hash):
        saved = self._record('review.json')
        if not saved:
            raise WorkError('Prepare an exact automatic-continuation review first.')
        plain = {key: value for key, value in saved.items() if key != 'review_hash'}
        if (saved.get('review_hash') != digest(plain) or review_hash != saved['review_hash']
                or candidate != state['expected_fingerprint'] or saved.get('binding') != self._basis(state)):
            raise WorkError('Source, scope, limits, history or verification changed. Prepare a fresh automatic-continuation review.')
        return saved

    def _assert_not_live(self):
        journal = self._record('journal.json')
        if journal and journal.get('status') in ACTIVE and self.active():
            raise WorkError('Automatic continuation is already running. Follow its progress; do not start it again.')

    def reserve(self, candidate, review_hash, actor, confirmed):
        actor = actor_text(actor)
        if confirmed is not True:
            raise WorkError('Confirm the exact automatic-continuation steps and limits before starting.')
        if not self.session:
            raise WorkError('Automatic continuation needs the current dashboard launch session.')
        with self.work.locked(), self.locked():
            self._assert_not_live()
            state = self.work.load(); review = self._review(state, candidate, review_hash)
            previous = self._record('journal.json')
            if previous and previous.get('review_hash') == review_hash:
                raise WorkError('This exact continuation request was already saved. Inspect its result and prepare a new review; it will not replay.')
            sequence_id = secrets.token_hex(16)
            journal = {'schema_version': 1, 'id': sequence_id, 'session': self.session, 'actor': actor,
                'review_hash': review_hash, 'candidate': candidate, 'status': 'reserved',
                'current_step': 'Waiting for the requested worker', 'reason': None,
                'started_at': now(), 'finished_at': None, 'pause_requested': False, 'operations': []}
            self._save('journal.json', journal)
            self._reservation = sequence_id
            return journal

    def pause(self, sequence_id, actor):
        actor = actor_text(actor)
        with self.locked():
            journal = self._record('journal.json')
            if (not journal or journal.get('id') != sequence_id or journal.get('session') != self.session
                    or journal.get('status') not in ACTIVE or not self.active()):
                raise WorkError('No matching live automatic continuation is available to pause.')
            journal.update(pause_requested=True, status='pause_requested', pause_actor=actor, pause_requested_at=now(),
                reason='Pause requested. The current bounded operation finishes safely; no following operation will start.')
            atomic_json(self.directory / 'journal.json', journal)
            return journal

    def _update(self, **changes):
        with self.locked():
            journal = self._record('journal.json')
            if not journal or journal.get('id') != self._reservation or journal.get('session') != self.session:
                raise WorkError('The automatic-continuation reservation changed. Nothing will replay.')
            journal.update(changes); atomic_json(self.directory / 'journal.json', journal)
            return journal

    def _finish(self, status, reason):
        return self._update(status=status, reason=reason, current_step='Finished' if status == 'completed' else 'Paused', finished_at=now())

    def _paused(self):
        with self.locked():
            journal = self._record('journal.json')
            return bool(journal and journal.get('pause_requested'))

    def _begin_step(self, label):
        # Claim the next operation atomically with the pause request. Once the
        # claim is recorded it is the current operation allowed to finish.
        with self.locked():
            journal = self._record('journal.json')
            if not journal or journal.get('id') != self._reservation or journal.get('session') != self.session:
                raise WorkError('The automatic-continuation reservation changed.')
            if journal.get('pause_requested'):
                return False
            journal.update(current_step=label, status='running')
            journal.setdefault('operations', []).append({'label':label, 'started_at':now()})
            atomic_json(self.directory / 'journal.json', journal)
            return True

    def perform(self):
        # Reject uncertain/repeated dispatch before entering failure reporting;
        # a second call cannot rewrite an already completed sequence either.
        with self.locked():
            previous = self._record('journal.json')
            if (not self._reservation or not previous or previous.get('id') != self._reservation
                    or previous.get('session') != self.session or previous.get('status') not in {'reserved', 'pause_requested'}
                    or previous.get('dispatched_at')):
                raise WorkError('This sequence was already dispatched or belongs to an earlier launch. It will not replay.')
            previous.update(dispatched_at=now(), status='pause_requested' if previous.get('pause_requested') else 'dispatching')
            atomic_json(self.directory / 'journal.json', previous)
        try:
            with self.work.locked(), self.locked():
                state = self.work.load(); journal = self._record('journal.json')
                if (not journal or journal.get('id') != self._reservation or journal.get('session') != self.session
                        or journal.get('status') not in {'dispatching', 'pause_requested'}):
                    raise WorkError('This sequence was already dispatched or belongs to an earlier launch. It will not replay.')
                review = self._review(state, journal['candidate'], journal['review_hash'])
                binding = review['binding']; actor = journal['actor']
            if self._paused():
                return self._finish('paused', 'Paused before execution. No approved operation was started.')
            self._update(status='running', current_step='Continuing the approved sequence')
            operation = binding['operation']; receipt_hash = binding['receipt_hash']
            if operation == 'verify_then_qa':
                if not self._begin_step('Running the reviewed automatic verifier'):
                    return self._finish('paused', 'Paused before verification. No verifier or QA operation started.')
                host = HostVerification(self.work, active=self.active)
                host.reserve(binding['recipe']['recipe_hash'], binding['source']['candidate'], actor)
                observed = host.perform()
                if observed.get('status') != 'passed' or not observed.get('can_continue'):
                    return self._finish('paused', observed.get('error') or (observed.get('report') or {}).get('summary')
                        or 'Verification did not produce usable passing evidence. Review its recorded result; QA did not start.')
                receipt_hash = observed['receipt_hash']
                self._update(current_step='Verification passed; checking the separate QA gate', receipt_hash=receipt_hash)
            if self._paused():
                return self._finish('paused', 'Paused after the current operation. Saved verification remains available; independent QA has not been requested by this sequence.')
            # Recheck source/scope/history after the helper. It may add evidence,
            # but it cannot change the approved source or consume an AI step.
            with self.work.locked():
                state = self.work.load()
                if self._source_basis(state) != binding['source']:
                    raise WorkError('The approved candidate, scope, limits or history changed during automatic continuation. Review before proceeding.')
                if receipt_hash:
                    host = HostVerification(self.work)
                    recipe = host._recipe()
                    if recipe['recipe_hash'] != binding['recipe']['recipe_hash']:
                        raise WorkError('The registered verifier changed. Independent QA was not requested.')
                    host.receipt(state, receipt_hash)
            if not self._begin_step('Independent QA and remaining approved coordinator work' if receipt_hash else 'Engineering, checks and QA within the approved sequence'):
                return self._finish('paused', 'Paused before the next coordinator operation. Saved verification remains available.')
            result = self.work.resume(verification_receipt=receipt_hash) if receipt_hash else self.work.resume()
            if result['status'] == 'awaiting_acceptance':
                return self._finish('completed', 'Approved work finished. Review the candidate next; acceptance is a separate decision.')
            return self._finish('paused', result.get('reason') or 'The coordinator stopped for the next explicit decision. Review the saved task; nothing will replay automatically.')
        except (WorkError, OSError, ValueError, TypeError, KeyError) as error:
            message = str(error) if isinstance(error, WorkError) else 'Automatic continuation stopped. Inspect the saved records before another explicit review.'
            if self._reservation:
                try:
                    return self._finish('failed', message)
                except (WorkError, OSError, ValueError, TypeError, KeyError):
                    pass
            raise WorkError(message) from error

    def view(self):
        result = {'available': False, 'status': 'off', 'reason': None, 'candidate': None, 'can_prepare': False,
            'can_start': False, 'can_pause': False, 'review': None, 'journal': None, 'review_hint': None,
            'pause_hint': 'Pause takes effect between bounded operations. It does not kill a running check or AI request.'}
        try:
            state = self.work.load(); result['candidate'] = state['expected_fingerprint']
            journal = self._record('journal.json'); review = self._record('review.json')
            if journal:
                shown = copy.deepcopy(journal)
                live = journal.get('session') == self.session and bool(self.active())
                if shown.get('status') in ACTIVE and not live:
                    shown.update(status='interrupted', reason='This launch cannot confirm the old continuation worker. Inspect the task and prepare a new explicit review; nothing is replayed.')
                result.update(available=True, status=shown['status'], journal=shown, reason=shown.get('reason'),
                    can_pause=live and journal.get('status') in ACTIVE and not journal.get('pause_requested'))
                if shown['status'] in ACTIVE:
                    return result
            if state['status'] in {'accepted', 'awaiting_acceptance', 'closed_not_accepted', 'closed', 'retired'}:
                return result
            self._basis(state); result.update(available=True, can_prepare=True)
            if review:
                try:
                    self._review(state, state['expected_fingerprint'], review.get('review_hash'))
                    previous_same = bool(journal and journal.get('review_hash') == review.get('review_hash'))
                    if not previous_same:
                        result.update(status='review', review=review, can_start=True)
                except (WorkError, OSError, ValueError, TypeError, KeyError):
                    result['review_hint'] = 'The saved review is historical. Prepare a fresh review for this candidate and checkpoint.'
                    if not result.get('reason'):
                        result['reason'] = result['review_hint']
        except (WorkError, OSError, ValueError, TypeError, KeyError) as error:
            if result['available']:
                result['review_hint'] = str(error)
                if not result.get('reason'):
                    result['reason'] = str(error)
        return result
