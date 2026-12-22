"use strict";
function buildInterruptionRecovery(){
  const panel=section("Review interrupted work");panel.classList.add("interruption-recovery");panel.hidden=true;
  const reason=node("p","body-text"),effects=node("p","body-text"),next=node("p","body-text"),error=node("p","form-error");error.setAttribute("role","alert");error.hidden=true;
  const form=node("form"),actorLabel=node("label","field","Your name"),actor=node("input");actor.type="text";actor.required=true;actor.maxLength=200;actor.autocomplete="name";actorLabel.append(actor);
  const reasonLabel=node("label","field","Recovery note (optional)"),detail=node("textarea");detail.required=false;detail.maxLength=2000;detail.rows=3;reasonLabel.append(detail);
  const label=node("label","setup-confirmation"),consent=node("input");consent.type="checkbox";consent.required=true;
  label.append(consent,node("span","","I reviewed the stopped attempt and unchanged source. Recover its saved state without replaying work or restoring the old approval."));
  const button=node("button","button","Recover saved state · no AI work");button.type="submit";
  form.append(actorLabel,reasonLabel,label,button);
  const technical=node("details","recovery-history"),identity=node("code","identifier");technical.append(node("summary","","Exact attempt and review identity"),identity);
  panel.append(reason,effects,next,error,form,technical);
  const refs={panel,reason,effects,next,error,form,actor,detail,consent,button,identity,run:null,value:null,key:null,pending:false,failure:null};
  form.addEventListener("submit",async event=>{
    event.preventDefault();if(refs.pending||!refs.value?.can_recover||!form.reportValidity())return;
    const project=state.project,id=refs.run.id,value=refs.value;refs.pending=true;refs.failure=null;renderInterruptionRecovery(refs,refs.run);
    try{
      const response=await api(runPath(id,project)+"/actions",{action:"recover-interrupted",review_hash:value.review_hash,actor:actor.value.trim(),reason:detail.value.trim(),confirmed:consent.checked});
      if(response.job){state.job=response.job;renderJob();}rememberActorChoice(actor.value.trim());
    }catch(failure){refs.failure=failure.message;}
    finally{refs.pending=false;if(state.project===project&&state.run===id){try{await poll();}catch(failure){refs.failure=refs.failure||failure.message;}renderInterruptionRecovery(refs,refs.run);}}
  });
  return refs;
}
function renderInterruptionRecovery(refs,run){
  const value=run?.interruption_recovery;refs.run=run;refs.value=value;refs.panel.hidden=!value?.available;if(refs.panel.hidden)return;
  const key=`${run.id}/${value.review_hash||value.reason}`;if(refs.key!==key){refs.key=key;refs.consent.checked=false;refs.detail.value="";refs.failure=null;}
  setText(refs.reason,value.reason||"The old request did not record completion.");setText(refs.effects,value.effect||"");setText(refs.next,value.next||"Recovery remains blocked until its recorded process and source can be checked safely.");
  refs.form.hidden=!value.can_recover;
  refs.error.hidden=!refs.failure;setText(refs.error,refs.failure||"");refs.button.disabled=refs.pending||state.job?.status==="running";
  for(const field of [refs.actor,refs.detail,refs.consent])field.disabled=refs.pending;
  setText(refs.button,refs.pending?"Recovering saved state…":"Recover saved state · no AI work");
  setText(refs.identity,value.review_hash?`Attempt ${value.attempt}\nVersion ${value.candidate}\nReview ${value.review_hash}`:"No recovery approval is available while the process or source is uncertain.");
}
