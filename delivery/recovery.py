"""One read-only next step, derived after the dashboard's guarded view models.

This describes persisted work; it neither grants authority nor starts an action.
"""
from __future__ import annotations


def _step(identity, label, target, reason, effect, enabled=True):
    return {'id': identity, 'label': label, 'target': target, 'reason': reason,
            'effect': effect, 'enabled': bool(enabled)}


def recovery_view(run):
    presentation = run.get('presentation') or {}
    guidance = presentation.get('guidance') or {}
    status = run.get('status')
    closure = run.get('run_closure') or {}
    disposition = run.get('qa_disposition') or {}
    handoff = run.get('accepted_handoff') or {}
    github = handoff.get('github') or {}
    accepted = bool(handoff.get('accepted'))
    committed = bool(handoff.get('commit')) and handoff.get('status') in {'committed', 'complete', 'matches_head'}
    pushed = github.get('status') in {'published', 'branch_published', 'complete'}
    historical = handoff.get('status') == 'historical'
    delivery = {
        'accepted': {'label': 'Accepted', 'status': 'recorded' if accepted else 'not_recorded',
                     'detail': 'Acceptance is recorded for this candidate.' if accepted else 'This candidate has not been accepted.'},
        'commit': {'label': 'Committed', 'status': 'recorded' if committed else 'historical' if historical else 'not_recorded',
                   'detail': 'A matching local commit is recorded.' if committed else 'A previous commit remains historical.' if historical else 'No matching local commit is recorded.'},
        'push': {'label': 'Pushed', 'status': 'recorded' if pushed else 'not_recorded',
                 'detail': 'The reviewed GitHub handoff records publication.' if pushed else 'No matching GitHub publication is recorded.'},
        'deployed': {'label': 'Deployed', 'status': 'not_recorded',
                     'detail': 'This run has no verified deployment receipt. Acceptance or a push does not establish deployment.'},
    }
    recorded_checks = bool((run.get('handoff') or {}).get('checks'))
    for key in ('verification_task', 'browser_verification'):
        evidence = run.get(key) or {}
        recorded_checks = recorded_checks or bool(evidence.get('receipt_hash') or evidence.get('receipt') or evidence.get('report'))
    saved = [
        {'label': 'Work and history', 'status': 'retained',
         'detail': 'Source and previous decisions remain available. Recovery does not erase the run history.'},
        {'label': 'Verification records', 'status': 'retained' if recorded_checks else 'not_recorded',
         'detail': 'Saved checks are kept. Their candidate binding is validated before they are reused.' if recorded_checks else 'No verification results have been recorded for this run yet.'},
    ]
    if (run.get('event_observations') or {}).get('receipt_hash'):
        saved.append({'label': 'Your observations', 'status': 'retained',
                      'detail': 'Recorded observations stay in history. A changed version requires an explicit new observation.'})
    if disposition.get('findings') or (run.get('qa_recovery') or {}).get('available'):
        saved.append({'label': 'QA findings', 'status': 'retained',
                      'detail': 'The original findings remain visible, including any explicitly reviewed limitation.'})
    next_step = _step('current-action', guidance.get('action') or presentation.get('next_action') or 'Review this run',
                      guidance.get('target') or 'activity', guidance.get('happened') or run.get('reason') or 'Review the latest saved state.',
                      guidance.get('consequence') or 'Review the next step before continuing.')
    result = {'visible': status in {'blocked', 'closed', 'retired', 'accepted'} or bool(disposition.get('available')),
              'state': status or 'unknown', 'headline': guidance.get('state') or presentation.get('status_label') or 'Review this run',
              'why': guidance.get('happened') or run.get('reason') or run.get('summary') or 'The current progress is saved.',
              'saved': saved, 'next': next_step, 'alternatives': [], 'delivery': delivery}
    current_activity = (run.get('activity') or {}).get('current') or {}
    interruption = run.get('interruption_recovery') or {}
    if interruption.get('available'):
        result.update(visible=True, state='interrupted', headline='Review interrupted work',
                      why=interruption.get('reason') or 'The previous worker did not record completion.')
        result['next'] = _step('recover-interrupted', 'Review interrupted work', 'interruption-recovery',
                              result['why'], interruption.get('effect'), interruption.get('can_recover'))
        return result
    if (current_activity.get('live') and current_activity.get('role') == 'host_verification'
            and guidance.get('owner') == 'You' and guidance.get('target') == 'host'):
        # A guided helper may be live precisely because it is waiting for the
        # user's native step. Keep that actionable host guidance ahead of logs.
        result['visible'] = True
        return result
    active = ((run.get('activity') or {}).get('current') or {}).get('live') or status in {'running', 'executing'}
    if active:
        current = (run.get('activity') or {}).get('current') or {}
        result['visible'] = True
        if current.get('provider_wait'):
            result.update(state='waiting_for_ai', headline='Waiting for AI capacity',
                          why='The selected AI reported capacity pressure and is retrying the same role request. No new tool work has been observed since the notice.')
        else:
            result.update(state='working', headline=current.get('label') or result['headline'])
        result['next'] = _step('follow-work', 'View activity', 'activity',
                               'The current request is still active; no new decision is required yet.',
                               'Opens live activity only. This starts no AI request and changes no allowance or run state.')
        return result
    native = run.get('gui_filter_verification') or {}
    if native.get('supported') and status not in {'accepted', 'awaiting_acceptance', 'closed_not_accepted', 'closed', 'retired'}:
        host = run.get('verification_task') or {}
        stage = native.get('status')
        headline, label, target = 'Review the GUI source repair', 'Review source repair', 'gui-filter-verification'
        why = native.get('reason') or 'QA recorded source findings and missing GUI observations. Repair and verification are separate reviewed steps.'
        if stage in {'capacity_needed', 'capacity_review'}:
            headline, label = 'Review one repair and final QA', 'Review the exact repair allowance'
        elif stage == 'repair_running':
            headline, label, target = 'Repairing source and running checks', 'View activity', 'activity'
        elif stage == 'repair_blocked':
            headline, label = 'The source repair needs attention', 'Inspect the repair result'
        elif stage in {'verification', 'verification_review'}:
            headline, label = 'Prepare automatic GUI verification', 'Review automatic verification'
        elif stage == 'registered':
            target = 'host'
            if host.get('can_continue') or native.get('ready_for_qa'):
                headline, label = 'Automatic verification passed', 'Review results and send to QA'
                why = 'The exact current candidate has a passing automatic GUI observation report. Independent QA remains a separate decision.'
            else:
                headline, label = 'Ready for automatic GUI verification', 'Run verification'
                why = 'The reviewed helper uses isolated preferences and a controlled inventory. No manual app interaction is needed.'
        result.update(visible=True, state='gui_filter_verification', headline=headline, why=why)
        result['next'] = _step('gui-filter-verification', label, target, why,
            'Opens the exact review. Source repair, verification, independent QA and acceptance each keep their own guarded action.')
        return result
    planning = run.get('planning_retry') or {}
    if planning.get('available'):
        result.update(visible=True, state='planning_retry', headline='Planning stopped before a proposal was ready', why=planning['reason'])
        result['next'] = _step('planning-retry', 'Review a fresh planning request', 'planning-retry',
                               'The previous call failed without changing source. Its output has not been adopted.', planning['effect'])
        return result
    prerequisite = run.get('check_prerequisites') or {}
    if prerequisite.get('available'):
        restored = prerequisite.get('status') == 'restored'
        active_action = prerequisite.get('active_action')
        if active_action:
            headline = {'prepare-check-prerequisites':'Preparing dependency review',
                        'restore-check-prerequisites':'Downloading locked dependencies',
                        'retry-prerequisite-checks':'Running approved checks'}.get(active_action, 'Dependency recovery is working')
            result.update(visible=True, state='check_prerequisite_working', headline=headline,
                          why='The requested operation is running. No AI step or repair round is being used; wait for its recorded result.')
            result['next'] = _step('check-prerequisites', 'View dependency recovery progress', 'check-prerequisites',
                                  result['why'], 'Opens progress only. It does not repeat the operation.')
            return result
        result.update(visible=True, state='check_prerequisite', headline='Dependencies downloaded · retry checks' if restored else 'A build dependency is missing',
                      why=prerequisite.get('reason') or 'The offline checks could not find a locked dependency. Your code and previous work are saved.')
        result['next'] = _step('check-prerequisites', 'Retry approved checks' if restored else 'Review missing dependencies',
                              'check-prerequisites', result['why'],
                              'Review the dependency download and retry the unchanged approved checks separately. This uses no AI step or repair round; QA remains separate.')
        if closure.get('can_close') or closure.get('can_retire'):
            result['alternatives'].append(_step('stop', 'Stop and retain this work', 'closure',
                'You can stop instead of restoring the dependency cache.', 'Close without acceptance and retain the saved work and history.'))
        return result
    if status in {'closed', 'retired'}:
        result.update(state='closed_unaccepted', headline='Stopped without acceptance',
                      why='This run is closed. Its candidate, findings, observations and closure reason remain historical.')
        result['next'] = _step('followup', 'Open follow-up task' if closure.get('followup') else 'Review follow-up work',
                               'closure', 'Continuing requires separately reviewed work.',
                               'A follow-up does not reopen or accept this closed run.')
        return result
    browser = run.get('browser_verification') or {}
    host = run.get('verification_task') or {}
    qa_recovery = run.get('qa_recovery') or {}
    needs = run.get('verification_needs') or {}
    qa_ready = run.get('qa_review_readiness') or {}
    if qa_ready.get('ready') and any(action in run.get('actions', []) for action in ('extend', 'approve-extension', 'resume')):
        allowance = 'extend' in run['actions'] or 'approve-extension' in run['actions']
        result.update(visible=True, state='qa_allowance' if allowance else 'qa_ready',
                      headline='Review allowance for one QA check' if allowance else 'Send the new observations to independent QA',
                      why=qa_ready['reason'])
        result['next'] = _step('qa-evidence-capacity' if allowance else 'qa-evidence-review',
                              'Approve the exact QA allowance' if 'approve-extension' in run['actions'] else 'Prepare QA allowance review' if allowance else 'Continue to independent QA',
                              'review', result['why'],
                              'Preparing or approving allowance starts no AI work. Continue to QA remains a separate explicit action.' if allowance else 'Requests one independent QA review within the approved allowance. This does not accept the candidate.')
        return result
    verified_browser_ready = (status == 'blocked' and run.get('phase') == 'qa'
        and browser.get('available') and host.get('can_continue')
        and not (run.get('quiz_verification') or {}).get('supported')
        and not (run.get('guided_verification') or {}).get('supported')
        and not (run.get('guided_verification') or {}).get('enabled')
        and not any(word in str(host.get('mode') or host.get('interaction_mode') or '').lower() for word in ('native', 'guided'))
        and not qa_recovery.get('failed_criteria') and qa_recovery.get('stage') not in {'repair', 'capacity'})
    if verified_browser_ready:
        used = (run.get('budgets') or {}).get('consumed', {}).get('max_invocations')
        allowed = (run.get('budgets') or {}).get('effective', {}).get('max_invocations')
        exhausted = type(used) is int and type(allowed) is int and used >= allowed
        result.update(visible=True, state='verification_ready', headline='Browser verification passed',
                      why='The current candidate has a verified passing browser receipt. Independent QA must still assess every criterion and the available source evidence.')
        result['next'] = _step('continue-verified', 'Record result; review QA capacity' if exhausted else 'Continue to QA', 'host', result['why'],
                              'Records the passing result and pauses for a separate QA allowance review; no extra AI call or allowance increase occurs.' if exhausted else
                              'Uses the existing verification control to request independent QA within the approved allowance. This does not accept or publish the candidate.')
        return result
    generic_browser_needed = (status == 'blocked' and run.get('phase') == 'qa'
        and bool(needs.get('missing')) and browser.get('available')
        and not (run.get('quiz_verification') or {}).get('supported')
        and not (run.get('guided_verification') or {}).get('supported')
        and not (run.get('guided_verification') or {}).get('enabled')
        and not any(word in str(host.get('mode') or host.get('interaction_mode') or '').lower() for word in ('native', 'guided'))
        and not qa_recovery.get('failed_criteria') and qa_recovery.get('stage') not in {'repair', 'capacity'}
        and not host.get('can_continue') and not host.get('can_record') and host.get('status') != 'recorded')
    if generic_browser_needed:
        action = None
        if browser.get('can_review') or browser.get('can_rebind'):
            action = ('Review browser verification',
                      'A supported browser plan is ready to review for this application.',
                      'Reviewing and running the proposed browser checks uses no AI call. A passing receipt supplies evidence for the separate QA decision; it does not accept the candidate.')
        elif browser.get('can_prepare'):
            action = ('Prepare browser verification',
                      'A browser plan has not been prepared for the missing observations.',
                      'Preparing a plan uses one approved planning step. You then review and run the actual browser check without an AI call; continuing to QA remains separate.')
        elif browser.get('can_review_failure'):
            action = ('Review the observed browser failure',
                      'The recorded browser check needs an explicit recovery decision.',
                      'Review the actual failure and any proposed next check. No failed assertion is waived by opening this review.')
        if action:
            label, why, effect = action
            result.update(visible=True, state='browser_evidence', headline='Collect the missing browser observations', why=why)
            result['next'] = _step('browser-evidence', label, 'browser', why, effect)
            if closure.get('can_close') or closure.get('can_retire'):
                result['alternatives'].append(_step('stop', 'Stop and retain this work', 'closure',
                    'You can stop instead of collecting more evidence.',
                    'Records closure without acceptance and preserves the existing source and evidence.'))
            return result
    if disposition.get('available') and disposition.get('status') in {'capacity', 'review', 'review_ready', 'awaiting_qa'}:
        result['visible'] = True
        stage = disposition['status']
        if stage == 'capacity' and (disposition.get('can_prepare_capacity') or disposition.get('can_approve_capacity')):
            result.update(state='qa_allowance', headline='One independent QA check needs review',
                          why='The software criteria have passing evidence. Reviewing the remaining low findings requires one fresh independent QA check, and none is left in the current allowance.')
            result['next'] = _step('qa-disposition-capacity', 'Review the QA allowance', 'qa-disposition',
                                   'The next check has no remaining approved allowance.',
                                   'Review exactly one extra QA step. Repair rounds, findings and acceptance stay unchanged.')
        elif stage in {'review', 'review_ready'}:
            result.update(state='low_findings_review', headline='Review the remaining low findings',
                          why='All software criteria have passing evidence. Low findings remain present and need an explicit decision before QA can check the candidate again.')
            result['next'] = _step('qa-disposition', 'Review known limitations', 'qa-disposition',
                                   'Each finding needs its own technical reason and your exact review.',
                                   'Recording a limitation keeps it visible and enables fresh independent QA. It does not fix the issue or accept the candidate.')
        elif stage == 'awaiting_qa':
            result.update(state='qa_ready', headline='Ready for independent QA',
                          why='The exact known limitations are recorded for this unchanged candidate. Independent QA has not yet confirmed the resulting candidate.')
            result['next'] = _step('continue-qa', 'Continue to QA', 'review',
                                   'The reviewed decision is saved; no prerequisite explanation is needed.',
                                   'Runs one independent QA check using the approved allowance. Candidate acceptance remains separate.',
                                   'resume' in run.get('actions', []))
        else:
            result.update(state='exhausted', headline='This run needs a follow-up decision',
                          why=disposition.get('reason') or 'No further QA step is available within the absolute allowance.')
            result['next'] = _step('close-unaccepted', 'Review how to stop this run', 'closure',
                                   'The current run cannot spend another AI step.',
                                   'Close without acceptance and retain the evidence for separately reviewed follow-up work.',
                                   closure.get('can_close') or closure.get('can_retire'))
        if (run.get('selected_low_repair') or {}).get('available') or (run.get('qa_recovery') or {}).get('can_repair'):
            result['alternatives'].append(_step('repair', 'Review a repair instead', 'qa-recovery',
                                                'Choose this if the remaining issue should be changed rather than deferred.',
                                                'Repair needs its own scope, allowance, verification and independent QA.'))
    elif closure.get('exhausted') or closure.get('absolute_ceiling'):
        result.update(visible=True, state='exhausted', headline='The run has reached its allowance',
                      why=closure.get('reason') or 'No further automated work is approved for the current run.')
        result['next'] = _step('run-limit', 'Review the stopped run', 'closure',
                               'A failed or exhausted run is not an accepted candidate.',
                               'Review any permitted allowance or close without acceptance and save follow-up work.')
    if status == 'blocked' and (closure.get('can_close') or closure.get('can_retire')) and result['next']['target'] != 'closure':
        result['alternatives'].append(_step('stop', 'Stop and retain this work', 'closure',
                                            'You can stop instead of continuing this run.',
                                            'Records an honest closure without acceptance; source and evidence remain available.'))
    return result


def apply_recovery(run):
    """Keep the existing guidance card and the API's final projection consistent."""
    result = recovery_view(run)
    run['recovery'] = result
    if result['visible'] and (result['next']['enabled'] or result['state'] == 'interrupted'):
        presentation = run.setdefault('presentation', {})
        presentation.update(status_label=result['headline'], current_activity=result['why'], next_action=result['next']['label'])
        if result['state'] == 'interrupted':
            presentation['section'] = 'needs_decision'
            presentation.setdefault('guidance', {})['owner'] = 'You'
        presentation.setdefault('guidance', {}).update(state=result['headline'], happened=result['why'],
            action=result['next']['label'], target=result['next']['target'], consequence=result['next']['effect'])
    return result
