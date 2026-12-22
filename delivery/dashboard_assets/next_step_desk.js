"use strict";
// Presentation only. Every control remains owned by its original renderer and API.
const nextStepModes = new Map();
function defaultNextStepMode() { try { return localStorage.getItem('delivery.taskDetailView') === 'full' ? 'full' : 'focus'; } catch { return 'focus'; } }
function nextStepKey(run) { return `${state.project}/${run.id}`; }
function nextStepFocusIsActive() { return Boolean(state.refs?.nextStepDesk?.focused); }
function buildNextStepDesk() {
  const modeBar = node('div', 'next-step-mode');
  const mode = node('button', 'button button-quiet', 'Full details'); mode.type = 'button'; mode.setAttribute('aria-pressed', 'false');
  const modeHint = node('span', '', 'One step at a time'); modeBar.append(modeHint, mode);
  const panel = node('section', 'next-step-desk'); panel.setAttribute('aria-label', 'Current next step');
  const heading = node('h3', '', 'Do this next'); heading.tabIndex = -1;
  const title = node('p', 'next-step-title'), instruction = node('p', 'next-step-instruction'); instruction.setAttribute('role','status'); instruction.setAttribute('aria-live','polite');
  const result = node('details', 'next-step-result'); const resultSummary = node('summary', '', 'Read the QA result'); const resultText = node('p','body-text');
  const resultCriteria = node('ul', 'next-step-criteria'); result.append(resultSummary,resultText,resultCriteria);
  const fallback = node('p', 'next-step-fallback'); fallback.hidden = true;
  panel.append(heading,title,instruction,result,fallback);
  const refs = {panel, heading, title, instruction, result, resultSummary, resultText, resultCriteria, fallback, modeBar, mode, modeHint, focused:false, run:null, owner:null, key:null};
  mode.addEventListener('click', () => {
    if (!refs.run || !refs.owner) return;
    const mode = refs.focused ? 'full' : 'focus';nextStepModes.set(nextStepKey(refs.run), mode);try{localStorage.setItem('delivery.taskDetailView',mode);}catch{}
    renderNextStepDesk(refs, refs.run, refs.owner);
    refs.owner.tabs.select('overview');
    if (refs.focused) refs.heading.focus({preventScroll:true});
  });
  return refs;
}
function deskAvailable(element, overview) {
  if (!element || element.hidden || !overview.contains(element)) return false;
  for (let parent=element.parentElement; parent && parent!==overview; parent=parent.parentElement) if (parent.hidden) return false;
  return true;
}
function deskPlan(run, refs) {
  const target = run.recovery?.next?.target || run.presentation?.guidance?.target;
  const overview=refs.tabs.panels.overview, nodes=[];
  const keep=(...values)=>nodes.push(...values.filter(element=>deskAvailable(element,overview)));
  const whole=component=>keep(component?.panel);
  const host=run.verification_task||{}, progress=host.progress||{};
  const hostInteraction=Boolean(host.can_capture||host.can_next||progress.can_capture||progress.can_next);
  const requested=typeof pendingActionForRun==='function' && pendingActionForRun(run);
  const job=state.job, running=Boolean(job?.status==='running'&&job.project_id===state.project&&job.run_id===run.id);
  const observed=run.activity?.current;
  const live=Boolean(observed?.live&&['running','waiting'].includes(observed.status));
  let title='', instruction='', kind='action';
  if (run.interruption_recovery?.available) {
    whole(refs.interruptionRecovery);title=run.interruption_recovery.can_recover?'Recover this interrupted attempt':'Check the interrupted attempt';
    instruction=run.interruption_recovery.can_recover?'The old process is stopped and source is unchanged. Read the verified facts and effects, then confirm below. A note is optional. Recovery starts no AI; the next planning or scope decision remains separate.':run.interruption_recovery.reason;
  } else if (typeof guidedTestingVisible==='function'&&guidedTestingVisible(run)&&run.status!=='accepted') {
    whole(refs.guided); title=run.presentation?.guidance?.state||'Complete the current test step';
    instruction='Use the highlighted stage below. Its fields and action stay together; the next stage becomes available when its requirements are met.';
  } else if ((requested||running||live||run.status==='running')&&!hostInteraction) {
    kind='working'; title=requested?'Sending your request':observed?.label||'The factory is working';
    instruction=requested?'Wait for the factory to acknowledge your request. No extra click is needed.':'Nothing to fill in or click. Your next required step will appear here when the current operation finishes.';
    if(run.automatic_continuation?.can_pause||run.automatic_continuation?.status==='pause_requested') {
      const a=refs.automatic;keep(a.pause,a.pauseHint,a.reason,a.error);
    } else if(deskAvailable(refs.hostCheck?.panel,overview)&&host.status==='running') {
      const h=refs.hostCheck;keep(h.status,h.feedback,h.instruction,h.error);keep(...h.controls.querySelectorAll('[data-host-action="cancel"]'));
    }
  } else if(run.automatic_continuation?.can_start&&deskAvailable(refs.automatic?.panel,overview)) {
    const a=refs.automatic;keep(a.steps,a.details,a.form,a.error);
    title='Review the approved steps, then start';instruction='Read the exact sequence and limits below. Enter your name, confirm these steps and choose Run approved steps automatically. It stops for any new decision.';
  } else if(run.status==='awaiting_scope') {
    title=run.verification_planning?.enabled&&!run.verification_planning.approval_allowed?'Change the verification plan before building':'Review the plan, then approve the work';
    instruction=run.verification_planning?.enabled?'Review what will be built, how each criterion will be checked and what you will need. Approve only after resolving verification gaps.':'Read the scope and acceptance criteria, then confirm the decision with your name below.';
    const revision=refs.scopeRevision?.request;
    if(deskAvailable(revision,overview)&&revision.open){
      title='Request changes to this plan';
      instruction='Explain what should change below, then request a revised scope. This uses one approved planning reply; you will review the new plan before any building starts.';
    }
    keep(refs.scope,refs.criteria,refs.verificationPlanning?.panel,refs.form,revision);
  } else if(run.status==='awaiting_acceptance') {
    title='Review the result, then accept this version';
    instruction='Read the QA result, then confirm this version with your name below.';
    keep(refs.form);
  } else if(target==='check-prerequisites'&&deskAvailable(refs.checkPrerequisites?.panel,overview)) {
    const c=refs.checkPrerequisites,v=run.check_prerequisites||{};
    keep(c.reason,c.effects,c.status,c.error,c.details);
    if(v.can_prepare){ title='Review the missing build dependencies';instruction='Choose Review missing dependencies. This prepares the exact download review; it starts no download or AI work.';keep(c.prepare); }
    else if(v.can_restore&&v.review&&v.status!=='restored'){title='Approve and download these dependencies';instruction='Read the download review, enter your name and confirm its effects, then choose Download reviewed dependencies. Checks run separately afterward.';keep(c.actor.parentElement,c.consentLabel,c.download);}
    else if(v.can_retry){title='Run the approved checks again';instruction='Enter your name, then choose Retry approved checks. This uses the same checks and no AI step.';keep(c.actor.parentElement,c.retryHelp,c.retry);}
    else {title='Inspect this dependency recovery';instruction=v.reason||'Read the saved result below before choosing another recovery action.';whole(c);}
  } else if(target==='gui-filter-verification'&&deskAvailable(refs.guiFilterVerification?.panel,overview)) {
    const v=run.gui_filter_verification||{};whole(refs.guiFilterVerification);
    title=v.can_prepare_capacity?'Review the repair allowance':v.can_approve_capacity?'Approve the exact repair allowance':v.can_request_repair?'Start the reviewed source repair':v.can_prepare_verification?'Prepare the automatic verification review':v.can_register_verification?'Register the reviewed verification':'Inspect the current GUI verification';
    instruction=v.can_approve_capacity||v.can_request_repair||v.can_register_verification?'Read the review below, enter your name and confirm the exact decision. Then use the action directly beneath those fields.':'Use the action below. The next required decision will replace it here after the result is saved.';
  } else if(target==='planning-retry'&&deskAvailable(refs.planningRetry?.panel,overview)) {
    whole(refs.planningRetry);title='Retry this interrupted planning attempt';instruction='Read what will be retried, enter your name and confirm. Retrying uses one existing approved AI step.';
  } else if(target==='qa-disposition'&&deskAvailable(refs.qaDisposition?.panel,overview)) {
    const d=refs.qaDisposition,v=run.qa_disposition||{};keep(d.panel.querySelector('h3'),d.why,d.status,d.error,d.identity.parentElement);
    if(v.can_prepare_capacity||v.can_approve_capacity){title='Review the allowance for one QA check';instruction='Review the existing allowance below. Preparing a review starts no work; approval and QA remain separate decisions.';keep(d.actorLabel,d.capacity);}
    else if(v.can_approve){title='Confirm this exact limitation review';instruction='Read the saved reasons, enter your name and confirm this version-specific decision. Independent QA remains required.';keep(d.actorLabel,d.review);}
    else if(v.can_prepare){title='Explain the recorded limitation';instruction='Enter your name and a reason for each finding below, then prepare the exact review. Nothing is accepted by preparing it.';keep(d.actorLabel,d.form);}
    else {title='Continue after the saved review';instruction=v.reason||'Review the current decision before continuing.';whole(d);}
  } else if(target==='host'&&deskAvailable(refs.hostCheck?.panel,overview)) {
    const h=refs.hostCheck;keep(h.feedback);if(!host.can_continue)keep(h.instruction);if(host.can_run||!host.can_continue&&host.can_record)keep(h.actorLabel);keep(h.error);
    const primary=host.can_continue?'continue-verified':host.can_run?'verify':host.can_next||progress.can_next?'next':host.can_capture||progress.can_capture?'capture':host.can_record?'record-verification':null;
    const buttons=[...h.controls.querySelectorAll('button')];
    if(primary) keep(...buttons.filter(button=>button.dataset.hostAction===primary));
    else keep(h.controls);
    keep(h.effects,h.help,h.details);
    // Cancellation remains available for an already active helper.
    if(host.can_cancel||progress.can_cancel)keep(...buttons.filter(button=>/cancel/i.test(button.textContent)));
    if(host.can_continue){const exhausted=Number.isInteger(run.budgets?.consumed?.max_invocations)&&run.budgets.consumed.max_invocations>=run.budgets.effective.max_invocations;title=exhausted?'Record this result, then review one more QA step':'Send this verified version to QA';instruction=exhausted?'The verification passed, and all approved AI steps are used. Choose Record result; review QA capacity to save this evidence and open the separate allowance review. No extra AI work starts from that action.':'The configured verification passed. Choose Continue to QA for an independent review within the existing allowance. Saved observations remain available under Changes & verification.';}
    else if(host.can_run){title='Run the reviewed verification';instruction='Review the effects below, enter your name and choose Run verification. The results and next action will appear in this same place.';}
    else if(hostInteraction){title='Complete this verification step';instruction=progress.instructions||progress.instruction||'Follow the instruction below, then check this step. The next step will appear here.';}
    else if(host.can_record){title='Record the passing observations';instruction='Enter your name and record the evidence. QA stays paused until its separate requirements are satisfied.';}
    else{title='Inspect the verification result';instruction=host.error||'Read the recorded result below. No new verification or QA is started by viewing it.';}
    if((host.can_run||host.can_continue)&&run.automatic_continuation?.can_prepare){if(run.automatic_continuation.status==='paused')keep(refs.automatic?.reason);keep(refs.automatic?.prepare,refs.automatic?.error);}
  } else if(target==='browser'&&deskAvailable(refs.browserCheck?.panel,overview)) {
    whole(refs.browserCheck);title=run.browser_verification?.can_review?'Review and run the browser checks':run.browser_verification?.can_prepare?'Prepare the browser verification plan':'Review the browser verification result';instruction='Use the current review and action below. Planning, running checks and independent QA keep their existing separate decisions.';
  } else if(target==='dependencies'||run.status==='awaiting_dependencies') {
    whole(refs.dependencies);title=run.dependency_update?.can_resume?'Continue with the reviewed packages':'Review the packages this task needs';instruction='Complete the version or installation review below. Preparation, installation and resuming work remain distinct actions, shown here in order.';
  } else if(target==='qa-recovery'&&deskAvailable(refs.qaRecovery?.panel,overview)) {
    const q=refs.qaRecovery,v=run.qa_recovery||{};keep(q.status,q.error,q.actor.parentElement);
    const step=typeof qaRecoveryNextStep==='function'?qaRecoveryNextStep(run):'recovery';
    if(v.can_prepare_capacity||v.can_approve_capacity){title='Review the work allowance';instruction='Use the allowance review below. Its approval starts no repair or QA work.';keep(q.capacity);}
    else if(v.can_repair){title='Repair the recorded source findings';instruction='Read the findings below, enter your name and request the reviewed repair. Missing evidence remains required.';keep(q.repair);}
    else if(step==='stop-preview-for-checks'){title='Stop the test app before checking this version';instruction='Stop only the owned test session below, then the approved technical checks can run.';keep(q.stopForChecks,q.machineHint);}
    else if(step==='technical-checks'){title='Run the technical verification';instruction='Use the technical-check action below. Its result will show the next required step here.';keep(q.machine);}
    else if(step==='preview'){title='Open this version for testing';instruction='Start the app below, then open its displayed link. Return here for the next required observation.';whole(q.preview);}
    else if(step==='phone'){title='Set up phone testing';instruction='Read and enable the exact temporary phone-access review below.';keep(q.preview.phone);}
    else if(step==='event'){title='Record what you observed';instruction='Complete the pending observation below using only what you actually tested.';keep(q.manual);}
    else {title='Review the remaining QA requirement';instruction=v.reason||'The current required review is shown below.';whole(q);}
  } else if(target==='evidence'&&deskAvailable(refs.evidence?.panel,overview)) {
    whole(refs.evidence);title='Resolve the missing verification setup';instruction='Read the specific missing capability below. Downloading its setup request does not verify the app or start QA.';
  } else if(target==='closure') {
    whole(refs.closure);title='Review how to close this run';instruction='Read the preserved result and closure decision below. Closing without acceptance does not mark the software passed.';
  } else if(run.status==='accepted'||target==='handoff') {
    title='Accepted locally';instruction='You are done with this task. Use Back to board to choose the next task. Full details contains optional app testing, commit and GitHub tools. Acceptance has not published or deployed the app.';kind='complete';
  } else if(target==='project') {
    title='Choose the next task from your board';instruction='Use Back to board above. This task starts no further work by itself.';kind='complete';
  } else if(deskAvailable(refs.form,overview)&&refs.form.querySelector('form')) {
    if(run.extension)keep(refs.extension);keep(refs.form);
    if(run.qa_review_readiness?.ready){title=run.actions?.includes('approve-extension')?'Approve the exact QA allowance':run.actions?.includes('extend')?'Review allowance for one QA check':'Send the new observations to independent QA';instruction=run.actions?.includes('approve-extension')?'Read the exact proposed total and unchanged repair allowance, then approve with your name. Approval starts no AI; continuing to QA remains separate.':run.actions?.includes('extend')?'The current verification has genuinely new observations. Review the suggested one extra QA call and unchanged repair rounds, then prepare the exact review. Nothing is approved or run by preparing it.':'Choose Continue to independent QA to assess the recorded new observations within the approved allowance. Acceptance remains a separate decision.';return {nodes,kind,title,instruction,target,requested};}
    if(run.status==='ready'&&run.phase==='lead'){title='Continue planning';instruction='The interrupted attempt remains charged. Choose Continue planning to start one fresh planning call; no work starts until you do.';return {nodes,kind,title,instruction,target,requested};}
    title=run.actions?.includes('approve-extension')?'Approve the reviewed work allowance':run.actions?.includes('extend')?'Prepare a bounded work allowance':run.qa_corrections?.can_request?'Request the recorded source correction':run.blocked_kind==='execution_readiness'?'Check the execution setup':run.blocked_kind==='handoff'?'Clarify the engineer handoff':'Continue the saved work';
    instruction=run.actions?.includes('approve-extension')?'Read the exact proposed allowance below, enter your name and approve. Approval itself starts no work.':run.actions?.includes('extend')?'Enter the proposed cumulative limits and why this additional work is needed, then prepare the review. No allowance changes until its separate approval.':run.blocked_kind==='prerequisite'?'Only describe a prerequisite that you have actually resolved. If you have not resolved it, use Full details to inspect the recorded blocker.':'Complete the required fields below, then use its action. The scope, evidence and existing allowance stay enforced.';
  } else if(deskAvailable(refs.reliability,overview)) {
    keep(refs.reliability);title='Resolve the recorded setup requirement';instruction=run.execution_readiness?.remediation||run.qa_evidence_gate?.message||'Read the exact missing requirement below before continuing.';
  }
  return {nodes,kind,title,instruction,target,requested};
}
function markDeskPath(element, overview, order) {
  element.classList.add('next-step-kept');element.style.setProperty('--desk-order',String(order));
  for(let parent=element.parentElement;parent&&parent!==overview;parent=parent.parentElement){
    parent.classList.add('next-step-path');if(!parent.style.getPropertyValue('--desk-order'))parent.style.setProperty('--desk-order',String(order));if(parent.tagName==='DETAILS')parent.open=true;
  }
  let primary=element;
  while(primary.parentElement&&primary.parentElement!==overview&&!primary.parentElement.classList.contains('run-review'))primary=primary.parentElement;
  primary.classList.add('next-step-primary');primary.style.setProperty('--desk-order',String(order));
}

