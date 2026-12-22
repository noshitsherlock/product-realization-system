"use strict";
const deliverySelections = new Map();
const deliverySections = new Map();

function deliverySectionKey() { return `${state.project}/${state.deliveryRunId}`; }

function deliveryNextSection(item) {
  return ({ publish: "share", sync: "update", local: "history" })[item?.next_action?.target] || "history";
}

function selectDeliverySection(refs, id, focus = false) {
  if (!refs.sections[id]) return;
  deliverySections.set(deliverySectionKey(), id);
  for (const [key, section] of Object.entries(refs.sections)) {
    section.tab.setAttribute("aria-selected", String(key === id));
    section.tab.tabIndex = key === id ? 0 : -1;
    section.panel.hidden = key !== id;
  }
  if (focus) refs.sections[id].tab.focus({ preventScroll: true });
}

function buildDeliverySections() {
  const tabs = node("div", "delivery-tabs"); tabs.setAttribute("role", "tablist"); tabs.setAttribute("aria-label", "Delivery workspaces");
  const sections = {};
  for (const [id, label] of [["status", "PR & feedback"], ["share", "Share changes"], ["update", "Local update"], ["history", "History"]]) {
    const tab = node("button", "delivery-tab"); tab.type = "button"; tab.id = `delivery-tab-${id}`;
    tab.setAttribute("role", "tab"); tab.setAttribute("aria-controls", `delivery-section-${id}`); tab.setAttribute("aria-selected", "false"); tab.tabIndex = -1;
    const caption = node("span", "delivery-tab-status"); tab.append(node("span", "delivery-tab-label", label), caption);
    const panel = node("section", "delivery-workspace"); panel.id = `delivery-section-${id}`; panel.setAttribute("role", "tabpanel"); panel.setAttribute("aria-labelledby", tab.id); panel.tabIndex = 0; panel.hidden = true;
    const empty = node("p", "body-text delivery-workspace-empty"); empty.hidden = true; panel.append(empty);
    sections[id] = { tab, panel, caption, empty }; tabs.append(tab);
    tab.addEventListener("click", () => selectDeliverySection(state.deliveryRefs, id));
    tab.addEventListener("keydown", event => {
      const ids = Object.keys(sections), index = ids.indexOf(id);
      const target = event.key === "Home" ? ids[0] : event.key === "End" ? ids.at(-1) : event.key === "ArrowRight" ? ids[(index + 1) % ids.length] : event.key === "ArrowLeft" ? ids[(index + ids.length - 1) % ids.length] : null;
      if (target) { event.preventDefault(); selectDeliverySection(state.deliveryRefs, target, true); }
    });
  }
  return { tabs, sections };
}

