"use strict";
const resumeReasonContexts = new Map();
const journeyDisclosureMemory = new Map();
const projectBriefOpen = new Map();

const $ = (id) => document.getElementById(id);
const state = { projects: [], project: null, runs: [], run: null, detail: null, job: null, lastJob: null, busy: false, polling: false, formKey: null, fields: new Map(), refs: null, view: "project", viewRevision: 0, factory: null, intakes: [], intake: null, intakeId: null, intakeMode: "edit", intakeRefs: null, intakeRequest: false, intakeMemory: new Map(), tasks: [], unlinkedRuns: [], profile: null, selection: "run", taskId: null, taskRefs: null, taskMemory: new Map(), taskRequest: false, overview: null, workspaceTabs: new Map() };
state.pendingMutations = new Map(); state.mutationEpoch = 0;
// Existing action owners retain their busy flag; pending HTTP requests cannot
// be unlocked by another owner's finally block or an older polling response.
let explicitBusy = false;
Object.defineProperty(state, "busy", { enumerable:true, get:() => explicitBusy || state.pendingMutations.size > 0, set:value => { explicitBusy = Boolean(value); } });
const pendingControlStates = new Map();
let gestureButton = null, lastRequestButton = null;
const fragment = new URLSearchParams(location.hash.slice(1));
state.verificationActors = new Map();
state.verificationErrors = new Map();
state.verificationBusy = false;
let token = fragment.get("token") || "";
if (!token) { try { token = sessionStorage.getItem("delivery-session") || ""; } catch { /* The launch fragment still works without browser storage. */ } }
if (fragment.has("token")) {
  try { sessionStorage.setItem("delivery-session", token); } catch { /* Keep this launch session in memory. */ }
  history.replaceState(null, "", location.pathname);
}

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined && text !== null) element.textContent = String(text);
  return element;
}
function setText(element, value) { const next = String(value ?? ""); if (element.textContent !== next) element.textContent = next; }
function independentBacklogCapture(element) {
  return Boolean(element?.closest?.('.board-capture') && !state.pendingMutations.size && !state.busy && !state.simpleBoardRefs?.pending);
}
function activeContinuationPause(button) {
  const refs = state.refs?.automatic, job = state.job;
  return Boolean(button === refs?.pause && button?.dataset.automaticPause === 'true' &&
    job?.status === 'running' && job.action === 'start-automatic-continuation' &&
    job.project_id === state.project && job.run_id === refs?.run?.id && !state.pendingMutations.size && !refs.pending);
}
function hostStepAllowed(refs,button) {
  const check=refs?.run?.verification_task||{}, progress=check.progress||{}, action=button?.dataset.hostAction;
  return Boolean(refs?.controls?.contains(button) &&
    (action==='capture'&&(check.can_capture||progress.can_capture) || action==='next'&&(check.can_next||progress.can_next) || action==='cancel'&&(check.can_cancel||progress.can_cancel)));
}
function activeHostStep(button) {
  const job=state.job;
  if(!button || job?.status!=='running' || job.action!=='verify' || job.project_id!==state.project || state.pendingMutations.size || state.verificationBusy || state.busy) return false;
  return [state.refs?.hostCheck,state.refs?.activityCheck,state.refs?.guided?.technical].some(refs=>refs?.run?.id===job.run_id && hostStepAllowed(refs,button));
}
function syncActiveHostControls(refs) {
  const job=state.job;
  if(job?.status!=='running'||job.action!=='verify'||job.project_id!==state.project||refs?.run?.id!==job.run_id)return;
  for(const button of refs.controls.querySelectorAll('button'))if(['capture','next','cancel'].includes(button.dataset.hostAction))button.disabled=!activeHostStep(button);
}

