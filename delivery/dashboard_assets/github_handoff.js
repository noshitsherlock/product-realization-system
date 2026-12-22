"use strict";
const githubDrafts = new Map();
const githubFields = [
  ["upstream", "Repository receiving the pull request", "owner/repository", 220],
  ["push_repository", "Repository you can push to", "Same repository, or your existing fork", 220],
  ["base", "Target branch", "Use the repository’s default branch", 200],
  ["branch", "New feature branch", "factory/your-task", 200],
  ["title", "Pull request title", "Describe the accepted change", 200],
  ["body", "Pull request description", "What changed and how it was verified", 8000]
];
function buildGitHubHandoff() {
  const panel = node("section", "handoff-github");
  panel.append(node("h4", "", "Share for review"), node("p", "small muted", "Save the accepted version locally first, then optionally share it. Publishing sends committed history to GitHub and opens a draft pull request; merging is a separate decision."));
  const status = node("p", "handoff-state"); status.setAttribute("role", "status");
  const reason = node("p", "handoff-reason"); const progress = buildHandoffProgress();
  const help = node("p", "small muted");
  const receipt = node("div", "github-receipt");
  const form = node("form", "github-draft"); const fields = {};
  for (const [name, label, placeholder, maximum] of githubFields) {
    const wrapper = node("label", "field", label);
    const input = node(name === "body" ? "textarea" : "input");
    input.name = name; input.maxLength = maximum; input.placeholder = placeholder;
    input.required = name !== "base"; input.spellcheck = ["title", "body"].includes(name);
    if (name === "body") input.rows = 5; else input.type = "text";
    wrapper.append(input); form.append(wrapper); fields[name] = input;
  }
  form.append(node("p", "small muted", "Uses your signed-in GitHub CLI account. Review contacts GitHub to check repository access, branch history and the proposed destination; it publishes nothing."));
  const review = node("button", "button", "Review GitHub handoff"); review.type = "submit"; form.append(review);
  const warning = node("p", "handoff-reason", "Your edits need a new review before publication."); warning.hidden = true;
  const changeReview = node("div", "github-review");
  const recovery = node("form", "github-recovery");
  recovery.append(node("p", "small muted", "An earlier publication needs inspection. Check GitHub for the exact saved branch and pull request. This check is read-only and never retries a push or creates a pull request."));
  const recoveryActorLabel = node("label", "field", "Your name for this check");
  const recoveryActor = node("input"); recoveryActor.name = "actor"; recoveryActor.required = true; recoveryActor.maxLength = 200; recoveryActorLabel.append(recoveryActor);
  const reconcile = node("button", "button button-quiet", "Check publication outcome"); reconcile.type = "submit";
  recovery.append(recoveryActorLabel, reconcile);
  panel.append(status, progress.panel, reason, help, receipt, form, warning, changeReview, recovery);
  const refs = {panel, status, reason, progress, help, receipt, form, fields, review, warning, changeReview, recovery, recoveryActor, reconcile, value: null, run: null, key: null, confirm: null};
  form.addEventListener("input", () => { if (refs.key) githubDrafts.set(refs.key, Object.fromEntries(new FormData(form))); updateGitHubButtons(refs); });
  form.addEventListener("submit", (event) => {
    event.preventDefault(); if (refs.review.disabled || !form.reportValidity()) return;
    githubAction(refs, {action: "review-github", ...Object.fromEntries(new FormData(form))});
  });
  recovery.addEventListener("submit", (event) => {
    event.preventDefault(); if (reconcile.disabled || !recovery.reportValidity()) return;
    githubAction(refs, {action: "reconcile-github", review_hash: refs.value.review?.review_hash || refs.value.review_hash, actor: recoveryActor.value});
  });
  return refs;
}
function githubRepository(value) { return typeof value === "string" ? value : value?.full_name || value?.repository || ""; }
function githubReviewFields(review) {
  return {...review, upstream: githubRepository(review.upstream), push_repository: githubRepository(review.push_repository),
    base: review.requested_base ?? review.base ?? ""};
}
function githubDraftChanged(refs) {
  if (!refs.value?.review) return false;
  const review = githubReviewFields(refs.value.review); const draft = Object.fromEntries(Object.entries(refs.fields).map(([name, input]) => [name, input.value]));
  return githubFields.some(([key]) => {
    const reviewed = key === "base" ? (review.requested_base ?? review.base) : review[key];
    return (draft[key] || "").trim() !== String(reviewed || "").trim();
  });
}
function updateGitHubButtons(refs) {
  if (!refs?.value) return;
  const operation = updateHandoffProgress(refs, ["review-github", "publish-github", "reconcile-github"]);
  refs.status.hidden = Boolean(operation); refs.reason.hidden = Boolean(operation) || !refs.value.reason;
  refs.recovery.hidden = Boolean(operation) || !refs.value.can_reconcile;
  const busy = Boolean(operation) || state.busy || state.job?.status === "running";
  refs.review.disabled = Boolean(busy || !refs.value.can_review);
  const changed = githubDraftChanged(refs); refs.warning.hidden = Boolean(operation) || !changed || Boolean(refs.value.receipt || refs.value.can_reconcile || !refs.value.can_review);
  if (refs.confirm) {
    refs.confirm.disabled = Boolean(busy || (refs.value.can_review && changed) || !refs.value.can_publish);
    const branchPublished = refs.value.status === "branch_published";
    setText(refs.confirm, branchPublished ? "Create draft pull request" : "Publish branch and open draft PR");
    if (refs.confirmCopy) setText(refs.confirmCopy, branchPublished
      ? "Create a draft pull request for the reviewed commit on the already-published branch. The target branch stays unchanged."
      : "Publish the exact reviewed commit and history to this new branch and open a draft pull request. The target branch stays unchanged.");
  }
  for (const input of Object.values(refs.fields)) input.disabled = Boolean(operation);
  refs.reconcile.disabled = Boolean(busy || !refs.value.can_reconcile);
}
function renderGitHubReview(refs) {
  const review = refs.value.review;
  if (!review) { refs.changeReview.replaceChildren(); refs.changeReview.dataset.signature = ""; refs.confirm = null; return; }
  if (refs.changeReview.dataset.signature === review.review_hash) return;
  refs.changeReview.dataset.signature = review.review_hash; refs.changeReview.replaceChildren(); refs.confirm = null;
  const facts = node("dl", "setup-facts");
  const upstream = review.upstream, push = review.push_repository;
  for (const [label, value] of [["Pull request to", githubRepository(upstream)], ["Publish branch in", githubRepository(push)],
    ["Visibility", push?.visibility || (push?.private === true ? "Private" : push?.private === false ? "Public" : review.visibility || "See repository review")],
    ["Target branch", review.base], ["New feature branch", review.branch], ["Accepted commit", review.commit], ["Target commit at review", review.base_sha]]) {
    facts.append(node("dt", "", label), node("dd", "wrap-anywhere", String(value || "")));
  }
  const commits = review.commits || []; const history = node("details", "github-history");
  history.append(node("summary", "", `${review.commit_count ?? commits.length} committed changes in the pull request`));
  const list = node("ul", "github-commits");
  for (const commit of commits) list.append(node("li", "wrap-anywhere", typeof commit === "string" ? commit : `${(commit.sha || "").slice(0,12)} ${commit.subject || commit.message || ""}`));
  history.append(node("p", "small muted", "Publication includes this commit and its reachable Git history. Check the full range, including any earlier local work."), list);
  const description = node("div", "github-description"); description.append(node("h5", "", review.title || "Draft pull request"), node("pre", "github-body", review.body || "No description."));
  const identity = node("details", "handoff-identities"); identity.append(node("summary", "", "Publication review identity"), node("code", "identifier", review.review_hash));
  const form = node("form", "github-confirm");
  const actorLabel = node("label", "field", "Your name for this decision"); const actor = node("input"); actor.name = "actor"; actor.required = true; actor.maxLength = 200; actor.value = refs.run?.verification?.acceptance?.actor || ""; actorLabel.append(actor);
  const label = node("label", "setup-confirmation"); const checkbox = node("input"); checkbox.type = "checkbox"; checkbox.required = true;
  refs.confirmCopy = node("span"); label.append(checkbox, refs.confirmCopy);
  const button = node("button", "button", refs.value.status === "branch_published" ? "Create draft pull request" : "Publish branch and open draft PR"); button.type = "submit"; refs.confirm = button;
  form.append(actorLabel, label, button);
  form.addEventListener("submit", (event) => { event.preventDefault(); if (button.disabled || !form.reportValidity()) return;
    githubAction(refs, {action: "publish-github", review_hash: review.review_hash, candidate: review.candidate, actor: actor.value}); });
  refs.changeReview.append(node("h5", "", "Review before publishing"), facts, history, description, identity, form);
}
function renderGitHubHandoff(refs, run) {
  const value = run.accepted_handoff?.pr_fix?.is_fix ? null : run.accepted_handoff?.github; refs.panel.hidden = !value;
  if (!value) { refs.value = null; refs.run = run; }
  if (!value) return;
  refs.run = run; refs.value = value;
  const key = `${state.project}/${run.id}`;
  if (refs.key !== key) {
    refs.key = key; const draft = githubDrafts.get(key) || (value.review ? githubReviewFields(value.review) : value.defaults) || {};
    for (const [name, input] of Object.entries(refs.fields)) input.value = draft[name] || "";
    refs.recoveryActor.value = run.verification?.acceptance?.actor || "";
  }
  const savedLocally = Boolean(run.accepted_handoff.commit || run.accepted_handoff.status === "matches_head");
  if (savedLocally && !refs.savedLocally && !githubDrafts.has(key)) {
    const saved = value.review ? githubReviewFields(value.review) : value.defaults;
    for (const [name, input] of Object.entries(refs.fields)) input.value = saved?.[name] || "";
  }
  refs.savedLocally = savedLocally;
  setText(refs.status, value.status === "waiting" ? "Waiting for the current handoff step to finish" : value.receipt ? "Pull request created" : !savedLocally ? "Save the accepted version locally first" : value.status === "branch_published" ? "Branch published; create its draft pull request next" : value.can_reconcile ? "Publication needs inspection" : !value.configured || value.status === "needs_setup" ? "GitHub setup needed" : value.status === "unavailable" ? "GitHub handoff needs attention" : "Ready for a separate publication review");
  setText(refs.reason, value.reason || ""); refs.reason.hidden = !value.reason;
  refs.reason.className = value.receipt && value.historical ? "small muted" : "handoff-reason";
  setText(refs.help, Array.isArray(value.setup_help) ? value.setup_help.join(" ") : value.setup_help || ""); refs.help.hidden = !refs.help.textContent;
  refs.form.hidden = Boolean(value.receipt || value.can_reconcile || (!value.can_review && !value.operation?.active));
  refs.changeReview.hidden = Boolean(value.receipt || value.can_reconcile);
  refs.recovery.hidden = !value.can_reconcile;
  const receipt = value.receipt; refs.receipt.hidden = !receipt;
  if (receipt && refs.receipt.dataset.signature !== JSON.stringify(receipt)) {
    refs.receipt.dataset.signature = JSON.stringify(receipt); refs.receipt.replaceChildren();
    const url = receipt.url || receipt.pr_url || receipt.html_url;
    if (/^https:\/\/github\.com\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+\/pull\/[1-9][0-9]*$/.test(url || "")) {
      const link = node("a", "button", "View pull request"); link.href = url; link.target = "_blank"; link.rel = "noopener noreferrer"; refs.receipt.append(link);
    }
    refs.receipt.append(node("p", "small muted", "Your pull request has already been created. View it on GitHub for its current status, or use Check GitHub below to check whether it has merged. Merging and deployment remain separate."));
  }
  renderGitHubReview(refs); updateGitHubButtons(refs);
}
async function githubAction(refs, body) {
  if (state.busy || state.job?.status === "running") return;
  const project = state.project, run = refs.run.id, revision = state.viewRevision;
  state.busy = true; refs.pendingAction = body.action; refreshHandoffButtons(); updateGitHubButtons(refs); setNotice("connection-notice", "");
  try { const response = await api(runPath(run, project)+"/actions", body); state.job = response.job; renderJob(); await poll(); }
  catch (error) { if (revision === state.viewRevision) setNotice("connection-notice", error.message, "error"); }
  finally { refs.pendingAction = null; state.busy = false; refreshHandoffButtons(); if (revision === state.viewRevision) updateGitHubButtons(refs); }
}
