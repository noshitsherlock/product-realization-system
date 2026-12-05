# Next-action clarity verification

Verified locally against the [authorized slice](next-action-clarity-scope.md). Product lead documented the acceptance conditions, the engineer/coordinator implemented the presentation, and independent QA exercised controlled state and actual Chromium. No recommendation policy or workflow authority changed.

## Executable checks

- 25 existing dashboard tests passed.
- 17 existing project-overview/recommendation tests passed, including attention before active work, explicit task priority/order and completed history.
- 5 existing owned-progress tests passed.
- 5 independent JavaScript helper contracts passed using Node VM. They check navigation versus execution labels/effects, finished-notice ownership, active shared-worker context and distinct job identities. They are registered in CI; environments without Node report an explicit skip rather than a passing JavaScript check.
- JavaScript syntax, Python compilation, repository identity, CI registration and whitespace checks passed.

## Actual independent browser observations

Owned Chromium exercised the real dashboard code at 1440px and 320px using disposable repositories and controlled executors:

- Recommendation title, owner, reason and consequence matched the returned presentation. Recommendation/header navigation opened the selected work with zero POSTs and no additional role dispatch. Planning guidance explains its separate one-reply effect.
- Scope/prerequisite reviews retain typed attribution and focus through polling. Accepted work at its call ceiling has no red header warning; an actually exhausted blocked run keeps the warning and capacity controls. Historical budget data stays under Details.
- The long accepted QA disclosure includes the end-of-report sentinel, not just the compact board projection. Keyboard expansion, focus and scroll survived multiple actual polling intervals. The complete recorded text remains available.
- Completed notices identify their owning work. Dismissal survives polling, another project and navigation back. A distinct new job can show its own notice. A finished task notice does not appear on an unrelated New project surface.
- A real queued stale-scope approval failed safely and showed an error only in its owning context; navigating away and back preserved the diagnosable failure. It was not styled as successful completion.
- An actual paused fixture engineer explained the shared worker across projects, named its source, offered navigation to the correct task and kept its running notice nondismissible. Navigation made no mutation request.
- No browser page errors or horizontal overflow occurred in the checked desktop/narrow states. Saved approvals and evidence remained authoritative.

One product defect was found and corrected: the completed QA disclosure initially used the compact, truncated presentation summary. It now prefers the complete recorded QA report, with an accurately labeled fallback when no QA summary is available. The final focused confirmation passed. Fixture timing, workspace and pause-gate setup mistakes were corrected only in the disposable harness and are not claimed as product defects.

The design detector reported only the cream-palette warning. The user explicitly selected the warm Review desk, so no palette change was made. Existing static operational transitions and reduced-motion behavior were preserved.

## Evidence and limits

Private browser scripts/results/screenshots are under `.git/operator-preflight/next-action-clarity-qa-001/`; focused command logs and detector output are under `.git/operator-preflight/`. The owned dashboard and Chromium stopped, and disposable repositories were cleaned up. Controlled role responses establish presentation and routing behavior, not a new paid delivery or a native product verification. No real model, existing product mutation, GitHub publication or deployment was needed for QA.

Completed intake/conversation notice ownership was exercised by the pure-helper contracts. The actual browser batch covered task/project notices and unrelated New project navigation, not complete intake/conversation workflows or browser-restart dismissal persistence.

## Hosted regression finding and bounded repair

The first hosted run for `5e69feb` failed the existing guided-verification HTTP test after its capture request. A deterministic local reproduction confirmed that a fast helper could finish while the controller still held the verification journal lock. The completion write then used the same nonblocking acquisition as interactive commands and reported a false operation failure before saving its receipt.

The fix lets only the owned completion wait at most two seconds, while interactive commands still refuse immediately. Completion rechecks the attempt identity/running status and source after acquiring the lock. A recovered or replacement attempt is not overwritten, and changed source cannot receive a passing receipt. No model or helper is replayed.

Two tracked regressions prove actual lock contention completes with one receipt and unchanged coordinator/source/call state, and that external refusal/deadline expiry remain bounded without mutation. The first regression failed against the original implementation and passed after the repair. Independent QA also reran the original HTTP flow under confirmed contention through receipt creation and QA continuation. All 15 host-verification tests and 25 dashboard tests passed locally after the change. Before/after logs remain under the private QA `lock-race/` folder; the failed hosted run is retained rather than represented as passing.
