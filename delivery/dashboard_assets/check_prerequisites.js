"use strict";

function buildCheckPrerequisites() {
  const panel = section("Restore missing build dependencies"); panel.hidden = true;
  const reason = node("p", "body-text"), effects = node("p", "body-text"), allowance = node("p", "small muted");
  const status = node("p", "recovery-status"); status.setAttribute("role", "status"); status.setAttribute("aria-live", "polite");
  const error = node("p", "form-error"); error.setAttribute("role", "alert"); error.hidden = true;
  const prepare = node("button", "button", "Review missing dependencies"); prepare.type = "button";
  const details = node("details", "detail-section"), summary = node("summary", "", "Exact download review"), identity = node("pre", "wrap-anywhere small"); details.append(summary, identity);
  const form = node("form", "handoff-confirm"), actorLabel = node("label", "field", "Your name for this recovery"), actor = node("input"); actor.required = true; actor.maxLength = 120; actor.autocomplete = "name"; actorLabel.append(actor);
  try { actor.value = localStorage.getItem("delivery.actor") || ""; } catch {}
  const consentLabel = node("label", "setup-confirmation"), consent = node("input"); consent.type = "checkbox";
  consentLabel.append(consent, node("span", "", "Download the existing reviewed locked dependencies from public crates.io into the local Cargo cache. Keep project files unchanged. This runs no build, test or AI request."));
  const download = node("button", "button", "Download reviewed dependencies"); download.type = "button";
  const retry = node("button", "button button-quiet", "Retry approved checks"); retry.type = "submit";
  const retryHelp = node("p", "small muted", "Retry uses the same offline checks and current code. It uses no AI step or repair round and pauses before verification or QA. You can also retry if the missing cache was restored separately.");
  form.append(actorLabel, consentLabel, download, retryHelp, retry); panel.append(reason, effects, allowance, status, error, prepare, details, form);
  const refs = { panel, reason, effects, allowance, status, error, prepare, details, identity, form, actor, consent, consentLabel, download, retry, retryHelp, value:null, run:null, key:null, pending:null, failure:null };
  prepare.addEventListener("click", () => { if (!prepare.disabled) checkPrerequisiteAction(refs, "prepare-check-prerequisites"); });
  consent.addEventListener("change", () => updateCheckPrerequisiteButtons(refs));
  actor.addEventListener("input", () => updateCheckPrerequisiteButtons(refs));
  download.addEventListener("click", () => { if (!download.disabled && actor.reportValidity()) checkPrerequisiteAction(refs, "restore-check-prerequisites"); });
  form.addEventListener("submit", event => { event.preventDefault(); if (!retry.disabled && actor.reportValidity()) checkPrerequisiteAction(refs, "retry-prerequisite-checks"); });
  return refs;
}

function updateCheckPrerequisiteButtons(refs) {
  const value = refs.value || {}, busy = Boolean(refs.pending || state.busy || state.job?.status === "running");
  refs.prepare.disabled = busy || !value.can_prepare;
  refs.download.disabled = busy || !value.can_restore || !value.review?.review_hash || !refs.consent.checked || !refs.actor.value.trim();
  refs.retry.disabled = busy || !value.can_retry || !refs.actor.value.trim();
  refs.consent.disabled = busy; refs.actor.disabled = busy;
  refs.prepare.hidden = !value.can_prepare;
  refs.form.hidden = !value.can_restore && !value.can_retry && !value.review;
  refs.download.hidden = !value.review || value.status === "restored";
  refs.consentLabel.hidden = refs.download.hidden;
  const requested = refs.pending || pendingActionForRun(refs.run);
  const action = requested || (state.job?.status === "running" && state.job.project_id === state.project && state.job.run_id === refs.run?.id ? state.job.action : null);
  refs.panel.setAttribute("aria-busy", String(Boolean(action)));
  refs.status.dataset.working = String(Boolean(action)); refs.status.setAttribute("aria-busy", String(Boolean(action)));
  for (const [button, id, label] of [[refs.prepare,"prepare-check-prerequisites","Review missing dependencies"], [refs.download,"restore-check-prerequisites","Download reviewed dependencies"], [refs.retry,"retry-prerequisite-checks","Retry approved checks"]]) {
    const active = action === id; if (active) reserveActionButton(button); button.dataset.working = String(active); button.setAttribute("aria-busy", String(active));
    setText(button, active ? actionButtonLabel(id, Boolean(requested)) : label);
  }
}

