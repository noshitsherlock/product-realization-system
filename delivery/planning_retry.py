"""Explicit, exact retry of a failed read-only planning attempt.

This never reclassifies old output or retries itself. It preserves the failure,
requires unchanged source and one existing allowance slot, then uses the normal
readiness and reservation path for a fresh product-lead call.
"""
from __future__ import annotations

from delivery.work import WorkError, digest


class PlanningRetry:
    def __init__(self, work):
        self.work = work

    def _basis(self, state):
        if (state.get('status') != 'blocked' or state.get('phase') != 'lead'
                or state.get('blocked_kind') != 'execution' or state.get('inflight')
                or state.get('proposal')):
            raise WorkError('Only a stopped planning attempt without a recorded proposal can be retried here.')
        self.work._assert_source(state)
        attempts = state.get('attempts', [])
        if not attempts:
            raise WorkError('No failed planning attempt is recorded. Use the model-free readiness review instead.')
        failed = attempts[-1]
        candidate = state['expected_fingerprint']
        if (failed.get('role') != 'product_lead' or failed.get('status') != 'failed'
                or failed.get('source_before') != candidate or failed.get('source_after') != candidate):
            raise WorkError('The failed attempt changed source or is not an unambiguous failed planning call. Review separate follow-up work.')
        limits = self.work.effective_limits(state)
        remaining = limits['max_invocations'] - len(attempts)
        if remaining < 1:
            raise WorkError('No approved AI step remains. Review the allowance or close without acceptance.')
        binding = {'target': str(self.work.target), 'run_id': self.work.run_id,
                   'candidate': candidate, 'attempt': failed['number'], 'attempt_digest': digest(failed),
                   'definition_digest': state['definition_digest'], 'limits': limits,
                   'used': len(attempts), 'events_digest': digest(state['events'])}
        return binding, remaining, failed

    def view(self):
        result = {'available': False, 'candidate': None, 'attempt': None, 'review_hash': None,
                  'reason': None, 'failure': None, 'remaining': 0,
                  'effect': 'Runs one fresh product-lead request from the approved allowance. The previous failure remains recorded; no old output is adopted.'}
        try:
            state = self.work.load(); binding, remaining, failed = self._basis(state)
            result.update(available=True, candidate=binding['candidate'], attempt=binding['attempt'],
                          review_hash=digest(binding), remaining=remaining,
                          reason='Planning stopped before a complete proposal was recorded. Your idea and the failed attempt are saved, and the source is unchanged.',
                          failure=failed.get('error') or state.get('reason') or 'The planning request did not complete successfully.')
        except (WorkError, OSError, ValueError, TypeError, KeyError) as error:
            result['reason'] = str(error)
        return result

    def request(self, candidate, attempt, review_hash, actor):
        if (not isinstance(actor, str) or not actor.strip() or len(actor.encode()) > 200
                or any(ord(c) < 32 or ord(c) == 127 for c in actor)):
            raise WorkError('Name the operator authorizing this exact fresh planning request.')
        if type(attempt) is not int:
            raise WorkError('Review the exact failed planning attempt number.')
        if self.work.executor is None:
            raise WorkError('No execution adapter is configured for a fresh planning request.')
        with self.work.locked():
            state = self.work.load(); binding, _, failed = self._basis(state)
            if candidate != binding['candidate'] or attempt != binding['attempt'] or review_hash != digest(binding):
                raise WorkError('The failed attempt, candidate or allowance changed. Review the planning retry again.')
            state.update(status='ready', reason=None, blocked_kind=None)
            self.work.save(state, 'planning.retry_requested', {'candidate': candidate, 'attempt': attempt,
                'review_hash': review_hash, 'actor': actor.strip(), 'previous_error': (failed.get('error') or '')[:2000]})
            return self.work._advance(state)
