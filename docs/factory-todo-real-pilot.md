# Factory Todo: real acceptance pilot

Status: in progress. This page does not claim completion of the GitHub feedback, merge or local-update journey.

The operator used the actual factory with the existing Codex login, real product-lead, engineer and independent QA invocations, protected checks and a separate product repository. No canned lifecycle output or fake model reports were used. The user delegated the pilot's exact technical review gates, bounded to three runs, seven AI steps and two fixes per run, at most 21 AI steps total. Decisions are attributed to the user-delegated operator, rather than personal human inspection.

## Observed so far

- The first app implements local add/list/toggle/delete, restart persistence, blank validation, draft/state preservation on failures, literal text, keyboard access and desktop/narrow layouts. Independent QA passed all 13 criteria after one source correction round and candidate-bound Chromium/restart verification. Six AI steps were used.
- The accepted baseline was reviewed and committed through the factory. Public repository creation and the first `main` push were explicit authorized operator bootstrap actions; the factory does not provision new GitHub repositories automatically.
- The baseline's hosted self-contained compile, unit and loopback startup checks passed.
- A normal saved task delivered the incomplete count. Independent QA passed all eight criteria after an evidence-only follow-up added explicit fresh-store narrow loading and saved checkbox observations after reload. It used five AI steps and no source fix rounds. Verification used isolated source copies and disposable databases, actual Chromium at 320px and 1440px, populated-process restarts and actual read-only SQLite failures.

- The dashboard published a draft PR. Its immediate post-push read could not confirm the expected SHA, so publication stopped; the later exact remote read and explicit reconciliation confirmed the branch, then the separate dashboard action created the draft. No second push or duplicate PR was used. The cause of the initial read uncertainty is not established.
- An actual external acceptance check on the published count commit accepted a second whitespace/case variant and left two active rows. The operator posted one explicitly labelled automated pilot comment and one failure commit status for the deliberately introduced follow-up requirement. The dashboard imported that real status and seeded a linked fix task; no colleague review or hosted-CI failure was invented.

## Concrete core contribution

Mixed QA could report both a known source failure and missing observations, but prerequisite resume did not directly route the known defect to engineering. Added the separately bound **Request source corrections** action through CLI and dashboard. It verifies historical scope approval, exact current QA and candidate, preserves missing evidence and uses the existing fix/call allowance. Independent contracts passed 9/9; existing dashboard contracts passed 25/25; hosted core checking passed on commit `94ef014`. The actual first-app run exercised the dashboard action and subsequently passed independent QA after observations were supplied.

See [behavior](qa-source-corrections.md) and [independent QA](qa-corrections-qa.md).

## Open automation gaps and limitations

- **Browser evidence setup remains operator-assisted.** The current browser action language cannot express all approved focus, geometry and controlled-failure observations. This pilot uses a reviewed, candidate-bound host recipe rather than substituting source inspection for rendered evidence. Completion condition for a future slice: generate and validate a criterion-to-observation matrix that records each required viewport, fresh-store load, page reload, process restart, checkbox state and failure mechanism; refuse unsupported cases explicitly and pass independent QA only after actual matching observations. This gap is recorded, not implemented here.
- **Initial GitHub provisioning remains operator bootstrap.** Completion condition: separately review repository identity, visibility, inspected baseline and remote connection, then produce exact mutation receipts without publishing unreviewed work. This pilot does not implement that feature.
- Headless Chromium is machine observation. It is not physical-device coverage, other-browser coverage, independent colleague review or evidence that an unguided tester understands the dashboard. No deployment is authorized or performed.

Private authorization, exact decisions, original failures, recipes, screenshots, check results and receipts remain in protected operator/run metadata. Only source and reviewed Git history are published.
