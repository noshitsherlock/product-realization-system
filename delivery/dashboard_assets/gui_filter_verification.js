"use strict";

function buildGuiFilterVerification() {
  const panel = section("Repair and automatically verify GUI filters"); panel.hidden = true;
  const reason = node("p", "body-text"), effects = node("p", "body-text"), status = node("p", "recovery-status"); status.setAttribute("role", "status");
  const detail = node("details", "detail-section"), record = node("pre", "wrap-anywhere small"); detail.append(node("summary", "", "Exact source, criteria, allowance and helper review"), record);
  const form = node("form", "handoff-confirm"), actorLabel = node("label", "field", "Your name for this decision"), actor = node("input"); actor.required = true; actor.maxLength = 120; actorLabel.append(actor);
  try { actor.value = localStorage.getItem("delivery.actor") || ""; } catch {}
  const label = node("label", "setup-confirmation"), consent = node("input"); consent.type = "checkbox"; const consentText = node("span"); label.append(consent, consentText);
  const button = node("button", "button"); button.type = "submit";
  const error = node("p", "form-error"); error.setAttribute("role", "alert"); error.hidden = true;
  form.append(actorLabel, label, button); panel.append(reason, effects, status, detail, error, form);
  const refs = {panel, reason, effects, status, detail, record, form, actorLabel, actor, label, consent, consentText, button, error, value:null, run:null, pending:null, failure:null, key:null};
  actor.addEventListener("input", () => renderGuiFilterVerification(refs, refs.run));
  consent.addEventListener("change", () => renderGuiFilterVerification(refs, refs.run));
  form.addEventListener("submit", async event => {
    event.preventDefault(); if (button.disabled || !form.reportValidity() || state.busy || state.job?.status === "running") return;
    const value = refs.value, project = state.project, id = refs.run.id, body = {action:refs.action, candidate:value.candidate};
    if (refs.action === "prepare-gui-filter-capacity" || refs.action === "request-gui-filter-repair") body.contract_hash = value.contract_hash;
    if (["approve-extension", "request-gui-filter-repair", "register-gui-filter-verification"].includes(refs.action)) body.actor = actor.value.trim();
    if (refs.action === "approve-extension") { delete body.candidate; body.extension_hash = value.extension_hash; }
    if (refs.action === "register-gui-filter-verification") { body.review_hash = value.verification_review.review_hash; body.confirmed = true; }
    reserveActionButton(button); refs.pending = refs.action; refs.failure = null; renderGuiFilterVerification(refs, refs.run);
    try { const response = await api(runPath(id, project) + "/actions", body, {button}); if (response.job) { state.job = response.job; renderJob(); } }
    catch (failure) { refs.failure = failure.message; }
    finally { refs.pending = null; refreshActionFeedback(); if (state.project === project && state.run === id) { await poll(); renderGuiFilterVerification(refs, refs.run); } }
  });
  return refs;
}

function renderGuiFilterVerification(refs, run) {
  if (!run) return;
  const value = run.gui_filter_verification; refs.value = value; refs.run = run;
  refs.panel.hidden = !value?.supported || ["accepted", "awaiting_acceptance", "closed_not_accepted"].includes(run.status);
  if (refs.panel.hidden) return;
  const key = `${run.id}/${value.contract_hash}/${value.status}/${value.extension_hash || ""}/${value.verification_review?.review_hash || ""}`;
  if (refs.key !== key) { refs.key = key; refs.consent.checked = false; refs.failure = null; }
  const readyForQA = value.status === "registered" && Boolean(run.verification_task?.can_continue || value.ready_for_qa);
  setText(refs.reason, readyForQA ? "Automatic GUI verification passed for this exact candidate. Review the saved results, then send this version to independent QA as a separate action." : value.reason || "The original QA findings and all ten criteria stay recorded. The next steps repair the source, collect automatic GUI observations, then request independent QA separately.");
  setText(refs.effects, "Only the reviewed GUI/preferences/README repair is allowed. Verification uses real egui controls with isolated preferences and a controlled inventory at two window sizes. It needs no manual desktop interaction and uses no AI step. It is an equivalent desktop harness, not a physical OS-window test.");
  const signature = JSON.stringify([value.review, value.verification_review]);
  if (refs.record.dataset.signature !== signature) { refs.record.dataset.signature = signature; setText(refs.record, JSON.stringify(value.verification_review || value.review, null, 2)); }
  let action = null, text = "", confirmation = "";
  if (value.can_prepare_capacity) { action = "prepare-gui-filter-capacity"; text = "Review one repair and final QA"; }
  else if (value.can_approve_capacity) { action = "approve-extension"; text = "Approve exact repair allowance"; confirmation = "Approve six cumulative AI steps and two repair rounds. Four steps and one repair are already used. Approval starts no work and refunds nothing."; }
  else if (value.can_request_repair) { action = "request-gui-filter-repair"; text = "Request reviewed source repair"; confirmation = "Start the one reviewed engineer repair and frozen checks, then pause for automatic verification. Do not start independent QA yet."; }
  else if (value.can_prepare_verification) { action = "prepare-gui-filter-verification"; text = "Prepare automatic verification review"; }
  else if (value.can_register_verification) { action = "register-gui-filter-verification"; text = "Register reviewed verification"; confirmation = "Register only the exact displayed helper, source candidate and effects. Registration starts no verification or AI work. Run verification remains a separate action."; }
  refs.action = action; refs.form.hidden = !action;
  refs.actorLabel.hidden = !confirmation; refs.actor.required = Boolean(confirmation); refs.label.hidden = !confirmation; refs.consent.required = Boolean(confirmation); setText(refs.consentText, confirmation);
  const requested = refs.pending || pendingActionForRun(run), job = state.job;
  const running = Boolean(job?.status === "running" && job.run_id === run.id && job.project_id === state.project);
  const busy = Boolean(requested || state.busy || running); refs.panel.setAttribute("aria-busy", String(busy));
  refs.button.disabled = busy || !action || Boolean(confirmation && (!refs.consent.checked || !refs.actor.value.trim()));
  refs.actor.disabled = busy; refs.consent.disabled = busy; refs.status.dataset.working = String(Boolean(requested || running));
  setText(refs.button, requested ? "Sending request…" : text);
  setText(refs.status, requested ? "Sending this exact request. No additional click is needed…" : running ? "The requested operation is running. Follow Activity; no additional click is needed." : readyForQA ? "Verification results are ready to review. Send this version to independent QA separately; no additional verification run is needed." : value.status === "registered" ? "The helper is registered. Choose Run verification in the reviewed verification panel; sending to QA is separate." : "Review and choose the next action. Opening this panel starts no work.");
  refs.error.hidden = !refs.failure; setText(refs.error, refs.failure || "");
}
