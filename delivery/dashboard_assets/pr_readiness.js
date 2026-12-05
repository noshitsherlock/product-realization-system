"use strict";

function safeReadinessURL(value) {
  try { const url = new URL(value); return ["https:", "http:"].includes(url.protocol) && !url.username && !url.password ? url.href : null; }
  catch { return null; }
}

function buildPRReadiness() {
  const panel = node("section", "pr-readiness"); panel.hidden = true;
  const heading = node("h4", "", "PR readiness"); heading.tabIndex = -1;
  panel.append(heading, node("p", "small muted", "Read the selected PR's checks, reviews and conflict status. This uses GitHub only; it requests no AI work and changes no PR."));
  const status = node("p", "handoff-state"); status.setAttribute("role", "status");
  const checked = node("p", "small muted"); const reason = node("p", "handoff-reason");
  const progress = buildHandoffProgress();
  const check = node("button", "button button-quiet", "Check PR readiness"); check.type = "button";
  const body = node("div", "readiness-observation"); const facts = node("dl", "setup-facts readiness-facts");
  const next = node("p", "body-text"); const open = node("a", "button button-quiet"); open.target = "_blank"; open.rel = "noopener noreferrer";
  const issues = node("div", "readiness-issues");
  const checks = node("details", "readiness-checks"); const checksTitle = node("summary"); const checksList = node("ul", "check-list"); checks.append(checksTitle, checksList);
  const reviews = node("details", "readiness-reviews"); const reviewsTitle = node("summary"); const reviewsList = node("ul", "check-list"); reviews.append(reviewsTitle, reviewsList);
  body.append(facts, next, open, issues, checks, reviews);
  panel.append(status, checked, reason, progress.panel, check, body);
  const refs = { panel, heading, status, checked, reason, progress, check, body, facts, next, open, issues, checks, checksTitle, checksList, reviews, reviewsTitle, reviewsList, key: null, value: null, run: null, pendingAction: null, error: null };
  check.addEventListener("click", async () => {
    if (check.disabled || !refs.value?.can_check || state.busy || state.job?.status === "running") return;
    const project = state.project, run = refs.run.id, revision = state.viewRevision;
    const previousChecked = refs.value.snapshot?.checked_at;
    heading.focus({ preventScroll: true });
    refs.pendingAction = "check-pr-readiness"; refs.error = null; state.busy = true; refreshHandoffButtons(); updatePRReadinessButtons(refs);
    try { const response = await api(runPath(run, project)+"/actions", {action: "check-pr-readiness"}); state.job = response.job; renderJob(); await poll(); }
    catch (error) { if (state.project === project && refs.run?.id === run && state.viewRevision === revision) { refs.error = error.message; refs.errorSnapshotAt = previousChecked; updatePRReadinessButtons(refs); } }
    finally { refs.pendingAction = null; state.busy = false; refreshHandoffButtons(); updatePRReadinessButtons(refs); }
  });
  return refs;
}

function updatePRReadinessButtons(refs) {
  if (!refs?.value) return;
  const operation = updateHandoffProgress(refs, ["check-pr-readiness"]);
  refs.check.disabled = Boolean(operation || state.busy || state.job?.status === "running" || !refs.value.can_check);
  refs.status.hidden = Boolean(operation);
  if (refs.error) setText(refs.status, refs.value.snapshot ? "Readiness request failed — saved observation below" : "Readiness request failed");
  setText(refs.reason, refs.error || refs.value.reason || ""); refs.reason.hidden = Boolean(operation) || !refs.reason.textContent;
}

