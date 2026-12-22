"""Reviewed, model-free recovery of an unchanged interrupted coordinator attempt.

Uncertain process evidence and partial source edits stay blocked for inspection.
Recovery never adopts a report, refunds an attempt, dispatches AI or preserves an
old approval. The existing coordinator owns the actual state transition.
"""

from __future__ import annotations

import json
import os
import re
import stat

from delivery.work import WorkError, digest, source_fingerprint


class InterruptionRecovery:
    def __init__(self, work):
        self.work = work

    def basis(self, state):
        inflight = state.get('inflight')
        if not inflight or state.get('status') not in {'running', 'interrupted'}:
            raise WorkError('There is no interrupted coordinator attempt to recover.')
        extensions = state.get('extensions') or []
        if extensions and extensions[-1].get('approval') is None:
            raise WorkError('An unfinished allowance review needs inspection before recovery. Its limits have not changed.')
        candidate = source_fingerprint(self.work.target)
        if candidate != state.get('expected_fingerprint'):
            raise WorkError('The interrupted attempt left source changes. Inspect those changes before recovery; this unchanged-source recovery cannot adopt them.')
        relative = inflight.get('directory', '')
        if not isinstance(relative, str) or not re.fullmatch(r'(?:attempts/\d+-(?:product_lead|engineer|qa)|checks/\d+-\d+)', relative):
            raise WorkError('The interrupted attempt identity needs inspection. Nothing will replay.')
        directory = self.work.directory
        for component in (*relative.split('/'), 'process.json'):
            directory = directory / component
            if directory.is_symlink():
                raise WorkError('Unsafe process evidence cannot authorize recovery.')
        path = directory
        try:
            info = path.stat()
            if not stat.S_ISREG(info.st_mode) or info.st_size > 16_384:
                raise WorkError('The stopped-process record needs inspection.')
            record = json.loads(path.read_text())
        except (OSError, ValueError, UnicodeError) as error:
            raise WorkError('The old process cannot yet be confirmed stopped. Missing evidence is not permission to replay or recover.') from error
        if (not isinstance(record, dict) or type(record.get('pid')) is not int or record['pid'] <= 0
                or type(record.get('completed')) is not bool):
            raise WorkError('The old process record is incomplete. Inspect it before recovery.')
        # All supported role/check wrappers start a new session. A dead leader
        # is insufficient: an owned descendant may still be writing source.
        group = record.get('process_group', record['pid'])
        if type(group) is not int or group != record['pid']:
            raise WorkError('The old process group identity needs inspection before recovery.')
        for probe in (lambda: os.kill(record['pid'], 0), lambda: os.killpg(group, 0)):
            try:
                probe()
            except ProcessLookupError:
                pass
            except (PermissionError, OSError) as error:
                raise WorkError('The old process status cannot be confirmed. Recovery remains blocked.') from error
            else:
                raise WorkError('The old execution process or its process group is still alive. Wait for it to finish; recovery cannot stop or duplicate it.')
        return {'state_hash': digest(state), 'candidate': candidate, 'process': record,
                'attempt': relative, 'role': inflight.get('role'), 'has_scope': bool(state.get('proposal'))}

    def view(self, *, active=False):
        state = self.work.load()
        result = {'available': bool(state.get('inflight')) and not active,
                  'can_recover': False, 'reason': None, 'review_hash': None,
                  'effect': 'Recovering starts no AI work. The old attempt stays charged, limits and history stay unchanged, and the previous scope approval is cleared.'}
        if not result['available']:
            return result
        try:
            basis = self.basis(state)
            result.update(can_recover=True, review_hash=digest(basis), candidate=basis['candidate'],
                          attempt=basis['attempt'], role=basis['role'],
                          next='Review and approve the scope again before building.' if basis['has_scope'] else 'Explicitly continue planning when ready.',
                          reason='The previous coordinator worker did not record completion. Its process is stopped and the saved source is unchanged.')
        except WorkError as error:
            result['reason'] = str(error)
        return result

    def recover(self, review_hash, actor, reason, confirmed):
        for value in (actor,):
            if (not isinstance(value, str) or not value.strip() or len(value.encode()) > 2000
                    or any(ord(character) < 32 and character not in '\n\t' for character in value)):
                raise WorkError('Name the operator reviewing this interrupted attempt.')
        if (not isinstance(reason, str) or len(reason.encode()) > 2000
                or any(ord(character) < 32 and character not in '\n\t' for character in reason)):
            raise WorkError('The optional recovery note must be bounded text.')
        if confirmed is not True:
            raise WorkError('Explicitly confirm this stopped, unchanged-source recovery.')
        # This callback is rechecked inside the coordinator lock, immediately
        # before its existing recovery transition. No stale view grants authority.
        def guard(state):
            if not isinstance(review_hash, str) or digest(self.basis(state)) != review_hash:
                raise WorkError('The interruption review changed. Refresh and review the current attempt again.')
        recorded_reason = 'Reviewed recovery: the recorded process is stopped and saved source is unchanged. No work is replayed; the attempt stays charged.'
        if reason.strip():
            recorded_reason += '\nOperator note: ' + reason.strip()
        return self.work.recover(recorded_reason, confirm_stopped=True, guard=guard, actor=actor.strip())
