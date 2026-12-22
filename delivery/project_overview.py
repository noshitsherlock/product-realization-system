"""Read-only, plain-language project and run presentation from recorded evidence."""
from __future__ import annotations

from datetime import datetime, timezone

CHECK_LIMIT = 64
TEXT_LIMIT = 1200


def text(value, maximum=TEXT_LIMIT):
    return value.strip()[:maximum] if isinstance(value, str) else ""


def mapping(value):
    return value if isinstance(value, dict) else {}


def sequence(value):
    return value if isinstance(value, list) else []


def run_title(state, task=None):
    fields = mapping(mapping(task).get('fields'))
    if text(fields.get('title'), 160):
        return text(fields['title'], 160)
    request = text(mapping(state.get('definition')).get('request'), 2000)
    for line in request.splitlines():
        line = line.strip().lstrip('#').strip()
        if line:
            return text(line.removeprefix('Task:').strip(), 160)
    return text(state.get('run_id'), 160) or 'Saved work'


def cycle_events(state):
    events = [event for event in sequence(state.get('events')) if isinstance(event, dict)]
    cutoff = max((i for i, event in enumerate(events) if event.get('event') == 'fix.requested'), default=-1)
    return events, events[cutoff + 1:]


def verification(state, live=False):
    """Only current-cycle, candidate-bound check records can become green."""
    events, cycle = cycle_events(state)
    candidate = state.get('expected_fingerprint')
    definition = mapping(state.get('definition'))
    commands = sequence(definition.get('checks'))
    finished = {mapping(event.get('detail')).get('directory'): mapping(event.get('detail'))
                for event in cycle if event.get('event') == 'check.finished'}
    results = sequence(state.get('check_results'))
    active_index = None
    inflight_directory = mapping(state.get('inflight')).get('directory')
    if live and state.get('phase') == 'checks' and isinstance(inflight_directory, str):
        suffix = inflight_directory.rsplit('-', 1)[-1]
        if suffix.isdigit():
            active_index = int(suffix)
    items = []
    for index, argv in enumerate(commands[:CHECK_LIMIT]):
        record = mapping(results[index]) if index < len(results) else {}
        observed = finished.get(record.get('directory'))
        current = bool(observed and observed == record and record.get('candidate') == candidate)
        status = 'pending'
        if current:
            status = 'passed' if record.get('returncode') == 0 and record.get('guest_started') is True and not record.get('error') else 'failed'
        elif index == active_index:
            status = 'running'
        items.append({'argv': argv, 'status': status, 'returncode': record.get('returncode') if current else None})
    passed = sum(item['status'] == 'passed' for item in items)
    failed = sum(item['status'] == 'failed' for item in items)
    total = len(commands)
    checks_status = 'not_run'
    if live and state.get('phase') == 'checks':
        checks_status = 'running'
    elif failed:
        checks_status = 'failed'
    elif total and passed == total and any(event.get('event') == 'checks.passed' and mapping(event.get('detail')).get('candidate') == candidate for event in cycle):
        checks_status = 'passed'
    elif finished or passed:
        checks_status = 'pending'
    qa_recorded = any(event.get('event') == 'report.recorded' and mapping(event.get('detail')).get('role') == 'qa' for event in cycle)
    report = mapping(mapping(state.get('reports')).get('qa')) if qa_recorded else {}
    qa_status = 'not_run'
    if live and state.get('phase') == 'qa':
        qa_status = 'running'
    elif report:
        ready = any(event.get('event') == 'handoff.ready' and mapping(event.get('detail')).get('candidate') == candidate for event in cycle)
        qa_status = 'passed' if report.get('verdict') == 'accept' and ready and checks_status == 'passed' else {'changes_requested': 'failed', 'blocked': 'blocked'}.get(report.get('verdict'), 'pending')
    acceptance = mapping(state.get('acceptance'))
    accepted = bool(state.get('status') == 'accepted' and acceptance.get('candidate') == candidate
                    and any(event.get('event') == 'handoff.accepted' and mapping(event.get('detail')).get('candidate') == candidate for event in events))
    summary_parts = []
    if checks_status == 'passed':
        summary_parts.append(f'{passed} of {total} project checks passed')
    elif failed:
        summary_parts.append(f'{failed} project check' + ('s failed' if failed != 1 else ' failed'))
    elif checks_status == 'running':
        summary_parts.append('Project checks are running')
    elif passed:
        summary_parts.append(f'{passed} of {total} project checks passed; verification is incomplete')
    elif checks_status == 'pending':
        summary_parts.append('Project check evidence is pending for the current candidate')
    else:
        summary_parts.append('Project checks have not started for this attempt')
    if qa_status == 'passed':
        summary_parts.append('independent QA accepted')
    elif qa_status == 'running':
        summary_parts.append('independent QA is running')
    elif qa_status == 'failed':
        summary_parts.append('independent QA requested changes')
    elif qa_status == 'blocked':
        summary_parts.append('independent QA is blocked')
    elif qa_status == 'pending':
        summary_parts.append('independent QA evidence is pending for the current candidate')
    else:
        summary_parts.append('independent QA has not started for this attempt')
    if accepted:
        summary_parts.append('candidate accepted')
    engineer_recorded = any(event.get('event') == 'report.recorded' and mapping(event.get('detail')).get('role') == 'engineer' for event in cycle)
    engineer = mapping(mapping(state.get('reports')).get('engineer')) if engineer_recorded else {}
    return {'summary': '; '.join(summary_parts) + '.',
            'checks': {'status': checks_status, 'total': total, 'passed': passed, 'failed': failed,
                       'pending': max(0, total - passed - failed), 'items': items, 'truncated': total > CHECK_LIMIT},
            'qa': {'status': qa_status, 'summary': text(report.get('summary')),
                   'criteria': [{'criterion': text(mapping(item).get('criterion')), 'verdict': text(mapping(item).get('verdict'), 32),
                                 'evidence': text(mapping(item).get('evidence'), 4000)} for item in sequence(report.get('acceptance'))[:64]],
                   'findings': [{'severity': text(mapping(item).get('severity'), 64), 'description': text(mapping(item).get('description')),
                                 'path': text(mapping(item).get('path'), 500)} for item in sequence(report.get('findings'))[:64]],
                   'blockers': [text(item) for item in sequence(report.get('blockers'))[:32] if text(item)]},
            'acceptance': {'status': 'accepted' if accepted else 'awaiting_acceptance' if state.get('status') == 'awaiting_acceptance' else 'not_accepted',
                           'candidate': acceptance.get('candidate') if accepted else candidate,
                           'at': acceptance.get('at') if accepted else None, 'actor': acceptance.get('actor') if accepted else None},
            'changes': {'source': 'engineer_report', 'summary': text(engineer.get('summary')),
                        'files': [text(item, 500) for item in sequence(engineer.get('changed_files'))[:100] if text(item)],
                        'limitations': ['File paths and change summary are reported by the engineer; no historical Git diff is reconstructed.']}}


