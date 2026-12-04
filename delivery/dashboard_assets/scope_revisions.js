"use strict";
const scopeRevisionDrafts = new Map();

function buildScopeRevision() {
  const panel = node("section", "detail-section scope-revisions"); panel.hidden = true;
  const request = node("details", "scope-revision-request");
  request.append(node("summary", "", "Request changes"));
  const intro = node("p", "body-text", "Something missing or misunderstood? Explain what should change. The product lead will prepare another proposal for you to review before building.");
  const cost = node("p", "small muted");
  const reason = node("p", "handoff-reason"); reason.hidden = true;
  const form = node("form");
  const actorLabel = node("label", "field", "Your name for this change request");
  const actor = node("input"); actor.name = "actor"; actor.required = true; actor.maxLength = 200; actor.autocomplete = "name"; actorLabel.append(actor);
  const feedbackLabel = node("label", "field", "What should change in this scope?");
  const feedback = node("textarea"); feedback.name = "feedback"; feedback.required = true; feedback.maxLength = 4000; feedback.rows = 5;
  feedback.placeholder = "For example: keep this CLI-only, and include a test for an unavailable port."; feedbackLabel.append(feedback);
  const error = node("p", "form-error"); error.setAttribute("role", "alert"); error.hidden = true;
  const progress = node("p", "scope-revision-progress"); progress.setAttribute("role", "status"); progress.hidden = true;
  progress.tabIndex = -1;
  const spinner = node("span", "handoff-spinner"); spinner.setAttribute("aria-hidden", "true");
  const progressText = node("span"); progress.append(spinner, progressText);
  const submit = node("button", "button button-quiet", "Request revised scope"); submit.type = "submit";
  form.append(actorLabel, feedbackLabel, error, progress, submit);
  request.append(intro, cost, reason, form);
  const history = node("details", "scope-revision-history"); history.hidden = true;
  const historyTitle = node("summary"); const records = node("div"); history.append(historyTitle, records);
  panel.append(request, history);
  const refs = { panel, request, cost, reason, form, actor, feedback, error, progress, progressText, spinner, submit, history, historyTitle, records, key: null, pending: false, value: null, run: null };
  for (const input of [actor, feedback]) input.addEventListener("input", () => {
    input.setCustomValidity("");
    if (refs.key) scopeRevisionDrafts.set(refs.key, { actor: actor.value, feedback: feedback.value });
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!refs.value?.can_revise || refs.pending || state.busy || state.job?.status === "running") return;
    actor.setCustomValidity(!actor.value.trim() ? "Enter your name." : new TextEncoder().encode(actor.value).length > 200 ? "Keep your name within 200 bytes." : "");
    feedback.setCustomValidity(!feedback.value.trim() ? "Explain what should change." : new TextEncoder().encode(feedback.value).length > 4000 ? "Keep your feedback within 4,000 bytes; some characters use more than one byte." : "");
    if (!form.reportValidity()) return;
    const project = state.project, run = refs.run.id, key = refs.key;
    const body = { action: "revise-scope", scope_hash: refs.run.scope.scope_hash, actor: actor.value, feedback: feedback.value };
    scopeRevisionDrafts.set(key, { actor: actor.value, feedback: feedback.value });
    refs.pending = true; state.busy = true; error.hidden = true; updateButtons();
    progress.focus({ preventScroll: true });
    try {
      const response = await api(runPath(run, project) + "/actions", body);
      state.job = response.job; renderJob(); await poll();
    } catch (failure) {
      if (refs.key === key) { error.textContent = failure.message; error.hidden = false; }
    } finally { refs.pending = false; state.busy = false; updateButtons(); }
  });
  return refs;
}

