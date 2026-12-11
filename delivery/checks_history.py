"""Explicit fixed verification and physical retests, separate from acceptance history."""
from __future__ import annotations
import copy
import contextlib
import hashlib
import re
import secrets
import shutil
from delivery.project_setup import _directory, _json, _read
from delivery.software_completion import SoftwareCompletion, actor_name
from delivery.work import WorkError, atomic_json, digest, now

CHECKS = {'technical': 'Fixed technical checks', 'event-projector': 'Intended event display / projector'}


class ChecksHistory:
    def __init__(self, work, manager=None, project_id=None):
        self.work, self.manager, self.project_id = work, manager, project_id
        self.directory = work.directory / 'checks-history'

    def _base(self, state, check_id, actor):
        if check_id not in CHECKS:
            raise WorkError('Choose an existing supported fixed check.')
        amendment = SoftwareCompletion(self.work).approved(state)
        if not amendment:
            raise WorkError('Approve the software completion amendment before using retests.')
        if state.get('inflight') or state.get('closure'):
            raise WorkError('Retest only a stopped current candidate.')
        from delivery.host_verification import HostVerification
        recipe = HostVerification(self.work)._recipe()
        if recipe['definition']['id'] != 'jul-quiz-browser-v1':
            raise WorkError('Retests support the existing Jul-quiz verifier only.')
        return {'target': str(self.work.target), 'run_id': self.work.run_id, 'candidate': state['expected_fingerprint'],
                'amendment_hash': amendment['amendment_hash'], 'definition_digest': state['definition_digest'],
                'recipe_hash': recipe['recipe_hash'], 'check_id': check_id, 'actor': actor_name(actor),
                'environment': {'target': str(self.work.target), 'recipe_hash': recipe['recipe_hash'],
                                'checks': copy.deepcopy(state['definition']['checks']), 'network': state['definition'].get('check_network', 'none')}}

    def _history(self):
        if not self.directory.exists():
            return []
        _directory(self.directory)
        paths = sorted(self.directory.glob('result-*.json'))
        if len(paths) > 128:
            raise WorkError('Retest history exceeds its bound.')
        results = []
        for path in paths:
            saved = _json(path)
            b = saved.get('binding') or {}
            if saved.get('hash') != digest(b) or b.get('target') != str(self.work.target) or b.get('run_id') != self.work.run_id:
                raise WorkError('Retest history changed or belongs to another project.')
            state = self.work.load()
            if not any(e.get('event') == 'checks_retest.finished' and e.get('detail') == {
                    'result_hash': saved['hash'], 'review_hash': b.get('review_hash'), 'candidate': b.get('candidate')} for e in state['events']):
                raise WorkError('Retest result lacks its immutable coordinator authority.')
            reservation = _json(self.directory / ('reservation-' + b['review_hash'] + '.json'))
            reserved = reservation.get('binding') or {}
            if reservation.get('hash') != digest(reserved) or not any(e.get('event') == 'checks_retest.requested' and e.get('detail') == {
                    'review_hash': b['review_hash'], 'reservation_hash': reservation['hash'], 'candidate': b['candidate']} for e in state['events']):
                raise WorkError('Retest reservation authority changed.')
            if any(b.get(k) != v for k, v in reserved.items() if k != 'status'):
                raise WorkError('Retest result changed its reviewed source, operator or environment.')
            if b.get('check_id') == 'event-projector' and b.get('status') == 'passed':
                if not (b.get('observation') or {}).get('display_confirmed') or not any(e['path'].endswith('/capture.json') for e in b.get('evidence', [])):
                    raise WorkError('Event pass requires actual captured preview and attributed physical answers.')
            # Validate evidence every time; an old pass is never inherited silently.
            for evidence in b.get('evidence', []):
                relative = evidence.get('path', '')
                if not relative or relative.startswith('/') or '..' in relative.split('/'):
                    raise WorkError('Unsafe retest evidence path.')
                data = _read(self.directory / relative, 8 * 1024 * 1024)
                if hashlib.sha256(data).hexdigest() != evidence.get('sha256'):
                    raise WorkError('Retest evidence changed.')
            results.append(dict(b, result_hash=saved['hash']))
        return sorted(results, key=lambda x: x['finished_at'])

    def authority_events(self, state):
        results = self._history()
        allowed = set()
        for event in state.get('events', []):
            detail = event.get('detail') or {}
            if event.get('event') == 'checks_retest.finished' and any(
                    r['result_hash'] == detail.get('result_hash') and r['review_hash'] == detail.get('review_hash')
                    and r['candidate'] == detail.get('candidate') for r in results):
                allowed.add(digest(event))
            if event.get('event') == 'checks_retest.requested':
                identifier = detail.get('review_hash', '')
                if not re.fullmatch('[a-f0-9]{64}', identifier):
                    raise WorkError('Retest request identifier changed.')
                saved = _json(self.directory / ('reservation-' + identifier + '.json'))
                if saved.get('hash') != digest(saved.get('binding')) or detail != {
                        'review_hash': identifier, 'reservation_hash': saved['hash'], 'candidate': saved['binding']['candidate']}:
                    raise WorkError('Retest request authority changed.')
                allowed.add(digest(event))
        return allowed

    def review(self, candidate, check_id, actor):
        with self.work.locked():
            state = self.work.load()
            b = self._base(state, check_id, actor)
            if candidate != b['candidate']:
                raise WorkError('Review the exact current candidate.')
            self._history()
            if check_id == 'technical' and self.manager and self.manager.active(self.project_id):
                raise WorkError('Stop the owned app before running technical checks.')
            if check_id == 'event-projector':
                if not self.manager:
                    raise WorkError('Start the owned app and enable its reviewed phone URL before reviewing an event retest.')
                record = self.manager.status(self.project_id, self.work.run_id)
                if not record or record.get('status') != 'ready' or not record.get('participant_url') or not record.get('network_enabled'):
                    raise WorkError('Enable the exact reviewed private-network app before event retest review.')
                identity = self.manager.capture_identity(self.project_id, self.work.run_id, candidate, record['preview_id'])
                from delivery.guided_verification import current_review_runtime, capture_helpers
                b['reviewed_session'] = {'preview_id': record['preview_id'], 'participant_url': record['participant_url'], 'runtime': identity['runtime'], 'runtime_authority': current_review_runtime(self.work), 'helpers': capture_helpers()}
            b['effects'] = ('Run the original frozen project commands and Jul-quiz verification recipe in isolated evidence directories. No AI, source edits or acceptance change.'
                            if check_id == 'technical' else 'Capture the current reviewed private-network app link and QR before stopping its owned runtime. Save attributed physical display observation separately from software acceptance.')
            b['request_id'] = secrets.token_hex(16)
            h = digest(b)
            _directory(self.directory, create=True)
            if len(list(self.directory.glob('review-*.json'))) >= 128:
                raise WorkError('Retest review history reached its bound.')
            atomic_json(self.directory / ('review-' + h + '.json'), {'binding': b, 'hash': h})
            return dict(b, review_hash=h)

    def reserve(self, review_hash, candidate, check_id, actor, observation=None):
        with self.work.locked():
            state = self.work.load()
            base = self._base(state, check_id, actor)
            if not isinstance(review_hash, str) or not re.fullmatch('[a-f0-9]{64}', review_hash):
                raise WorkError('Review exact retest effects first.')
            saved = _json(self.directory / ('review-' + review_hash + '.json'))
            b = saved.get('binding') or {}
            if candidate != base['candidate'] or saved.get('hash') != digest(b) or any(b.get(k) != v for k, v in base.items()):
                raise WorkError('Retest review is stale or changed.')
            self._history()
            if (self.directory / ('operation-' + review_hash + '.json')).exists():
                raise WorkError('This retest was already requested; review a new explicit retest.')
            for path in self.directory.glob('operation-*.json'):
                if _json(path).get('status') in {'reserved', 'running'}:
                    raise WorkError('Another retest is active or interrupted. Inspect its evidence before retrying.')
            if check_id == 'technical' and self.manager and self.manager.active(self.project_id):
                raise WorkError('Stop owned app before technical retesting.')
            if check_id == 'event-projector':
                from delivery.guided_verification import clean_draft, GuidedVerification
                draft = clean_draft(observation)
                if draft['actor'].strip() != base['actor'] or not draft['display_confirmed'] or GuidedVerification(self.work)._requirements(draft):
                    raise WorkError('Record the named observer and complete intended display, distance, reference and readability answers.')
                if not self.manager:
                    raise WorkError('An owned reviewed app session is required for physical retesting.')
                record = self.manager.status(self.project_id, self.work.run_id)
                if not record or record.get('status') != 'ready' or record.get('candidate') != candidate or draft['environment_url'] != record.get('participant_url'):
                    raise WorkError('Observe the exact running reviewed participant URL.')
                identity = self.manager.capture_identity(self.project_id, self.work.run_id, candidate, record['preview_id'])
                from delivery.guided_verification import current_review_runtime, capture_helpers
                if b.get('reviewed_session') != {'preview_id': record['preview_id'], 'participant_url': record['participant_url'], 'runtime': identity['runtime'], 'runtime_authority': current_review_runtime(self.work), 'helpers': capture_helpers()}:
                    raise WorkError('The reviewed event app session changed; review its exact network environment again.')
                b['observation'] = draft
                from delivery.guided_verification import current_review_runtime
                b['runtime'] = identity['runtime']
                b['runtime_authority'] = current_review_runtime(self.work)
                b['preview_id'] = record['preview_id']
            operation = dict(b, review_hash=review_hash, status='reserved', started_at=now())
            operation['reservation_hash'] = digest(operation)
            atomic_json(self.directory / ('reservation-' + review_hash + '.json'), {'binding': operation, 'hash': digest(operation)})
            atomic_json(self.directory / ('operation-' + review_hash + '.json'), operation)
            self.work.save(state, 'checks_retest.requested', {'review_hash': review_hash, 'reservation_hash': digest(operation), 'candidate': candidate})
            return operation

    def perform(self, review_hash):
        # The target lock is held for all effects; GET never calls this method.
        with self.work.locked():
            path = self.directory / ('operation-' + review_hash + '.json')
            operation = _json(path)
            if operation.get('status') != 'reserved' or operation.get('reservation_hash') != digest({k: v for k, v in operation.items() if k != 'reservation_hash'}):
                raise WorkError('Retest already started; interrupted execution is never replayed.')
            state = self.work.load()
            reservation = _json(self.directory / ('reservation-' + review_hash + '.json'))
            if reservation != {'binding': operation, 'hash': digest(operation)} or not any(e.get('event') == 'checks_retest.requested' and e.get('detail') == {
                    'review_hash': review_hash, 'reservation_hash': reservation['hash'], 'candidate': operation['candidate']} for e in state['events']):
                raise WorkError('Retest request authority changed.')
            base = self._base(state, operation['check_id'], operation['actor'])
            if any(operation.get(k) != v for k, v in base.items()):
                raise WorkError('Current source or check authority changed after retest review.')
            operation['status'] = 'running'
            atomic_json(path, operation)
            attempt = self.directory / ('attempt-' + review_hash)
            _directory(attempt, create=True)
            evidence, error, passed = [], None, False
            try:
                if operation['check_id'] == 'technical':
                    # A shallow coordinator clone writes only this attempt's state and logs.
                    # Its executor is used solely for approved check containment, never roles.
                    shadow = copy.copy(self.work)
                    shadow.directory, shadow.state_path = attempt, attempt / 'state.json'
                    shadow.locked = contextlib.nullcontext
                    for name in ('brief.md', 'scope.md', 'plan.md', 'scope.json'):
                        source = self.work.directory / name
                        if source.is_file() and not source.is_symlink():
                            shutil.copyfile(source, attempt / name)
                    local = copy.deepcopy(state)
                    local.update(status='blocked', phase='qa', blocked_kind='prerequisite', reason='Explicit fixed retest', inflight=None)
                    atomic_json(shadow.state_path, local)
                    passed = shadow._checks(local)
                    if passed:
                        from delivery.host_verification import HostVerification
                        original = HostVerification(self.work)
                        host = HostVerification(shadow)
                        _directory(host.directory, create=True)
                        recipe = original._recipe()
                        local.update(status='blocked', phase='qa', blocked_kind='prerequisite', reason='Explicit fixed retest', inflight=None)
                        atomic_json(shadow.state_path, local)
                        definition = recipe['definition']
                        registration = {k: copy.deepcopy(definition[k]) for k in ('id', 'title', 'description', 'effects', 'checks', 'argv', 'timeout_seconds')}
                        registration.update(schema_version=1, files=[{'source': str(original.directory / 'bundles' / recipe['recipe_hash'] / name), 'path': name} for name in definition['files']])
                        fresh = host.register(registration, operation['actor'])
                        host.reserve(fresh['recipe_hash'], operation['candidate'], operation['actor'])
                        outcome = host.perform()
                        passed = outcome.get('status') == 'passed'
                        # view status is the saved journal status on all existing profiles.
                        passed = _json(host.directory / 'journal.json').get('status') == 'passed'
                else:
                    from delivery.preview_capture import capture_preview
                    from delivery.guided_verification import current_review_runtime, capture_helpers
                    identity = self.manager.capture_identity(self.project_id, self.work.run_id, operation['candidate'], operation['preview_id'])
                    if (identity['runtime'] != operation['runtime'] or current_review_runtime(self.work) != operation['runtime_authority']
                            or capture_helpers() != operation['reviewed_session']['helpers']):
                        raise WorkError('The reviewed runtime changed.')
                    facts, png = capture_preview(identity['record'], identity['ownership_hash'])
                    atomic_json(attempt / 'capture.json', facts)
                    (attempt / 'qr.png').write_bytes(png)
                    stopped = self.manager.stop(self.project_id, self.work.run_id, operation['candidate'])
                    if stopped.get('status') != 'stopped':
                        raise WorkError('Owned runtime cleanup is not confirmed.')
                    self.work._assert_source(self.work.load())
                    passed = True
            except (WorkError, OSError, ValueError, KeyError, TypeError) as failure:
                error = str(failure)
            finally:
                if operation['check_id'] == 'event-projector' and self.manager:
                    try:
                        self.manager.stop(self.project_id, self.work.run_id, operation['candidate'])
                    except (WorkError, OSError) as failure:
                        error, passed = str(failure), False
                for item in sorted(attempt.rglob('*')):
                    if item.is_file() and not item.is_symlink():
                        data = _read(item, 8 * 1024 * 1024)
                        evidence.append({'path': str(item.relative_to(self.directory)), 'sha256': hashlib.sha256(data).hexdigest()})
                result = dict(operation, status='passed' if passed and not error else 'failed', error=error,
                              finished_at=now(), evidence=evidence,
                              attribution='Actual fixed subprocess checks' if operation['check_id'] == 'technical' else 'User-reported intended event display observation with machine-observed owned preview link/QR; no machine physical-readability claim')
                atomic_json(self.directory / ('result-' + review_hash + '.json'), {'binding': result, 'hash': digest(result)})
                atomic_json(path, dict(result, evidence=evidence))
                current_state = self.work.load()
                self.work.save(current_state, 'checks_retest.finished', {'result_hash': digest(result), 'review_hash': review_hash, 'candidate': result['candidate']})
            return result

    def view(self):
        result = {'supported': False, 'reason': None, 'checks': [], 'history': [], 'review': None}
        try:
            state = self.work.load()
            amendment = SoftwareCompletion(self.work).approved(state)
            if not amendment:
                raise WorkError('Checks & history requires the approved Jul-quiz software completion amendment.')
            history = self._history()
            self.authority_events(state)
            incomplete = []
            if self.directory.exists():
                for path in sorted(self.directory.glob('operation-*.json')):
                    operation = _json(path)
                    if operation.get('status') not in {'reserved', 'running'}:
                        matching = next((r for r in history if r['review_hash'] == operation.get('review_hash')), None)
                        if not matching or operation != {k: v for k, v in matching.items() if k != 'result_hash'}:
                            raise WorkError('Retest operation differs from its retained authoritative result.')
                    if operation.get('status') in {'reserved', 'running'}:
                        reservation = _json(self.directory / ('reservation-' + operation['review_hash'] + '.json'))
                        b = reservation.get('binding') or {}
                        if any(operation.get(k) != v for k, v in b.items() if k != 'status'):
                            raise WorkError('Unfinished retest metadata changed.')
                        incomplete.append(dict(operation, status='incomplete', finished_at=None,
                                               error='This retest has an unfinished journal. Its saved notes and attempt files are retained. Inspect owned processes; execution is never automatically replayed.',
                                               evidence=[{'path': str(p.relative_to(self.directory))} for p in (self.directory / ('attempt-' + operation['review_hash'])).rglob('*') if p.is_file() and not p.is_symlink()]))
            result.update(supported=True, history=history + incomplete, incomplete_operations=incomplete, candidate=state['expected_fingerprint'])
            from delivery.event_observations import EventObservations
            result['source_history'] = {'original_qa': copy.deepcopy(state.get('reports', {}).get('qa')), 'original_acceptance': copy.deepcopy(state.get('acceptance')), 'physical_observations': EventObservations(self.work).view().get('checks', []), 'frozen_checks': copy.deepcopy(state.get('check_results', []))}
            for key, title in CHECKS.items():
                current = [r for r in history if r['check_id'] == key and r['candidate'] == state['expected_fingerprint'] and r['amendment_hash'] == amendment['amendment_hash']]
                if key == 'event-projector':
                    from delivery.guided_verification import current_review_runtime
                    authority = current_review_runtime(self.work)
                    from delivery.guided_verification import capture_helpers
                    current = [r for r in current if r.get('runtime_authority') == authority and (r.get('reviewed_session') or {}).get('helpers') == capture_helpers()]
                latest = current[-1] if current else {}
                if key == 'technical' and not latest:
                    from delivery.host_verification import HostVerification
                    from delivery.project_checks import assert_passing_checks
                    try:
                        assert_passing_checks(self.work, state, state['expected_fingerprint'])
                        receipt = HostVerification(self.work).receipt(state, amendment['verification_receipt_hash'], require_blocker=False)
                        latest = {'status': 'passed', 'finished_at': receipt.get('at'), 'candidate': receipt['candidate'],
                                  'environment': {'target': str(self.work.target), 'recipe_hash': receipt['recipe_hash'],
                                                  'checks': copy.deepcopy(state['definition']['checks']), 'network': state['definition'].get('check_network', 'none')},
                                  'evidence': copy.deepcopy(receipt['report']['artifacts']), 'source': 'original',
                                  'error': None, 'notice': 'Original validated technical verification; no retest recorded.'}
                    except (WorkError, OSError, ValueError, KeyError) as failure:
                        latest = {'status': 'unavailable', 'error': str(failure)}

                pending = [r for r in incomplete if r['check_id'] == key and r['candidate'] == state['expected_fingerprint']]
                if pending:
                    latest = pending[-1]
                result['checks'].append({'id': key, 'title': title, 'status': latest.get('status', 'pending'), 'result': latest.get('status', 'pending'),
                                         'time': latest.get('finished_at'), 'candidate': latest.get('candidate', state['expected_fingerprint']),
                                         'environment': latest.get('environment'), 'evidence': latest.get('evidence', []),
                                         'reason': latest.get('error') or latest.get('notice') or ('No retest recorded for this version.' if not latest else None), 'source': latest.get('source', 'retest' if latest else None),
                                         'can_retest': not state.get('inflight') and not state.get('closure') and not incomplete})
        except (WorkError, OSError, ValueError, KeyError) as error:
            result['reason'] = str(error)
        return result
