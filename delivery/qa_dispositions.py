"""Exact operator deferral of low findings on an unchanged, verified candidate.

This never changes scope, source, checks, criteria or capacity. Independent QA
must run again; the ordinary candidate acceptance gate remains separate.
"""
from __future__ import annotations

import json
from pathlib import Path
import re

from delivery.project_setup import _directory, _read
from delivery.work import WorkError, atomic_json, digest, now


class QADispositions:
    def __init__(self, work):
        self.work = work
        self.directory = work.directory / 'qa-disposition'

    def _scope(self, state):
        first = next((a for a in state['attempts'] if a['role'] == 'engineer'), {})
        original = first.get('source_before')
        if not isinstance(original, str) or not re.fullmatch('[a-f0-9]{64}', original):
            raise WorkError('Original approved source binding is unavailable.')
        historical = dict(state, expected_fingerprint=original)
        self.work._assert_proposal_artifacts(historical)
        approval = state.get('approval') or {}
        path = self.work.directory / 'scope.json'
        if path.is_symlink():
            raise WorkError('Unsafe scope metadata.')
        scope = json.loads(_read(path))
        if (not approval.get('actor') or approval.get('proposal_digest') != digest(state['proposal'])
                or approval.get('definition_digest') != state['definition_digest']
                or approval.get('scope_hash') != self.work.scope_digest(historical)
                or scope.get('scope_hash') != approval['scope_hash']
                or scope.get('proposal') != state['proposal']
                or not any(e.get('event') == 'scope.approved' and e.get('detail', {}).get('scope_hash') == approval['scope_hash'] for e in state['events'])):
            raise WorkError('The unchanged original scope approval is required.')
        return approval['scope_hash']

    def _report(self, number):
        path = self.work.directory / 'reports' / f'{number:02d}-qa.json'
        if path.is_symlink():
            raise WorkError('Unsafe QA metadata.')
        return json.loads(_read(path))

    def _basis(self, state, *, require_capacity=True):
        if (state['status'] != 'blocked' or state['phase'] not in {'qa', 'engineer'}
                or state.get('blocked_kind') != 'prerequisite' or state.get('inflight')
                or state.get('qa_disposition')):
            raise WorkError('Review stopped, unchanged work with unresolved QA findings first.')
        self.work._assert_source(state)
        scope_hash = self._scope(state)
        report = state.get('reports', {}).get('qa') or {}
        from delivery.software_completion import SoftwareCompletion
        criteria = SoftwareCompletion(self.work).criteria(state)
        observed = report.get('acceptance', [])
        findings = report.get('findings', [])
        if (report.get('verdict') != 'changes_requested' or report.get('blockers')
                or sorted(x.get('criterion', '') for x in observed) != sorted(criteria)
                or not all(x.get('verdict') == 'pass' and str(x.get('evidence', '')).strip() for x in observed)
                or not 1 <= len(findings) <= 10
                or any(x.get('severity') != 'low' or not str(x.get('description', '')).strip() for x in findings)):
            raise WorkError('Only low findings with every exact criterion observed passing and no blockers can be reviewed. Failed or missing checks cannot be deferred.')
        attempts = state['attempts']
        qa = next((a for a in reversed(attempts) if a['role'] == 'qa'), {})
        candidate = state['expected_fingerprint']
        if (qa.get('status') != 'completed' or qa.get('source_before') != candidate
                or qa.get('source_after') != candidate or self._report(qa['number']) != report):
            raise WorkError('The original completed QA report must match this unchanged candidate.')
        later = [a for a in attempts if a['number'] > qa['number']]
        if any(a.get('role') != 'engineer' or a.get('status') != 'completed'
               or a.get('source_before') != candidate or a.get('source_after') != candidate for a in later):
            raise WorkError('Work after QA changed or is incomplete; obtain current independent QA first.')
        if later:
            engineer = state.get('reports', {}).get('engineer') or {}
            path = self.work.directory / 'reports' / f"{later[-1]['number']:02d}-engineer.json"
            if (path.is_symlink() or json.loads(_read(path)) != engineer
                    or engineer.get('status') != 'blocked' or engineer.get('changed_files')):
                raise WorkError('Only an unchanged blocked engineer handoff may return to QA.')
        checks = state.get('check_results', [])
        if ([c.get('argv') for c in checks] != state['definition']['checks'] or any(c.get('returncode') != 0
                or c.get('candidate') != candidate or c.get('guest_started') is not True for c in checks)):
            raise WorkError('Every frozen host check must pass on the current candidate.')
        if require_capacity and len(attempts) >= self.work.effective_limits(state)['max_invocations']:
            raise WorkError('Independent QA needs an approved remaining AI step. This review cannot increase capacity.')
        from delivery.host_verification import HostVerification
        host = HostVerification(self.work)
        if host.required:
            host.context(state)
        return {'target': str(self.work.target), 'run_id': self.work.run_id, 'candidate': candidate,
                'definition_digest': state['definition_digest'], 'scope_hash': scope_hash,
                'qa_attempt': qa['number'], 'qa_report': report,
                'attempts_at_review': len(attempts), 'checks_digest': digest(checks),
                'host_receipt': state.get('host_verification_receipt')}

    def review(self, reasons, *, candidate=None):
        with self.work.locked():
            state = self.work.load()
            basis = self._basis(state)
            if candidate is not None and candidate != basis['candidate']:
                raise WorkError('Source candidate changed; prepare a new exact finding review.')
            expected = {digest(f) for f in basis['qa_report']['findings']}
            if (not isinstance(reasons, dict) or set(reasons) != expected
                    or any(not isinstance(v, str) or not v.strip() or len(v) > 2000 or '\0' in v for v in reasons.values())):
                raise WorkError('Supply a separate 1–2000 character technical reason for every exact low finding hash.')
            binding = dict(basis, reasons=reasons)
            _directory(self.directory, create=True)
            atomic_json(self.directory / 'review.json', {'binding': binding, 'hash': digest(binding)})
            return dict(binding, review_hash=digest(binding))

    def _saved(self):
        _directory(self.directory)
        path = self.directory / 'review.json'
        if path.is_symlink():
            raise WorkError('Unsafe disposition metadata.')
        value = json.loads(_read(path))
        if value.get('hash') != digest(value.get('binding')):
            raise WorkError('Finding review changed; review it again.')
        return value

    def approve(self, review_hash, candidate, actor):
        if (not isinstance(actor, str) or not actor.strip() or len(actor.encode()) > 200
                or any(ord(c) < 32 or ord(c) == 127 for c in actor)):
            raise WorkError('Name the operator deferring these exact low findings.')
        with self.work.locked():
            state = self.work.load()
            value = self._saved()
            binding = value['binding']
            current = self._basis(state)
            if (review_hash != value['hash'] or candidate != binding['candidate']
                    or any(binding.get(k) != v for k, v in current.items())):
                raise WorkError('Source, QA, evidence or scope changed; review the findings again.')
            state['qa_disposition'] = {'review_hash': review_hash, 'candidate': candidate,
                                       'actor': actor.strip(), 'at': now()}
            state.update(status='ready', phase='qa', reason=None, blocked_kind=None)
            self.work.save(state, 'qa.findings_deferred', state['qa_disposition'])
            return self.context(state)

    def context(self, state):
        record = state.get('qa_disposition')
        if not record:
            return None
        value = self._saved()
        b = value['binding']
        self.work._assert_source(state)
        if (b.get('target') != str(self.work.target) or b.get('run_id') != self.work.run_id
                or record.get('review_hash') != value['hash'] or record.get('candidate') != b['candidate']
                or b['candidate'] != state['expected_fingerprint'] or b['scope_hash'] != self._scope(state)
                or b['definition_digest'] != state['definition_digest']
                or self._report(b['qa_attempt']) != b['qa_report']
                or digest(state.get('check_results')) != b['checks_digest']
                or state.get('host_verification_receipt') != b['host_receipt']
                or not any(e.get('event') == 'qa.findings_deferred' and e.get('detail') == record for e in state['events'])):
            raise WorkError('The exact reviewed low-finding decision no longer matches this candidate and evidence.')
        return {'review_hash': value['hash'], 'candidate': b['candidate'], 'actor': record['actor'],
                'findings': [{'finding': f, 'reason': b['reasons'][digest(f)]} for f in b['qa_report']['findings']],
                'boundary': 'Only these exact low findings are deferred for this unchanged candidate. No criterion, security claim, observation, source permission or capacity is waived. Independent QA and candidate acceptance remain required.'}

    def allows(self, state, findings):
        context = self.context(state)
        if not context:
            return not findings
        return (all(f.get('severity') == 'low' for f in findings)
                and {digest(f) for f in findings} == {digest(item['finding']) for item in context['findings']}
                and len(findings) == len(context['findings']))


    def _capacity_basis(self, state):
        basis = self._basis(state, require_capacity=False)
        limits = self.work.effective_limits(state)
        used = len(state['attempts'])
        if used < limits['max_invocations']:
            raise WorkError('A remaining independent QA step is already approved.')
        if used >= 20 or limits['max_invocations'] >= 20:
            raise WorkError('The absolute AI-step ceiling is reached. Close this run honestly or prepare a separately reviewed follow-up.')
        return basis, limits

    def capacity_pending(self, state):
        basis, _ = self._capacity_basis(state)
        records = state.get('extensions', [])
        if not records or records[-1]['approval'] is not None:
            raise WorkError('No pending finding-review capacity proposal exists.')
        expected = {'action': 'qa_disposition', 'phase': 'qa',
                    'qa_hash': digest(basis['qa_report']), 'candidate': basis['candidate']}
        if records[-1]['proposal'].get('next_action') != expected:
            raise WorkError('Finding review or candidate changed; prepare a new exact capacity review.')
        return expected

    def prepare_capacity(self, qa_hash, candidate):
        with self.work.locked():
            state = self.work.load()
            basis, current = self._capacity_basis(state)
            if candidate != basis['candidate'] or qa_hash != digest(basis['qa_report']):
                raise WorkError('QA findings or candidate changed. Review the current result first.')
            records = state.get('extensions', [])
            if records and records[-1]['approval'] is None:
                raise WorkError('Review the existing pending allowance; it will not be overwritten.')
            used = len(state['attempts'])
            proposed = {'max_invocations': used + 1, 'fix_limit': current['fix_limit']}
            self.work._validate_extension_limits(current, proposed)
            pending = {'action': 'qa_disposition', 'phase': 'qa', 'qa_hash': qa_hash, 'candidate': candidate}
            reason = (f'Reserve exactly one independent QA step after a separate review of the unchanged low findings. '
                      f'{used} AI steps used; review {used + 1} cumulative steps (one remaining). '
                      'Repair rounds stay unchanged. This approves capacity only: no finding is deferred, no QA runs, '
                      'and no candidate is accepted by this allowance approval.')
            proposal = {'number': len(records) + 1, 'target': str(self.work.target), 'run_id': self.work.run_id,
                        'definition_digest': state['definition_digest'], 'proposal_digest': digest(state['proposal']),
                        'scope_approval': state['approval'], 'candidate': candidate,
                        'used': {'max_invocations': used, 'fix_limit': state['fix_rounds']},
                        'current_limits': current, 'proposed_limits': proposed, 'reason': reason,
                        'blocked_reason': state['reason'], 'next_action': pending,
                        'checkpoint': self.work._extension_checkpoint(state), 'events_digest': digest(state['events'])}
            stem = self.work.directory / 'extensions' / f"{proposal['number']:02d}"
            _directory(stem.parent, create=True)
            if any(path.exists() or path.is_symlink() for path in (stem.with_suffix('.json'), stem.with_suffix('.md'))):
                raise WorkError('Allowance review history already exists; it cannot be overwritten.')
            atomic_json(stem.with_suffix('.json'), {'extension_hash': digest(proposal), 'proposal': proposal})
            with stem.with_suffix('.md').open('x') as stream:
                stream.write(self.work._extension_markdown(proposal))
            state.setdefault('extensions', []).append({'proposal': proposal, 'approval': None})
            self.work.save(state, 'extension.proposed', {'number': proposal['number'], 'extension_hash': digest(proposal)})
        return self.view()

    def view(self):
        result = {'available': False, 'status': 'unavailable', 'reason': None,
                  'candidate': None, 'qa_hash': None, 'findings': [], 'review': None,
                  'can_prepare': False, 'can_approve': False, 'capacity': None,
                  'can_prepare_capacity': False, 'can_approve_capacity': False, 'extension_hash': None}
        try:
            state = self.work.load()
            existing = self.context(state)
            if existing:
                limits = self.work.effective_limits(state)
                original_qa = self._saved()['binding']['qa_attempt']
                latest_qa = max((a['number'] for a in state.get('attempts', [])
                                 if a.get('role') == 'qa' and a.get('status') == 'completed'), default=0)
                waiting = state['phase'] == 'qa' and latest_qa <= original_qa
                result.update(available=True, status='awaiting_qa' if waiting else 'recorded', candidate=state['expected_fingerprint'],
                              reason='The exact low findings were recorded as known limitations. Independent QA must still run; this is not acceptance.',
                              findings=existing['findings'], capacity={'used': len(state['attempts']), 'total': limits['max_invocations'],
                              'remaining': max(0, limits['max_invocations'] - len(state['attempts']))})
                return result
            basis = self._basis(state, require_capacity=False)
            limits = self.work.effective_limits(state)
            used = len(state['attempts']); remaining = max(0, limits['max_invocations'] - used)
            result.update(available=True, status='review' if remaining else 'capacity', candidate=basis['candidate'],
                          qa_hash=digest(basis['qa_report']),
                          findings=[{'hash': digest(f), 'finding': f} for f in basis['qa_report']['findings']],
                          can_prepare=remaining > 0,
                          capacity={'used': used, 'total': limits['max_invocations'], 'remaining': remaining,
                                    'minimum_for_review': 1, 'proposed_total': min(20, used + 1),
                                    'fix_rounds_used': state['fix_rounds'], 'fix_rounds_total': limits['fix_limit']},
                          reason='All required criteria have passing evidence. Review each remaining low finding explicitly; the issue remains present and fresh independent QA is still required.')
            if not remaining:
                self._capacity_basis(state)
                result['can_prepare_capacity'] = True
                records = state.get('extensions', [])
                if records and records[-1]['approval'] is None:
                    self.capacity_pending(state)
                    self.work._assert_extension_artifacts(records[-1])
                    self.work._eligible_extension(state)
                    proposal = records[-1]['proposal']
                    fresh = (proposal['checkpoint'] == self.work._extension_checkpoint(state)
                             and proposal['events_digest'] == digest(state['events'][:-1])
                             and state['events'][-1].get('event') == 'extension.proposed')
                    result.update(can_prepare_capacity=False, can_approve_capacity=fresh,
                                  extension_hash=self.work.extension_digest(state))
            elif (self.directory / 'review.json').exists() or (self.directory / 'review.json').is_symlink():
                saved = self._saved()
                if all(saved['binding'].get(k) == v for k, v in basis.items()):
                    result.update(status='review_ready', can_approve=True,
                                  review={'review_hash': saved['hash'], 'candidate': basis['candidate'],
                                          'reasons': saved['binding']['reasons'], 'findings': result['findings']})
        except (WorkError, OSError, ValueError, TypeError, KeyError) as error:
            result['reason'] = str(error)
        return result
