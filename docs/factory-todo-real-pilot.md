# Factory Todo: real acceptance pilot

The functional journey completed on 8 December 2026: real project intake, three delivered runs, browser verification, draft PR, external feedback, a fix on the same PR, normal merge, reviewed local fast-forward and successful post-restart checks. Two low findings remain explicitly deferred, and the merge used the account's configured author identity rather than the planned machine attribution. Those exceptions are recorded below.

[Product repository](https://github.com/noshitsherlock/factory-todo-pilot) · [Merged PR #1](https://github.com/noshitsherlock/factory-todo-pilot/pull/1)

## Authority and bounds

The user approved the full pilot and delegated its technical gates. The operator inspected each generated scope against the frozen packet and attributed decisions to a user-delegated technical operator. This does not claim that the user personally inspected each candidate, that a colleague reviewed it, or that an unguided tester completed the dashboard.

The pilot used the existing Codex login, actual product-lead/engineer/independent-QA invocations, protected checks and a separate product repository. No canned lifecycle output or fake product-role reports were used. All three runs stayed within seven coordinator AI steps and two fixes per run; **17 of 21** approved coordinator steps were consumed. The blocked engineer attempt remained charged. No capacity was increased.

| Run | Delivered result | Criteria passed | Coordinator steps | Fix rounds |
| --- | --- | ---: | ---: | ---: |
| First feature | Add/list/toggle/delete, persistence, validation, failure feedback, literal text, keyboard/layout, startup/health, license/checks | 13 | 6 | 1 |
| Normal saved task | Incomplete count after confirmed changes and reload/restart | 8 | 5 | 0 |
| Imported feedback task | Trim/casefold duplicate rejection, preserved draft/state, reuse after completion and concurrent-add correctness | 7 | 6 | 1 |

## Actual GitHub and local results

- The accepted MVP was reviewed and committed through the factory as `2370df6`. Creating the public repository and publishing this first `main` baseline were explicit authorized operator bootstrap actions. The factory does not provision new GitHub repositories automatically.
- The accepted count task became `9b82327`. The dashboard published `factory/remaining-count` and created one draft PR. Its immediate post-push read initially could not confirm the expected SHA. A later exact read and explicit reconciliation confirmed the branch; a separate dashboard action created the draft. There was no second push or duplicate PR. The cause of the initial read uncertainty is not established.
- The deliberately introduced duplicate-submission check actually failed on that published head: the second whitespace/case variant returned HTTP 201 and left two matching active rows. The operator posted one failure commit status and [one labelled automated pilot comment](https://github.com/noshitsherlock/factory-todo-pilot/pull/1#issuecomment-7522721974). This was a new requirement and an external operator acceptance check, not an MVP defect, independent colleague review or hosted-CI failure.
- The dashboard imported the actual status through **Read PR feedback → Plan a fix**, retained the PR/head origin, and planned a separately reviewed task. Its accepted fix became `293cff2`. **Review PR update → Publish fix to this PR** updated the existing branch with the expected-head guard.
- The same external check passed against the exact published fix commit: duplicate attempts returned HTTP 400 with one matching active record, and reuse after completion returned HTTP 201. Only then was one success status posted. Both hosted app workflows passed on that head: [push](https://github.com/noshitsherlock/factory-todo-pilot/actions/runs/48106068313) and [PR](https://github.com/noshitsherlock/factory-todo-pilot/actions/runs/48106078362).
- After marking the draft ready, the operator performed a normal merge with the exact fix-head guard. No admin bypass, auto-merge, squash, rebase or branch deletion was used. Merge commit: `208e73efbfce0a07565d05bd17d14aa0dcbb5735`. [Merged-main checks](https://github.com/noshitsherlock/factory-todo-pilot/actions/runs/48106435277) passed.
- The dashboard's **Check GitHub → Review update → Update local project** reviewed one incoming merge commit and an unchanged source manifest, then cleanly fast-forwarded local `main` from `293cff2` to `208e73e`. No reset, stash or rebase occurred. A fresh explicit check after restart reported `up_to_date`.

## Browser and restart evidence

Verification used reviewed host recipes, real headless Chromium at 320px and 1440px, isolated source copies and disposable SQLite databases. Observations cover CRUD/reload, fresh-store loading, selected checkbox state, counts, real process restart, blank validation, request failures, actual read-only SQLite write failures, exact draft preservation, literal markup-like text, keyboard activation, visible focus, deletion focus placement and long-title overflow.

The duplicate recipe also started the frozen published pre-change app to create data, stopped it, and started the candidate against that same store. The candidate rejected the existing title's duplicate and allowed reuse after completion. Unicode casefolding (`Straße`/`STRASSE`) and Unicode surrounding whitespace were observed in the browser. The independent reviewer verified the exact candidate, host logs, receipt and all 20 browser artifacts.

After local update and dashboard restart, all 13 verification groups passed again. The local tree matched the accepted fix tree; source and all three historical run-state hashes stayed unchanged across restart. The browser showed three completed deliveries, zero pending/active/saved work, and **Choose the next improvement → Add task**, with no uncaught page errors. Project registration and the Codex provider were preserved.

## Concrete core contributions

1. **Mixed source failure and missing evidence:** added an exact-QA/exact-candidate **Request source corrections** path through CLI and dashboard. It verifies historical scope approval, preserves unresolved observations and uses existing capacity. Independent contracts passed 9/9 and dashboard contracts 25/25; [hosted core checking](https://github.com/noshitsherlock/product-realization-system/actions/runs/48096634951) passed on `94ef014`. The actual first run exercised this path and later passed independent QA.
2. **All criteria pass, low findings remain:** added separate operator review of exact low findings on an unchanged, fully observed candidate. It preserves those findings and reasons, grants no source permission, changes no scope/check/criterion/capacity, and requires another independent QA invocation plus separate acceptance. The actual pilot retained two findings; QA reverified all seven criteria and the exact deferral before accepting. Independent contracts passed 8/8; existing coordinator/source-correction regressions passed 50/50 and 9/9. [Hosted core checking](https://github.com/noshitsherlock/product-realization-system/actions/runs/48105209071) passed on `beec6b4`.

See [source correction boundaries](qa-source-corrections.md), [finding decision boundaries](qa-finding-dispositions.md) and [independent disposition QA](qa-dispositions-qa.md). Fixture tests establish core contracts; the separate real observations establish this pilot's product behavior.

## Residual issues and open automation gaps

- **Deferred accessibility issue:** successful retained-draft resubmission leaves `aria-invalid` set until another input event. The excluded client file was not edited. Follow-up acceptance: after rejection, complete the original and submit the retained draft; success clears the invalid state as well as the draft. This issue is not fixed.
- **Deferred scaling risk:** duplicate detection scans saved titles under the SQLite write lock. Two overlapping adds were verified for correctness; large-list latency and sustained contention were not measured, and the bounded-work security concern remains. A separate measured design/implementation scope is needed. This risk was not converted into a performance pass.
- **Browser setup remains operator-assisted:** current scripted actions cannot express every approved focus, geometry and controlled-failure observation. Completion condition for a future slice: produce a criterion-to-observation matrix with each viewport, fresh load, reload, restart, checkbox state and failure mechanism; execute supported observations and explicitly refuse unsupported cases before spending repeated QA calls. This gap is recorded, not implemented here.
- **Repository provisioning remains bootstrap:** future completion needs separately reviewed repository identity/visibility, inspected initial baseline and remote connection, with exact mutation receipts. This pilot does not implement that feature.
- **Attribution exception:** baseline/count/fix source commits use the generic machine identity. The normal GitHub merge used the account's configured author identity instead of the planned generic attribution. Published history was preserved. A future publication review must include merge attribution and verify the actual emitted metadata; this pilot does not claim that gap is solved.
- **Publication readback uncertainty:** the observed branch-confirmation failure recovered through existing explicit reconciliation. Any future retry improvement should retry only bounded reads, preserve uncertainty and prove one push/one PR despite temporary ambiguous responses. No root cause or automatic retry fix is claimed here.

Headless Chromium is machine observation, not physical-device coverage, other-browser coverage or unguided usability evidence. Explicit operator setup, technical risk decisions, ready/merge and local-update review remain visible control points. No deployment was performed. Private authorization, original failures, recipes, screenshots, check results and receipts remain in protected operator/run metadata; only reviewed source and Git history were published.
