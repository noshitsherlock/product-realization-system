"use strict";

const guidedStages = [["check", "Check version"], ["try", "Try the app"], ["record", "Record your test"], ["qa", "Send to QA"]];

function buildGuidedVerification() {
  const panel = section("Test & verify"); panel.classList.add("guided-verification"); panel.hidden = true;
  const intro = node("p", "guided-intro", "One version, one test session. Follow the highlighted step; your notes stay saved as you work.");
  const status = node("p", "guided-status"); status.setAttribute("role", "status"); status.tabIndex = -1;
  const error = node("p", "form-error"); error.setAttribute("role", "alert"); error.hidden = true;
  const nav = node("ol", "guided-steps"); nav.setAttribute("aria-label", "Test and verification steps");
  const buttons = new Map(), sections = new Map();
  for (const [index, [id, label]] of guidedStages.entries()) {
    const item = node("li"), button = node("button", "guided-step"); button.type = "button";
    const number = node("span", "guided-step-number", String(index + 1)); number.setAttribute("aria-hidden", "true");
    const text = node("strong", "", label), stateText = node("span", "guided-step-state");
    button.append(number, text, stateText); button.setAttribute("aria-controls", `guided-${id}`); item.append(button); nav.append(item);
    const content = node("section", `guided-stage guided-${id}`); content.id = `guided-${id}`; content.hidden = true;
    content.setAttribute("aria-label", label); sections.set(id, content); buttons.set(id, {button, stateText});
  }
  const actorLabel = node("label", "field guided-actor", "Your name for this test"); const actor = node("input"); actor.type = "text"; actor.maxLength = 120; actor.autocomplete = "name"; actorLabel.append(actor);
  const check = sections.get("check"); check.append(node("h4", "", "Check this version first"));
  const checkHelp = node("p", "body-text"); const prepare = node("button", "button", "Prepare technical checks"); prepare.type = "button";
  const stop = node("button", "button button-quiet", "Stop test copy before checks"); stop.type = "button";
  const refreshChecks = node("button", "button", "Re-run approved project checks"); refreshChecks.type = "button"; refreshChecks.hidden = true;
  const refreshEffects = node("p", "guided-action-help"); refreshEffects.hidden = true;
  const technical = buildHostVerification(); technical.guidedOnly = true;
  const technicalDetails = node("details", "guided-technical-details"); technicalDetails.append(node("summary", "", "Technical checks and recorded results"), technical.checks, technical.evidence, technical.effects);
  technical.panel.append(technicalDetails); check.append(checkHelp, stop, refreshChecks, refreshEffects, prepare, technical.panel);
  const diagnostic = node("section", "guided-diagnostic"); diagnostic.hidden = true;
  diagnostic.append(node("h4", "", "Technical checks need review"), node("p", "body-text", "A failed technical check is not passing evidence. You may explicitly ask independent QA to review the saved failure within the existing allowance. This uses one approved AI review step and does not accept the candidate."));
  const diagnosticConsent = guidedCheckbox(diagnostic, "Ask QA to review only this recorded technical failure.");
  const diagnosticButton = node("button", "button", "Ask QA to review failed checks"); diagnosticButton.type = "button"; diagnostic.append(diagnosticButton); check.append(diagnostic);

  const preview = buildReviewPreview();const returnToChecks=node("button","button button-quiet","Return to Checks & history");returnToChecks.type="button";returnToChecks.hidden=true;sections.get("try").append(returnToChecks);const toNotes=node("button","button","Record the test I completed");toNotes.type="button";sections.get("try").append(preview.panel,toNotes);

  const record = sections.get("record"); record.append(node("h4", "", "Record what you actually tested"));
  const retestRecord = node("button", "button", "Record an event retest in Checks & history"); retestRecord.type = "button"; retestRecord.hidden = true; record.append(retestRecord);
  const recordHelp = node("p", "body-text", "You can write while the app runs. Saving a draft records no proof. Finish testing will capture this session’s link and QR, stop the temporary app, and save only the observations you confirm.");
  const draftStatus = node("p", "guided-draft-status"); draftStatus.setAttribute("role", "status");
  const form = node("form", "guided-record-form");
  const urlLabel = node("label", "field"); const urlTitle = node("span", "", "Phone join link");
  const url = node("input"); url.type = "text"; url.readOnly = true; urlLabel.append(urlTitle, url);
  const sessionHelp = node("p", "guided-field-help");
  const phone = node("fieldset", "guided-observation"); phone.append(node("legend", "", "Phone test"), urlLabel, sessionHelp);
  const phoneConfirmed = guidedCheckbox(phone, "I personally opened this exact link on a real phone and saw the Swedish name-entry page.");
  const phoneNotes = guidedField(phone, "Phone-test notes (optional)", "textarea"); phoneNotes.rows = 3;
  const display = node("fieldset", "guided-observation"); display.append(node("legend", "", "Event display"));
  display.append(node("p", "body-text", "Use the display intended for the event. If you haven’t checked it yet, leave this pending and keep your draft."));
  const displayName = guidedField(display, "Which display or projector did you test?");
  const distance = guidedField(display, "Approximate viewing distance"); distance.maxLength = 120; distance.placeholder = "For example: 3 metres";
  const palette = guidedField(display, "Approved palette or visual reference"); palette.maxLength = 500;
  palette.placeholder = "Name the reference you approve for this event";
  const paletteHelp = node("p", "guided-field-help", "If you approve the current app theme, you can use it as your reference. This does not confirm projector readability.");
  const usePalette = node("button", "button button-quiet", "Use the current app palette as my reference"); usePalette.type = "button";
  display.append(paletteHelp, usePalette);
  const readableQR = guidedCheckbox(display, "The QR was readable at that distance.");
  const readableLink = guidedCheckbox(display, "The join link was readable at that distance.");
  const readableCounts = guidedCheckbox(display, "The joined and completed counts were readable at that distance.");
  const displayConfirmed = guidedCheckbox(display, "I personally checked the intended event display/projector and approve the palette/reference above for this version.");
  const displayNotes = guidedField(display, "Display-test notes (optional)", "textarea"); displayNotes.rows = 3;
  const save = node("button", "button button-quiet", "Save draft"); save.type = "button";
  const finish = node("button", "button", "Finish testing and save observations"); finish.type = "submit";
  const finishHelp = node("p", "guided-action-help");
  const finishProgress = node("p", "guided-finish-status"); finishProgress.setAttribute("role", "status");
  const recordActions = node("div", "guided-actions"); recordActions.append(save, finish);
  const phoneSaved=guidedSavedObservation("Phone test"),displaySaved=guidedSavedObservation("Display check");
  form.append(phoneSaved.panel,phone,displaySaved.panel,display,recordActions,finishHelp,finishProgress); record.append(recordHelp, draftStatus, form);
  const history = node("details", "guided-history"); history.append(node("summary", "", "Earlier-version notes")); const historyBody = node("div"); history.append(historyBody); history.hidden = true; record.append(history);

  const qa = sections.get("qa"); qa.append(node("h4", "", "Independent QA review"));
  const qaHelp = node("p", "body-text"); const qaIssues = node("ul", "guided-qa-issues");
  const send = node("button", "button", "Send this version to QA"); send.type = "button";
  const qaEffect = node("p", "guided-action-help");
  const result = node("div", "guided-qa-result");
  const eventReview = node("details", "guided-history");
  eventReview.append(node("summary", "", "Review your saved event observations"));
  eventReview.append(node("p", "body-text", "These are your reports for QA to assess. The display requirement concerns the intended event display/projector at its viewing distance. A computer-only check leaves that event requirement outstanding."));
  const eventReviewBody = node("div"); eventReview.append(eventReviewBody); eventReview.hidden = true;

  const accept = node("button", "button", "Review and accept this candidate"); accept.type = "button"; accept.hidden = true;
  const acceptLabel = node("label", "setup-confirmation"); const acceptConsent = node("input"); acceptConsent.type = "checkbox";
  acceptLabel.append(acceptConsent, node("span", "", "I reviewed this candidate’s QA result and accept this exact version locally.")); acceptLabel.hidden = true;
  const repair = buildGuidedRepair();
  qa.append(qaHelp, qaIssues, eventReview, send, qaEffect, result, repair.panel, acceptLabel, accept);
  const details = node("details", "guided-identity"); details.append(node("summary", "", "Version and verification details")); const identity = node("p", "mono wrap-anywhere"); details.append(identity);
  panel.append(intro, status, error, nav, actorLabel, ...sections.values(), details);
  const refs = {returnToChecks, retestRecord, urlTitle, sessionHelp, eventReview, eventReviewBody, refreshChecks, refreshEffects, diagnostic, diagnosticConsent, diagnosticButton, repair, panel, status, error, nav, actor, buttons, sections, checkHelp, prepare, stop, technical, preview, toNotes, recordHelp, draftStatus, form, url, phone, display, phoneSaved, displaySaved, phoneConfirmed, phoneNotes, displayName, distance, palette, usePalette, readableQR, readableLink, readableCounts, displayConfirmed, displayNotes, save, finish, finishHelp, finishProgress, qaHelp, qaIssues, send, qaEffect, result, accept, acceptLabel, acceptConsent, identity, history, historyBody, run:null, key:null, selected:null, current:null, dirty:false, saving:false, pending:null, failure:null, draftHash:null, timer:null, editSerial:0, loaded:false, lastURL:null, retakePhone:false, retakeDisplay:false, contextKey:null, pendingAction:null};
  for (const [id, value] of buttons) value.button.addEventListener("click", () => { refs.selected = id; renderGuidedVerification(refs, refs.run); const heading = sections.get(id).querySelector("h4,h3"); if (heading) { heading.tabIndex = -1; heading.focus({preventScroll:true}); } });
  returnToChecks.addEventListener("click",()=>{const checks=state.refs?.checksHistory;if(!checks)return;checks.panel.open=true;revealSection(checks.panel);});
  retestRecord.addEventListener("click",()=>{const checks=state.refs?.checksHistory;if(!checks)return;checks.panel.open=true;checks.select.value="event-projector";updateChecksHistoryButtons(checks);revealSection(checks.panel);});
  toNotes.addEventListener("click",()=>{refs.selected="record";renderGuidedVerification(refs,refs.run);refs.recordHelp.tabIndex=-1;refs.recordHelp.focus({preventScroll:true});});
  actor.addEventListener("input", () => {
    if (refs.run) state.verificationActors.set(`${state.project}/${refs.run.id}`, actor.value);
    if (refs.run?.guided_verification?.can_save_draft) guidedDraftChanged(refs);
  });
  form.addEventListener("input", () => guidedDraftChanged(refs));
  usePalette.addEventListener("click", () => { palette.value = "Current Forefront-inspired app palette for this version (plum #35152b, mulberry #7f2656, cream #fcf3e7)"; displayConfirmed.checked = false; guidedDraftChanged(refs); palette.focus({preventScroll:true}); });
  for(const [saved,key] of [[phoneSaved,"retakePhone"],[displaySaved,"retakeDisplay"]])saved.retake.addEventListener("click",()=>{refs[key]=true;refs.phoneConfirmed.checked=false;refs.displayConfirmed.checked=false;refs.selected="try";guidedDraftChanged(refs);});
  save.addEventListener("click", () => saveGuidedDraft(refs));
  refreshChecks.addEventListener("click", () => {
    if (!guidedActor(refs)) return;
    guidedAction(refs, {action:"refresh-project-checks", candidate:refs.run.candidate, actor:actor.value.trim()}, "Re-running the exact approved project checks. No AI review is started…");
  });
  prepare.addEventListener("click", () => { if (!guidedActor(refs)) return; guidedAction(refs, {action:"prepare-quiz-verification", candidate:refs.run.candidate, actor:actor.value.trim()}, "Preparing the reviewed technical checks…"); });
  diagnosticButton.addEventListener("click", () => {
    const failure=refs.run.quiz_verification?.failure_review || refs.run.quiz_verification?.failure;
    if (!failure?.can_review || !diagnosticConsent.checked || !guidedActor(refs)) return;
    refs.selected="qa";
    guidedAction(refs, {action:"review-quiz-failure", candidate:refs.run.candidate, failure_hash:failure.failure_hash, actor:actor.value.trim()}, "Asking independent QA to review the saved technical failure…");
  });
  diagnosticConsent.addEventListener("change", () => renderGuidedVerification(refs,refs.run));
  stop.addEventListener("click", () => guidedAction(refs, {action:"review-preview-stop", candidate:refs.run.review_preview?.owned_candidate || refs.run.candidate}, "Stopping the temporary app before technical checks…"));
  form.addEventListener("submit", async event => { event.preventDefault(); if (!guidedActor(refs)) return; if (refs.dirty) await saveGuidedDraft(refs); if (!refs.dirty && refs.draftHash) guidedAction(refs, {action:"finish-testing", candidate:refs.run.candidate, draft_hash:refs.draftHash}, "Finishing this test session…"); });
  send.addEventListener("click", () => guidedAction(refs, {action:"continue-verified", receipt_hash:refs.run.guided_verification?.technical?.receipt_hash || refs.run.verification_task?.receipt_hash}, "Sending this version to independent QA…"));
  accept.addEventListener("click", () => { if (!guidedActor(refs) || !acceptConsent.checked) return; guidedAction(refs, {action:"accept", candidate:refs.run.candidate, actor:actor.value.trim()}, "Recording acceptance of this exact candidate…"); });
  return refs;
}

