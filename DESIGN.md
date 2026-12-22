# Design: Review desk

User-selected direction on 2026-11-25 for the local delivery control room. Product truth lives in PRODUCT.md; functional scope lives in docs/local-dashboard-scope.md. This is an operational interface for frequent use.

## Visual world

A warm, quiet review desk: pale neutral canvas, clean reading surfaces, precise ruled work rows and a focused detail pane. Brand expression comes from typography, alignment and useful interaction details. Do not imitate paper objects literally or add decorative dashboards, gradients, metric cards or fake activity.

Use a restrained evergreen accent for selection and primary decisions, amber for a required review or blocker, and red for errors/destructive outcomes. Text labels always accompany status color. Keep borders subtle and contrast sufficient. Use system sans-serif typography and system monospace for identifiers, command arrays and counts; no remote font dependency.

## Composition and hierarchy

Projects open on the simple full-width Board: Backlog, Planning, Building, Verification and Accepted. Preserve the existing ruled Overview as an explicit alternate project view. Cards lead with a human title, concise observed activity or pause, next actor and one navigation action. Needs you is an independent text badge and filter across stages, with restrained amber emphasis; avoid turning it into another lifecycle lane. A compact Quick task title entry captures ideas above the lanes, with notes and priority under a native disclosure. Accepted means local acceptance; closed work stays in a separate stable history disclosure. Selecting work opens its focused Do this next task workspace, with the existing full interface available through Full details. Keep run IDs, budgets and older attempts in the relevant reviews or technical/history disclosures rather than every card.

The desktop surface has a narrow project rail, a main work queue and a readable run-detail pane. A concise header establishes local operation and current project. The queue emphasizes what needs the operator's attention before other saved work. Show original/effective/consumed budgets near the decisions they constrain; do not inflate them into decorative metrics.

The selected run's scope, checks, candidate and continuation information have clear sections and bounded reading widths. Exact identifiers are selectable and copyable. Long paths/IDs wrap or truncate with an accessible complete value; they must not force horizontal page scrolling.

On narrow windows, retain a usable list-to-detail path with an explicit back control and accessible project selection. Avoid squeezing three desktop columns onto a phone.

## Interaction

Display one clear next action for each eligible state. Approvals name the exact scope, candidate or extension being approved and require an actor. Preparing an extension and approving it are distinct from resuming work. Refusals remain visible beside their context and preserve input. No action happens merely from selecting a row.

In Full details, run guidance remains above the workspace tabs: a plain current-state heading, who acts next, what happened, the next action and its consequence. Its navigation button names opening or reviewing the existing control, so navigation cannot be mistaken for submitting approval or starting execution. Accepted work offers a focused preview and local-commit handoff, with publication still separate. It shows observed preview state and recorded commit receipts rather than inferring them. Project overview leads with a single recommendation and a reason grounded in saved attention, active work and operator priorities.

Task discovery uses the full project workspace, with a reading-sized conversation beside an editable draft on desktop and stacked sections on narrow windows. Starter prompts fill the composer; only Send requests a reply. Structured suggestions show evidence/assumptions under disclosure and an explicit Use this idea action. Replies never overwrite draft edits. Save task and Plan task remain separate. Transcripts update only when their messages change, preserving input, focus, disclosures and reading position during polling; progress is concise saved text, not estimated percentages or decorative animation.

Polling preserves selection, keyboard focus, scroll position and typed fields. Frequently changing status/count text updates instantly without animation. Buttons have hover, focus, disabled and subtle pointer-press feedback; transitions name exact properties and stay brief. Keyboard-initiated interaction and reduced-motion mode use instant state changes.

## Verification

Run activity sits above the saved review sections. Use a quiet stage list and text status, without estimated percentages or animated progress. Recorded commands and output use bounded, scrollable text with stable disclosures; following new output is an explicit reader control. Only the current concise state is announced. A requested run opens immediately unless the operator has navigated elsewhere; polling never steals focus from approval input.

Check desktop and narrow windows together once, fix concrete failures as one batch and confirm at most once. Include long names, no projects/runs, pending scope, pending extension, blocked/interrupted work, busy actions and failed requests. Real project inspection is read-only; mutations use disposable fixtures.

## New-project extension