function updateDeliverySections(refs) {
  const item = state.deliveryData?.items.find(entry => entry.run_id === state.deliveryRunId);
  if (!item) return;
  const loaded = refs.loadedRunId === item.run_id;
  const isWorking = component => component.panel.getAttribute("aria-busy") === "true";
  const sectionState = (component, fallback) => !loaded ? "Loading saved controls" : isWorking(component) ? "Operation in progress" : component.value?.can_reconcile ? "Needs inspection" : component.error ? "Request needs attention" : fallback;
  const readiness = refs.readiness.value;
  setText(refs.sections.status.caption, sectionState(refs.readiness, item.pull_request ? readiness?.snapshot ? `Saved: ${String(readiness.snapshot.status || "unknown").replaceAll("_", " ")}` : "No readiness check recorded" : "No PR recorded"));
  if (loaded && isWorking(refs.feedback)) setText(refs.sections.status.caption, "Feedback operation in progress");
  setText(refs.sections.share.caption, sectionState(!refs.prFix.panel.hidden ? refs.prFix : refs.publication, item.pull_request ? `PR #${item.pull_request.number} recorded` : item.is_pr_fix ? "Update existing PR" : "Review before publishing"));
  setText(refs.sections.update.caption, sectionState(refs.sync, item.update ? "Local update recorded" : "Check, review, then apply"));
  setText(refs.sections.history.caption, item.issues?.length ? `${item.issues.length} saved-record issue${item.issues.length === 1 ? "" : "s"}` : "Acceptance & saved receipts");
  for (const [id, components, message] of [
    ["status", [refs.readiness, refs.feedback, refs.merge], "No PR is recorded for this accepted version. Review Share changes to inspect the publication controls."],
    ["share", [refs.setup, refs.publication, refs.prFix], "Publication controls are unavailable for this saved version. Inspect its History and accepted task before continuing."],
    ["update", [refs.sync], "Local update controls are unavailable for this accepted version. Inspect its History for the saved handoff."]
  ]) {
    setText(refs.sections[id].empty, message);
    refs.sections[id].empty.hidden = !loaded || components.some(component => !component.panel.hidden) || (id === "share" && !refs.historicalPublication.hidden);
  }
  const merged = refs.merge.value?.receipt?.operation === "merge" && refs.merge.value.receipt.outcome?.state === "merged";
  const needsSetup = loaded && !item.pull_request && !refs.setup.panel.hidden && !refs.setup.value?.receipt && (refs.setup.value?.can_review || refs.setup.value?.can_execute || refs.setup.value?.can_reconcile);
  const target = needsSetup ? "share" : loaded && merged ? "update" : loaded && refs.merge.value?.can_review ? "status" : deliveryNextSection(item);
  refs.nextTarget = target;
  const chosen = deliverySections.get(deliverySectionKey()) || (item.pull_request && !item.pending_operation && !item.issues?.length && !["merged", "closed"].includes(item.pull_request.state) ? "status" : target);
  selectDeliverySection(refs, chosen);
  if (needsSetup) setText(refs.next, "Set up the repository first. Review its visibility and the history you will publish.");
  if (loaded && merged && !item.update?.matches_local) setText(refs.next, "Your PR is merged. Check GitHub in Local update, then review and apply the exact fast-forward.");
  if (loaded && refs.setup.value?.receipt?.baseline && !item.pull_request) setText(refs.next, "Your starting baseline is on GitHub. Return to the project and plan the next change to create a PR.");
  if (loaded && isWorking(refs.setup)) setText(refs.sections.share.caption, "Repository setup in progress");
  if (loaded && isWorking(refs.merge)) setText(refs.sections.status.caption, "PR action in progress");
  else if (loaded && merged) setText(refs.sections.status.caption, "Merge recorded");
  refs.nextIsTask = Boolean(loaded && refs.setup.value?.receipt?.baseline && !item.pull_request);
  setText(refs.nextStep, refs.nextIsTask ? "Plan the next change" : `Open ${refs.sections[target].tab.querySelector(".delivery-tab-label").textContent.toLowerCase()}`);
}

function buildProjectDelivery() {
  const panel = node("section", "project-delivery"); panel.setAttribute("aria-label", "Project delivery and GitHub");
  const back = node("button", "button button-quiet", "Back to project"); back.type = "button"; back.addEventListener("click", showProjectOverview);
  const title = node("h2", "", "Delivery & GitHub");
  const intro = node("p", "body-text", "Choose an accepted version to review its saved PR, share changes or update locally. GitHub is checked only on request.");
  const limitations = node("p", "small muted");
  const observationInfo = node("details", "delivery-observation-info"); observationInfo.append(node("summary", "", "About saved observations"), limitations);
  const local = node("p", "delivery-local"); const localReason = node("p", "handoff-reason"); localReason.hidden = true;
  const notice = node("p", "form-error"); notice.setAttribute("role", "alert"); notice.hidden = true;
  const layout = node("div", "delivery-layout");
  const records = node("div", "delivery-records"); records.setAttribute("aria-label", "Recorded deliveries");
  const empty = node("p", "body-text", "No accepted deliveries yet. Accept a task first, then review its local save and GitHub handoff."); empty.hidden = true;
  const selection = node("section", "delivery-selection");
  const placeholder = node("p", "delivery-placeholder", "Choose a delivery to inspect its recorded PR and next action. No task is selected automatically.");
  const content = node("div"); content.hidden = true;
  const loading = node("p", "small muted", "Loading this delivery's reviewed controls…"); loading.setAttribute("role", "status"); loading.hidden = true;
  const selectedTitle = node("h3"); const provenance = node("p", "small muted");
  const stages = node("ol", "delivery-stages"); const issues = node("div", "delivery-issues");
  const next = node("p", "body-text");
  const nextStep = node("button", "button button-quiet"); nextStep.type = "button";
  nextStep.addEventListener("click", () => {
    const item = state.deliveryData?.items.find(entry => entry.run_id === state.deliveryRunId);
    if (state.deliveryRefs.nextIsTask) { openDiscussion(); return; }
    if (item) selectDeliverySection(state.deliveryRefs, state.deliveryRefs.nextTarget || deliveryNextSection(item), true);
  });
  const nextSummary = node("div", "delivery-next"); nextSummary.append(next, nextStep);
  const { tabs, sections } = buildDeliverySections();
  const task = node("button", "button button-quiet", "Review accepted task and local save"); task.type = "button";
  task.addEventListener("click", async () => {
    const id = state.deliveryRunId;
    if (!id) return;
    await selectRun(id);
    if (state.run === id && state.refs?.acceptedHandoff) revealSection(state.refs.acceptedHandoff.panel);
  });
  const publication = buildGitHubHandoff(); const sync = buildGitHubSync();
  const readiness = buildPRReadiness(); const feedback = buildPRFeedback(); const prFix = buildPRFixHandoff();
  const setup = buildGitHubSetup(); const merge = buildPRMerge();
  const historicalPublication = node("p", "small muted", "This is an earlier accepted version with no recorded PR. Inspect its history; a new publication requires a matching accepted candidate."); historicalPublication.hidden = true;
  sections.status.panel.append(readiness.panel, feedback.panel, merge.panel);
  sections.share.panel.append(setup.panel, historicalPublication, publication.panel, prFix.panel);
  sections.update.panel.append(sync.panel);
  sections.history.panel.append(issues, stages, task);
  content.append(selectedTitle, provenance, nextSummary, tabs, loading, ...Object.values(sections).map(section => section.panel));
  selection.append(placeholder, content); layout.append(records, selection);
  panel.append(back, title, intro, observationInfo, local, localReason, notice, empty, layout); $("detail").replaceChildren(panel);
  return { panel, records, empty, layout, placeholder, content, selectedTitle, provenance, stages, issues, next, nextStep, tabs, sections, task, loading, loadedRunId: null, historicalPublication, limitations, local, localReason, notice, publication, sync, readiness, feedback, prFix, setup, merge, project: state.project };
}