function guidedField(parent, label, kind = "input") {
  const wrapper = node("label", "field", label), input = node(kind); if (kind === "input") { input.type = "text"; input.maxLength = 200; } else input.maxLength = 2000;
  wrapper.append(input); parent.append(wrapper); return input;
}
function guidedCheckbox(parent, text) {
  const label = node("label", "setup-confirmation"), input = node("input"); input.type = "checkbox"; label.append(input, node("span", "", text)); parent.append(label); return input;
}
function guidedActor(refs) { refs.actor.required = true; if (!refs.actor.reportValidity()) { refs.actor.focus(); return false; } return true; }
function guidedDraft(refs) {
  const details = {phone_opened_url:refs.phoneConfirmed.checked, phone_swedish_entry:refs.phoneConfirmed.checked, display_name:refs.displayName.value.trim(), viewing_distance:refs.distance.value.trim(), palette_reference:refs.palette.value.trim(), readable_qr:refs.readableQR.checked, readable_link:refs.readableLink.checked, readable_counts:refs.readableCounts.checked};
  const phone = [details.phone_opened_url ? "I personally opened the exact configured phone link on a real phone and saw the Swedish name-entry page." : "", refs.phoneNotes.value.trim()].filter(Boolean).join("\n");
  const display = [details.display_name ? `Display: ${details.display_name}.` : "", details.viewing_distance ? `Viewing distance: ${details.viewing_distance}.` : "", details.palette_reference ? `Approved palette/reference: ${details.palette_reference}.` : "", details.readable_qr ? "The QR was readable at the stated distance." : "", details.readable_link ? "The join link was readable at the stated distance." : "", details.readable_counts ? "The joined and completed counts were readable at the stated distance." : "", refs.displayNotes.value.trim()].filter(Boolean).join("\n");
  return {actor:refs.actor.value.trim(), environment_url:refs.url.value, phone_observation:phone, phone_reference:"", phone_confirmed:refs.phoneConfirmed.checked, display_observation:display, display_reference:details.palette_reference, display_confirmed:refs.displayConfirmed.checked, details};
}
function guidedDraftChanged(refs) {
  if (!refs.run) return; refs.dirty = true; refs.editSerial += 1; refs.failure = null; clearTimeout(refs.timer);
  setText(refs.draftStatus, "Unsaved notes — saving on this Mac…");
  refs.timer = setTimeout(() => saveGuidedDraft(refs), 650);
  renderGuidedVerification(refs, refs.run);
}


