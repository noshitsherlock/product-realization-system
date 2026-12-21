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
        failed = any(item.get('verdict') == 'fail' and str(item.get('evidence', '')).strip()
                     for item in report.get('acceptance', []) if isinstance(item, dict))
        material = any(item.get('severity') in {'medium', 'high', 'critical'}
                       and isinstance(item.get('description'), str) and item['description'].strip()
                       for item in report.get('findings', []) if isinstance(item, dict))
        return (state.get('status') == 'blocked' and state.get('phase') == 'qa'
                and state.get('blocked_kind') == 'prerequisite' and not state.get('inflight')
                and (report.get('verdict') == 'changes_requested' and (failed or material)
                     or report.get('verdict') == 'blocked' and material)
                and bool(report.get('findings')))

    @staticmethod
    def _selected_low_applicable(state):
        report = state.get('reports', {}).get('qa') or {}
        return (state.get('status') == 'blocked' and state.get('phase') == 'qa'
                and state.get('blocked_kind') == 'prerequisite' and not state.get('inflight')
                and report.get('verdict') == 'changes_requested'
                and any(item.get('severity') == 'low' and str(item.get('description', '')).strip()
                        for item in report.get('findings', []) if isinstance(item, dict)))

    def _capacity_reason(self, state):
        limits = self.work.effective_limits(state)
        if state['fix_rounds'] >= limits['fix_limit']:
            return 'The approved fix-round limit is exhausted. Source corrections need a separate capacity decision.'
        if len(state['attempts']) + 2 > limits['max_invocations']:
            return 'Keep at least two approved AI steps for an engineer correction and independent QA. Review capacity separately.'
        return None

    def _review(self, state, *, require_capacity=True, selected_low=False):
        if not self.applicable(state) and not (selected_low and self._selected_low_applicable(state)):
            raise WorkError('Current QA must request changes with an observed failed criterion, or record material source findings, before requesting corrections. Missing evidence alone cannot request a code fix.')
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
        from delivery.software_completion import SoftwareCompletion
        expected = SoftwareCompletion(self.work).criteria(state)
        observed = [item.get('criterion') for item in report.get('acceptance', [])]
        if len(observed) != len(expected) or sorted(observed) != sorted(expected):
            raise WorkError('QA must evaluate every exact approved criterion once before source corrections.')
        attempts = state.get('attempts', [])
        if not attempts:
            raise WorkError('No completed candidate-bound QA attempt is recorded.')
        attempt = next((item for item in reversed(attempts) if item.get('role') == 'qa'), {})
        candidate = state['expected_fingerprint']
        number = attempt.get('number')
        if (type(number) is not int or number < 1 or attempt.get('status') != 'completed'
                or attempt.get('source_before') != candidate or attempt.get('source_after') != candidate):
            raise WorkError('The latest QA attempt does not match the current source candidate.')
        raw, _ = self.work._read_owned(f'reports/{number:02d}-qa.json', 4 * 1024 * 1024)
        if json.loads(raw) != report:
            raise WorkError('Saved QA source findings changed. Inspect the original QA report.')
        if any(item.get('verdict') == 'fail' and not str(item.get('evidence', '')).strip()
               for item in report['acceptance']):
            raise WorkError('Failed QA criteria need recorded observations before requesting corrections.')
        readonly = []
        for item in attempts[attempts.index(attempt) + 1:]:
            n = item.get('number')
            relative = f'attempts/{n:02d}-browser-plan' if type(n) is int else ''
            if (not relative or n <= number or item.get('role') != 'product_lead'
                    or item.get('purpose') != 'browser_plan' or item.get('directory') != relative
                    or item.get('status') != 'completed' or item.get('returncode') != 0
                    or item.get('source_before') != candidate or item.get('source_after') != candidate):
                raise WorkError('Only completed unchanged browser planning may follow the current QA report.')
            raw, _ = self.work._read_owned(relative + '/report.json', 4 * 1024 * 1024)
            plan = json.loads(raw)
            from delivery.browser_verification import validate_plan
            validate_plan(plan, criteria=expected)
            readonly.append({'attempt': n, 'report_digest': digest(plan)})
        if readonly:
            raw, _ = self.work._read_owned('browser-plan/plan.json', 4 * 1024 * 1024)
            saved = json.loads(raw)
            binding = saved.get('binding') or {}
            if (saved.get('plan_hash') != digest(binding) or binding.get('candidate') != candidate
                    or binding.get('definition_digest') != state['definition_digest']
                    or binding.get('target') != str(self.work.target) or binding.get('run_id') != self.work.run_id
                    or digest(binding.get('plan')) != readonly[-1]['report_digest']):
                raise WorkError('The later browser-planning record changed. Review the current QA and browser plan.')
        actionable = []
        for finding in report['findings']:
            name = finding.get('path')
            if not isinstance(name, str):
                continue
            name = re.sub(r':\d+(?:-\d+|:\d+)?$', '', name)
            relative = Path(name)
            if (not name or relative.is_absolute() or any(part in {'..', '.git'} for part in relative.parts)
                    or any((self.work.target / part).is_symlink() for part in [relative, *relative.parents])):
                continue
            if (self.work.target / relative).is_file() and str(finding.get('description', '')).strip():
                actionable.append(finding)
        if not actionable:
            raise WorkError('QA has no actionable finding in existing project source. Missing evidence alone cannot request a code fix.')
        if (not selected_low and not any(item['verdict'] == 'fail' for item in report['acceptance'])
                and not any(item.get('severity') in {'medium', 'high', 'critical'} for item in actionable)):
            raise WorkError('A material correction needs a safe existing source finding; unrelated low observations cannot make an unsafe material path actionable.')
        reason = self._capacity_reason(state)
        if require_capacity and reason:
            raise WorkError(reason)
        binding = {'target': str(self.work.target), 'run_id': self.work.run_id,
                   'candidate': candidate, 'definition_digest': state['definition_digest'],
                   'scope_hash': approval['scope_hash'], 'attempt': number, 'report': report,
                   'later_readonly_plans': readonly}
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
            result.update(self._review(state, require_capacity=False))
            from delivery.gui_filter_verification import GuiFilterVerification
            if GuiFilterVerification(self.work).prepared():
                result['reason'] = 'Use the exact prepared native-filter repair review; generic source corrections cannot bypass its verification pause.'
                return result
            reason = self._capacity_reason(state)
            result.update(can_request=reason is None, reason=reason)
        except (WorkError, OSError, ValueError, TypeError, KeyError) as error:
            result['reason'] = str(error)
        return result

    def request(self, qa_hash, candidate, actor, *, verification_contract=None):
        if (not isinstance(actor, str) or not actor.strip() or len(actor.encode()) > 200
                or any(ord(char) < 32 or ord(char) == 127 for char in actor)):
            raise WorkError('Name the operator requesting these exact QA source corrections.')
        with self.work.locked():
            state = self.work.load()
            from delivery.gui_filter_verification import GuiFilterVerification
            native = GuiFilterVerification(self.work)
            if verification_contract is None and native.prepared():
                raise WorkError('A task-specific native-filter repair is prepared. Review and request that exact contract; generic source corrections cannot bypass its verification pause.')
            review = self._review(state)
            if qa_hash != review['qa_hash'] or candidate != review['candidate']:
                raise WorkError('QA findings or source changed. Review the current exact correction request.')
            if verification_contract is not None:
                state['gui_filter_verification_active'] = native.repair_context(state, verification_contract)
            self.work._assert_pr_feedback()
            self.work.save(state, 'qa.corrections_requested', {
                'qa_hash': qa_hash, 'candidate': candidate, 'actor': actor.strip(),
                'notice': 'Request source corrections only; missing verification prerequisites remain unresolved.'})
            state.update(reason=None, blocked_kind=None)
            if not self.work._retry(state, 'Correct the current independent QA source findings; missing evidence remains required.'):
                return state
            return self.work._advance(state)
