"use strict";
function completionReviewNeeded(run) {
  return Boolean(run?.software_completion?.supported && !run.software_completion.approved && run.software_completion.can_review);
}
function buildSoftwareCompletion() {
  const panel = section("Software completion & event readiness"); panel.classList.add("software-completion"); panel.hidden = true;
  const status = node("p", "task-current"), event = node("p", "body-text"), reason = node("p", "small muted");
  status.setAttribute("role", "status");
  const criteria = node("details", "detail-section"); criteria.append(node("summary", "", "Review the acceptance change"));
  const original = node("p", "body-text"), revised = node("p", "body-text"), deferred = node("p", "body-text");
  criteria.append(node("h4", "", "Original AC-09 — preserved"), original, node("h4", "", "Software AC-09"), revised, node("h4", "", "Before the event — Pending"), deferred);
  const identity = node("pre", "wrap-anywhere small"); criteria.append(identity);
  const form = node("form", "handoff-confirm");
  const label = node("label", "field", "Your name for this acceptance change"), actor = node("input"); actor.required = true; actor.maxLength = 120; actor.autocomplete = "name"; actor.name = "completion-actor"; label.append(actor);
  const review = node("button", "button button-quiet", "Review acceptance change"); review.type = "button";
  const effects = node("p", "small muted", "Review saves the exact source, scope, checks and operator binding. Approval changes only the software acceptance criterion above. The original scope and evidence stay preserved; intended-display testing stays pending. No AI call, source edit or network access starts.");
  const consentLabel = node("label", "setup-confirmation"), consent = node("input"); consent.type = "checkbox"; consent.required = true;
  consentLabel.append(consent, node("span", "", "I approve this exact reviewed acceptance change and the separate pending event item."));
  const approve = node("button", "button", "Approve acceptance change"); approve.type = "submit";
  const error = node("p", "form-error"); error.setAttribute("role", "alert"); error.hidden = true;
  form.append(label, review, effects, consentLabel, approve); panel.append(status, event, reason, criteria, form, error);
  const refs = {panel,status,event,reason,criteria,original,revised,deferred,identity,form,actor,review,consent,approve,error,busy:false,key:null,value:null,run:null};
  actor.addEventListener("input", () => { consent.checked = false; updateCompletionButtons(refs); });
  consent.addEventListener("change", () => updateCompletionButtons(refs));
  review.addEventListener("click", () => { if (!review.disabled && actor.reportValidity()) completionAction(refs, {action:"review-software-completion",candidate:refs.run.candidate,actor:actor.value.trim()}); });
  form.addEventListener("submit", event => { event.preventDefault(); if (!approve.disabled && form.reportValidity()) completionAction(refs,{action:"approve-software-completion",candidate:refs.run.candidate,actor:actor.value.trim(),review_hash:refs.value.review.review_hash}); });
  return refs;
}
function updateCompletionButtons(refs) {
  if (!refs.value) return;
  const busy = refs.busy || state.busy || state.job?.status === "running";
  refs.review.disabled = Boolean(busy || !refs.value.can_review || !refs.actor.value.trim());
  refs.approve.disabled = Boolean(busy || !refs.value.can_approve || !refs.consent.checked || refs.value.review?.actor !== refs.actor.value.trim());
}
function renderSoftwareCompletion(refs, run) {
  const value = run.software_completion; refs.panel.hidden = !value?.supported; if (refs.panel.hidden) return;
  refs.run = run; refs.value = value;
  const key = `${state.project}/${run.id}/${run.candidate}`;
  if (refs.key !== key) { refs.key = key; refs.actor.value = value.review?.actor || ""; refs.consent.checked = false; }
  const hash = value.review?.review_hash || "";
  if (refs.panel.dataset.review !== hash) { refs.panel.dataset.review = hash; refs.consent.checked = false; }
  setText(refs.status, value.software_status === "complete" ? "Software complete" : value.approved ? "Software acceptance change approved — QA and acceptance remain" : "Software acceptance change needs your review");
  setText(refs.event, `Before the event: ${value.event_status === "passed" ? "Passed" : value.event_status === "failed" ? "Failed" : "Pending"}. Planned event: Monday, 14 December 2026. A computer-only report does not verify the intended event display.`);
  setText(refs.reason, value.reason || ""); refs.reason.hidden = !value.reason;
  setText(refs.original, value.original_criterion); setText(refs.revised,value.revised_criterion); setText(refs.deferred,value.event_item);
  const binding = value.amendment || value.review;
  setText(refs.identity, binding ? `Version: ${binding.candidate}\nOriginal scope: ${binding.original_scope_hash}\nDefinition: ${binding.definition_digest}\nProposal: ${binding.proposal_digest}\nChecks: ${binding.checks_digest}\nOperator: ${binding.actor}\n${value.approved ? "Amendment" : "Review"}: ${binding.amendment_hash || binding.review_hash}\n${binding.delegation || ""}` : `Version: ${run.candidate}\nReview to inspect the exact original scope and check bindings.`);
  refs.form.hidden = value.approved; updateCompletionButtons(refs);
}
async function completionAction(refs, body) {
  if (refs.busy || state.busy || state.job?.status === "running") return;
  const project = state.project, id = refs.run.id, revision = state.viewRevision;
  refs.busy = true; state.busy = true; updateCompletionButtons(refs); refs.error.hidden = true;
  try { await api(runPath(id,project)+"/actions",body); }
  catch(error) { if (revision === state.viewRevision) { setText(refs.error,error.message); refs.error.hidden = false; } }
  finally { refs.busy = false; state.busy = false; if (project === state.project && id === state.run) { await poll(); updateCompletionButtons(refs); } }
}
