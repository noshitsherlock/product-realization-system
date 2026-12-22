# Do this next: focused task actions

Date: 2026-12-22. Status: authorized by the user's current request to make the flow super simple and straightforward, together with the existing delegation to complete necessary work. This is a presentation and interaction slice. It grants no new workflow, execution, approval or release authority.

## Problem and intended result

The new project board makes task stages easier to scan, but entering a task still exposes multiple navigation buttons, review panels, fields and explanations. The prominent action can merely scroll to another action. Operators must work out which form matters and whether a previous click actually continued work. This is a concrete usability report from the user; no broader user research is claimed.

The default task workspace should answer three questions in one consistent area: **What do I do now? What do I need to fill in? What happens when I click?** Its current required form and actual action should be visible together. The next recorded state should replace the preceding step in that same area, without a second hunt through the page. Technical detail and the existing full view remain accessible when wanted.

## Direction and implementation boundary

Mode: **Operate**. Refine the existing **Review desk** identity using Emil Design Engineering and Impeccable. Keep warm neutrals, evergreen primary actions, restrained amber attention and text-based status. Preserve Board as the project overview and existing coordinator state as the sole source of truth.

Use a focused **Do this next** surface for the selected task. Show one current decision, its reason, the fields or confirmations it requires, and the actual action. If the factory is working, say that no decision is needed yet and show observed progress rather than another Continue action. Use short consequences beside the control; keep raw IDs, older attempts and optional controls in accessible secondary details.

This is not a new task-state engine. Select the active existing review/control from the current authoritative projections. Do not copy, clone or move shared forms between parents to create the focused view. The earlier hidden host-panel defect demonstrated why DOM identity, handlers and ownership must survive polling and view changes. Presentation may reveal or visually focus existing controls, but must not synthesize arbitrary submissions or infer permission from a label.

A required review is sometimes more than a button: scope, criteria, verifier effects, dependency networking, a capacity change or a destructive consequence must stay inspectable with the current decision. Simplifying the default view cannot hide the material the user must review before confirming it.

## In-scope journeys

- **Captured idea → details → save → plan:** incomplete briefs expose their actual problem/outcome fields. Save remains a metadata action. After a successful save, the same area shows planning as the next explicit action when the adopted profile permits it. Saving must not start a model.
- **Project checks:** when missing or stale, explain why the current task cannot plan and present the real profile preparation/adoption action with a clear way back. Proposal, review and adoption remain distinct effects; adoption must not imply planning started.
- **Scope and capacity:** put the exact current review and attribution/consent fields beside their actual action. Explain separately when a decision only changes allowance and the next step starts work. Do not replace source findings or evidence gaps with generic prerequisite text.
- **Dependencies and source repair:** use the current typed recovery route. Preparation, reviewed install/download and retry retain their existing separate authority. Missing access or unsupported prerequisites remain concrete setup handoffs.
- **Configured verification → QA:** review/setup, registration, Run verification, captured results and QA continuation appear as consecutive current steps. A navigation label must not look like the execution action. Human observations retain their explicit fields and never become machine evidence through this view.
- **Automatic continuation:** show the exact reviewed start when eligible, the observed operation while running, and the meaningful pause reason afterward. The existing cooperative Pause control stays usable while its worker runs. Changing the view, polling or reopening the task starts nothing.
- **Candidate acceptance:** the passed result, its required acceptance fields and actual local acceptance action appear together. Acceptance, commit, GitHub publication and deployment stay distinct.

Retain helpful actor attribution already saved by the browser where available; never treat a remembered name as approval or preserve a checked consent box across changed scope/candidate/review bindings. Required new reasons and genuine observations must not be prefilled with invented claims.

## Observable acceptance conditions

| ID | Condition |
| --- | --- |
| NS-01 | Each supported stopped task has one identifiable current-action area with an accurate instruction, its required fields and the actual enabled/disabled action. There is no mandatory navigation-button → distant form → second discovery loop. A running task clearly says that the factory is working and no new decision is needed. |
| NS-02 | Title-only capture opens the real editable brief; saving valid details exposes the next explicit planning/profile step in the same workspace. Unsaved fields remain intact. Save, navigation and profile review dispatch no model. Planning and scope approval remain explicit existing operations. |
| NS-03 | Scope, allowance, dependency and typed source/evidence recovery select the current authoritative control. Required review facts and action consequences remain inspectable. A competing generic Resume/prerequisite form cannot masquerade as the next action. |
| NS-04 | A configured verifier can be reviewed, started and followed to its result and QA continuation through the focused surface. Actual backend request bodies and source/recipe/receipt bindings are unchanged. Missing, stale, failed or manual-only proof stays blocked with the specific next action. |
| NS-05 | Click acknowledgement precedes observed execution; pending or active operations cannot be submitted twice. Automatic continuation keeps the actual Pause control reachable, finishes the current bounded operation safely and does not dispatch subsequent work after an effective pause. No view change replays work. |
| NS-06 | At desktop and 320px, keyboard focus, typed fields, consent-reset behavior and disclosure state survive ordinary polling. Existing control nodes/handlers retain identity. New current steps do not cause unsolicited page scrolling or tab changes while the operator reads Activity or evidence. Reduced motion retains clear feedback. |
| NS-07 | Full details, logs, exact identities, evidence, historical decisions and optional alternatives remain reachable through explicit controls. Returning to the focused view restores the current step. Backend approval, capacity, acceptance, publication and deployment gates are unchanged. |
| NS-08 | Independent browser/fixture QA covers draft/profile, scope, capacity, verification, active/paused automation and acceptance transitions, including stale/refused/disabled cases and narrow layout. Update usage, PRODUCT/DESIGN and feedback documentation. Distinguish real local HTTP/helper/check behavior, synthetic role fixtures and any read-only live-project inspection. |

## Validation and limits

Use disposable repositories and synthetic roles for mutation tests, with actual local HTTP, existing protected metadata, owned helper/check subprocesses and rendered browser controls. Existing project data may be inspected read-only. Do not claim another live-provider or full real-product pilot from fixture tests. No product source edits, dependency changes, new service, automatic budget increase, automatic approval, commit/publication of a product, deployment or Paperclip operation is included.

The feedback contribution is a reusable focused-action presentation contract and regression coverage for transitions that previously required chat instructions. It does not complete generalized verification feasibility or conversational help; those remain separate work.

## Design review

| Before | After | Why |
| --- | --- | --- |
| A prominent review button only leads to another control elsewhere | Current required fields and actual action share one focused area | Removes discovery between consecutive decisions |
| Several review and optional recovery panels compete | One current step with explicit access to full details and alternatives | Makes the required path recognizable without deleting capability |
| A successful click leaves the next control distant | The next recorded decision occupies the same action area | Preserves orientation across handoffs |
| Budget and history dominate routine actions | Short consequence first, exact constraints beside the review or under details | Keeps meaningful decisions understandable without losing authority |
| Polling can move controls or steal focus | Stable mounted controls with presentation-only focus and no unsolicited scroll | Protects input and makes progress predictable |