function mutationInFlight() { return state.pendingMutations.size > 0 || state.job?.status === "running"; }
function pendingActionForRun(run) { return [...state.pendingMutations.values()].find(record => record.project === state.project && record.run === run?.id)?.action || null; }
function mutationControl(button) { return Boolean(button?.matches(".form-submit, .task-sync") || button?.closest("form, .run-review, .accepted-handoff")); }
function rememberGesture(button) {
  gestureButton = button;
  queueMicrotask(() => { if (gestureButton === button) gestureButton = null; });
}
document.addEventListener("click", event => {
  const button = event.target?.closest?.("button, input[type=submit]");
  if (!button) return;
  if (mutationInFlight() && mutationControl(button) && !independentBacklogCapture(button) && !activeContinuationPause(button) && !activeHostStep(button)) { event.preventDefault(); event.stopImmediatePropagation(); return; }
  rememberGesture(button);
}, true);
document.addEventListener("submit", event => {
  if (mutationInFlight() && !independentBacklogCapture(event.target)) { event.preventDefault(); event.stopImmediatePropagation(); return; }
  if (event.submitter) rememberGesture(event.submitter);
}, true);
function actionButtonLabel(action, pending) {
  const labels = {
    "prepare-check-prerequisites":["Requesting review…", "Preparing review…"],
    "restore-check-prerequisites":["Starting download…", "Downloading…"],
    "retry-prerequisite-checks":["Requesting checks…", "Running checks…"]
  };
  return labels[action]?.[pending ? 0 : 1] || (pending ? "Sending request…" : "Working…");
}
function actionRequestLabel(action) {
  return ({"prepare-check-prerequisites":"Requesting the dependency review…", "restore-check-prerequisites":"Requesting dependency download…", "retry-prerequisite-checks":"Requesting approved checks…", resume:"Requesting continuation…", approve:"Requesting the approved work…"})[action] || "Sending your request…";
}
function reserveActionButton(button) {
  if (!button) return;
  if (!pendingControlStates.has(button)) pendingControlStates.set(button, {disabled:button.disabled, label:null, minWidth:button.style.minInlineSize});
  const saved = pendingControlStates.get(button);
  if (saved.label === null) { saved.label = button.textContent; button.style.minInlineSize = `min(100%, ${button.offsetWidth}px)`; }
}
function refreshActionFeedback() {
  const active = mutationInFlight();
  if (!active) {
    for (const [button, saved] of pendingControlStates) {
      if (button.isConnected) { button.disabled = saved.disabled; if (saved.label !== null) { setText(button, saved.label); button.style.minInlineSize = saved.minWidth; } button.removeAttribute("data-working"); button.removeAttribute("aria-busy"); }
    }
    pendingControlStates.clear(); lastRequestButton = null;
  } else {
    for (const button of document.querySelectorAll("form button, form input[type=submit], .run-review button, .accepted-handoff button, .form-submit, .task-sync")) {
      if (!pendingControlStates.has(button)) pendingControlStates.set(button, {disabled:button.disabled, label:null, minWidth:button.style.minInlineSize});
      button.disabled = true;
    }
    const pending = [...state.pendingMutations.values()].at(-1);
    const record = pending || (lastRequestButton?.jobId === state.job?.id ? lastRequestButton : null), button = record?.button;
    if (button?.isConnected) {
      if (!pendingControlStates.has(button)) pendingControlStates.set(button, {disabled:button.disabled, label:null, minWidth:button.style.minInlineSize});
      const saved = pendingControlStates.get(button);
      if (saved.label === null) { saved.label = button.textContent; button.style.minInlineSize = `min(100%, ${button.offsetWidth}px)`; }
      setText(button, actionButtonLabel(record.action, Boolean(pending)));
      button.dataset.working = "true"; button.setAttribute("aria-busy", "true"); button.disabled = true;
    }
  }
  const current = [...state.pendingMutations.values()].at(-1);
  if (state.refs?.review) state.refs.review.setAttribute("aria-busy", String(Boolean(active && ((current?.project === state.project && current?.run === state.run) || (state.job?.project_id === state.project && state.job?.run_id === state.run)))));
  if (state.refs?.checkPrerequisites?.panel?.isConnected && state.refs.checkPrerequisites.run && typeof renderCheckPrerequisites === "function") renderCheckPrerequisites(state.refs.checkPrerequisites, state.refs.checkPrerequisites.run);
  if (state.refs?.guiFilterVerification?.panel?.isConnected && state.refs.guiFilterVerification.run && typeof renderGuiFilterVerification === "function") renderGuiFilterVerification(state.refs.guiFilterVerification, state.refs.guiFilterVerification.run);
  if(state.job?.status==='running' && state.job.action==='verify' && state.job.project_id===state.project && state.job.run_id===state.run){
    for(const refs of [state.refs?.hostCheck,state.refs?.activityCheck,state.refs?.guided?.technical]) if(refs?.run)renderHostVerification(refs,refs.run);
    if(state.refs?.nextStepDesk && state.detail)renderNextStepDesk(state.refs.nextStepDesk,state.detail,state.refs);
  }
  if (state.refs?.automatic?.panel?.isConnected && state.refs.automatic.run && typeof renderAutomaticContinuation === "function") renderAutomaticContinuation(state.refs.automatic, state.refs.automatic.run);
  if (state.simpleBoardRefs?.panel?.isConnected && typeof updateBoardCaptureState === "function") updateBoardCaptureState(state.simpleBoardRefs);
  if (typeof taskChat !== "undefined" && taskChat.refs && typeof renderDiscussion === "function") renderDiscussion(taskChat.refs, taskChat.refs.discussion);
}
function beginMutation(path, body, button) {
  const parts = path.split("/"), id = ++state.mutationEpoch;
  const record = {id, action:body?.action || "save", project:parts[2] === "projects" ? parts[3] : state.project,
    run:parts[4] === "runs" ? parts[5] : null, intake:parts[2] === "intakes" ? parts[3] : null, button:button || gestureButton};
  state.pendingMutations.set(id, record); refreshActionFeedback(); refreshJobNotice(); return record;
}
function setNotice(id, message, kind = "") {
  if (id === "job-notice") {
    state.jobNoticeMessage = { id: state.job?.id, message, kind };
    renderJobNotice(message, kind); return;
  }
  const element = $(id);
  setText(element, message || "");
  element.className = `notice${kind ? ` notice-${kind}` : ""}`;
  element.hidden = !message;
}
const dismissedJobNotices = new Set();
function renderJobNotice(message, kind = "") {
  const element = $("job-notice"), job = state.job;
  const pending = [...state.pendingMutations.values()].at(-1);
  if (pending) {
    element.hidden = false; element.className = "notice job-notice"; element.dataset.working = "true"; element.setAttribute("aria-busy", "true");
    const project = state.projects.find(item => item.id === pending.project)?.label || "Factory";
    setText($("job-notice-context"), `${project} · Sending request`);
    setText($("job-notice-text"), `${actionRequestLabel(pending.action)} Waiting for the factory to acknowledge it. No additional click is needed.`);
    $("dismiss-job-notice").hidden = true; $("open-job-notice").hidden = !pending.run;
    setText($("open-job-notice"), "View task"); return;
  }
  const task = state.tasks.find(item => item.id === state.taskId);
  const noticeSelection = state.selection === "delivery" ? state.deliveryRunId ? "run" : "project" : state.selection;
  const context = jobNoticeContext(job, { view: state.view, projectId: state.project, selection: noticeSelection,
    runId: state.run, taskRunIds: task?.run_ids, intakeId: state.intakeId, discussionId: typeof taskChat === "undefined" ? null : taskChat.refs?.id });
  const key = job ? jobNoticeIdentity(job) : "";
  const text = message || (context.active ? "The factory is working. Open its saved work to follow progress." : "");
  element.hidden = !context.visible || !text || (!context.active && dismissedJobNotices.has(key));
  element.dataset.working = String(Boolean(context.active && !element.hidden)); element.setAttribute("aria-busy", String(Boolean(context.active && !element.hidden)));
  if (element.hidden) return;
  const project = state.projects.find(item => item.id === job.project_id)?.label || "Project";
  const title = state.project === job.project_id ? state.tasks.find(item => item.run_ids?.includes(job.run_id))?.fields.title
    || state.runs.find(item => item.id === job.run_id)?.title : null;
  const source = context.source === "intake" ? `Project setup · ${intakeName(state.intakes.find(item => item.id === job.intake_id))}`
    : context.source === "discussion" ? `${project} · Saved conversation` : `${project}${title ? ` · ${title}` : " · Saved task"}`;
  setText($("job-notice-context"), source); setText($("job-notice-text"), text);
  const attention = ["blocked", "interrupted"].includes(job.outcome?.status) || job.outcome?.verification_needed;
  const tone = job.error || job.status === "failed" ? "error" : kind || (context.active || attention ? "" : "complete");
  element.className = `notice job-notice${tone ? ` notice-${tone}` : ""}`;
  element.dataset.noticeKey = key;
  $("dismiss-job-notice").hidden = context.active;
  $("open-job-notice").hidden = false;
  setText($("open-job-notice"), context.source === "intake" ? "View setup" : context.source === "discussion" ? "View conversation" : githubCompletionActions.has(job.action) ? "View GitHub step" : "View task");
}
function refreshJobNotice() {
  const saved = state.jobNoticeMessage;
  const matches = saved && state.job && saved.id === state.job.id;
  renderJobNotice(matches ? saved.message : "", matches ? saved.kind : "");
}
const githubCompletionActions = new Set(["review-github-setup", "execute-github-setup", "reconcile-github-setup", "close-github-setup", "review-pr-merge", "execute-pr-merge", "reconcile-pr-merge", "review-github", "publish-github", "reconcile-github", "check-github-sync", "review-github-sync", "update-github-sync", "reconcile-github-sync", "check-pr-readiness"]);
async function openJobNotice() {
  const pending = [...state.pendingMutations.values()].at(-1);
  if (pending?.run) { if (state.project !== pending.project) await selectProject(pending.project); await selectRun(pending.run); return; }
  const job = state.job;
  if (!job) return;
  if (job.intake_id) { await openIntake(job.intake_id); return; }
  if (state.view !== "project" || state.project !== job.project_id) await selectProject(job.project_id);
  if (githubCompletionActions.has(job.action) && job.run_id) { await openProjectDelivery(); await selectProjectDelivery(job.run_id); selectDeliverySection(state.deliveryRefs, job.action.includes("github-sync") ? "update" : job.action.includes("github-setup") || ["review-github", "publish-github", "reconcile-github"].includes(job.action) ? "share" : "status"); return; }
  if (job.discussion_id) await openDiscussion(job.discussion_id);
  else if (job.run_id) await selectRun(job.run_id);
}
const decisionActorEdited = new WeakSet(), decisionActorWatched = new WeakSet();
function prefillDecisionActors(refs) {
  const fields=[refs?.form?.querySelector('input[name=actor]'),refs?.checkPrerequisites?.actor,refs?.guiFilterVerification?.actor,
    refs?.scopeRevision?.actor,refs?.qaDisposition?.actor,refs?.qaRecovery?.actor,refs?.planningRetry?.actor,refs?.interruptionRecovery?.actor,refs?.automatic?.actor,refs?.dependencies?.actor];
  for(const field of fields){
    if(!field?.matches?.('input'))continue;
    if(!decisionActorWatched.has(field)){field.addEventListener('input',()=>decisionActorEdited.add(field));decisionActorWatched.add(field);}
    if(!field.value&&!field.disabled&&!decisionActorEdited.has(field)&&document.activeElement!==field)field.value=rememberedActor();
  }
}
function rememberedActor() {
  try { const value=localStorage.getItem('delivery.actor') || ''; return value.length<=200 && !/[\x00-\x1f\x7f]/.test(value) ? value : ''; } catch { return ''; }
}
function rememberActorChoice(value) {
  if (typeof value !== 'string' || !value.trim() || value.length > 200 || /[\x00-\x1f\x7f]/.test(value)) return;
  try { localStorage.setItem('delivery.actor', value.trim()); } catch {}
}
async function api(path, body, feedback = {}) {
  const options = { headers: { "X-Delivery-Token": token }, cache: "no-store" };
  if (body !== undefined) {
    options.method = "POST";
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const pending = body !== undefined ? beginMutation(path, body, feedback.button) : null;
  try {
    const response = await fetch(path, options);
    const data = await response.json();
    if (!response.ok) { const error = new Error(data.error || "This request could not finish. Refresh and try again."); error.status = response.status; throw error; }
    if (body?.actor) rememberActorChoice(body.actor);
    if (pending && data.job) { state.job = data.job; lastRequestButton = {...pending, jobId:data.job.id}; }
    return data;
  } finally {
    if (pending) { state.pendingMutations.delete(pending.id); refreshActionFeedback(); refreshJobNotice(); }
  }
}
function connectionFailure(failure) {
  const session = failure?.status === 401 || !token;
  if (session) {
    token = ""; try { sessionStorage.removeItem("delivery-session"); } catch { /* Storage is optional. */ }
  }
  setText($("sync-state"), session ? "Launch session required" : "Connection needs attention");
  const message = session ? "This browser needs the current launch link. Start the dashboard with ./start to open it automatically, or open the link printed by the running dashboard in your terminal." : failure.message;
  setNotice("connection-notice", message, "error");
  if (!state.projects.length) {
    $("projects").replaceChildren(node("p", "small muted", session ? "Waiting for your launch link" : "Projects unavailable"));
    $("queue").replaceChildren(node("p", "queue-description", session ? "Connect this browser before viewing work." : "Refresh after the connection is restored."));
    $("run-count").textContent = "—";
    const empty = node("div", "empty-state detail-empty"); empty.append(node("h2", "", session ? "Open your dashboard launch link" : "Dashboard connection unavailable"), node("p", "", message));
    $("detail").replaceChildren(empty);
  }
}
function renderExecutionConnection(info) {
  const panel = $("execution-connection"); panel.hidden = !info; if (!info) return;
  const providers = { "codex-login": "Codex · existing login", "openai-api": "OpenAI API · Codex harness", openrouter: "OpenRouter · Codex harness", "claude-login": "Claude Code · existing login", "claude-openrouter": "OpenRouter · Claude Code harness" };
  setText($("execution-provider"), providers[info.provider] || "Configured execution profile");
  setText($("execution-model"), info.model ? `Model: ${info.model}` : info.harness === "claude-code" ? "Model: Claude Code default" : "Model: Codex default");
  const runtime = info.runtime; const runtimeLabel = $("execution-runtime"); const remediation = $("execution-remediation");
  if (runtimeLabel && remediation) {
    runtimeLabel.hidden = !runtime; remediation.hidden = !runtime?.remediation;
    if (runtime) {
      const account = { team: "Team account", enterprise: "Enterprise account", pro: "Pro account", max: "Max account", personal: "Personal account", api: "API profile", unknown: "Account not verified" }[runtime.account_type] || "Account not verified";
      setText(runtimeLabel, `${account} · ${runtime.message}`); runtimeLabel.dataset.status = runtime.status;
      setText(remediation, runtime.remediation || "");
      setText(panel.querySelector("summary"), runtime.status === "ready" ? "AI connection · setup checked" : "AI connection · needs attention");
      if (panel.dataset.runtimeStatus !== runtime.status && runtime.status === "blocked") panel.open = true;
      panel.dataset.runtimeStatus = runtime.status;
    }
  }
  setText($("execution-support"), info.harness === "claude-code" ? "Bounded source snapshots and validated edits. Protected project checks use Codex. Setup readiness is checked at launch and again before each role; refreshing this page starts no model. Organization policies remain in force. Model results are recorded per run." : info.provider === "codex-login" ? "Uses this machine’s Codex login. Protected checks use the Codex sandbox." : "Explicit API profile. Live account/model compatibility needs a separate trial. Protected checks still use the Codex sandbox.");
}
function runPath(run = state.run, project = state.project) {
  return `/api/projects/${encodeURIComponent(project)}/runs/${encodeURIComponent(run)}`;
}
function statusLabel(run) {
  if (run.qa_review_readiness?.ready) return run.recovery?.headline || "New observations ready for independent QA";
  if (run.gui_filter_verification?.supported) return run.recovery?.headline || run.presentation?.status_label || "GUI verification";
  if (run.check_prerequisites?.available) return run.recovery?.headline || "A build dependency is missing";
  if (run.qa_recovery?.available && run.event_observations?.can_record && !run.event_observations.ready) return "Event checks needed";
  if (run.qa_corrections?.can_request) return "QA source corrections needed";
  if (run.status === "running" && run.presentation?.section !== "in_progress") return run.presentation?.status_label || "Saved execution needs inspection";
  if (run.verification_needs && run.presentation?.guidance?.target === "evidence") return run.verification_needs.status === "ready_for_review" ? "Verification ready for review" : "Verification needs attention";
  if (run.status === "blocked" && run.blocked_kind === "limit") return run.verification_needs ? `AI allowance reached · ${run.verification_needs.status === "ready_for_review" ? "evidence ready" : "needs evidence"}` : "AI allowance reached";
  if (run.verification_needs?.status === "setup_needed") return "Verification setup needed";
  if (run.verification_needs?.status === "ready_for_review") return "Evidence ready for review";
  const check = run.verification_task;
  if (check?.configured && run.status === "blocked" && run.blocked_kind === "prerequisite") {
    if (check.status === "additional_required") return "Additional verification needed";
    if (check.can_continue) return "Verification passed";
    if (check.progress?.status === "action_required") return "Your action needed";
    if (["running", "started"].includes(check.status)) return "Verifying prerequisite";
    return "Verification needed";
  }
  if (run.actions?.includes("approve-extension")) return "Review extension";
  if (run.status === "blocked" && run.blocked_kind === "prerequisite") return "Needs prerequisite";
  if (run.status === "closed_not_accepted" && run.run_closure?.record?.binding?.trigger === "retired") return "Retired";
  return { closed_not_accepted: "Closed without acceptance", awaiting_dependencies: "Review dependencies", awaiting_scope: "Review scope", awaiting_acceptance: "Review candidate", ready: "Ready to resume", running: "In progress", interrupted: "Interrupted", blocked: "Blocked", accepted: "Accepted", unavailable: "Unavailable" }[run.status] || run.status;
}
function statusTone(run) {
  if (["unavailable", "interrupted"].includes(run.status)) return "error";
  if (["awaiting_scope", "awaiting_dependencies", "awaiting_acceptance", "blocked"].includes(run.status)) return "review";
  if (["accepted", "ready"].includes(run.status)) return "ready";
  return "quiet";
}
function statusNode(run) { const pill = node("span", `status status-${statusTone(run)}`); pill.append(statusIcon(runKind(run)), node("span", "", statusLabel(run))); return pill; }
// One visual vocabulary for state: working, you, blocked, done, closed, idle.
function runKind(run) { return journeyRunKind(run); }
function itemKind(item, groupId) {
  const run = state.runs.find(value => value.id === (item.run_id || (item.kind === "run" ? item.id : null)));
  return journeyItemKind(item, groupId, run);
}

function itemStatusLabel(item) {
  const run = state.runs.find(value => value.id === (item.run_id || (item.kind === "run" ? item.id : null)));
  return run && (run.qa_recovery?.available || run.blocked_kind === "limit" || (run.verification_needs && run.presentation?.guidance?.target === "evidence")) ? statusLabel(run) : item.status_label || "Saved task";
}
function statusIcon(kind) { const icon = node("span", `si si-${kind}`); icon.setAttribute("aria-hidden", "true"); return icon; }
function shortTime(value) {
  const date = new Date(value); if (Number.isNaN(date.getTime())) return "";
  const minutes = Math.round((Date.now() - date.getTime()) / 60000);
  if (minutes < 1) return "now"; if (minutes < 60) return `${minutes}m`; if (minutes < 1440) return `${Math.round(minutes / 60)}h`;
  return date.toLocaleDateString([], { month: "short", day: "numeric" });
}
function trimPeriod(text) { return String(text || "").replace(/\.+$/, ""); }
function attention(run) { return run.actions?.length > 0; }
function projectNav() {
  refreshJobNotice();
  const active = document.activeElement?.dataset.project;
  const children = state.projects.map((project) => {
    const button = node("button", "project-button");
    button.type = "button";
    button.dataset.project = project.id;
    button.setAttribute("aria-current", String(state.view === "project" && project.id === state.project));
    button.append(node("span", "", project.label));
    button.title = project.path;
    button.addEventListener("click", () => selectProject(project.id));
    return button;
  });
  $("projects").replaceChildren(...children);
  const picker = $("project-picker");
  if (picker) {
    const signature = JSON.stringify(state.projects.map(project => [project.id,project.label]));
    if (picker.dataset.signature !== signature) { const placeholder = node("option", "", "Choose a project"); placeholder.value = ""; picker.replaceChildren(placeholder,...state.projects.map(project => { const option = node("option", "", project.label); option.value = project.id; return option; })); picker.dataset.signature = signature; }
    picker.value = state.view === "project" ? state.project || "" : "";
    if (!picker.dataset.bound) { picker.addEventListener("change", () => { if (picker.value) selectProject(picker.value); }); picker.dataset.bound = "true"; }
  }
  if (active) [...$("projects").querySelectorAll("button")].find((item) => item.dataset.project === active)?.focus({ preventScroll: true });
}
function boardGroups() {
  if (state.overview?.groups) return state.overview.groups;
  const labels = { needs_decision: "Needs you", in_progress: "Working now", up_next: "Up next", done: "Completed", closed: "Closed without acceptance" };
  return Object.entries(labels).map(([id, label]) => ({ id, label, items: state.tasks.filter((task) => task.section === id).map((task) => ({ kind: "task", id: task.id, title: task.fields.title, summary: task.presentation?.summary || task.reason, next_action: task.next_action, ...task.presentation })) }));
}
function openBoardItem(item) {
  if (item.kind === "add_task") openDiscussion();
  else if (item.kind === "profile") openProfile();
  else if (item.kind === "run") selectRun(item.run_id || item.id);
  else openTask(item.id);
}
function renderQueue() {
  const groups = boardGroups();
  $("github-updates").disabled = !state.project;
  $("project-overview").setAttribute("aria-current", String(state.selection === "project"));
  const signature = JSON.stringify([groups, state.unlinkedRuns, state.selection, state.taskId, state.run]);
  if ($("queue").dataset.signature === signature) return;
  $("queue").dataset.signature = signature;
  const focused = document.activeElement?.dataset.queueKey;
  const children = []; let total = 0;
  for (const group of groups) {
    if (!group.items.length) continue;
    total += group.items.length;
    const sectionNode = node("section", "queue-section"); const heading = node("h3", "queue-group", group.id === "done" ? `${group.label} · newest first` : group.label); heading.append(node("span", "group-count", String(group.items.length))); sectionNode.append(heading);
    for (const item of group.items) {
      const selected = item.kind === "task" ? state.taskId === item.id : item.kind === "run" ? state.run === (item.run_id || item.id) : state.selection === "profile";
      const button = queueButton(item.title, itemStatusLabel(item), itemKind(item, group.id), `${item.kind}:${item.id}`, selected, item.updated_at);
      if (item.kind === "task") button.dataset.task = item.id;
      if (item.kind === "run") button.dataset.run = item.run_id || item.id;
      button.addEventListener("click", () => openBoardItem(item)); sectionNode.append(button);
    }
    children.push(sectionNode);
  }
  if (!children.length) children.push(node("p", "queue-empty", "No tasks yet."));
  $("run-count").textContent = String(total);
  $("queue").replaceChildren(...children);
  if (focused) [...$("queue").querySelectorAll("button")].find((item) => item.dataset.queueKey === focused)?.focus({ preventScroll: true });
}
function boardEmpty(id) {
  return { needs_decision: "No decision is waiting for you.", in_progress: "Nothing is running in this project.", up_next: "Save an idea with Add task when you know what should come next.", done: "Accepted work will appear here with its outcome." }[id] || "No work here yet.";
}
function showProjectOverview() {
  rememberDiscussion();
  rememberTaskFields(); rememberFields(); state.selection = "project"; state.taskId = null; state.run = null; state.refs = null; state.taskRefs = null; state.formKey = null;
  document.querySelector(".work-layout").classList.add("is-overview"); document.querySelector(".work-layout").classList.remove("is-detail");
  renderProjectOverview(); markSelection();
}
function renderProjectOverview() {
  if (typeof renderSimpleBoard === "function" && simpleBoardMode() === "board") { renderSimpleBoard(); return; }
  renderLegacyProjectOverview();
  if (typeof mountBoardSwitcher === "function" && state.selection === "project") mountBoardSwitcher($("detail"));
}
function renderLegacyProjectOverview() {
  if (state.selection !== "project") return;
  const panel = $("detail"), groups = boardGroups(), recommendation = state.overview?.recommendation;
  const signature = JSON.stringify([groups, recommendation]);
  if (panel.dataset.overviewSignature === signature && panel.querySelector(".project-overview")) return;
  const active = document.activeElement?.dataset.overviewKey;
  const historyKey = `${state.project}/overview-history`;
  const previous = panel.querySelector(".overview-history");
  if (previous) journeyDisclosureMemory.set(historyKey, previous.open);
  const content = node("div", "project-overview");
  if (recommendation) {
    const next = node("section", "project-recommendation"); next.setAttribute("aria-label", "Recommended next step");
    next.append(node("h3", "", "Recommended next step"), node("p", "recommendation-title", recommendation.title),
      node("p", "recommendation-owner", `${recommendation.owner === "You" ? "Your move" : recommendation.owner} · ${recommendation.action}`),
      node("p", "body-text", recommendation.reason));
    const actions = node("div", "overview-next"); const open = node("button", "button", nextStepNavigationLabel(recommendation));
    open.type = "button"; open.dataset.overviewKey = "recommendation"; open.addEventListener("click", () => openBoardItem(recommendation));
    actions.append(open, node("p", "", "Opens the next review. This button starts no AI work.")); next.append(actions);
    if (recommendation.consequence) next.append(node("p", "recommendation-consequence", recommendation.consequence));
    content.append(next);
  }
  function groupBlock(group) {
    const block = node("section", `overview-group overview-${group.id}`);
    const heading = node("h3", "overview-group-title", group.label); heading.append(node("span", "group-count", String(group.items.length))); block.append(heading);
    if (!group.items.length) block.append(node("p", "overview-empty", boardEmpty(group.id)));
    for (const item of group.items) {
      const row = node("button", "overview-row"); row.type = "button"; row.dataset.overviewKey = `${item.kind}:${item.id}`;
      if (item.kind === "task") row.dataset.task = item.id;
      if (item.kind === "run") row.dataset.run = item.run_id || item.id;
      row.addEventListener("click", () => openBoardItem(item));
      const kind = itemKind(item, group.id);
      row.append(statusIcon(kind), node("span", "overview-task-title", item.title), node("span", `overview-status tone-${kind}`, itemStatusLabel(item)));
      const time = node("span", "overview-time", item.updated_at ? shortTime(item.updated_at) : ""); if (item.updated_at) time.title = new Date(item.updated_at).toLocaleString(); row.append(time);
      if (group.id === "needs_decision" && item.next_action) row.append(node("span", "overview-action", item.next_action));
      block.append(row);
    }
    return block;
  }
  const current = node("div", "overview-current-work"); current.setAttribute("aria-label", "Current project work");
  for (const id of ["needs_decision", "in_progress", "up_next"]) {
    const group = groups.find(value => value.id === id) || {id, label: {needs_decision:"Needs you", in_progress:"Working now", up_next:"Up next"}[id], items:[]};
    current.append(groupBlock(group));
  }
  content.append(current);
  const history = node("details", "overview-history"); const completed = groups.filter(group => ["done", "closed"].includes(group.id));
  const count = completed.reduce((total,group) => total + group.items.length,0);
  const summary = node("summary", "", `Completed and closed work · ${count}`); summary.dataset.overviewKey = "history";
  history.append(summary, node("p", "small muted", "Accepted work and closed attempts retain their original evidence. Completed work is shown newest first."));
  for (const group of completed) if (group.items.length) history.append(groupBlock(group));
  if (!count) history.append(node("p", "overview-empty", "Accepted and closed work will appear here."));
  history.open = Boolean(journeyDisclosureMemory.get(historyKey));
  history.addEventListener("toggle", () => { if (history.isConnected) journeyDisclosureMemory.set(historyKey, history.open); });
  content.append(history); panel.replaceChildren(content); panel.dataset.overviewSignature = signature;
  if (active) { const target = [...panel.querySelectorAll("[data-overview-key]")].find(item => item.dataset.overviewKey === active); if (target?.closest(".overview-history") && target !== summary) history.open = true; target?.focus({preventScroll:true}); }
}

function relativeUpdate(value) {
  const date = new Date(value); const time = node("time", "updated-time");
  if (!Number.isNaN(date.getTime())) { time.dateTime = value; time.textContent = `Updated ${date.toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}`; }
  return time;
}

function queueButton(title, status, kind, key, selected, updatedAt) {
  const button = node("button", "run-row"); button.type = "button"; button.dataset.queueKey = key; button.setAttribute("aria-current", String(selected));
  const top = node("div", "row-top"); top.append(statusIcon(kind), node("span", "run-name", title));
  if (updatedAt) top.append(node("span", "row-time", shortTime(updatedAt)));
  button.append(top, node("span", `row-status tone-${kind}`, status || "Saved task")); return button;
}
function markSelection() { $("queue").dataset.signature = ""; renderQueue(); refreshJobNotice(); }
function section(title) {
  const container = node("section", "detail-section");
  container.append(node("h3", "", title));
  return container;
}

// Task header: one status line, one reason line, stage tracker, budget, one action.
function buildGuidance(activate) {
  const panel = node("section", "task-guidance"); panel.setAttribute("aria-label", "Task status");
  const line = node("div", "guidance-line"); const icon = statusIcon("idle"); const heading = node("h3", "guidance-state");
  const owner = node("span", "guidance-owner"); owner.setAttribute("role", "status");
  const meta = node("span", "guidance-meta"); const updated = node("span", "updated-time");
  line.append(icon, heading, owner, meta, updated);
  const happened = node("p", "guidance-reason is-clamped"); const nextAction = node("span"); nextAction.hidden = true;
  const more = node("button", "guidance-more", "Show all"); more.type = "button"; more.hidden = true;
  more.addEventListener("click", () => { happened.classList.remove("is-clamped"); more.hidden = true; });
  const tracker = node("ol", "stage-tracker"); tracker.setAttribute("aria-label", "Delivery stages");
  const action = node("button", "button guidance-action"); action.type = "button"; action.addEventListener("click", activate);
  const consequence = node("p", "guidance-consequence"); const decisionEffect = node("p", "guidance-decision-effect"); const delivery = node("dl", "delivery-record");
  const recovery = node("section", "recovery-brief"); recovery.hidden = true;
  const whyLabel = node("p", "recovery-label", "Why work stopped"), why = node("p", "recovery-why");
  const savedHeading = node("h4", "recovery-label", "What is kept"), saved = node("ul", "recovery-saved");
  const nextHeading = node("h4", "recovery-label", "What happens next"), next = node("p", "recovery-next");
  const alternatives = node("details", "recovery-alternatives"), choices = node("div", "recovery-choices"); alternatives.append(node("summary", "", "Other ways forward"), choices);
  recovery.append(whyLabel, why, savedHeading, saved, nextHeading, next, alternatives);
  panel.append(line, happened, more, tracker, recovery, action, consequence, decisionEffect, delivery);
  return { panel, icon, heading, owner, meta, happened, more, nextAction, tracker, action, consequence, decisionEffect, delivery, updated, recovery, whyLabel, why, saved, next, alternatives, choices };
}
function budgetText(run) {
  const used = run?.budgets?.consumed?.max_invocations; const limit = run?.budgets?.effective?.max_invocations;
  return Number.isFinite(used) && Number.isFinite(limit) ? { used, limit, text: `${used} of ${limit} AI steps used · ${Math.max(0, limit - used)} left` } : null;
}
function guidanceReason(guide, run) {
  if (run?.qa_review_readiness?.ready) return run.recovery?.why || run.qa_review_readiness.reason;
  if (run?.gui_filter_verification?.supported) return run.recovery?.why || run.gui_filter_verification.reason;
  if (run?.check_prerequisites?.available) return run.recovery?.why || run.check_prerequisites.reason;
  if (run?.qa_corrections?.can_request) return guide.happened;
  if (run?.verification_needs && guide.target === "evidence") return String(guide.happened || "Review the missing evidence before continuing.");
  if (run?.status === "blocked" && run.blocked_kind === "limit") {
    const budget = budgetText(run); const missing = run.verification_needs?.missing?.length;
    return [`AI allowance reached${budget ? ` (${budget.used}/${budget.limit})` : ""}`, run.verification_needs?.status === "ready_for_review" ? "evidence ready for review" : missing ? `${missing} ${missing === 1 ? "criterion needs" : "criteria need"} evidence` : ""].filter(Boolean).join(" · ") + ".";
  }
  if (run?.verification_needs && run.verification_needs.status !== "ready_for_review") {
    const missing = run.verification_needs.missing || [];
    return `${missing.length} of ${missing.length + (run.verification_needs.passing || []).length} criteria need observed evidence: ${missing.map((item) => String(item.criterion || "").split(":")[0]).join(", ")}.`;
  }
  return String(guide.happened || "").replace(/\.;\s*/g, ". ").replace(/;\s+(?=[A-Z])/g, ". ");
}
function renderGuidance(refs, guide, updatedAt, run = null) {
  refs.panel.hidden = !guide; if (!guide) return;
  renderRecoveryBrief(refs, run);
  const kind = run ? runKind(run) : guide.owner === "Factory" ? "working" : "you";
  refs.icon.className = `si si-${kind}`; refs.panel.dataset.kind = kind;
  setText(refs.heading, run?.accepted_handoff?.status === "historical" ? "Historical accepted version" : guide.owner === "Factory" ? guide.state : run ? statusLabel(run) : guide.state);
  if (run?.recovery?.visible) setText(refs.heading, run.recovery.headline);
  setText(refs.owner, kind === "done" || kind === "closed" ? "" : guide.owner === "You" ? "Your move" : guide.owner || (kind === "working" ? "Factory" : "Your move")); refs.owner.hidden = !refs.owner.textContent;
  const reasonText = guidanceReason(guide, run);
  if (refs.happened.dataset.full !== reasonText) { refs.happened.dataset.full = reasonText; refs.happened.classList.add("is-clamped"); }
  setText(refs.happened, reasonText); setText(refs.nextAction, guide.action);
  refs.happened.hidden = !!run?.recovery?.visible;
  requestAnimationFrame(() => { refs.more.hidden = !!run?.recovery?.visible || !refs.happened.classList.contains("is-clamped") || refs.happened.scrollHeight <= refs.happened.clientHeight + 1; });
  const budget = budgetText(run); const current = run?.activity?.current; const meta = [];
  if (budget && guide.target !== "evidence" && !["accepted", "closed_not_accepted"].includes(run?.status)) meta.push(budget.text);
  if (current?.live && ["running", "waiting"].includes(current.status) && current.started_at) { const seconds = Math.max(0, Math.floor((Date.now() - Date.parse(current.started_at)) / 1000)); if (Number.isFinite(seconds)) meta.push(`${Math.floor(seconds / 60)}m ${seconds % 60}s`); }
  setText(refs.meta, meta.join(" · ")); refs.meta.hidden = !meta.length;
  refs.meta.classList.toggle("at-limit", Boolean(run?.status === "blocked" && run.blocked_kind === "limit" && guide.target !== "evidence"));
  const stages = run?.activity?.stages || []; const stageSignature = JSON.stringify(stages.map((stage) => [stage.label, stage.status]));
  if (refs.tracker.dataset.signature !== stageSignature) {
    refs.tracker.replaceChildren(...stages.map((stage) => { const short = stage.label.replace(/^(Independent|Candidate|Project) /, ""); const item = node("li", "", short.charAt(0).toUpperCase() + short.slice(1)); item.dataset.status = stage.status; item.title = `${stage.label}: ${activityStatus(stage.status)}`; if (["running", "waiting", "blocked"].includes(stage.status)) item.setAttribute("aria-current", "step"); return item; }));
    refs.tracker.dataset.signature = stageSignature;
  }
  refs.tracker.hidden = !stages.length;
  setText(refs.action, guidanceNavigationLabel(guide, run));
  setText(refs.consequence, guidanceNavigationEffect(guide, run));
  setText(refs.decisionEffect, guidanceDecisionEffect(guide, run)); refs.decisionEffect.hidden = !refs.decisionEffect.textContent;
  refs.action.hidden = kind === "done" && !guide.action;
  setText(refs.updated, updatedAt ? shortTime(updatedAt) : ""); refs.updated.hidden = !updatedAt; if (updatedAt) refs.updated.title = new Date(updatedAt).toLocaleString();
  const deliveryRecords = run?.recovery?.visible ? Object.values(run.recovery.delivery || {}).map(record => ({label:record.label, status:({recorded:"Recorded",historical:"Earlier version",not_recorded:"Not recorded"}[record.status] || record.status), detail:record.detail})) : guide.delivery || [];
  refs.delivery.classList.toggle("has-recovery", !!run?.recovery?.visible);
  const signature = JSON.stringify([!!run?.recovery?.visible, deliveryRecords]);
  if (refs.delivery.dataset.signature !== signature) {
    refs.delivery.replaceChildren();
    for (const record of deliveryRecords) { const status = node("dd", "", record.status); if (record.detail) status.title = record.detail; const label = node("dt", "", record.label); if (run?.recovery?.visible) { const pair = node("div", "delivery-stage"); pair.append(label, status); refs.delivery.append(pair); } else refs.delivery.append(label, status); }
    refs.delivery.dataset.signature = signature;
  }
  refs.delivery.hidden = !deliveryRecords.length;
}
function revealSection(element) {
  if (!element) return;
  if (typeof nextStepHandleReveal === "function" && nextStepHandleReveal(element)) return;
  for (let parent = element.parentElement; parent; parent = parent.parentElement) if (parent.tagName === "DETAILS") parent.open = true;
  if (element.tagName === "DETAILS") element.open = true;
  element.scrollIntoView({ block: "start", behavior: "instant" });
  const focus = element.querySelector("input:not(:disabled), textarea:not(:disabled), button:not(:disabled), h3, summary") || element;
  if (!focus.matches("input, textarea, button, summary")) focus.tabIndex = -1;
  focus.focus({ preventScroll: true });
}
function followTaskGuidance() {
  const run = state.detail; const target = run?.presentation?.guidance?.target; const refs = state.refs;
  if (target === "gui-filter-verification" && refs?.guiFilterVerification && !refs.guiFilterVerification.panel.hidden) { revealSection(refs.guiFilterVerification.panel); return; }
  if (target === "check-prerequisites" && refs?.checkPrerequisites && !refs.checkPrerequisites.panel.hidden) { revealSection(refs.checkPrerequisites.panel); return; }
  if (target === "interruption-recovery" && refs?.interruptionRecovery && !refs.interruptionRecovery.panel.hidden) { revealSection(refs.interruptionRecovery.panel); return; }
  if (target === "planning-retry" && refs?.planningRetry && !refs.planningRetry.panel.hidden) { revealSection(refs.planningRetry.panel); return; }
  if (target === "qa-disposition" && refs?.qaDisposition && !refs.qaDisposition.panel.hidden) { revealSection(refs.qaDisposition.panel); return; }
  if (!refs) return;
  if (target === "project") { showProjectOverview(); return; }
  if (target === "profile") { openProfile(); return; }
  if(completionReviewNeeded(run)){refs.tabs.select("overview");refs.completion.criteria.open=true;revealSection(refs.completion.panel);return;}
  if(target === "checks-history"){refs.tabs.select("overview");refs.checksHistory.panel.open=true;revealSection(refs.checksHistory.panel);return;}
  if(typeof guidedTestingVisible==="function"&&guidedTestingVisible(run)&&run.status!=="accepted"){
    refs.tabs.select("overview");refs.guided.selected=(run.status==="running"&&run.phase==="qa")||run.status==="awaiting_acceptance"?"qa":run.guided_verification.stage;
    renderGuidedVerification(refs.guided,run);revealSection(refs.guided.sections.get(refs.guided.selected));return;
  }
  refs.tabs.select(target === "activity" ? "activity" : target === "verification" ? "verification" : "overview");
  if (target === "qa-recovery") {
    const recovery=refs.qaRecovery, step=qaRecoveryNextStep(run);
    if(step==="stop-preview-for-checks"){revealSection(recovery.stopForChecks);return;}
    if(step==="technical-checks"){revealSection(recovery.machine);return;}
    if(step==="preview"){revealSection(recovery.preview.panel);return;}
    if(step==="phone"){revealSection(recovery.preview.phone);return;}
    if(step==="event"){
      const missing=(run.event_observations.checks||[]).find(check=>!check.observation);
      const fields=recovery.manualForms.get(missing?.id);
      if(fields){revealSection(fields.details);fields.url.focus({preventScroll:true});return;}
      revealSection(recovery.manual);return;
    }
    revealSection(recovery?.panel);return;
  }
  if (target === "activity") revealSection(refs.activity.panel);
  else if (target === "verification") revealSection(refs.verificationPanel);
  else if (target === "host") revealSection(refs.hostCheck.panel);
  else if (target === "browser") revealSection(refs.browserCheck.panel);
  else if (target === "evidence") revealSection(refs.evidence?.panel);
  else if (target === "closure") revealSection(refs.closure?.panel);
  else if (target === "dependencies") revealSection(refs.dependencies?.panel);
  else if (target === "handoff") revealSection(refs.acceptedHandoff?.panel);
  else if (target === "review") {
    const visible = (element) => element && !element.hidden && element.getClientRects().length > 0;
    if (run.blocked_kind === "limit" && !refs.secondary.hidden) { refs.secondary.open = true; revealSection(refs.form); return; }
    const preferred = run.status === "awaiting_scope" && !refs.scope.hidden ? refs.scope : run.extension ? refs.extension : refs.form;
    const fallback = [preferred, refs.hostCheck?.panel, refs.browserCheck?.panel, refs.evidence?.panel, refs.closure?.panel].find(visible);
    if (fallback) revealSection(fallback); else { refs.history.open = true; revealSection(refs.history); }
  }
  else { refs.history.open = true; revealSection(refs.history); }
}
function workspaceKey(runId = state.run) {
  const task = state.tasks.find((item) => item.run_ids?.includes(runId));
  // A just-reserved run may precede the next task-list poll. Keep its tabs
  // under the task identity from the first frame, including later navigation.
  const taskId = task?.id || ((state.selection === "task" || state.run === runId) ? state.taskId : null);
  return `${state.project}/${taskId ? `task:${taskId}` : `run:${runId}`}`;
}
function buildWorkspaceTabs(key, panels) {
  const nav = node("div", "workspace-tabs"); nav.setAttribute("role", "tablist"); nav.setAttribute("aria-label", "Task workspace");
  const tabs = []; const definitions = [["overview", "Overview"], ["activity", "Activity"], ["verification", "Changes & verification"]];
  function select(id, focus = false) {
    state.workspaceTabs.set(key, id);
    for (const [name, button] of tabs) { const selected = name === id; button.setAttribute("aria-selected", String(selected)); button.tabIndex = selected ? 0 : -1; panels[name].hidden = !selected; if (selected && focus) button.focus({ preventScroll: true }); }
  }
  for (const [id, label] of definitions) {
    const button = node("button", "workspace-tab", label); button.type = "button"; button.id = `workspace-tab-${id}`; button.setAttribute("role", "tab"); button.setAttribute("aria-controls", `workspace-panel-${id}`);
    panels[id].id = `workspace-panel-${id}`; panels[id].setAttribute("role", "tabpanel"); panels[id].setAttribute("aria-labelledby", button.id); panels[id].tabIndex = 0;
    button.addEventListener("click", () => select(id));
    button.addEventListener("keydown", (event) => { if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return; event.preventDefault(); const index = definitions.findIndex(([name]) => name === id); const next = event.key === "Home" ? 0 : event.key === "End" ? definitions.length - 1 : (index + (event.key === "ArrowRight" ? 1 : -1) + definitions.length) % definitions.length; select(definitions[next][0], true); });
    tabs.push([id, button]); nav.append(button);
  }
  select(state.workspaceTabs.get(key) || "overview"); return { nav, panels, select };
}
function buildDetail() {
  $("detail").classList.remove("task-brief-focus", "profile-step-focus");
  state.formKey = null;
  const detail = $("detail"); const top = node("div", "detail-top");
  const back = node("button", "button button-quiet back-button", "Back to board"); back.type = "button"; back.addEventListener("click", showProjectOverview);
  const status = node("span"); status.hidden = true; top.append(back, status);
  const title = node("h2", "detail-title"); const summary = node("p", "detail-summary"); const reason = node("p", "reason"); const historyNotice = node("div", "notice historical-attempt-notice"); historyNotice.hidden = true;
  const summaryDetails = node("details", "detail-summary-disclosure"); summaryDetails.hidden = true;
  const summaryLabel = node("summary", "", "Read the QA review summary");
  const summaryBody = node("p", "detail-summary"); summaryDetails.append(summaryLabel, summaryBody);
  const overview = node("div", "workspace-panel overview-panel"); const activityPanel = node("div", "workspace-panel"); const verificationPanel = node("div", "workspace-panel verification-panel");
  const tabs = buildWorkspaceTabs(workspaceKey(), { overview, activity: activityPanel, verification: verificationPanel });
  const guidance = buildGuidance(followTaskGuidance);
  const nextStepDesk = typeof buildNextStepDesk === "function" ? buildNextStepDesk() : null;
  const problem = section("Problem"); const problemText = node("p", "body-text"); problem.append(problemText);
  const outcome = section("Outcome"); const outcomeText = node("p", "body-text"); outcome.append(outcomeText);
  const scope = section("Scope"); const scopeText = node("p", "body-text"); scope.append(scopeText);
  const criteria = section("Criteria"); const criteriaList = node("ol", "criteria"); criteria.append(criteriaList);
  const extension = section("Review the proposed work allowance"), extensionFacts = node("dl", "next-step-allowance-facts"), extensionReason = node("p", "body-text"), extensionNotice = node("p", "body-text");
  const extensionDetails = node("details", "next-step-exact-review"), extensionText = node("pre"); extensionDetails.append(node("summary", "", "Exact review details"), extensionText); extension.append(extensionFacts, extensionReason, extensionNotice, extensionDetails);
  const form = node("div", "action-panel");
  const reliability = section("What needs attention"); reliability.hidden = true;
  const reliabilityMessage = node("p", "body-text"); const reliabilityList = node("ul", "check-list"); reliability.append(reliabilityMessage, reliabilityList);
  const route = section("Route"); const routeText = node("p", "body-text"); route.append(routeText);
  const hostCheck = buildHostVerification();
  const activityCheck = buildHostVerification();
  const browserCheck = typeof buildBrowserVerification === "function" ? buildBrowserVerification() : { panel: node("div") };
  const activityBrowserCheck = typeof buildBrowserVerification === "function" ? buildBrowserVerification() : { panel: node("div") };
  const plan = node("details", "detail-section"); plan.append(node("summary", "", "Implementation plan")); const planText = node("p", "body-text"); plan.append(planText);
  const retire = node("details", "detail-section retire-section"); retire.hidden = true; retire.append(node("summary", "", "Retire run"));
  const history = node("details", "task-run-history detail-section"); history.append(node("summary", "", "Details")); const historyContent = node("div"); history.append(historyContent);
  const budgets = section("Budget"); const table = node("table", "budget-table"); const head = node("thead"); const headRow = node("tr");
  for (const label of ["Budget", "Original", "Approved", "Used"]) { const cell = node("th", "", label); cell.scope = "col"; headRow.append(cell); } head.append(headRow);
  const tbody = node("tbody"); const budgetCells = [];
  for (const [key, label] of [["max_invocations", "Role calls"], ["fix_limit", "Fix rounds"]]) { const row = node("tr"); row.append(node("td", "", label)); const cells = [node("td"), node("td"), node("td")]; row.append(...cells); tbody.append(row); budgetCells.push([key, cells]); }
  table.append(head, tbody); budgets.append(node("p", "small muted", "One AI step is an invocation of the product lead, engineer or QA. These are execution limits, not token or price estimates."), table);
  const checks = section("Checks"); const policy = node("p", "meta-line"); const commandList = node("ul", "check-list"); checks.append(policy, commandList);
  const candidate = section("Candidate"); const candidateText = node("code", "identifier"); candidate.append(candidateText);
  history.append(route, budgets, checks, candidate);
  const qaRecovery = typeof buildQARecovery === "function" ? buildQARecovery() : { panel: node("div") };
  const qaDisposition = typeof buildQADisposition === "function" ? buildQADisposition() : { panel: Object.assign(node("div"), {hidden:true}) };
  const interruptionRecovery = typeof buildInterruptionRecovery === "function" ? buildInterruptionRecovery() : { panel: Object.assign(node("div"), {hidden:true}) };
  const planningRetry = typeof buildPlanningRetry === "function" ? buildPlanningRetry() : { panel: Object.assign(node("div"), {hidden:true}) };
  const checkPrerequisites = typeof buildCheckPrerequisites === "function" ? buildCheckPrerequisites() : { panel: Object.assign(node("div"), {hidden:true}) };
  const guiFilterVerification = typeof buildGuiFilterVerification === "function" ? buildGuiFilterVerification() : {panel:Object.assign(node("div"), {hidden:true})};
  const automatic = typeof buildAutomaticContinuation === "function" ? buildAutomaticContinuation() : {panel:Object.assign(node("div"),{hidden:true})};
  const completion = buildSoftwareCompletion();
  const checksHistory = buildChecksHistory();
  const guided = typeof buildGuidedVerification === "function" ? buildGuidedVerification() : {panel:node("div")};
  const evidence = typeof buildVerificationNeeds === "function" ? buildVerificationNeeds() : { panel: node("div") };
  const secondary = node("details", "detail-section evidence-secondary"); secondary.hidden = true; secondary.append(node("summary", "", "Budget and closing"));
  const closure = typeof buildRunClosure === "function" ? buildRunClosure() : { panel: node("div") };
  const dependencies = typeof buildDependencyReview === "function" ? buildDependencyReview() : { panel: node("div") };
  const acceptedHandoff = typeof buildAcceptedHandoff === "function" ? buildAcceptedHandoff() : { panel: node("div") };
  const scopeRevision = typeof buildScopeRevision === "function" ? buildScopeRevision() : { panel: node("div") };
  const verificationPlanning = buildVerificationPlanning();
  // Decision form sits right under the status area; reference material follows.
  const taskContext = node("details", "detail-section run-task-context"); taskContext.append(node("summary", "", "Task context and implementation plan"), problem, outcome, plan);
  const review = node("div", "run-review"); review.append(...(nextStepDesk ? [nextStepDesk.panel] : []), automatic.panel, completion.panel, checksHistory.panel, guided.panel, guiFilterVerification.panel, checkPrerequisites.panel, interruptionRecovery.panel, planningRetry.panel, qaDisposition.panel, qaRecovery.panel, evidence.panel, secondary, closure.panel, reliability, browserCheck.panel, hostCheck.panel, dependencies.panel, reason, extension, scope, criteria, verificationPlanning.panel, form, scopeRevision.panel, taskContext, retire, history); overview.append(acceptedHandoff.panel, review);

  const activity = buildActivity(); activityPanel.append(activityBrowserCheck.panel, activityCheck.panel, activity.panel);
  detail.replaceChildren(top, title, historyNotice, guidance.panel, summary, summaryDetails, ...(nextStepDesk ? [nextStepDesk.modeBar] : []), tabs.nav, overview, activityPanel, verificationPanel);
  state.refs = { nextStepDesk, automatic, completion, checksHistory, guided, qaRecovery, qaDisposition, planningRetry, checkPrerequisites, guiFilterVerification, interruptionRecovery, evidence, secondary, retire, closure, reliability, reliabilityMessage, reliabilityList, routeText, dependencies, acceptedHandoff, scopeRevision, verificationPlanning, status, title, summary, summaryDetails, summaryLabel, summaryBody, reason, historyNotice, activity, hostCheck, activityCheck, browserCheck, activityBrowserCheck, review, tabs, guidance, problem, problemText, outcome, outcomeText, scope, budgetCells, scopeText, criteria, criteriaList, policy, commandList, candidateText, extension, extensionText, extensionFacts, extensionReason, extensionNotice, plan, planText, form, history, historyContent, verificationPanel };
}

function rememberFields() {
  if (!state.refs) return;
  const values = {};
  for (const input of state.refs.form.querySelectorAll("input, textarea")) values[input.name] = input.value;
  if (Object.keys(values).length) state.fields.set(`${state.project}/${state.run}`, values);
}
function addField(form, name, label, { multiline = false, type = "text", value = "", min, max } = {}) {
  const wrapper = node("label", "field", label);
  const input = node(multiline ? "textarea" : "input"); input.name = name;
  if (!multiline) input.type = type;
  input.required = true; input.autocomplete = "off";
  if (type === "text") input.maxLength = name === "actor" ? 200 : 2000;
  if (min !== undefined) input.min = String(min);
  if (max !== undefined) input.max = String(max);
  input.value = state.fields.get(`${state.project}/${state.run}`)?.[name] ?? value;
  input.addEventListener("input", rememberFields);
  wrapper.append(input); form.append(wrapper); return input;
}
function renderForm(run) {
  const action = run.actions.find(action => action !== "retry-planning") || "";
  const project = state.project;
  const reasonContext = action === "resume" ? JSON.stringify([run.phase, run.blocked_kind, run.candidate, run.reason]) : null;
  const key = JSON.stringify([action, run.scope?.scope_hash, run.candidate, run.extension?.extension_hash, run.blocked_kind, Boolean(run.verification_task?.configured), reasonContext, run.qa_corrections?.qa_hash, run.qa_review_readiness?.evidence_key, run.verification_planning?.approval_allowed, run.verification_planning?.capability_hash]);
  if (key === state.formKey) { updateButtons(); return; }
  rememberFields(); state.formKey = key;
  if (reasonContext !== null) {
    const runKey = `${state.project}/${run.id}`;
    const previous = resumeReasonContexts.get(runKey);
    if (previous !== undefined && previous !== reasonContext) {
      const saved = state.fields.get(runKey);
      if (saved) state.fields.set(runKey, { ...saved, unblock_reason: "" });
    }
    resumeReasonContexts.set(runKey, reasonContext);
  }
  const container = state.refs.form;
  if (run.run_closure?.record || run.run_closure?.limits.absolute_ceiling) { container.replaceChildren(); return; }
  if (run.status === "awaiting_dependencies" || (run.dependency_update?.can_resume && action === "resume")) { container.replaceChildren(); return; }
  const browserPanel = typeof browserPlanVisible === "function" ? browserPlanVisible(run) : Boolean(run.browser_verification?.available);
  if (action !== "request-qa-corrections" && (run.verification_task?.configured || browserPanel) && run.status === "blocked" && run.blocked_kind === "prerequisite") {
    container.replaceChildren(); return;
  }
  if (!action) {
    const instructions = run.status === "accepted" || run.status === "running" ? "" : run.status === "interrupted" ? "Inspect with the CLI before recovering." : "Needs inspection in the CLI.";
    container.replaceChildren(...(instructions ? [node("p", "terminal-note", instructions)] : [])); return;
  }
  const labels = { approve: ["Approve scope", "Approve and build", "Starts engineering, reviewed checks and independent QA within the approved AI allowance."], accept: ["Accept candidate", "Accept", "Records acceptance locally with no AI call. Does not commit or publish."], resume: ["Continue", "Resume", "Continues saved work and checks within the remaining approved AI allowance."], extend: ["Request more calls", "Prepare extension", "Saves a capacity proposal with no AI call. New totals: at most 20 calls and 5 fixes."], "approve-extension": ["Approve extension", "Approve extension", "Records this capacity decision with no AI call. Resume is a separate step."] };
  if (run.qa_review_readiness?.ready && action === "extend") labels.extend = ["Review allowance for one QA check", "Prepare extension", "The recorded new observations are ready for independent QA. Preparing this exact allowance starts no AI work."];
  if (run.qa_review_readiness?.ready && action === "resume") labels.resume = ["Continue to independent QA", "Continue to independent QA", "Requests one independent QA review of the new observations within the approved allowance. This does not accept the candidate."];
  if (action === "approve" && run.dependency_update) labels.approve = ["Approve scope", "Approve scope", "Dependencies need their own approval above."];
  if (action === "resume" && run.phase === "lead" && !run.blocked_kind) labels.resume = ["Continue planning", "Continue planning · 1 AI step", "Starts a fresh product-lead request from the remaining approved allowance. The interrupted attempt stays charged."];
  if (action === "resume" && run.phase === "qa" && !run.blocked_kind && run.qa_disposition?.status === "awaiting_qa") labels.resume = ["Continue to independent QA", "Continue to independent QA", "Starts one independent QA review within the approved allowance. The limitation review is recorded; no prerequisite explanation is needed."];
  if (action === "resume" && run.blocked_kind === "execution_readiness") labels.resume = ["Runtime not ready", "Retry readiness check", "No call is used unless the check passes."];
  if (action === "resume" && run.blocked_kind === "handoff") labels.resume = ["Engineer handoff unclear", "Request corrected handoff", "Uses one engineer call."];
  labels["request-qa-corrections"] = ["Correct QA findings", "Request source corrections", "Uses an approved fix round and the existing engineer/checks/QA path. Missing browser or host observations remain required; this does not declare a prerequisite resolved."];
  const [heading, buttonText, help] = labels[action];
  const form = node("form"); form.append(node("h3", "", heading), node("p", "action-help", help));
  const identity = action === "approve" ? run.scope.scope_hash : action === "accept" ? run.candidate : action === "approve-extension" ? run.extension.extension_hash : action === "request-qa-corrections" ? run.qa_corrections.qa_hash : null;
  if (identity) { const code = node("code", "identifier action-id", `${identity.slice(0, 12)}…`); code.title = identity; form.append(code); }
  if (["approve", "accept", "approve-extension", "request-qa-corrections"].includes(action)) { const actor = addField(form, "actor", "Your name"); if (!actor.value) { try { actor.value = localStorage.getItem("delivery.actor") || ""; } catch { /* storage unavailable */ } } }
  if (action === "request-qa-corrections") {
    const findings = node("details", "qa-correction-findings"); findings.append(node("summary", "", "QA source findings"));
    for (const finding of run.qa_corrections.findings || []) findings.append(node("p", "body-text", `${finding.path}: ${finding.description}`));
    form.append(findings);
  }
  if (action === "resume" && run.blocked_kind === "handoff") addField(form, "unblock_reason", "What should it clarify?", { multiline: true });
  if (action === "resume" && run.blocked_kind === "prerequisite") addField(form, "unblock_reason", "What was resolved?", { multiline: true });
  if (action === "extend") {
    const limits = node("div", "limit-inputs");
    const suggestion = run.qa_review_readiness?.ready ? run.qa_review_readiness.suggested_limits : null;
    if (suggestion) form.append(node("p", "body-text", "Suggested: one additional independent QA check, with no additional repair rounds. You can edit the proposal before preparing its exact review."));
    form.append(node("p", "small muted", "These are cumulative totals, including work already used. Preparing this review starts no work or allowance increase."));
    addField(limits, "max_invocations", "Total AI steps", { type: "number", value: String(suggestion?.max_invocations ?? Math.min(20, run.budgets.effective.max_invocations + 2)), min: run.budgets.effective.max_invocations, max: 20 });
    addField(limits, "fix_limit", "Total repair rounds", { type: "number", value: String(suggestion?.fix_limit ?? Math.min(5, run.budgets.effective.fix_limit + 1)), min: run.budgets.effective.fix_limit, max: 5 });
    form.append(limits); addField(form, "reason", suggestion ? "Reason for this review (editable)" : "Why?", { multiline: true, value: suggestion ? run.qa_review_readiness.suggested_reason : "" });
  }
  const error = node("p", "form-error"); error.setAttribute("role", "alert"); error.hidden = true;
  const submit = node("button", "button form-submit", buttonText); submit.type = "submit";
  submit.dataset.verificationBlocked = String(action === "approve" && run.verification_planning?.enabled && !run.verification_planning.approval_allowed);
  form.append(error, submit);
  form.addEventListener("submit", async (event) => {
    event.preventDefault(); if (state.busy || state.job?.status === "running" || submit.dataset.verificationBlocked === "true") return;
    rememberFields(); error.hidden = true;
    const data = Object.fromEntries(new FormData(form)); const body = { action };
    for (const [name, value] of Object.entries(data)) body[name] = ["max_invocations", "fix_limit"].includes(name) ? Number(value) : value;
    if (action === "approve") body.scope_hash = run.scope.scope_hash;
    if (action === "accept") body.candidate = run.candidate;
    if (action === "request-qa-corrections") { body.qa_hash = run.qa_corrections.qa_hash; body.candidate = run.qa_corrections.candidate; }
    if (action === "approve-extension") body.extension_hash = run.extension.extension_hash;
    if (body.actor) { try { localStorage.setItem("delivery.actor", body.actor); } catch { /* storage unavailable */ } }
    state.busy = true; updateButtons();
    try {
      const response = await api(runPath(run.id, project) + "/actions", body); state.job = response.job; renderJob(); await poll();
    } catch (failure) { error.textContent = failure.message; error.hidden = false; }
    finally { state.busy = false; updateButtons(); }
  });
  container.replaceChildren(form); updateButtons();
}
function updateButtons() {
  for (const button of document.querySelectorAll(".form-submit")) button.disabled = state.busy || state.job?.status === "running" || button.dataset.verificationBlocked === "true";
  if (typeof updateScopeRevisionButtons === "function") updateScopeRevisionButtons(state.refs?.scopeRevision);
}
function renderDetail(run) {
  if (!state.refs) buildDetail();
  state.detail = run;
  const refs = state.refs;
  if (typeof renderScopeRevision === "function") renderScopeRevision(refs.scopeRevision, run);
  renderVerificationPlanning(refs.verificationPlanning, run);
  if (typeof renderVerificationNeeds === "function") renderVerificationNeeds(refs.evidence, run);
  const sourceCorrections = Boolean(run.qa_corrections?.can_request);
  const secondaryRecovery = Boolean(run.verification_needs || run.check_prerequisites?.available || run.gui_filter_verification?.supported);
  refs.secondary.hidden = !secondaryRecovery || sourceCorrections;
  // Keep optional capacity/closure visible as a disclosure, not a competing first decision.
  if (secondaryRecovery && !sourceCorrections) {
    if (refs.closure.panel.parentElement !== refs.secondary) refs.secondary.append(refs.closure.panel);
    if (refs.reason.parentElement !== refs.secondary) refs.secondary.append(refs.reason);
    if (refs.form.parentElement !== refs.secondary) refs.secondary.append(refs.form);
  } else {
    if (refs.closure.panel.parentElement === refs.secondary) refs.review.insertBefore(refs.closure.panel, refs.reliability);
    if (refs.reason.parentElement === refs.secondary) refs.review.insertBefore(refs.reason, refs.extension);
    if (refs.form.parentElement === refs.secondary) refs.criteria.after(refs.form);
  }
  if (sourceCorrections && refs.review.firstElementChild !== refs.form) refs.review.prepend(refs.form);
  else if (!sourceCorrections && refs.form.parentElement === refs.review && refs.form.previousElementSibling !== refs.criteria) refs.criteria.after(refs.form);
  if (typeof renderRunClosure === "function") renderRunClosure(refs.closure, run);
  // A run that can only be retired keeps that option tucked away under its own disclosure.
  const retireOnly = Boolean(run.run_closure && !run.run_closure.record && !run.run_closure.limits.exhausted && run.run_closure.can_retire);
  refs.retire.hidden = !retireOnly;
  if (retireOnly && refs.closure.panel.parentElement !== refs.retire) refs.retire.append(refs.closure.panel);
  else if (!retireOnly && refs.closure.panel.parentElement === refs.retire) refs.review.insertBefore(refs.closure.panel, refs.reliability);
  const readiness = run.execution_readiness; const gap = run.qa_evidence_gate;
  refs.reliability.hidden = !gap && !(readiness && !readiness.ready);
  setText(refs.reliabilityMessage, gap?.message || [readiness?.message, readiness?.remediation].filter(Boolean).join(" "));
  const missing = (gap?.coverage || []).filter((item) => item.status !== "declared");
  const gapKey = JSON.stringify(missing);
  if (refs.reliabilityList.dataset.signature !== gapKey) { refs.reliabilityList.dataset.signature = gapKey; refs.reliabilityList.replaceChildren(...missing.map((item) => node("li", "body-text", `${item.criterion}: ${item.reason || "No observed browser case covers this criterion."}`))); }
  const route = run.execution_profile;
  setText(refs.routeText, route ? `${route.provider} · ${route.harness} · ${route.model || "CLI default"} · checks: ${route.check_runner}` : "Legacy run · no saved route");
  if (typeof renderDependencyReview === "function") renderDependencyReview(refs.dependencies, run);
  if (typeof renderAcceptedHandoff === "function") renderAcceptedHandoff(refs.acceptedHandoff, run);
  renderHostVerification(refs.hostCheck, run);
  renderHostVerification(refs.activityCheck, run);
  if (typeof renderBrowserVerification === "function") {
    renderBrowserVerification(refs.browserCheck, run);
    renderBrowserVerification(refs.activityBrowserCheck, run);
  }
  refs.review.hidden = false;
  renderActivity(run.activity);
  setText(refs.title, run.title || state.tasks.find((task) => task.run_ids?.includes(run.id))?.fields.title || run.id);
  // The summary only earns its line when it says something the status line does not.
  const summaryText = run.presentation?.summary || run.summary || ""; const guide = run.presentation?.guidance;
  const repeated = !summaryText || [guide?.happened, run.reason, run.presentation?.current_activity].some((value) => value && trimPeriod(value) === trimPeriod(summaryText)) || Boolean(run.verification_needs) || run.status === "running";
  const hasQASummary = typeof run.handoff?.qa === "string" && Boolean(run.handoff.qa);
  const fullSummary = run.status === "accepted" ? (hasQASummary ? run.handoff.qa : run.summary || summaryText) : summaryText;
  const discloseSummary = run.status === "accepted" && fullSummary.length > 240;
  setText(refs.summary, summaryText); refs.summary.hidden = repeated || discloseSummary;
  refs.summaryDetails.hidden = !discloseSummary; setText(refs.summaryBody, fullSummary);
  setText(refs.summaryLabel, hasQASummary ? "Read the QA review summary" : "Read the recorded summary");
  const linkedTask = state.tasks.find((task) => task.run_ids?.includes(run.id));
  const historical = linkedTask && linkedTask.canonical_run_id !== run.id; refs.historyNotice.hidden = !historical;
  if (historical && refs.historyNotice.dataset.run !== run.id) { refs.historyNotice.dataset.run = run.id; const current = node("button", "button button-quiet", "Open current task result"); current.type = "button"; current.addEventListener("click", () => selectRun(linkedTask.canonical_run_id)); refs.historyNotice.replaceChildren(node("p", "", "Earlier attempt. Its status and decisions belong to this attempt; the task's current result is separate."), current); }
  renderGuidance(refs.guidance, run.presentation?.guidance, run.presentation?.updated_at || run.updated_at, run);
  setText(refs.problemText, linkedTask?.fields.problem || ""); refs.problem.hidden = !linkedTask?.fields.problem;
  setText(refs.outcomeText, linkedTask?.fields.outcome || ""); refs.outcome.hidden = !linkedTask?.fields.outcome;
  renderRunHistory(run, linkedTask); renderVerification(run);
  const statusSignature = statusLabel(run) + statusTone(run);
  if (refs.status.dataset.signature !== statusSignature) { refs.status.replaceChildren(statusNode(run)); refs.status.dataset.signature = statusSignature; }
  setText(refs.reason, run.reason || ""); refs.reason.hidden = !!run.recovery?.visible || !run.reason || Boolean(run.verification_task?.configured) || trimPeriod(run.reason) === trimPeriod(guide?.happened);
  for (const [key, cells] of refs.budgetCells) ["original", "effective", "consumed"].forEach((kind, index) => { setText(cells[index], run.budgets[kind][key]); });
  setText(refs.scopeText, run.scope.scope || run.scope.brief || "No scope proposal has been saved."); refs.scope.hidden = !run.scope.scope && !run.scope.brief; refs.criteria.hidden = !run.scope.criteria.length || (run.status === "awaiting_scope" && run.verification_planning?.enabled && run.verification_planning.approval_allowed);
  // Criteria double as a checklist once QA has judged them.
  const verdicts = new Map((run.verification?.qa?.criteria || []).map((item) => [item.criterion, item.verdict]));
  const criteriaSignature = JSON.stringify([run.scope.criteria, [...verdicts]]);
  if (refs.criteriaList.dataset.signature !== criteriaSignature) {
    refs.criteriaList.classList.toggle("criteria-checked", verdicts.size > 0);
    refs.criteriaList.replaceChildren(...run.scope.criteria.map((text) => { const item = node("li"); const verdict = verdicts.get(text); if (verdicts.size) { item.dataset.verdict = verdict || "pending"; item.append(statusIcon(verdict === "pass" ? "done" : verdict === "fail" ? "blocked" : verdict === "blocked" ? "you" : "idle")); item.title = verificationLabel(verdict || "pending"); } item.append(node("span", "", text)); return item; }));
    refs.criteriaList.dataset.signature = criteriaSignature;
  }
  setText(refs.policy, `Network: ${run.checks.network} · ${run.checks.timeout_seconds}s timeout`);
  const checkSignature = JSON.stringify(run.checks.argv);
  if (refs.commandList.dataset.signature !== checkSignature) { refs.commandList.replaceChildren(...run.checks.argv.map((argv) => { const li = node("li"); li.append(node("pre", "", JSON.stringify(argv))); return li; })); refs.commandList.dataset.signature = checkSignature; }
  setText(refs.candidateText, run.candidate);


  refs.extension.hidden = !run.extension;
  if (run.extension) {
    setText(refs.extensionText, JSON.stringify(run.extension, null, 2));
    const proposal = run.extension, used = proposal.used || {}, current = proposal.current_limits || {}, proposed = proposal.proposed_limits || {};
    const facts = [["AI steps", `${used.max_invocations ?? "Unknown"} already used · ${current.max_invocations ?? "Unknown"} currently allowed`],
      ["Proposed allowance", `${proposed.max_invocations ?? "Unknown"} total AI steps${Number.isInteger(proposed.max_invocations) && Number.isInteger(used.max_invocations) ? ` · ${Math.max(0, proposed.max_invocations - used.max_invocations)} remaining after approval` : ""}`],
      ["Repair rounds", `${used.fix_limit ?? "Unknown"} already used · ${current.fix_limit ?? "Unknown"} currently allowed · ${proposed.fix_limit ?? "Unknown"} total proposed`]];
    const signature = JSON.stringify(facts); if (refs.extensionFacts.dataset.signature !== signature) { refs.extensionFacts.dataset.signature = signature; refs.extensionFacts.replaceChildren(...facts.flatMap(([label, value]) => [node("dt", "", label), node("dd", "", value)])); }
    setText(refs.extensionReason, proposal.reason || "Review why this additional work is needed.");
    setText(refs.extensionNotice, proposal.review_notice || "These totals include work already used. Approval changes the allowance only; continuing the task is a separate action.");
  }
  refs.plan.hidden = !run.scope.plan; setText(refs.planText, run.scope.plan || "");
  refs.form.hidden = false;
  renderForm(run);
  if (typeof renderQADisposition === "function" && refs.qaDisposition.form) renderQADisposition(refs.qaDisposition, run);
  if (typeof renderInterruptionRecovery === "function" && refs.interruptionRecovery.form) renderInterruptionRecovery(refs.interruptionRecovery,run);
  if (typeof renderPlanningRetry === "function" && refs.planningRetry.form) renderPlanningRetry(refs.planningRetry, run);
  if (typeof renderCheckPrerequisites === "function" && refs.checkPrerequisites.form) renderCheckPrerequisites(refs.checkPrerequisites, run);
  if (typeof renderGuiFilterVerification === "function" && refs.guiFilterVerification.form) renderGuiFilterVerification(refs.guiFilterVerification, run);
  if (typeof renderAutomaticContinuation === "function") renderAutomaticContinuation(refs.automatic, run);
  renderSoftwareCompletion(refs.completion,run);
  renderChecksHistory(refs.checksHistory,run);
  const guidedVisible=typeof guidedTestingVisible==="function"&&guidedTestingVisible(run);
  if(guidedVisible){
    renderGuidedVerification(refs.guided,run);refs.qaRecovery.panel.hidden=true;
    for(const element of [refs.evidence.panel,refs.secondary,refs.closure.panel,refs.reliability,refs.browserCheck.panel,refs.hostCheck.panel,refs.activityBrowserCheck.panel,refs.activityCheck.panel,refs.form,refs.reason,refs.extension,refs.scope,refs.criteria])element.hidden=true;
  }else{
    refs.guided.panel.hidden=true;
    if(typeof renderQARecovery==="function")renderQARecovery(refs.qaRecovery,run);
  }
  // The authoritative review must not compete with the generic prerequisite form.
if ((run.recovery?.visible && ["qa-disposition", "planning-retry", "check-prerequisites", "gui-filter-verification", "interruption-recovery"].includes(run.recovery.next?.target))
 || (run.gui_filter_verification?.supported && ["blocked", "ready", "running"].includes(run.status))) {
    refs.form.hidden = true;
    refs.qaRecovery.panel.hidden = true;
    refs.reason.hidden = true;
  }
  prefillDecisionActors(refs);
  const secondaryContents = [...refs.secondary.children].filter(item => item.tagName !== "SUMMARY" && !item.hidden);
  if (!secondaryContents.some(item => item.textContent.trim() || item.querySelector("input, button, textarea, select"))) refs.secondary.hidden = true;
  if (refs.nextStepDesk && typeof renderNextStepDesk === "function") renderNextStepDesk(refs.nextStepDesk, run, refs);
}
async function selectProject(id) {
  $("github-updates").disabled = true;
  rememberDiscussion();
  $("project-overview").disabled = false; $("add-task").disabled = false; $("review-profile").disabled = false;
  rememberTaskFields(); rememberIntakeFields(); state.selection = "project"; state.taskId = null; state.taskRefs = null; state.tasks = []; state.unlinkedRuns = []; state.profile = null; state.overview = null; state.view = "project"; state.viewRevision += 1;
  $("project-tools").hidden = false; $("intake-view").hidden = true; $("project-workspace").hidden = false; $("intake-notice").hidden = true;
  $("new-project").removeAttribute("aria-current"); intakeNav();
  rememberFields(); state.project = id; state.run = null; state.detail = null; state.refs = null; state.formKey = null;
  const project = state.projects.find((item) => item.id === id);
  $("project-title").textContent = project.label; $("project-title").title = project.path; $("project-path").textContent = "";
  renderProjectBrief();
  projectNav(); document.querySelector(".work-layout").classList.remove("is-detail"); document.querySelector(".work-layout").classList.add("is-overview");
  $("detail").replaceChildren(node("div", "empty-state detail-empty", "Loading…"));
  $("queue").dataset.signature = "";
  $("queue").replaceChildren(node("div", "empty-state", "Loading saved work…"));
  $("run-count").textContent = "—";
  await poll();
}
async function selectRun(id) {
  rememberDiscussion();
  document.querySelector(".work-layout").classList.remove("is-overview");
  rememberTaskFields(); state.selection = "run"; state.taskId = state.tasks.find((task) => task.run_ids?.includes(id))?.id || null; state.taskRefs = null; state.refs = null;
  rememberFields(); const previous = state.run; const project = state.project; state.run = id;
  if (previous !== id) { state.refs = null; state.formKey = null; }
  markSelection();
  try {
    const response = await api(runPath(id, project));
    if (state.run !== id || state.project !== project || state.view !== "project" || state.selection !== "run") return;
    renderDetail(response.run); document.querySelector(".work-layout").classList.add("is-detail");
    if (matchMedia("(max-width: 850px)").matches) $("detail").focus({ preventScroll: true });
  } catch (failure) { setNotice("connection-notice", failure.message, "error"); }
}
function renderJob() {
  const job = state.job;
  refreshActionFeedback();
  refreshJobNotice();
  if (typeof updateProjectDeliveryButtons === "function") updateProjectDeliveryButtons();
  if (!job) return;
  if(["save-test-draft","finish-testing"].includes(job.action)&&state.project===job.project_id&&state.run===job.run_id){setNotice("job-notice","");return;}
  if (job.action === "revise-scope") {
    const current = state.view === "project" && state.selection === "run" && state.project === job.project_id && state.run === job.run_id;
    const message = job.status === "running" ? "The product lead is preparing a revised scope. Building waits for your next approval."
      : job.outcome?.status === "awaiting_scope" ? "Revised scope ready. Review the proposal and its criteria before approving."
      : "Scope revision paused. Review the saved state and its next action.";
    setNotice("job-notice", current ? job.error || message : "", job.error ? "error" : "");
    updateButtons();
    return;
  }
  if (["collect-pr-feedback", "seed-pr-feedback", "review-pr-fix", "publish-pr-fix", "reconcile-pr-fix"].includes(job.action)) {
    const messages = {"collect-pr-feedback": "Feedback read finished. Review the saved evidence before preparing a fix.", "seed-pr-feedback": "The fix conversation is saved. Continue shaping it before saving and planning the task.", "review-pr-fix": "PR update review is ready. Inspect the commits and files before separately confirming publication.", "publish-pr-fix": "PR update finished. Inspect the saved publication result; CI, reviews and merging remain separate.", "reconcile-pr-fix": "PR update inspection finished. Review its recorded outcome before continuing."};
    setNotice("job-notice", job.error || (job.status === "running" ? `${handoffActionLabels[job.action]}…` : messages[job.action]), job.error ? "error" : "");
    refreshHandoffButtons();
    return;
  }
  if (job.action === "check-pr-readiness") {
    setNotice("job-notice", job.error || (job.status === "running" ? "Reading the selected PR's checks, reviews and conflict status…" : "Readiness check finished. Review the saved observation; merging remains on GitHub."), job.error ? "error" : "");
    if (typeof updateProjectDeliveryButtons === "function") updateProjectDeliveryButtons();
    return;
  }
  if (job.discussion_id) {
    const project = state.projects.find((item) => item.id === job.project_id)?.label || "this project";
    if (job.status === "running") setNotice("job-notice", `The product lead is preparing a reply for ${project}. Your message is saved; follow progress in Add task.`);
    else {
      state.lastJob = job.id;
      const refs = taskChat.refs; const current = state.selection === "discussion" && state.project === job.project_id && refs?.id === job.discussion_id;
      const saved = refs?.id === job.discussion_id && refs?.project === job.project_id && refs?.discussion?.task_id;
      setNotice("job-notice", job.error || (saved ? "" : current ? "The reply is ready below. Review it or keep discussing." : `The conversation reply for ${project} is ready. Find it under Add task → Saved conversations.`), job.error ? "error" : "");
    }
    return;
  }
  if (["preview-start", "preview-stop", "preview-restart", "review-commit", "create-commit", "review-github", "publish-github", "reconcile-github", "check-github-sync", "review-github-sync", "update-github-sync", "reconcile-github-sync", "review-github-setup", "execute-github-setup", "reconcile-github-setup", "close-github-setup", "review-pr-merge", "execute-pr-merge", "reconcile-pr-merge"].includes(job.action)) {
    const labels = { "close-github-setup": "Closing the interrupted setup locally", "review-github-setup": "Reviewing repository setup", "execute-github-setup": "Applying reviewed repository setup", "reconcile-github-setup": "Inspecting repository setup outcome", "review-pr-merge": "Reviewing PR action", "execute-pr-merge": "Applying reviewed PR action", "reconcile-pr-merge": "Inspecting PR outcome", "preview-start": "Starting the preview", "preview-stop": "Stopping the preview", "preview-restart": "Restarting the preview", "review-commit": "Preparing the change review", "create-commit": "Creating the local commit", "review-github": "Reviewing the GitHub destination", "publish-github": "Publishing the reviewed draft pull request", "reconcile-github": "Checking the saved GitHub outcome", "check-github-sync": "Checking GitHub and the merged pull request", "review-github-sync": "Preparing the exact local update", "update-github-sync": "Updating the reviewed local project", "reconcile-github-sync": "Inspecting the saved local update" };
    setNotice("job-notice", job.error || (job.status === "running" ? `${labels[job.action]}…` : githubCompletionActions.has(job.action) ? "The GitHub step finished. Review its result and next action in Delivery & GitHub." : "The handoff step finished. Review its result in the accepted version panel."), job.error ? "error" : "");
    if (state.refs?.dependencies && typeof updateDependencyButtons === "function") updateDependencyButtons(state.refs.dependencies);
    if (state.refs?.acceptedHandoff && typeof updateAcceptedButtons === "function") updateAcceptedButtons(state.refs.acceptedHandoff);
    return;
  }
  if (["close-unaccepted", "create-follow-up"].includes(job.action)) {
    setNotice("job-notice", job.error || (job.status === "running" ? (job.action === "close-unaccepted" ? "Recording closure without acceptance…" : "Saving the separate follow-up draft…") : "Decision saved. Review the closure and follow-up section."), job.error ? "error" : "");
    if (state.refs?.closure && typeof updateClosureButtons === "function") updateClosureButtons(state.refs.closure);
    return;
  }
  const setup = Boolean(job.intake_id);
  if (job.action === "check-prerequisites") {
    setNotice("job-notice", job.error || (job.status === "running" ? "Checking the saved setup's local tool versions. No software is being installed." : "Tool checks finished. Open the saved idea or setup review to see required actions."), job.error ? "error" : "");
    return;
  }
  if (job.action === "record-verification") {
    setNotice("job-notice", job.error || (job.status === "running" ? "Recording the reviewed evidence. No QA call is starting." : "Evidence recorded. QA remains paused; another QA review needs a separately approved capacity decision."), job.error ? "error" : "");
    return;
  }
  const jobProject = state.projects.find((project) => project.id === job.project_id)?.label;
  const knownTitle = state.project === job.project_id ? state.tasks.find((task) => task.run_ids?.includes(job.run_id))?.fields.title || state.runs.find((run) => run.id === job.run_id)?.title : null;
  const subject = trimPeriod(setup ? intakeName(state.intakes.find((item) => item.id === job.intake_id)) : knownTitle || (jobProject ? `a task in ${jobProject}` : "this task"));
  const browserJob = job.action === "prepare-browser" ? "Preparing browser checks" : job.action === "review-browser-failure" ? "Reviewing the failed browser check with QA" : null;
  if (job.status === "running" && browserJob) setNotice("job-notice", `${browserJob}: ${subject}`);
  else if (job.status === "running") setNotice("job-notice", setup ? `Setting up ${subject}…` : `Running: ${subject}`);
  else if (job.id !== state.lastJob) {
    state.lastJob = job.id;
    const outcome = job.outcome;
    const message = job.error ? `${subject}: ${job.error}` : outcome?.verification_needed ? `${subject}: previous step recorded; follow Do this next` : outcome?.status === "accepted" ? `Accepted: ${subject}` : outcome?.status === "blocked" ? `${subject}: blocked` : setup ? "Setup finished." : `${subject}: step finished`;
    setNotice("job-notice", message, job.error ? "error" : outcome?.status === "accepted" ? "success" : "");
  }
  updateButtons();
  updateIntakeButtons(); updateTaskButtons();
}
async function poll() {
  if (!token || state.polling) return;
  state.polling = true;
  const mutationEpoch = state.mutationEpoch, mutationPending = state.pendingMutations.size > 0;
  const project = state.project; const revision = state.viewRevision;
  try {
    const [projects, ideas, job] = await Promise.all([api("/api/projects"), api("/api/intakes"), api("/api/job")]);
    if (mutationPending || state.pendingMutations.size || mutationEpoch !== state.mutationEpoch) return;
    setProjects(projects.projects); state.intakes = ideas.intakes; state.job = job.job; intakeNav(); renderJob();
    if (revision !== state.viewRevision) return;
    renderProjectBrief();
    if (state.view === "intake") {
      if (state.intakeId && !state.intakeRequest) {
        const id = state.intakeId; const response = await api(intakePath(id));
        if (revision === state.viewRevision && id === state.intakeId) renderIntake(response.intake);
      }
    } else if (project && project === state.project) {
      const [runs, board] = await Promise.all([api(`/api/projects/${project}/runs`), api(`/api/projects/${project}/tasks`)]);
      if (revision !== state.viewRevision || project !== state.project || state.pendingMutations.size || mutationEpoch !== state.mutationEpoch) return;
      state.runs = runs.runs; state.tasks = board.tasks; state.unlinkedRuns = board.unlinked_runs; state.profile = board.profile; state.overview = board.overview; renderQueue();
      if (state.selection === "project") renderProjectOverview();
      if (state.selection === "task" && state.taskId && !state.taskRequest) { const task = state.tasks.find((item) => item.id === state.taskId); if (task) renderTask(task); }
      if (state.selection === "profile" && !state.taskRequest) renderProfile();
      if (state.selection === "delivery") await loadProjectDelivery();
      if (state.selection === "discussion") await pollDiscussion();
      if (state.selection === "run" && state.run && state.runs.some((item) => item.id === state.run)) {
        const id = state.run; const response = await api(runPath(id, project));
        if (state.selection === "run" && state.run === id && state.project === project && state.view === "project" && !state.pendingMutations.size && mutationEpoch === state.mutationEpoch) renderDetail(response.run);
      } else if (state.selection === "run" && state.refs?.review.hidden && state.job?.run_id === state.run && state.job?.status === "failed") {
        renderActivity({ current: { label: "Planning needs inspection", status: "blocked", live: false }, stages: [], events: [], items: [], notice: state.job.error || "Planning stopped before its first run state was saved. Reopen the task to inspect its saved planning request; it will not be replayed." });
      }
    }
    setText($("sync-state"), "Updated just now");
    setNotice("connection-notice", "");
  } catch (failure) { connectionFailure(failure); }
  finally { state.polling = false; refreshActionFeedback(); }
}
async function start() {
  $("open-job-notice").addEventListener("click", openJobNotice);
  $("dismiss-job-notice").addEventListener("click", () => {
    if (state.job?.status === "running") return;
    const key = $("job-notice").dataset.noticeKey;
    if (key) dismissedJobNotices.add(key);
    refreshJobNotice();
    const next = state.view === "intake" ? $("intake-view") : state.selection === "project" ? $("detail").querySelector(".project-recommendation button") : state.refs?.guidance.action;
    (next || $("detail")).focus({ preventScroll: true });
  });
  $("refresh").addEventListener("click", async () => { if (!state.factory) await connect(); else await poll(); });
  $("new-project").addEventListener("click", newIntake);
  $("add-task").addEventListener("click", () => openDiscussion());
  $("project-overview").addEventListener("click", showProjectOverview);
  $("project-brief-toggle").addEventListener("click", () => { if (!state.project || state.view !== "project") return; projectBriefOpen.set(state.project, !projectBriefOpen.get(state.project)); renderProjectBrief(); });
  $("review-profile").addEventListener("click", openProfile);
  $("github-updates").addEventListener("click", openProjectGitHubSync);
  if (!token) { connectionFailure({ status: 401 }); return; }
  await connect(); setInterval(() => { if (!document.hidden) poll(); }, 2500);
}
async function connect() {
  try {
    const [data, factory, ideas] = await Promise.all([api("/api/projects"), api("/api/factory"), api("/api/intakes")]);
    setProjects(data.projects); state.factory = factory; state.intakes = ideas.intakes;
    renderExecutionConnection(factory.execution);
    $("new-project").disabled = !factory.enabled;
    $("new-project").title = factory.enabled ? "Save an idea and review a new local project" : "Project creation needs a configured workspace";
    setText($("factory-availability"), factory.enabled ? "" : "Project creation is not configured for this launch.");
    $("factory-availability").hidden = factory.enabled; intakeNav();
    if (!state.projects.length) {
      $("projects").replaceChildren(node("p", "small muted", "No projects registered."));
      const empty = node("div", "empty-state");
      empty.append(node("h3", "", factory.enabled ? "Start with a project idea." : "A place for your projects."), node("p", "", factory.enabled ? "Describe the first useful version, then review its local setup before anything is created." : "Register a project when starting the control room, or configure a workspace to create one here."));
      if (factory.enabled) { const create = node("button", "button", "New project"); create.type = "button"; create.addEventListener("click", newIntake); empty.append(create); }
      $("queue").replaceChildren(empty);
      $("run-count").textContent = "0 items"; $("sync-state").textContent = "Connected locally"; return;
    }
    await selectProject(state.projects[0].id);
  } catch (failure) { connectionFailure(failure); }
}

function setProjects(projects) {
  const before = JSON.stringify(state.projects);
  state.projects = projects;
  if (before !== JSON.stringify(projects)) projectNav();
}
function renderProjectBrief() {
  const button = $("project-brief-toggle"), panel = $("project-brief-panel");
  if (!button || !panel) return;
  // The list already contains saved intake fields. No extra request or stale
  // captured project can replace the selected project's brief after a switch.
  const project = state.view === "project" ? state.projects.find(item => item.id === state.project) : null;
  button.disabled = !project;
  const open = Boolean(project && projectBriefOpen.get(project.id));
  button.setAttribute("aria-expanded", String(open)); panel.hidden = !open;
  if (!project || !open) return;
  const ideas = state.intakes.filter(item => item.project_id === project.id);
  const signature = JSON.stringify([project.id, project.label, ideas.map(item => [item.id, item.fields, item.plan?.starter_id, item.chosen_starter?.name])]);
  if (panel.dataset.signature === signature) return;
  panel.dataset.signature = signature;
  const heading = node("h2", "", "Original project idea"); heading.id = "project-brief-title";
  panel.replaceChildren(heading);
  if (!ideas.length) {
    panel.append(node("p", "body-text", "No original project idea is saved for this project."),
      node("p", "project-brief-context", "Tasks describe work on the project; they are not used to invent an original brief."));
    return;
  }
  panel.append(node("p", "project-brief-context", "Saved when the project was created. Task plans and acceptance criteria are shown separately below."));
  for (const idea of ideas) {
    const fields = idea.fields || {}, article = node("article", "project-brief-idea");
    const starterId = idea.plan?.starter_id;
    const starter = idea.chosen_starter?.id === starterId ? idea.chosen_starter : state.factory?.starters?.find(item => item.id === starterId);
    const setup = starterId ? [starter?.name || starterId, starter?.description].filter(Boolean).join("\n") : null;
    article.append(node("h3", "", fields.name || project.label));
    const facts = node("dl", "project-brief-facts");
    for (const [label,value] of [["Problem",fields.problem],["Who it is for",fields.users],["First useful feature",fields.feature],
      ["Original setup",setup]]) {
      facts.append(node("dt", "", label), node("dd", "", typeof value === "string" && value.trim() ? value : "Not recorded in the saved idea."));
    }
    article.append(facts); panel.append(article);
  }
}

function intakePath(id = state.intakeId) { return `/api/intakes/${encodeURIComponent(id)}`; }
function intakeName(intake) { return intake?.fields?.name || "Project idea"; }
function intakeLabel(status) {
  return { draft: "Saved idea", review: "Review setup", approved: "Setup approved", setting_up: "Setting up", planning: "Planning first feature", awaiting_scope: "Project created", ready: "Project created", blocked: "Needs inspection" }[status] || "Saved setup";
}
function intakeNav() {
  const nav = $("intakes");
  const signature = JSON.stringify([state.view, state.intakeId, state.intakes.map((item) => [item.id, intakeName(item), item.status, item.updated_at])]);
  if (nav.dataset.signature === signature) return;
  nav.dataset.signature = signature;
  $("intake-navigation").hidden = !state.intakes.length;
  const active = document.activeElement?.dataset.intake;
  nav.replaceChildren(...state.intakes.map((intake) => {
    const button = node("button", "project-button intake-button"); button.type = "button"; button.dataset.intake = intake.id;
    button.setAttribute("aria-current", String(state.view === "intake" && state.intakeId === intake.id));
    button.append(node("span", "project-name", intakeName(intake)), node("span", "intake-nav-status", intakeLabel(intake.status)));
    button.addEventListener("click", () => openIntake(intake.id)); return button;
  }));
  if (active) [...nav.querySelectorAll("button")].find((button) => button.dataset.intake === active)?.focus({ preventScroll: true });
}
function rememberIntakeFields() {
  const form = state.intakeRefs?.fieldsForm;
  if (!form || state.view !== "intake") return;
  const values = Object.fromEntries(new FormData(form));
  state.intakeMemory.set(state.intakeId || "new", values);
}
function showIntakeView() {
  rememberDiscussion();
  $("project-tools").hidden = true;
  rememberTaskFields(); rememberFields(); state.view = "intake"; state.viewRevision += 1;
  renderProjectBrief();
  $("project-workspace").hidden = true; $("intake-view").hidden = false;
  $("new-project").setAttribute("aria-current", String(!state.intakeId));
  setText($("project-path"), state.factory?.workspace || "Local project setup");
  setText($("project-title"), state.intakeId ? intakeName(state.intake) : "New project");
  projectNav(); intakeNav(); setNotice("intake-notice", "");
}
function newIntake() {
  rememberIntakeFields(); state.intakeId = null; state.intake = { id: null, fields: { name: "", slug: "", problem: "", users: "", feature: "", starter_id: "" }, status: "draft", plan: null, progress: [] };
  state.intakeMode = "edit"; state.intakeRefs = null; showIntakeView(); renderIntake(state.intake);
  $("intake-view").focus({ preventScroll: true });
}
async function openIntake(id) {
  rememberIntakeFields(); state.intakeId = id; state.intake = state.intakes.find((item) => item.id === id); state.intakeRefs = null;
  state.intakeMode = null; showIntakeView(); const revision = state.viewRevision;
  $("intake-view").replaceChildren(node("p", "empty-state", "Loading this saved project idea…"));
  try {
    const response = await api(intakePath(id));
    if (revision !== state.viewRevision || state.intakeId !== id) return;
    renderIntake(response.intake); $("intake-view").focus({ preventScroll: true });
  } catch (failure) { if (revision === state.viewRevision) setNotice("intake-notice", failure.message, "error"); }
}
function intakeRoute(mode) {
  const list = node("ol", "intake-route"); list.setAttribute("aria-label", "Project delivery steps");
  for (const [key, text] of [["edit", "Project idea"], ["review", "Review setup"], ["progress", "First feature"]]) {
    const item = node("li", "", text); if (key === mode) item.setAttribute("aria-current", "step"); list.append(item);
  }
  return list;
}
function intakeSection(title) { const section = node("section", "intake-section"); section.append(node("h3", "", title)); return section; }
function intakeField(form, name, label, description, { multiline = false, maximum = 2000 } = {}) {
  const wrapper = node("div", "intake-field"); const id = `idea-${name}`;
  const heading = node("label", "", label); heading.htmlFor = id;
  const input = node(multiline ? "textarea" : "input"); input.id = id; input.name = name; input.required = true; input.maxLength = maximum;
  if (!multiline) input.type = "text";
  input.autocomplete = "off"; if (multiline) input.rows = name === "feature" ? 5 : 3;
  const helper = node("p", "field-description", description); helper.id = `${id}-help`; input.setAttribute("aria-describedby", helper.id);
  input.addEventListener("input", () => {
    if (multiline) input.setCustomValidity(new TextEncoder().encode(input.value).length > maximum ? "This description is too long. Shorten it before saving." : "");
    rememberIntakeFields(); setText(state.intakeRefs?.saveNote || helper, "Unsaved changes");
  });
  wrapper.append(heading, helper, input); form.append(wrapper); return input;
}
function updateIntakeButtons() {
  for (const button of document.querySelectorAll(".intake-sync")) button.disabled = state.intakeRequest || state.busy;
  for (const button of document.querySelectorAll(".intake-requirements")) button.disabled = state.intakeRequest || state.busy || state.job?.status === "running" || button.dataset.unavailable === "true";
  if (state.intakeRefs?.requirementsWarning) state.intakeRefs.requirementsWarning.hidden = state.intake?.prerequisites?.ready === true;
  const prerequisitesMissing = Boolean(state.intake?.chosen_starter?.prerequisites?.length && state.intake?.prerequisites?.ready !== true);
  for (const button of document.querySelectorAll(".intake-execute")) button.disabled = state.intakeRequest || state.busy || state.job?.status === "running" || prerequisitesMissing;
}
function renderIntake(intake) {
  state.intake = intake; state.intakeId = intake.id || null;
  const editable = ["draft", "review"].includes(intake.status);
  if (!state.intakeMode || !editable) state.intakeMode = intake.status === "draft" ? "edit" : intake.status === "review" ? "review" : "progress";
  const mode = state.intakeMode;
  const key = JSON.stringify([mode, intake.id, mode === "edit" ? null : intake.setup_hash, mode === "progress" ? intake.status : null, intake.can_retry, intake.project_id, intake.run_id]);
  setText($("project-title"), intake.id ? intakeName(intake) : "New project");
  if (state.intakeRefs?.key !== key) {
    const panel = $("intake-view"); panel.replaceChildren(intakeRoute(mode));
    const surface = node("div", "intake-surface"); panel.append(surface);
    state.intakeRefs = { key, surface };
    if (mode === "edit") buildIntakeEditor(intake, surface);
    else if (mode === "review") buildSetupReview(intake, surface);
    else buildSetupProgress(intake, surface);
  }
  if (state.intakeRefs.progress) updateSetupProgress(intake);
  if (typeof updateProjectSetupChoice === "function") updateProjectSetupChoice(state.intakeRefs.setupChoice, intake);
  if (typeof updateProjectRequirements === "function") updateProjectRequirements(state.intakeRefs.reviewRequirements, intake);
  if (intake.error) setNotice("intake-notice", intake.error, "error");
  intakeNav(); updateIntakeButtons();
}
function buildIntakeEditor(intake, surface) {
  const grid = node("div", "intake-editor"); const primary = node("div", "intake-primary");
  primary.append(node("h2", "", "Describe the first useful version."), node("p", "intake-intro", "Start with the problem and one useful outcome. Save the idea, then review exactly what the factory will create."));
  const form = node("form", "intake-form"); state.intakeRefs.fieldsForm = form;
  const values = state.intakeMemory.get(intake.id || "new") || intake.fields;
  const name = intakeField(form, "name", "Project name", "A name you will recognize in your project list.", { maximum: 80 });
  const slug = intakeField(form, "slug", "Folder name", "Lowercase letters, numbers and hyphens. This folder will be inside the configured workspace.", { maximum: 48 });
  slug.pattern = "[a-z][a-z0-9-]{0,47}"; slug.title = "Start with a lowercase letter; use up to 48 lowercase letters, digits or hyphens.";
  intakeField(form, "problem", "What problem are we solving?", "Explain the need in your own words.", { multiline: true, maximum: 4000 });
  intakeField(form, "users", "Who is it for?", "Name the intended users and where they will use it.", { multiline: true, maximum: 2000 });
  intakeField(form, "feature", "What should the first version do?", "Keep this first piece small enough to build and verify. The product lead will turn it into a scope for your review.", { multiline: true, maximum: 6000 });
  for (const input of form.querySelectorAll("input, textarea")) input.value = values?.[input.name] || "";
  const setupChoice = typeof buildProjectSetupChoice === "function" ? buildProjectSetupChoice(form, intake, values) : null;
  state.intakeRefs.setupChoice = setupChoice;
  let slugEdited = Boolean(intake.id || values?.slug);
  slug.addEventListener("input", () => { slugEdited = true; });
  name.addEventListener("input", () => {
    if (!slugEdited) { let value = name.value.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, ""); if (!/^[a-z]/.test(value)) value = value ? `project-${value}` : ""; slug.value = value.slice(0, 48); rememberIntakeFields(); }
  });
  const actions = node("div", "intake-actions");
  const save = node("button", "button button-quiet intake-sync", "Save idea"); save.type = "button"; save.addEventListener("click", () => saveIntake(false));
  const review = node("button", "button intake-sync", "Review setup"); review.type = "submit";
  actions.append(save, review); const note = node("p", "save-note", intake.id ? "Saved idea. Your project has not been created." : "Your project is created only after setup approval.");
  state.intakeRefs.saveNote = note; form.append(actions, note);
  form.addEventListener("submit", (event) => { event.preventDefault(); saveIntake(true); });
  primary.append(form);
  const aside = node("aside", "intake-aside"); aside.append(node("h3", "", "A setup you can steer."), node("p", "", "Choose the starting point that fits the idea. Review required tools and local effects before creating the project."));
  const details = node("dl", "setup-facts"); details.append(node("dt", "", "Workspace")); const path = node("dd"); path.append(node("code", "", state.factory?.workspace || "Not configured")); details.append(path);
  if (setupChoice) { setupChoice.requirements = buildProjectRequirements(intake, aside, setupChoice); updateProjectSetupChoice(setupChoice, intake); }
  aside.append(details, node("p", "small muted", "Setup approval starts the product lead. Engineering waits for your separate review of the generated feature scope."));
  grid.append(primary, aside); surface.append(grid);
}
async function saveIntake(review) {
  const form = state.intakeRefs?.fieldsForm;
  if (!form || state.intakeRequest || !form.reportValidity()) return;
  const fields = Object.fromEntries(new FormData(form)); const id = state.intakeId; const revision = state.viewRevision;
  state.intakeRequest = true; updateIntakeButtons(); setNotice("intake-notice", "");
  try {
    let response = id ? await api(intakePath(id) + "/actions", { action: "save", fields }) : await api("/api/intakes", fields);
    const saved = response.intake;
    if (revision !== state.viewRevision) { await refreshIntakes(); return; }
    const latest = Object.fromEntries(new FormData(form));
    state.intakeMemory.delete(id || "new"); state.intakeId = saved.id; state.intake = saved;
    state.intakeMemory.set(saved.id, latest);
    const changedWhileSaving = JSON.stringify(latest) !== JSON.stringify(fields);
    if (review && !changedWhileSaving) {
      response = await api(intakePath(saved.id) + "/actions", { action: "review" });
      if (revision === state.viewRevision) { state.intakeMode = "review"; state.intakeRefs = null; renderIntake(response.intake); $("intake-view").focus({ preventScroll: true }); }
    } else {
      state.intakeMode = "edit"; state.intakeRefs = null; renderIntake(saved);
      setText(state.intakeRefs.saveNote, changedWhileSaving ? "Your earlier text is saved. Save the latest changes before reviewing setup." : "Idea saved. Review setup when you are ready.");
    }
    await refreshIntakes();
  } catch (failure) { if (revision === state.viewRevision) setNotice("intake-notice", failure.message, "error"); }
  finally { state.intakeRequest = false; updateIntakeButtons(); }
}
async function refreshIntakes() {
  const [ideas, projects] = await Promise.all([api("/api/intakes"), api("/api/projects")]);
  state.intakes = ideas.intakes; setProjects(projects.projects); intakeNav();
}
function setupPlan(intake, surface) {
  const plan = intake.plan; if (!plan) return;
  if (typeof renderReviewedProjectSetup === "function") renderReviewedProjectSetup(intake, surface);
  const destination = intakeSection("Local destination"); destination.append(node("code", "identifier", plan.destination)); surface.append(destination);
  const files = intakeSection("Files to create");
  const table = node("table", "setup-files"); const head = node("thead"); const header = node("tr");
  for (const label of ["File", "Reviewed content"]) { const cell = node("th", "", label); cell.scope = "col"; header.append(cell); } head.append(header);
  const body = node("tbody");
  for (const file of plan.files || []) { const row = node("tr"); row.append(node("td", "mono", file.path)); const identity = node("td"); identity.append(node("code", "file-hash", file.sha256), node("span", "small muted", `${file.size} bytes`)); row.append(identity); body.append(row); }
  table.append(head, body); files.append(table); surface.append(files);
  const recipe = intakeSection("Frozen checks and limits"); recipe.append(node("p", "", "The reviewed recipe is copied into protected Git metadata. The first feature uses these checks; the model cannot replace them with another command."));
  const facts = node("dl", "setup-facts");
  for (const [label, value] of [["Starter", plan.starter_id], ["Starter hash", plan.starter_hash], ["Recipe hash", plan.recipe_hash], ["Check network", plan.network === "loopback" ? "Local loopback only; external traffic denied" : plan.network], ["Role calls", plan.limits?.max_invocations], ["Fix rounds", plan.limits?.fix_limit], ["Process timeout", `${plan.limits?.timeout_seconds} seconds`]]) { facts.append(node("dt", "", label), node("dd", label.includes("hash") ? "mono wrap-anywhere" : "", value)); }
  recipe.append(facts); const commands = node("ul", "check-list");
  for (const argv of plan.checks || []) { const item = node("li"); item.append(node("pre", "", JSON.stringify(argv))); commands.append(item); } recipe.append(commands); surface.append(recipe);
}
function buildSetupReview(intake, surface) {
  const content = node("div", "intake-content"); content.append(node("h2", "", "Review the local setup."), node("p", "intake-intro", "This decision creates the reviewed folder, Git repository and starter, then asks the product lead to plan your first feature. It does not approve that feature's scope."));
  setupPlan(intake, content);
  const approval = intakeSection("Approve this setup"); const hash = node("code", "identifier", intake.setup_hash); hash.id = "setup-hash";
  approval.append(node("p", "", "Your decision is bound to this exact setup hash."), hash);
  if (intake.chosen_starter?.prerequisites?.length) {
    const warning = node("p", "form-error", "Resolve the required tools and choose Check again before creating this project.");
    warning.hidden = intake.prerequisites?.ready === true; state.intakeRefs.requirementsWarning = warning; approval.append(warning);
  }
  approval.append(setupApprovalForm(intake, "approve"));
  const edit = node("button", "button button-quiet intake-sync", "Edit project idea"); edit.type = "button";
  edit.addEventListener("click", () => { state.intakeMode = "edit"; state.intakeRefs = null; renderIntake(state.intake); $("intake-view").focus({ preventScroll: true }); });
  approval.append(edit); content.append(approval); surface.append(content);
}
function setupApprovalForm(intake, action) {
  const form = node("form", "setup-approval-form"); const label = node("label", "field", "Your name (local attribution)");
  const actor = node("input"); actor.type = "text"; actor.name = "actor"; actor.required = true; actor.maxLength = 200; actor.autocomplete = "off"; label.append(actor);
  const confirm = node("label", "setup-confirmation"); const checkbox = node("input"); checkbox.type = "checkbox"; checkbox.required = true;
  confirm.append(checkbox, node("span", "", action === "retry" ? "Continue only the setup owned by this saved request, without replacing changed or unrelated files." : intake.plan?.dependency_effects?.length ? "Create this local folder and Git repository, and install the exact project dependencies described above." : "Create this local folder and Git repository with the reviewed files."));
  const submit = node("button", "button intake-execute", action === "retry" ? "Retry owned setup" : "Create project and plan first feature"); submit.type = "submit";
  form.append(label, confirm, submit, node("p", "small muted", action === "retry" ? "An ambiguous or changed partial setup stops for inspection. Retry does not grant a new feature scope." : "The next decision is a separate scope review before engineering starts."));
  form.addEventListener("submit", async (event) => {
    event.preventDefault(); if (state.intakeRequest || state.busy || state.job?.status === "running" || !form.reportValidity()) return;
    const revision = state.viewRevision; state.intakeRequest = true; updateIntakeButtons(); setNotice("intake-notice", "");
    try { const response = await api(intakePath(intake.id) + "/actions", { action, setup_hash: intake.setup_hash, actor: actor.value }); state.job = response.job; renderJob(); if (revision === state.viewRevision) { state.intakeMode = "progress"; state.intakeRefs = null; const saved = await api(intakePath(intake.id)); if (revision === state.viewRevision) renderIntake(saved.intake); } }
    catch (failure) { if (revision === state.viewRevision) setNotice("intake-notice", failure.message, "error"); }
    finally { state.intakeRequest = false; updateIntakeButtons(); }
  });
  return form;
}
function buildSetupProgress(intake, surface) {
  const content = node("div", "intake-content"); const title = node("h2"); const description = node("p", "intake-intro"); content.append(title, description);
  const destination = node("code", "identifier", intake.plan?.destination || ""); destination.hidden = !intake.plan?.destination; content.append(destination);
  const progress = intakeSection("Saved setup progress"); const list = node("ol", "setup-progress"); progress.append(list); content.append(progress);
  const handoff = node("div", "setup-handoff");
  if (intake.project_id && intake.run_id) {
    handoff.append(node("h3", "", "Continue the first feature"), node("p", "", "Open the registered project to review the current scope, checks and candidate. Those decisions remain separate from setup."));
    const open = node("button", "button", "Open first feature"); open.type = "button";
    open.addEventListener("click", async () => { try { await refreshIntakes(); if (!state.projects.some((project) => project.id === intake.project_id)) throw new Error("This project is not registered yet. Refresh its saved setup progress."); await selectProject(intake.project_id); await selectRun(intake.run_id); } catch (failure) { setNotice("connection-notice", failure.message, "error"); } });
    handoff.append(open); content.append(handoff);
  }
  if (intake.can_retry && intake.setup_hash) { const retry = intakeSection("Review an explicit retry"); retry.append(node("p", "", "The factory continues only a provably owned, unchanged partial setup. Your saved record and its exact approval stay in force."), node("code", "identifier", intake.setup_hash), setupApprovalForm(intake, "retry")); content.append(retry); }
  const reviewed = node("details", "setup-history"); reviewed.append(node("summary", "", "Read the reviewed setup")); setupPlan(intake, reviewed); content.append(reviewed);
  state.intakeRefs.progress = { title, description, list }; surface.append(content);
}
function updateSetupProgress(intake) {
  const refs = state.intakeRefs.progress;
  const complete = ["awaiting_scope", "ready"].includes(intake.status);
  setText(refs.title, complete ? "Your project is registered." : intake.status === "blocked" ? "Setup needs your attention." : "Preparing your first feature.");
  setText(refs.description, complete ? "Setup is complete. Open the first feature for its current scope, engineering, checks and acceptance state." : intake.status === "blocked" ? "The saved record is preserved. Inspect the message before retrying or continuing the existing work." : "Only your approved setup is running. Progress is recorded here, and a restart never repeats work automatically.");
  const signature = JSON.stringify(intake.progress || []);
  if (refs.list.dataset.signature !== signature) {
    refs.list.dataset.signature = signature;
    const labels = { reserved: "Project folder reserved", reservation: "Project folder reserved", scaffolded: "Starter files created", scaffold: "Starter files created", git_initialized: "Local Git repository initialized", git: "Local Git repository initialized", recipe_snapshotted: "Frozen check recipe saved", recipe: "Frozen check recipe saved", registered: "Project registered", registration: "Project registered", run_requested: "First-feature planning requested", run_created: "First-feature run created", first_run: "First-feature run created", dependencies: "Reviewed project dependencies installed", dependencies_installed: "Reviewed project dependencies installed", approved: "Exact setup approval recorded" };
    refs.list.replaceChildren(...(intake.progress || []).map((entry) => { const item = node("li"); item.append(node("span", "", labels[entry.step] || String(entry.step || "Setup record saved").replaceAll("_", " "))); if (entry.at && !Number.isNaN(Date.parse(entry.at))) { const time = node("time", "small muted", new Date(entry.at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })); time.dateTime = entry.at; item.append(time); } return item; }));
    if (!refs.list.childElementCount) refs.list.append(node("li", "muted", "Waiting for the approved setup request."));
  }
}
function tasksPath(id = null, project = state.project) { return `/api/projects/${encodeURIComponent(project)}/tasks${id ? `/${encodeURIComponent(id)}` : ""}`; }
function profilePath() { return `/api/projects/${encodeURIComponent(state.project)}/profile`; }
function taskMemoryKey(id = state.taskId) { return `${state.project}/${id || "new"}`; }
function rememberTaskFields() {
  if (state.selection !== "task" || !state.taskRefs?.form) return;
  state.taskMemory.set(taskMemoryKey(), Object.fromEntries(new FormData(state.taskRefs.form)));
  updateSavedTaskGuidance();
}
function updateTaskNextStep(refs) {
  if (!refs?.form || !refs.stepInstruction) return;
  const fields = Object.fromEntries(new FormData(refs.form));
  const dirty = ['title','problem','outcome','priority'].some(key => fields[key] !== refs.task.fields[key]);
  const editing = Boolean(refs.task.capture || dirty || !refs.task.id);
  refs.primary.hidden = editing;
  setText(refs.stepInstruction, editing ? 'Fill in the problem and desired outcome below, then save this task. Saving starts no AI work.' :
    state.profile?.approval && state.profile?.fresh ? 'Your task is saved and project checks are ready. Plan task requests one planning reply; building waits for scope approval.' :
    'Review the project checks once before planning. You will return to this task afterward.');
  if (refs.editorDetails) {
    refs.editorDetails.classList.toggle('task-brief-current', editing);
    if (editing) refs.editorDetails.open = true;
  }
}
function updateSavedTaskGuidance() {
  const refs = state.taskRefs; updateTaskNextStep(refs); if (!refs?.guidance) return;
  const fields = Object.fromEntries(new FormData(refs.form));
  const dirty = ["title", "problem", "outcome", "priority"].some((key) => fields[key] !== refs.task.fields[key]);
  const original = refs.task.presentation?.guidance;
  refs.currentGuide = dirty ? { ...original, state: "Unsaved changes", owner: "You", happened: "Your latest edits have not been saved.",
    action: "Save changes", target: "save", consequence: "Review and save your edits before planning. Saving starts no agents." } : original;
  renderGuidance(refs.guidance, refs.currentGuide, refs.task.updated_at);
}
function taskDetailShell(title, description) {
  document.querySelector(".work-layout").classList.remove("is-overview");
  rememberFields(); state.refs = null; state.formKey = null;
  $("detail").classList.remove("task-brief-focus", "profile-step-focus");
  const panel = $("detail"); const back = node("button", "button button-quiet back-button", "Back to board"); back.type = "button";
  back.addEventListener("click", showProjectOverview);
  panel.replaceChildren(back, node("h2", "detail-title", title), node("p", "detail-summary", description));
  document.querySelector(".work-layout").classList.add("is-detail");
  return panel;
}
function taskField(form, name, label, maximum, multiline = false) {
  const wrapper = node("label", "field", label); const input = node(multiline ? "textarea" : "input");
  input.name = name; input.required = true; input.maxLength = maximum; input.autocomplete = "off";
  if (multiline) input.rows = 4; else input.type = "text";
  input.addEventListener("input", () => { rememberTaskFields(); const note = state.taskRefs?.saveNote; if (note) setText(note, "Unsaved changes. Save before planning."); });
  wrapper.append(input); form.append(wrapper); return input;
}
function taskButton(text, listener, quiet = false) { const button = node("button", `button task-sync${quiet ? " button-quiet" : ""}`, text); button.type = "button"; button.addEventListener("click", listener); return button; }
function updateTaskButtons() {
  for (const button of document.querySelectorAll(".task-sync")) button.disabled = state.taskRequest || state.busy || button.dataset.unavailable === "true";
  for (const button of document.querySelectorAll(".task-execute")) button.disabled = state.taskRequest || state.busy || state.job?.status === "running" || button.dataset.unavailable === "true";
}
function taskNotice(message, error = false) {
  const notice = $("task-notice"); if (!notice) return;
  setText(notice, message); notice.className = `notice${error ? " notice-error" : " notice-success"}`; notice.hidden = !message;
}
function openTask(id) {
  rememberDiscussion();
  rememberTaskFields(); rememberFields(); state.selection = "task"; state.taskId = id; state.run = null; state.taskRefs = null;
  const task = id ? state.tasks.find((item) => item.id === id) : { id: null, revision: 0, fields: { title: "", problem: "", outcome: "", priority: "normal" }, run_ids: [], canonical_run_id: null, section: "up_next" };
  if (!task) { setNotice("connection-notice", "This task is unavailable. Refresh the project to read its saved state.", "error"); return; }
  if (task.canonical_run_id || task.run_id) { selectRun(task.canonical_run_id || task.run_id); return; }
  renderTask(task); markSelection(); $("detail").focus({ preventScroll: true });
}
function renderTask(task) {
  const signature = JSON.stringify([task.id, task.revision, task.section, task.reason, task.run_id, task.run_ids, task.canonical_run_id, task.planning, task.error, state.profile?.profile_hash, state.profile?.approval, state.profile?.fresh]);
  if (state.taskRefs?.signature === signature) { updateTaskButtons(); return; }
  rememberTaskFields(); const active = document.activeElement; const activeName = active?.closest("#task-editor") ? active.name : null;
  const selectionStart = activeName && "selectionStart" in active ? active.selectionStart : null;
  const memory = state.taskMemory.get(taskMemoryKey(task.id));
  const panel = taskDetailShell(task.id ? task.fields.title : "Add a task", task.id ? String(task.fields.outcome || "Review the next step below.").slice(0, 200) + (String(task.fields.outcome || "").length > 200 ? "…" : "") : "Capture the next useful improvement. Saving a task starts no agents.");
  panel.classList.add('task-brief-focus');
  const notice = node("div", "notice"); notice.id = "task-notice"; notice.setAttribute("role", "status"); notice.hidden = true; panel.append(notice);
  const form = node("form", "task-editor"); form.id = "task-editor";
  taskField(form, "title", "Task title", 120);
  taskField(form, "problem", "What problem should this solve?", 4000, true);
  taskField(form, "outcome", "What should be possible afterward?", 4000, true);
  const priorityLabel = node("label", "field", "Priority"); const priority = node("select"); priority.name = "priority";
  for (const [value, label] of [["high", "High"], ["normal", "Normal (default)"], ["low", "Low"]]) { const option = node("option", "", label); option.value = value; priority.append(option); }
  priority.addEventListener("change", rememberTaskFields); priorityLabel.append(priority); form.append(priorityLabel);
  for (const input of form.querySelectorAll("input,textarea,select")) input.value = memory?.[input.name] ?? task.fields[input.name] ?? "";
  const actions = node("div", "task-actions"); const save = node("button", "button task-sync", task.id ? "Save changes" : "Save task"); save.type = "submit"; actions.append(save);
  const dirty = memory && ["title", "problem", "outcome", "priority"].some((key) => memory[key] !== task.fields[key]);
  const saveNote = node("p", "save-note", dirty ? "Unsaved changes. Save before planning." : task.id ? "Saved task. Planning is a separate step." : "This idea stays in your backlog until you plan it.");
  form.append(actions, saveNote); form.addEventListener("submit", (event) => { event.preventDefault(); saveTask(task); });
  if (task.source_pr_feedback) {
    const origin = task.source_pr_feedback; const reference = section("PR feedback being addressed");
    const binding = origin.binding || {};
    reference.append(node("p", "body-text", "This task tracks the imported feedback below. Completing it records local acceptance; it does not mark a GitHub conversation resolved or establish that the PR has passed CI."),
      feedbackFacts([["Source PR", `${binding.upstream || ""} #${binding.number || ""}`], ["Feedback commit", origin.head_sha]]),
      feedbackLink("View source pull request", binding.url));
    if (origin.source_run_id) reference.append(taskButton("Inspect original delivery", () => selectRun(origin.source_run_id), true));
    panel.append(reference);
  }
  if (task.source_closure) {
    const origin = task.source_closure; const reference = section("Follow-up reference");
    reference.append(node("p", "body-text", `This draft follows run ${origin.run_id}, closed without acceptance. It references the historical candidate; it copies no source or old approval.`), node("code", "identifier", origin.candidate), taskButton("Open original closure", () => selectRun(origin.run_id)));
    panel.append(reference);
  }
  const editorDetails = task.id ? node("details", "task-editor-disclosure") : null;
  const editorKey = `${state.project}/task:${task.id}/editor`;
  if (editorDetails) {
    editorDetails.append(node("summary", "", task.run_id || task.canonical_run_id || task.planning ? "Saved task details" : "Task details and editing"), form);
    editorDetails.open = Boolean(task.capture || dirty || activeName || journeyDisclosureMemory.get(editorKey));
    editorDetails.addEventListener("toggle", () => { if (editorDetails.isConnected) journeyDisclosureMemory.set(editorKey, editorDetails.open); });
  }
  panel.append(editorDetails || form); state.taskRefs = { signature, form, saveNote, task, editorDetails };
  if (task.id) {
    const guidance = buildGuidance(() => {
      if (state.taskRefs?.currentGuide?.target === "save") { state.taskRefs.tabs?.select("overview"); revealSection(form); }
      else if (task.capture) { state.taskRefs.tabs?.select("overview"); editorDetails.open = true; revealSection(form); form.elements.namedItem("problem").focus(); }
      else if (task.presentation?.guidance?.target === "profile") openProfile();
      else { state.taskRefs.tabs?.select("overview"); revealSection(panel.querySelector(".task-next-controls")); }
    });
    state.taskRefs.guidance = guidance; updateSavedTaskGuidance();
    (editorDetails || form).before(guidance.panel);
    const next = section("Do this next"); next.classList.add("task-next-controls");
  const instruction = node("p", "body-text"); next.append(instruction);
  let primary = null;
  if (task.run_id || task.canonical_run_id) {
    primary = taskButton(task.section === "done" ? "View accepted result" : "Open current run", () => selectRun(task.canonical_run_id || task.run_id));
  } else if (state.profile?.approval && state.profile?.fresh) {
    primary = taskButton("Plan task", () => planTask(task)); primary.classList.add("task-execute"); primary.dataset.unavailable = String(Boolean(task.capture || task.planning));
  } else {
    primary = taskButton("Review project checks", openProfile);
  }
  next.append(primary); Object.assign(state.taskRefs, {nextControls:next, stepInstruction:instruction, primary});
  panel.append(next);
    const history = node("details", "detail-section task-attempt-history"); history.append(node("summary", "", "Attempts and history"));
  const historyKey = `${state.project}/task:${task.id}/history`; history.open = Boolean(journeyDisclosureMemory.get(historyKey)); history.addEventListener("toggle", () => { if (history.isConnected) journeyDisclosureMemory.set(historyKey, history.open); });
    if (task.run_ids?.length) {
      const list = node("ul", "task-history"); for (const id of task.run_ids) { const item = node("li"); item.append(taskButton(id === task.canonical_run_id ? `${id} · accepted result` : id, () => selectRun(id), true)); list.append(item); } history.append(list);
    } else history.append(node("p", "small muted", "No coordinator runs are linked yet."));
    const linkable = state.runs.filter((run) => !state.tasks.some((other) => other.id !== task.id && other.run_ids?.includes(run.id)));
    if (linkable.length) history.append(buildHistoryLink(task, linkable));
    panel.append(history);
  }
  if (task.id) {
    const guidancePanel = state.taskRefs.guidance?.panel;
    const content = [...panel.children].slice(3).filter((child) => child !== guidancePanel); const overview = node("div", "workspace-panel"); overview.append(...content); const nextControls = overview.querySelector(".task-next-controls"); if (nextControls) overview.prepend(nextControls);
    const activity = node("div", "workspace-panel"); activity.append(node("h3", "", "No run has started"), node("p", "body-text", "Save this task and choose Plan task when you are ready. Its activity will appear here."));
    const verification = node("div", "workspace-panel"); verification.append(node("h3", "", "Verification has not started"), node("p", "body-text", "Changes, host checks and independent QA results will appear after work begins."));
    const linkedRunId = task.canonical_run_id || task.run_id;
    if (linkedRunId) {
      const openRunSection = async sectionId => { const project = state.project; await selectRun(linkedRunId); if (state.project === project && state.run === linkedRunId && state.refs) state.refs.tabs.select(sectionId); };
      activity.replaceChildren(node("h3", "", "Activity is recorded with the run"), node("p", "body-text", "Open the linked run to follow its actual progress and saved attempts."), taskButton("View run activity", () => openRunSection("activity"), true));
      verification.replaceChildren(node("h3", "", "Verification is recorded with the run"), node("p", "body-text", "Inspect the linked run's candidate, checks and independent QA evidence."), taskButton("View run verification", () => openRunSection("verification"), true));
    }
    const tabs = buildWorkspaceTabs(`${state.project}/task:${task.id}`, { overview, activity, verification }); state.taskRefs.tabs = tabs;
    tabs.nav.querySelector("#workspace-tab-overview").textContent="Next step";
    if (guidancePanel) panel.append(guidancePanel);
    panel.append(tabs.nav, overview, activity, verification);
  }
  updateTaskButtons();
  if (activeName) { const input = form.elements.namedItem(activeName); input?.focus({ preventScroll: true }); if (selectionStart !== null && input?.setSelectionRange && input.type !== "select-one") input.setSelectionRange(selectionStart, selectionStart); }
  updateTaskNextStep(state.taskRefs);
}
async function saveTask(task) {
  const form = state.taskRefs?.form; if (!form || state.taskRequest || !form.reportValidity()) return;
  const fields = Object.fromEntries(new FormData(form)); const project = state.project; const oldKey = taskMemoryKey(task.id); const revision = state.viewRevision;
  state.taskRequest = true; updateTaskButtons(); taskNotice("");
  try {
    const response = task.id ? null : await api(tasksPath(), fields);
    // Existing tasks use the revision-checked action endpoint; creation is a separate request.
    const saved = task.id ? (await api(tasksPath(task.id) + "/actions", { action: "save", revision: task.revision, fields })).task : response.task;
    const latest = Object.fromEntries(new FormData(form));
    // Use the server's saved values for fields untouched during this request.
    // It trims pasted whitespace; retaining the submitted text would otherwise
    // make a successful save look dirty forever. Keep genuine in-flight edits.
    const reconciled = Object.fromEntries(Object.keys(saved.fields).map((key) => [key,
      latest[key] === fields[key] ? saved.fields[key] : latest[key]]));
    state.taskMemory.delete(oldKey); state.taskMemory.set(`${project}/${saved.id}`, reconciled);
    const cleanSave=Object.keys(saved.fields).every(key => reconciled[key] === saved.fields[key]);
    if(cleanSave){journeyDisclosureMemory.delete(`${project}/task:${saved.id}/editor`);if(form.contains(document.activeElement))document.activeElement.blur();}
    if (revision !== state.viewRevision || project !== state.project || state.selection !== "task" || state.taskId !== task.id || state.taskRefs?.form !== form) return;
    state.taskId = saved.id; state.taskRefs = null;
    const index = state.tasks.findIndex((item) => item.id === saved.id); if (index >= 0) state.tasks[index] = saved; else state.tasks.push(saved);
    renderTask(saved); renderQueue(); taskNotice(JSON.stringify(fields) === JSON.stringify(latest) ? "Task saved. No agents were started." : "Earlier text saved. Save your latest changes before planning.");
    if(cleanSave){const heading=state.taskRefs?.nextControls?.querySelector('h3');if(heading){heading.tabIndex=-1;heading.focus({preventScroll:true});}}
  } catch (failure) { taskNotice(failure.message, true); }
  finally { state.taskRequest = false; updateTaskButtons(); }
}
async function planTask(task) {
  if (state.taskRequest || state.job?.status === "running") return;
  const fields = Object.fromEntries(new FormData(state.taskRefs.form));
  if (["title", "problem", "outcome", "priority"].some((key) => fields[key] !== task.fields[key])) { taskNotice("Save your changes before planning this task.", true); return; }
  const project = state.project; const viewRevision = state.viewRevision; state.taskRequest = true; updateTaskButtons(); taskNotice("");
  try {
    const response = await api(tasksPath(task.id) + "/actions", { action: "plan", revision: task.revision, profile_hash: state.profile.profile_hash });
    state.job = response.job; renderJob();
    if (state.project === project && state.viewRevision === viewRevision && state.selection === "task" && state.taskId === task.id) followRequestedRun(response.job.run_id);
  } catch (failure) { if (project === state.project) taskNotice(failure.message, true); }
  finally { state.taskRequest = false; updateTaskButtons(); await poll(); }
}
function buildHistoryLink(task, runs) {
  const details = node("details", "task-link-history"); details.append(node("summary", "", "Group existing attempts under this task"));
  details.append(node("p", "small muted", "Choose the attempts that belong to this feature. The accepted result determines completion; the original runs and their evidence stay unchanged."));
  const form = node("form"); const choices = node("fieldset", "history-choices"); choices.append(node("legend", "", "Attempts to include"));
  for (const run of runs) { const label = node("label", "history-choice"); const input = node("input"); input.type = "checkbox"; input.name = "run_ids"; input.value = run.id; input.checked = task.run_ids?.includes(run.id); label.append(input, node("span", "", `${run.id} · ${statusLabel(run)}`)); choices.append(label); }
  const canonicalLabel = node("label", "field", "Accepted result"); const canonical = node("select"); canonical.name = "canonical_run_id"; canonical.required = true;
  const empty = node("option", "", "Choose an accepted run"); empty.value = ""; canonical.append(empty);
  for (const run of runs.filter((run) => run.status === "accepted")) { const option = node("option", "", run.id); option.value = run.id; canonical.append(option); }
  canonical.value = task.canonical_run_id || ""; canonicalLabel.append(canonical);
  const submit = node("button", "button button-quiet task-sync", "Save history grouping"); submit.type = "submit"; form.append(choices, canonicalLabel, submit);
  form.addEventListener("submit", async (event) => {
    event.preventDefault(); if (state.taskRequest || !form.reportValidity()) return;
    const run_ids = new FormData(form).getAll("run_ids"); const project = state.project; const viewRevision = state.viewRevision; state.taskRequest = true; updateTaskButtons();
    try {
      const response = await api(tasksPath(task.id) + "/actions", { action: "link-history", revision: task.revision, run_ids, canonical_run_id: canonical.value });
      if (state.project !== project || state.viewRevision !== viewRevision || state.selection !== "task" || state.taskId !== task.id) return;
      state.taskRefs = null; renderTask(response.task); taskNotice("History grouped. Original run evidence is unchanged.");
    } catch (failure) { taskNotice(failure.message, true); }
    finally { state.taskRequest = false; updateTaskButtons(); await poll(); }
  });
  details.append(form); return details;
}
function openProfile() {
  const returnTask = state.selection === 'task' && state.taskId ? {project:state.project,id:state.taskId} : null;
  rememberDiscussion(); rememberTaskFields(); rememberFields(); state.profileReturnTask = returnTask;
  state.selection = 'profile'; state.taskRefs = null; state.run = null;
  renderProfile(); markSelection(); $('detail').focus({preventScroll:true});
}
function renderProfile() {
  const profile=state.profile, signature=JSON.stringify(['profile',profile,state.runs.map(run=>[run.id,run.status])]);
  if(state.taskRefs?.signature===signature){updateTaskButtons();return;}
  const previousActor=$('profile-actor')?.value || rememberedActor();
  const panel=taskDetailShell('Project checks', 'Choose the checks that future tasks will use. Each task still needs its own scope approval.');
  panel.classList.add('profile-step-focus');
  const notice=node('div','notice');notice.id='task-notice';notice.setAttribute('role','status');notice.hidden=true;panel.append(notice);state.taskRefs={signature};
  const ready=Boolean(profile?.fresh && profile?.approval), review=Boolean(profile?.fresh && !profile?.approval);
  const current=section('Do this next');panel.append(current);
  if(ready){
    current.append(node('p','body-text','These project checks are ready. You can now plan a saved task.'));
    if(state.profileReturnTask?.project===state.project) current.append(taskButton('Return to task',()=>openTask(state.profileReturnTask.id)));
    else current.append(taskButton('Back to board',showProjectOverview));
  }else if(review){
    current.append(node('p','body-text','Review the checks below, enter your name and confirm. This saves the project setup; it starts no AI work.'));
  }else{
    current.append(node('p','body-text',profile?.error || 'Choose a completed version below, then review its checks. This starts no AI work.'));
  }
  if(profile){
    const details=node('details','detail-section profile-recipe');details.append(node('summary','','Exact checks and limits'));details.open=review;
    const recipe=profile.recipe,facts=node('dl','setup-facts');
    for(const [label,value] of [['Network',recipe.check_network==='loopback'?'Loopback only':recipe.check_network],['Process timeout',`${recipe.timeout_seconds} seconds`],['AI step limit',recipe.max_invocations],['Repair limit',recipe.fix_limit]])facts.append(node('dt','',label),node('dd','',value));
    details.append(facts);for(const argv of recipe.checks||[])details.append(node('pre','',JSON.stringify(argv)));
    const provenance=node('details','detail-section');provenance.append(node('summary','','Source and review identity'),node('pre','wrap-anywhere',JSON.stringify({source:profile.source,profile_hash:profile.profile_hash},null,2)));details.append(provenance);panel.append(details);
    if(review){
      const form=node('form','profile-approval'),label=node('label','field','Your name for this decision'),actor=node('input');actor.id='profile-actor';actor.required=true;actor.maxLength=120;actor.autocomplete='name';actor.value=previousActor;label.append(actor);
      const confirm=node('label','setup-confirmation'),checkbox=node('input');checkbox.type='checkbox';checkbox.required=true;confirm.append(checkbox,node('span','','Use these exact checks and limits for new tasks in this project.'));
      const submit=node('button','button task-sync','Use these project checks');submit.type='submit';form.append(label,confirm,submit);
      form.addEventListener('submit',async event=>{event.preventDefault();if(state.taskRequest||!form.reportValidity())return;await profileAction({action:'approve',profile_hash:profile.profile_hash,actor:actor.value},'Project checks are ready.');});panel.append(form);
    }
  }
  const proposal=node('details','detail-section');proposal.open=!ready&&!review;proposal.append(node('summary','',profile?'Change project checks':'Choose checks from a completed version'));
  const form=node('form','profile-proposal'),label=node('label','field','Completed version'),select=node('select');select.required=true;select.name='run_id';
  const empty=node('option','','Choose a completed version');empty.value='';select.append(empty);
  for(const run of state.runs.filter(run=>run.status==='accepted'||run.id==='first-feature')){const option=node('option','',run.title||run.id);option.value=run.id;select.append(option);}
  if(select.options.length===2)select.value=select.options[1].value;
  label.append(select);const submit=node('button','button task-sync','Review these checks');submit.type='submit';form.append(label,submit);
  form.addEventListener('submit',async event=>{event.preventDefault();if(state.taskRequest||!form.reportValidity())return;await profileAction({action:'propose',run_id:select.value},'The checks are ready for your review below.');});
  if(select.options.length===1){submit.disabled=true;submit.dataset.unavailable='true';form.append(node('p','body-text','No completed version or reviewed initial setup is available. Your task stays saved; inspect the initial project setup to establish its checks.'));}
  proposal.append(form);panel.append(proposal);updateTaskButtons();
}
async function profileAction(body,message){
  const project=state.project;state.taskRequest=true;updateTaskButtons();taskNotice('');
  try{
    const response=await api(profilePath()+'/actions',body);
    if(state.project===project&&state.selection==='profile'){
      state.profile=response.profile;state.taskRefs=null;
      if(body.action==='approve'&&state.profileReturnTask?.project===project){const id=state.profileReturnTask.id;state.profileReturnTask=null;openTask(id);taskNotice('Project checks are ready. Plan task is the next step.');}
      else{renderProfile();taskNotice(message);}
    }
  }catch(failure){taskNotice(failure.message,true);}
  finally{state.taskRequest=false;updateTaskButtons();await poll();}
}

