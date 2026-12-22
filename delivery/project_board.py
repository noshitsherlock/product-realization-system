"""Read-only lifecycle board; attention is independent of execution stage."""
from __future__ import annotations

COLUMNS = [('backlog', 'Backlog'), ('planning', 'Planning'), ('building', 'Building'),
           ('verification', 'Verification'), ('accepted', 'Accepted')]


def project_board(tasks, runs, profile=None):
    by_id = {run['id']: run for run in runs}
    linked = {run_id for task in tasks for run_id in task.get('run_ids', [])}
    items, closed = [], []
    sources = [('task', task, by_id.get(task.get('canonical_run_id'))) for task in tasks]
    sources += [('run', run, run) for run in runs if run['id'] not in linked]
    for kind, source, run in sources:
        presentation = source.get('presentation') or {}
        run = run or {}
        fields = source.get('fields') or {}
        status, phase = run.get('status'), run.get('phase')
        section = presentation.get('section') or source.get('section')
        has_run = bool(run or source.get('canonical_run_id') or source.get('planning'))
        if section == 'done':
            stage = 'accepted'
        elif not has_run:
            stage = 'backlog'
        elif phase in {'lead', 'planning'} or status in {'awaiting_scope', 'awaiting_dependencies'}:
            stage = 'planning'
        elif phase == 'engineer':
            stage = 'building'
        else:
            stage = 'verification' if phase in {'checks', 'qa', 'handoff'} or status in {'awaiting_acceptance', 'accepted'} else 'planning'
        attention = stage not in {'backlog', 'accepted'} and section != 'in_progress'
        if status == 'running' and not run.get('activity', {}).get('current', {}).get('live'):
            attention = True
        automatic = run.get('automatic_continuation') or {}
        auto_active = automatic.get('status') in {'reserved', 'dispatching', 'running', 'pause_requested'}
        if auto_active:
            attention = False
        action = presentation.get('next_action') or source.get('next_action') or 'Open task'
        if source.get('capture') and stage == 'backlog':
            action = 'Add details'
        owner = 'You' if attention or stage in {'backlog', 'accepted'} else 'Factory'
        activity = presentation.get('current_activity') or presentation.get('status_label') or source.get('reason') or 'Saved for later.'
        if auto_active:
            activity = (automatic.get('journal') or {}).get('current_step') or 'The factory is continuing reviewed work.'
            action = 'View activity'
        if stage == 'backlog':
            activity = 'Add a problem and desired outcome when you are ready.' if source.get('capture') else 'Ready to plan when you choose.'
        if stage == 'accepted':
            activity = 'Accepted locally. GitHub and deployment are separate.'
        card = {'id': source['id'], 'kind': kind, 'run_id': source.get('canonical_run_id') or source.get('run_id') or run.get('id'),
                'title': fields.get('title') or presentation.get('title') or source.get('title') or 'Saved work',
                'stage': stage, 'stage_label': dict(COLUMNS)[stage], 'needs_attention': attention,
                'owner': owner, 'action': action, 'activity': str(activity)[:220],
                'status': presentation.get('status_label') or status or 'Saved idea',
                'priority': fields.get('priority', 'normal'), 'revision': source.get('revision'),
                'completed_at': presentation.get('completed_at') or (run.get('acceptance') or {}).get('at'),
                'updated_at': source.get('updated_at') or presentation.get('updated_at'),
                'can_prioritize': kind == 'task' and not has_run}
        if section == 'closed' or status == 'closed_not_accepted':
            card.update(needs_attention=False, owner='You', action='View closure', activity='Closed without acceptance. Original evidence is kept.')
            closed.append(card)
        else:
            items.append(card)
    columns = [{'id': key, 'label': label, 'items': [item for item in items if item['stage'] == key]} for key, label in COLUMNS]
    from delivery.project_overview import _completion_order
    columns[-1]['items'].sort(key=_completion_order, reverse=True)
    return {'columns': columns, 'attention_count': sum(item['needs_attention'] for item in items),
            'closed': closed, 'profile_needed': bool((profile or any(item['stage'] == 'backlog' for item in items)) and (not profile or not profile.get('fresh') or not profile.get('approval')))}
