# Factory dashboard journey — approved refinement scope

Product lead: `/root/journey_design_a`. Date: 2026-12-08.

The user explicitly approved implementation of four priorities without follow-up questions: distinguish active/waiting/queued/completed projects and work; show one obvious next action with AI/file/publication consequences; reduce scrolling and repetition with progressive disclosure; use consistent running/waiting/blocked/finished communication. This is the approval basis for the slice, not a new approval request. Review findings are in `journey-design-review.md`.

## Outcome

A local operator can open a project, recognize current work and who acts next, follow the recommended review, understand its immediate and eventual effects, and find evidence/history without reading every saved field. Approved warm Review desk identity and backend workflow remain unchanged.

## Included changes

1. Refine project overview and related task status presentation using existing saved groups/recommendation. Distinguish current attention, confirmed work, saved queue and accepted/closed history; show honest empty states. Use compact history disclosures when appropriate.
2. Refine current guidance and action labels/effect copy. A navigation click must read as navigation; actual execution/approval remains a separate existing control. Identify AI use, local file effects and publication when applicable.
3. Reduce duplicate reasons/consequences and make saved task details, historical attempts and noncurrent explanatory records progressively available. Keep current exact review facts beside the decision that requires them.
4. Consolidate frontend presentation of running, waiting, blocked, queued and finished. Preserve descriptive underlying status and explicit reasons. Claim running only from confirmed current activity/owned worker evidence; distinguish unavailable or interrupted work from normal waiting.

## Observable acceptance conditions

| Area | Acceptance |
| --- | --- |
| Project overview | Disposable mixed-state fixture exposes current attention, active work, queued ideas and completed history distinctly. An absent current category is explained, not silently confused with missing data. Completed history is accessible without dominating the initial reading path. |
| Recommendation | One recommended primary navigation action remains grounded in existing recommendation. Clicking only opens the relevant existing context; it performs no model call or approval. |
| Effects | Saved task, planning, scope, candidate, blocked-capacity and accepted handoff examples distinguish immediate navigation from subsequent AI, file and remote-publication effects. No duplicate no-AI paragraph in the guidance. Unknown consequences are not guessed. |
| State consistency | Same fixture is classified consistently in overview, task list and run guidance. Waiting for a decision is visibly different from blocked/interrupted. An unowned stale running record does not appear confirmed running. Accepted/closed history never looks live. |
| Progressive disclosure | Saved fields, history and optional details can be reopened and edited where already authorized. Applicable exact review identity, actor and confirmation stay visible at consequential decisions. New-task creation remains directly editable. |
| Polling | Typed inputs, focus, selection, open disclosure and reading position survive polling where the existing surface promises preservation. Primary navigation/reveal opens a disclosure containing its target when required. |
| Responsive/accessibility | One batched desktop/narrow browser pass checks long titles/IDs, readable effect copy, no page overflow, keyboard reachable actions/disclosures, visible focus and text state indicators. Reduced-motion behavior remains supported. |
| Safety regressions | Existing exact approval/authority/worker tests pass unchanged in meaning. No rendering, selection or disclosure grants approval or starts AI. No real project mutation is used as design evidence. |

## Constraints and exclusions

No backend workflow widening, new authority, automatic execution, new remote lookup, publish, push, merge, deployment, service purchase or Paperclip restart. Do not redesign palette, typography, navigation model or review world. Preserve original PDF/project data, historical evidence, exact IDs, source links, budgets, candidate-bound facts and actor/checkbox controls. Avoid generic “finished” copy that merges accepted locally, saved commit, published PR and merged/applied outcomes.

The implementation may touch frontend helpers, markup, styles and focused regression checks necessary for these outcomes. Any shared-system contribution must have observable evidence; documenting a larger gap does not complete it.

## Handoff and verification

Engineer implements the bounded refinement and runs focused checks. Independent QA exercises disposable fixtures against these conditions, records actual commands/observations and limitations, and reports concrete failures. Root owns synthesis of independent A and B before detector findings influence design conclusions, checks the completed slice and records reusable feedback. Keep browser inspection of real projects read-only. Do not rerun context or broaden into another full audit once agreed checks pass.

Questions skipped: user explicitly requested no interaction and already approved the four priorities.