function guidedSavedObservation(title) {
  const panel=node("section","guided-saved-observation");panel.hidden=true;panel.append(node("h5","",title+" saved for this version"));
  const text=node("p","body-text"),meta=node("p","guided-field-help"),retake=node("button","button button-quiet","Retest "+title.toLowerCase());retake.type="button";panel.append(meta,text,retake);return {panel,text,meta,retake};
}

function loadGuidedDraft(refs, draft) {
  const d=draft||{}, facts=d.details||{};
  refs.actor.value=d.actor||"";if(!refs.actor.value){try{refs.actor.value=localStorage.getItem("delivery.actor")||"";}catch{}}
  refs.phoneConfirmed.checked=Boolean(d.phone_confirmed&&facts.phone_opened_url&&facts.phone_swedish_entry);
  const phonePrefix="I personally opened the exact configured phone link on a real phone and saw the Swedish name-entry page.";
  refs.phoneNotes.value=(d.phone_observation||"").split("\n").filter(line=>line!==phonePrefix).join("\n");
  refs.displayName.value=facts.display_name||"";refs.distance.value=facts.viewing_distance||"";refs.palette.value=facts.palette_reference||"";
  refs.readableQR.checked=Boolean(facts.readable_qr);refs.readableLink.checked=Boolean(facts.readable_link);refs.readableCounts.checked=Boolean(facts.readable_counts);refs.displayConfirmed.checked=Boolean(d.display_confirmed);
  const generated=new Set([`Display: ${facts.display_name}.`,`Viewing distance: ${facts.viewing_distance}.`,`Approved palette/reference: ${facts.palette_reference}.`,"The QR was readable at the stated distance.","The join link was readable at the stated distance.","The joined and completed counts were readable at the stated distance."]);
  refs.displayNotes.value=(d.display_observation||"").split("\n").filter(line=>!generated.has(line)).join("\n");
  refs.url.value=d.environment_url||"";refs.dirty=false;refs.loaded=true;
}