def present_run(state, *, live=False, task=None):
    status, phase = state.get('status'), state.get('phase')
    verified = verification(state, live)
    outcome = text(verified['changes']['summary'])
    outcome_source = 'engineer_report' if outcome else 'coordinator'
    if verified['qa']['status'] == 'passed' and text(verified['qa']['summary']):
        outcome = text(verified['qa']['summary'])
        outcome_source = 'qa_report'
    section = 'needs_decision'
    role = {'lead': 'The product lead is preparing the scope.', 'engineer': 'The engineer is implementing the approved scope.',
            'checks': 'The project checks are running.', 'qa': 'Independent QA is reviewing the candidate.'}.get(phase, 'The coordinator is working.' if live else 'Saved work needs inspection before continuing.')
    label, action, consequence = 'Needs inspection', 'Inspect saved work', 'Inspect saved state before choosing a recovery action. This does not restart work.'
    summary = text(state.get('reason'))
    if status == 'running' and live:
        section, label, action, consequence = 'in_progress', {'lead': 'Planning', 'engineer': 'Implementing', 'checks': 'Running checks', 'qa': 'Independent QA'}.get(phase, 'Working'), 'View activity', 'Follow current work. No decision is required yet.'
        summary = role
    elif status == 'running' or state.get('inflight'):
        label, action = 'Saved execution needs inspection', 'Inspect interrupted run'
        role = 'This server cannot confirm an active worker for the saved execution.'
        summary = summary or role
    elif status == 'awaiting_scope':
        label, action, consequence = 'Planning finished · Waiting for scope approval', 'Review scope', 'Approval starts bounded implementation, project checks and independent QA.'
        summary = text(mapping(state.get('proposal')).get('summary')) or 'A proposed scope is ready for your review.'
        role = 'Planning has finished. Engineering waits for your approval.'
    elif status == 'awaiting_dependencies':
        label, action, consequence = 'Scope approved · Waiting for dependency review', 'Review dependencies', 'Prepare the exact package graph, approve its installation separately, then explicitly resume engineering.'
        summary = summary or 'The approved task needs new packages before implementation.'
        role = 'Engineering is paused. No packages install automatically.'
    elif status == 'awaiting_acceptance':
        label, action, consequence = 'Ready for candidate review', 'Review candidate', 'Acceptance records this exact candidate locally. It does not publish or deploy it.'
        summary = outcome or 'Implementation and verification have reached candidate review.'
        role = 'Checks and independent QA have finished. Your acceptance is required.'
    elif status == 'closed_not_accepted':
        section, label, action, consequence = 'closed', 'Closed without acceptance', 'View closure', 'The original candidate, evidence and spent capacity stay preserved. A separate follow-up needs new review.'
        summary = text(mapping(mapping(state.get('closure')).get('binding')).get('reason')) or 'The exhausted run was closed without accepting the result.'
        role = 'No work is running. Closure is not acceptance.'
    elif status == 'accepted' and verified['acceptance']['status'] == 'accepted':
        section, label, action, consequence = 'done', 'Accepted', 'View completed result', 'Read the accepted outcome, verification and original attempt history.'
        summary = outcome or 'This candidate was accepted.'
        role = 'The canonical candidate has been accepted.'
    elif status == 'ready':
        label, action, consequence = 'Ready to continue', 'Resume run', 'Resume continues the saved scope and budgets from the pending step.'
        role = 'The coordinator is waiting for an explicit resume.'
        summary = summary or role
    elif status == 'blocked':
        label, action = 'Blocked · Needs attention', 'Review blocker'
        role = 'Work has stopped at a recorded blocker.'
        if state.get('blocked_kind') == 'prerequisite':
            action, consequence = 'Resolve prerequisite', 'Explain the resolved prerequisite before resuming the existing work.'
        elif state.get('blocked_kind') == 'limit':
            extensions = sequence(state.get('extensions'))
            pending = mapping(extensions[-1]) if extensions else {}
            action = 'Review extension' if pending and pending.get('approval') is None else 'Review capacity'
            consequence = 'Review exact cumulative limits. Approval does not resume work automatically.'
    elif status == 'interrupted':
        label, action = 'Interrupted · Needs inspection', 'Inspect interrupted run'
        role = 'Execution completion was not recorded. Inspect before recovery.'
    return {'title': run_title(state, task), 'status_label': label, 'summary': summary or role,
            'summary_source': outcome_source if status in {'accepted', 'awaiting_acceptance'} else 'coordinator',
            'current_activity': role, 'next_action': action, 'consequence': consequence,
            'updated_at': state.get('updated_at', state.get('created_at')),
            'completed_at': mapping(state.get('acceptance')).get('at') if status == 'accepted' else None,
            'verification_summary': verified['summary'],
            'section': section, 'run_id': state.get('run_id')}