async function openProjectDelivery() {
  rememberDiscussion(); rememberTaskFields(); rememberFields();
  state.view = "project"; state.viewRevision += 1; state.selection = "delivery";
  state.taskId = null; state.taskRefs = null; state.refs = null; state.formKey = null;
  state.deliveryData = null; state.deliveryRunId = deliverySelections.get(state.project) || null; state.run = state.deliveryRunId;
  document.querySelector(".work-layout").classList.add("is-overview"); document.querySelector(".work-layout").classList.remove("is-detail");
  state.deliveryRefs = buildProjectDelivery(); markSelection();
  await loadProjectDelivery();
}

async function selectProjectDelivery(id) {
  if (!state.deliveryData?.items.some(item => item.run_id === id)) return;
  state.deliveryRunId = id; state.run = id; deliverySelections.set(state.project, id);
  renderProjectDelivery(state.deliveryData); refreshJobNotice();
  await loadProjectDeliveryRun();
}

async function loadProjectDelivery() {
  const project = state.project, revision = state.viewRevision;
  try {
    const response = await api(`/api/projects/${project}/delivery`);
    if (state.selection !== "delivery" || state.project !== project || state.viewRevision !== revision) return;
    state.deliveryData = response.delivery; renderProjectDelivery(response.delivery);
    await loadProjectDeliveryRun();
  } catch (error) {
    if (state.selection === "delivery" && state.project === project) { setText(state.deliveryRefs.notice, error.message); state.deliveryRefs.notice.hidden = false; }
  }
}

async function loadProjectDeliveryRun() {
  const project = state.project, id = state.deliveryRunId, revision = state.viewRevision;
  if (!id) return;
  try {
    const response = await api(runPath(id, project));
    if (state.selection !== "delivery" || state.project !== project || state.deliveryRunId !== id || state.viewRevision !== revision) return;
    const refs = state.deliveryRefs; refs.notice.hidden = true; refs.loadedRunId = id; refs.loading.hidden = true;
    renderGitHubHandoff(refs.publication, response.run); renderGitHubSync(refs.sync, response.run);
    renderGitHubSetup(refs.setup, response.run); renderPRMerge(refs.merge, response.run);
    renderPRReadiness(refs.readiness, response.run); renderPRFeedback(refs.feedback, response.run); renderPRFixHandoff(refs.prFix, response.run);
    const record = state.deliveryData?.items.find(item => item.run_id === id);
    const historicalUnpublished = response.run.accepted_handoff?.status === "historical" && !response.run.accepted_handoff?.github?.receipt && !(record?.issues || []).length;
    refs.historicalPublication.hidden = !historicalUnpublished;
    if (historicalUnpublished || (!refs.setup.panel.hidden && (!refs.setup.value?.receipt || refs.setup.value.receipt.baseline) && !record?.pull_request)) refs.publication.panel.hidden = true;
    updateDeliverySections(refs);
  } catch (error) {
    if (state.selection === "delivery" && state.project === project && state.deliveryRunId === id) { setText(state.deliveryRefs.notice, error.message); state.deliveryRefs.notice.hidden = false; }
  }
}

