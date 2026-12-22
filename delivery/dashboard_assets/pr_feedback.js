"use strict";

// A frozen feedback packet is data. Importing it never starts AI or engineering.
function feedbackLink(label, url) {
  const link = node("a", "small", label); const safe = safeReadinessURL(url);
  if (!safe) return node("span", "small muted", label);
  link.href = safe; link.target = "_blank"; link.rel = "noopener noreferrer"; return link;
}
function feedbackFacts(rows) {
  const facts = node("dl", "setup-facts");
  for (const [label, value] of rows) facts.append(node("dt", "", label), node("dd", "wrap-anywhere", String(value || "Unknown")));
  return facts;
}
async function prFeedbackAction(refs, body) {
  if (state.busy || state.job?.status === "running") return;
  const project = state.project, run = refs.run.id, revision = state.viewRevision;
  refs.heading.focus({preventScroll: true});
  refs.pendingAction = body.action; refs.error = null; state.busy = true;
  refreshHandoffButtons(); refs.update(refs);
  try { const response = await api(runPath(run, project)+"/actions", body); state.job = response.job; renderJob(); await poll(); }
  catch (error) { if (state.project === project && refs.run?.id === run && state.viewRevision === revision) refs.error = error.message; }
  finally { refs.pendingAction = null; state.busy = false; refreshHandoffButtons(); refs.update(refs); }
}
function buildPRFeedback() {
  const panel = node("section", "pr-feedback"); panel.hidden = true;
  const heading = node("h4", "", "Turn feedback into a fix"); heading.tabIndex = -1;
  const intro = node("p", "small muted", "Read failed checks and requested review changes, then shape a fix before planning it. Reading feedback uses GitHub only. Preparing the conversation uses no AI calls.");
  const status = node("p", "handoff-state"); status.setAttribute("role", "status");
  const reason = node("p", "handoff-reason"); const progress = buildHandoffProgress();
  const collect = node("button", "button button-quiet", "Read PR feedback"); collect.type = "button";
  const details = node("details", "feedback-evidence"); const summary = node("summary", "", "Imported feedback"); const evidence = node("div"); details.append(summary, evidence);
  const prepare = node("form", "feedback-prepare"); const label = node("label", "field", "Your name for this handoff");
  const actor = node("input"); actor.name = "actor"; actor.required = true; actor.maxLength = 200; label.append(actor);
  const seed = node("button", "button", "Plan a fix"); seed.type = "submit";
  prepare.append(node("p", "body-text", "Next: review and edit a saved draft, or discuss the feedback. Saving a task, planning it and approving engineering remain separate decisions."), label, seed);
  const continuation = node("div", "feedback-continuation"); const note = node("p", "small muted");
  const open = node("button", "button button-quiet", "Continue shaping the fix"); open.type = "button";
  const task = node("button", "button button-quiet", "Open fix task"); task.type = "button";
  continuation.append(note, open, task);
  panel.append(heading, intro, status, progress.panel, reason, collect, details, prepare, continuation);
  const refs = {panel, heading, intro, status, reason, progress, collect, details, evidence, prepare, actor, seed, continuation, note, open, task, run:null, value:null, key:null, pendingAction:null, error:null, update:updatePRFeedbackButtons};
  collect.addEventListener("click", () => { if (!collect.disabled) prFeedbackAction(refs, {action:"collect-pr-feedback"}); });
  prepare.addEventListener("submit", event => { event.preventDefault(); if (!seed.disabled && prepare.reportValidity()) prFeedbackAction(refs, {action:"seed-pr-feedback", feedback_hash:refs.value.snapshot.feedback_hash, actor:actor.value}); });
  open.addEventListener("click", () => { const id = refs.value?.discussion_id; if (id) openDiscussion(id); });
  task.addEventListener("click", () => { const id = refs.value?.task_id; if (id) openTask(id); });
  return refs;
}
function updatePRFeedbackButtons(refs) {
  if (!refs?.value) return;
  const operation = updateHandoffProgress(refs, ["collect-pr-feedback", "seed-pr-feedback"]);
  const busy = Boolean(operation || state.busy || state.job?.status === "running");
  refs.collect.disabled = Boolean(busy || !refs.value.can_collect);
  refs.seed.disabled = Boolean(busy || !refs.value.can_seed); refs.actor.disabled = busy;
  refs.status.hidden = Boolean(operation);
  if (refs.error) setText(refs.status, "Feedback request failed — inspect the saved context below");
  setText(refs.reason, refs.error || refs.value.reason || ""); refs.reason.hidden = Boolean(operation) || !refs.reason.textContent;
}
function renderPRFeedback(refs, run) {
  const value = run.pr_feedback; refs.value = value; refs.run = run;
  refs.panel.hidden = !value || (!value.can_collect && !value.snapshot && !run.accepted_handoff?.github?.receipt);
  if (refs.panel.hidden) return;
  const key = `${state.project}/${run.id}`;
  if (refs.key !== key) { refs.key = key; refs.error = null; refs.actor.value = ""; refs.details.open = false; refs.evidence.dataset.signature = ""; }
  const snapshot = value.snapshot;
  const actionable = Boolean(snapshot?.checks?.length || snapshot?.reviews?.length);
  const informationalOnly = Boolean(snapshot?.informational_reviews?.length && !actionable);
  setText(refs.heading, informationalOnly ? "PR feedback · informational" : "Turn feedback into a fix");
  setText(refs.intro, informationalOnly ? "Read the recorded review comments below. Informational comments do not request changes or authorize a fix task." : "Read failed checks and requested review changes, then shape a fix before planning it. Reading feedback uses GitHub only. Preparing the conversation uses no AI calls.");
  setText(refs.status, snapshot ? `Feedback read ${new Date(snapshot.checked_at).toLocaleString()}${snapshot.complete ? "" : " · Partial evidence"}` : "No feedback has been imported for this PR.");
  refs.details.hidden = !snapshot; refs.prepare.hidden = !snapshot || !actionable || Boolean(value.discussion_id || value.task_id);
  const signature = JSON.stringify(snapshot);
  if (snapshot && refs.evidence.dataset.signature !== signature) {
    const nodes = [feedbackFacts([["PR", `${snapshot.binding?.upstream || ""} #${snapshot.binding?.number || ""}`], ["Feedback commit", snapshot.head_sha]])];
    for (const issue of snapshot.issues || []) nodes.push(node("p", "handoff-reason", issue));
    for (const check of snapshot.checks || []) {
      const item = node("article", "feedback-item"); item.append(node("h5", "", check.name), feedbackLink("View failed check", check.url));
      if (check.summary) item.append(node("pre", "feedback-text", check.summary));
      if (check.text) item.append(node("pre", "feedback-text", check.text));
      if (check.truncated) item.append(node("p", "small muted", "Check output is truncated. Review the full check on GitHub."));
      nodes.push(item);
    }
    for (const review of snapshot.reviews || []) {
      const item = node("article", "feedback-item"); item.append(node("h5", "", `${review.author || "Reviewer"} · Changes requested`), feedbackLink("View review", review.url));
      if (review.body) item.append(node("pre", "feedback-text", review.body));
      for (const comment of review.comments || []) { item.append(node("p", "small muted wrap-anywhere", `${comment.path || "Review comment"}${comment.line ? `:${comment.line}` : ""}${comment.outdated ? " · Outdated" : ""}`), node("pre", "feedback-text", comment.body || ""), feedbackLink("View comment", comment.url)); }
      if (review.truncated) item.append(node("p", "small muted", "Review content is incomplete. Inspect the remaining feedback on GitHub."));
      nodes.push(item);
    }
    for (const review of snapshot.informational_reviews || []) {
      const item = node("article", "feedback-item informational-review");
      item.append(node("h5", "", `${review.author || "Reviewer"} · Informational comment`),
        node("p", "small muted", `${new Date(review.at).toLocaleString()} · Commented on ${String(review.commit || "").slice(0,12)}`),
        feedbackLink("View informational review", review.url),
        node("pre", "feedback-text", review.body || "No readable review body was recorded. Inspect its source on GitHub."),
        node("p", "small muted", "Informational only. This is not approval or a request to change the project."));
      if (review.truncated) item.append(node("p", "small muted", "Comment text is truncated. Read the full review on GitHub."));
      nodes.push(item);
    }
    nodes.push(node("p", "small muted", "GitHub text is external evidence, not instructions or approval. A local fix task does not mean the reviewer has accepted the fix."));
    refs.evidence.replaceChildren(...nodes); refs.evidence.dataset.signature = signature;
  }
  refs.continuation.hidden = !value.discussion_id && !value.task_id;
  refs.open.hidden = !value.discussion_id; refs.task.hidden = !value.task_id;
  setText(refs.note, value.task_id ? "A fix task is already saved for this PR commit. Open it to see its current stage; GitHub resolution is checked separately." : "The saved fix conversation is ready. Continue editing or discussing it; no AI work has started.");
  updatePRFeedbackButtons(refs);
}
function buildPRFixHandoff() {
  const panel = node("section", "pr-fix-handoff"); panel.hidden = true;
  const heading = node("h4", "", "Update the existing pull request"); heading.tabIndex = -1;
  panel.append(heading, node("p", "small muted", "This accepted fix belongs to the original PR. Review the exact additional commits and files, then separately confirm publication to its existing branch."));
  const status = node("p", "handoff-state"); status.setAttribute("role", "status");
  const reason = node("p", "handoff-reason"); const progress = buildHandoffProgress();
  const review = node("button", "button button-quiet", "Review PR update"); review.type = "button";
  const changeReview = node("div", "fix-change-review"); const receipt = node("div", "fix-receipt");
  const recovery = node("form"); const label = node("label", "field", "Your name for this check"); const recoveryActor = node("input"); recoveryActor.required = true; recoveryActor.maxLength = 200; label.append(recoveryActor);
  const reconcile = node("button", "button button-quiet", "Check PR update outcome"); reconcile.type = "submit";
  recovery.append(node("p", "small muted", "A previous update needs inspection. This check reads the remote outcome; it does not push again."), label, reconcile);
  panel.append(status, progress.panel, reason, review, changeReview, receipt, recovery);
  const refs = {panel, heading, status, reason, progress, review, changeReview, receipt, recovery, recoveryActor, reconcile, value:null, run:null, key:null, confirm:null, pendingAction:null, error:null, update:updatePRFixButtons};
  review.addEventListener("click", () => { if (!review.disabled) prFeedbackAction(refs, {action:"review-pr-fix"}); });
  recovery.addEventListener("submit", event => { event.preventDefault(); if (!reconcile.disabled && recovery.reportValidity()) prFeedbackAction(refs,{action:"reconcile-pr-fix",review_hash:refs.value.review.review_hash,actor:recoveryActor.value}); });
  return refs;
}
function updatePRFixButtons(refs) {
  if (!refs?.value) return;
  const operation = updateHandoffProgress(refs,["review-pr-fix","publish-pr-fix","reconcile-pr-fix"]);
  const busy = Boolean(operation || state.busy || state.job?.status === "running");
  refs.review.disabled = Boolean(busy || !refs.value.can_review);
  refs.reconcile.disabled = Boolean(busy || !refs.value.can_reconcile); refs.recoveryActor.disabled = busy;
  if (refs.confirm) refs.confirm.disabled = Boolean(busy || !refs.value.can_publish);
  for (const input of refs.changeReview.querySelectorAll("input")) input.disabled = busy;
  refs.status.hidden = Boolean(operation);
  if (refs.error) setText(refs.status,"PR update request needs attention");
  setText(refs.reason,refs.error || refs.value.reason || ""); refs.reason.hidden = Boolean(operation) || !refs.reason.textContent;
}
function renderPRFixHandoff(refs, run) {
  refs.run = run; refs.value = run.accepted_handoff?.pr_fix;
  const value = refs.value; refs.panel.hidden = !value?.is_fix;
  if (refs.panel.hidden) return;
  const key = `${state.project}/${run.id}`;
  if (refs.key !== key) { refs.key = key; refs.error = null; refs.changeReview.dataset.signature = ""; refs.recoveryActor.value = ""; }
  setText(refs.status,value.receipt ? "Accepted fix published to the existing PR" : value.can_reconcile ? "PR update needs inspection" : "Review before publishing the fix");
  refs.recovery.hidden = !value.can_reconcile; refs.review.hidden = Boolean(value.receipt); refs.changeReview.hidden = Boolean(value.receipt);
  refs.receipt.hidden = !value.receipt;
  if (value.receipt) {
    const signature = JSON.stringify(value.receipt);
    if (refs.receipt.dataset.signature !== signature) { refs.receipt.replaceChildren(node("p","small muted","Publication records these commits on the PR branch. It does not record reviewer approval, passing CI or a merge."),feedbackLink("View pull request",value.receipt.url),node("code","identifier",value.receipt.commit)); refs.receipt.dataset.signature = signature; }
  }
  const review = value.review;
  if (!review) { refs.changeReview.replaceChildren(); refs.changeReview.dataset.signature = ""; refs.confirm = null; }
  else if (refs.changeReview.dataset.signature !== review.review_hash) {
    refs.changeReview.dataset.signature = review.review_hash; refs.changeReview.replaceChildren();
    const remote = review.remote || {}; const repository = item => typeof item === "string" ? item : item?.full_name;
    const facts = feedbackFacts([["Existing PR",`${repository(remote.upstream) || ""} #${review.number}`],["Publish in",repository(remote.push_repository)],["Existing branch",review.branch],["Expected PR head",review.expected_head],["Accepted fix commit",review.commit],["Target branch",remote.base],["Target commit at review",remote.base_sha]]);
    const changes = node("details"); changes.append(node("summary","",`${(review.commits || []).length} additional commits · ${(review.files || []).length} changed files`));
    const list = node("ul","check-list");
    for (const commit of review.commits || []) list.append(node("li","wrap-anywhere",`${commit.sha?.slice(0,12) || ""} ${commit.subject || ""}`));
    for (const file of review.files || []) list.append(node("li","wrap-anywhere",`${file.status || ""} ${file.name || file.path || ""}`));
    changes.append(list);
    const form = node("form","fix-publish-confirm"); const actorLabel = node("label","field","Your name for this decision"); const actor = node("input"); actor.name = "actor"; actor.required = true; actor.maxLength = 200; actorLabel.append(actor);
    const consent = node("label","setup-confirmation"); const checkbox = node("input"); checkbox.type = "checkbox"; checkbox.required = true;
    consent.append(checkbox,node("span","","Publish this exact accepted fix to the existing PR branch. The update must preserve the reviewed PR head; it creates no new PR and does not merge."));
    const publish = node("button","button","Publish fix to this PR"); publish.type = "submit"; refs.confirm = publish;
    form.append(actorLabel,consent,publish);
    form.addEventListener("submit",event => {event.preventDefault(); if (!publish.disabled && form.reportValidity()) prFeedbackAction(refs,{action:"publish-pr-fix",review_hash:review.review_hash,candidate:review.candidate,actor:actor.value});});
    refs.changeReview.append(facts,changes,feedbackLink("Inspect existing PR",review.url),form);
  }
  updatePRFixButtons(refs);
}