function renderGuidedVerification(refs, run) {
  const view=run?.guided_verification;refs.panel.hidden=!guidedTestingVisible(run);if(refs.panel.hidden)return;
  refs.run=run;refs.project=state.project;const key=`${state.project}/${run.id}/${run.candidate}`;
  if(refs.key!==key){clearTimeout(refs.timer);refs.key=key;refs.selected=view.stage||"check";refs.current=null;refs.failure=null;refs.pending=null;refs.draftHash=view.draft_hash;refs.retakePhone=false;refs.retakeDisplay=false;refs.lastURL=null;refs.acceptConsent.checked=false;loadGuidedDraft(refs,view.draft);}
  const activeQA=run.status==="running"&&run.phase==="qa";
  const terminalQA=["awaiting_acceptance","accepted"].includes(run.status);
  const current=activeQA||terminalQA?"qa":view.stage||"check";
  if(refs.current==="check"&&current==="try"&&refs.selected==="check")refs.selected="try";
  if(refs.current==="record"&&current==="qa"&&refs.selected==="record"&&!refs.dirty)refs.selected="qa";
  refs.current=current;
  const busy=Boolean(refs.pending||state.busy||state.job?.status==="running");
  const finishing=refs.pendingAction==="finish-testing"||["capturing","captured","stopping","stopped","saving"].includes(view.finish?.status);
  setText(refs.status,refs.pending||(activeQA?"Independent QA is working. You can leave this page open; no further click is needed.":run.status==="accepted"?"This version is accepted. Your test history stays available below.":view.reason||"Follow the current step."));
  const earlierSessionFailure = view.finish?.status === "failed" && view.draft_context_current === false && !view.resume_finish;
  setText(refs.error,refs.failure || (!earlierSessionFailure && view.finish?.error) || "");refs.error.hidden=!refs.error.textContent;
  for(const [id,value] of refs.buttons){const item=(view.stages||[]).find(stage=>stage.id===id);const isCurrent=id===current;value.button.setAttribute("aria-current",isCurrent?"step":"false");value.button.setAttribute("aria-expanded",String(refs.selected===id));value.button.classList.toggle("is-selected",refs.selected===id);setText(value.stateText,isCurrent?"Your next step":item?.status==="complete"?"Complete":"Available to review");refs.sections.get(id).hidden=refs.selected!==id;}
  refs.returnToChecks.hidden=!run.checks_history?.supported;
  refs.retestRecord.hidden=run.status!=="accepted"||!run.checks_history?.supported;
  refs.form.hidden=!refs.retestRecord.hidden;
  refs.actor.disabled=finishing||Boolean(view.resume_finish)||activeQA||run.status==="accepted";
  setText(refs.identity,`Version ${run.candidate}\nTechnical proof: ${view.technical?.ready?"passed for this version":"needed"}. Notes and test setup use no AI calls.`);
  const preview=view.preview||run.review_preview||{};const previewActive=["preparing","starting","ready","stopping"].includes(preview.status);
  const technicalCurrent=run.verification_task?.id==="jul-quiz-browser-v1"&&run.verification_task?.candidate===run.candidate;
  refs.stop.hidden=!previewActive||Boolean(view.technical?.ready);refs.stop.disabled=busy||!preview.can_stop;
  refs.prepare.hidden=Boolean(view.technical?.ready)||(technicalCurrent&&["review","reserved","running"].includes(run.verification_task?.status));
  refs.prepare.disabled=busy||previewActive||!run.quiz_verification?.can_prepare;
  setText(refs.checkHelp,view.technical?.ready?"The independent checks passed for this exact version. Continue to Try the app.":previewActive?"The temporary app is holding the project lock. Stop that copy first; your saved notes stay here. Then prepare and run the independent technical checks.":"We run the reviewed technical checks in their own isolated app copy. You don’t need to start a test app first. Preparing and running these checks uses no AI step.");
  if (refs.actor.value.trim()) state.verificationActors.set(`${state.project}/${run.id}`, refs.actor.value.trim());
  const projectChecks = view.project_checks || {};
  refs.refreshChecks.hidden = !projectChecks.needed;
  refs.refreshChecks.disabled = busy || previewActive || !projectChecks.can_run;
  refs.refreshEffects.hidden = !projectChecks.needed;
  setText(refs.refreshEffects, "Re-runs only the already-approved sandboxed commands below and saves new results. Old evidence remains in history. No AI step, repair, acceptance or network permission is added.\n" + (projectChecks.commands || []).map(argv => argv.join(" ")).join("\n"));
  if (projectChecks.needed) {
    refs.prepare.hidden = true;
    setText(refs.checkHelp, "The saved project-check evidence is no longer valid for this environment. First re-run the approved project checks; then prepare fresh technical verification. Your task and approvals remain saved.");
  }
  const guidedCheck = {...(run.verification_task || {}), can_continue:false, can_record:false, can_run:!projectChecks.needed && Boolean(run.verification_task?.can_run)};
  renderHostVerification(refs.technical,{...run,verification_task:guidedCheck});
  if (!view.technical?.ready && ["passed", "recorded"].includes(guidedCheck.status)) {
    setText(refs.technical.status, "Earlier technical result — fresh verification is required");
    setText(refs.technical.instruction, "This saved result cannot unlock the current testing stage. Follow the project-check action above. QA is requested only from Send to QA after all required evidence is ready.");
  } else if (view.technical?.ready) {
    setText(refs.technical.instruction, "Technical checks passed for this version. Continue to Try the app. Phone and projector observations are still separate; QA starts only from Send to QA.");
  }

  const diagnosticFailure=run.quiz_verification?.failure_review || run.quiz_verification?.failure || {};
  refs.diagnostic.hidden=!diagnosticFailure.can_review;
  if(refs.diagnostic.dataset.hash!==String(diagnosticFailure.failure_hash || "")) {refs.diagnosticConsent.checked=false;refs.diagnostic.dataset.hash=diagnosticFailure.failure_hash || "";}
  refs.diagnosticButton.disabled=busy||!diagnosticFailure.can_review||!refs.diagnosticConsent.checked;

  renderReviewPreview(refs.preview,{...run,review_preview:preview});
  refs.toNotes.disabled=busy||!view.technical?.ready;
  const actualURL=preview.status==="ready"&&preview.lan?.status==="enabled"?preview.lan.participant_url:null;
  setText(refs.urlTitle, actualURL ? "Current phone join link" : "Previous phone link — not active for this session");
  setText(refs.sessionHelp, actualURL
    ? "Open this current link on your phone. After the Swedish name-entry page appears, confirm the phone check below."
    : "There is no active phone link for this session. Choose Try the app → Start app → Test on a phone → Review phone access → Enable phone testing. Then return here to use its new link.");
  if(actualURL&&refs.lastURL!==actualURL){const changed=Boolean(refs.url.value&&refs.url.value!==actualURL);refs.url.value=actualURL;refs.lastURL=actualURL;if(changed){refs.phoneConfirmed.checked=false;refs.displayConfirmed.checked=false;guidedDraftChanged(refs);}}
  setText(refs.recordHelp, run.status==="accepted"&&run.checks_history?.supported ? "Software acceptance is preserved. Record your later intended-display observations through the separately reviewed event retest below." : view.event_deferred ? "Software testing and the intended-event display check are separate. Save only observations you actually performed. A phone-only finish can continue to QA; the event display stays pending in Checks & history." : "You can write while the app runs. Saving a draft records no proof. Finish testing will capture this session’s link and QR, stop the temporary app, and save only the observations you confirm.");
  const checks=view.observations?.checks||[];const phoneSaved=checks.find(c=>c.id==="event-phone")?.observation;const displaySaved=checks.find(c=>c.id==="projector-brand")?.observation;
  for(const [saved,record,fieldset,retake] of [[refs.phoneSaved,phoneSaved,refs.phone,refs.retakePhone],[refs.displaySaved,displaySaved,refs.display,refs.retakeDisplay]]){saved.panel.hidden=!record;fieldset.hidden=Boolean(record&&!retake);if(record){setText(saved.meta,`Reported by ${record.actor} · QA still reviews this evidence`);setText(saved.text,record.observation||"");}saved.retake.disabled=busy;}
  const contextKey=JSON.stringify(view.current_draft_context||null);
  if(!view.resume_finish&&view.draft_context_current===false&&refs.contextKey!==contextKey&&(refs.phoneConfirmed.checked||refs.displayConfirmed.checked)){refs.phoneConfirmed.checked=false;refs.displayConfirmed.checked=false;refs.dirty=true;refs.editSerial+=1;setText(refs.draftStatus,"The app session or technical proof changed. Your notes remain; review the new session and confirm the checks again.");}
  refs.contextKey=contextKey;
  if(!refs.dirty&&!refs.saving){refs.draftHash=view.draft_hash;setText(refs.draftStatus,view.draft_hash?"Draft saved on this Mac. A draft is not verification evidence.":"Your notes are editable throughout testing. They are saved as a draft on this Mac.");}
  for(const field of refs.form.querySelectorAll("input,textarea"))if(field!==refs.url)field.disabled=finishing||Boolean(view.resume_finish)||!view.can_save_draft;
  refs.phoneConfirmed.disabled = refs.phoneConfirmed.disabled || !actualURL;
  refs.usePalette.disabled=finishing||Boolean(view.resume_finish)||!view.can_save_draft;
  refs.save.disabled=refs.saving||finishing||Boolean(view.resume_finish)||!view.can_save_draft;
  refs.finish.disabled=busy||refs.saving||refs.dirty||!view.can_finish;
  setText(refs.finish,view.resume_finish?"Retry finishing this test":"Finish testing and save observations");
  setText(refs.finishHelp,view.can_finish?"This captures the owned session’s actual link and QR, stops the temporary app (clearing its test data), and saves only the physical observations you confirm. Unperformed checks stay pending. No AI call is started.":view.stage==="record"?view.reason||"Confirm a test you performed. Other checks can stay pending for later.":"Use Try the app to open a session, then record the checks you personally perform. Notes remain editable even before testing.");
  const finishLabels={capturing:"Capturing this session’s actual link and QR…",captured:"Session proof captured. Preparing to stop the temporary app…",stopping:"Stopping the owned app…",stopped:"App stopped. Saving your confirmed observations…",saving:"Saving your confirmed observations…",completed:"Confirmed observations saved. Any remaining check stays clearly pending.",failed:"Finishing needs attention. Your saved notes remain available."};
  const finishFailure = view.finish?.status === "failed"
    ? `${view.finish.error || "Finishing did not complete."} Your notes are saved. ${view.resume_finish ? "Choose Retry finishing this test to continue from the saved checkpoint." : "Review the current app session in Try the app before retrying."}`
    : null;
  setText(refs.finishProgress, earlierSessionFailure
    ? "The earlier test session did not finish. Your notes remain saved; review and confirm the checks for the current session."
    : finishFailure || finishLabels[view.finish?.status] || "");
  refs.send.hidden=terminalQA||activeQA;refs.send.disabled=busy||!view.can_send_qa;
  setText(refs.qaHelp,activeQA?"QA is reviewing the existing candidate and recorded evidence. This invocation is already running.":run.status==="accepted"?"This exact candidate has been accepted locally.":run.status==="awaiting_acceptance"?"Independent QA has finished. Review its result before accepting this exact version.":view.can_send_qa?"Technical proof and your reported observations are saved. Review them against the acceptance criteria and intended event environment before requesting one independent QA review.":view.qa_reason||run.reason||"Finish the earlier steps. Any missing check is shown in its stage.");
  setText(refs.qaEffect,view.can_send_qa?`Uses one approved QA step. ${view.remaining_calls??0} approved steps remain. Acceptance is a later decision.`:"No additional QA call starts until you explicitly request it and the required evidence is ready.");
  const savedReports = (view.observations?.checks || []).filter(check => check.observation);
  const eventSignature = JSON.stringify(savedReports);
  if (refs.eventReviewBody.dataset.signature !== eventSignature) {
    const firstReports = !refs.eventReviewBody.childElementCount;
    refs.eventReviewBody.replaceChildren(...savedReports.map(check => {
      const section = node("section");
      section.append(node("h5", "", check.title || check.id),
        node("p", "guided-field-help", `Reported by ${check.observation.actor || "the operator"} · QA has not yet accepted this observation`),
        node("p", "guided-qa-result", check.observation.observation || ""));
      return section;
    }));
    refs.eventReviewBody.dataset.signature = eventSignature;
    if (firstReports && savedReports.length) refs.eventReview.open = true;
  }
  refs.eventReview.hidden = !savedReports.length;
  const qaReport=run.verification?.qa||{};const issues=(qaReport.criteria||qaReport.acceptance||[]).filter(item=>!["pass","passed"].includes(item.verdict||item.status));const signature=JSON.stringify(issues);
  if(refs.qaIssues.dataset.signature!==signature){refs.qaIssues.replaceChildren(...issues.map(item=>node("li","",`${item.criterion || item.id || "Criterion"}: ${item.evidence||item.reason||item.verdict||"needs review"}`)));refs.qaIssues.dataset.signature=signature;}
  setText(refs.result, qaReport.summary || (qaReport.status && !["not_run", "running"].includes(qaReport.status) && typeof run.handoff?.qa === "string" ? run.handoff.qa : ""));
  const historySignature = JSON.stringify(view.draft_history || []);
  if (refs.historyBody.dataset.signature !== historySignature) {
    refs.historyBody.replaceChildren(...(view.draft_history || []).map(entry => {
      const item = node("section");
      item.append(node("h5", "wrap-anywhere", `Earlier version ${String(entry.candidate || "").slice(0, 12)}`),
        node("p", "body-text", "Notes only. These observations do not verify the current version."),
        node("p", "body-text", entry.draft?.phone_observation || entry.phone_observation || ""),
        node("p", "body-text", entry.draft?.display_observation || entry.display_observation || ""));
      return item;
    }));
    refs.historyBody.dataset.signature = historySignature;
  }
  refs.history.hidden = !(view.draft_history || []).length;
  renderGuidedRepair(refs.repair, refs, run, busy);
  refs.accept.hidden=run.status!=="awaiting_acceptance";refs.acceptLabel.hidden=refs.accept.hidden;refs.accept.disabled=busy||!refs.acceptConsent.checked;
  refs.acceptConsent.onchange=()=>{refs.accept.disabled=busy||!refs.acceptConsent.checked;};
  if(refs.dirty&&!refs.failure&&!refs.saving&&!busy&&!view.resume_finish&&view.can_save_draft&&!refs.timer)refs.timer=setTimeout(()=>{refs.timer=null;saveGuidedDraft(refs);},650);
}

