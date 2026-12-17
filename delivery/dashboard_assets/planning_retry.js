"use strict";
function buildPlanningRetry(){
 const panel=section("Retry interrupted planning");panel.classList.add("planning-retry");panel.hidden=true;
 const reason=node("p","body-text"),effect=node("p","body-text"),status=node("p","recovery-status"),error=node("p","form-error");status.setAttribute("role","status");error.setAttribute("role","alert");error.hidden=true;
 const form=node("form"),actorLabel=node("label","field","Your name for this retry"),actor=node("input");actor.type="text";actor.required=true;actor.maxLength=120;actor.autocomplete="name";actorLabel.append(actor);try{actor.value=localStorage.getItem("delivery.actor")||"";}catch{}
 const label=node("label","setup-confirmation"),consent=node("input");consent.type="checkbox";consent.required=true;label.append(consent,node("span","","Retry this exact failed planning attempt with unchanged source and scope. This uses one approved AI step and keeps the failed attempt in history."));
 const button=node("button","button","Retry planning · 1 AI step");button.type="submit";form.append(actorLabel,label,button);
 const technical=node("details","recovery-history"),identity=node("code","identifier");technical.append(node("summary","","Failed attempt and version identity"),identity);
 panel.append(reason,effect,status,error,form,technical);
 const refs={panel,reason,effect,status,error,form,actor,consent,button,identity,run:null,value:null,key:null,pending:false,failure:null};
 form.addEventListener("submit",async event=>{
  event.preventDefault();if(refs.pending||!refs.value?.available||!form.reportValidity())return;
  const project=state.project,id=refs.run.id,value=refs.value;refs.pending=true;refs.failure=null;renderPlanningRetry(refs,refs.run);
  try{const response=await api(runPath(id,project)+"/actions",{action:"retry-planning",candidate:value.candidate,attempt:value.attempt,review_hash:value.review_hash,actor:actor.value.trim()});if(response.job){state.job=response.job;renderJob();}try{localStorage.setItem("delivery.actor",actor.value.trim());}catch{}}
  catch(failure){refs.failure=failure.message;}
  finally{if(state.project===project&&state.run===id){try{await poll();}catch(failure){refs.failure=refs.failure||failure.message;}refs.pending=false;renderPlanningRetry(refs,refs.run);if(!refs.failure){revealSection(state.refs.guidance.panel);state.refs.guidance.action.focus();}}else refs.pending=false;}
 });
 return refs;
}
function renderPlanningRetry(refs,run){
 const value=run?.planning_retry;refs.run=run;refs.value=value;refs.panel.hidden=!value?.available;if(refs.panel.hidden)return;
 const key=`${run.id}/${value.review_hash}`;if(refs.key!==key){refs.key=key;refs.consent.checked=false;refs.failure=null;}
 setText(refs.reason,value.reason||"The previous planning execution did not produce a verified successful result. Its source and scope are unchanged.");
 setText(refs.effect,value.effect||`Retrying uses one approved AI step. ${value.remaining} step(s) remain. Runtime readiness is checked again before starting.`);
 setText(refs.status,refs.pending?"Checking and requesting this exact planning retry…":"");refs.error.hidden=!refs.failure;setText(refs.error,refs.failure||"");refs.button.disabled=refs.pending||state.job?.status==="running";refs.consent.disabled=refs.pending;
 setText(refs.identity,`Failed attempt ${value.attempt}\nVersion ${value.candidate}\nReview ${value.review_hash}${value.failure ? "\nSaved failure: " + value.failure : ""}`);
}
