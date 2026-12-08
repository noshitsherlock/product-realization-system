"""Explicit correction of current QA source failures without resolving evidence gaps."""
from __future__ import annotations

import json
from pathlib import Path
import re

from delivery.project_setup import _read
from delivery.work import WorkError, digest


class QACorrections:
    def __init__(self, work):
        self.work = work

    @staticmethod
    def applicable(state):
        report = state.get('reports', {}).get('qa') or {}
        return (state.get('status') == 'blocked' and state.get('phase') == 'qa'
                and state.get('blocked_kind') == 'prerequisite' and not state.get('inflight')
                and report.get('verdict') == 'changes_requested'
                and any(item.get('verdict') == 'fail' and str(item.get('evidence', '')).strip()
                        for item in report.get('acceptance', []) if isinstance(item, dict))
                and bool(report.get('findings')))

    def _review(self, state):
        if not self.applicable(state):
            raise WorkError('Current QA must request source changes with an observed failed criterion before requesting corrections.')
        self.work._assert_source(state)
        approval = state.get('approval') or {}
        # Scope approval binds the pre-engineering source. Its reviewed identity
        # stays historical after legitimate engineering changes the candidate.
        scope_path = self.work.directory / 'scope.json'
        if scope_path.is_symlink():
            raise WorkError('The approved scope record must not be a symlink.')
        scope = json.loads(_read(scope_path))
        first_engineer = next((item for item in state.get('attempts', []) if item.get('role') == 'engineer'), None)
        original_source = (first_engineer or {}).get('source_before')
        if not isinstance(original_source, str) or not re.fullmatch('[a-f0-9]{64}', original_source):
            raise WorkError('The approved pre-engineering source binding is unavailable.')
        scope_state = dict(state, expected_fingerprint=original_source)
        self.work._assert_proposal_artifacts(scope_state)
        if (not approval.get('actor') or approval.get('proposal_digest') != digest(state.get('proposal'))
                or approval.get('definition_digest') != state.get('definition_digest')
                or scope.get('scope_hash') != approval.get('scope_hash')
                or self.work.scope_digest(scope_state) != approval.get('scope_hash')
                or scope.get('proposal') != state.get('proposal')
                or not any(event.get('event') == 'scope.approved'
                    and event.get('detail', {}).get('scope_hash') == approval.get('scope_hash') for event in state.get('events', []))):
            raise WorkError('Source corrections require the unchanged approved scope.')
        report = state['reports']['qa']
        expected = state['proposal']['acceptance_criteria']
        observed = [item.get('criterion') for item in report.get('acceptance', [])]
        if len(observed) != len(expected) or sorted(observed) != sorted(expected):
            raise WorkError('QA must evaluate every exact approved criterion once before source corrections.')
        attempts = state.get('attempts', [])
        if not attempts:
            raise WorkError('No completed candidate-bound QA attempt is recorded.')
        attempt = attempts[-1]
        candidate = state['expected_fingerprint']
        number = attempt.get('number')
        if (type(number) is not int or number < 1 or attempt.get('role') != 'qa'
                or attempt.get('status') != 'completed' or attempt.get('source_before') != candidate
                or attempt.get('source_after') != candidate):
            raise WorkError('The latest QA attempt does not match the current source candidate.')
        path = self.work.directory / 'reports' / f'{number:02d}-qa.json'
        if path.is_symlink() or json.loads(_read(path)) != report:
            raise WorkError('Saved QA source findings changed. Inspect the original QA report.')
        actionable = []
        for finding in report['findings']:
            name = finding.get('path')
            if not isinstance(name, str):
                continue
            name = re.sub(r':\d+(?::\d+)?$', '', name)
            relative = Path(name)
            if (not name or relative.is_absolute() or any(part in {'..', '.git'} for part in relative.parts)
                    or any((self.work.target / part).is_symlink() for part in [relative, *relative.parents])):
                continue
            if (self.work.target / relative).is_file() and str(finding.get('description', '')).strip():
                actionable.append(finding)
        if not actionable:
            raise WorkError('QA has no actionable finding in existing project source. Missing evidence alone cannot request a code fix.')
        limits = self.work.effective_limits(state)
        if state['fix_rounds'] >= limits['fix_limit']:
            raise WorkError('The approved fix-round limit is exhausted. Source corrections need a separate capacity decision.')
        if len(state['attempts']) + 2 > limits['max_invocations']:
            raise WorkError('Keep at least two approved AI steps for an engineer correction and independent QA. Review capacity separately.')
        binding = {'target': str(self.work.target), 'run_id': self.work.run_id,
                   'candidate': candidate, 'definition_digest': state['definition_digest'],
                   'scope_hash': approval['scope_hash'], 'attempt': number, 'report': report}
        return {'qa_hash': digest(binding), 'candidate': candidate,
                'failed_criteria': [item for item in report['acceptance'] if item['verdict'] == 'fail'],
                'findings': actionable}

    def view(self):
        result = {'can_request': False, 'reason': None, 'qa_hash': None,
                  'candidate': None, 'failed_criteria': [], 'findings': []}
        try:
            state = self.work.load()
            if not self.applicable(state):
                return result
            result.update(self._review(state), can_request=True)
        except (WorkError, OSError, ValueError, TypeError, KeyError) as error:
            result['reason'] = str(error)
        return result

    def request(self, qa_hash, candidate, actor):
        if (not isinstance(actor, str) or not actor.strip() or len(actor.encode()) > 200
                or any(ord(char) < 32 or ord(char) == 127 for char in actor)):
            raise WorkError('Name the operator requesting these exact QA source corrections.')
        with self.work.locked():
            state = self.work.load()
            review = self._review(state)
            if qa_hash != review['qa_hash'] or candidate != review['candidate']:
                raise WorkError('QA findings or source changed. Review the current exact correction request.')
            self.work._assert_pr_feedback()
            self.work.save(state, 'qa.corrections_requested', {
                'qa_hash': qa_hash, 'candidate': candidate, 'actor': actor.strip(),
                'notice': 'Request source corrections only; missing verification prerequisites remain unresolved.'})
            state.update(reason=None, blocked_kind=None)
            if not self.work._retry(state, 'Correct the current independent QA source findings; missing evidence remains required.'):
                return state
            return self.work._advance(state)