The authorized intake flow uses the same Review desk world. Give idea entry and setup review a focused full workspace surface rather than a modal or cramped run-detail panel. Keep saved ideas accessible in the project rail. Clearly separate saving an idea, authorizing Git/scaffold setup, approving a generated feature scope and accepting a candidate. Progress describes observed setup steps; it must not imply the feature works merely because its starter exists. Preserve field values/focus while status polls, and use readable metadata at 12px or above.

## Accepted-version handoff

Keep the accepted-version panel ahead of long historical scope text. Use ruled sections for Run the app and Review changes and save locally. Readiness provides an actual local Open preview link; temporary preview data is explained beside the action. Logs and per-file text diffs stay under stable disclosures. Message/author/decision inputs retain focus and typed edits across polls. Commit review shows the full accepted delta, parent/branch and exact review identity before a separate confirmation; a successful receipt replaces the confirmation with its real commit ID. Unsupported profiles, dirty staging and interrupted work provide concrete manual next actions. No decorative animation or additional modal is needed.

## Dependency review

Extend the same Review desk identity with a readable dependency section in the task workspace. Lead with the package purpose and who acts next. Separate public-registry graph preparation from feature-scope approval, exact install approval and resuming engineering; each action states its network, project-file or model effect. Direct additions are immediately legible, with full graph/integrity details and immutable identities under stable disclosure. Show the original suggestion separately from an operator-selected exact version. Receipt, refusal and interrupted-recovery states use observed text, not estimated percentages. Preserve package/version/reviewer inputs, focus, disclosure and scroll across polling. Unsupported profiles and existing-package upgrades/removals explain the boundary rather than exposing an arbitrary install form.

## Runtime and evidence attention

Use the existing ruled attention section for a runtime failure or current-candidate evidence gap. State the actual diagnostic, recovery and model effect of Retry readiness check. Keep the saved provider/harness/model route under History. Browser review lists exact criterion coverage and explicit omissions before execution; a passed subset never implies complete verification. Suppress stale Continue QA controls when evidence cannot answer the blocker. Keep these operational states static and readable at narrow widths.

## Exhausted outcomes

Keep Closed without acceptance distinct from Completed. Explain the actual capacity ceiling, preserve the saved candidate, then offer a separate editable follow-up draft with its historical reference. Closure and draft-save each require explicit attribution/confirmation; neither starts work. Keep fields/focus stable across polls. Browser review identifies virtual-time bounds and simulated clipboard effects before execution.


## GitHub handoff

Extend the existing accepted-version panel with a ruled Share for review section after local save. Show an honest missing-remote setup state; never imply that acceptance or local commit published anything. Keep destination/title/body inputs stable through polling, bind confirmation to the visible reviewed facts and invalidate it after edits. Put commit history and exact identities under stable disclosures. Read-only review, explicit branch/PR publication and read-only interruption reconciliation need different action labels. Use an actual verified GitHub PR link for recorded outcomes, with historical rather than current-state wording. Keep the operational surface static; status updates do not need decorative motion.


## GitHub sync

The selected delivery's PR readiness sits before the historical lifecycle rows. Keep draft, checks, reviews and conflict observations separate, timestamped and readable; unknown/partial data has no positive readiness styling. Use stable native disclosures for individual check/review links, one explicit read-only check button and a GitHub next-action link. Focus moves to the stable readiness heading only when a check is explicitly started, then remains unchanged through polling/completion. Sync inputs and exact confirmations are preserved; readiness never becomes a merge control.

A project-level **Delivery & GitHub** desk lists recorded accepted deliveries without choosing the newest task automatically. Use a readable record list and a focused selected-delivery pane, stacking at narrow widths. Show current local HEAD separately from candidate/commit history and timestamp saved PR observations. Keep existing publication and sync review components, their exact confirmations and input/disclosure stability. Hide stale record controls while another selection loads. Historical PR receipts use quiet informational text; they are neither new authority nor a failed local update. Check, review, update and interruption inspection retain their distinct effects and safeguards.


## Scope revision

Keep **Request changes** beside the unapproved scope decision as a quiet disclosure. Show attribution, specific feedback, the one-reply planning effect and remaining allowance before submission. Keep submitted text visible as read-only with nearby confirmed progress. Preserve draft/focus/disclosure state through polling, use an explicit ready message when the new proposal returns, and keep historical proposals under stable **Scope revision history** disclosure. Current approval always targets the new identity; historical identities are clearly labeled. No extra modal or decorative animation is needed.

## Live handoff work