def present_task(task, run=None):
    fields = mapping(task.get('fields'))
    if run:
        result = dict(run['presentation'])
        result['title'] = text(fields.get('title'), 160) or result['title']
        return result
    pending = bool(task.get('canonical_run_id'))
    result = {'title': text(fields.get('title'), 160) or 'Saved task',
            'status_label': 'Planning needs inspection' if pending else 'Saved idea',
            'summary': text(task.get('error')) or text(fields.get('problem')),
            'summary_source': 'task', 'current_activity': 'Inspect the saved planning request; it is never replayed automatically.' if pending else 'No agent has started this task.',
            'next_action': 'Inspect planning' if pending else task.get('next_action', 'Plan task'),
            'consequence': 'Inspect the original planning request before recovery.' if pending else ('Review and adopt the project check profile before planning.' if task.get('next_action') == 'Review check profile' else 'Planning asks the product lead for a scope. Engineering waits for your approval.'),
            'updated_at': task.get('updated_at', task.get('created_at')), 'verification_summary': 'No implementation or verification has run for this task.',
            'section': 'needs_decision' if pending else 'up_next', 'run_id': task.get('canonical_run_id')}
    result['guidance'] = {
        'state': result['status_label'], 'owner': 'You',
        'happened': 'A planning request was saved, but its completion needs inspection.' if pending else 'Your task is saved. No agent has started it.',
        'action': result['next_action'], 'target': 'inspect' if pending else 'profile' if result['next_action'] == 'Review check profile' else 'details' if result['next_action'] == 'Add details' else 'plan',
        'consequence': result['consequence'], 'delivery': []}
    return result


