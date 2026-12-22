"use strict";
function buildVerificationPlanning(){
  const panel=section("How this will be verified");panel.classList.add("verification-planning");panel.hidden=true;
  const status=node("p","verification-plan-status");status.setAttribute("role","status");
  const note=node("p","small muted","This describes future checks, not test results. Implementation, actual observations and independent QA still have to pass.");
  const issues=node("ul","verification-plan-issues");
  const rows=node("ol","verification-plan-rows");rows.setAttribute("aria-label","Planned checks by acceptance criterion");
  const capacity=node("section","verification-plan-capacity");const capacityHeading=node("h4","","AI allowance for this plan"),capacityFacts=node("dl","setup-facts"),capacitySummary=node("p","body-text"),capacityEstimate=node("p","body-text"),capacityWarning=node("p","handoff-reason"),assumptions=node("details"),assumptionsList=node("ul","check-list");assumptions.append(node("summary","","How this estimate is calculated"),capacityFacts,assumptionsList);capacity.append(capacityHeading,capacitySummary,capacityEstimate,capacityWarning,assumptions);
  const change=node("button","button button-quiet","Change this plan");change.type="button";
  change.addEventListener("click",()=>{const revision=state.refs?.scopeRevision;if(!revision?.value?.can_revise)return;revision.request.open=true;if(state.refs.nextStepDesk)renderNextStepDesk(state.refs.nextStepDesk,state.detail,state.refs);revealSection(revision.request);revision.feedback.focus({preventScroll:true});});
  const revisionHint=node("p","small muted");
  panel.append(status,note,issues,rows,capacity,change,revisionHint);
  return {panel,status,note,issues,rows,capacity,capacityFacts,capacitySummary,capacityEstimate,capacityWarning,assumptionsList,change,revisionHint,signature:null,value:null};
}
function renderVerificationPlanning(refs,run){
  if(!refs)return;const value=run.verification_planning;refs.value=value;
  refs.panel.hidden=run.status!=="awaiting_scope"||!value;if(refs.panel.hidden)return;
  const enabled=Boolean(value.enabled);const signature=JSON.stringify(value);
  setText(refs.status,!enabled?"This earlier scope has no per-criterion verification plan. Its existing approval rules are unchanged.":value.approval_allowed?"Verification approaches are planned. Review the manual steps and prerequisites before approving.":(run.scope_revision?.can_revise?"Resolve the verification gaps before building. Use Change this plan to request a revised scope.":"Resolve the verification gaps before building. See the planning capacity guidance below; engineering cannot start from this plan."));
  refs.note.hidden=!enabled;refs.rows.hidden=!enabled;refs.capacity.hidden=!enabled;refs.issues.hidden=!enabled;
  refs.change.hidden=!enabled;refs.change.disabled=!run.scope_revision?.can_revise||state.busy||state.job?.status==="running";
  setText(refs.revisionHint,enabled?(run.scope_revision?.can_revise?"Requesting changes uses one remaining AI planning reply and preserves the current scope until its replacement is reviewed.":run.scope_revision?.reason||"A plan change is not currently available. Review the saved task and its remaining allowance."):"");
  if(refs.signature===signature)return;refs.signature=signature;
  refs.issues.replaceChildren(...(value.issues||[]).map(issue=>node("li","handoff-reason",issue)));
  refs.rows.replaceChildren();
  const methods={frozen_checks:"Approved project checks",browser:"Browser observations",source_review:"Source inspection by QA",manual:"Manual observation — you",unresolved:"No supported approach selected"};
  const labels={plannable:"Planned",manual:"Needs your observation later",unresolved:"Needs a plan change",unsupported:"Not available for this project"};
  for(const[rowIndex,row]of(value.rows||[]).entries()){
    const item=node("li","verification-plan-row");item.dataset.state=row.status;
    const heading=node("h4","",`${rowIndex+1}. ${row.criterion}`);const method=node("p","verification-plan-method",`${methods[row.method]||"Unknown approach"} · ${labels[row.status]||"Needs review"}`);
    item.append(heading,method,node("p","body-text",row.assertion||"No observable expected result was recorded."));
    if(row.method==="source_review")item.append(node("p","small muted","Planned code inspection. This cannot prove runtime, device or live-service behavior."));
    if(row.method==="browser")item.append(node("p","small muted","The exact browser check still needs to be prepared, reviewed and run against the built version. Tool availability and prerequisites must be confirmed."));
    if(row.prerequisites?.length){const list=node("ul","check-list");for(const prerequisite of row.prerequisites)list.append(node("li","",prerequisite));item.append(node("p","small verification-plan-prereq","Needed before this check"),list);}
    for(const issue of row.issues||[])item.append(node("p","handoff-reason",issue));refs.rows.append(item);
  }
  const budget=value.budget||{};refs.capacityFacts.replaceChildren();
  setText(refs.capacitySummary,`${budget.used??"Unknown"} of ${budget.limit??"unknown"} approved AI steps used; ${budget.remaining??"unknown"} remain.`);
  const estimate=Number.isInteger(budget.minimum_total)?budget.minimum_total+(budget.repair_reserve??2)+(budget.scope_revision_reserve??1):null;
  setText(refs.capacityEstimate,`The plan needs at least ${budget.minimum_remaining??"unknown"} more steps. Allow roughly ${estimate??"an unknown number of"} total steps for this path, one repair and one scope revision. This is a scenario estimate, not a capacity approval.`);
  refs.capacityWarning.classList.toggle("handoff-reason",budget.shortfall>0);refs.capacityWarning.classList.toggle("small",!(budget.shortfall>0));refs.capacityWarning.classList.toggle("muted",!(budget.shortfall>0));
  for(const[label,text]of[["AI steps already used",budget.used],["Current approved limit",budget.limit],["Steps remaining",budget.remaining],["Planned minimum still needed",budget.minimum_remaining],["Minimum total, including used steps",budget.minimum_total],["Estimate with one repair and one revision",Number.isInteger(budget.minimum_total)?budget.minimum_total+(budget.repair_reserve??2)+(budget.scope_revision_reserve??1):"Not available"],["Optional repair buffer",`${budget.repair_reserve??2} steps`],["Optional scope revision",`${budget.scope_revision_reserve??1} step`]])refs.capacityFacts.append(node("dt","",label),node("dd","",String(text??"Not available")));
  setText(refs.capacityWarning,budget.shortfall>0?`The planned minimum needs ${budget.shortfall} more AI step${budget.shortfall===1?"":"s"} than remain. This is an advisory warning. Scope approval will not increase the allowance.`:"This is a planning estimate, not a guarantee. Further fixes, evidence reviews or failed attempts can use more steps. No allowance changes automatically.");
  refs.capacityWarning.dataset.tone=budget.shortfall>0?"warning":"neutral";
  refs.assumptionsList.replaceChildren(...(budget.assumptions||[]).map(item=>node("li","",item)));
}
