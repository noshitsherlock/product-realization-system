"""Explicit, nonaccepting closure of stopped work. No execution authority.

Two triggers share one immutable record: closing exhausted work, and retiring
stopped work that still has capacity (for example after source drift).
"""
from __future__ import annotations

from delivery.work import WorkError, digest, now


def limits_view(work, state):
    limits = work.effective_limits(state)
    pending = state.get('limit_pending') or {}
    exhausted = bool(state['status'] == 'blocked' and state.get('blocked_kind') == 'limit'
                     and not state.get('inflight') and (
                         len(state['attempts']) >= limits['max_invocations']
                         or (pending.get('action') == 'fix' and state['fix_rounds'] >= limits['fix_limit'])))
    ceiling = len(state['attempts']) >= 20 or (pending.get('action') == 'fix' and state['fix_rounds'] >= 5)
    reason = ('This run has used the absolute maximum of 20 role calls. Extensions cannot go higher.'
              if len(state['attempts']) >= 20 else
              'This run has reached the absolute maximum of 5 fix rounds. Extensions cannot go higher.'
              if ceiling else 'This run has used its approved capacity.')
    retirable = bool(state['status'] in RETIRABLE and not state.get('inflight') and not state.get('closure')
                     and not state.get('acceptance'))
    return {'exhausted': exhausted, 'absolute_ceiling': bool(exhausted and ceiling),
            'can_extend': bool(exhausted and not ceiling), 'can_close': exhausted,
            'can_retire': retirable, 'reason': reason, 'candidate': state['expected_fingerprint']}


# Stopped states that wait on a human. Running, interrupted (unconfirmed
# process), candidate-acceptance and finished runs are never retirable.
RETIRABLE = frozenset({'blocked', 'ready', 'awaiting_scope', 'awaiting_dependencies'})


def _snapshot(state):
    return {'candidate': state['expected_fingerprint'], 'definition_digest': state['definition_digest'],
            'proposal_digest': digest(state.get('proposal')), 'phase': state['phase'],
            'attempts_digest': digest(state['attempts']), 'not_started_digest': digest(state.get('not_started_attempts', [])),
            'fix_rounds': state['fix_rounds'], 'reports_digest': digest(state['reports']),
            'checks_digest': digest(state['check_results']), 'approval_digest': digest(state.get('approval')),
            'extensions_digest': digest(state.get('extensions', [])),
            'verification_receipt': state.get('host_verification_receipt'),
            'limit_pending': state.get('limit_pending')}


def validate_closure(state):
    record = state.get('closure')
    if not record and state['status'] != 'closed_not_accepted':
        return
    try:
        binding = record['binding']
        if (state['status'] != 'closed_not_accepted' or state.get('inflight') or state.get('acceptance')
                or record['closure_hash'] != digest(binding) or binding['outcome'] != 'not_accepted'
                or binding['target'] != state['target'] or binding['run_id'] != state['run_id']
                or binding['snapshot'] != _snapshot(state)
                or not any(event['event'] == 'run.closed_not_accepted' and event['detail'].get('closure_hash') == record['closure_hash'] for event in state['events'])):
            raise ValueError()
    except (TypeError, KeyError, ValueError):
        raise WorkError('Closed-run decision or its preserved evidence changed. Inspect it; closure cannot authorize execution or acceptance.') from None


class RunClosure:
    def __init__(self, work):
        self.work = work

    def close(self, candidate, actor, reason):
        return self._close(candidate, actor, reason, trigger='exhausted')

    def retire(self, candidate, actor, reason):
        return self._close(candidate, actor, reason, trigger='retired')

    def _close(self, candidate, actor, reason, *, trigger):
        if (not isinstance(candidate, str) or len(candidate) != 64
                or not isinstance(actor, str) or not actor.strip() or len(actor.encode()) > 200
                or not isinstance(reason, str) or not reason.strip() or len(reason.encode()) > 4000
                or any(ord(char) < 32 or ord(char) == 127 for char in actor)
                or '\0' in reason):
            raise WorkError('Closing requires the exact saved candidate, a reviewer name and a bounded reason.')
        with self.work.locked():
            state = self.work.load()
            if state.get('closure'):
                binding = state['closure']['binding']
                if (candidate, actor.strip(), reason.strip()) == (binding['snapshot']['candidate'], binding['actor'], binding['reason']):
                    return state
                raise WorkError('This run is already closed. Its decision is immutable; open or create its follow-up task.')
            if state.get('acceptance') or any(event['event'] == 'handoff.accepted' for event in state['events']):
                raise WorkError('Previously accepted work cannot be reclassified by exhausted-run closure.')
            view = limits_view(self.work, state)
            if trigger == 'exhausted' and not view['can_close']:
                raise WorkError('Only a stopped run with exhausted approved capacity can be closed by this action.')
            if trigger == 'retired' and not view['can_retire']:
                raise WorkError('Only a stopped run waiting on you can be retired. Running, interrupted or acceptance-pending work cannot.')
            if candidate != state['expected_fingerprint']:
                raise WorkError('Review the exact saved candidate before closing this run.')
            # Closure records the saved candidate even if an operator has since
            # changed/committed the worktree. It never adopts those changes.
            from delivery.host_verification import HostVerification
            host = HostVerification(self.work)
            path = host.directory / 'journal.json'
            if path.exists() or path.is_symlink():
                journal = host._read_json(path)
                if journal.get('status') in {'reserved', 'running'}:
                    raise WorkError('Stop or recover the outstanding host verification before closing this run.')
            binding = {'schema_version': 1, 'target': state['target'], 'run_id': state['run_id'],
                       'outcome': 'not_accepted', 'actor': actor.strip(), 'reason': reason.strip(),
                       'at': now(), 'snapshot': _snapshot(state),
                       'used_role_calls': len(state['attempts']), 'used_fix_rounds': state['fix_rounds']}
            if trigger == 'retired':
                binding['trigger'] = 'retired'
            record = {'binding': binding, 'closure_hash': digest(binding)}
            state.update(status='closed_not_accepted', closure=record)
            self.work.save(state, 'run.closed_not_accepted', {'closure_hash': record['closure_hash'], 'actor': binding['actor']})
            return state