function renderPRReadiness(refs, run) {
  const value = run.pr_readiness; refs.run = run; refs.value = value;
  refs.panel.hidden = !value || (!run.accepted_handoff?.github?.receipt && !value.snapshot);
  if (refs.panel.hidden) return;
  const key = `${state.project}/${run.id}`;
  if (refs.key !== key) { refs.key = key; refs.pendingAction = null; refs.error = null; refs.checks.open = false; refs.reviews.open = false; }
  const snapshot = value.snapshot;
  if (refs.error && snapshot?.checked_at && snapshot.checked_at !== refs.errorSnapshotAt) refs.error = null;
  const labels = {draft: "Draft PR", failing_checks: "Checks need attention", changes_requested: "Changes requested", conflicts: "Merge conflicts reported", pending_checks: "Checks are running or waiting", review_required: "Review is required", unknown: "Readiness is not fully known", changed_head: "PR head changed since acceptance", behind: "PR branch is behind its base", blocked: "GitHub reports a merge blocker", merged: "PR was observed merged", closed: "PR was observed closed", no_observed_blockers: "No observed blockers; confirm on GitHub"};
  setText(refs.status, value.status === "unavailable" ? "Readiness check unavailable" : snapshot ? value.stale ? "Saved readiness observation — check again" : labels[snapshot.status] || "Readiness is not fully known" : "Readiness has not been checked");
  setText(refs.checked, snapshot ? `Last checked ${new Date(snapshot.checked_at).toLocaleString()}${value.stale ? " · Saved context has changed" : ""}` : "No readiness observation is recorded for this PR.");
  refs.body.hidden = !snapshot;
  if (snapshot) {
    const checksLabel = {passing: "Passed", failing: "Failed", pending: "Running or waiting", none: "No checks reported", completed: "Completed — review outcomes", unknown: "Unknown"};
    const reviewsLabel = {approved: "Approved", changes_requested: "Changes requested", required: "Waiting for review", unknown: "Unknown"};
    const conflictsLabel = {clear: "No conflicts reported", conflicting: "Conflicts reported", unknown: "Unknown"};
    const draftLabel = snapshot.pr.draft === true ? " · Draft" : snapshot.pr.draft === false && snapshot.observed === true ? " · Ready for review" : " · Draft status unknown";
    const facts = [["PR", `#${snapshot.pr.number} · ${snapshot.pr.state}${snapshot.pr.state === "open" ? draftLabel : ""}`],
      ["Checks", checksLabel[snapshot.checks.status] || "Unknown"], ["Reviews", reviewsLabel[snapshot.reviews.status] || "Unknown"], ["Conflicts", conflictsLabel[snapshot.conflicts.status] || "Unknown"],
      ["Observed PR head", snapshot.pr.head_sha], ["Readiness data", snapshot.complete ? "Complete response" : "Partial or unknown"]];
    const signature = JSON.stringify(facts);
    if (refs.facts.dataset.signature !== signature) { refs.facts.replaceChildren(); for (const [label, text] of facts) refs.facts.append(node("dt", "", label), node("dd", "wrap-anywhere", String(text || "unknown").replaceAll("_", " "))); refs.facts.dataset.signature = signature; }
    setText(refs.next, snapshot.next_action?.reason || "Review the current PR on GitHub before deciding how to continue.");
    const url = safeReadinessURL(snapshot.next_action?.url || snapshot.pr.url);
    refs.open.hidden = !url; if (url) refs.open.href = url;
    setText(refs.open, snapshot.next_action?.label || "Open PR on GitHub");
    const issues = [...new Set([...(value.issues || []), ...(snapshot.issues || [])])];
    const issueSignature = JSON.stringify(issues);
    if (refs.issues.dataset.signature !== issueSignature) { refs.issues.replaceChildren(...issues.map(issue => node("p", "handoff-reason", issue))); refs.issues.dataset.signature = issueSignature; }
    const checkItems = snapshot.checks.items || []; setText(refs.checksTitle, `Checks (${checkItems.length}${snapshot.checks.complete ? "" : "; partial"})`);
    const checkSignature = JSON.stringify(checkItems);
    if (refs.checksList.dataset.signature !== checkSignature) {
      refs.checksList.replaceChildren(...checkItems.map(item => {
        const row = node("li", "readiness-check-row"); row.append(node("span", "wrap-anywhere", `${item.name} · ${item.status}${item.conclusion ? ` · ${item.conclusion}` : ""}`));
        const link = safeReadinessURL(item.url); if (link) { const a = node("a", "small", "View check"); a.href = link; a.target = "_blank"; a.rel = "noopener noreferrer"; row.append(a); } return row;
      })); refs.checksList.dataset.signature = checkSignature;
    }
    const reviewItems = snapshot.reviews.items || []; setText(refs.reviewsTitle, `Reviews (${reviewItems.length}${snapshot.reviews.complete ? "" : "; partial"})`);
    const reviewSignature = JSON.stringify(reviewItems);
    if (refs.reviewsList.dataset.signature !== reviewSignature) {
      refs.reviewsList.replaceChildren(...reviewItems.map(item => { const row = node("li", "wrap-anywhere", `${item.author || "Reviewer"} · ${item.state}${item.commit ? ` · ${item.commit.slice(0, 12)}` : ""}`); const url = safeReadinessURL(item.url); if (url) { const a = node("a", "small", "View review"); a.href = url; a.target = "_blank"; a.rel = "noopener noreferrer"; row.append(a); } return row; })); refs.reviewsList.dataset.signature = reviewSignature;
    }
  }
  updatePRReadinessButtons(refs);
}