def run_guidance(state, presentation, *, live=False, host=None, actions=(), job_active=False):
    """Navigation advice only; execution authority remains in coordinator controls."""
    verified = verification(state, live)
    status = state.get('status')
    guide = {'state': presentation['status_label'], 'owner': 'You',
             'happened': text(state.get('reason')) or 'Saved work needs review before continuing.',
             'action': presentation['next_action'], 'target': 'inspect',
             'consequence': presentation['consequence'], 'delivery': []}
    if status == 'running' and live:
        guide.update(owner='Factory', happened=presentation['current_activity'], action='View activity', target='activity')
    elif status == 'running' or state.get('inflight'):
        guide.update(happened='An execution was saved, but this dashboard cannot confirm a running worker.',
                     action='Inspect saved execution', target='history')
    elif status == 'awaiting_scope':
        guide.update(happened='Planning finished. The proposed scope is waiting for your approval.', target='review')
    elif status == 'awaiting_dependencies':
        guide.update(happened='The scope is approved. Engineering waits for the exact dependency review.', target='dependencies', owner='You')
    elif status == 'awaiting_acceptance':
        passed = verified['checks']['status'] == 'passed' and verified['qa']['status'] == 'passed'
        guide.update(happened='Project checks passed and independent QA approved this candidate.' if passed else
                     'The coordinator requested candidate review. Inspect the recorded verification before accepting.', target='review')
    elif status == 'closed_not_accepted':
        guide.update(state='Closed without acceptance', happened=presentation['summary'], action='Review closure and follow-up', target='closure',
                     consequence='A follow-up saves a separate draft only. It does not reopen this run or restore historical source.')
    elif status == 'accepted' and verified['acceptance']['status'] == 'accepted':
        guide.update(state='Accepted locally', owner='You · choose what comes next',
                     happened='Your acceptance of this exact candidate is recorded.',
                     action='Choose next task', target='project',
                     consequence='Return to the project overview for the next pending decision or saved task. Add a task if the queue is empty.',
                     delivery=[{'label': 'Accepted locally', 'status': 'Recorded', 'at': verified['acceptance']['at']},
                               {'label': 'Git commit', 'status': 'Not tracked by the factory'},
                               {'label': 'Release', 'status': 'Not tracked by the factory'}])
    elif status == 'accepted':
        guide.update(state='Acceptance needs inspection', happened='The saved acceptance does not match the current candidate evidence.',
                     action='Inspect acceptance evidence', target='verification')
    elif status == 'ready':
        guide.update(happened='The saved workflow is ready to continue within its approved scope and limits.', target='review')
    elif status == 'blocked':
        guide['happened'] = text(state.get('reason')) or 'Work stopped at a recorded blocker.'
        if state.get('blocked_kind') == 'limit':
            guide.update(target='review', action='Review extension' if 'approve-extension' in actions else
                         'Resume work' if 'resume' in actions else 'Review capacity')
        elif state.get('blocked_kind') == 'prerequisite':
            guide.update(target='review', action='Review prerequisite')
    elif status == 'interrupted':
        guide.update(happened='Execution completion was not recorded. Recovery requires inspection.', target='history')
    host = mapping(host)
    if host.get('configured') and status == 'blocked' and state.get('blocked_kind') == 'prerequisite':
        progress = mapping(host.get('progress'))
        guide.update(target='host', consequence=presentation['consequence'])
        if host.get('status') == 'running':
            needs_you = progress.get('status') == 'action_required'
            guide.update(owner='You' if needs_you else 'Factory',
                         happened=text(mapping(progress.get('details')).get('last_check')) or text(progress.get('label')) or 'Host verification is collecting evidence.',
                         action='Follow verification step' if needs_you else 'View verification progress')
        elif host.get('can_continue'):
            guide.update(state='Verification passed · QA is next', owner='Factory' if job_active else 'You',
                         happened='The required host observations passed for this candidate.',
                         action='View verification progress' if job_active else 'Continue to QA',
                         consequence='Wait for the current factory job to finish before continuing to QA.' if job_active else
                         'Review the recorded evidence, then continue the independent review using the existing approved role budget.')
        elif host.get('can_run'):
            retry = host.get('status') != 'review'
            guide.update(happened=text(host.get('error')) or text(host.get('summary')) or
                         ('The last verification attempt did not pass.' if retry else 'QA needs host observations before it can finish.'),
                         action='Retry verification' if retry else 'Run verification')
        else:
            guide.update(happened=text(host.get('error')) or 'Verification has not produced usable evidence. Inspect its saved state.',
                         action='Inspect verification')
    return guide


