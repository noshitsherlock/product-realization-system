"use strict";
function buildChecksHistory() {
  const panel = node("details", "detail-section checks-history"); panel.append(node("summary", "", "Checks & history"));
  const reason = node("p", "small muted"), rows = node("div"), history = node("div"), source = node("details");source.append(node("summary","","Original checks & reported observations"));const sourceBody=node("div");source.append(sourceBody);
  const retestStatus=node("p","body-text checks-retest-status");retestStatus.setAttribute("role","status");retestStatus.setAttribute("aria-live","polite");
  const unfinished=node("details","unfinished-retest");unfinished.hidden=true;unfinished.append(node("summary","","Inspect unfinished test"));const unfinishedBody=node("div");unfinished.append(unfinishedBody);
  const form = node("form", "handoff-confirm");
  const selectLabel = node("label", "field", "Check to retest"), select = node("select");
  for(const [id,title] of [["technical","Fixed technical checks"],["event-projector","Intended event display / projector"]]) { const option=node("option","",title);option.value=id;select.append(option); } selectLabel.append(select);
  const actorLabel=node("label","field","Your name for this retest"),actor=node("input");actor.name="retest-actor";actor.required=true;actor.maxLength=120;actorLabel.append(actor);
  const setup=node("button","button button-quiet","Open app testing for an event retest");setup.type="button";
  const eventHelp=node("p","small muted");
  const display=node("fieldset");display.append(node("legend","","Record the intended event display"),node("p","body-text","Open the temporary app, enable its reviewed phone access, and observe the actual intended display at the recorded distance. Return to Checks & history, copy the exact active join link, record what you saw, then review and confirm the retest. Saving captures the owned link and QR before stopping the test app."));
  const fields={};
  for(const [key,title] of [["environment_url","Exact active phone join link"],["display_name","Actual display or projector"],["viewing_distance","Viewing distance"],["palette_reference","Approved visual reference"],["notes","What you observed"]]){const label=node("label","field",title),input=node(key==="notes"?"textarea":"input");input.maxLength=key==="notes"?2000:500;input.name="retest-"+key;label.append(input);display.append(label);fields[key]=input;}
  const confirmations={};
  for(const [key,title] of [["readable_qr","The QR was readable at this distance."],["readable_link","The join link was readable at this distance."],["readable_counts","The progress counts were readable at this distance."],["display_confirmed","I personally tested this intended event display and approve the visual reference."]]) {const label=node("label","setup-confirmation"),input=node("input");input.type="checkbox";label.append(input,node("span","",title));display.append(label);confirmations[key]=input;}
  const review=node("button","button button-quiet","Review retest effects");review.type="button";
  const effects=node("p","body-text");effects.setAttribute("role","status");
  const consentLabel=node("label","setup-confirmation"),consent=node("input");consent.type="checkbox";consent.required=true;consentLabel.append(consent,node("span","","Run only this reviewed retest and preserve earlier results and acceptance."));
  const execute=node("button","button","Run reviewed retest");execute.type="submit";
  const error=node("p","form-error");error.setAttribute("role","alert");error.hidden=true;
  form.append(selectLabel,actorLabel,setup,eventHelp,display,review,effects,consentLabel,execute);panel.append(reason,retestStatus,unfinished,rows,source,form,error,node("h4","","Saved retest history"),history);
  const refs={panel,reason,retestStatus,unfinished,unfinishedBody,rows,source,sourceBody,history,form,select,actor,setup,eventHelp,display,fields,confirmations,review,effects,consent,execute,error,busy:false,key:null,value:null,run:null,reviewed:null,pendingAction:null};
  const invalidate=()=>{refs.reviewed=null;consent.checked=false;setText(effects,"Review first. Opening this view starts no worker, AI call or network access.");updateChecksHistoryButtons(refs);};
  actor.addEventListener("input",invalidate);select.addEventListener("change",invalidate);display.addEventListener("input",()=>{consent.checked=false;updateChecksHistoryButtons(refs);});consent.addEventListener("change",()=>updateChecksHistoryButtons(refs));
  setup.addEventListener("click",()=>{if(setup.disabled)return;state.refs.tabs.select("overview");state.refs.guided.selected="try";renderGuidedVerification(state.refs.guided,refs.run);revealSection(state.refs.guided.sections.get("try"));});
  review.addEventListener("click",()=>{if(!review.disabled&&actor.reportValidity())checksHistoryAction(refs,{action:"review-checks-retest",candidate:refs.run.candidate,check_id:select.value,actor:actor.value.trim()});});
  form.addEventListener("submit",event=>{event.preventDefault();if(execute.disabled||!form.reportValidity())return;const body={action:"run-checks-retest",candidate:refs.run.candidate,check_id:select.value,actor:actor.value.trim(),review_hash:refs.reviewed.review_hash};if(select.value==="event-projector")body.observation={actor:actor.value.trim(),environment_url:fields.environment_url.value.trim(),phone_confirmed:false,phone_observation:"",display_confirmed:confirmations.display_confirmed.checked,display_observation:fields.notes.value.trim(),details:{display_name:fields.display_name.value.trim(),viewing_distance:fields.viewing_distance.value.trim(),palette_reference:fields.palette_reference.value.trim(),readable_qr:confirmations.readable_qr.checked,readable_link:confirmations.readable_link.checked,readable_counts:confirmations.readable_counts.checked}};checksHistoryAction(refs,body);});
  return refs;
}
function updateChecksHistoryButtons(refs){
  if(!refs.value)return;
  const busy=refs.busy||state.busy||state.job?.status==="running",check=refs.value.checks?.find(c=>c.id===refs.select.value),event=refs.select.value==="event-projector";
  refs.display.hidden=!event;refs.setup.hidden=!event;refs.setup.disabled=Boolean(busy||!refs.run.guided_verification?.enabled);
  const sessionReady=refs.run.review_preview?.status==="ready"&&refs.run.review_preview?.lan?.status==="enabled";
  refs.eventHelp.hidden=!event;setText(refs.eventHelp,sessionReady?"The reviewed phone session is active. Record the intended display and review effects before saving.":"Event retest needs an active app with reviewed phone access. Open app testing above, choose Start app → Test on a phone → Review phone access → Enable phone testing, then return here. Your notes stay here.");
  refs.review.disabled=Boolean(busy||!check?.can_retest||!refs.actor.value.trim()||(event&&!sessionReady));
  const observed=!event||(Object.values(refs.confirmations).every(input=>input.checked)&&["environment_url","display_name","viewing_distance","palette_reference"].every(key=>refs.fields[key].value.trim()));
  refs.execute.disabled=Boolean(busy||!check?.can_retest||!refs.reviewed||!refs.consent.checked||!observed);
  renderChecksRetestStatus(refs);
}
function renderChecksRetestStatus(refs){
  const job=state.job;
  const running=refs.pendingAction==="run-checks-retest"||(job?.action==="run-checks-retest"&&job.status==="running"&&job.project_id===state.project&&job.run_id===refs.run.id);
  const incomplete=refs.value.incomplete_operations||[];
  const latest=(refs.value.history||[]).slice(-1)[0];
  let message="";
  if(running)message="This retest is running. Please wait; no additional click is needed.";
  else if(incomplete.length)message="Retest incomplete. Inspect unfinished test below: its notes and attempt files are retained. Review the owned processes before deciding what to do next; this test is never automatically replayed.";
  else if(latest)message=`Saved retest: ${latest.status} · ${latest.check_id} · ${latest.finished_at||latest.started_at||"saved time"}. ${latest.error||""} ${latest.status==="passed"?"Review the saved evidence below. Choose another check only when you want a separate retest.":"Inspect the saved evidence and reason below before reviewing another retest."}`;
  else if(job?.action==="run-checks-retest"&&job.project_id===state.project&&job.run_id===refs.run.id&&job.error)message=`Retest needs attention: ${job.error} Inspect the saved evidence before reviewing another retest.`;
  setText(refs.retestStatus,message);refs.retestStatus.hidden=!message;
  if(running)setText(refs.effects,"This retest is running. Please wait; no additional click is needed.");
  refs.unfinished.hidden=!incomplete.length;
  const signature=JSON.stringify(incomplete);
  if(refs.unfinished.dataset.signature!==signature){refs.unfinished.dataset.signature=signature;refs.unfinishedBody.replaceChildren(...incomplete.map(operation=>{const item=node("section");item.append(node("h4","",`${operation.check_id} · Incomplete`),node("p","body-text",operation.error||"Review this unfinished journal and owned processes. No automatic replay is available."),node("pre","wrap-anywhere small",JSON.stringify(operation,null,2)));return item;}));}
}
function renderChecksHistory(refs,run){
  const value=run.checks_history;refs.panel.hidden=!value;if(!value)return;refs.run=run;refs.value=value;
  const key=`${state.project}/${run.id}/${run.candidate}`;if(refs.key!==key){refs.key=key;refs.reviewed=null;refs.consent.checked=false;}
  setText(refs.reason,value.reason||"Saved results are version-bound. Retesting appends evidence; software acceptance stays preserved. Intended-display observations are reported by the named operator.");refs.form.hidden=!value.supported;
  const signature=JSON.stringify([value.checks,value.history,value.source_history]);
  if(refs.panel.dataset.signature!==signature){refs.panel.dataset.signature=signature;
    refs.rows.replaceChildren(...(value.checks||[]).map(check=>{const row=node("section","check-history-row");row.append(node("h4","",check.title),node("p","body-text",`${check.result||check.status} · ${check.time||"No retest time"}`),node("p","small muted",check.reason||""),node("p","identifier",`Tested version: ${check.candidate}`));const details=node("details");details.append(node("summary","","Environment & attributed evidence"),node("pre","wrap-anywhere small",JSON.stringify({environment:check.environment,evidence:check.evidence},null,2)));row.append(details);if(check.can_retest){const retest=node("button","button button-quiet",`Retest ${check.title.toLowerCase()}`);retest.type="button";retest.addEventListener("click",()=>{refs.select.value=check.id;refs.reviewed=null;refs.consent.checked=false;updateChecksHistoryButtons(refs);revealSection(refs.form);});row.append(retest);}return row;}));
    const originals=value.source_history||{};refs.source.hidden=!value.source_history;
    refs.sourceBody.replaceChildren(node("p","small muted","These preserved reports describe their original tested environment. A computer-only report does not pass the intended-display event item."));
    for(const check of originals.physical_observations||[]){const report=check.observation;if(!report)continue;const item=node("section");item.append(node("h4","",check.title||check.id),node("p","small muted",`Reported by ${report.actor||"operator"} · ${report.recorded_at||report.created_at||"saved observation"}`),node("p","body-text",report.observation||""),node("pre","wrap-anywhere small",JSON.stringify(report,null,2)));refs.sourceBody.append(item);}
    const proof=node("details");proof.append(node("summary","","Preserved technical, QA and acceptance evidence"),node("pre","wrap-anywhere small",JSON.stringify({frozen_checks:originals.frozen_checks,original_qa:originals.original_qa,original_acceptance:originals.original_acceptance},null,2)));refs.sourceBody.append(proof);
    refs.history.replaceChildren(...(value.history||[]).slice().reverse().map(result=>{const item=node("details");item.append(node("summary","",`${result.finished_at||result.started_at} · ${result.check_id} · ${result.status} · ${result.actor}`),node("pre","wrap-anywhere small",JSON.stringify(result,null,2)));return item;}));if(!value.history?.length)refs.history.append(node("p","small muted","No retests recorded. Original QA and acceptance remain in their saved evidence."));
  }
  if(!refs.reviewed)setText(refs.effects,"Review first. Opening this view starts no worker, AI call or network access.");
  updateChecksHistoryButtons(refs);
}
async function checksHistoryAction(refs,body){
  if(refs.busy||state.busy||state.job?.status==="running")return;
  const project=state.project,id=refs.run.id,revision=state.viewRevision;
  refs.busy=true;refs.pendingAction=body.action;state.busy=true;refs.error.hidden=true;updateChecksHistoryButtons(refs);
  try{const response=await api(runPath(id,project)+"/actions",body);if(revision!==state.viewRevision)return;if(body.action==="review-checks-retest"){refs.reviewed=response.review;refs.consent.checked=false;setText(refs.effects,`${response.review.effects}\nVersion: ${response.review.candidate}\nOperator: ${response.review.actor}\nEnvironment: ${JSON.stringify(response.review.environment)}\nReview: ${response.review.review_hash}`);}else{refs.reviewed=null;refs.consent.checked=false;if(response.job){state.job=response.job;renderJob();}}}
  catch(error){if(revision===state.viewRevision){setText(refs.error,error.message);refs.error.hidden=false;}}
  finally{refs.busy=false;refs.pendingAction=null;state.busy=false;if(project===state.project&&id===state.run){await poll();updateChecksHistoryButtons(refs);}}
}