function renderNextStepDesk(desk,run,refs){
  desk.run=run;desk.owner=refs;
  const revision=refs.scopeRevision?.request;
  if(revision&&!revision.dataset.nextStepBound){
    revision.dataset.nextStepBound='true';
    revision.addEventListener('toggle',()=>{if(desk.run?.status==='awaiting_scope')renderNextStepDesk(desk,desk.run,desk.owner);});
  }
  const overview=refs.tabs.panels.overview;
  for(const element of overview.querySelectorAll('.next-step-kept,.next-step-path,.next-step-primary')){element.classList.remove('next-step-kept','next-step-path','next-step-primary');element.style.removeProperty('--desk-order');}
  const plan=deskPlan(run,refs), chosen=nextStepModes.get(nextStepKey(run))||defaultNextStepMode();
  const supported=Boolean(plan.title&&(plan.nodes.length||['working','complete'].includes(plan.kind)));
  desk.focused=chosen!=='full'&&supported;
  overview.classList.toggle('next-step-focused',desk.focused);$('detail').classList.toggle('next-step-focused-task',desk.focused);
  desk.panel.hidden=!desk.focused;desk.modeBar.hidden=false;
  setText(desk.mode,desk.focused?'Full details':'Back to next step');desk.mode.setAttribute('aria-pressed',String(!desk.focused));
  setText(desk.modeHint,desk.focused?'One step at a time':supported?'All task controls and history':'This checkpoint needs the full review below.');
  desk.mode.disabled=!supported;
  refs.guidance.panel.classList.toggle('next-step-compact-status',desk.focused);
  const overviewTab=refs.tabs.nav.querySelector('#workspace-tab-overview');if(overviewTab)setText(overviewTab,desk.focused?'Next step':'Overview');
  if(!desk.focused)return;
  desk.panel.dataset.kind=plan.kind;desk.panel.dataset.target=plan.target||'';
  setText(desk.heading,plan.kind==='working'?'The factory is working':plan.kind==='complete'?'Current result':'Do this next');
  setText(desk.title,plan.title);setText(desk.instruction,Array.isArray(plan.instruction)?plan.instruction.join('\n'):plan.instruction);
  const qa=run.verification?.qa?.summary||run.handoff?.qa||'';
  const criteria=run.verification?.qa?.criteria||[];
  desk.result.hidden=!['awaiting_acceptance','accepted'].includes(run.status)||(!qa&&!criteria.length);
  setText(desk.resultText,qa);
  setText(desk.resultSummary,criteria.length?`View all ${criteria.length} acceptance ${criteria.length===1?'criterion':'criteria'}`:'Read the QA result');
  const resultKey=JSON.stringify([state.project,run.id,run.candidate||run.accepted_handoff?.candidate,qa,criteria]);
  if(desk.result.dataset.signature!==resultKey){
    if(desk.result.dataset.signature)desk.result.open=false;
    desk.result.dataset.signature=resultKey;
    desk.resultCriteria.replaceChildren(...criteria.map(item=>{
      const entry=node('li','next-step-criterion');
      const status=node('span','next-step-criterion-status',verificationLabel(item.verdict));status.dataset.verdict=item.verdict||'not_run';
      entry.append(status,node('p','next-step-criterion-text',item.criterion||'Criterion not recorded'),node('p','next-step-criterion-evidence',item.evidence||'No QA evidence was recorded for this criterion.'));
      return entry;
    }));
  }
  plan.nodes.forEach((element,index)=>markDeskPath(element,overview,-80+index));
  // The guidance button only navigates to a form now already displayed here.
  // It is hidden in focused mode; original backend submission controls are untouched.
}
function nextStepHandleReveal(element){
  const refs=state.refs,desk=refs?.nextStepDesk;
  if(!desk?.focused||!element||refs.tabs.panels.overview.hidden)return false;
  if(element===refs.guidance.panel||refs.guidance.panel.contains(element)){
    desk.heading.focus({preventScroll:true});return true;
  }
  if(refs.tabs.panels.overview.contains(element)){
    if(document.activeElement===refs.guidance.action)desk.heading.focus({preventScroll:true});
    for(let parent=element;parent&&parent!==refs.tabs.panels.overview;parent=parent.parentElement)if(parent.tagName==='DETAILS')parent.open=true;
    return true; // Keep automatic transitions in place, rather than scrolling to a distant form.
  }
  return false;
}