def _completion_order(item):
    """Recorded completion leads history; unknown dates follow without reordering ties."""
    value = item.get('completed_at') or item.get('updated_at')
    if not isinstance(value, str):
        return (0, 0)
    try:
        stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        return (1, stamp.timestamp())
    except (ValueError, OverflowError, OSError):
        return (0, 0)


def project_groups(tasks, unlinked_runs, profile):
    groups = []
    for key, label in [('needs_decision', 'Needs you'), ('in_progress', 'Working now'), ('up_next', 'Up next'), ('done', 'Completed'), ('closed', 'Closed without acceptance')]:
        items = []
        if key == 'needs_decision' and profile and (not profile.get('fresh') or not profile.get('approval')):
            items.append({'kind': 'profile', 'id': 'profile', 'title': 'Review project check profile', 'status_label': 'Review required',
                          'summary': text(profile.get('error')) or 'Choose the checks and limits used when planning new tasks.',
                          'next_action': 'Review profile', 'consequence': 'Adoption enables planning new tasks; it does not start an agent.',
                          'current_activity': '', 'updated_at': None, 'run_id': None, 'verification_summary': ''})
        for task in tasks:
            if task['presentation']['section'] == key:
                items.append(dict(task['presentation'], kind='task', id=task['id']))
        for run in unlinked_runs:
            if mapping(run.get('presentation')).get('section') == key:
                items.append(dict(run['presentation'], kind='run', id=run['id']))
        if key in {'done', 'closed'}:
            items.sort(key=_completion_order, reverse=True)
        if key == 'closed' and not items:
            continue
        groups.append({'id': key, 'label': label, 'items': items})
    recommendation = None
    reasons = {'needs_decision': 'Resolve pending attention before starting more work.',
               'in_progress': 'The factory is working. Follow its activity; no new task needs to start.',
               'up_next': 'This is the first saved task by your priority, then creation order.'}
    for group in groups[:3]:
        if group['items']:
            item = group['items'][0]
            recommendation = {'kind': item['kind'], 'id': item['id'], 'run_id': item.get('run_id'),
                              'title': item['title'], 'action': item['next_action'], 'reason': reasons[group['id']],
                              'consequence': item.get('consequence', ''),
                              'owner': mapping(item.get('guidance')).get('owner') or ('Factory' if group['id'] == 'in_progress' else 'You')}
            break
    return {'groups': groups, 'recommendation': recommendation or {
        'kind': 'add_task', 'id': 'new', 'title': 'Choose the next improvement', 'action': 'Add task', 'owner': 'You',
        'reason': 'No pending decisions, active work or saved tasks remain in this project.',
        'consequence': 'Save a problem and desired outcome. Saving starts no agents; planning is a separate action.'}}
