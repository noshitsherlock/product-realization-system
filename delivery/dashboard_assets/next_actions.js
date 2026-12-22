"use strict";

// These labels describe navigation. Execution stays in the reviewed forms.
function nextStepNavigationLabel(item) {
  if (item.kind === "add_task") return "Find your next task";
  if (item.kind === "profile") return "Review project checks";
  return item.owner === "Factory" ? "View current work" : "Open recommended task";
}

function guidanceNavigationLabel(guide, run) {
  if (run?.recovery?.visible && run.recovery.next?.label) return run.recovery.next.label;
  if (typeof completionReviewNeeded === "function" && completionReviewNeeded(run)) return "Review software acceptance change";
  if (guide?.target === "checks-history") return "Open Checks & history";
  if(typeof guidedTestingVisible==="function"&&guidedTestingVisible(run)&&run.status!=="accepted")return guidedNavigationLabel(run);
  if (guide?.target === "qa-recovery") {
    return {"stop-preview-for-checks":"Stop app before technical checks","technical-checks":"Review technical checks","preview":"Test the app","phone":"Set up phone testing","event":"Record event checks"}[qaRecoveryNextStep(run)] || "Resolve QA blockers";
  }
  if (run?.qa_corrections?.can_request) return "Review QA corrections";
  const labels = { activity: "View activity", host: "Open verification", browser: "Review browser verification",
    plan: "Review planning", save: "Review unsaved changes", profile: "Review project checks",
    history: "Inspect saved execution", inspect: "Inspect saved planning", verification: "Review verification",
    evidence: "Review verification needs", closure: "Review closure options",
    dependencies: "Review dependencies", handoff: "Review accepted version", project: "Choose next task" };
  if (guide.target === "host" && guide.action === "Continue QA") return "Review QA continuation";
  if (guide.target === "review") {
    if (run?.status === "awaiting_scope") return "Review scope";
    if (run?.status === "awaiting_acceptance") return "Review candidate";
    if (run?.blocked_kind === "limit") return "Review capacity";
    if (run?.blocked_kind === "execution_readiness") return "Review runtime readiness";
    if (run?.blocked_kind === "handoff") return "Review correction";
    return "Review continuation";
  }
  return labels[guide.target] || "Review next action";
}

function guidanceNavigationEffect(guide, run) {
  // The prominent button navigates. Its later decision has a separate effect.
  return "Opens the review section. This button starts no AI work.";
}
function guidanceDecisionEffect(guide, run) {
  if (run?.recovery?.visible) return run.recovery.next?.effect || "";
  if (typeof completionReviewNeeded === "function" && completionReviewNeeded(run)) return "Then: review the exact AC-09 change before approving. Intended-display testing stays pending.";
  if (guide?.target === "qa-recovery") return "Review capacity, repair and evidence separately. Opening the recovery flow starts no AI work.";
  if (run?.qa_corrections?.can_request) return guide.consequence;
  if (guide.target === "plan") return "Then: Plan task requests one AI planning reply; engineering waits for scope approval.";
  if (guide.target === "profile") return "Then: adopting project checks is a local decision with no AI work.";
  if (guide.target === "review" && run?.status === "awaiting_scope") return run.dependency_update
    ? "Then: approve this exact scope; dependencies still need their separate review."
    : "Then: approving the scope can start engineering and QA within the approved AI allowance.";
  if (guide.target === "review" && run?.status === "awaiting_acceptance") return "Then: acceptance is a local decision with no AI call. Publishing is separate.";
  if (guide.target === "review" && run?.blocked_kind === "limit") return "Then: review capacity. Increasing it and resuming work are separate decisions.";
  if (guide.target === "review" && run) return "Then: confirming continuation may use the remaining approved AI allowance.";
  return guide.consequence || "";
}
function journeyRunKind(run) {
  if (!run) return "idle";
  if (run.interruption_recovery?.available) return run.interruption_recovery.can_recover ? "you" : "blocked";
  if (run.status === "accepted") return "done";
  if (run.status === "closed_not_accepted") return "closed";
  if (run.activity?.current?.live && run.activity.current.status === "running") return "working";
  if (run.status === "running") return run.presentation?.section === "in_progress" ? "working" : "blocked";
  if (run.verification_needs && run.presentation?.guidance?.target === "evidence") return "you";
  if (["unavailable", "interrupted"].includes(run.status) || (run.status === "blocked" && run.blocked_kind === "limit")) return "blocked";
  if (run.actions?.length || ["awaiting_scope", "awaiting_acceptance", "awaiting_dependencies", "ready", "blocked"].includes(run.status)) return "you";
  return "idle";
}
function journeyItemKind(item, groupId, run) {
  if (groupId === "done") return "done";
  if (groupId === "closed") return "closed";
  if (run) return journeyRunKind(run);
  // Group placement is explicit coordinator presentation, never a prose guess.
  return {needs_decision:"you", in_progress:"working", up_next:"idle"}[groupId] || "idle";
}

