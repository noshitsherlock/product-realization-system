# Remembered GUI filters: reviewed repair and automated verification

Date: 2026-12-21. Status: **approved by the user in conversation**, including delegated routine gated decisions. This scope authorizes the bounded implementation; the coordinator still prepares exact candidate-bound repair/capacity and verifier reviews. The coordinating assistant must review their concrete bytes before acting as **Codex delegated operator**, without attributing those test/operator decisions to the user personally. No model call, registration or verification starts merely from this document or its status change.


Implementation and actual local delivery are complete. Final independent QA accepted all ten original criteria; the delegated operator recorded local acceptance. See [validation and practical limits](gui-filter-automated-verification-validation.md). The starting checkpoint below is retained as history.

## Starting checkpoint (historical)

The NoShitSherlock task **Remember my last-used GUI filters** (`task-463175cb77bdf9e1ac5f6a86-r1`) has completed independent QA attempt four of five. Its source candidate remains `ccab7fbb95ea5c7577ade7b3e092b2272c1c51d93323ef317fcb4a652f3712bd`. All three frozen host checks passed: 47 tests passed and one fixture was ignored. This is not a feature acceptance: QA passed four of ten criteria and blocked six.

Two distinct problems remain:

1. **Source repair:** `src/gui/preferences.rs` reads the whole preference file synchronously without a bound. QA found a medium startup-availability issue for oversized or special files, and a low local-filesystem protection finding covering directory/file permissions, ownership and unsafe links.
2. **Observed verification:** the passing persistence test assigns session fields and saves directly. It does not drive wide/compact GUI controls, prove automatic saving and first-inventory filtering after relaunch, or establish the baseline-to-candidate reduction in manual filter changes. Unreadable startup and continued GUI use after an automatic save failure are also unobserved.

The original approved scope explicitly defines the remembered “view” as **Development / Listening / All processes**. **Projects / Processes** is a separate display mode; Projects remains the startup mode. Preserve that approved interpretation and all ten exact acceptance criteria.

## Proposed result

The operator can review and explicitly start a repeatable, candidate-bound **Run verification** action from the dashboard. The trusted recipe drives the same GUI code used by the app with isolated preferences and a controlled, nonempty inventory, records actual observations and artifacts, and returns a report mapped to the original criteria. It performs no AI work. Independent QA still assesses the resulting evidence; a passing recipe is not acceptance.

The medium and low storage findings are repaired through the existing coordinator before verifying the new source candidate. Do not waive them, silently defer them, change the criteria, or treat a verifier as a source repair.

## Clear phases and approval gates

### A. Review the repair and finite allowance

Prepare an exact coordinator correction covering only the preference I/O findings and the missing meaningful GUI regression/evidence support. Keep the existing feature, CLI, filtering and stopping behavior. Prefer extending `src/gui.rs` and `src/gui/preferences.rs` with isolated test support and updating the focused README; any additional file or product effect must appear in the exact generated review.

There are four consumed role calls and one consumed repair round. The minimum recommended cumulative allowance is **six role calls and two repair rounds**: one additional engineer repair, then one final independent QA assessment. This is a recommendation for a later exact capacity review, not an increase made by this proposal. It adds one repair round and two potential role slots; it refunds nothing.

This estimate assumes the fixed verifier is prepared without an additional planning model call. If its safe implementation requires another role call or materially different scope, stop and prepare a separate review. Six calls are not a guarantee of acceptance or permission for an automatic extension.

### B. Repair source through the coordinator

The engineer fixes bounded, nonblocking handling of unsupported preference files and appropriate local filesystem protections. Missing, invalid, unreadable, oversized and special-file inputs must leave safe defaults and a usable GUI. Save failure must preserve interaction, leave unrelated files untouched and not persist transient state. Tests use owned temporary storage; the operator's real preferences are not a test fixture.

Run the unchanged frozen formatting, locked offline Clippy and test commands on the resulting exact candidate. Keep the current sandbox/network restrictions and append evidence. Preserve the old candidate, QA findings and failed/blocked history.

### C. Review a specific native verification recipe

Prepare a bounded recipe for this exact task, candidate, approved criteria and immutable baseline. Show its command/toolkit identity, temporary storage, controlled inventory, artifacts, process ownership, timeout and cleanup effects. Preparation and viewing start no verifier, model or native window.

The approved planning prerequisite permits a native GUI session **or an equivalent desktop harness**. That is not blanket proof that a headless field-assignment test is equivalent. Independent QA must first assess whether the proposed control-driven harness can observe each claimed criterion. If rendering, focus, real persistence or relaunch behavior cannot be established by that harness, retain the gap and prepare a reviewed actual-desktop route instead. Request desktop/screenshot permissions only if that chosen recipe actually needs them, with its effects visible first.

Register only the reviewed, frozen recipe under the existing host-verification authority. A general browser assertion plan does not verify this native Rust GUI. No new arbitrary-command or arbitrary-receipt interface is included.

### D. Run verification, then separately send to QA