async function guidedWaitForJob(job) {
  if(!job)return;
  while(job.status==="running"){
    await new Promise(resolve=>setTimeout(resolve,300));
    const response=await api("/api/job");if(!response.job||response.job.id!==job.id)throw new Error("The action status changed. Refresh this task to review the saved result before retrying.");
    job=response.job;state.job=job;renderJob();
  }
  if(job.status==="failed")throw new Error(job.error||"This step did not finish. Your saved notes remain available.");
}

async function saveGuidedDraft(refs) {
  clearTimeout(refs.timer);refs.timer=null;if(!refs.run||refs.saving||!refs.dirty)return;
  if(state.job?.status==="running"){setText(refs.draftStatus,"Notes stay editable. Waiting for the current action before saving this draft…");return;}
  const project=refs.project,id=refs.run.id,key=refs.key,serial=refs.editSerial,draft=guidedDraft(refs);refs.saving=true;
  setText(refs.draftStatus,"Saving your draft on this Mac…");
  try{
    const response=await api(runPath(id,project)+"/actions",{action:"save-test-draft",candidate:refs.run.candidate,draft});
    if(response.job){state.job=response.job;renderJob();await guidedWaitForJob(response.job);}
    const fresh=await api(runPath(id,project));
    if(refs.key===key){refs.draftHash=fresh.run.guided_verification?.draft_hash;if(refs.editSerial===serial){refs.dirty=false;const normalized=fresh.run.guided_verification?.draft||{};if(normalized.phone_confirmed===false)refs.phoneConfirmed.checked=false;if(normalized.display_confirmed===false)refs.displayConfirmed.checked=false;}refs.run=fresh.run;refs.failure=null;if(draft.actor){try{localStorage.setItem("delivery.actor",draft.actor);}catch{}}}
  }catch(error){refs.failure=error.message;setText(refs.draftStatus,"Draft not saved yet. Your notes are still here; choose Save draft to retry.");}
  finally{refs.saving=false;if(state.project===project&&state.run===id&&refs.key===key)renderGuidedVerification(refs,refs.run);}
}

