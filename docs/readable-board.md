# Understand project progress

Select a project in the left rail to open its **Project overview**. It answers four questions using that project's saved tasks and coordinator evidence:

- **Needs you:** the decision or inspection required, with an explanation of what the next action starts or records.
- **Working now:** confirmed active work and its current stage. A saved unfinished execution with no confirmed local worker needs inspection.
- **Up next:** saved tasks ordered by explicit operator priority and creation order. Saving an idea starts no agents.
- **Completed:** tasks whose canonical run has recorded candidate acceptance, with a concise recorded outcome and verification summary.

Use **Add task** to capture more work and **Check profile** to review the project's reusable checks. Use **Project overview** to return to the project's progress view. Switching projects keeps their tasks and evidence separate.

**Recommended next step** points to the first pending decision or inspection, then confirmed active work, then the first saved task by your priority and creation order. Its explanation makes this ordering explicit; it does not invent a business priority or start work. When nothing remains, **Add task** is the recommendation.

## Task workspace

Task titles identify the work. Open a task to use these views:

| View | What it explains |
| --- | --- |
| **Overview** | The problem, desired outcome, current state, what has happened and the next action. Scope, continuation and candidate decisions remain exact coordinator actions. |
| **Activity** | Observed roles, stage checkpoints, commands, bounded output and coordinator events. Follow latest output is optional. |
| **Changes & verification** | Engineer-reported changed files, recorded host-check results, QA findings/criterion verdicts, candidate acceptance and limitations. |

Overview is the normal reading view. Explicit planning opens Activity so the action has visible feedback. Polling preserves the selected view, typed fields and output position. See [live activity](local-dashboard.md) for its read-only and restart behavior.

The task guidance stays visible across run tabs. It names the current state, **What happened**, who acts next (**You** or **Factory**), and what the next action means. Its button opens the relevant existing review, guided verification, activity or inspection section. Reviewing is separate from submitting the exact approval or starting a check. A saved idea also points to planning or the prerequisite check-profile review.

Editing a saved idea changes its guidance to **Unsaved changes** and **Save changes**. **Review unsaved changes** returns to its editor; planning remains a separate action after saving.

After acceptance, **Accepted locally** confirms the exact candidate decision. **Try and save accepted version** opens supported temporary previews, actual full-candidate changes and a separate explicit local commit review. A successful receipt records the real **Git commit**; an existing matching HEAD needs no new commit. **Choose next task** returns to project guidance after saving. Publication remains a separate decision and is never inferred from acceptance or a preview. See [the accepted-version handoff](accepted-handoff.md).

## Read the evidence accurately

Header controls such as **Review scope**, **Review planning** and **Review QA continuation** open the relevant existing section. Opening a section requests no AI work. Nearby text explains the effect of the separate confirmation: planning requests a reply, continuation can spend remaining approved calls, and acceptance records a local decision. The reviewed forms remain the place to approve or execute work.

Accepted tasks keep their consumed/original/approved call totals under **Details** rather than showing an urgent capacity warning in the header. Actual exhausted blocked work still shows its capacity state and recovery options. Long completed QA summaries appear under **Read the QA review summary**; expand it to read the complete recorded text. Polling preserves its expansion and focus.

Operation notices identify their owning project and task, setup or conversation. **View task**, **View setup** or **View conversation** navigates to that saved work. A different project's active worker can remain visible with its source so the shared worker's status is understandable. Finished notices appear only in their own context. **Dismiss** hides a finished notice across polls and navigation during this dashboard session; it does not remove any saved result or receipt. A new operation can produce its own notice.

A finished plan is ready for scope review; it is not a finished feature. Implementation, checks, QA and candidate acceptance are separate steps. Check counts refer to recorded command invocations, not a guessed number of unit tests. Current verification excludes results from earlier correction rounds or mismatched candidates.

Changed paths and prose outcomes supplied by agents are labelled as reported. They are not reconstructed historical Git diffs. Missing records remain unavailable or not run. The interface does not infer success from an agent summary or a phase name.

**History** retains technical run IDs and original attempt statuses. Superseded attempts remain accessible beneath their task. Unlinked runs remain available separately; an old blocked attempt does not make its accepted task unfinished. Grouping history never rewrites coordinator evidence or resets budgets.

The same local capability, project registry, protected state and approval boundaries apply. Opening projects, tabs, history or evidence never starts an executor. Release, deployment and publication remain separate actions.

See [approved scope](readable-board-scope.md), [verification](readable-board-qa.md), [task planning](project-backlog.md) and [dashboard startup](local-dashboard.md).


Completed history is shown newest first in both the project overview and task queue. Recorded acceptance time determines completion order; older records fall back to their update time. Linked tasks and unlinked runs are ordered together, with unknown dates last and equal dates stable. Pending work keeps its priority/creation order. The Completed heading explicitly says “newest first” so historical acceptance is not mistaken for the current version.
