"""Explicit recovery of already-approved frozen checks; never runs a delivery role."""
from delivery.work import WorkError


def assert_passing_checks(work, state, candidate):
    checks = state.get('check_results', [])
    frozen = state['definition']['checks']
    if (not frozen or len(checks) != len(frozen)
            or any(record.get('argv') != argv or record.get('candidate') != candidate
                   or record.get('returncode') != 0 or record.get('error')
                   for argv, record in zip(frozen, checks))
            or not any(event.get('event') == 'checks.passed' and event.get('detail', {}).get('candidate') == candidate
                       for event in state['events'])):
        raise WorkError('Passing frozen checks for this exact candidate are required before preview.')
    from delivery.work import CHECK_DIRECTORY, DIAGNOSTIC_FILE_BYTES
    for record in checks:
        if not any(event.get('event') == 'check.finished' and event.get('detail') == record
                   for event in state['events']):
            raise WorkError('A frozen check is missing its matching execution record.')
        relative = record.get('directory', '')
        if not isinstance(relative, str) or not CHECK_DIRECTORY.fullmatch(relative):
            raise WorkError('A frozen check has an unsafe evidence directory.')
        for name in ('stdout', 'stderr'):
            expected = record.get('output_identity', {}).get(name)
            _, observed = work._read_owned(relative + '/' + name + '.txt', DIAGNOSTIC_FILE_BYTES)
            if not expected or expected != observed:
                raise WorkError('Frozen check output changed; fresh passing checks are required.')


class ProjectChecks:
    def __init__(self, work):
        self.work = work

    def _eligible(self, state, candidate):
        if (state['status'] != 'blocked' or state.get('phase') != 'qa'
                or state.get('blocked_kind') != 'prerequisite' or state.get('inflight')
                or state.get('acceptance') or state.get('closure')):
            raise WorkError('Refresh project checks only for a stopped, unaccepted QA candidate.')
        self.work._assert_source(state)
        self.work._assert_approval(state)
        from delivery.qa_dispositions import QADispositions
        QADispositions(self.work)._scope(state)
        if candidate != state['expected_fingerprint']:
            raise WorkError('Candidate changed; refresh the task before rerunning checks.')
        if state.get('extensions') and state['extensions'][-1].get('approval') is None:
            raise WorkError('Resolve the pending exact allowance review before rerunning checks.')

    def view(self):
        result = {'needed': False, 'can_run': False, 'reason': None, 'commands': []}
        try:
            state = self.work.load()
            self._eligible(state, state['expected_fingerprint'])
            result['commands'] = state['definition']['checks']
            try:
                assert_passing_checks(self.work, state, state['expected_fingerprint'])
            except (WorkError, OSError, ValueError) as error:
                result.update(needed=True, can_run=True, reason=str(error))
        except (WorkError, OSError, ValueError) as error:
            result['reason'] = str(error)
        return result

    def run(self, candidate, actor):
        if (not isinstance(actor, str) or not actor.strip() or len(actor) > 120
                or any(ord(char) < 32 or ord(char) == 127 for char in actor)):
            raise WorkError('Name the operator requesting these frozen project checks.')
        with self.work.locked():
            state = self.work.load()
            self._eligible(state, candidate)
            if not self.view()['can_run']:
                raise WorkError('The current project checks do not need recovery.')
            before_attempts = len(state['attempts'])
            state['phase'] = 'checks'
            self.work.save(state, 'checks.refresh_requested', {'candidate': candidate, 'actor': actor.strip(),
                'commands': state['definition']['checks'], 'AI_steps': 0})
            passed = self.work._checks(state)
            if len(state['attempts']) != before_attempts:
                raise WorkError('Project checks unexpectedly changed the delivery role history.')
            state.update(inflight=None, phase='qa')
            if passed:
                self.work.save(state, 'checks.passed', {'candidate': candidate, 'refresh': True})
                self.work._block(state, 'Project checks passed again. Prepare and run fresh technical verification before app testing; QA remains paused.', 'prerequisite')
            elif state.get('status') == 'blocked':
                self.work.save(state, 'checks.refresh_failed', {'candidate': candidate})
            else:
                self.work._block(state, 'The frozen project checks did not pass. Review their saved output; no repair or QA was started.', 'prerequisite')
            return {'passed': bool(passed), 'candidate': candidate, 'AI_steps': 0}
