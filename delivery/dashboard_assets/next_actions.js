"use strict";

// These labels describe navigation. Execution stays in the reviewed forms.
function nextStepNavigationLabel(item) {
  if (item.kind === "add_task") return "Find your next task";
  if (item.kind === "profile") return "Review project checks";
  return item.owner === "Factory" ? "View current work" : "Open recommended task";
}

function guidanceNavigationLabel(guide, run) {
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
  let cost = "";
  if (guide.target === "plan") cost = "Confirming Plan task requests one AI planning reply.";
  else if (guide.target === "profile") cost = "Reviewing and adopting project checks requests no AI work.";
  else if (guide.target === "review" && run?.status === "awaiting_scope") cost = "Approving the scope can start engineering and QA using the approved AI allowance.";
  else if (guide.target === "review" && run?.status === "awaiting_acceptance") cost = "Confirming acceptance is a local decision with no AI call.";
  else if (guide.target === "review" && run?.blocked_kind === "limit") cost = "Capacity review requests no AI work. Resuming is a separate action.";
  else if (guide.target === "review" && run) cost = "Confirming continuation may use the remaining approved AI allowance.";
  return ["Opening this section requests no AI work.", guide.consequence, cost].filter(Boolean).join(" ");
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