function jobNoticeIdentity(job) {
  return JSON.stringify([job.id, job.status, job.finished_at || "", job.error || ""]);
}

function jobNoticeContext(job, view) {
  if (!job) return { visible: false, active: false, source: null };
  const active = job.status === "running";
  const project = Boolean(job.project_id && view.view === "project" && job.project_id === view.projectId);
  const overview = view.selection === "project";
  const run = project && (overview || (view.selection === "run" && view.runId === job.run_id)
    || (view.selection === "task" && (view.taskRunIds || []).includes(job.run_id)));
  let matches = false, source = null;
  if (job.discussion_id) {
    source = "discussion";
    matches = project && (overview || (view.selection === "discussion" && view.discussionId === job.discussion_id));
  } else if (job.intake_id) {
    source = "intake";
    matches = (view.view === "intake" && view.intakeId === job.intake_id) || Boolean(job.run_id && run);
  } else if (job.run_id && job.project_id) {
    source = "run"; matches = run;
  }
  // A different project's active job still explains the factory's shared worker.
  // Finished notices belong only to their own task/project/setup/conversation.
  return { visible: Boolean(source && (active || matches)), active, source, matches: Boolean(matches) };
}


// Verification must precede the preview that otherwise holds its target lock.
function qaRecoveryNextStep(run) {
  const recovery=run?.qa_recovery||{}, preview=run?.review_preview||{}, event=run?.event_observations||{};
  if(recovery.can_repair||recovery.can_prepare_capacity||recovery.can_approve_capacity)return "recovery";
  if(event.enabled&&!event.can_record&&!event.ready)return ["preparing","starting","ready","stopping"].includes(preview.status)?"stop-preview-for-checks":"technical-checks";
  if(preview.can_start)return "preview";
  if(preview.status==="ready"&&preview.lan?.can_prepare&&!["ready","enabled"].includes(preview.lan?.status))return "phone";
  return event.can_record&&!event.ready?"event":"recovery";
}

function renderRecoveryBrief(refs, run) {
  const value = run?.recovery;
  refs.recovery.hidden = !value?.visible;
  refs.action.disabled = value?.visible && value.next?.enabled === false;
  if (!value?.visible) return;
  setText(refs.whyLabel, run.status === "running" ? "What is happening" : run.status === "accepted" ? "Current result" : run.status === "closed_not_accepted" ? "Why this run closed" : run.status === "blocked" ? "Why work stopped" : "Why this needs attention");
  setText(refs.why, value.why || "Review the next action before continuing.");
  setText(refs.next, value.next?.reason || value.next?.effect || "Open the review below to see the available decision.");
  const signature = JSON.stringify(value.saved || []);
  if (refs.saved.dataset.signature !== signature) {
    refs.saved.dataset.signature = signature; refs.saved.replaceChildren();
    for (const item of value.saved || []) {
      const row = node("li"), title = node("strong", "", item.label), detail = node("span", "", item.detail || "");
      const status = node("span", "recovery-record-status", {current:"Current",retained:"Kept",historical:"Earlier version",missing:"Not recorded",not_recorded:"Not recorded",recorded:"Recorded"}[item.status] || String(item.status || "Kept").replaceAll("_", " "));
      row.append(title, status, detail); refs.saved.append(row);
    }
  }
  const choiceSignature = JSON.stringify(value.alternatives || []);
  refs.alternatives.hidden = !(value.alternatives || []).length;
  if (refs.choices.dataset.signature !== choiceSignature) {
    refs.choices.dataset.signature = choiceSignature; refs.choices.replaceChildren();
    for (const item of value.alternatives || []) {
      const option = node("div"), button = node("button", "button button-quiet", item.label); button.type = "button"; button.disabled = item.enabled === false;
      button.addEventListener("click", () => openRecoveryDestination(item.target));
      option.append(button, node("p", "small muted", item.effect || item.reason || "Opens a review; starts no work.")); refs.choices.append(option);
    }
  }
}
function openRecoveryDestination(target) {
  const refs = state.refs;
  if (!refs) return;
  const panel = {"gui-filter-verification":refs.guiFilterVerification?.panel,"check-prerequisites":refs.checkPrerequisites?.panel,"planning-retry":refs.planningRetry?.panel,"qa-disposition":refs.qaDisposition?.panel,"closure":refs.closure?.panel,"qa-recovery":refs.qaRecovery?.panel,"checks-history":refs.checksHistory?.panel,"review":refs.form,"handoff":refs.acceptedHandoff?.panel,"evidence":refs.evidence?.panel,"host":refs.hostCheck?.panel,"browser":refs.browserCheck?.panel}[target];
  if (panel && !panel.hidden) { if (target === "review" && refs.secondary) refs.secondary.open = true; revealSection(panel); }
  else { followTaskGuidance(); }
}