async function guidedAction(refs, body, message) {
  if(refs.pending||state.job?.status==="running")return;
  const project=refs.project,id=refs.run.id;refs.failure=null;refs.pendingAction=body.action;refs.pending=message;const feedback=body.action==="finish-testing"?refs.finishProgress:refs.status;feedback.tabIndex=-1;feedback.focus({preventScroll:true});renderGuidedVerification(refs,refs.run);
  try{const response=await api(runPath(id,project)+"/actions",body);if(response.job){state.job=response.job;renderJob();if(body.action!=="continue-verified")await guidedWaitForJob(response.job);}}
  catch(error){refs.failure=error.message;}
  finally{refs.pending=null;refs.pendingAction=null;if(state.project===project&&state.run===id){await poll();renderGuidedVerification(refs,refs.run);}}
}


function guidedTestingVisible(run) {
  return Boolean(run?.guided_verification?.enabled&&(run.phase==="qa"||(run.phase==="checks"&&state.job?.action==="refresh-project-checks"&&state.job?.run_id===run.id&&state.job?.project_id===state.project)||["awaiting_acceptance","accepted"].includes(run.status)));
}
function guidedNavigationLabel(run) {
  if(run.phase==="checks"&&state.job?.action==="refresh-project-checks")return "View project check progress";
  if(run.status==="running")return "View QA progress";
  if(run.status==="awaiting_acceptance")return "Review QA result";
  return {check:"Open version checks",try:"Open app testing",record:"Record your test",qa:"Review QA readiness"}[run.guided_verification.stage]||"Open Test & verify";
}

