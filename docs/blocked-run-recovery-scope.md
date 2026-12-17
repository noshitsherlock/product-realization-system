# Blocked-run recovery and honest completion

Status: implemented and locally verified for the user's 2026-12-17 instruction to proceed with the recommended factory recovery slice. The real-AI pilot reached independent QA acceptance, delegated dashboard acceptance and a separately reviewed local commit. See [validation and limits](blocked-run-recovery-validation.md). Product lead: coordinating team. Implementation and independent QA remain separate responsibilities.

## Problem and evidence

The original Jul-quiz run remains historical `blocked` QA work: its last candidate had an unresolved low-severity storage finding and exhausted reviewed repair capacity. The deployed application and its later source publication were delivered separately. Neither that deployment nor a framework commit completes the old coordinator run. Preserve this history and the current live application.

Several useful mechanisms already exist: QA evidence recovery, corrections, selected-low repair, exact candidate-bound LOW finding dispositions, explicit capacity review, software completion separate from event readiness, and nonaccepting closure. Guidance is assembled in several places (`project_overview.run_guidance`, dashboard enrichment and frontend next-action helpers), while the exact LOW disposition flow has no dashboard route. The slice should connect and explain these mechanisms, not replace their authority checks.

## Included behavior

1. Produce one read-only recovery summary from the final run view, with the actual stopped reason, the evidence/work already retained, one recommended navigation action, and available alternatives. Use the existing guidance panel rather than introducing a competing primary instruction.
2. Add dashboard review/record controls for the existing `QADispositions` exact-candidate LOW finding flow. The displayed review includes candidate/scope/report/evidence binding and an operator rationale. Recording a limitation does not fix a finding, accept a product or increase capacity: independent QA and acceptance remain separate.
3. Route users to an existing reviewed repair, evidence collection, capacity review, exact limitation review, candidate acceptance or nonaccepting closure as applicable. A stopped run with no safe continuation must say so and provide the available closure/follow-up path.
4. Summarize evidence validity honestly: current, historical/stale, missing, or unverified. Preserve existing receipts and observation notes; do not renew them by presentation logic. Where source changed, explain why relevant checks need repeating. No new blanket automatic retest policy.
5. Keep accepted, local commit, remote publication and deployment statuses distinct. A current HEAD, a source ZIP or a running preview is not proof of any other state.

## Backend/frontend contract

Expose an additive `run.recovery` model on run detail, built after existing authoritative submodels are available:

- `visible`, `state`, `headline`, `why`;
- `saved`: rows with `label`, `status`, `detail`;
- `next`: `{id, label, target, reason, effect, enabled}` or null;
- `alternatives`: navigation actions with the same shape;
- `delivery`: separate accepted/commit/push/deployed summaries, with `unknown`/`not_recorded` where evidence is absent.

Actions navigate to existing review forms; they do not execute operations. Existing target names remain authoritative. Add `qa-disposition` only for the new dashboard exposure. Active jobs, source/evidence mismatch, pending required reviews and capacity limits take priority over optimistic continuation. The renderer must consume this single recommendation instead of independently guessing a second next step. Backend routes for preparing/recording a disposition must delegate to existing guarded methods and preserve exact hashes/actor/rationale checks.

## Acceptance conditions

- AC-01: For blocked QA states, the dashboard explains what stopped, names saved evidence/work and shows exactly one recommended navigation action, with its expected effect. It never says work is running without an observed job.
- AC-02: Repairable failures, missing/stale evidence, exhausted capacity and source drift each route to their own valid reviewed action or explicit closure. Unsupported actions are absent or disabled with a reason; no dead-end generic prerequisite input is recommended when a concrete path exists.
- AC-03: An eligible unchanged candidate with only reviewable LOW findings can prepare and record its exact disposition through the dashboard. Wrong hash/candidate/source/scope/report/actor/rationale or ineligible severity/failed criteria is rejected without changing evidence, source, capacity or acceptance.
- AC-04: After disposition, the next instruction accurately requests fresh independent QA or its reviewed capacity requirement. No finding deferral is presented as QA passed or product accepted.
- AC-05: Existing notes/receipts survive navigation and recovery. Current versus historical evidence is distinguishable, and stale evidence cannot enable QA/acceptance. The summary describes the authoritative existing validity checks rather than inventing new proof.
- AC-06: The blocked user can choose the existing explicit close-without-acceptance/follow-up flow when allowed; closure preserves history and does not masquerade as acceptance or resume an obsolete source candidate.
- AC-07: Acceptance, commit, push and deployment are separately described using actual receipts/observations. Missing publication/deployment evidence remains unknown/not recorded.
- AC-08: Desktop and narrow layouts, keyboard navigation, loading/busy state, stale action errors and refresh remain coherent. A primary navigation control cannot cause duplicate execution.
- AC-09: An independent browser walkthrough exercises a small source feature in a separate disposable Git target, including an observable QA failure and reviewed recovery to acceptance/local commit through dashboard controls. No terminal edits, downloaded JSON or protected-state mutation substitute for a recovery step. Fixture-driven state coverage and any scripted role executor are labeled explicitly; a real-AI pilot requires an available normal authenticated runtime and its recorded role evidence. Do not claim fixture success proves autonomous real-AI delivery.
- AC-10: Existing Jul-quiz, NoShitSherlock and other product runs, participant data, keys, deployment and acceptance history remain untouched. Existing coordinator safety checks and the relevant regression suites pass.

## Proof and bounds

