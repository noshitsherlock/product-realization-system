"""Read-only QA recovery guidance and separately reviewed preemptive capacity."""
from __future__ import annotations

from delivery.project_setup import _directory
from delivery.qa_corrections import QACorrections
from delivery.work import WorkError, atomic_json, digest, now


class QARecovery:
    def __init__(self, work):
        self.work = work

    def _capacity_basis(self, state):
        review = QACorrections(self.work)._review(state, require_capacity=False)
        limits = self.work.effective_limits(state)
        used = len(state['attempts'])
        if limits['max_invocations'] - used >= 2:
            raise WorkError('The current allowance already covers an engineer and independent QA; no early capacity review is needed.')
        if state['fix_rounds'] >= limits['fix_limit']:
            raise WorkError('Fix rounds are exhausted. Review the fix limit separately; this action cannot change it.')
        if limits['max_invocations'] >= 20 or used + 2 > 20:
            raise WorkError('The absolute AI-step ceiling is reached; this action cannot increase it.')
        return review, limits

    def capacity_pending(self, state):
        records = state.get('extensions', [])
        if records and records[-1]['proposal'].get('next_action', {}).get('correction_mode') == 'selected_low':
            from delivery.selected_low_repairs import SelectedLowRepairs
            return SelectedLowRepairs(self.work).capacity_pending(state)
        review, _ = self._capacity_basis(state)
        records = state.get('extensions', [])
        if not records or records[-1]['approval'] is not None:
            raise WorkError('No pending QA recovery capacity proposal exists.')
        pending = records[-1]['proposal'].get('next_action') or {}
        expected = {'action': 'qa_recovery', 'phase': 'qa', 'qa_hash': review['qa_hash'], 'candidate': review['candidate']}
        if pending != expected:
            raise WorkError('QA recovery findings or candidate changed; prepare a new exact review.')
        return pending

    def prepare_capacity(self, qa_hash, candidate):
        with self.work.locked():
            state = self.work.load()
            review, current = self._capacity_basis(state)
            if qa_hash != review['qa_hash'] or candidate != review['candidate']:
                raise WorkError('QA recovery changed. Review the current exact candidate and findings.')
            records = state.get('extensions', [])
            if records and records[-1]['approval'] is None:
                raise WorkError('Review the existing pending capacity proposal; it will not be replaced.')
            used = len(state['attempts'])
            proposed = {'max_invocations': min(20, max(current['max_invocations'] + 2, used + 6)),
                        'fix_limit': current['fix_limit']}
            self.work._validate_extension_limits(current, proposed)
            pending = {'action': 'qa_recovery', 'phase': 'qa', 'qa_hash': qa_hash, 'candidate': candidate}
            reason = ('Keep room for the known source correction and independent QA without spending a call to manufacture exhaustion. '
                      f'{used} AI steps are already used; review {proposed["max_invocations"]} cumulative steps '
                      f'({proposed["max_invocations"] - used} remaining), with {current["fix_limit"]} fix rounds unchanged. '
                      'This approves capacity only. Starting source repair, collecting missing evidence and candidate acceptance remain separate.')
            proposal = {'number': len(records) + 1, 'target': str(self.work.target), 'run_id': self.work.run_id,
                        'definition_digest': state['definition_digest'], 'proposal_digest': digest(state['proposal']),
                        'scope_approval': state['approval'], 'candidate': candidate,
                        'used': {'max_invocations': used, 'fix_limit': state['fix_rounds']},
                        'current_limits': current, 'proposed_limits': proposed, 'reason': reason,
                        'blocked_reason': state['reason'], 'next_action': pending,
                        'checkpoint': self.work._extension_checkpoint(state), 'events_digest': digest(state['events'])}
            directory = self.work.directory / 'extensions'
            _directory(directory, create=True)
            stem = directory / f'{proposal["number"]:02d}'
            if any(path.exists() or path.is_symlink() for path in (stem.with_suffix('.json'), stem.with_suffix('.md'))):
                raise WorkError('Capacity review artifacts already exist; history will not be overwritten.')
            atomic_json(stem.with_suffix('.json'), {'extension_hash': digest(proposal), 'proposal': proposal})
            with stem.with_suffix('.md').open('x') as stream:
                stream.write(self.work._extension_markdown(proposal))
            state.setdefault('extensions', []).append({'proposal': proposal, 'approval': None})
            self.work.save(state, 'extension.proposed', {'number': proposal['number'], 'extension_hash': digest(proposal)})
            return self.view()

    def view(self):
        result = {'available': False, 'status': 'unavailable', 'stage': 'unavailable', 'reason': None,
                  'candidate': None, 'qa_hash': None, 'findings': [], 'failed_criteria': [],
                  'machine_checks': [], 'manual_checks': [], 'capacity': None,
                  'can_prepare_capacity': False, 'can_approve_capacity': False, 'extension_hash': None,
                  'can_repair': False}
        try:
            state = self.work.load()
            report = state.get('reports', {}).get('qa') or {}
            if state['status'] != 'blocked' or state['phase'] != 'qa' or not report or state.get('inflight'):
                return result
            self.work._assert_source(state)
            limits = self.work.effective_limits(state)
            used = len(state['attempts'])
            result.update(available=True, status='needs_evidence', stage='verification', candidate=state['expected_fingerprint'],
                          findings=report.get('findings', []), findings_current=False, capacity={'used': used, 'total': limits['max_invocations'],
                              'remaining': max(0, limits['max_invocations'] - used), 'minimum_for_repair': 2,
                              'fix_rounds_used': state['fix_rounds'], 'fix_rounds_total': limits['fix_limit'],
                              'proposed_total': min(20, max(limits['max_invocations'] + 2, used + 6)),
                              'proposed_fix_limit': limits['fix_limit']})
            qa = next((a for a in reversed(state.get('attempts', [])) if a.get('role') == 'qa'), {})
            result['findings_current'] = (qa.get('status') == 'completed' and qa.get('source_before') == state['expected_fingerprint']
                                          and qa.get('source_after') == state['expected_fingerprint'])
            if not result['findings_current']:
                result['previous_findings'] = result['findings']
                result['findings'] = []
                result['reason'] = 'The source changed after the previous QA review. Run candidate-matched verification before reviewing QA again.'
            for item in report.get('acceptance', []):
                if item.get('verdict') == 'blocked':
                    result['machine_checks'].append({'criterion': item['criterion'], 'evidence': item.get('evidence', ''), 'status': 'missing'})
            # Manual readiness is supplied by the separately bound event-observation
            # component; the recovery summary never infers a phone/projector pass.
            if QACorrections.applicable(state):
                review = QACorrections(self.work)._review(state, require_capacity=False)
                result.update(qa_hash=review['qa_hash'], findings=review['findings'], failed_criteria=review['failed_criteria'])
                reason = QACorrections(self.work)._capacity_reason(state)
                result.update(can_repair=reason is None, reason=reason,
                              status='repair_ready' if reason is None else 'capacity_needed',
                              stage='repair' if reason is None else 'capacity')
                try:
                    self._capacity_basis(state)
                    result['can_prepare_capacity'] = True
                except WorkError:
                    pass
            records = state.get('extensions', [])
            if records and records[-1]['approval'] is None and records[-1]['proposal'].get('next_action', {}).get('action') == 'qa_recovery':
                self.capacity_pending(state)
                self.work._assert_extension_artifacts(records[-1])
                proposal = records[-1]['proposal']
                fresh = (proposal['checkpoint'] == self.work._extension_checkpoint(state)
                         and bool(state['events']) and state['events'][-1].get('event') == 'extension.proposed')
                result.update(can_prepare_capacity=False, can_approve_capacity=fresh,
                              extension_hash=self.work.extension_digest(state), status='capacity_review', stage='capacity')
                if not fresh:
                    result['reason'] = 'The capacity checkpoint changed. Inspect the saved proposal before continuing.'
        except (WorkError, OSError, ValueError, TypeError, KeyError) as error:
            result.update(can_prepare_capacity=False, can_approve_capacity=False, can_repair=False, reason=str(error))
        return result
