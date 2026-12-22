"use strict";
const prMergeDrafts = new Map();
function buildPRMerge(){
  const panel=node('section','pr-merge');panel.hidden=true;
  const heading=node('h4','','Review the next GitHub action'),intro=node('p','body-text','Marking a draft ready and merging it are separate reviewed actions. Preparing a review reads GitHub; it changes no remote or local source.');
  const status=node('p','handoff-state'),error=node('p','form-error'),progress=buildHandoffProgress();status.setAttribute('role','status');error.setAttribute('role','alert');error.hidden=true;
  const draft=node('form','pr-merge-draft'),operationLabel=node('label','field','Action to review'),operation=node('select');operation.name='operation';operation.setAttribute('aria-label','Action to review');
  for(const [value,title] of [['ready','Mark a draft ready for review'],['merge','Create a normal merge commit']]){const option=node('option','',title);option.value=value;operation.append(option);}operationLabel.append(operation);
  const emailLabel=node('label','field','Merge author email'),email=node('input');email.name='email';email.type='email';email.maxLength=254;email.autocomplete='email';emailLabel.append(email);
  const emailHint=node('p','small muted','Enter the exact email to associate with this merge. It is permanently recorded in the commit and visible to repository readers. No address is guessed; GitHub determines the author name and enforces its account requirements.');
  const review=node('button','button','Review PR action');review.type='submit';draft.append(operationLabel,emailLabel,emailHint,review);
  const reviewed=node('div','pr-merge-reviewed'),receipt=node('div','pr-merge-receipt');
  const recovery=node('form','pr-merge-recovery'),recoveryLabel=node('label','field','Your name for this inspection'),recoveryActor=node('input');recoveryActor.required=true;recoveryActor.maxLength=200;recoveryLabel.append(recoveryActor);
  const reconcile=node('button','button button-quiet','Check operation outcome');reconcile.type='submit';recovery.append(node('p','body-text','The previous request may have completed. Read its actual GitHub outcome before requesting any further mutation.'),recoveryLabel,reconcile);
  panel.append(heading,intro,progress.panel,status,error,receipt,draft,reviewed,recovery);
  const refs={panel,heading,status,error,progress,draft,operation,email,emailLabel,emailHint,review,reviewed,receipt,recovery,recoveryActor,reconcile,run:null,value:null,key:null,reviewKey:null,receiptKey:null,pending:null,pendingAction:null,failure:null,confirm:null,actor:null,consent:null};
  function remember(){if(refs.key)prMergeDrafts.set(refs.key,{operation:operation.value,email:email.value});updatePRMergeButtons(refs);}
  operation.addEventListener('change',remember);email.addEventListener('input',remember);
  draft.addEventListener('submit',event=>{event.preventDefault();if(!review.disabled&&draft.reportValidity())prMergeAction(refs,{action:'review-pr-merge',operation:operation.value,email:operation.value==='merge'?email.value.trim():''});});
  recovery.addEventListener('submit',event=>{event.preventDefault();if(!reconcile.disabled&&recovery.reportValidity())prMergeAction(refs,{action:'reconcile-pr-merge',actor:recoveryActor.value.trim()});});
  return refs;
}
function prMergeDirty(refs){const review=refs.value?.review;return Boolean(review&&(refs.operation.value!==review.operation||(refs.operation.value==='merge'?refs.email.value.trim():'')!==(review.email||'')));}
function updatePRMergeButtons(refs){
  if(!refs?.value)return;
  const progressOperation=updateHandoffProgress(refs,['review-pr-merge','execute-pr-merge','reconcile-pr-merge']);
  if(progressOperation)setText(refs.progress.label,({'review-pr-merge':'Reading the exact PR review','execute-pr-merge':'Recording the reviewed GitHub operation','reconcile-pr-merge':'Inspecting the previous GitHub outcome'})[progressOperation.action]||'Working…');
  refs.status.hidden=Boolean(progressOperation);
  const job=state.job,live=job?.status==='running'&&job.project_id===state.project&&job.run_id===refs.run?.id&&['review-pr-merge','execute-pr-merge','reconcile-pr-merge'].includes(job.action);
  const busy=Boolean(progressOperation||refs.pending||state.busy||job?.status==='running');refs.panel.setAttribute('aria-busy',String(Boolean(progressOperation||refs.pending||live)));
  refs.review.disabled=busy||!refs.value.can_review;refs.reconcile.disabled=busy||!refs.value.can_reconcile;
  refs.operation.disabled=busy;refs.email.disabled=busy;refs.email.required=refs.operation.value==='merge';refs.emailLabel.hidden=refs.operation.value!=='merge';refs.emailHint.hidden=refs.operation.value!=='merge';
  setText(refs.review,refs.pending==='review-pr-merge'?'Reading the exact PR…':refs.operation.value==='ready'?'Review mark-ready':'Review normal merge');
  if(refs.confirm){refs.confirm.disabled=busy||!refs.value.can_execute||prMergeDirty(refs);setText(refs.confirm,refs.pending==='execute-pr-merge'?'Recording GitHub outcome…':refs.value.review?.operation==='ready'?'Mark ready for review':'Merge reviewed PR');}
  if(refs.actor)refs.actor.disabled=busy;if(refs.consent)refs.consent.disabled=busy;refs.recoveryActor.disabled=busy;
  if(refs.dirty)refs.dirty.hidden=!prMergeDirty(refs);
  refs.error.hidden=!refs.failure;setText(refs.error,refs.failure||'');
  if(refs.pending||live)setText(refs.status,refs.pending==='review-pr-merge'||job?.action==='review-pr-merge'?'Reading GitHub for this exact review…':refs.pending==='reconcile-pr-merge'||job?.action==='reconcile-pr-merge'?'Checking the saved request outcome…':'The reviewed GitHub request is working. Wait for its observed result; do not click again.');
}
function renderPRMerge(refs,run){
  const value=run?.pr_merge;refs.run=run;refs.value=value;
  refs.panel.hidden=!value||(!value.available&&!value.binding&&!value.review&&!value.receipt);if(refs.panel.hidden)return;
  const key=`${state.project}/${run.id}`;
  if(refs.key!==key){refs.key=key;refs.failure=null;const saved=prMergeDrafts.get(key)||value.review||{};refs.operation.value=saved.operation||(run.pr_readiness?.snapshot?.pr?.draft?'ready':'merge');refs.email.value=saved.email||'';refs.reviewKey=null;refs.receiptKey=null;refs.recoveryActor.value=typeof rememberedActor==='function'?rememberedActor():'';}
  if(!refs.pending&&!refs.failure&&state.job?.status==='failed'&&state.job.project_id===state.project&&state.job.run_id===run.id&&['review-pr-merge','execute-pr-merge','reconcile-pr-merge'].includes(state.job.action))refs.failure=state.job.error||'The PR operation stopped. Read its saved result before another action.';
  const review=value.review,receipt=value.receipt;
  if(receipt&&receipt.review_hash===review?.review_hash&&receipt.operation==='ready'&&refs.receiptKey!==JSON.stringify(receipt)&&!prMergeDirty(refs)){
    refs.operation.value='merge';refs.email.value='';prMergeDrafts.set(key,{operation:'merge',email:''});
  }
  refs.draft.hidden=!value.can_review;
  refs.recovery.hidden=!value.can_reconcile;
  const completed=Boolean(receipt&&receipt.review_hash===review?.review_hash&&value.status==='completed');
  refs.reviewed.hidden=!review||completed||value.can_reconcile;
  if(review&&refs.reviewKey!==review.review_hash){
    refs.reviewKey=review.review_hash;refs.reviewed.replaceChildren();
    const observed=review.observed||{},pr=observed.pr||{},account=observed.account||{},repository=observed.repository||{};
    const title=node('h5','',review.operation==='ready'?'Review marking this draft ready':'Review the normal merge');
    const facts=node('dl','setup-facts');
    for(const [label,text] of [['Repository',repository.full_name],['Visibility',repository.private===true?'Private':repository.private===false?'Public':'Unknown'],['GitHub account',[account.name,account.login].filter(Boolean).join(' · ')],['Pull request',`#${pr.number} · ${pr.url||''}`],['Reviewed head',pr.head_sha],['Reviewed base',pr.base_sha],['Operation',review.operation==='ready'?'Mark ready only':'Normal MERGE commit'],...(review.operation==='merge'?[['Merge author email',review.email]]:[]),['Checks',observed.checks?.note||observed.checks?.status],['Reviews',observed.reviews?.note||observed.reviews?.status]])facts.append(node('dt','',label),node('dd','wrap-anywhere',text||'Not observed'));
    const effects=node('details','pr-merge-effects');effects.append(node('summary','','Effects and safeguards'));for(const effect of review.effects||[])effects.append(node('p','small muted',effect));
    const caution=node('p','small muted',review.operation==='ready'?'GitHub offers no atomic version guard for mark-ready. The version is checked before and observed afterward; this action does not merge.':'The head is atomically guarded. The base is checked just before merge but may advance; the actual merge parents and author are recorded. No admin bypass or alternate merge method is used.');
    const dirty=node('p','handoff-reason','Your action or email edits need a new exact review. Nothing is approved by editing.');refs.dirty=dirty;
    const form=node('form','pr-merge-confirm'),actorLabel=node('label','field','Your name for this decision'),actor=node('input');actor.name='actor';actor.required=true;actor.maxLength=200;actor.value=typeof rememberedActor==='function'?rememberedActor():'';actorLabel.append(actor);
    const consentLabel=node('label','setup-confirmation'),consent=node('input');consent.type='checkbox';consent.required=true;consentLabel.append(consent,node('span','',review.operation==='ready'?'Mark this exact reviewed draft ready for review. This does not merge or update local files.':`Merge this reviewed PR using a normal merge commit and ${review.email}. This does not update local files or deploy anything.`));
    const confirm=node('button','button',review.operation==='ready'?'Mark ready for review':'Merge reviewed PR');confirm.type='submit';refs.confirm=confirm;refs.actor=actor;refs.consent=consent;form.append(actorLabel,consentLabel,confirm);
    form.addEventListener('submit',event=>{event.preventDefault();if(!confirm.disabled&&form.reportValidity())prMergeAction(refs,{action:'execute-pr-merge',review_hash:review.review_hash,actor:actor.value.trim()});});
    refs.reviewed.append(title,facts,caution,effects,dirty,form);
  }
  refs.receipt.hidden=!receipt;
  if(receipt&&refs.receiptKey!==JSON.stringify(receipt)){
    refs.receiptKey=JSON.stringify(receipt);const outcome=receipt.outcome||{},commit=outcome.merge_commit;
    refs.receipt.replaceChildren(node('h5','',outcome.state==='merged'?'Normal merge recorded':'Ready for review observed'),node('p','small muted',outcome.confirmation||''));
    if(commit){refs.receipt.append(node('code','identifier',commit.oid),node('p','body-text',`Merge author: ${commit.author?.name||'Name not reported'} · ${commit.author?.email||'Email not reported'}`));if(outcome.base_advanced)refs.receipt.append(node('p','small muted','The base advanced after review; the actual merge parents are recorded.'));}
    refs.receipt.append(node('p','body-text',outcome.state==='merged'?'The merge and local update have separate receipts. Check Local update for the current local status.':'Marking ready did not merge the PR. Enter the exact merge author email to prepare its separate normal-merge review.'));
  }
  setText(refs.status,value.reason||(value.status==='needs_inspection'?'The previous request needs inspection.':completed?'The observed GitHub result is recorded.':review?'Read the exact operation, then confirm separately.':'Prepare a read-only review of the next PR action.'));
  updatePRMergeButtons(refs);
}
async function prMergeAction(refs,body){
  if(refs.pending||state.busy||state.job?.status==='running')return;
  const project=state.project,id=refs.run.id,revision=state.viewRevision;refs.pending=body.action;refs.pendingAction=body.action;refs.failure=null;state.busy=true;refreshHandoffButtons();updatePRMergeButtons(refs);
  try{const response=await api(runPath(id,project)+'/actions',body);if(response.job){state.job=response.job;renderJob();}if(body.actor&&typeof rememberActorChoice==='function')rememberActorChoice(body.actor);await poll();}
  catch(error){if(state.project===project&&refs.run?.id===id&&state.viewRevision===revision)refs.failure=error.message;}
  finally{refs.pending=null;refs.pendingAction=null;state.busy=false;refreshHandoffButtons();if(state.project===project&&refs.run?.id===id&&state.viewRevision===revision){updatePRMergeButtons(refs);try{await poll();}catch(error){refs.failure=refs.failure||error.message;}updatePRMergeButtons(refs);}}
}
