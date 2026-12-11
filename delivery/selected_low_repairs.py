"""Explicit selection of canonical low QA findings; never a severity promotion."""
from __future__ import annotations

import json
import hashlib
import re
from pathlib import Path

from delivery.project_setup import _directory, _read
from delivery.qa_corrections import QACorrections
from delivery.work import WorkError, atomic_json, digest


class SelectedLowRepairs:
    def __init__(self, work):
        self.work = work
        self.directory = work.directory / 'selected-low-repair'

    def _constraints(self, value):
        if value is None:
            return {}
        if not isinstance(value, dict) or set(value) - {'requirements', 'allowed_paths', 'prepared_patch'} or len(json.dumps(value).encode()) > 65536:
            raise WorkError('Selected repair constraints must be bounded explicit review data.')
        requirements = value.get('requirements', [])
        if (not isinstance(requirements, list) or len(requirements) > 20
                or any(not isinstance(item, str) or not item.strip() or len(item.encode()) > 2000 for item in requirements)):
            raise WorkError('Use bounded concrete requirements for the selected repair.')
        paths = value.get('allowed_paths', [])
        if not isinstance(paths, list) or len(paths) > 30 or any(not isinstance(path, str) for path in paths) or len(set(paths)) != len(paths):
            raise WorkError('Review distinct bounded source file paths.')
        for name in paths:
            if not isinstance(name, str):
                raise WorkError('Invalid selected repair path.')
            path = Path(name)
            if (not name or path.is_absolute() or str(path) != name or any(part in {'..', '.git', '.local', 'data', 'node_modules'} for part in path.parts)
                    or path.suffix.lower() in {'.db', '.sqlite', '.sqlite3'}
                    or any((self.work.target / part).is_symlink() for part in [path, *path.parents])):
                raise WorkError('Selected repair paths cannot include private data, metadata, traversal or symlinks.')
        patch = value.get('prepared_patch')
        if patch is not None:
            if (not isinstance(patch, dict) or set(patch) != {'sha256', 'diff'}
                    or not isinstance(patch.get('diff'), str) or len(patch['diff'].encode()) > 32768
                    or patch.get('sha256') != hashlib.sha256(patch['diff'].encode()).hexdigest()):
                raise WorkError('Prepared patch guidance must match its exact reviewed SHA-256.')
        return value

    def _binding(self, state, indices, prepared_limits, constraints=None):
        canonical = QACorrections(self.work)._review(state, require_capacity=False, selected_low=True)
        report = state['reports']['qa']
        if (not isinstance(indices, list) or not indices or len(indices) > 20
                or any(type(index) is not int or index < 0 or index >= len(report['findings']) for index in indices)
                or len(set(indices)) != len(indices) or sorted(indices) != indices):
            raise WorkError('Select distinct canonical QA finding indexes in ascending order.')
        findings = [report['findings'][index] for index in indices]
        if any(finding.get('severity') != 'low' or finding not in canonical['findings'] for finding in findings):
            raise WorkError('Select only recorded low findings with safe existing project source paths.')
        if (set(prepared_limits) != {'max_invocations', 'fix_limit'}
                or any(type(value) is not int for value in prepared_limits.values())
                or not 1 <= prepared_limits['max_invocations'] <= 20 or not 0 <= prepared_limits['fix_limit'] <= 5):
            raise WorkError('Invalid selected-repair allowance binding.')
        minimum = {'max_invocations': max(prepared_limits['max_invocations'], len(state['attempts']) + 2),
                   'fix_limit': max(prepared_limits['fix_limit'], state['fix_rounds'] + 1)}
        if minimum['max_invocations'] > 20 or minimum['fix_limit'] > 5:
            raise WorkError('This repair cannot fit the absolute limits; review a separate follow-up.')
        constraints = self._constraints(constraints)
        if constraints.get('allowed_paths') and any(re.sub(r':\d+(?::\d+)?$', '', finding['path']) not in constraints['allowed_paths'] for finding in findings):
            raise WorkError('The explicit path boundary must include every selected source finding.')
        from delivery.browser_verification import source_files
        manifest = source_files(self.work.target) if constraints.get('allowed_paths') else []
        return {'source_manifest': manifest, 'constraints': constraints, 'schema_version': 1, 'target': str(self.work.target), 'run_id': self.work.run_id,
                'candidate': canonical['candidate'], 'qa_hash': canonical['qa_hash'],
                'scope_hash': state['approval']['scope_hash'], 'definition_digest': state['definition_digest'],
                'selected_indices': indices, 'findings': findings, 'used_calls': len(state['attempts']),
                'used_fixes': state['fix_rounds'], 'prepared_limits': prepared_limits, 'minimum_limits': minimum,
                'boundary': 'Repair only these selected source findings and focused regression tests within the original approved scope. '
                            'Unselected findings, missing physical evidence and acceptance remain unresolved. No criteria or severity changes.'}

    def _current(self, state):
        _directory(self.directory)
        saved = json.loads(_read(self.directory / 'review.json', 4 * 1024 * 1024))
        binding = saved.get('binding') or {}
        expected = self._binding(state, binding.get('selected_indices'), binding.get('prepared_limits', {}), binding.get('constraints'))
        if binding != expected or saved.get('repair_hash') != digest(binding):
            raise WorkError('Selected low findings, candidate, scope or allowance checkpoint changed; review again.')
        return saved

    @staticmethod
    def _pending(review):
        binding = review['binding']
        return {'action': 'qa_recovery', 'phase': 'qa', 'qa_hash': binding['qa_hash'],
                'candidate': binding['candidate'], 'correction_mode': 'selected_low',
                'repair_hash': review['repair_hash']}

    def prepare(self, candidate, indices, constraints=None):
        with self.work.locked():
            state = self.work.load()
            if candidate != state['expected_fingerprint']:
                raise WorkError('Review the exact current candidate before selecting findings.')
            if constraints is None and (self.directory / 'review.json').exists():
                try:
                    current_review = self._current(state)
                except (WorkError, OSError, ValueError, KeyError, TypeError):
                    current_review = None
                if current_review is not None:
                    if indices == current_review['binding']['selected_indices']:
                        return current_review
                    if current_review['binding'].get('constraints'):
                        raise WorkError('An operator-prepared constrained repair already exists. Review it instead of replacing its instructions.')
            records = state.get('extensions', [])
            if records and records[-1]['proposal'].get('next_action', {}).get('correction_mode') == 'selected_low':
                reserved = records[-1]['proposal'].get('selected_low_review') or {}
                binding = reserved.get('binding') or {}
                if (binding.get('candidate') == candidate and binding.get('used_calls') == len(state['attempts'])
                        and binding.get('used_fixes') == state['fix_rounds']):
                    if indices != binding.get('selected_indices') or self._constraints(constraints) != binding.get('constraints', {}):
                        raise WorkError('The current exact capacity reservation belongs to a different selected repair.')
                    current = self._current(state)
                    if current != reserved:
                        raise WorkError('The selected repair reservation changed.')
                    return current
            if records and records[-1]['approval'] is None:
                raise WorkError('Resolve the existing exact capacity review before selecting a different repair.')
            binding = self._binding(state, indices, self.work.effective_limits(state), constraints)
            review = {'repair_hash': digest(binding), 'binding': binding}
            _directory(self.directory, create=True)
            atomic_json(self.directory / 'review.json', review)
            return review

    def capacity_pending(self, state):
        review = self._current(state)
        records = state.get('extensions', [])
        if (not records or records[-1]['approval'] is not None
                or records[-1]['proposal'].get('next_action') != self._pending(review)
                or records[-1]['proposal'].get('selected_low_review') != review):
            raise WorkError('The selected-low capacity proposal no longer matches the exact reviewed findings.')
        return self._pending(review)

    def prepare_capacity(self, repair_hash, candidate):
        with self.work.locked():
            state = self.work.load()
            review = self._current(state)
            binding = review['binding']
            if repair_hash != review['repair_hash'] or candidate != binding['candidate']:
                raise WorkError('Review the exact selected-low repair hash and candidate.')
            records = state.get('extensions', [])
            if records and records[-1]['approval'] is None:
                raise WorkError('An exact capacity review is already pending.')
            current, proposed = self.work.effective_limits(state), binding['minimum_limits']
            if all(current[key] >= proposed[key] for key in current):
                raise WorkError('The current allowance already covers this selected repair; no increase is needed.')
            self.work._validate_extension_limits(current, proposed)
            proposal = {'number': len(records) + 1, 'target': str(self.work.target), 'run_id': self.work.run_id,
                        'definition_digest': state['definition_digest'], 'proposal_digest': digest(state['proposal']),
                        'scope_approval': state['approval'], 'candidate': candidate,
                        'used': {'max_invocations': len(state['attempts']), 'fix_limit': state['fix_rounds']},
                        'current_limits': current, 'proposed_limits': proposed,
                        'reason': 'Reserve one engineer and one independent QA step for the exact selected low source findings. '
                                  'Approve capacity only; no source, model invocation, verification or acceptance changes.',
                        'blocked_reason': state['reason'], 'next_action': self._pending(review),
                        'selected_low_review': review,
                        'checkpoint': self.work._extension_checkpoint(state), 'events_digest': digest(state['events'])}
            directory = self.work.directory / 'extensions'
            _directory(directory, create=True)
            stem = directory / f'{proposal["number"]:02d}'
            if any(path.exists() or path.is_symlink() for path in (stem.with_suffix('.json'), stem.with_suffix('.md'))):
                raise WorkError('Existing capacity review history will not be overwritten.')
            atomic_json(stem.with_suffix('.json'), {'extension_hash': digest(proposal), 'proposal': proposal})
            with stem.with_suffix('.md').open('x') as stream:
                stream.write(self.work._extension_markdown(proposal))
            state.setdefault('extensions', []).append({'proposal': proposal, 'approval': None})
            self.work.save(state, 'extension.proposed', {'number': proposal['number'], 'extension_hash': digest(proposal)})
            return {'extension_hash': digest(proposal), 'proposal': proposal}

    def request(self, repair_hash, candidate, actor):
        if (not isinstance(actor, str) or not actor.strip() or len(actor.encode()) > 200
                or any(ord(char) < 32 or ord(char) == 127 for char in actor)):
            raise WorkError('Name the operator authorizing this exact selected repair.')
        with self.work.locked():
            state = self.work.load()
            review = self._current(state)
            binding = review['binding']
            if repair_hash != review['repair_hash'] or candidate != binding['candidate']:
                raise WorkError('The selected-low repair hash or source candidate changed.')
            reason = QACorrections(self.work)._capacity_reason(state)
            if reason:
                raise WorkError(reason)
            if binding['minimum_limits'] != binding['prepared_limits']:
                records = state.get('extensions', [])
                if (not records or records[-1]['approval'] is None
                        or records[-1]['proposal'].get('next_action') != self._pending(review)
                        or records[-1]['proposal'].get('selected_low_review') != review):
                    raise WorkError('Approve the exact selected-repair capacity proposal before requesting engineering.')
                self.work._assert_extension_artifacts(records[-1])
            self.work._assert_pr_feedback()
            state['selected_low_repair_active'] = review
            state['selected_low_pause_after_engineer'] = True
            self.work.save(state, 'qa.selected_low_repair_requested', {
                'repair_hash': repair_hash, 'candidate': candidate, 'actor': actor.strip(),
                'selected_indices': binding['selected_indices'], 'notice': binding['boundary']})
            state.update(reason=None, blocked_kind=None)
            if not self.work._retry(state, 'Repair only the explicitly selected low source findings; all original proof gates remain.'):
                return state
            return self.work._advance(state)

    def view(self):
        result = {'available': False, 'reason': None, 'candidate': None, 'findings': [], 'review': None,
                  'can_prepare': False, 'can_prepare_capacity': False, 'can_approve_capacity': False,
                  'can_request': False, 'extension_hash': None, 'status': 'unavailable'}
        try:
            state = self.work.load()
            if not QACorrections._selected_low_applicable(state):
                return result
            canonical = QACorrections(self.work)._review(state, require_capacity=False, selected_low=True)
            result.update(available=True, candidate=canonical['candidate'], status='choose_findings', can_prepare=True)
            result['findings'] = [dict(finding, index=index,
                                      selectable=finding.get('severity') == 'low' and finding in canonical['findings'])
                                  for index, finding in enumerate(state['reports']['qa']['findings'])]
            records = state.get('extensions', [])
            pending = bool(records and records[-1]['approval'] is None)
            result['can_prepare'] = not pending
            if not (self.directory / 'review.json').exists():
                return result
            review = self._current(state)
            binding = review['binding']
            constraints = binding.get('constraints', {})
            result['review'] = {key: binding[key] for key in ('candidate', 'qa_hash', 'selected_indices', 'findings',
                               'minimum_limits', 'used_calls', 'used_fixes', 'boundary')}
            result['review'].update(repair_hash=review['repair_hash'],
                constraints={'requirements': constraints.get('requirements', []),
                             'allowed_paths': constraints.get('allowed_paths', []),
                             'prepared_patch_sha256': (constraints.get('prepared_patch') or {}).get('sha256')})
            current = self.work.effective_limits(state)
            result['review']['current_limits'] = current
            needs_capacity = any(current[key] < binding['minimum_limits'][key] for key in current)
            result.update(status='capacity_needed' if needs_capacity else 'repair_ready',
                          can_prepare_capacity=needs_capacity and not pending)
            if pending:
                self.capacity_pending(state)
                self.work._assert_extension_artifacts(records[-1])
                proposal = records[-1]['proposal']
                fresh = (proposal['checkpoint'] == self.work._extension_checkpoint(state)
                         and bool(state['events']) and state['events'][-1].get('event') == 'extension.proposed')
                result.update(status='capacity_review', can_approve_capacity=fresh,
                              extension_hash=self.work.extension_digest(state))
                if not fresh:
                    result['reason'] = 'The exact capacity checkpoint changed; review its saved proposal.'
                return result
            reason = QACorrections(self.work)._capacity_reason(state)
            if not reason and binding['minimum_limits'] != binding['prepared_limits']:
                if (not records or records[-1]['approval'] is None
                        or records[-1]['proposal'].get('next_action') != self._pending(review)
                        or records[-1]['proposal'].get('selected_low_review') != review):
                    reason = 'Approve the exact selected-repair capacity proposal first.'
                else:
                    self.work._assert_extension_artifacts(records[-1])
            result.update(can_request=reason is None, reason=reason)
        except (WorkError, OSError, ValueError, TypeError, KeyError) as error:
            result.update(can_prepare=False, can_prepare_capacity=False, can_approve_capacity=False,
                          can_request=False, reason=str(error))
        return result

    def verify_result(self, state):
        review = self.context(state)
        binding = review['binding']
        allowed = binding.get('constraints', {}).get('allowed_paths')
        if not allowed:
            return
        from delivery.browser_verification import source_files
        before = {item['path']: item['sha256'] for item in binding['source_manifest']}
        after = {item['path']: item['sha256'] for item in source_files(self.work.target)}
        changed = {path for path in before.keys() | after.keys() if before.get(path) != after.get(path)}
        outside = sorted(changed - set(allowed))
        if outside:
            raise WorkError('Selected repair changed source outside its reviewed file boundary: ' + ', '.join(outside[:10]))

    def context(self, state):
        review = state.get('selected_low_repair_active') or {}
        binding = review.get('binding') or {}
        if (not binding or review.get('repair_hash') != digest(binding)
                or binding.get('target') != str(self.work.target) or binding.get('run_id') != self.work.run_id
                or binding.get('definition_digest') != state['definition_digest']
                or binding.get('scope_hash') != state['approval']['scope_hash']):
            raise WorkError('Selected repair context is invalid.')
        return review

    def completed_context(self, state):
        """Validate completed reviewed work; its constraints are facts, never proof."""
        review = state.get('selected_low_repair_completed')
        if not review:
            return None
        binding = review.get('binding') or {}
        checked = dict(state, selected_low_repair_active=review)
        self.context(checked)
        self.work._assert_source(state)
        _directory(self.directory)
        saved = json.loads(_read(self.directory / 'review.json', 4 * 1024 * 1024))
        if saved != review:
            raise WorkError('Completed repair differs from its frozen review.')
        requests = [(index, event) for index, event in enumerate(state.get('events', []))
                    if event.get('event') == 'qa.selected_low_repair_requested'
                    and event.get('detail', {}).get('repair_hash') == review['repair_hash']]
        if len(requests) != 1:
            raise WorkError('Completed repair needs one explicit operator request.')
        index, event = requests[0]
        detail = event['detail']
        if (detail.get('candidate') != binding.get('candidate')
                or detail.get('selected_indices') != binding.get('selected_indices')
                or detail.get('notice') != binding.get('boundary')
                or not isinstance(detail.get('actor'), str) or not detail['actor'].strip()):
            raise WorkError('Completed repair request authority changed.')
        number = binding.get('used_calls', -1) + 1
        attempt = next((a for a in state['attempts'] if a.get('number') == number), {})
        if (attempt.get('role') != 'engineer' or attempt.get('status') != 'completed'
                or attempt.get('returncode') != 0 or attempt.get('source_before') != binding.get('candidate')
                or attempt.get('source_after') != state['expected_fingerprint']
                or not any(e.get('event') == 'execution.finished' and e.get('detail', {}).get('attempt') == number
                           and e.get('detail', {}).get('role') == 'engineer' for e in state['events'][index + 1:])):
            raise WorkError('Completed repair does not bind the actual reviewed engineer source transition.')
        report = json.loads(_read(self.work.directory / 'reports' / f'{number:02d}-engineer.json', 4 * 1024 * 1024))
        if report != state.get('reports', {}).get('engineer') or report.get('status') not in {'implemented', 'ready'} or report.get('blockers'):
            raise WorkError('Completed repair needs its actual successful frozen engineer report.')
        from delivery.project_checks import assert_passing_checks
        assert_passing_checks(self.work, state, state['expected_fingerprint'])
        self.work.effective_limits(state)  # Validates saved capacity approval and immutable artifacts.
        if binding.get('minimum_limits') != binding.get('prepared_limits'):
            if not any(record.get('approval') and record.get('proposal', {}).get('selected_low_review') == review
                       and record['proposal'].get('next_action') == self._pending(review)
                       for record in state.get('extensions', [])):
                raise WorkError('Completed repair lacks its exact approved capacity review.')
        self.verify_result(checked)
        return dict(review, actor=detail['actor'], engineer_attempt=number,
                    tested_candidate=state['expected_fingerprint'],
                    attribution='Operator-approved repair requirements and reference facts. These are request facts, not test evidence, machine observations, physical reports or acceptance.')