function renderRunHistory(run, task) {
  const refs = state.refs; const ids = task?.run_ids || [run.id];
  const signature = JSON.stringify([run.id, ids, task?.canonical_run_id, state.runs.map((item) => [item.id, item.status])]);
  if (refs.historyContent.dataset.signature === signature) return;
  refs.historyContent.dataset.signature = signature; const fragment = document.createDocumentFragment();
  if (task && task.canonical_run_id !== run.id) {
    const note = node("p", "history-context", "You are reading an earlier attempt. The task's current result is recorded separately.");
    const current = node("button", "button button-quiet", "Open current task result"); current.type = "button"; current.addEventListener("click", () => selectRun(task.canonical_run_id)); fragment.append(note, current);
  }
  const list = node("ul", "task-history");
  for (const id of ids) {
    const saved = state.runs.find((item) => item.id === id); const item = node("li");
    const button = node("button", "history-run-button"); button.type = "button"; button.append(node("span", "", id), node("span", "history-run-status", `${id === task?.canonical_run_id ? "Current result · " : ""}${saved ? statusLabel(saved) : "Inspect saved attempt"}`));
    if (id === run.id) button.setAttribute("aria-current", "true"); button.addEventListener("click", () => selectRun(id)); item.append(button); list.append(item);
  }
  fragment.append(list); refs.historyContent.replaceChildren(fragment);
}
function verificationLabel(status) {
  return ({ pass: "Passed", fail: "Failed", accept: "Accepted", changes_requested: "Changes requested", not_run: "Not started", running: "Running", passed: "Passed", failed: "Failed", blocked: "Blocked", pending: "Pending", accepted: "Accepted", awaiting_acceptance: "Waiting for your acceptance", not_accepted: "Not accepted" })[status] || status || "Not recorded";
}
function renderVerification(run) {
  const panel = state.refs.verificationPanel; const evidence = run.verification;
  const signature = JSON.stringify([evidence || run.handoff, run.verification_task?.report, run.verification_task?.receipt_hash]);
  if (panel.dataset.signature === signature) return;
  const open = new Set([...panel.querySelectorAll("details[open]")].map((item) => item.dataset.key)); panel.dataset.signature = signature;
  const content = document.createDocumentFragment();
  if (run.verification_task?.report) {
    const host = section("Recorded host verification"); const report = run.verification_task.report;
    host.append(node("p", "body-text", report.summary || "")); const observations = node("ul", "verification-criteria");
    for (const item of report.observations || []) observations.append(node("li", "", `${item.id}: ${verificationLabel(item.status)} · ${item.evidence || ""}`));
    host.append(observations); if (report.artifacts?.length) host.append(node("p", "small muted", `${report.artifacts.length} local evidence files are integrity-bound to the recorded candidate.`)); content.append(host);
  }
  const intro = section("Verification result"); intro.append(node("p", "body-text", evidence?.summary || "No verification result has been recorded for this attempt.")); content.append(intro);
  const checks = section("Project checks"); const observed = evidence?.checks;
  checks.append(node("p", "verification-verdict", verificationLabel(observed?.status)));
  if (observed && observed.total) checks.append(node("p", "small muted", `${observed.passed || 0} passed · ${observed.failed || 0} failed · ${observed.pending || 0} pending · ${observed.total} ${observed.total === 1 ? "check" : "checks"}`));
  const list = node("ul", "verification-checks");
  for (const check of observed?.items || []) { const item = node("li"); item.append(node("span", "verification-check-status", verificationLabel(check.status)), node("pre", "", JSON.stringify(check.argv))); if (check.returncode !== null && check.returncode !== undefined) item.append(node("p", "small muted", `Exit code ${check.returncode}`)); list.append(item); }
  if (!list.children.length) list.append(node("li", "small muted", "Project checks have not produced results for this candidate.")); checks.append(list); content.append(checks);
  const qa = section("Independent QA"); qa.append(node("p", "verification-verdict", verificationLabel(evidence?.qa?.status)));
  const qaSummary = evidence ? evidence.qa?.summary : run.handoff?.qa;
  if (qaSummary) qa.append(node("p", "body-text", qaSummary));
  if (evidence?.qa?.criteria?.length) {
    const details = node("details", "verification-details"); details.dataset.key = "qa-criteria"; details.open = open.has(details.dataset.key); details.append(node("summary", "", "Read the acceptance evidence")); const criteria = node("ul", "verification-criteria");
    for (const item of evidence.qa.criteria) { const entry = node("li"); entry.append(node("strong", "", item.criterion), node("p", "", `${verificationLabel(item.verdict)}${item.evidence ? ` · ${item.evidence}` : ""}`)); criteria.append(entry); } details.append(criteria); qa.append(details);
  }
  for (const name of ["findings", "blockers"]) if (evidence?.qa?.[name]?.length) { const heading = node("h4", "", name === "findings" ? "QA findings" : "QA blockers"); const entries = node("ul", "verification-criteria"); for (const item of evidence.qa[name]) entries.append(node("li", "", typeof item === "string" ? item : JSON.stringify(item))); qa.append(heading, entries); }
  content.append(qa);
  const changes = section("Changes reported by the engineer");
  const changeSummary = evidence ? evidence.changes?.summary : run.handoff?.engineer;
  changes.append(node("p", "body-text", changeSummary || "The engineer has not reported changes for this attempt."));
  if (evidence?.changes?.files?.length) { const files = node("ul", "reported-files"); for (const file of evidence.changes.files) files.append(node("li", "", typeof file === "string" ? file : file.path || JSON.stringify(file))); changes.append(files); }
  for (const limitation of evidence?.changes?.limitations || []) changes.append(node("p", "small muted", limitation)); content.append(changes);
  const acceptance = section("Your acceptance"); acceptance.append(node("p", "verification-verdict", verificationLabel(evidence?.acceptance?.status)));
  if (evidence?.acceptance?.actor) acceptance.append(node("p", "body-text", `Recorded by ${evidence.acceptance.actor}${evidence.acceptance.at ? ` · ${new Date(evidence.acceptance.at).toLocaleString()}` : ""}`));
  content.append(acceptance); panel.replaceChildren(content);
}
function buildActivity() {
  const panel = section("Run activity"); panel.classList.add("run-activity");
  const current = node("p", "activity-current"); current.setAttribute("role", "status");
  const meta = node("p", "activity-meta");
  const stages = node("ol", "run-stages"); stages.setAttribute("aria-label", "Delivery stages");
  const notice = node("p", "activity-notice");
  const toolbar = node("label", "activity-follow"); const follow = node("input"); follow.type = "checkbox";
  toolbar.append(follow, node("span", "", "Follow output"));
  const output = node("div", "activity-output"); output.tabIndex = 0; output.setAttribute("role", "region"); output.setAttribute("aria-label", "Recent run output");
  const empty = node("p", "activity-empty", "No output yet.");
  const timeline = node("details", "activity-timeline"); timeline.append(node("summary", "", "Events"));
  const events = node("ol", "activity-events"); timeline.append(events);
  follow.addEventListener("change", () => { if (follow.checked) output.scrollTop = output.scrollHeight; });
  panel.append(current, meta, stages, notice, toolbar, empty, output, timeline);
  return { panel, current, meta, stages, notice, follow, output, empty, timeline, events, entries: new Map() };
}
function activityStatus(status) {
  return ({ pending: "Not started", running: "Working", waiting: "Your decision", completed: "Complete", blocked: "Blocked", interrupted: "Needs inspection", failed: "Failed", skipped: "Not run", in_progress: "Working", in_review: "Your decision" })[status] || status || "Recorded";
}
function activityTime(value) {
  const date = new Date(value); return Number.isNaN(date.getTime()) ? "" : date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}
