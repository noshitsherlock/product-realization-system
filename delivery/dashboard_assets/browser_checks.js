"use strict";

function browserPlanVisible(run) {
  const plan = run.browser_verification; const host = run.verification_task;
  if (plan?.available && run.recovery?.visible && run.recovery.next?.target === "browser") return true;
  if (!plan?.available || run.status !== "blocked" || !["prerequisite", "execution_readiness"].includes(run.blocked_kind) || run.phase !== "qa") return false;
  if (!run.qa_evidence_gate && ["running", "reserved", "passed", "continued"].includes(host?.status) && plan.status !== "stale") return false;
  if (host?.can_run && plan.status === "missing") return false;
  return true;
}
function buildBrowserVerification() {
  const panel = section("Browser verification"); panel.classList.add("browser-verification"); panel.hidden = true;
  const status = node("p", "task-current"); status.setAttribute("role", "status");
  const help = node("p", "body-text"); const error = node("p", "form-error"); error.setAttribute("role", "alert"); error.hidden = true;
  const effects = node("details", "browser-effects"); effects.append(node("summary", "", "What this browser check will do")); const effectList = node("ul", "check-list"); effects.append(effectList);
  const coverage = node("div", "browser-coverage");
  const cases = node("ol", "browser-cases");
  const identity = node("code", "identifier");
  const actorLabel = node("label", "field", "Your name for this browser-check review"); const actor = node("input"); actor.type = "text"; actor.maxLength = 200; actor.autocomplete = "off"; actorLabel.append(actor);
  const controls = node("div", "browser-controls");
  const refs = { panel, status, help, error, effects, effectList, cases, identity, actorLabel, actor, controls, coverage, run: null };
  actor.addEventListener("input", () => { if (refs.run) state.verificationActors.set(`${state.project}/${refs.run.id}`, actor.value); });
  panel.append(status, help, error, coverage, effects, cases, identity, actorLabel, controls); return refs;
}
function browserStepText(step) {
  const target = step.target ? `${step.target.by}${step.target.role ? ` ${step.target.role}` : ""}: ${step.target.name}` : "";
  const parts = [step.action.replaceAll("_", " "), target];
  if (step.path !== null) parts.push(step.path);
  if (step.value !== null) parts.push(JSON.stringify(step.value));
  if (step.count !== null) parts.push(`count ${step.count}`);
  return parts.filter(Boolean).join(" · ");
}
function renderBrowserVerification(refs, run) {
  refs.run = run; refs.panel.hidden = !browserPlanVisible(run); if (refs.panel.hidden) return;
  const plan = run.browser_verification; const host = run.verification_task;
  const labels = { missing: "QA needs browser observations", preparing: "Preparing a browser-check plan", review: "Review the proposed browser checks", stale: "The candidate changed · review these checks again", failed: "Browser planning needs attention", interrupted: "Saved browser planning needs inspection" };
  const failedBefore = Boolean(plan.plan_hash && (plan.already_failed || plan.plan_problem));
  setText(refs.status, failedBefore ? "This plan already failed · prepare a new one" : plan.can_review_failure ? "An observed browser check failed" : failedBefore ? "This plan already failed · prepare a new one" : labels[plan.status] || "Browser verification needed");
  const toolkit = plan.toolkit?.available;
  setText(refs.help, !toolkit ? plan.toolkit?.remediation || "Run ./start to install the managed browser toolkit." :
    plan.summary || "Prepare a declarative plan from the approved criteria and candidate source. Preparation consumes one approved role call. Running the reviewed plan starts no model and uses an isolated app copy.");
  const key = `${state.project}/${run.id}`;
  const localError = state.verificationErrors.get(key);
  setText(refs.error, localError || plan.error || (failedBefore && plan.plan_problem ? `Plan problem: ${plan.plan_problem}` : "")); refs.error.hidden = !refs.error.textContent;
  const signature = JSON.stringify([plan.plan_hash, plan.cases, plan.effects, plan.coverage]);
  if (refs.cases.dataset.signature !== signature) {
    refs.coverage.replaceChildren(node("h4", "", "What this plan covers"));
    const list = node("ul", "check-list");
    if (!plan.plan_hash) list.append(node("li", "body-text", "No browser plan has been prepared yet. Prepare a plan, then review its checks before running it."));
    else if (!plan.coverage) list.append(node("li", "body-text", "Earlier plan: criterion coverage is unknown. A passing run proves only its listed steps."));
    else for (const item of plan.coverage) list.append(node("li", "body-text", `${item.criterion} — ${item.case_ids.length ? `Planned cases: ${item.case_ids.join(", ")}${item.not_covered_reason.trim() ? ` · Partly not covered: ${item.not_covered_reason}` : ""}` : `Not covered: ${item.not_covered_reason}`}`));
    refs.coverage.append(list);
    refs.cases.replaceChildren();
    for (const item of plan.cases || []) {
      const li = node("li"); const details = node("details"); details.append(node("summary", "", item.title));
      const steps = node("ol"); for (const step of item.steps) steps.append(node("li", "", browserStepText(step)));
      details.append(steps); li.append(details); refs.cases.append(li);
    }
    refs.effectList.replaceChildren(...(plan.effects || []).map((text) => node("li", "", text)));
    refs.cases.dataset.signature = signature;
  }
  setText(refs.identity, plan.plan_hash ? `Plan: ${plan.plan_hash}\nCandidate: ${plan.candidate}` : ""); refs.identity.hidden = !plan.plan_hash;
  refs.actorLabel.hidden = !plan.can_review && !plan.can_review_failure;
  if (document.activeElement !== refs.actor) refs.actor.value = state.verificationActors.get(key) || "";
  const busy = state.verificationBusy || state.busy || state.job?.status === "running";
  const controlsSignature = JSON.stringify([plan.status, plan.can_prepare, plan.can_review, plan.can_rebind, plan.can_review_failure, plan.failure_hash, plan.already_failed, plan.plan_problem, toolkit, busy, host?.attempt_id]);
  if (refs.controls.dataset.signature !== controlsSignature) {
    refs.controls.replaceChildren();
    const replan = Boolean(plan.plan_hash && (plan.already_failed || plan.plan_problem));
    const add = (label, action, quiet = false) => {
      const button = node("button", `button${quiet ? " button-quiet" : ""}`, label); button.type = "button"; button.disabled = busy;
      button.addEventListener("click", () => browserVerificationAction(refs, action)); refs.controls.append(button);
    };
    if (plan.can_rebind) add("Review for this candidate", "rebind-browser");
    if (!replan && plan.can_review_failure) add("Send failed check to QA", "review-browser-failure");
    if (replan && plan.can_prepare && toolkit) add("Prepare a new plan", "prepare-browser");
    if (replan && plan.can_review_failure) add("Send failed check to QA", "review-browser-failure", true);
    if (plan.can_review && toolkit) add(replan ? "Run the same check again" : "Run reviewed browser check", "run-browser", Boolean(plan.can_review_failure) || replan);
    if (!replan && plan.can_prepare && toolkit) add(plan.plan_hash ? "Prepare another plan" : "Prepare browser check", "prepare-browser", Boolean(plan.plan_hash));
    refs.controls.dataset.signature = controlsSignature;
  }
}
async function browserVerificationAction(refs, action) {
  if (!refs.run || state.verificationBusy || state.job?.status === "running") return;
  const run = refs.run; const plan = run.browser_verification; const project = state.project; const key = `${project}/${run.id}`;
  const body = { action };
  if (action !== "prepare-browser") { body.plan_hash = plan.plan_hash; body.candidate = action === "rebind-browser" ? plan.current_candidate : plan.candidate; }
  if (["run-browser", "review-browser-failure"].includes(action)) {
    if (!refs.actor.value.trim()) { refs.actor.required = true; refs.actor.reportValidity(); refs.actor.focus(); return; }
    body.actor = refs.actor.value.trim(); state.verificationActors.set(key, body.actor);
  }
  if (action === "review-browser-failure") body.failure_hash = plan.failure_hash;
  state.verificationErrors.delete(key); state.verificationBusy = true;
  for (const component of [state.refs?.browserCheck, state.refs?.activityBrowserCheck]) if (component) renderBrowserVerification(component, run);
  try {
    const response = await api(runPath(run.id, project) + "/actions", body);
    if (response.job) { state.job = response.job; renderJob(); }
  } catch (failure) { state.verificationErrors.set(key, failure.message); }
  finally {
    state.verificationBusy = false;
    if (state.project === project && state.run === run.id && state.selection === "run") {
      for (const component of [state.refs?.browserCheck, state.refs?.activityBrowserCheck]) if (component) renderBrowserVerification(component, component.run);
    }
    await poll();
  }
}