function buildGuidedRepair() {
  const panel = node("section", "guided-repair"); panel.hidden = true;
  panel.append(node("h4", "", "Review a source repair"));
  const help = node("p", "body-text"), findings = node("div");
  const prepare = node("button", "button button-quiet", "Prepare repair review"); prepare.type = "button";
  const details = node("pre", "wrap-anywhere guided-repair-details");
  const capacity = node("button", "button button-quiet", "Prepare exact allowance review"); capacity.type = "button";
  const consent = guidedCheckbox(panel, "I approve only the exact allowance shown below. This approval does not start a repair.");
  const approve = node("button", "button button-quiet", "Approve this exact allowance"); approve.type = "button";
  const request = node("button", "button", "Run the reviewed repair, then pause"); request.type = "button";
  panel.append(help, findings, prepare, details, capacity, consent.parentElement, approve, request);
  return {panel, help, findings, prepare, details, capacity, consent, approve, request, signature:null, selections:new Map()};
}
function renderGuidedRepair(repair, refs, run, busy) {
  const selected = run.selected_low_repair || {};
  const recovery = run.qa_recovery || {};
  const generic = !selected.available && Boolean(recovery.can_repair || recovery.can_prepare_capacity || recovery.can_approve_capacity);
  const view = generic ? {...recovery, available:true, can_request:recovery.can_repair,
    findings:run.guided_verification?.qa_status?.findings || [], review:null} : selected;
  repair.panel.hidden = !view.available;
  if (repair.panel.hidden) return;
  setText(repair.help, view.reason || "Choose the reported findings to repair. Preparing a review uses no AI step and changes no source. The engineer runs only after a separate explicit request.");
  const signature = JSON.stringify([run.candidate, view.findings]);
  if (repair.signature !== signature) {
    repair.findings.replaceChildren(); repair.selections.clear(); repair.consent.checked = false;
    for (const finding of view.findings || []) {
      const input = guidedCheckbox(repair.findings, `${finding.severity}: ${finding.path || ""} — ${finding.description || ""}`);
      input.disabled = !finding.selectable; repair.selections.set(finding.index, input);
    }
    repair.signature = signature;
  }
  repair.prepare.hidden = generic;
  repair.prepare.disabled = busy || !view.can_prepare;
  repair.prepare.onclick = () => {
    const indices = [...repair.selections].filter(([,input]) => input.checked).map(([index]) => index);
    if (!indices.length) { refs.failure = "Choose at least one reported finding to prepare its exact repair review."; renderGuidedVerification(refs, run); return; }
    guidedAction(refs, {action:"prepare-selected-low-review", candidate:run.candidate, finding_indices:indices}, "Preparing the exact repair review…");
  };
  const pending = run.extension || run.pending_extension;
  const reviewed = {repair:view.review || null, allowance:pending || null};
  setText(repair.details, view.review || pending ? JSON.stringify(reviewed, null, 2) : generic ? JSON.stringify({candidate:run.candidate, qa_hash:view.qa_hash, findings:view.findings, capacity:view.capacity}, null, 2) : "No repair review is prepared yet.");
  repair.capacity.hidden = !view.can_prepare_capacity;
  repair.capacity.disabled = busy;
  repair.capacity.onclick = () => guidedAction(refs, generic ? {action:"prepare-qa-capacity", candidate:run.candidate, qa_hash:view.qa_hash} : {action:"prepare-selected-low-capacity", candidate:run.candidate, repair_hash:view.review.repair_hash}, "Preparing a separate exact allowance review…");
  if (repair.approvalBinding !== view.extension_hash) {
    repair.consent.checked = false; repair.approvalBinding = view.extension_hash;
  }
  repair.consent.parentElement.hidden = !view.can_approve_capacity;
  repair.approve.hidden = !view.can_approve_capacity;
  repair.approve.disabled = busy || !repair.consent.checked;
  repair.consent.onchange = () => { repair.approve.disabled = busy || !repair.consent.checked; };
  repair.approve.onclick = () => { if (!guidedActor(refs) || !repair.consent.checked) return; guidedAction(refs, {action:"approve-extension", extension_hash:view.extension_hash, actor:refs.actor.value.trim()}, "Recording only this exact allowance…"); };
  repair.request.hidden = !view.can_request;
  repair.request.disabled = busy;
  repair.request.onclick = () => { if (!guidedActor(refs)) return; guidedAction(refs, generic ? {action:"request-qa-corrections", candidate:run.candidate, qa_hash:view.qa_hash, actor:refs.actor.value.trim()} : {action:"request-selected-low-repair", candidate:run.candidate, repair_hash:view.review.repair_hash, actor:refs.actor.value.trim()}, "Running the reviewed repair. Fresh verification will be needed before QA…"); };
}