function renderProjectDelivery(value) {
  const refs = state.deliveryRefs;
  if (!refs || refs.project !== state.project) return;
  const local = value.local || {};
  setText(refs.limitations, (value.limitations || []).join(" "));
  setText(refs.local, `Current local project · ${local.branch || "No branch"} · ${local.head ? local.head.slice(0, 12) : "No commit"}${local.clean === false ? " · Local changes" : ""}`);
  setText(refs.localReason, local.reason || ""); refs.localReason.hidden = !local.reason;
  const items = value.items || []; refs.empty.hidden = Boolean(items.length); refs.layout.hidden = !items.length;
  const signature = JSON.stringify(items.map(item => [item.run_id, item.title, item.pull_request, item.update, item.issues]));
  if (refs.records.dataset.signature !== signature) {
    const focused = document.activeElement?.dataset.deliveryRun;
    refs.records.replaceChildren();
    for (const item of items) {
      const button = node("button", "delivery-record"); button.type = "button"; button.dataset.deliveryRun = item.run_id;
      const pr = item.pull_request;
      button.append(node("span", "delivery-record-title", item.title || item.run_id),
        node("span", "small muted", pr ? `PR #${pr.number} · ${pr.state === "not_checked" ? "Recorded; not checked" : pr.state}` : item.commit ? "Saved locally · No recorded PR" : "Accepted · Local save not recorded"));
      if (item.accepted?.at) button.append(node("span", "small muted wrap-anywhere", `Accepted ${new Date(item.accepted.at).toLocaleString()}${item.commit?.sha ? ` · ${item.commit.sha.slice(0, 12)}` : ""}`));
      button.addEventListener("click", () => selectProjectDelivery(item.run_id)); refs.records.append(button);
    }
    refs.records.dataset.signature = signature;
    if (focused) [...refs.records.querySelectorAll("button")].find(button => button.dataset.deliveryRun === focused)?.focus({ preventScroll: true });
  }
  for (const button of refs.records.querySelectorAll("button")) button.setAttribute("aria-current", String(button.dataset.deliveryRun === state.deliveryRunId));
  const selected = items.find(item => item.run_id === state.deliveryRunId);
  refs.placeholder.hidden = Boolean(selected); refs.content.hidden = !selected;
  if (!selected) return;
  const loading = refs.loadedRunId !== selected.run_id;
  refs.loading.hidden = !loading;
  if (loading) { refs.publication.panel.hidden = true; refs.sync.panel.hidden = true; refs.historicalPublication.hidden = true; refs.readiness.panel.hidden = true; refs.feedback.panel.hidden = true; refs.prFix.panel.hidden = true; refs.setup.panel.hidden = true; refs.merge.panel.hidden = true; }
  setText(refs.selectedTitle, selected.title || selected.run_id);
  const pr = selected.pull_request;
  const checked = !pr ? "No pull request has been recorded for this accepted version." : pr.checked_at ? `GitHub last checked ${new Date(pr.checked_at).toLocaleString()}.` : "GitHub state has not been checked for this recorded PR.";
  setText(refs.provenance, `${checked}${pr?.stale ? " This is a saved observation; check again before acting." : ""} Current local HEAD is shown separately from this accepted version.`);
  setText(refs.task, selected.is_historical ? "Inspect accepted task history" : "Review accepted task and local save");
  const stageSignature = JSON.stringify(selected.stages || []);
  if (refs.stages.dataset.signature !== stageSignature) {
    refs.stages.replaceChildren(...(selected.stages || []).map(stage => {
      const row = node("li"); row.dataset.status = stage.status;
      row.append(node("strong", "", stage.label), node("span", "delivery-stage-status", String(stage.status || "").replaceAll("_", " ")), node("p", "small muted", stage.detail || "")); return row;
    })); refs.stages.dataset.signature = stageSignature;
  }
  const issues = JSON.stringify(selected.issues || []);
  if (refs.issues.dataset.signature !== issues) { refs.issues.replaceChildren(...(selected.issues || []).map(issue => node("p", "handoff-reason", issue))); refs.issues.dataset.signature = issues; }
  setText(refs.next, selected.next_action?.reason || "Review the recorded handoff below.");
  updateDeliverySections(refs);
}

function updateProjectDeliveryButtons() {
  if (state.selection !== "delivery" || !state.deliveryRefs) return;
  updateGitHubButtons(state.deliveryRefs.publication); updateGitHubSyncButtons(state.deliveryRefs.sync);
  updatePRReadinessButtons(state.deliveryRefs.readiness);
  updateGitHubSetupButtons(state.deliveryRefs.setup); updatePRMergeButtons(state.deliveryRefs.merge);
  updatePRFeedbackButtons(state.deliveryRefs.feedback); updatePRFixButtons(state.deliveryRefs.prFix);
  updateDeliverySections(state.deliveryRefs);
}
