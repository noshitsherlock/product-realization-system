"use strict";
const deliverySelections = new Map();

function buildProjectDelivery() {
  const panel = node("section", "project-delivery"); panel.setAttribute("aria-label", "Project delivery and GitHub");
  const back = node("button", "button button-quiet", "Back to project"); back.type = "button"; back.addEventListener("click", showProjectOverview);
  const title = node("h2", "", "Delivery & GitHub");
  const intro = node("p", "body-text", "Follow each accepted version from local save to pull request and local update. These are saved records; GitHub is checked only when you explicitly request it.");
  const limitations = node("p", "small muted");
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
  const task = node("button", "button button-quiet", "Review accepted task and local save"); task.type = "button";
  task.addEventListener("click", async () => {
    const id = state.deliveryRunId;
    if (!id) return;
    await selectRun(id);
    if (state.run === id && state.refs?.acceptedHandoff) revealSection(state.refs.acceptedHandoff.panel);
  });
  const publication = buildGitHubHandoff(); const sync = buildGitHubSync();
  const readiness = buildPRReadiness(); const feedback = buildPRFeedback(); const prFix = buildPRFixHandoff();
  const historicalPublication = node("p", "small muted", "This is an earlier accepted version with no recorded PR. Inspect its history; a new publication requires a matching accepted candidate."); historicalPublication.hidden = true;
  content.append(selectedTitle, provenance, readiness.panel, feedback.panel, stages, issues, next, task, loading, historicalPublication, publication.panel, prFix.panel, sync.panel);
  selection.append(placeholder, content); layout.append(records, selection);
  panel.append(back, title, intro, limitations, local, localReason, notice, empty, layout); $("detail").replaceChildren(panel);
  return { panel, records, empty, layout, placeholder, content, selectedTitle, provenance, stages, issues, next, task, loading, loadedRunId: null, historicalPublication, limitations, local, localReason, notice, publication, sync, readiness, feedback, prFix, project: state.project };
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
    renderPRReadiness(refs.readiness, response.run); renderPRFeedback(refs.feedback, response.run); renderPRFixHandoff(refs.prFix, response.run);
    const record = state.deliveryData?.items.find(item => item.run_id === id);
    const historicalUnpublished = response.run.accepted_handoff?.status === "historical" && !response.run.accepted_handoff?.github?.receipt && !(record?.issues || []).length;
    refs.historicalPublication.hidden = !historicalUnpublished;
    if (historicalUnpublished) refs.publication.panel.hidden = true;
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
  if (loading) { refs.publication.panel.hidden = true; refs.sync.panel.hidden = true; refs.historicalPublication.hidden = true; refs.readiness.panel.hidden = true; refs.feedback.panel.hidden = true; refs.prFix.panel.hidden = true; }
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
}

function updateProjectDeliveryButtons() {
  if (state.selection !== "delivery" || !state.deliveryRefs) return;
  updateGitHubButtons(state.deliveryRefs.publication); updateGitHubSyncButtons(state.deliveryRefs.sync);
  updatePRReadinessButtons(state.deliveryRefs.readiness);
  updatePRFeedbackButtons(state.deliveryRefs.feedback); updatePRFixButtons(state.deliveryRefs.prFix);
}
