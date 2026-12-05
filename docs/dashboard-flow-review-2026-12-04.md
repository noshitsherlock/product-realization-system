# Dashboard flow review — 2026-12-04

Method: dual-agent (A: flow_design_review · B: github_handoff_qa), plus coordinator inspection of the live dashboard.

The Review desk visual identity fits the product. Preserve it. The main weakness is continuity between decisions: important guidance exists in saved state but is suppressed in the interface, and a misunderstood proposed scope has no correction journey.

| Heuristic | Score / 4 | Key issue |
| --- | ---: | --- |
| Visibility of system status | 3 | Old handoff notice and completed call-limit warning compete with the current state. |
| Match to the real world | 3 | Useful task language; some implementation vocabulary remains. |
| User control and freedom | 2 | Proposed scope offers approval without a revision path. |
| Consistency and standards | 3 | Some header navigation labels imply execution. |
| Error prevention | 4 | Exact reviews, explicit confirmation and stale-identity rejection. |
| Recognition over recall | 2 | Recommendation and consequences are not visible where needed. |
| Flexibility and efficiency | 2 | Repetitive handoffs; project GitHub navigation chooses a task implicitly. |
| Aesthetic and minimalist design | 3 | Coherent restrained identity; accepted summary is too dense. |
| Error recovery | 3 | Interrupted actions reconcile explicitly; plan correction is missing. |
| Help and documentation | 2 | Key action consequences are tooltip-only. |
| **Total** | **27/40** | **A qualitative UX assessment, not an automated test score.** |

What works: distinct task groups and a focused workspace, separate observed activity and saved evidence, explicit acceptance/commit/publication/update decisions, and stable desktop/narrow layouts in inspected views. The automated detector emitted one cream-palette warning, which is a false positive against the user-selected warm Review desk direction. No palette replacement is recommended.

The highest-impact findings are:

| Priority | Before | Proposed after | Why |
| --- | --- | --- | --- |
| P1 | A proposed scope can be approved but cannot be sent back for revision. | Request changes with feedback, then review a separately identified revised proposal before building. | A misunderstood plan must be correctable without approving the wrong work. |
| P2 | Backend recommendation is unused; action consequences are detached from the DOM. | Show one grounded next step, its reason and its effect as visible text. | Reduce the need to reconstruct the workflow from several panels. |
| P2 | Completed work shows red capacity metadata, lengthy QA prose and persistent global notices. | Show a concise completed outcome, contextual/dismissible notices and detailed evidence under disclosure. | A successful ending should feel complete rather than blocked. |

Cognitive load is moderate, with unnecessary working-memory bridges between project overview and task decisions. Completion is the strongest observed density problem: an accepted NoShitSherlock task shows red 11/11 calls and a long technical QA paragraph before its workspace tabs. A finished handoff banner remains on Add task and New project. Emotional friction peaks earlier when a proposed scope is wrong, since no change request can be made from its scope review.

Persona checks: a first-time operator cannot correct a misunderstood plan; a frequent operator must reconstruct the next action from multiple sections; a keyboard-only reader cannot rely on consequence text available only through hover. These are concrete journey issues, not reasons to replace the visual identity.

Smaller observations: the project-level GitHub updates entry selects the newest completed task, which may not own the desired PR. The run stage tracker ends at acceptance while commit/publication/update records sit elsewhere. Native app launch remains a manual handoff for unsupported preview profiles. These are recorded follow-ups, not implemented fixes.

Recommended next feature: Request changes on an unapproved scope. It should save attributed feedback, preserve the original proposal and revision lineage, clearly identify the paid planning effect and existing capacity, generate a fresh scope identity, reject approval of a superseded scope, survive reload, and keep engineering behind the new approval. Running and accepted work must not be rewritten through this flow. The smaller UI-only follow-up is to expose the existing recommendation/consequence and remove misleading completed-state urgency.

Evidence and limits: the coordinator inspected the running dashboard on desktop and at 390px, including project overview, accepted task, activity, changes/verification, GitHub, Add task and New project. The focused independent workflow batch passed 45 tests using disposable fixtures. Action tests use synthetic role/forge responses; they do not establish another real paid product delivery. Native desktop/clipboard verification, real publication, remote source updates and fresh AI execution were not repeated during this review. The browser plugin failed at bootstrap with a disallowed node:process import; an isolated local Chromium supplied screenshots instead. No user-visible detector overlay was installed.

The independent test batch comprised 7 task/profile tests, 11 browser/evidence tests, 12 accepted-handoff tests, 2 GitHub HTTP tests, 2 sync HTTP tests, 5 owned-progress tests and 6 authority gates. Scope-pending, blocked, verification-ready and candidate-ready states received source/contract coverage rather than additional live-browser coverage. No new temporary dashboard server was started; both owned browser sessions were closed.

Open-work acceptance conditions:

- Scope revision: the operator can submit attributed feedback on an unapproved proposal; original history is preserved, a new proposal requires its own approval, stale approval is rejected, and no engineering begins from the revision request itself. Planning cost/capacity is explicit before submission and interruption/reload cannot replay a paid call.
- Visible guidance: render the existing computed recommendation without changing task priority/order; show its consequence as reading text at desktop/narrow widths; navigation labels describe opening a review, and polling preserves focused edits.
- Completion clarity: an accepted task is not styled as capacity-blocked; technical QA details remain accessible under disclosure; finished notices identify the related task/project and do not persist as unrelated guidance on another project or New project.

These are open findings, not implemented fixes.

Subsequent implementation: the unapproved-scope revision finding is addressed by [Request changes](scope-revisions.md), with [independent verification](scope-revision-qa.md). The recommendation/consequence and completion-clarity findings remain open. The assessment above records the interface as observed during the audit, before that implementation.

Later implementation: recommendation/consequence and completion clarity are addressed by the [approved presentation slice](next-action-clarity-scope.md), with [independent verification](next-action-clarity-qa.md). The original assessment remains a historical observation. The minor project-wide GitHub-selection and post-acceptance tracker observations are separate follow-ups.

Project-level follow-up: [Delivery & GitHub](project-github-handoff.md) now provides explicit multi-delivery selection and separate post-acceptance lifecycle evidence, with [independent verification](project-github-handoff-qa.md). The task's build-stage tracker still ends at acceptance; PR/merge/update history is deliberately shown in the project delivery desk rather than inferred as build success.

Source references: `delivery/dashboard.py:474` (approval-only scope action); `delivery/project_tasks.py:289` (second planning request refused); `delivery/dashboard_assets/app.js:192` and `delivery/project_overview.py:330` (unused recommendation); `delivery/dashboard_assets/app.js:256` (detached consequence); `delivery/dashboard_assets/app.js:289` (terminal call-limit styling); `delivery/dashboard_assets/app.js:614` (global completion notice); `delivery/dashboard_assets/github_sync.js:116` (newest completed task selection).
