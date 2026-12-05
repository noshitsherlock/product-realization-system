"use strict";
function buildGitHubSync() {
  const panel = node("section", "handoff-github github-sync");
  panel.append(node("h4", "", "GitHub updates"), node("p", "small muted", "Check whether your pull request merged and review incoming changes. Checking does not change your local files; updating needs its own confirmation."));
  const status = node("p", "handoff-state"); status.setAttribute("role", "status");
  const reason = node("p", "handoff-reason"); const progress = buildHandoffProgress();
  const facts = node("div", "sync-facts");
  const actions = node("div", "handoff-actions");
  const check = node("button", "button button-quiet", "Check GitHub"); check.type = "button";
  const review = node("button", "button", "Review update"); review.type = "button"; actions.append(check, review);
  const changes = node("div", "sync-review"); const receipt = node("div", "sync-receipt");
  const recovery = node("form", "github-recovery");
  recovery.append(node("p", "small muted", "Inspect the saved update and current Git state. This check never replays file changes or moves your branch automatically."));
  const actorLabel = node("label", "field", "Your name for this inspection"); const recoveryActor = node("input"); recoveryActor.name = "actor"; recoveryActor.required = true; recoveryActor.maxLength = 200; actorLabel.append(recoveryActor);
  const reconcile = node("button", "button button-quiet", "Inspect interrupted update"); reconcile.type = "submit"; recovery.append(actorLabel, reconcile);
  panel.append(status, progress.panel, reason, facts, actions, changes, receipt, recovery);
  const refs = {panel, status, reason, progress, facts, check, review, changes, receipt, recovery, recoveryActor, reconcile, value: null, run: null, confirm: null, actor: null, key: null};
  check.addEventListener("click", () => { if (!check.disabled) githubSyncAction(refs, {action: "check-github-sync"}); });
  review.addEventListener("click", () => { if (!review.disabled) githubSyncAction(refs, {action: "review-github-sync"}); });
  recovery.addEventListener("submit", (event) => { event.preventDefault(); if (!reconcile.disabled && recovery.reportValidity()) githubSyncAction(refs, {action: "reconcile-github-sync", actor: recoveryActor.value}); });
  return refs;
}
function updateGitHubSyncButtons(refs) {
  if (!refs?.value) return;
  const operation = updateHandoffProgress(refs, ["check-github-sync", "review-github-sync", "update-github-sync", "reconcile-github-sync"]);
  refs.status.hidden = Boolean(operation); refs.reason.hidden = Boolean(operation) || !refs.value.reason;
  refs.recovery.hidden = Boolean(operation) || !refs.value.can_reconcile;
  const busy = Boolean(operation) || state.busy || state.job?.status === "running";
  refs.check.disabled = Boolean(busy || !refs.value.can_check);
  refs.review.disabled = Boolean(busy || !refs.value.can_review);
  refs.reconcile.disabled = Boolean(busy || !refs.value.can_reconcile);
  if (refs.confirm) refs.confirm.disabled = Boolean(busy || !refs.value.can_update);
}
function renderSyncFacts(refs, observed) {
  const signature = JSON.stringify(observed || {});
  if (refs.facts.dataset.signature === signature) return;
  refs.facts.dataset.signature = signature; refs.facts.replaceChildren();
  if (!observed) return;
  const facts = node("dl", "setup-facts");
  for (const [label, value] of [["Repository", observed.repository?.full_name], ["Local branch", observed.local?.branch],
    ["Local commit at check", observed.local?.head], ["Upstream branch", observed.remote_branch], ["Upstream commit", observed.remote_sha], ["Checked", observed.checked_at]]) {
    if (value) facts.append(node("dt", "", label), node("dd", "wrap-anywhere", value));
  }
  refs.facts.append(facts);
  if (observed.pr) {
    const labels = {draft: "Draft", open: "Open", closed: "Closed without merge", merged: "Merged"};
    refs.facts.append(node("p", "body-text", `Pull request #${observed.pr.number}: ${labels[observed.pr.state] || "State not verified"}${observed.pr.merged_at ? ` · ${observed.pr.merged_at}` : ""}`));
    if (/^https:\/\/github\.com\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+\/pull\/[1-9][0-9]*$/.test(observed.pr.url || "")) {
      const link = node("a", "small", "View pull request"); link.href = observed.pr.url; link.target = "_blank"; link.rel = "noopener noreferrer"; refs.facts.append(link);
    }
  }
}
function renderSyncReview(refs) {
  const review = refs.value.review; const signature = review?.review_hash || "none";
  if (refs.changes.dataset.signature === signature) return;
  const actorValue = refs.actor?.value || refs.run?.verification?.acceptance?.actor || "";
  refs.changes.dataset.signature = signature; refs.changes.replaceChildren(); refs.confirm = null; refs.actor = null;
  if (!review) return;
  refs.changes.append(node("h5", "", "Review the exact local update"));
  const facts = node("dl", "setup-facts");
  for (const [label, value] of [["From local commit", review.local?.head], ["To upstream commit", review.remote_sha], ["Local branch", review.local?.branch], ["Update review", review.review_hash]]) {
    facts.append(node("dt", "", label), node("dd", "wrap-anywhere", value || ""));
  }
  const history = node("details", "github-history"); history.append(node("summary", "", `${review.commit_count ?? review.commits?.length ?? 0} incoming commits`));
  const commits = node("ul", "github-commits");
  for (const commit of review.commits || []) commits.append(node("li", "wrap-anywhere", `${(commit.sha || "").slice(0,12)} ${commit.subject || ""}`));
  history.append(commits);
  const files = node("div", "handoff-files");
  for (const file of review.changes || []) {
    const entry = node("details", "handoff-file"); entry.append(node("summary", "", `${file.status} · ${file.path}${file.binary ? " · binary" : ""}`));
    entry.append(node("p", "small muted", `${file.old_bytes || 0} → ${file.new_bytes || 0} bytes`));
    if (file.diff) { const diff = node("pre", "handoff-diff", file.diff); diff.tabIndex = 0; entry.append(diff); }
    if (file.truncated) entry.append(node("p", "handoff-reason", "Diff preview is truncated; inspect the full file before confirming."));
    files.append(entry);
  }
  const form = node("form", "github-confirm");
  const actorLabel = node("label", "field", "Your name for this update"); const actor = node("input"); actor.name = "actor"; actor.required = true; actor.maxLength = 200; actor.value = actorValue; actorLabel.append(actor); refs.actor = actor;
  const label = node("label", "setup-confirmation"); const checkbox = node("input"); checkbox.type = "checkbox"; checkbox.required = true;
  label.append(checkbox, node("span", "", "Fast-forward the clean local project to this exact upstream commit. Preserve previous acceptance as history; these incoming changes do not inherit its QA result."));
  const button = node("button", "button", "Update local project"); button.type = "submit"; refs.confirm = button;
  form.append(actorLabel, label, button);
  form.addEventListener("submit", (event) => { event.preventDefault(); if (!button.disabled && form.reportValidity()) githubSyncAction(refs, {action: "update-github-sync", review_hash: review.review_hash, actor: actor.value}); });
  refs.changes.append(facts, history, node("p", "small muted", `${review.changes?.length || 0} changed files. Local changes or a moved upstream branch invalidate this review.`), files, form);
}
function renderGitHubSync(refs, run) {
  const value = run.accepted_handoff?.github_sync; refs.panel.hidden = !value;
  if (!value) return;
  refs.run = run; refs.value = value;
  const key = `${state.project}/${run.id}`;
  if (refs.key !== key) { refs.key = key; refs.recoveryActor.value = run.verification?.acceptance?.actor || ""; }
  const relation = value.check?.relation || value.status;
  const labels = {waiting: "Waiting for the current handoff step to finish", not_checked: "GitHub has not been checked", unconfigured: "Connect the app repository first", needs_setup: "GitHub setup needed", up_to_date: "Local project is up to date", updates_available: "Upstream changes are available", local_ahead: "Local commits are waiting to be shared or merged", diverged: "Local and upstream history have diverged", dirty: "Save or finish local changes before updating", interrupted: "Local update needs inspection", needs_inspection: "Local update needs inspection", updated: "Local project updated", stale: "Local state changed; check GitHub again", unavailable: "GitHub sync needs attention"};
  setText(refs.status, value.can_reconcile ? "Local update needs inspection" : labels[value.status] || labels[relation] || "Check GitHub for the latest source");
  setText(refs.reason, value.reason || ""); refs.reason.hidden = !value.reason;
  if (!value.operation?.active) refs.review.hidden = !value.can_review;
  refs.recovery.hidden = !value.can_reconcile;
  refs.changes.hidden = Boolean(value.can_reconcile);
  renderSyncFacts(refs, value.check); renderSyncReview(refs);
  const receipt = value.receipt; refs.receipt.hidden = !receipt;
  const signature = JSON.stringify(receipt || {});
  if (refs.receipt.dataset.signature !== signature) {
    refs.receipt.dataset.signature = signature; refs.receipt.replaceChildren();
    if (receipt) refs.receipt.append(node("p", "handoff-state", "Recorded local update"), node("code", "identifier", `${receipt.old_head} → ${receipt.new_head}`),
      node("p", "small muted", `Recorded by ${receipt.actor}. The previous acceptance remains historical. Plan new work from this local version; remote changes have their own verification needs.`));
  }
  updateGitHubSyncButtons(refs);
}
async function githubSyncAction(refs, body) {
  if (state.busy || state.job?.status === "running") return;
  const project = state.project, run = refs.run.id, revision = state.viewRevision;
  state.busy = true; refs.pendingAction = body.action; refreshHandoffButtons(); updateGitHubSyncButtons(refs); setNotice("connection-notice", "");
  try { const response = await api(runPath(run, project)+"/actions", body); state.job = response.job; renderJob(); await poll(); }
  catch (error) { if (revision === state.viewRevision) setNotice("connection-notice", error.message, "error"); }
  finally { refs.pendingAction = null; state.busy = false; refreshHandoffButtons(); if (revision === state.viewRevision) updateGitHubSyncButtons(refs); }
}
async function openProjectGitHubSync() {
  await openProjectDelivery();
}
