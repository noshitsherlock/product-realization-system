"""Durable notes and explicit capture → stop → user-report sequencing."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

from delivery.event_observations import EventObservations
from delivery.project_setup import _directory, _json, _read
from delivery.project_preview import CORE, ACTIVE, runtime_snapshot
from delivery.review_preview import ReviewPreview, review_interface
from delivery.work import WorkError, atomic_json, digest, now

TEXT_FIELDS = {'actor': 120, 'environment_url': 2000, 'phone_observation': 4000, 'phone_reference': 2000,
               'display_observation': 4000, 'display_reference': 2000}
BOOL_FIELDS = {'phone_confirmed', 'display_confirmed'}
DETAILS = {'phone_opened_url': bool, 'phone_swedish_entry': bool, 'display_name': 200,
           'viewing_distance': 120, 'palette_reference': 500, 'readable_qr': bool,
           'readable_link': bool, 'readable_counts': bool}


def clean_draft(value):
    if not isinstance(value, dict) or set(value) - (set(TEXT_FIELDS) | BOOL_FIELDS | {'details'}):
        raise WorkError('Use only the supported test-note fields.')
    result = {}
    for key, maximum in TEXT_FIELDS.items():
        text = value.get(key, '')
        if not isinstance(text, str) or len(text) > maximum or '\0' in text:
            raise WorkError('Test notes must use bounded text.')
        try:
            text.encode('utf-8')
        except UnicodeError as error:
            raise WorkError('Test notes must contain valid Unicode.') from error
        if key in {'actor', 'environment_url'} and any(ord(c) < 32 or ord(c) == 127 for c in text):
            raise WorkError('Observer names and event URLs must not contain control characters.')
        result[key] = text
    for key in BOOL_FIELDS:
        flag = value.get(key, False)
        if type(flag) is not bool:
            raise WorkError('Test confirmations must be explicit booleans.')
        result[key] = flag
    details = value.get('details', {})
    if not isinstance(details, dict) or set(details) - set(DETAILS):
        raise WorkError('Unknown concrete test details.')
    result['details'] = {}
    for key, kind in DETAILS.items():
        item = details.get(key, False if kind is bool else '')
        if kind is bool:
            if type(item) is not bool:
                raise WorkError('Concrete test confirmations must be booleans.')
        elif not isinstance(item, str) or len(item) > kind or '\0' in item:
            raise WorkError('Concrete test details must use bounded text.')
        elif any(ord(c) < 32 or ord(c) == 127 for c in item):
            raise WorkError('Concrete test details must not contain control characters.')
        if isinstance(item, str):
            try:
                item.encode('utf-8')
            except UnicodeError as error:
                raise WorkError('Concrete test details must contain valid Unicode.') from error
        result['details'][key] = item
    return result


def capture_helpers():
    paths = ('delivery/preview_capture.py', 'delivery/qr_observation.py',
             'adapters/web/preview.py', 'adapters/web/participant_gateway.py')
    return {name: hashlib.sha256(_read(CORE / name, 1024 * 1024)).hexdigest() for name in paths}


def current_review_runtime(work):
    runtime = runtime_snapshot(work.target, verify_tools=True)
    runtime['review_interface'] = 'jul-quiz-v1'
    runtime['review_adapters'] = {name: hashlib.sha256(_read(CORE / name, 1024 * 1024)).hexdigest()
        for name in ('adapters/web/preview.py', 'adapters/web/participant_gateway.py')}
    return runtime


class GuidedVerification:
    def __init__(self, work, manager=None, project_id=None):
        self.work, self.manager, self.project_id = work, manager, project_id
        self.directory = work.directory / 'guided-verification'
        self.events = EventObservations(work)

    @staticmethod
    def required(work):
        owner = GuidedVerification(work)
        path = owner.directory / 'required.json'
        if path.exists() or path.is_symlink():
            _directory(owner.directory)
            saved = _json(path)
            state = work.load()
            expected = {'target': str(work.target), 'run_id': work.run_id,
                        'definition_digest': state['definition_digest'], 'scope_hash': owner.events._scope(state)}
            if saved.get('binding') != expected or saved.get('hash') != digest(expected):
                raise WorkError('The guided evidence requirement changed; review its saved metadata.')
            return True
        return owner.events.enabled and review_interface(work.target, work.run_id) == 'jul-quiz-v1'

    def _require(self, state):
        binding = {'target': str(self.work.target), 'run_id': self.work.run_id,
                   'definition_digest': state['definition_digest'], 'scope_hash': self.events._scope(state)}
        path = self.directory / 'required.json'
        if path.exists() or path.is_symlink():
            self.required(self.work)
            return
        _directory(self.directory, create=True)
        atomic_json(path, {'binding': binding, 'hash': digest(binding)})

    def _supported(self):
        if review_interface(self.work.target, self.work.run_id) != 'jul-quiz-v1' or not self.events.enabled:
            raise WorkError('Guided testing currently supports the reviewed Python Jul-quiz interface only.')

    def _current(self, candidate, *, checks=True):
        self._supported()
        state = self.work.load()
        self.work._assert_source(state)
        self.work._assert_approval(state)
        if (state['expected_fingerprint'] != candidate or state['status'] != 'blocked'
                or state.get('phase') != 'qa' or state.get('inflight') or state.get('acceptance')):
            raise WorkError('Refresh this task: guided testing requires the current stopped QA candidate.')
        if checks:
            ReviewPreview(self.work, self.manager, self.project_id).authorize(candidate)
        return state

    def _draft_path(self, candidate):
        if not isinstance(candidate, str) or not re.fullmatch('[a-f0-9]{64}', candidate):
            raise WorkError('Invalid guided-test candidate.')
        return self.directory / ('draft-' + candidate + '.json')

    def _draft_context(self, state):
        try:
            receipt_hash = self.events._technical(state)[0]
        except (WorkError, OSError, ValueError, KeyError):
            receipt_hash = None
        record = self.manager.status(self.project_id, self.work.run_id) if self.manager else None
        preview_id = (record.get('preview_id') if record and record.get('purpose') == 'review'
                      and record.get('candidate') == state['expected_fingerprint'] and record.get('status') == 'ready' else None)
        return {'receipt_hash': receipt_hash, 'preview_id': preview_id}

    def draft(self, candidate):
        path = self._draft_path(candidate)
        if not path.exists() and not path.is_symlink():
            return {'candidate': candidate, 'draft': clean_draft({}), 'draft_hash': None,
                    'attribution': 'Unsaved notes; no evidence authority.', 'context': None}
        _directory(self.directory)
        saved = _json(path)
        binding = saved.get('binding') or {}
        if (saved.get('hash') != digest(binding) or binding.get('candidate') != candidate
                or binding.get('target') != str(self.work.target) or binding.get('run_id') != self.work.run_id
                or clean_draft(binding.get('draft')) != binding['draft']):
            raise WorkError('Saved test notes changed or belong to another candidate.')
        return {'candidate': candidate, 'draft': binding['draft'], 'draft_hash': saved['hash'],
                'attribution': 'Saved draft notes; no evidence authority.', 'context': binding.get('context')}

    def save_draft(self, candidate, value):
        state = self._current(candidate, checks=False)
        draft = clean_draft(value)
        previous = self.draft(candidate)
        context = self._draft_context(state)
        if previous['draft_hash'] and (previous['draft']['environment_url'] != draft['environment_url'] or previous.get('context') != context):
            # A changed destination requires a later explicit confirmation of that destination.
            draft['phone_confirmed'] = False
            draft['display_confirmed'] = False
        self._require(state)
        # Draft storage intentionally has no target lock: notes confer no authority.
        # Final capture/receipt/source checks and evidence writes remain separately guarded.
        binding = {'target': str(self.work.target), 'run_id': self.work.run_id,
                   'candidate': candidate, 'definition_digest': state['definition_digest'], 'draft': draft, 'context': context}
        _directory(self.directory, create=True)
        if not self._draft_path(candidate).exists() and len(list(self.directory.glob('draft-*.json'))) >= 128:
            raise WorkError('Saved test-note history reached its bound.')
        atomic_json(self._draft_path(candidate), {'binding': binding, 'hash': digest(binding)})
        return self.draft(candidate)

    def _finish_id(self, candidate, draft_hash, receipt_hash):
        return digest({'candidate': candidate, 'draft_hash': draft_hash, 'receipt_hash': receipt_hash})

    def _journal(self, identifier):
        if not isinstance(identifier, str) or not re.fullmatch('[a-f0-9]{64}', identifier):
            raise WorkError('Invalid guided finish identity.')
        return self.directory / ('finish-' + identifier + '.json')

    def _load_journal(self, path):
        record = _json(path)
        binding = record.get('binding') or {}
        if (record.get('binding_hash') != digest(binding) or binding.get('target') != str(self.work.target)
                or binding.get('run_id') != self.work.run_id):
            raise WorkError('The saved finish operation changed.')
        return record

    def _write(self, record, status, error=None):
        record.update(status=status, error=error, updated_at=now())
        atomic_json(self._journal(record['id']), record)

    def _confirmed_stop(self, record):
        path = self.directory / ('stopped-' + record['id'] + '.json')
        if not path.exists() and not path.is_symlink():
            return False
        saved = _json(path)
        binding = saved.get('binding') or {}
        expected = {'operation_id': record['id'], 'capture_hash': record.get('capture_hash'),
                    'candidate': record['binding']['candidate'], 'preview_id': record['binding']['preview_id'],
                    'status': 'stopped'}
        if binding != expected or saved.get('hash') != digest(binding):
            raise WorkError('The owned cleanup receipt changed; no user report can be saved.')
        return True

    def _save_stop(self, record):
        binding = {'operation_id': record['id'], 'capture_hash': record['capture_hash'],
                   'candidate': record['binding']['candidate'], 'preview_id': record['binding']['preview_id'],
                   'status': 'stopped'}
        atomic_json(self.directory / ('stopped-' + record['id'] + '.json'), {'binding': binding, 'hash': digest(binding)})

    def _can_resume(self, record):
        if self._confirmed_stop(record):
            return True
        if not self.manager:
            return False
        observed = self.manager.status(self.project_id, self.work.run_id)
        return bool(observed and observed.get('preview_id') == record['binding']['preview_id']
                    and (observed.get('status') == 'stopped' or self.manager.active(self.project_id)))

    def _requirements(self, draft):
        if not draft['actor'].strip() or not any(draft[key] for key in BOOL_FIELDS):
            return 'Name the observer and explicitly confirm at least one check you actually completed. Other checks remain pending.'
        details = draft['details']
        if draft['phone_confirmed']:
            if len(draft['phone_observation'].strip()) < 30:
                return 'Describe the actual phone test in at least 30 characters.'
            if not details['phone_opened_url'] or not details['phone_swedish_entry']:
                return 'Confirm that the actual phone opened this exact URL and showed the Swedish name-entry page.'
        if draft['display_confirmed']:
            if len(draft['display_observation'].strip()) < 30:
                return 'Describe the actual display test in at least 30 characters.'
            if (not all(details[key] for key in ('readable_qr', 'readable_link', 'readable_counts'))
                    or not all(details[key].strip() for key in ('display_name', 'viewing_distance', 'palette_reference'))):
                return 'Complete the actual display, viewing distance, palette reference and all three readability checks.'
        return None

    def finish(self, candidate, draft_hash):
        state = self._current(candidate)
        self._require(state)
        saved = self.draft(candidate)
        if not draft_hash or draft_hash != saved['draft_hash']:
            raise WorkError('Save and review these exact notes before finishing.')
        draft = saved['draft']
        missing = self._requirements(draft)
        if missing:
            raise WorkError(missing)
        receipt_hash, _ = self.events._technical(state)
        identifier = self._finish_id(candidate, draft_hash, receipt_hash)
        path = self._journal(identifier)
        _directory(self.directory, create=True)
        if path.exists() or path.is_symlink():
            record = self._load_journal(path)
        else:
            if saved.get('context') != self._draft_context(state):
                raise WorkError('The app session or technical receipt changed. Save the notes for this session, then explicitly confirm the completed checks again.')
            if len(list(self.directory.glob('finish-*.json'))) >= 128:
                raise WorkError('Guided finish history reached its bound.')
            if not self.manager:
                raise WorkError('This dashboard does not own a test preview.')
            observed = self.manager.status(self.project_id, self.work.run_id)
            if not observed or observed.get('candidate') != candidate or observed.get('status') != 'ready':
                raise WorkError('Start this version and enable reviewed phone access before finishing.')
            identity = self.manager.capture_identity(self.project_id, self.work.run_id, candidate, observed['preview_id'])
            if draft['environment_url'] != identity['record'].get('participant_url') or not identity['record'].get('lan'):
                raise WorkError('The saved event URL must match this exact owned phone preview. Review the notes and confirmations again.')
            binding = {'target': str(self.work.target), 'run_id': self.work.run_id, 'candidate': candidate,
                       'definition_digest': state['definition_digest'], 'draft_hash': draft_hash,
                       'receipt_hash': receipt_hash, 'preview_id': observed['preview_id'],
                       'runtime_hash': digest(identity['runtime']), 'helpers': capture_helpers(),
                       'environment_url': draft['environment_url'], 'draft': draft}
            record = {'id': identifier, 'binding': binding, 'binding_hash': digest(binding), 'capture_hash': None,
                      'saved_checks': [], 'status': 'capturing', 'error': None}
            self._write(record, 'capturing')
        binding = record['binding']
        if binding.get('helpers') != capture_helpers() or binding.get('draft_hash') != draft_hash or binding.get('candidate') != candidate:
            raise WorkError('The frozen capture helper or exact draft changed; prepare a new test operation.')
        try:
            if not record.get('capture_hash'):
                identity = self.manager.capture_identity(self.project_id, self.work.run_id, candidate, binding['preview_id'])
                if digest(identity['runtime']) != binding['runtime_hash']:
                    raise WorkError('The owned runtime changed before capture.')
                from delivery.preview_capture import capture_preview
                facts, png = capture_preview(identity['record'], identity['ownership_hash'])
                from delivery.qr_observation import decode_png
                if not isinstance(png, bytes) or len(png) > 1024 * 1024 or decode_png(png) != draft['environment_url']:
                    raise WorkError('The actual QR image does not independently decode to the exact owned event URL.')
                allowed_facts = ('configured_url', 'host_link_text', 'host_link_href', 'decoded_qr_url',
                    'participant_url', 'participant_language', 'participant_name_label', 'participant_native_name_input')
                if not isinstance(facts, dict) or any(key not in facts for key in allowed_facts):
                    raise WorkError('The fixed preview observation is incomplete.')
                facts = {key: facts[key] for key in allowed_facts}
                facts['attribution'] = 'machine_observed_owned_preview; not physical phone or projector proof'
                # Refuse source/preview replacement while observations were collected.
                self._current(candidate)
                again = self.manager.capture_identity(self.project_id, self.work.run_id, candidate, binding['preview_id'])
                if again != identity:
                    raise WorkError('The owned preview changed during capture.')
                capture = {'binding': {key: value for key, value in binding.items() if key != 'draft'},
                           'facts': facts, 'qr_sha256': hashlib.sha256(png).hexdigest(), 'captured_at': now()}
                capture_hash = digest(capture)
                # Retain only public decoded facts and the original image hash.
                # PNG ancillary/pixel data may contain unreviewed private material.
                atomic_json(self.directory / ('capture-' + capture_hash + '.json'), {'capture': capture, 'hash': capture_hash})
                record['capture_hash'] = capture_hash
                self._write(record, 'captured')
            self.capture_context(self.work, record['capture_hash'], candidate, receipt_hash, draft['environment_url'])
            if not self._confirmed_stop(record):
                if not self.manager:
                    raise WorkError('This dashboard has no matching owned worker or confirmed cleanup receipt. Notes and capture are preserved; no process was adopted or report saved.')
                observed = self.manager.status(self.project_id, self.work.run_id)
                if not observed or observed.get('preview_id') != binding['preview_id']:
                    raise WorkError('The captured preview was replaced; stop its owned resources and review a new test.')
                self._write(record, 'stopping')
                if observed.get('status') != 'stopped':
                    result = self.manager.stop(self.project_id, self.work.run_id, candidate)
                    if result.get('status') != 'stopped':
                        raise WorkError('Owned preview cleanup was not confirmed. Notes and capture were preserved; no observation was recorded.')
                self._save_stop(record)
                self._write(record, 'stopped')
            current = self._current(candidate)
            if self.events._technical(current)[0] != receipt_hash:
                raise WorkError('Technical evidence changed after testing; notes are preserved but cannot be recorded for this receipt.')
            # Runtime metadata must remain identical after the owned process is stopped.
            runtime = current_review_runtime(self.work)
            if digest(runtime) != binding['runtime_hash']:
                raise WorkError('The reviewed runtime changed after testing; the draft remains available.')
            self._write(record, 'saving')
            for check_id, prefix in (('event-phone', 'phone'), ('projector-brand', 'display')):
                if not draft[prefix + '_confirmed']:
                    continue
                self.events.record(candidate, receipt_hash, check_id, draft['actor'], draft['environment_url'],
                    draft[prefix + '_observation'], draft[prefix + '_reference'], True,
                    guided_capture_hash=record['capture_hash'], operation_id=identifier)
                if check_id not in record['saved_checks']:
                    record['saved_checks'].append(check_id)
                self._write(record, 'saving')
            self._write(record, 'completed')
        except Exception as error:
            self._write(record, 'failed', str(error) if isinstance(error, WorkError) else 'Testing could not finish. Your notes and any completed capture are preserved; retry explicitly after reviewing the issue.')
            raise
        return self.view()

    @staticmethod
    def capture_context(work, capture_hash, candidate, receipt_hash, environment_url):
        if not isinstance(capture_hash, str) or not re.fullmatch('[a-f0-9]{64}', capture_hash):
            raise WorkError('Invalid durable preview-capture identity.')
        directory = work.directory / 'guided-verification'
        _directory(directory)
        record = _json(directory / ('capture-' + capture_hash + '.json'))
        capture = record.get('capture') or {}
        binding = capture.get('binding') or {}
        facts = capture.get('facts') or {}
        if (record.get('hash') != capture_hash or digest(capture) != capture_hash
                or binding.get('target') != str(work.target) or binding.get('run_id') != work.run_id
                or binding.get('candidate') != candidate or binding.get('receipt_hash') != receipt_hash
                or binding.get('definition_digest') != work.load()['definition_digest']
                or binding.get('runtime_hash') != digest(current_review_runtime(work))
                or binding.get('helpers') != capture_helpers() or binding.get('environment_url') != environment_url
                or any(facts.get(key) != environment_url for key in ('configured_url', 'host_link_text', 'host_link_href', 'decoded_qr_url', 'participant_url'))
                or facts.get('participant_language') != 'sv' or facts.get('participant_name_label') != 'Ditt namn'
                or facts.get('participant_native_name_input') is not True):
            raise WorkError('Durable actual-preview observations no longer match this candidate, URL or receipt.')
        if not isinstance(capture.get('qr_sha256'), str) or not re.fullmatch('[a-f0-9]{64}', capture['qr_sha256']):
            raise WorkError('The durable QR image identity is invalid.')
        return {'capture_hash': capture_hash, 'preview_id': binding['preview_id'], 'candidate': candidate,
                'receipt_hash': receipt_hash, 'facts': facts, 'qr_sha256': capture['qr_sha256'],
                'attribution': 'Machine observations of the owned temporary preview, not physical phone or display proof.'}

    @staticmethod
    def validate_report(work, binding):
        operation = binding.get('operation_id')
        if not isinstance(operation, str) or not re.fullmatch('[a-f0-9]{64}', operation):
            raise WorkError('Invalid guided report operation.')
        owner = GuidedVerification(work)
        journal = owner._load_journal(owner._journal(operation))
        frozen = journal['binding']
        if (journal.get('id') != operation or owner._finish_id(frozen['candidate'], frozen['draft_hash'], frozen['receipt_hash']) != operation
                or journal.get('capture_hash') != binding.get('guided_capture_hash')
                or frozen['candidate'] != binding.get('candidate') or frozen['receipt_hash'] != binding.get('receipt_hash')):
            raise WorkError('The guided report does not match its frozen finish operation.')
        draft = clean_draft(frozen['draft'])
        prefix = {'event-phone': 'phone', 'projector-brand': 'display'}.get(binding.get('check_id'))
        if (not prefix or not draft[prefix + '_confirmed'] or owner._requirements(draft) or binding.get('actor') != draft['actor'].strip()
                or binding.get('environment_url') != draft['environment_url'].strip()
                or binding.get('observation') != draft[prefix + '_observation'].strip()
                or binding.get('evidence_reference') != draft[prefix + '_reference'].strip()):
            raise WorkError('The user report differs from the explicitly confirmed test draft.')
        keys = ('phone_opened_url', 'phone_swedish_entry') if prefix == 'phone' else ('display_name', 'viewing_distance', 'palette_reference', 'readable_qr', 'readable_link', 'readable_counts')
        return {'attribution': 'Explicit user report, not machine-verified physical evidence.',
                **{key: draft['details'][key] for key in keys}}

    def _history(self, candidate):
        if not self.directory.exists():
            return []
        _directory(self.directory)
        paths = list(self.directory.glob('draft-*.json'))
        if len(paths) > 128:
            raise WorkError('Saved test-note history exceeded its bound.')
        history = []
        for path in sorted(paths, key=lambda item: item.stat().st_mtime, reverse=True):
            old = path.stem.removeprefix('draft-')
            if old == candidate:
                continue
            saved = self.draft(old)
            history.append(dict(saved, draft=dict(saved['draft'], phone_confirmed=False, display_confirmed=False),
                                readonly=True, attribution='Historical notes only; never evidence for this version.'))
            if len(history) == 3:
                break
        return history

    def view(self):
        state = self.work.load()
        candidate = state['expected_fingerprint']
        result = {'enabled': False, 'supported': False, 'candidate': candidate, 'stage': 'check',
                  'reason': None, 'ai_effect': 'No AI calls for notes, preview capture or observation recording.',
                  'draft': clean_draft({}), 'draft_hash': None, 'draft_context_current': False,
                  'current_draft_context': None, 'draft_history': [], 'resume_finish': False,
                  'finish': {'status': 'idle', 'error': None}, 'saved_checks': [], 'pending_checks': [],
                  'can_save_draft': False, 'can_finish': False, 'can_send_qa': False, 'stages': [],
                  'technical': {'ready': False, 'receipt_hash': None, 'reason': None},
                  'remaining_calls': max(0, self.work.effective_limits(state)['max_invocations'] - len(state['attempts']))}
        try:
            self._supported()
            result.update(enabled=True, supported=True)
            from delivery.project_checks import ProjectChecks
            result['project_checks'] = ProjectChecks(self.work).view()
            saved_draft = self.draft(candidate)
            result.update(saved_draft)
            context = self._draft_context(state)
            result['current_draft_context'] = context
            result['draft_context_current'] = saved_draft.get('context') == context
            result['draft_history'] = self._history(candidate)
            if not result['draft_context_current']:
                result['draft'] = dict(result['draft'], phone_confirmed=False, display_confirmed=False)
            preview = ReviewPreview(self.work, self.manager, self.project_id).view()
            result['preview'] = preview
            observations = self.events.view()
            result['observations'] = observations
            result['saved_checks'] = [check['id'] for check in observations.get('checks', []) if (check.get('observation') or {}).get('guided_machine_proof')]
            result['event_deferred'] = bool(observations.get('event_deferred'))
            result['pending_checks'] = [check['id'] for check in observations.get('checks', []) if check['id'] not in result['saved_checks'] and not (result['event_deferred'] and check['id'] == 'projector-brand')]
            durable_ready = bool(observations.get('ready') and not result['pending_checks'])
            result['durable_preview_ready'] = durable_ready
            from delivery.qa_corrections import QACorrections
            from delivery.selected_low_repairs import SelectedLowRepairs
            material = QACorrections(self.work).view()
            low = SelectedLowRepairs(self.work).view()
            current_findings = (material.get('findings', []) if material.get('candidate') == candidate else [])
            if low.get('available') and low.get('candidate') == candidate:
                current_findings += [item for item in low.get('findings', []) if item.get('selectable')]
            result['qa_status'] = {'current': bool(current_findings), 'needs_source_repair': bool(current_findings),
                                   'findings': current_findings, 'summary': (state.get('reports', {}).get('qa') or {}).get('summary', '')[:1000] if current_findings else ''}
            mutable = state['status'] == 'blocked' and state.get('phase') == 'qa' and not state.get('inflight') and not state.get('acceptance')
            if mutable:
                self._current(candidate, checks=False)
                result['can_save_draft'] = True
            try:
                if mutable:
                    ReviewPreview(self.work, self.manager, self.project_id).authorize(candidate)
                receipt_hash, _ = self.events._technical(state)
                result['technical'].update(ready=True, receipt_hash=receipt_hash)
            except WorkError as error:
                receipt_hash = None
                result['technical']['reason'] = str(error)
            if receipt_hash and result['draft_hash']:
                path = self._journal(self._finish_id(candidate, result['draft_hash'], receipt_hash))
                if path.exists() or path.is_symlink():
                    record = self._load_journal(path)
                    result['finish'] = {'status': record['status'], 'error': record.get('error')}
                    if record.get('capture_hash') and record['status'] != 'completed':
                        self.capture_context(self.work, record['capture_hash'], candidate, receipt_hash, saved_draft['draft']['environment_url'])
                        result['resume_finish'] = self._can_resume(record)
                        if result['resume_finish']:
                            result['draft'] = saved_draft['draft']
                        else:
                            result['finish']['error'] = 'The prior dashboard has no matching owned worker or confirmed cleanup receipt. Notes and capture remain saved; start a fresh reviewed test session without adopting historical processes.'
            if not mutable:
                result['stage'] = 'qa'
                result['reason'] = ('This candidate is accepted. Saved notes and test observations are read-only; continue with its handoff.' if state['status'] == 'accepted'
                    else 'Independent QA finished. Review the candidate for acceptance; saved testing notes remain read-only.' if state['status'] == 'awaiting_acceptance'
                    else 'Independent QA is working. Saved notes and observations remain available; no duplicate review will start.' if state['status'] == 'running' and state.get('phase') == 'qa'
                    else 'This version is not at a stopped QA testing checkpoint. Saved notes remain read-only.')
            elif current_findings:
                result['stage'] = 'qa'
                result['qa_reason'] = 'QA identified source findings for this exact version. Review the selected repair and any required allowance before testing a repaired version.'
                result['reason'] = result['qa_reason']
            elif not receipt_hash:
                result['stage'], result['reason'] = 'check', result['technical']['reason']
            elif durable_ready:
                result['stage'] = 'qa'
                from delivery.qa_evidence import snapshot, gate
                # Preview the exact receipt that an explicit continuation will validate
                # and attach. The saved state may still reference an older QA cycle.
                readiness_state = dict(state, host_verification_receipt=receipt_hash)
                qa_reason = self.events.gate(state) or gate(readiness_state, snapshot(self.work, readiness_state))
                if not result['remaining_calls']:
                    qa_reason = 'Review the exact additional AI allowance before requesting another QA invocation.'
                elif self.manager and self.manager.active(self.project_id):
                    qa_reason = 'Stop the owned app before requesting independent QA.'
                elif not self.manager:
                    qa_reason = 'Open this project in its managed dashboard before requesting independent QA.'
                result['qa_reason'] = qa_reason
                result['can_send_qa'] = not qa_reason
                result['reason'] = qa_reason or 'Technical proof and reported observations are saved. Review them against the required event checks before requesting independent QA.'
            elif result['saved_checks'] and not result['resume_finish'] and not preview.get('can_stop'):
                result['stage'] = 'try'
                result['reason'] = ('Your phone observation is saved. Start the app again when ready to test the intended event display/projector; the saved phone evidence stays available.'
                    if 'event-phone' in result['saved_checks'] else 'Your display report is saved, and the temporary app has stopped. The phone check is still missing: choose Try the app, start it again and enable phone testing for a current link.')
            elif (result['finish']['status'] != 'idle' and (result['draft_context_current'] or result['resume_finish'])) or preview.get('lan', {}).get('status') == 'enabled':
                result['stage'] = 'record'
                current_finish_error = result['finish']['error'] if result['draft_context_current'] or result['resume_finish'] else None
                result['reason'] = current_finish_error or self._requirements(result['draft']) or 'Finish testing captures this preview, stops its owned app and saves only the physical checks you explicitly confirmed. Other checks remain pending.'
                result['can_finish'] = bool(result['draft_hash'] and (result['draft_context_current'] or result['resume_finish'])
                    and not self._requirements(result['draft']) and (preview.get('lan', {}).get('status') == 'enabled' or result['resume_finish']))
            else:
                result['stage'] = 'try'
                result['reason'] = preview.get('reason') or 'Start this version, then review phone access before testing on the actual phone and display.'
        except (WorkError, OSError, ValueError, KeyError) as error:
            result['reason'] = str(error)
        labels = {'check': 'Check this version', 'try': 'Try the app', 'record': 'Finish testing and save observations', 'qa': 'Send to QA'}
        stage_ids = list(labels)
        current = stage_ids.index(result['stage'])
        result['next_action'] = 'Review QA source findings' if (result.get('qa_status') or {}).get('needs_source_repair') else labels[result['stage']]
        result['stages'] = [{'id': key, 'status': 'current' if index == current else 'complete' if index < current else 'pending',
                             'next_action': labels[key], 'reason': result['reason'] if index == current else '',
                             'ai_effect': 'One approved QA invocation, only when explicitly requested.' if key == 'qa' else 'No AI calls.'}
                            for index, key in enumerate(stage_ids)]
        return result
