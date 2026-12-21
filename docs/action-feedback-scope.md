# Immediate feedback for dashboard actions

Date: 2026-12-21. Status: user-approved, UI-only implementation scope.

## Observed problem

During the real NoShitSherlock recovery test, **Download reviewed dependencies** and **Retry approved checks** did not immediately make their pending state clear. Other action buttons remained clickable before the server acknowledged the request. This creates uncertainty and invites repeated or conflicting actions.

The actual product run has already reached independent QA. Preserve that live work: do not restart its server, rerun checks, interrupt QA, change its source/state, or spend a role call for this UI slice.

## Included behavior

Track pending dashboard mutations centrally when a request is sent, before waiting for its response. Immediately acknowledge the clicked action, mark the relevant section busy and show a concise global status. Disable repeat and conflicting mutations while retaining read-only navigation and activity access.

Use **Sending request…** or equally precise copy before acknowledgement. Show **Working** or a named running stage only when an observed backend job supports that claim. Continue the existing working state without a gap when the response hands off to a live job. Do not invent progress percentages, stage completion or duration estimates.

Preserve the existing backend authority, current worker checks, exact review/consent guards and provider behavior. This is feedback and input coordination, not a new job runner, allowance, retry policy or permission system.

## Acceptance conditions

- **AC-01 — Immediate acknowledgement.** On a mutation click, visible feedback appears before the response arrives: the clicked control acknowledges the request, its section exposes busy state, and a global status identifies the requested action. A delayed response must not leave the page looking idle. The pre-acknowledgement state is described as requesting, not proof that backend work has started.
- **AC-02 — One request, no conflicting action.** Under an intentionally delayed response, rapid repeated clicks and conflicting mutation controls produce at most one submitted mutation. Read-only navigation, disclosure and activity access remain usable. Existing form validation and exact consent are still required; an invalid form does not enter a false busy state.
- **AC-03 — Continuous state ownership.** Pending request state remains active through stale polling, navigation and response handling until it resolves into an observed active job, a completed non-job response, or an explained error. A stale response/poll cannot clear a newer pending request or a live job's busy state. Acknowledgement does not flash idle controls before the known job becomes visible.
- **AC-04 — Honest failure and recovery.** An error is shown promptly, saved form content remains available, and controls recover according to any actual active job or uncertain outcome. Transport failure is not presented as proof that the server performed no action. No automatic replay, extra POST, model call, download or check is triggered by rendering, polling, navigation or error recovery.
- **AC-05 — Accessible, stable feedback.** Use meaningful busy/disabled semantics and a polite live status announcement. Button/section updates avoid disruptive size changes and preserve relevant focus and drafts. Busy feedback remains understandable without motion; reduced-motion users receive the same textual state without a required spinning animation.
- **AC-06 — Shared implementation, unchanged authority.** The central mutation path covers Download, Retry and other dashboard mutation requests without weakening backend, review, source, consent, job or capacity guards. No product workflow, provider settings, budget or backend execution behavior changes. Read requests do not create mutation state or start work.
- **AC-07 — Independent delayed-response proof.** Isolated browser/fixture checks exercise delayed acknowledgement, duplicate/conflicting clicks, pending-to-job handoff, stale polling, navigation, validation and failure. Record actual request counts and observed feedback. Do not use the running product QA as a test fixture or claim implementation tests prove its acceptance.

## Out of scope

No product changes, live-run interruption, server restart during active QA, new AI calls, downloads, check retries, budget changes, new backend actions, fabricated execution stages or automatic recovery. The direct-help chat bubble and profile-language simplification remain separate follow-ups after the real product test.

## Handoff

Report which pending/action states were exercised, request counts under delay and error, accessibility/reduced-motion observations, and any controls not covered by the shared path. Distinguish a UI request being sent from observed backend execution throughout the report.