function renderActivity(activity) {
  const refs = state.refs?.activity; if (!refs) return;
  refs.panel.hidden = !activity; if (!activity) return;
  const current = activity.current || {};
  setText(refs.current, current.label || "Waiting for the next activity");
  refs.current.dataset.status = current.status || "waiting";
  const meta = [current.live ? "Live local worker" : "Saved activity"];
  if (current.started_at) {
    meta.push(`Started ${activityTime(current.started_at)}`);
    const seconds = Math.max(0, Math.floor((Date.now() - Date.parse(current.started_at)) / 1000));
    if (current.live && current.status === "running" && Number.isFinite(seconds)) meta.push(`Elapsed ${Math.floor(seconds / 60)}m ${seconds % 60}s`);
  }
  setText(refs.meta, meta.join(" · "));
  setText(refs.notice, [activity.notice, activity.truncated && "Showing recent activity; earlier output has been omitted."].filter(Boolean).join(" "));
  refs.notice.hidden = !refs.notice.textContent;
  const signature = JSON.stringify(activity.stages || []);
  if (refs.stages.dataset.signature !== signature) {
    refs.stages.replaceChildren(...(activity.stages || []).map((stage) => {
      const item = node("li"); item.dataset.status = stage.status;
      if (["running", "waiting"].includes(stage.status)) item.setAttribute("aria-current", "step");
      item.append(node("span", "stage-name", stage.label), node("span", "stage-status", activityStatus(stage.status))); return item;
    })); refs.stages.dataset.signature = signature;
  }
  const scrollTop = refs.output.scrollTop;
  const items = activity.items || []; const keys = new Set(items.map((item) => item.id));
  for (const [id, entry] of refs.entries) if (!keys.has(id)) { entry.element.remove(); refs.entries.delete(id); }
  for (const item of items) {
    let entry = refs.entries.get(item.id);
    if (!entry) {
      const element = node("details", "activity-entry"); element.open = true;
      const heading = node("summary"); const label = node("span", "activity-entry-label"); const status = node("span", "activity-entry-status"); heading.append(label, status);
      const command = node("pre", "activity-command"); const output = node("pre", "activity-text"); element.append(heading, command, output);
      entry = { element, label, status, command, output }; refs.entries.set(item.id, entry); refs.output.append(element);
    }
    setText(entry.label, item.label || "Recorded activity"); setText(entry.status, activityStatus(item.status));
    setText(entry.command, typeof item.command === "string" ? item.command : item.command ? JSON.stringify(item.command) : ""); entry.command.hidden = !entry.command.textContent;
    setText(entry.output, item.output || ""); entry.output.hidden = !entry.output.textContent;
  }
  refs.output.hidden = items.length === 0; refs.empty.hidden = items.length > 0; refs.follow.disabled = items.length === 0;
  refs.output.scrollTop = refs.follow.checked ? refs.output.scrollHeight : scrollTop;
  const eventsSignature = JSON.stringify(activity.events || []);
  if (refs.events.dataset.signature !== eventsSignature) {
    refs.events.replaceChildren(...(activity.events || []).map((event) => {
      const item = node("li"); item.append(node("time", "", activityTime(event.at)), node("span", "", event.label)); return item;
    })); refs.events.dataset.signature = eventsSignature;
  }
}
function followRequestedRun(runId) {
  const focused = typeof defaultNextStepMode === 'function' && defaultNextStepMode() !== 'full';
  document.querySelector(".work-layout").classList.remove("is-overview"); state.workspaceTabs.set(workspaceKey(runId), focused ? "overview" : "activity");
  rememberTaskFields(); rememberFields(); state.selection = "run"; state.run = runId; state.taskRefs = null; state.refs = null; state.formKey = null; state.detail = null;
  buildDetail(); setText(state.refs.title, state.tasks.find((task) => task.id === state.taskId)?.fields.title || "Planning this task"); setText(state.refs.summary, "Planning requested. The product lead will prepare a scope for your review."); state.refs.review.hidden = true; state.refs.reason.hidden = true;
  renderActivity({ current: { label: "Planning requested", status: "waiting", live: false }, stages: [], events: [], items: [], notice: "Waiting for the coordinator's first saved activity. Engineering will wait for your scope approval." });
  if (focused && state.refs.nextStepDesk) {
    const desk=state.refs.nextStepDesk;state.refs.review.hidden=false;desk.panel.hidden=false;
    state.refs.tabs.panels.overview.classList.add('next-step-focused');
    setText(desk.heading,'Request received');setText(desk.title,'Planning this task');
    setText(desk.instruction,'Your planning request was received. Wait for recorded progress; no extra click is needed. The scope review will appear here when it is ready.');
  }
  document.querySelector(".work-layout").classList.add("is-detail"); markSelection(); $("detail").focus({ preventScroll: true });
}
function buildHostVerification() {
  const panel = section("Verify the missing prerequisite"); panel.classList.add("host-verification"); panel.hidden = true;
  const title = panel.querySelector("h3"); const description = node("p", "body-text");
  const status = node("p", "host-check-status"); status.setAttribute("role", "status");
  const feedback = node("p", "host-check-feedback"); feedback.setAttribute("role", "status"); feedback.hidden = true;
  const instruction = node("p", "host-check-instruction"); const details = node("dl", "host-check-facts");
  const checks = node("ul", "host-check-list"); const help = node("p", "host-check-help");
  const actorLabel = node("label", "field host-check-actor", "Your name for this verification record"); const actor = node("input"); actor.type = "text"; actor.maxLength = 120; actor.autocomplete = "name"; actorLabel.append(actor);
  const effects = node("details", "host-check-effects"); effects.append(node("summary", "", "What this check will do")); const effectList = node("ul"); const identity = node("p", "mono wrap-anywhere"); effects.append(effectList, identity);
  const evidence = node("div", "host-check-evidence"); const controls = node("div", "host-check-controls"); const error = node("p", "form-error"); error.setAttribute("role", "alert"); error.hidden = true;
  const refs = { panel, title, description, status, feedback, instruction, details, checks, help, actorLabel, actor, effects, effectList, identity, evidence, controls, error, run: null };
  actor.addEventListener("input", () => { if (!refs.run) return; const key = `${state.project}/${refs.run.id}`; state.verificationActors.set(key, actor.value); for (const other of [state.refs?.hostCheck, state.refs?.activityCheck, state.refs?.guided?.technical]) if (other && other !== refs) other.actor.value = actor.value; });
  panel.append(description, status, feedback, instruction, details, checks, help, actorLabel, controls, error, evidence, effects);
  return refs;
}
function renderHostVerification(refs, run) {
  const check = (refs.guidedOnly || run.guided_verification?.enabled) ? {...run.verification_task, can_continue:false, can_record:false,
    can_run:!run.guided_verification?.project_checks?.needed && Boolean(run.verification_task?.can_run)} : run.verification_task;
  refs.run = run; refs.panel.hidden = !check?.configured || run.status !== "blocked" || (run.blocked_kind !== "prerequisite" && !check.evidence_only && !(check.id === "jul-quiz-browser-v1" && run.qa_recovery?.available));
  if (refs.panel.hidden) return;
  const progress = check.progress || {}; const key = `${state.project}/${run.id}`;
  setText(refs.title, check.title || "Desktop verification"); setText(refs.description, check.description || "Run the missing check and record evidence before continuing to QA.");
  if (check.id !== "jul-quiz-browser-v1" && !check.evidence_only && typeof browserPlanVisible === "function" && browserPlanVisible(run) && ["unavailable", "review"].includes(check.status)) { refs.panel.hidden = true; return; }
  const labels = { review: "Ready to verify", reserved: "Preparing verification", running: "Verification is running", passed: "Verification passed", recorded: "Evidence recorded; QA is paused", additional_required: "Saved evidence is valid; another check is needed", failed: "Verification failed", blocked: "Verification needs attention", cancelled: "Verification cancelled", interrupted: "Saved verification needs inspection", unavailable: "Verification is unavailable" };
  setText(refs.status, progress.label || labels[check.status] || "Verification needed");
  const instructions = progress.instructions || progress.instruction || check.instructions || check.instruction;
  const waitingForWorker = check.can_continue && state.job?.status === "running";
  const capacityExhausted = check.can_continue && Number.isInteger(run.budgets?.consumed?.max_invocations) && run.budgets.consumed.max_invocations >= run.budgets.effective.max_invocations;
  const capacityNotice = capacityExhausted ? "Record the passing result first. QA remains paused because all approved calls are used; review additional QA capacity separately." : "";
  setText(refs.instruction, check.notice || capacityNotice || (check.can_record ? "The observations passed. Record this evidence without running QA or changing the approved call limit." : check.evidence_only && check.can_run ? "Review and run this evidence-only check. No delivery role call or capacity approval occurs." : null) || (waitingForWorker ? "The evidence is recorded. Continue to QA becomes available when the active factory job has finished." : Array.isArray(instructions) ? instructions.join("\n") : instructions || (check.can_continue ? "The required observations are recorded. Continue to QA to have the candidate reviewed again." : check.can_run ? "Review the local effects below, then run verification. The check will guide you through any native-app actions it needs." : "Inspect the recorded result below before retrying this check.")));
  const facts = progress.details && typeof progress.details === "object" ? progress.details : {};
  setText(refs.feedback, facts.last_check ? `Step not verified yet: ${facts.last_check}` : ""); refs.feedback.hidden = !facts.last_check;
  const factSignature = JSON.stringify(facts);
  if (refs.details.dataset.signature !== factSignature) { refs.details.replaceChildren(); for (const [name, value] of Object.entries(facts)) if (!["last_check", "capture_mode"].includes(name) && ["string", "number", "boolean"].includes(typeof value)) refs.details.append(node("dt", "", name.replaceAll("_", " ")), node("dd", "", value)); refs.details.dataset.signature = factSignature; }
  refs.details.hidden = !refs.details.childElementCount;
  const checksSignature = JSON.stringify(check.checks || []);
  if (refs.checks.dataset.signature !== checksSignature) { refs.checks.replaceChildren(...(check.checks || []).map((item) => node("li", "", typeof item === "string" ? item : item.title || item.id))); refs.checks.dataset.signature = checksSignature; }
  setText(refs.help, check.permission_help || progress.permission_help || ""); refs.help.hidden = !refs.help.textContent;
  refs.actorLabel.hidden = !check.can_run && !check.can_record;
  if (document.activeElement !== refs.actor) refs.actor.value = state.verificationActors.get(key) ?? (rememberedActor() || check.actor || check.actor_suggestion || "");
  const localError = state.verificationErrors.get(key); setText(refs.error, localError || check.error || ""); refs.error.hidden = !refs.error.textContent;
  const effectsSignature = JSON.stringify([check.effects, check.candidate, check.recipe_hash, check.timeout_seconds]);
  if (refs.effects.dataset.signature !== effectsSignature) { refs.effectList.replaceChildren(...(check.effects || []).map((item) => node("li", "", item))); setText(refs.identity, `Time limit: ${check.timeout_seconds} seconds\nCandidate: ${check.candidate}\nRecipe: ${check.recipe_hash}`); refs.effects.dataset.signature = effectsSignature; }
  const report = check.report; const reportSignature = JSON.stringify(report || null);
  if (refs.evidence.dataset.signature !== reportSignature) { refs.evidence.replaceChildren(); if (report) { refs.evidence.append(node("h4", "", "Recorded verification"), node("p", "", report.summary || "")); const list = node("ul"); for (const observation of report.observations || []) list.append(node("li", "", `${observation.id}: ${verificationLabel(observation.status)}${observation.evidence ? ` · ${observation.evidence}` : ""}`)); refs.evidence.append(list); if (report.artifacts?.length) refs.evidence.append(node("p", "small muted", `${report.artifacts.length} local evidence ${report.artifacts.length === 1 ? "file" : "files"} recorded with integrity hashes.`)); } refs.evidence.dataset.signature = reportSignature; }
  const flags = [Boolean(check.can_run), Boolean(check.can_capture || progress.can_capture), Boolean(check.can_next || progress.can_next), Boolean(check.can_cancel || progress.can_cancel), Boolean(check.can_continue), Boolean(check.can_record)];
  const controlSignature = JSON.stringify([flags, capacityExhausted, check.attempt_id, progress.step, check.step, facts.capture_mode, facts.take, state.verificationBusy, state.busy, state.job?.status]);
  if (refs.controls.dataset.signature !== controlSignature) {
    const focused = document.activeElement?.dataset.hostAction; refs.controls.replaceChildren();
    const add = (label, action, disabled, quiet = false) => { const button = node("button", `button${quiet ? " button-quiet" : ""}`, label); button.type = "button"; button.dataset.hostAction = action; button.disabled = disabled || state.verificationBusy || state.busy; button.addEventListener("click", () => submitHostVerification(refs, action)); refs.controls.append(button); };
    if (flags[0]) add(check.status === "review" ? "Run verification" : "Retry verification", "verify", state.job?.status === "running");
    if (flags[1]) add(facts.capture_mode === "timed" ? (Number(facts.take) > 1 ? "Retry timing recording" : "Start timing recording") : "Check this step", "capture", false);
    if (flags[2]) add("Next verification step", "next", false);
    if (flags[3]) add("Cancel verification", "cancel", false, true);
    if (flags[4]) add(capacityExhausted ? "Record result; review QA capacity" : "Continue to QA", "continue-verified", state.job?.status === "running");
    if (flags[5]) add("Record evidence; keep QA paused", "record-verification", state.job?.status === "running");
    refs.controls.dataset.signature = controlSignature; if (focused) refs.controls.querySelector(`[data-host-action="${focused}"]`)?.focus({ preventScroll: true });
  }
  syncActiveHostControls(refs);
}
async function submitHostVerification(refs, action) {
  if (state.verificationBusy || !refs.run) return;
  const run = refs.run; const project = state.project; const key = `${project}/${run.id}`; const check = run.verification_task; const progress = check.progress || {}; let body;
  if (action === "verify") {
    const actor = refs.actor.value.trim(); if (!actor) { state.verificationErrors.set(key, "Enter your name for the verification record."); refs.actor.focus(); renderHostVerification(refs, run); return; }
    state.verificationActors.set(key, actor); body = { action: "verify", recipe_hash: check.recipe_hash, candidate: check.candidate, actor };
  } else if (action === "record-verification") {
    const actor = refs.actor.value.trim(); if (!actor) { state.verificationErrors.set(key, "Enter your name for the evidence record."); refs.actor.focus(); renderHostVerification(refs, run); return; }
    state.verificationActors.set(key, actor); body = { action, receipt_hash: check.receipt_hash, candidate: check.candidate, actor };
  } else if (action === "continue-verified") body = { action, receipt_hash: check.receipt_hash };
  else body = { action: "verification-step", attempt_id: check.attempt_id, step: progress.step || check.step || "", operation: action };
  state.verificationBusy = true; state.verificationErrors.delete(key);
  for (const component of [state.refs?.hostCheck, state.refs?.activityCheck, state.refs?.guided?.technical]) if (component) renderHostVerification(component, run);
  try { const response = await api(runPath(run.id, project) + "/actions", body); if (response.job) { state.job = response.job; renderJob(); } }
  catch (failure) { state.verificationErrors.set(key, failure.message); }
  finally {
    state.verificationBusy = false;
    if (state.project === project && state.run === run.id && state.selection === "run") for (const component of [state.refs?.hostCheck, state.refs?.activityCheck, state.refs?.guided?.technical]) if (component) renderHostVerification(component, component.run);
    if(state.refs?.nextStepDesk && state.detail)renderNextStepDesk(state.refs.nextStepDesk,state.detail,state.refs);
    await poll();
  }
}
start();