**Run verification** starts only the exact registered recipe. Show immediate request acknowledgement, then observed runtime stages. Disable repeat/conflicting actions and retain read-only navigation. Save the actual report and artifacts even when a check fails; incomplete runs cannot produce a passing receipt or replay automatically.

A passing current-candidate receipt leads to **Send this version to independent QA** as a separate explicit action, using one remaining ordinary role slot. A failure explains the failed observation and offers its existing reviewed repair/evidence route. Source or toolkit drift invalidates current reuse without erasing history. Acceptance, commit and publication remain later separate actions.

## Required observations

The final recipe and QA must address the exact criterion text, not this shorthand:

| Original criteria | Evidence needed |
| --- | --- |
| AC-02 | Drive nondefault scope, runtime and purpose through actual GUI controls, close and reconstruct the app with the same isolated preferences, then observe restored controls and correct included/excluded inventory entries on the first available inventory without another filter change. |
| AC-03 | Exercise both wide and compact control layouts. Make multiple control changes, return each remembered choice individually to its default, relaunch after those transitions and verify the latest values and filtering. |
| AC-04 | A scope-only deviation makes Reset filters available. Activate the actual control and prove defaults, preserved search/port and automatically persisted defaults after relaunch. |
| AC-05 | Reach a meaningful empty-results state, activate Reset search and filters and prove the query clears, remembered defaults restore and persist. Separately activate Clear port and prove it affects only the port constraint. |
| AC-08 | Start with unreadable/invalid/unsupported/oversized/special-file storage and establish safe usable startup. Induce automatic save failure through a GUI control change, then continue interacting and verify in-memory filters and error behavior. |
| AC-10 | Run the immutable baseline and candidate against the same nonempty inventory and initial nondefault preference scenario. Observe three real baseline filter changes versus zero candidate changes after relaunch, with matching selected controls and inventory results. Static baseline source alone is not the claimed observed comparison. |
| AC-01, AC-06, AC-07, AC-09 | Preserve their existing results and revalidate any candidate-sensitive checks: default startup, no restored transient/stop state, exact minimal preference record, and unchanged CLI/stopping safeguards. A changed candidate does not automatically inherit earlier passing evidence. |

The controlled inventory must contain valid entries that distinguish scope, runtime and purpose separately. Include at least one match and exclusions attributable to each choice; an empty or unchanged result set cannot prove restoration. Derive observations through the production inventory/filtering path rather than hardcoding expected result labels.

## Observable acceptance conditions for this slice

- **AV-01 — Findings repaired.** Independent QA verifies bounded reads, safe handling of special/unreadable files, appropriate local ownership/permission/link protections and usable automatic-save failure behavior on the repaired candidate. No reviewed deferral is assumed.
- **AV-02 — Actual controls and automatic save.** The harness supplies pointer/keyboard input to the production GUI controls and observes their resulting displayed state and output. It does not directly assign the filter fields, invoke the save/reset helper as a substitute for clicking, or manually correct restored values. Both supported layouts are exercised.
- **AV-03 — Meaningful relaunch proof.** Each required relaunch reconstructs the app against the same isolated storage and controlled inventory. Evidence identifies matched/excluded entries and the first rendered controls/results. The immutable baseline and candidate comparison observes the claimed three-to-zero manual changes.
- **AV-04 — Exact no-AI verification authority.** Review, registration and execution use the existing candidate/scope/recipe bindings. Wrong candidate, scope, command, toolkit, actor, review or receipt is rejected. Navigation/preparation causes no execution; a confirmed run spends no role call or repair round and does not change actual product preferences or inventories.
- **AV-05 — Honest dashboard flow.** Source findings lead first to **Review source repair**, not generic Resume or a prerequisite-explanation field. After frozen checks pass, the task leads to **Review verification → Run verification → Review results → Send to QA**. Requesting, running, failed, incomplete and completed states are distinct; repeated clicks cannot duplicate a process or call.
- **AV-06 — Preserved scope and capacity.** All ten original criteria, prior histories and consumed counters remain intact. Only separately approved cumulative limits can change. One engineer and one final QA call is the proposed minimum; no automatic extra call, refund, acceptance or release is permitted.
- **AV-07 — Independent final assessment.** Independent QA decides whether the actual captured proof covers every criterion and whether the repaired findings remain. Missing capability stays blocked. Local test, recipe and browser-control evidence are attributed accurately; there is no fabricated physical desktop observation or blanket “native verified” claim.

## Limits

This is a task-specific, reviewed automation slice, not a generalized native testing platform or a promise to verify every desktop app with one button. Preserve CLI and stopping logic. No live process termination, real preference overwrite, uncontrolled OS inventory, source adoption, criteria amendment, automatic capacity increase, commit, push or deployment is included. The coordinating assistant must review the concrete generated product/capacity decisions and exact verifier effects before those respective operations start, then record delegated routine decisions as Codex delegated operator under the user's explicit delegation.

If the source-repair and verifier implementation cannot remain small and reviewable together, complete phase B as a separate frozen correction, retain QA's evidence blockers, and bring phase C back as its own exact scope. Do not widen a running engineer call or consume another model slot to hide the split.
