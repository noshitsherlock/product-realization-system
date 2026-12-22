"use strict";
const acceptedDrafts = new Map();
const handoffActionLabels = {
  "collect-pr-feedback": "Reading failed checks and requested changes", "seed-pr-feedback": "Preparing the saved fix conversation",
  "review-pr-fix": "Reviewing the exact PR update", "publish-pr-fix": "Publishing the reviewed fix to the existing PR", "reconcile-pr-fix": "Inspecting the PR update outcome",
  "check-pr-readiness": "Reading PR checks, reviews and merge status",
  "review-commit": "Preparing the local change review", "create-commit": "Creating the local commit",
  "review-github": "Checking the GitHub destination", "publish-github": "Preparing publication",
  "reconcile-github": "Checking the saved publication outcome", "check-github-sync": "Checking GitHub for updates",
  "review-github-sync": "Preparing the incoming change review", "update-github-sync": "Updating the reviewed local project",
  "reconcile-github-sync": "Inspecting the saved local update"
};
function buildHandoffProgress() {
  const panel = node("div", "handoff-progress"); panel.hidden = true; panel.setAttribute("role", "status");
  const spinner = node("span", "handoff-spinner"); spinner.setAttribute("aria-hidden", "true");
  const content = node("div"); const label = node("p", "handoff-progress-label");
  content.append(label, node("p", "small muted", "This step is running. Please wait; no additional click is needed."));
  panel.append(spinner, content); return {panel, label};
}
function handoffOperation(refs, actions) {
  if (!refs?.run || refs.key !== `${state.project}/${refs.run.id}`) return null;
  const saved = refs.value?.operation;
  if (saved?.active && actions.includes(saved.action)) return saved;
  const job = state.job;
  if (job?.status === "running" && job.project_id === state.project && job.run_id === refs.run.id && actions.includes(job.action)) {
    return {action: job.action, label: handoffActionLabels[job.action], active: true};
  }
  if (refs.pendingAction && actions.includes(refs.pendingAction)) return {action: refs.pendingAction, label: "Sending the request…", active: true};
  return null;
}
function updateHandoffProgress(refs, actions) {
  const operation = handoffOperation(refs, actions);
  if (refs?.progress) { refs.progress.panel.hidden = !operation; if (operation) setText(refs.progress.label, operation.label || "Working…"); }
  if (refs?.panel) refs.panel.setAttribute("aria-busy", String(Boolean(operation)));
  return operation;
}
function refreshHandoffButtons() {
  if (typeof updateProjectDeliveryButtons === "function") updateProjectDeliveryButtons();
  if (state.refs?.acceptedHandoff) updateAcceptedButtons(state.refs.acceptedHandoff);
}
function buildAcceptedHandoff() {
  const panel = section("Try and save the accepted version"); panel.classList.add("accepted-handoff"); panel.hidden = true;
  const intro = node("p", "body-text", "Acceptance is recorded. Try the app, review the complete source changes, then explicitly save a local Git commit.");
  const reason = node("p", "handoff-reason"); reason.setAttribute("role", "status"); const progress = buildHandoffProgress();
  const preview = node("section", "handoff-preview"); preview.append(node("h4", "", "Run the app"));
  const previewState = node("p", "handoff-state"); previewState.setAttribute("role", "status"); const previewHelp = node("p", "small muted");
  const actions = node("div", "handoff-actions"); const start = node("button", "button", "Start preview"); start.type = "button";
  const open = node("a", "button", "Open preview"); open.target = "_blank"; open.rel = "noopener noreferrer";
  const stop = node("button", "button button-quiet", "Stop preview"); stop.type = "button"; const restart = node("button", "button button-quiet", "Restart preview"); restart.type = "button";
  actions.append(start, open, stop, restart); preview.append(previewState, previewHelp, actions);
  const logs = node("details", "handoff-logs"); logs.append(node("summary", "", "Preview activity")); const followLabel = node("label", "small handoff-follow"); const follow = node("input"); follow.type = "checkbox"; followLabel.append(follow, node("span", "", "Follow new output")); const output = node("pre"); output.tabIndex = 0; logs.append(followLabel, output); preview.append(logs);
  const commit = node("section", "handoff-commit"); commit.append(node("h4", "", "Review changes and save locally"), node("p", "small muted", "Review the full accepted source against the current Git HEAD. This includes local work already present in that accepted version. Your existing staging must be clean."));
  const committed = node("div", "handoff-committed"); const form = node("form", "handoff-draft");
  const fields = {};
  for (const [name, label, multiline, limit] of [["message", "Commit message", true, 4000], ["author_name", "Commit author name", false, 200], ["author_email", "Commit author email", false, 254]]) {
    const wrapper = node("label", "field", label); const input = node(multiline ? "textarea" : "input"); input.name = name; input.required = true; input.maxLength = limit;
    if (multiline) input.rows = 3; else input.type = name === "author_email" ? "email" : "text";
    fields[name] = input; wrapper.append(input); form.append(wrapper);
  }
  form.append(node("p", "small muted", "Author details apply to this commit. Your Git configuration stays as it is.")); const review = node("button", "button", "Review changes"); review.type = "submit"; form.append(review);
  const changeReview = node("div", "handoff-change-review"); const draftWarning = node("p", "small handoff-reason"); draftWarning.hidden = true; draftWarning.textContent = "Your edits need a fresh review. Choose Review changes again.";
  commit.append(committed, form, draftWarning, changeReview); const github = buildGitHubHandoff(); const githubSync = buildGitHubSync(); const prFix = buildPRFixHandoff(); panel.append(intro, reason, progress.panel, preview, commit, github.panel, prFix.panel, githubSync.panel);
  const refs = { panel, intro, reason, progress, previewState, previewHelp, start, open, stop, restart, logs, output, follow, committed, form, fields, review, changeReview, draftWarning, github, githubSync, prFix, value: null, run: null, key: null, confirm: null };
  for (const [button, action] of [[start, "preview-start"], [stop, "preview-stop"], [restart, "preview-restart"]]) button.addEventListener("click", () => acceptedAction(refs, { action, candidate: refs.value.candidate }));
  form.addEventListener("input", () => { if (refs.key) acceptedDrafts.set(refs.key, Object.fromEntries(new FormData(form))); updateAcceptedButtons(refs); });
  form.addEventListener("submit", (event) => { event.preventDefault(); if (!form.reportValidity() || refs.review.disabled) return; acceptedAction(refs, { action: "review-commit", ...Object.fromEntries(new FormData(form)) }); });
  const delivery = node("button", "button button-quiet", "Continue in Delivery & GitHub"); delivery.type = "button";
  delivery.addEventListener("click", async () => { const id = refs.run?.id; await openProjectDelivery(); if (id) await selectProjectDelivery(id); });
  commit.append(delivery);
  return refs;
}
function updateAcceptedButtons(refs) {
  if (!refs?.value) return;
  updateGitHubButtons(refs.github);
  updateGitHubSyncButtons(refs.githubSync); updatePRFixButtons(refs.prFix);
  const operation = updateHandoffProgress(refs, ["review-commit", "create-commit"]);
  refs.reason.hidden = Boolean(operation) || !refs.value.reason;
  const busy = Boolean(operation) || state.busy || state.job?.status === "running";
  const value = refs.value; const preview = value.preview || {}; const active = ["preparing", "starting", "ready", "stopping"].includes(preview.status);
  refs.start.disabled = Boolean(busy || !preview.supported || value.reason || active);
  refs.stop.disabled = Boolean(busy || !active); refs.restart.disabled = Boolean(busy || !active || preview.status !== "ready");
  refs.review.disabled = Boolean(busy || !value.can_review || active);
  const review = value.review; const current = Object.fromEntries(new FormData(refs.form));
  const dirty = Boolean(review && ["message", "author_name", "author_email"].some((key) => String(current[key] || "").trim() !== String(key === "message" ? review.message : review.author?.[key === "author_name" ? "name" : "email"] || "")));
  refs.draftWarning.hidden = !dirty;
  if (refs.confirm) refs.confirm.disabled = Boolean(busy || dirty || !value.can_review || active || !review);
}
function renderCommitReview(refs, review) {
  const signature = review?.review_hash || "none";
  if (refs.changeReview.dataset.signature === signature) return;
  refs.changeReview.dataset.signature = signature; refs.changeReview.replaceChildren(); refs.confirm = null;
  if (!review) return;
  const heading = node("h4", "", "Exact local commit review"); const facts = node("dl", "setup-facts");
  for (const [label, value] of [["Parent", review.parent || "First commit · no parent"], ["Branch", review.branch], ["Author", `${review.author.name} <${review.author.email}>`], ["Message", review.message]]) facts.append(node("dt", "", label), node("dd", "wrap-anywhere", value));
  const files = node("div", "handoff-files");
  for (const file of review.changes || []) {
    const entry = node("details", "handoff-file"); entry.append(node("summary", "", `${file.status} · ${file.path}${file.binary ? " · binary" : ""}`));
    entry.append(node("p", "small muted", `Before: ${file.old_bytes} bytes; after: ${file.new_bytes} bytes.`));
    if (file.sha256) entry.append(node("code", "identifier", file.sha256));
    if (file.diff) { const diff = node("pre", "handoff-diff", file.diff); diff.tabIndex = 0; entry.append(diff); }
    if (file.truncated) entry.append(node("p", "handoff-reason", "Diff preview is truncated. Inspect the complete file locally before committing."));
    files.append(entry);
  }
  const note = node("p", "small muted", `${review.changes?.length || 0} changed files. Renames appear as removed and added files. Binary content is represented by its size and hash.`);
  const identity = node("details", "handoff-identities"); identity.append(node("summary", "", "Candidate and review identity"));
  const identities = node("dl", "setup-facts");
  for (const [label, value] of [["Accepted candidate", review.candidate], ["Git tree", review.tree], ["Review hash", review.review_hash]]) identities.append(node("dt", "", label), node("dd", "wrap-anywhere", value));
  identity.append(identities);
  const form = node("form", "handoff-confirm"); const actorLabel = node("label", "field", "Your name for this decision"); const actor = node("input"); actor.name = "actor"; actor.required = true; actor.maxLength = 200; actor.value = refs.run?.verification?.acceptance?.actor || ""; actorLabel.append(actor);
  const label = node("label", "setup-confirmation"); const checkbox = node("input"); checkbox.type = "checkbox"; checkbox.required = true; label.append(checkbox, node("span", "", "Save every listed change in a local commit. Publication remains a separate decision."));
  const button = node("button", "button", "Create local commit"); button.type = "submit"; refs.confirm = button;
  form.append(actorLabel, label, button); form.addEventListener("submit", (event) => { event.preventDefault(); if (button.disabled || !form.reportValidity()) return; acceptedAction(refs, { action: "create-commit", candidate: review.candidate, review_hash: review.review_hash, actor: actor.value }); });
  refs.changeReview.append(heading, facts, note, files, identity, form);
}
function renderAcceptedHandoff(refs, run) {
  if (!refs) return;
  const value = run.accepted_handoff; refs.panel.hidden = !value?.accepted;
  if (!value?.accepted) return;
  refs.run = run; refs.value = value;
  setText(refs.intro, value.status === "historical" ? "This accepted result is preserved as history. The local project now has different source or Git history; use GitHub updates to inspect the current project." : "Acceptance is recorded. Try the app, review the complete source changes, then explicitly save a local Git commit.");
  const key = `${state.project}/${run.id}`;
  if (refs.key !== key) {
    refs.key = key; const defaults = acceptedDrafts.get(key) || {
      message: value.review?.message ?? (run.title || "Save accepted version"),
      author_name: value.review?.author?.name ?? value.identity?.name ?? "",
      author_email: value.review?.author?.email ?? value.identity?.email ?? ""
    };
    for (const [name, input] of Object.entries(refs.fields)) input.value = defaults[name] || "";
  }
  setText(refs.reason, value.reason || ""); refs.reason.hidden = !value.reason;
  const preview = value.preview || {}; const labels = { unsupported: "Use the manual run instructions", not_started: "Preview has not started", preparing: "Preparing the accepted app…", starting: "Starting the local app…", ready: preview.kind === "api" ? "API preview is running locally" : "Preview is running locally", stopping: "Stopping the owned preview…", stopped: "Preview stopped", failed: "Preview needs attention", interrupted: "Previous preview needs inspection" };
  setText(refs.previewState, labels[preview.status] || "Preview unavailable");
  setText(refs.previewHelp, preview.error || preview.reason || (preview.kind === "api" ? "Open the local API response. Preview data is temporary and is discarded when stopped." : "This is a temporary copy of the accepted app. Data entered here is discarded when stopped. Use the project README for normal persistent use."));
  const active = ["preparing", "starting", "ready", "stopping"].includes(preview.status);
  refs.start.hidden = active; refs.stop.hidden = !active; refs.restart.hidden = preview.status !== "ready";
  const ready = preview.status === "ready" && /^http:\/\/127\.0\.0\.1:[0-9]+\//.test(preview.url || ""); refs.open.hidden = !ready;
  if (ready) refs.open.href = preview.url; else refs.open.removeAttribute("href");
  const logs = [preview.logs?.stdout, preview.logs?.stderr].filter(Boolean).join("\n"); const position = refs.output.scrollTop;
  setText(refs.output, logs || "No preview output recorded."); refs.output.scrollTop = refs.follow.checked ? refs.output.scrollHeight : position; refs.logs.hidden = !logs && !active;
  const saved = value.commit; refs.form.hidden = Boolean(saved); refs.changeReview.hidden = Boolean(saved); refs.committed.hidden = !saved;
  if (saved && refs.committed.dataset.commit !== saved.commit) { refs.committed.dataset.commit = saved.commit; refs.committed.replaceChildren(node("p", "handoff-state", "Accepted version saved in Git"), node("code", "identifier", saved.commit), node("p", "small muted", `Local commit recorded by ${saved.actor}. Publishing and deployment remain separate actions.`)); }
  renderCommitReview(refs, value.review); renderGitHubHandoff(refs.github, run); renderGitHubSync(refs.githubSync, run); renderPRFixHandoff(refs.prFix, run); updateAcceptedButtons(refs);
}
async function acceptedAction(refs, body) {
  if (state.busy || state.job?.status === "running") return;
  const project = state.project; const run = refs.run.id; const revision = state.viewRevision;
  state.busy = true; refs.pendingAction = body.action; updateAcceptedButtons(refs); setNotice("connection-notice", "");
  try { const response = await api(runPath(run, project) + "/actions", body); state.job = response.job; renderJob(); }
  catch (error) { if (revision === state.viewRevision) setNotice("connection-notice", error.message, "error"); }
  finally { refs.pendingAction = null; state.busy = false; if (revision === state.viewRevision) updateAcceptedButtons(refs); await poll(); }
}