function updateScopeRevisionButtons(refs) {
  if (!refs?.value) return;
  const owned = state.job?.status === "running" && state.job.action === "revise-scope" && state.job.project_id === state.project && state.job.run_id === refs.run.id;
  const completed = !refs.pending && state.job?.status === "completed" && state.job.action === "revise-scope" && state.job.project_id === state.project && state.job.run_id === refs.run.id && state.job.outcome?.status === "awaiting_scope";
  const busy = refs.pending || state.busy || state.job?.status === "running";
  refs.submit.disabled = Boolean(busy || !refs.value.can_revise);
  for (const input of [refs.actor, refs.feedback]) input.readOnly = Boolean(refs.pending || owned || refs.run.status !== "awaiting_scope");
  refs.progress.hidden = !(refs.pending || owned || completed);
  refs.spinner.hidden = completed;
  setText(refs.progressText, owned ? "Preparing a revised scope. Building will wait for your review." : completed ? "Revised scope ready. Review the scope and criteria before approving." : "Sending your change request…");
  setText(refs.submit, refs.pending || owned ? "Requesting revision…" : "Request revised scope");
}

function renderScopeRevision(refs, run) {
  const value = run.scope_revision; refs.value = value; refs.run = run;
  const history = value?.history || [];
  refs.panel.hidden = !value || (run.status !== "awaiting_scope" && !history.length);
  if (refs.panel.hidden) return;
  const latest = history.at(-1);
  const pendingRequest = Boolean(latest && latest.status !== "completed" && run.phase === "lead");
  refs.request.hidden = run.status !== "awaiting_scope" && !pendingRequest;
  if (!refs.request.hidden) {
    const key = `${state.project}/${run.id}/${run.scope.scope_hash || latest?.parent_scope_hash}`;
    if (refs.key !== key) {
      refs.key = key; const draft = scopeRevisionDrafts.get(key) || (pendingRequest ? latest : {});
      refs.actor.value = draft.actor || ""; refs.feedback.value = draft.feedback || ""; refs.error.hidden = true;
      if (pendingRequest) refs.request.open = true;
      if (!refs.actor.value) { try { refs.actor.value = localStorage.getItem("delivery.actor") || ""; } catch { /* optional attribution memory */ } }
    }
    setText(refs.cost, `${pendingRequest ? "This request uses" : "Requests"} one AI planning reply. ${value.remaining_calls} of the approved calls remain. Checks, limits and the AI connection stay as reviewed. Engineering needs a separate scope approval.`);
    const reason = pendingRequest ? "Your change request is saved. Follow its recorded progress; opening this page does not repeat the AI call." : value.reason;
    setText(refs.reason, reason || ""); refs.reason.hidden = !reason;
  }
  refs.history.hidden = !history.length;
  setText(refs.historyTitle, `Scope revision history (${history.length})`);
  const signature = JSON.stringify(history);
  if (refs.records.dataset.signature !== signature) {
    const opened = new Set([...refs.records.querySelectorAll("details[open]")].map(item => item.dataset.revision));
    refs.records.replaceChildren();
    for (const record of history) {
      const entry = node("details", "scope-revision-record"); entry.dataset.revision = String(record.id || record.number);
      entry.open = opened.has(entry.dataset.revision);
      const status = record.status === "completed" ? "Ready for review" : record.status === "requested" ? "Requested" : record.status;
      entry.append(node("summary", "", `Revision ${record.number} · ${status}`), node("p", "small muted", `Requested by ${record.actor} · ${record.at}`), node("h4", "", "Requested changes"), node("p", "body-text scope-revision-copy", record.feedback));
      const previous = record.previous_proposal;
      if (previous) {
        entry.append(node("h4", "", "Previous proposal"), node("p", "body-text scope-revision-copy", previous.scope || ""));
        const criteria = node("ul", "criteria");
        for (const criterion of previous.acceptance_criteria || []) criteria.append(node("li", "", criterion));
        entry.append(criteria);
      }
      const identity = node("code", "identifier", record.parent_scope_hash); entry.append(node("p", "small muted", "Historical scope identity — this is not the current approval target."), identity);
      refs.records.append(entry);
    }
    refs.records.dataset.signature = signature;
  }
  updateScopeRevisionButtons(refs);
}
