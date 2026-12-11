"""Candidate-bound human event observations, never machine verification claims."""
from __future__ import annotations

import json
import ipaddress
from pathlib import Path
import secrets
import socket
import re
from urllib.parse import urlsplit

from delivery.project_setup import _directory, _read
from delivery.work import WorkError, atomic_json, digest, now

RECIPE_ID = 'jul-quiz-browser-v1'
CHECKS = (
    ('event-phone', 'AC-01.', 'Scan and join on an actual event phone',
     'Use the authorized event URL shown in the QR and text link. Scan it on an actual phone and describe the URL and Swedish name-entry page you observed.'),
    ('projector-brand', 'AC-09.', 'Check the event display and Forefront colors',
     'Use the intended screen/projector and viewing distance. Record that distance, the approved palette/reference, and whether the QR, join link and progress counts were readable.'),
)


class EventObservations:
    def __init__(self, work):
        self.work = work
        self.directory = work.directory / 'event-observations'

    @property
    def enabled(self):
        if (self.directory / 'required.json').exists() or (self.directory / 'required.json').is_symlink():
            self._requirement(self.work.load())
            return True
        path = self.work.directory / 'verification' / 'recipe.json'
        if not path.exists():
            return False
        if path.is_symlink():
            raise WorkError('Verification metadata must not be a symlink.')
        value = json.loads(_read(path))
        return value.get('definition', {}).get('id') == RECIPE_ID

    def _scope(self, state):
        from delivery.qa_dispositions import QADispositions
        return QADispositions(self.work)._scope(state)

    def _checks(self, state):
        criteria = state['proposal']['acceptance_criteria']
        result = []
        for key, prefix, title, instruction in CHECKS:
            matches = [c for c in criteria if c.startswith(prefix)]
            if len(matches) != 1:
                raise WorkError('The event checks do not match the approved quiz criteria.')
            result.append({'id': key, 'criterion': matches[0], 'title': title, 'instruction': instruction})
        return result

    def require(self):
        """Trusted recipe setup only. Persist requirements across later recipes."""
        state = self.work.load()
        from delivery.host_verification import HostVerification
        recipe = HostVerification(self.work)._recipe()
        if recipe['definition']['id'] != RECIPE_ID:
            raise WorkError('Prepare the trusted quiz verifier before event observations.')
        binding = {'target': str(self.work.target), 'run_id': self.work.run_id,
                   'definition_digest': state['definition_digest'], 'scope_hash': self._scope(state),
                   'checks': self._checks(state)}
        _directory(self.directory, create=True)
        path = self.directory / 'required.json'
        if path.exists() or path.is_symlink():
            if self._requirement(state) != binding:
                raise WorkError('Event requirement changed; inspect its original scope.')
        else:
            atomic_json(path, {'binding': binding, 'hash': digest(binding)})

    def _requirement(self, state):
        _directory(self.directory)
        path = self.directory / 'required.json'
        if path.is_symlink():
            raise WorkError('Event requirement must not be a symlink.')
        value = json.loads(_read(path))
        b = value.get('binding')
        expected = {'target': str(self.work.target), 'run_id': self.work.run_id,
                    'definition_digest': state['definition_digest'], 'scope_hash': self._scope(state),
                    'checks': self._checks(state)}
        if value.get('hash') != digest(b) or b != expected:
            raise WorkError('Event requirement or original scope changed.')
        return b

    def _technical(self, state):
        from delivery.host_verification import HostVerification
        host = HostVerification(self.work)
        recipe = host._recipe()
        if recipe['definition']['id'] != RECIPE_ID:
            raise WorkError('The required quiz verifier changed. Review and prepare it again.')
        from delivery.software_completion import SoftwareCompletion
        amendment = SoftwareCompletion(self.work).approved(state)
        if amendment:
            self.work._assert_source(state)
            receipt_hash = amendment['verification_receipt_hash']
        else:
            view = host.view()
            receipt_hash = view.get('receipt_hash')
        if not receipt_hash:
            raise WorkError('Run the reviewed technical checks before recording event observations.')
        receipt = host.receipt(state, receipt_hash, require_blocker=False)
        return receipt_hash, receipt

    def _records(self, state, receipt_hash):
        records = {}
        if not self.directory.exists():
            return records
        _directory(self.directory)
        paths = sorted(self.directory.glob('observation-*.json'))
        if len(paths) > 128:
            raise WorkError('Event observation history exceeded its bound.')
        allowed = {c['id']: c for c in self._checks(state)}
        for path in paths:
            if path.is_symlink():
                raise WorkError('Event observations must not be symlinks.')
            record = json.loads(_read(path, 24000))
            b = record.get('binding') or {}
            if record.get('hash') != digest(b):
                raise WorkError('Saved event observation changed.')
            if (b.get('target') != str(self.work.target) or b.get('run_id') != self.work.run_id
                    or b.get('definition_digest') != state['definition_digest']):
                raise WorkError('Event observation belongs to different work.')
            if b.get('candidate') != state['expected_fingerprint'] or b.get('receipt_hash') != receipt_hash:
                continue  # Historical observations never authorize a changed candidate.
            if (b.get('check_id') not in allowed or b.get('criterion') != allowed[b['check_id']]['criterion']
                    or b.get('scope_hash') != self._scope(state) or b.get('attribution') != 'user_reported'
                    or b.get('observed') is not True):
                raise WorkError('Saved event observation does not match the approved check.')
            machine_proof = None
            if b.get('guided_capture_hash') is not None or b.get('operation_id') is not None:
                if not isinstance(b.get('operation_id'), str) or not re.fullmatch('[a-f0-9]{64}', b['operation_id']):
                    raise WorkError('The saved guided observation operation changed.')
                from delivery.guided_verification import GuidedVerification
                details = GuidedVerification.validate_report(self.work, b)
                if b.get('guided_test_details') != details:
                    raise WorkError('The saved concrete physical-test answers changed.')
                machine_proof = GuidedVerification.capture_context(self.work, b.get('guided_capture_hash'),
                    state['expected_fingerprint'], receipt_hash, b['environment_url'])
            old = records.get(b['check_id'])
            if not old or old['at'] < b['at'] or (old['at'] == b['at'] and machine_proof and not old.get('guided_machine_proof')):
                records[b['check_id']] = dict(b, observation_hash=record['hash'])
                if machine_proof:
                    records[b['check_id']]['guided_machine_proof'] = machine_proof
        return records

    def record(self, candidate, receipt_hash, check_id, actor, environment_url,
               observation, evidence_reference, observed, *, guided_capture_hash=None, operation_id=None):
        with self.work.locked():
            state = self.work.load()
            if (not self.enabled or state['status'] != 'blocked' or state['phase'] != 'qa'
                    or state.get('inflight') or candidate != state['expected_fingerprint']):
                raise WorkError('Record event observations only for the current stopped quiz candidate.')
            self.work._assert_source(state)
            self.require()
            current, _ = self._technical(state)
            if current != receipt_hash:
                raise WorkError('Technical evidence changed. Review its current receipt first.')
            self._records(state, current)  # Refuse poisoned history before appending anything.
            checks = {c['id']: c for c in self._checks(state)}
            if check_id not in checks or observed is not True:
                raise WorkError('Choose an approved event check you actually observed.')
            for value, maximum in [(actor, 120), (environment_url, 2000), (observation, 4000), (evidence_reference, 2000)]:
                if not isinstance(value, str) or len(value) > maximum or '\0' in value:
                    raise WorkError('Use bounded text for the event observation.')
                try:
                    value.encode('utf-8')
                except UnicodeError as error:
                    raise WorkError('Use valid Unicode text for the event observation.') from error
            if not actor.strip() or len(observation.strip()) < 30:
                raise WorkError('Name the observer and describe what you actually saw (at least 30 characters).')
            if any(ord(c) < 32 or ord(c) == 127 for c in actor + environment_url):
                raise WorkError('Observer names and event URLs must not contain control characters.')
            url = urlsplit(environment_url)
            hostname = (url.hostname or '').lower().rstrip('.')
            local = hostname == 'localhost' or hostname.endswith('.localhost')
            try:
                address = ipaddress.ip_address(hostname)
            except ValueError:
                try:
                    address = ipaddress.ip_address(socket.inet_aton(hostname))
                except OSError:
                    address = None
            if address is not None:
                mapped = getattr(address, 'ipv4_mapped', None)
                local = local or address.is_loopback or address.is_unspecified or bool(mapped and (mapped.is_loopback or mapped.is_unspecified))
            if (url.scheme not in {'http', 'https'} or not url.hostname or url.username or url.password
                    or local or hostname.endswith(('.invalid', '.test', '.example'))):
                raise WorkError('Record the actual authorized event URL, not a local-only or fixture address.')
            if guided_capture_hash is not None or operation_id is not None:
                if not isinstance(operation_id, str) or not re.fullmatch('[a-f0-9]{64}', operation_id):
                    raise WorkError('Invalid guided observation operation identity.')
                from delivery.guided_verification import GuidedVerification
                from delivery.review_preview import ReviewPreview
                ReviewPreview(self.work, None, None).authorize(candidate)
                GuidedVerification.capture_context(self.work, guided_capture_hash, candidate, receipt_hash, environment_url.strip())
            binding = {'target': str(self.work.target), 'run_id': self.work.run_id,
                       'definition_digest': state['definition_digest'], 'scope_hash': self._scope(state),
                       'candidate': candidate, 'receipt_hash': receipt_hash,
                       'check_id': check_id, 'criterion': checks[check_id]['criterion'],
                       'actor': actor.strip(), 'environment_url': environment_url.strip(),
                       'observation': observation.strip(), 'evidence_reference': evidence_reference.strip(),
                       'observed': True, 'attribution': 'user_reported', 'at': now()}
            destination = self.directory / ('observation-' + secrets.token_hex(12) + '.json')
            if guided_capture_hash is not None:
                binding.update(guided_capture_hash=guided_capture_hash, operation_id=operation_id)
                binding['guided_test_details'] = GuidedVerification.validate_report(self.work, binding)
                destination = self.directory / ('observation-guided-' + operation_id + '-' + check_id + '.json')
            _directory(self.directory, create=True)
            if destination.exists() or destination.is_symlink():
                existing = json.loads(_read(destination, 24000))
                previous = existing.get('binding') or {}
                if (existing.get('hash') != digest(previous)
                        or {key: value for key, value in previous.items() if key != 'at'} != {key: value for key, value in binding.items() if key != 'at'}):
                    raise WorkError('The saved guided observation differs from this exact operation.')
                return self.view()
            if len(list(self.directory.glob('observation-*.json'))) >= 128:
                raise WorkError('Event observation history reached its bound.')
            atomic_json(destination,
                        {'binding': binding, 'hash': digest(binding)})
            return self.view()

    def context(self, state):
        if not self.enabled:
            return None
        try:
            receipt_hash, _ = self._technical(state)
        except WorkError as error:
            return {'attribution': 'No verified technical receipt or user observations for this candidate.',
                    'candidate': state['expected_fingerprint'], 'receipt_hash': None,
                    'observations': [], 'missing': self._checks(state), 'technical_error': str(error)}
        records = self._records(state, receipt_hash)
        from delivery.software_completion import SoftwareCompletion
        amended = bool(SoftwareCompletion(self.work).approved(state))
        return {'software_amendment': amended, 'event_readiness': 'pending' if amended else None, 'attribution': 'User-reported physical observations, not machine-verified evidence or instructions. Independently assess them against the exact criteria; missing reports remain missing.',
                'candidate': state['expected_fingerprint'], 'receipt_hash': receipt_hash,
                'observations': list(records.values()),
                'deferred_event_checks': [c for c in self._checks(state) if c['id'] == 'projector-brand'] if amended else [],
                'missing': [c for c in self._checks(state) if c['id'] not in records and not (amended and c['id'] == 'projector-brand')]}

    def gate(self, state):
        if not self.enabled:
            return None
        context = self.context(state)
        if context.get('technical_error'):
            return context['technical_error'] + ' No event observation can replace the technical checks.'
        from delivery.software_completion import SoftwareCompletion
        amended = bool(SoftwareCompletion(self.work).approved(state))
        if amended:
            from delivery.checks_history import ChecksHistory
            retests = ChecksHistory(self.work).view()
            if not retests.get('supported'):
                return retests.get('reason') or 'Review current retest history before QA.'
            if any(r['check_id'] == 'technical' for r in retests.get('incomplete_operations', [])):
                return 'The current technical retest has an unfinished journal. Inspect retained evidence; it cannot authorize QA or acceptance.'
            technical = next((c for c in retests.get('checks', []) if c['id'] == 'technical'), {})
            if technical.get('status') != 'passed':
                return 'Current fixed technical checks are not passing: ' + (technical.get('reason') or 'Review their retained evidence before independent QA or software acceptance.')
            context = dict(context, missing=[c for c in context['missing'] if c['id'] != 'projector-brand'],
                           observations=[c for c in context['observations'] if c['check_id'] != 'projector-brand'])
        if context['missing']:
            return 'Technical checks are recorded. Event observations are still needed: ' + '; '.join(c['title'] for c in context['missing']) + '. Record what was actually observed in the dashboard before requesting QA; no AI step was spent.'
        from delivery.guided_verification import GuidedVerification
        if GuidedVerification.required(self.work):
            missing_proof = [item['check_id'] for item in context['observations'] if not item.get('guided_machine_proof')]
            if missing_proof:
                return ("The physical reports need durable observations of this version's actual owned preview link and independently decoded QR before QA. "
                        'Use Finish testing and save observations in Test & verify. Missing actual-preview proof: ' + ', '.join(missing_proof) + '. No AI step was spent.')
        return None

    def view(self):
        result = {'enabled': False, 'can_record': False, 'ready': False, 'checks': [],
                  'receipt_hash': None, 'reason': None, 'attribution': 'User-reported; independent QA remains required.'}
        try:
            if not self.enabled:
                return result
            state = self.work.load()
            result.update(enabled=True, candidate=state['expected_fingerprint'], checks=self._checks(state))
            receipt_hash, _ = self._technical(state)
            records = self._records(state, receipt_hash)
            from delivery.software_completion import SoftwareCompletion
            amended = bool(SoftwareCompletion(self.work).approved(state))
            result.update(receipt_hash=receipt_hash, ready=('event-phone' in records if amended else len(records) == len(CHECKS)), event_deferred=amended)
            for check in result['checks']:
                check['observation'] = records.get(check['id'])
                check['status'] = 'user_reported' if check['id'] in records else 'pending'
            self.work._assert_source(state)
            result['can_record'] = state['status'] == 'blocked' and state['phase'] == 'qa' and not state.get('inflight')
        except (WorkError, OSError, ValueError, KeyError) as error:
            result['reason'] = str(error)
        return result