Project guidance shows the existing computed recommendation, its owner, reason and consequence before the unchanged task groups. Header buttons name navigation and expose the later action's effect in visible text. Terminal accepted work keeps budget details and lengthy QA prose accessible without urgent styling. Operation notices name their source; active shared-worker progress stays discoverable, while finished notices are contextual and dismissible across polls in the current session. Preserve focus and disclosure state; dismissal never changes saved results or workflow authority.

A submitted local/GitHub handoff immediately acknowledges the request and disables repeat decisions. A compact text-and-spinner status follows confirmed owned worker stages. It replaces interruption/recovery messaging during active work; a stopped or unconfirmed intent keeps its inspection state. Keep source/review inputs and disclosures stable, with draft inputs disabled during review instead of disappearing. The spinner communicates ongoing work, uses a brief linear loop and becomes static under reduced motion. Show no invented percentages or estimated time.

## PR feedback fixes

Keep imported evidence separate from action: an explicit read, native disclosure with source links and known truncation limits, then an attributed Plan a fix handoff. State that this prepares a saved conversation without an AI call. Continue through the existing editable draft and task controls. Preserve actor input, open evidence and focus across polling. The saved task shows its source PR/head and distinguishes local completion from remote resolution. Accepted fixes replace new-PR creation controls with a ruled existing-PR update section: exact destination, expected head, additional commit/file disclosure and separate actor/checkbox confirmation. Owned work has immediate text-and-spinner progress; interrupted outcomes require a read-only check. No invented stages, celebration or decorative entrance motion.

## Journey clarity

Keep current decisions, confirmed work and queued ideas visible even when empty. Completed/closed overview history belongs under a stable named disclosure with original ordering. Use explicit coordinator state for status styling; task wording never determines an error. When verification is the primary recovery, use its status across overview/sidebar/detail and leave allowance/closure options available without competing urgency.

Separate immediate navigation from a later decision's AI/file/publication effect. Saved-task next controls precede optional editor/history; dirty inputs remain open and retain focus. Linked tasks open real run activity/evidence, never placeholder claims that verification has not started. Show full scope and criteria before its exact approval form. Explicit navigation opens containing disclosures without granting authority.

Delivery work uses four stable tab panels: PR & feedback, Share changes, Local update, History. Keep original component DOM, actor fields, disclosures and exact confirmations mounted; polling never changes the chosen section. Current local HEAD is distinct from saved observations, with repeated observation explanations under disclosure. Narrow layouts use a native project selector. Frequent tab/keyboard/data changes are immediate; reuse the existing owned-work indicator rather than adding decorative motion.


## Review preview and phone testing