function renderCheckPrerequisites(refs, run) {
  const job = state.job, currentAction = job?.status === "running" && job.run_id === run.id && job.project_id === state.project ? job.action : null;
  const requested = refs.pending || pendingActionForRun(run);
  const live = ["prepare-check-prerequisites", "restore-check-prerequisites", "retry-prerequisite-checks"].includes(requested || currentAction);
  const observed = run?.check_prerequisites;
  const value = observed?.available ? observed : live && refs.run?.id === run.id && refs.value ? refs.value : observed || {};
  refs.run = run; refs.value = value; refs.panel.hidden = !value.available && !live;
  if (refs.panel.hidden) return;
  const key = `${run.id}/${value.candidate}/${value.review?.review_hash || "unreviewed"}`;
  if (key !== refs.key) { refs.key = key; refs.consent.checked = false; refs.failure = null; }
  setText(refs.reason, requested ? "Your request is being sent. Wait for the factory to acknowledge it; no extra click is needed." : live ? "Your requested dependency recovery is running. Please wait for its result; no extra click or AI request is needed." : value.reason || "The offline checks stopped because a locked dependency is missing. Your code and previous work are saved.");
  const remaining = Number.isInteger(value.calls_total) && Number.isInteger(value.calls_used) ? ` Your AI allowance still has ${Math.max(0, value.calls_total - value.calls_used)} step(s) left; this recovery uses none.` : "";
  setText(refs.effects, value.status === "unsupported" ? "This prerequisite needs a separately reviewed setup. No download, check or AI request can start from this recovery." : `The existing lockfile contains ${value.packages_count || "the reviewed"} public packages across platforms. The download fills the local cache without changing your project. Download and check retry are separate; neither uses an AI step or repair round.${remaining}`);
  setText(refs.allowance, Number.isInteger(value.calls_used) && Number.isInteger(value.calls_total)
    ? `${value.calls_used} of ${value.calls_total} AI steps used · ${Math.max(0, value.calls_total - value.calls_used)} remain. ${value.fixes_used || 0} earlier repair round(s) stay recorded; this recovery adds none.` : "");
  refs.details.hidden = !value.review && !value.operation;
  const record = { review:value.review || null, operation:value.operation || null }, signature = JSON.stringify(record);
  if (refs.identity.dataset.signature !== signature) { refs.identity.dataset.signature = signature; setText(refs.identity, JSON.stringify(record, null, 2)); }
  const action = requested || currentAction;
  const labels = requested ? { "prepare-check-prerequisites":"Requesting the dependency review…", "restore-check-prerequisites":"Requesting the download. Waiting for the factory to acknowledge it…", "retry-prerequisite-checks":"Requesting the approved checks. Waiting for the factory to acknowledge them…" } : { "prepare-check-prerequisites":"Preparing the exact dependency review. No download or AI request is running…", "restore-check-prerequisites":"Downloading the reviewed locked dependencies. Please wait; no additional click is needed…", "retry-prerequisite-checks":"Running the exact approved offline checks. No AI request or repair round is running…" };
  setText(refs.status, labels[action] || (value.status === "restored" ? "Dependencies downloaded. Retry the approved checks next; QA has not started." : value.status === "restore_failed" ? "The dependency download stopped. Review its saved result before preparing another attempt." : value.status === "interrupted" ? "A dependency download is unfinished. Inspect the saved operation before continuing; it will not restart automatically." : "This recovery starts only when you choose an action."));
  refs.error.hidden = !refs.failure; setText(refs.error, refs.failure || ""); updateCheckPrerequisiteButtons(refs);
}

async function checkPrerequisiteAction(refs, action) {
  if (refs.pending || state.busy || state.job?.status === "running") return;
  const project = state.project, id = refs.run.id, value = refs.value;
  const body = { action, candidate:value.candidate };
  if (action !== "prepare-check-prerequisites") body.actor = refs.actor.value.trim();
  if (action === "restore-check-prerequisites") { body.review_hash = value.review.review_hash; body.confirmed = true; }
  const button = action === "restore-check-prerequisites" ? refs.download : action === "retry-prerequisite-checks" ? refs.retry : refs.prepare;
  reserveActionButton(button);
  refs.pending = action; refs.failure = null; renderCheckPrerequisites(refs, refs.run);
  try { const response = await api(runPath(id, project) + "/actions", body, {button}); if (response.job) { state.job = response.job; renderJob(); } }
  catch (failure) { refs.failure = failure.message; }
  finally {
    refs.pending = null;
    refreshActionFeedback();
    if (state.project === project && state.run === id) { try { await poll(); } catch (failure) { refs.failure ||= failure.message; } renderCheckPrerequisites(refs, refs.run); }
  }
}
