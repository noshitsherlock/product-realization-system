# Make the existing next action visible and truthful

## Decision and purpose

The user approved this slice after scope revision. This document records the authorized work, not an independent approval or a verification result. Help the operator identify the next useful decision, understand what a click actually does, and distinguish completed work from attention still required.

## Approved scope

- Surface the existing computed project recommendation with its task title, owner, reason, next action and consequence. Reuse the saved presentation and current recommendation policy; do not invent priorities, reorder source work or recommend a new task while existing policy selects pending attention or active work.
- Make task-header primary controls describe their true effect. A control that opens a tab, reveals a form or returns to the project must say so. Put its consequence in readable nearby text, including whether that click starts a model call. Keep downstream execution, approval and mutation controls separate, with their existing exact identities and authority. Explain model effects using known action semantics; do not invent prices, durations or guarantees about unknown outcomes.
- Keep recorded budget use accurate, but remove a false red capacity warning from accepted/completed terminal work merely because consumed calls equal the ceiling. Retain genuine exhaustion, readiness, interruption and failure attention on work that still needs a decision. Do not change budgets or eligibility to achieve a calmer display.
- Give long QA summaries a concise reading entry and an accessible disclosure containing the complete available summary. Preserve evidence provenance, criteria, findings and existing verification outcomes. Polling must not repeatedly collapse an open disclosure or move the reader's position.
- Bind finished-operation notices to their actual project and task/run, intake or discussion. Name the subject when needed; never present another item's completion as the selected item's result. Allow dismissal of finished notices without the same job resurfacing on each poll or routine navigation. A later operation with a distinct identity may produce its own notice. Keep durable results available in their existing workspace after dismissal.
- Preserve meaningful running progress, pending decisions, blocked-state recovery and genuine failure messages. Dismissing an informational completion must not erase a saved failure, change a workflow state or authorize a next operation. Notices for failures must remain diagnosable in their owning context.
- Preserve the current Review desk identity, source ordering, recommendation selection, saved approvals, workflow gates and execution authority. Limit changes to presentation and its necessary state handling; no paid calls or current-product mutations are needed to build or verify this slice.

## Observable acceptance

1. A project with pending attention, active work and saved ideas displays the single recommendation already returned by its presentation data, including owner, reason and consequence. Its control opens the matching existing item. Fixtures with only active work, only saved ideas and an empty queue preserve the existing policy and empty-state action.
2. On saved-task planning, scope review, ready-to-resume, prerequisite/QA continuation and accepted handoff states, the header clearly distinguishes opening a review from executing its action. Activating navigation alone makes no mutation request and starts no model call. Visible consequence text remains available without hover and reflects the subsequent execution effect accurately.
3. An accepted/completed run at its call ceiling shows recorded consumption without a false red exhaustion cue. A genuinely blocked exhausted run still communicates the ceiling and retains the correct capacity/recovery controls. Pending, running, interrupted and failed states do not lose their actions or warnings.
4. A long QA summary can be expanded and read completely using keyboard and pointer; its disclosure has a meaningful accessible name and state. Short summaries remain easy to scan. Repeated polls retain expansion, focus and reading position while preserving the original QA status and evidence.
5. Finish operations in each supported context: task/run, intake and discussion. While another item/project is selected, no notice falsely attributes that result to the selection. Dismiss a finished notice, poll repeatedly, navigate away and back, and confirm the same job does not reappear. A distinct newly completed job can appear. Saved receipts/results remain inspectable.
6. Exercise a genuine operation failure and a still-running job. Each retains accurate subject, outcome and useful next guidance; unrelated successful completion cannot replace or imply recovery from the failure. No failure is converted into success merely to simplify a notice.
7. Check desktop and narrow windows together, including long task/project names, a long QA summary and delayed polling. Recommendations, consequences and notices wrap without horizontal page overflow. Keyboard navigation, visible focus, active form input and disclosure state survive polling; no automatic scroll or focus jump follows dismissal or unrelated completion.

## Verification and limits

Use disposable state fixtures and controlled responses to verify recommendation mapping, header navigation versus action requests, terminal versus blocked budget styling, disclosure persistence and job-identity dismissal. Run the existing relevant dashboard/workflow regression checks and one bounded desktop+narrow browser pass, then confirm concrete fixes. Report actual commands and observed behavior; controlled responses are not evidence of live model or external-service success.

No new recommendation algorithm, broad visual redesign, scope-revision behavior, budget increase, automatic engineering, publication, deployment or current-product execution is included. This slice does not promise dismissal persistence across a full browser restart: dismissal must survive polling and routine navigation in the current dashboard session. Durable operation records and existing recovery behavior remain authoritative.

The main risks are confusing navigation cost with the downstream action's model cost, hiding a real active blocker when muting terminal budget emphasis, and suppressing a later failure by reusing an old notice identity. Verify these boundaries with separate state and job fixtures rather than changing workflow rules.

## Verification-driven repair

Hosted regression checking exposed a reproducible pre-existing race between guided verification's final controller write and its completed helper's result write. The bounded repair lets only the already-owned completion wait up to two seconds for that metadata lock, then rechecks attempt identity, running state and source before recording. Interactive decisions retain immediate conflict refusal. This adds no check, replay, model call, approval, capacity or passing-evidence authority; stale/recovered attempts cannot be overwritten. Deterministic before/after and deadline tests accompany the repair.