The pre-acceptance testing section sits beside the pending event observations. It borrows Jul-quiz’s supplied Forefront colors (cream #fcf3e7, plum #35152b and mulberry #7f2656), with a restrained Georgia heading, while the surrounding factory retains Review desk. Product source and its visual design remain unchanged. This is an Operate surface: a single ruled testing section, native controls and clear observed state, without decorative motion or nested metric cards.

Start/Open/Stop are separate actions. Expose host and participant links only after observed readiness. Local preview and separately reviewed participant-only network access have different controls. Use the actual interface, port and URL in the review, require a named confirmation, and explain the temporary-data restart before enablement. Keep network selection, name, checkbox, disclosure state and focus stable through polling. Stop remains available when source or runtime becomes stale. App readiness never claims physical phone reachability or acceptance.

| Before | After | Why |
| --- | --- | --- |
| Preview controls appear only after acceptance | Start the current eligible candidate in its QA task | Remove the circular evidence prerequisite. |
| Operator starts servers in a terminal | Observed app lifecycle and explicit Open links | Make standalone dashboard use possible. |
| Localhost mistaken for a phone address | Separate exact private-interface review and participant URL | Explain which device can reach each screen. |
| A disabled QA action with distant instructions | Task navigation opens app testing, phone setup or the missing observation | Bring the next available action into view. |

## Guided Test & verify

Mode: Operate. Preserve the surrounding review-desk dashboard and the requested Forefront cream/plum/mulberry treatment inside the Jul-quiz testing workspace. Four numbered stages are a real sequence: Check version, Try the app, Record your test, Send to QA. Keep each panel mounted with its own technical/preview components; do not move shared legacy forms between parents. Polling preserves selection, scroll and typed notes. Put the reason and consequence beside the disabled action. Notes autosave without claiming evidence; a combined finish action reports capture, teardown and saving as distinct observed operations. Physical confirmations are explicit and reset with changed context. Avoid motion on polling or keyboard-driven stage switches.

| Before | After | Why |
|---|---|---|
| Separate controls required chat instructions to find the next step | Four stable stages with one highlighted current action | Make ordering and missing prerequisites visible. |
| Stop first, then discover that proof could no longer be captured | Finish testing captures the actual link/QR before owned teardown | Preserve evidence and explain effects in one operation. |
| Observation entry appeared unavailable while testing | Durable notes remain editable with a visible saved/error state | Let people record what they see as they test. |
| All-or-nothing physical check entry | Save phone now; keep the office display visibly pending | Represent incomplete real-world testing honestly. |
| Generic call-budget numbers | Describe a QA request as one approved independent AI review | Explain the user-visible consequence without hiding cumulative limits. |


## Simple board and backlog

Mode: Operate. Refine the incumbent Review desk rather than introducing a separate visual world. Use quiet readable task containers, the existing system typography, warm neutral surfaces, evergreen controls and text-backed attention states. The lane headers provide stage context; do not repeat a miniature stage tracker inside every card. Empty states describe the lane's purpose in one sentence. A required project-check review is one project-level notice rather than a fake task card.

Keep All tasks, Needs you and Find a task together above the lanes. Add to backlog acknowledges its request immediately and states that saving starts no AI work. Preserve its typed title, notes and priority during polling and project navigation. Priority changes on unplanned cards use a revision-bound save; refusals remain near the board without discarding the user's draft. Leave a focused native priority selector mounted while polling catches up.

At desktop sizes, five lanes use the available project width. At narrower sizes they wrap and then stack rather than making the entire page scroll horizontally. Buttons and selectors keep visible focus, readable wrapping and text labels. Polling, keyboard navigation and stage/filter changes are immediate; reuse the existing request feedback and pointer press states. Reduced motion keeps the same information without positional decoration.

| Before | After | Why |
| --- | --- | --- |
| Attention groups mix lifecycle and next actor | Five lifecycle lanes with an independent Needs you filter | Shows where the work is and who must act without losing either fact |
| A potential idea needs a complete brief | Title-first backlog capture, followed by explicit brief completion | Saves ideas without fabricating requirements or spending AI calls |
| Recommendation, queue and technical detail compete | Scan-sized board with the existing task workspace opened deliberately | Gives frequent project visits a short reading path |
| Closed work shares success-oriented history | Separate Closed without acceptance disclosure | Preserves evidence without implying the task passed |
| Polling can interrupt a priority choice or typed idea | Stable capture controls and deferred update of a focused selector | Keeps frequent interaction predictable |

The [board guide](docs/simple-board.md) documents exact labels and behavior; [the focused brief](docs/simple-board-design-brief.md) records the approved hierarchy and rendered-review cases. Backend, browser and live-product evidence remain separate sources of confidence.


## Do this next: focused task workspace

Mode: Operate; refine the Review desk. Make the current decision visually singular. Place the actual current control and required fields with a short instruction and consequence, at a stable location. Hide competing technical/reference sections from the default reading path, with an explicit Full details escape hatch. Keep material scope, criteria, verifier/network effects and limits inspectable with the decision that requires them.

A stopped task asks for its current decision; a running task explains that the factory is working and another click is unnecessary. After a recorded transition, replace the current step in place. Do not animate routine polling, move the viewport, switch the operator away from Activity/evidence, or clear their input. Preserve the existing mounted controls, handlers and ownership. Never clone or move shared forms between parents to manufacture a second focused interface.

Project checks use Completed version, Review these checks and Use these project checks. Preparing and adopting remain different effects, and adoption returns to the originating task without starting planning. An incomplete/dirty brief leads with its actual fields and Save action; a saved ready brief leads with Plan. Successful remembered names are attribution only; changed reviews reset required consent.

| Before | After | Why |
| --- | --- | --- |
| A review navigation button sends the operator to find another button | Actual current fields and action share the default task surface | Removes the second discovery step |
| Multiple review and recovery panels compete for attention | One current instruction with Full details available | Makes the required path easy to identify |
| Saving a brief still leaves the operator looking for planning | The same area shows Plan only after a successful complete save | Keeps metadata saving distinct from AI work |
| Profile preparation reads like an unexplained replacement operation | Completed source version, review, adoption, then return to the original task | Explains what changes and what does not run |
| Polling/reparenting can disturb input or hide a shared verifier | Stable existing control nodes with presentation-only focus | Preserves field state and authority across transitions |
