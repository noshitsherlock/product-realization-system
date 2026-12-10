"use strict";
function buildQARecovery() {
  const panel = section("Resolve QA blockers"); panel.classList.add("qa-recovery"); panel.hidden = true;
  const intro = node("p", "body-text", "Work through the repair and evidence in order. Each decision keeps this task’s scope and saved history.");
  const status = node("p", "recovery-status"); status.setAttribute("role", "status");
  const error = node("p", "form-error"); error.setAttribute("role", "alert"); error.hidden = true;
  const actorLabel = node("label", "field", "Your name for these decisions"); const actor = node("input"); actor.type = "text"; actor.maxLength = 120; actor.autocomplete = "name"; actorLabel.append(actor);
  const capacity = node("section", "recovery-step"); const capacityHeading = node("h4", "", "Review the AI allowance"); const budget = node("p", "body-text"); const capacityHelp = node("p", "small muted");
  const capacityForm = node("form"); const capacityConsent = node("label", "setup-confirmation"); const consent = node("input"); consent.type = "checkbox"; consent.required = true; const consentText = node("span"); capacityConsent.append(consent, consentText);
  const capacityButton = node("button", "button", "Prepare allowance review"); capacityButton.type = "submit"; const identity = node("details", "handoff-identities"); identity.append(node("summary", "", "Exact review identity")); const hash = node("code", "identifier"); identity.append(hash);
  capacityForm.append(capacityConsent, capacityButton); capacity.append(capacityHeading, budget, capacityHelp, identity, capacityForm);
  const capacityFallback=node("section","recovery-step");capacityFallback.append(node("h4","","Review additional allowance"),node("p","body-text","The saved step reached its approved ceiling. Review an exact extension or close the run; no additional AI work starts automatically."));capacityFallback.hidden=true;
  const repair = node("section", "recovery-step"); repair.append(node("h4", "", "Repair the source findings")); const repairHint = node("p", "body-text");
  const findings = node("details", "recovery-findings"); const findingsTitle = node("summary"); const findingList = node("ul", "check-list"); findings.append(findingsTitle, findingList);
  const repairForm = node("form"); const repairLabel = node("label", "setup-confirmation"); const repairConsent = node("input"); repairConsent.type = "checkbox"; repairConsent.required = true; repairLabel.append(repairConsent, node("span", "", "Start the reviewed source repair within the approved scope and allowance. Missing verification still needs evidence."));
  const repairButton = node("button", "button", "Start reviewed repair"); repairButton.type = "submit"; repairForm.append(repairLabel, repairButton); repair.append(repairHint, findings, repairForm);
  const machine = node("section", "recovery-step"); machine.append(node("h4", "", "Collect technical evidence")); const machineHint = node("p", "body-text");
  const effects = node("details"); effects.append(node("summary", "", "What the technical checks do")); const checks = node("ul", "check-list"); effects.append(checks);
  const prepare = node("button", "button button-quiet", "Prepare technical checks"); prepare.type = "button"; const machineControls = node("div", "recovery-machine-controls"); const machineResults=node("details");machineResults.append(node("summary","","Technical check results"));machineResults.hidden=true;machine.append(machineHint, effects, prepare, machineControls, machineResults);
  const failureForm = node("form"); const failureLabel=node("label","setup-confirmation"); const failureConsent=node("input");failureConsent.type="checkbox";failureConsent.required=true;failureLabel.append(failureConsent,node("span","","Ask independent QA to inspect this exact failed technical report. Passing evidence is still required before acceptance."));const failureHint=node("p","small muted","This uses one approved QA step to assess the failure. It does not mark checks passed or start an unreviewed fix.");const failureButton=node("button","button button-quiet","Request QA review of failed checks");failureButton.type="submit";failureForm.append(failureHint,failureLabel,failureButton);failureForm.hidden=true;machine.append(failureForm);
  const legacy=node("details","recovery-history");legacy.append(node("summary","","Earlier verification record"));legacy.hidden=true;
  const scopeDetails=node("details","recovery-history");scopeDetails.append(node("summary","","Approved scope and acceptance criteria"));
  const manual = node("section", "recovery-step"); manual.append(node("h4", "", "Your event checks")); const manualHint = node("p", "body-text", "An actual phone and the intended display are needed for these checks. Record only what you personally observed; QA will review it. Hosting still needs its own authorization."); const observations = node("div"); const manualStop=node("button","button button-quiet","Stop test app to record observations");manualStop.type="button";manualStop.hidden=true;manual.append(manualHint,manualStop,observations);
  const manualForms = new Map();
  for (const [id, title, instruction] of [["event-phone", "Phone and join URL", "Scan the displayed QR on an actual event phone. Describe the resulting URL and Swedish name-entry page."], ["projector-brand", "Projector and Forefront colors", "Record the display, viewing distance and approved palette/reference. Describe whether the QR, join link and counts were readable."]]) {
    const details = node("details", "recovery-observation"); const heading = node("summary", "", title); const stateLabel = node("p", "small muted", "Not reported"); const prompt = node("p", "body-text", instruction); const form = node("form");
    const urlLabel = node("label", "field", "Actual event URL"); const url = node("input"); url.type = "url"; url.required = true; url.maxLength = 2000; urlLabel.append(url);
    const observationLabel = node("label", "field", "What did you observe?"); const observation = node("textarea"); observation.required = true; observation.minLength = 30; observation.maxLength = 4000; observation.rows = 4; observationLabel.append(observation);
    const referenceLabel = node("label", "field", "Evidence reference (optional)"); const reference = node("input"); reference.maxLength = 2000; referenceLabel.append(reference);
    const label = node("label", "setup-confirmation"); const observed = node("input"); observed.type = "checkbox"; observed.required = true; label.append(observed, node("span", "", "I personally performed this check on this candidate and environment."));
    const button = node("button", "button button-quiet", "Record my observation"); button.type = "submit"; const saved = node("p", "body-text"); saved.hidden = true;
    form.append(urlLabel, observationLabel, referenceLabel, label, node("p", "small muted", "Saved as user-reported evidence. This does not mark the criterion passed or accept the app."), button); details.append(heading, stateLabel, prompt, saved, form); observations.append(details);
    manualForms.set(id, {details, stateLabel, form, url, observation, reference, observed, button, saved});
    form.addEventListener("submit", event => { event.preventDefault(); if (!form.reportValidity() || !recoveryActor(refs)) return; const value = refs.run.event_observations; qaRecoveryAction(refs, {action:"record-event-observation", candidate:refs.run.candidate, receipt_hash:value.receipt_hash, check_id:id, actor:actor.value.trim(), environment_url:url.value.trim(), observation:observation.value.trim(), evidence_reference:reference.value.trim(), observed:observed.checked}); });
  }
  const preview=typeof buildReviewPreview === "function" ? buildReviewPreview() : {panel:node("div")};
  panel.append(intro, status, error, actorLabel, capacity, capacityFallback, repair, machine, preview.panel, manual, legacy, scopeDetails);
  const refs = {panel, status, error, actor, capacity, capacityFallback, budget, capacityHelp, capacityForm, capacityConsent, consent, consentText, capacityButton, identity, hash, repair, repairHint, findings, findingsTitle, findingList, repairForm, repairConsent, repairButton, machine, machineHint, effects, checks, prepare, machineControls, machineResults, manual, manualHint, manualStop, manualForms, preview, legacy, scopeDetails, failureForm, failureConsent, failureButton, run:null, value:null, pending:null, failure:null, key:null};
  capacityForm.addEventListener("submit", event => {event.preventDefault(); const value=refs.value; if (value.can_approve_capacity) {if(!capacityForm.reportValidity() || !recoveryActor(refs))return; qaRecoveryAction(refs,{action:"approve-extension",extension_hash:value.extension_hash,actor:actor.value.trim()});} else qaRecoveryAction(refs,{action:"prepare-qa-capacity",qa_hash:value.qa_hash,candidate:refs.run.candidate});});
  repairForm.addEventListener("submit", event => {event.preventDefault(); if(repairForm.reportValidity() && recoveryActor(refs))qaRecoveryAction(refs,{action:"request-qa-corrections",qa_hash:refs.value.qa_hash,candidate:refs.run.candidate,actor:actor.value.trim()});});
  failureForm.addEventListener("submit",event=>{event.preventDefault();const failure=refs.run.quiz_verification?.failure_review||refs.run.quiz_verification?.failure;if(failure?.can_review&&failureForm.reportValidity()&&recoveryActor(refs))qaRecoveryAction(refs,{action:"review-quiz-failure",failure_hash:failure.failure_hash,candidate:refs.run.candidate,actor:actor.value.trim()});});
  manualStop.addEventListener("click",()=>reviewPreviewAction(refs.preview,{action:"review-preview-stop",candidate:refs.run.review_preview?.owned_candidate||refs.run.candidate}));
  prepare.addEventListener("click",()=>{if(recoveryActor(refs))qaRecoveryAction(refs,{action:"prepare-quiz-verification",candidate:refs.run.candidate,actor:actor.value.trim()});});
  return refs;
}
function recoveryActor(refs) {refs.actor.required=true;if(!refs.actor.reportValidity()){refs.actor.focus();return false;}return true;}
function renderQARecovery(refs, run) {
  if(typeof renderReviewPreview === "function")renderReviewPreview(refs.preview,run);
  const value=run.qa_recovery; refs.panel.hidden=!value?.available;if(refs.panel.hidden){
    const owner=state.refs;const anchor=owner.scopeRevision.panel;
    const restoringScope=[owner.scope,owner.criteria].some(reference=>reference.parentElement===refs.scopeDetails);
    for(const reference of [owner.scope,owner.criteria])if(reference.parentElement===refs.scopeDetails)owner.review.insertBefore(reference,anchor);
    if(owner.form.parentElement===refs.capacityFallback||owner.form.parentElement===refs.scopeDetails||(restoringScope&&owner.form.parentElement===owner.review))owner.review.insertBefore(owner.form,anchor);
    const host=state.refs?.hostCheck;if(host){for(const component of [host.checks,host.evidence,host.effects])if(component.parentElement===refs.machineResults)host.panel.append(component);}if(host&&(host.panel.parentElement===refs.legacy||host.panel.parentElement===refs.machineControls)){state.refs.review.insertBefore(host.panel,state.refs.dependencies.panel);host.controls.hidden=false;}
    return;
  }refs.run=run;refs.value=value;
  const key=`${state.project}/${run.id}`;if(refs.key!==key){refs.key=key;refs.failure=null;refs.pending=null;try{refs.actor.value=localStorage.getItem("delivery.actor")||"";}catch{}}
  const busy=Boolean(refs.pending||state.busy||state.verificationBusy||state.job?.status==="running");const capacity=value.capacity||{};
  const previewActive=["preparing","starting","ready","stopping"].includes(run.review_preview?.status);refs.manualStop.hidden=!previewActive;refs.manualStop.disabled=busy||!run.review_preview?.can_stop;
  setText(refs.status, refs.pending|| (busy ? "The factory is working. Follow the Activity tab; no additional click is needed." : value.can_approve_capacity ? "Your next step: review and approve the allowance." : value.can_prepare_capacity ? "Your next step: prepare the allowance review." : value.can_repair ? "Your next step: start the reviewed repair." : run.event_observations?.can_record && !run.event_observations.ready ? "Your next step: record the phone and projector observations." : run.event_observations?.ready ? "Your next step: continue to independent QA." : run.event_observations?.enabled && !run.event_observations.ready ? "Collect technical evidence, then record the event checks." : "Review the evidence and continue to independent QA when ready."));
  setText(refs.error,refs.failure||((value.can_prepare_capacity||value.can_approve_capacity||["manual","qa"].includes(value.stage))?"":value.reason)||"");refs.error.hidden=!refs.error.textContent;
  setText(refs.budget,`${capacity.used??0} of ${capacity.total??0} AI steps used · ${capacity.remaining??0} remaining. One step is one planning, engineering or QA invocation.`);
  refs.capacity.hidden=!value.can_prepare_capacity&&!value.can_approve_capacity;
  const total=capacity.proposed_total??12;const remaining=total-(capacity.used??0);setText(refs.capacityHelp, value.can_approve_capacity ? `Proposed ceiling: ${total} total AI steps, leaving ${remaining}. Fix rounds stay at ${capacity.proposed_fix_limit??2}. Approval starts no AI work; repair is separate.` : "A source repair and independent QA need at least two steps. Prepare an exact review without spending the remaining step.");
  refs.capacityConsent.hidden=!value.can_approve_capacity;refs.consent.required=Boolean(value.can_approve_capacity);setText(refs.consentText,`Approve ${total} total AI steps with the existing fix-round limit. This adds capacity only.`);setText(refs.capacityButton,value.can_approve_capacity?"Approve reviewed allowance":"Prepare allowance review");refs.capacityButton.disabled=busy||!(value.can_prepare_capacity||value.can_approve_capacity);
  if(refs.hash.textContent!==String(value.extension_hash||"")){setText(refs.hash,value.extension_hash||"");refs.consent.checked=false;}refs.identity.hidden=!value.extension_hash;
  setText(refs.repairHint,value.can_repair?"The allowance can cover the repair. Starting uses an engineer step and the existing checks/QA path; missing evidence remains required.":value.can_prepare_capacity||value.can_approve_capacity?"Review the allowance first. The repair preserves the existing acceptance criteria.":"Findings from the last QA review stay in history. New source must be checked before QA can accept it.");
  const findings=value.findings||[];setText(refs.findingsTitle,value.findings_current===false?`${findings.length} findings from the previous QA review`:`${findings.length} recorded source ${findings.length===1?"finding":"findings"}`);refs.findings.hidden=!findings.length;
  const signature=JSON.stringify(findings);if(refs.findingList.dataset.signature!==signature){refs.findingList.replaceChildren(...findings.map(f=>{const li=node("li");li.append(node("strong","",`${f.severity} · ${f.path}`),node("p","body-text",f.description));return li;}));refs.findingList.dataset.signature=signature;}
  refs.repairForm.hidden=!value.can_repair;refs.repairButton.disabled=busy||!value.can_repair;
  const quiz=run.quiz_verification||{};refs.machine.hidden=!quiz.supported;setText(refs.machineHint, quiz.reason||"The factory checks independent participant sessions, QR contents, a real restart and both screen sizes using owned local fixtures. These checks do not prove phone access or projector readability.");
  const checkSig=JSON.stringify(quiz.checks||[]);if(refs.checks.dataset.signature!==checkSig){refs.checks.replaceChildren(...(quiz.checks||[]).map(c=>node("li","body-text",typeof c==="string"?c:c.title||c.id)));refs.checks.dataset.signature=checkSig;}
  refs.prepare.disabled=busy||!quiz.can_prepare||Boolean(value.can_repair||value.can_prepare_capacity||value.can_approve_capacity);
  refs.prepare.hidden=Boolean(run.event_observations?.can_record);
  if(run.event_observations?.can_record)setText(refs.machineHint,"Technical checks passed and the result is saved. QA stays paused until the event observations are ready.");
  const host=state.refs?.hostCheck;
  if(host&&run.verification_task?.id==="jul-quiz-browser-v1"){if(host.panel.parentElement!==refs.machineControls)refs.machineControls.append(host.panel);host.controls.hidden=false;refs.legacy.hidden=true;}
  else if(host&&run.verification_task?.configured){if(host.panel.parentElement!==refs.legacy)refs.legacy.append(host.panel);refs.legacy.hidden=false;host.controls.hidden=true;host.actorLabel.hidden=true;}
  const failure=quiz.failure_review||quiz.failure||{};refs.failureForm.hidden=!failure.can_review;refs.failureButton.disabled=busy||!failure.can_review;
  if(refs.failureForm.dataset.hash!==String(failure.failure_hash||"")){refs.failureConsent.checked=false;refs.failureForm.dataset.hash=failure.failure_hash||"";}
  if(state.refs?.summary){state.refs.summary.hidden=true;state.refs.summaryDetails.hidden=false;setText(state.refs.summaryLabel,"QA and verification details");setText(state.refs.summaryBody,run.summary||run.reason||"");}
  for(const reference of [state.refs?.scope,state.refs?.criteria])if(reference&&reference.parentElement!==refs.scopeDetails)refs.scopeDetails.append(reference);
  const technicalPassed=Boolean(run.verification_task?.id==="jul-quiz-browser-v1"&&run.event_observations?.can_record);
  refs.machineResults.hidden=!technicalPassed;
  if(host){for(const component of [host.checks,host.evidence,host.effects]){if(technicalPassed){if(component.parentElement!==refs.machineResults)refs.machineResults.append(component);}else if(component.parentElement===refs.machineResults)host.panel.append(component);}}
  if(technicalPassed&&!run.event_observations.ready)setText(host.instruction,"Technical evidence is saved. Record the phone and projector observations below before continuing to QA.");
  const event=run.event_observations||{};for(const [id,fields] of refs.manualForms){const check=(event.checks||[]).find(c=>c.id===id);const record=check?.observation;setText(fields.stateLabel,record?`Reported by ${record.actor} · QA still reviews this observation`:"Not reported");fields.saved.hidden=!record;if(record)setText(fields.saved,record.observation);setText(fields.button,record?"Update my observation":"Record my observation");for(const input of fields.form.querySelectorAll("input,textarea,button"))input.disabled=busy||!event.can_record;}
  for(const fields of refs.manualForms.values())if(previewActive)fields.button.disabled=true;
  if(event.enabled&&!event.can_record&&!event.ready)setText(refs.manualHint,event.reason||"Complete the technical checks before recording your actual phone and projector observations. These event checks stay pending.");else setText(refs.manualHint,"Use an authorized event environment, an actual phone and the intended display. Record only what you observed. These records are user-reported; independent QA still reviews them.");
  if(previewActive)setText(refs.manualHint,"Finish the phone and display checks in the open app and keep your notes below. Then stop the test app to record them and continue QA. Stopping clears only the temporary test answers and participants; your notes stay here.");
  refs.actor.disabled=busy;
  // Retain original host controls; the server enforces the same evidence gate.
  for(const component of [state.refs?.hostCheck,state.refs?.activityCheck]){const next=component?.controls?.querySelector('[data-host-action="continue-verified"]');if(next){next.disabled=busy||previewActive||Boolean(event.enabled&&!event.ready);next.title=previewActive?"Stop the test app before continuing QA.":event.enabled&&!event.ready?"Record the pending event observations first.":"";}}
  if(state.refs?.evidence)state.refs.evidence.panel.hidden=true;
  const limitReview=run.blocked_kind==="limit"&&!value.can_prepare_capacity&&!value.can_approve_capacity;
  refs.capacityFallback.hidden=!limitReview;
  if(limitReview&&state.refs?.form){refs.capacityFallback.append(state.refs.form);state.refs.form.hidden=false;}
  for(const component of [state.refs?.reason,state.refs?.extension,state.refs?.reliability])if(component)component.hidden=true;
  if(state.refs?.form&&!limitReview)state.refs.form.hidden=true;
  for(const component of [state.refs?.browserCheck,state.refs?.activityBrowserCheck])if(component)component.panel.hidden=true;
}
async function qaRecoveryAction(refs, body) {
  if(refs.pending||state.job?.status==="running")return;
  const project=state.project,id=refs.run.id;refs.failure=null;refs.pending={"prepare-qa-capacity":"Preparing the exact allowance review…","approve-extension":"Recording your capacity decision…","request-qa-corrections":"Starting the reviewed source repair…","prepare-quiz-verification":"Preparing the trusted technical checks…","record-event-observation":"Saving your event observation…","review-quiz-failure":"Requesting independent review of the failed checks…"}[body.action]||"Working…";renderQARecovery(refs,refs.run);
  try{const response=await api(runPath(id,project)+"/actions",body);if(response.job){state.job=response.job;renderJob();}if(body.actor){try{localStorage.setItem("delivery.actor",body.actor);}catch{}}}
  catch(error){refs.failure=error.message;}finally{refs.pending=null;if(state.project===project&&state.run===id){renderQARecovery(refs,refs.run);await poll();}}
}