Engineer owns backend projection/API/guard tests. Coordinator owns frontend integration and documentation. Independent QA owns acceptance/security review and browser evidence. Run focused existing suites for QA recovery/dispositions/closure/next-action/completion/dashboard HTTP, then required repository validation/coverage checks. Broaden only for a changed failure or unresolved safety concern.

Use a new private operator evidence folder and an isolated target; never run sample-producing `delivery run` over an actual product. Prefer an actual small Python/HTML application feature such as a completion count, with an explicit initial defect exercised by an observable check. If only deterministic role fixtures are used, report that limitation and retain the real-AI pilot as incomplete. A real model run must use the existing reviewed runtime configuration and normal setup/scope/allowance/acceptance gates; do not fabricate human approval or borrow a historical pilot-specific delegation. Record assistant-driven test approvals as delegated test actions only when the current authorization supports them.

Existing safe metadata: both Codex and Claude CLI binaries are installed. Protected dashboard metadata references `examples/execution/codex-login.json` with provider `codex-login`. Installation/configuration is not proof of login/readiness; verify through the existing readiness flow without exposing tokens.

Out of scope: altering old product state to make it look complete, deploying products, creating/pushing repositories, raising absolute call ceilings, removing security checks, hiding findings, new general permission rules, automatic project migration, or a full dashboard redesign. No paid services, new credentials or external messaging.

## Completion standard

The demonstrated recovery path is finished only when a person can understand and complete it using dashboard controls without terminal commands, downloaded JSON or a conversation to find the next click. Report exactly which portions were verified with actual model execution, deterministic fixtures and browser observations. Remaining gaps stay visible; documentation alone is not an implemented recovery path.


### Compatibility blocker discovered by the actual pilot

The installed Codex CLI rejects legacy `permissions.*` command-line configuration overrides during the model-free readiness probe. Diagnose and repair only the supported configuration surface while preserving the existing filesystem, protected-Git, network and managed-policy boundaries. No unrestricted fallback is authorized. Prove the same negative boundary checks before retrying readiness; installed/authenticated CLI presence alone is insufficient. Pilot source targets must live outside protected framework Git metadata; private evidence may remain under `.git/operator-preflight`. A failed model-free readiness probe is not a model call or QA verdict.

## Blockers observed during the actual pilot

The first actual-model setup reached runtime readiness with zero model calls, then stopped before product-lead execution. Two distinct issues were identified: the disposable target had been placed under the factory's protected `.git` ancestor, and the installed Codex CLI rejected the adapter's named permission configuration syntax during its separate model-free readiness probe. Preserve the first blocked run as evidence. A replacement target uses canonical `/private/tmp/factory-recovery-pilot-001/workspace`, while private control/evidence stays under protected metadata. The parent coordinator separately reviewed the replacement exact setup before any model start. Strict adapter compatibility may be repaired and verified within this slice, but guard semantics, denied paths and network restrictions must not be weakened. A model-free readiness failure is not an actual QA role failure or successful product delivery.

A subsequent actual product-lead attempt reached the model and produced a terminal completed turn, but the adapter rejected its earlier transient reconnect notice as ambiguous failure. Its failed history is retained; any narrow classifier repair must keep fatal, malformed, missing-terminal and otherwise ambiguous streams rejected. The actual GUI also exposed a planning-failure navigation loop with no reviewed retry control. A candidate/failed-attempt-bound planning retry through the dashboard is included as a concrete recovery gap discovered by the required pilot; it must consume a fresh ordinary role slot, recheck source/readiness and preserve the rejected attempt rather than adopting its old report.

The actual pilot subsequently reached completed independent QA, which correctly left AC-01–AC-06 blocked because its guest browser could not render; compile/unit/health criteria passed. The trusted browser recipe was already available, but the dashboard routed to a generic prerequisite pane and displayed Jul-quiz phone/projector language. The recovery route now exposes the existing browser-plan controls and gates specialized event sections. A second projection defect treated `can_prepare=true` as “no plan exists” even when `can_review=true`; reviewing the prepared plan must take priority.

The first proposed browser plan was explicitly rejected: the old eight-step per-case cap forced the stateful reset criterion across independent fresh pages. The bounded fix allows twelve steps in a case while retaining twelve cases, the existing total budget of 96 actions, the action set, network restrictions and timeouts. Old approved receipts remain valid. A fresh ordinary planning step produced the full same-page reset chain; the old proposal remains byte-identical in history. The trusted runtime then passed its six cases at both widths without using a model call, including captured focus/layout facts and screenshots. These additional observations support a fresh independent QA assessment; they do not erase partial-plan notes or automatically mark acceptance criteria passed.

A larger follow-up remains explicit verification-plan revision feedback: an operator should be able to name a missing dependent sequence through the dashboard, retain the previous proposal and receive a revised unapproved plan without editing JSON. This slice uses the existing normal “Prepare another plan” control and fixes the concrete bounded-runtime limitation; it does not claim to implement that richer authoring interface.

After real independent QA passed and acceptance was recorded, the project-level Git panel incorrectly classified the unchanged candidate as historical: its local snapshot returned early for a repository without a first commit, omitting the source fingerprint used to match acceptance. The final pilot step includes a narrow correction so an exact accepted unborn project can reach local-save review. Changed source and Git-index guards remain enforced; no baseline commit or protected-state patch substitutes for the GUI review.

Reopening that review also initialized message/author inputs from generic defaults, incorrectly treating the saved review as edited and disabling confirmation. Restoring the saved review metadata on fresh load is included in refresh coherence; genuine unsaved drafts and the exact-review dirty guard remain intact.
