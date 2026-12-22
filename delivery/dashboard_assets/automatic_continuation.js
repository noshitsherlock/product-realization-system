"use strict";

function buildAutomaticContinuation() {
  const panel = section("Automatic continuation"); panel.hidden = true; panel.classList.add("automatic-continuation");
  const intro = node("p", "body-text", "Let the factory continue the steps you have already reviewed. It stops when a new decision or observation is needed.");
  const status = node("p", "recovery-status"); status.setAttribute("role", "status"); status.setAttribute("aria-live", "polite");
  const reason = node("p", "body-text"), steps = node("ol", "automatic-steps");
  const details = node("details", "detail-section"), facts = node("pre", "wrap-anywhere small");
  details.append(node("summary", "", "Exact steps, limits and verification effects"), facts);
  const prepare = node("button", "button button-quiet", "Review automatic continuation"); prepare.type = "button";
  const form = node("form", "handoff-confirm"), actorLabel = node("label", "field", "Your name for automatic continuation"), actor = node("input"); actor.required = true; actor.maxLength = 200; actor.autocomplete = "name"; actorLabel.append(actor);
  try { actor.value = localStorage.getItem("delivery.actor") || ""; } catch {}
  const consentLabel = node("label", "setup-confirmation"), consent = node("input"), consentText = node("span"); consent.type = "checkbox"; consent.required = true;
  consentText.textContent = "Run only these reviewed steps within the existing allowance. Stop for new decisions; do not accept or publish the result."; consentLabel.append(consent, consentText);
  const start = node("button", "button", "Run approved steps automatically"); start.type = "submit"; form.append(actorLabel, consentLabel, start);
  const pause = node("button", "button button-quiet", "Pause after current operation"); pause.type = "button"; pause.dataset.automaticPause = "true";
  const pauseHint = node("p", "small muted"), error = node("p", "form-error"); error.setAttribute("role", "alert"); error.hidden = true;
  panel.append(intro, status, reason, steps, details, prepare, form, pause, pauseHint, error);
  const refs = {panel, intro, status, reason, steps, details, facts, prepare, form, actorLabel, actor, consent, consentText, start, pause, pauseHint, error, run:null, value:null, pending:null, failure:null, key:null};
  actor.addEventListener("input", () => renderAutomaticContinuation(refs, refs.run));
  consent.addEventListener("change", () => renderAutomaticContinuation(refs, refs.run));
  prepare.addEventListener("click", () => submitAutomaticContinuation(refs, "prepare-automatic-continuation", prepare));
  form.addEventListener("submit", event => { event.preventDefault(); if (!start.disabled && form.reportValidity()) submitAutomaticContinuation(refs, "start-automatic-continuation", start); });
  pause.addEventListener("click", () => submitAutomaticContinuation(refs, "pause-automatic-continuation", pause));
  return refs;
}

async function submitAutomaticContinuation(refs, action, button) {
  if (!refs.run || refs.pending || button.disabled) return;
  const stopping = action === "pause-automatic-continuation";
  if (!stopping && (state.busy || state.job?.status === "running")) return;
  const project = state.project, run = refs.run, value = refs.value;
  let body = {action, candidate:value.candidate};
  if (action === "start-automatic-continuation") Object.assign(body, {review_hash:value.review.review_hash, actor:refs.actor.value.trim(), confirmed:true});
  if (stopping) body = {action, sequence_id:value.journal.id, actor:value.journal.actor};
  reserveActionButton(button); refs.pending = action; refs.failure = null; renderAutomaticContinuation(refs, run);
  try {
    const response = await api(runPath(run.id, project) + "/actions", body, {button});
    if (response.job) { state.job = response.job; renderJob(); }
  } catch (failure) { refs.failure = failure.message; }
  finally {
    refs.pending = null; refreshActionFeedback();
    if (state.project === project && state.run === run.id) { await poll(); renderAutomaticContinuation(refs, refs.run); }
  }
}

function renderAutomaticContinuation(refs, run) {
  if (!run) return;
  refs.run = run; const value = run.automatic_continuation; refs.value = value;
  refs.panel.hidden = !value?.available || ["accepted", "closed_not_accepted", "closed", "retired"].includes(run.status);
  if (refs.panel.hidden) return;
  const review = value.review, journal = value.journal, key = `${run.id}/${review?.review_hash || ""}`;
  if (key !== refs.key) { refs.key = key; refs.consent.checked = false; refs.failure = null; }
  const running = ["reserved", "dispatching", "running", "pause_requested"].includes(value.status);
  const busy = Boolean(refs.pending || state.busy || state.job?.status === "running");
  const names = {off:"Available for this checkpoint", review:"Review the steps before starting", reserved:"Requested; waiting for the worker", dispatching:"Starting the reviewed sequence", running:"The factory is continuing approved work", pause_requested:"Pause requested", paused:"Paused for your next decision", completed:"Approved sequence finished", failed:"Continuation needs attention", interrupted:"Previous execution needs inspection"};
  setText(refs.status, refs.pending ? (refs.pending === "pause-automatic-continuation" ? "Requesting a pause…" : "Sending your request…") : journal?.current_step && running ? journal.current_step : names[value.status] || "Review continuation");
  refs.status.dataset.working = String(Boolean(refs.pending || running)); refs.panel.setAttribute("aria-busy", String(Boolean(refs.pending || running)));
  setText(refs.reason, [value.reason, value.review_hint !== value.reason ? value.review_hint : null].filter(Boolean).join(" ") || "Preparing the review starts no check or AI request. Starting runs only the exact displayed sequence.");
  const binding = review?.binding, stepSignature = JSON.stringify(binding?.steps || []);
  if (refs.steps.dataset.signature !== stepSignature) { refs.steps.dataset.signature = stepSignature; refs.steps.replaceChildren(...(binding?.steps || []).map(text => node("li", "body-text", text))); }
  refs.steps.hidden = !binding;
  const signature = JSON.stringify(review);
  if (refs.facts.dataset.signature !== signature) { refs.facts.dataset.signature = signature; setText(refs.facts, review ? JSON.stringify(review.binding, null, 2) : ""); }
  refs.details.hidden = !review;
  refs.prepare.hidden = !value.can_prepare || value.can_start; refs.prepare.disabled = busy || !value.can_prepare;
  refs.form.hidden = !value.can_start; refs.actor.disabled = busy; refs.consent.disabled = busy;
  refs.start.disabled = busy || !value.can_start || !refs.actor.value.trim() || !refs.consent.checked;
  setText(refs.prepare, refs.pending === "prepare-automatic-continuation" ? "Preparing review…" : "Review automatic continuation");
  setText(refs.start, refs.pending === "start-automatic-continuation" ? "Requesting continuation…" : "Run approved steps automatically");
  refs.pause.hidden = !value.can_pause && value.status !== "pause_requested";
  refs.pause.disabled = Boolean(refs.pending || !value.can_pause);
  setText(refs.pause, refs.pending === "pause-automatic-continuation" || value.status === "pause_requested" ? "Pause requested…" : "Pause after current operation");
  refs.pauseHint.hidden = !running; setText(refs.pauseHint, value.pause_hint || "The current bounded operation finishes safely before pausing.");
  refs.error.hidden = !refs.failure; setText(refs.error, refs.failure || "");
}
