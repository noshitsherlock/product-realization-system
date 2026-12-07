# PR feedback fix verification

This verifies the [approved scope](pr-feedback-fixes-scope.md). The tests use disposable local repositories, controlled GitHub responses and deterministic execution reports. They do not establish that a real product bug was fixed or a real PR was updated.

## Independent contracts

`python tools/test_pr_feedback_independent.py` passed **12 tests** on the final implementation. The evidence includes:

- Exact repository, PR, source-run and observed-head binding; actual failed-check text, review body and inline path/line evidence; old or mismatched output is excluded.
- Offline cached views and explicit collection, with unchanged source, HEAD, index, config, historical acceptance/local-save/publication receipts and existing model-call records.
- Bounded partial and truncated feedback, real `subprocess.TimeoutExpired`, permission failure replacing a prior positive collection, wrong repository and changed/closed/merged PR refusal.
- Seed/save retries returning the same conversation/task without overwriting edited fields; imported text reaches a policy-labelled untrusted context, without acquiring command or approval authority.
- Actual TaskStore profile adoption and planning, separate scope approval, controlled engineering/QA, acceptance and local commit. A changed remote head refuses planning before any role executes.
- A separately reviewed accepted descendant updates the existing PR through a real disposable Git ref compare-and-swap. Concurrent advancement is not overwritten; uncertain outcomes require read-only inspection; a lost successful response reconciles without a second push or replacement PR.
- The ledger directs accepted fix work to an existing-PR update and detects an interrupted fix intent. The normalized new receipt binds subsequent readiness to the accepted fix head while old-head checks cannot establish passing current evidence. Original receipts remain unchanged.
- Protected HTTP requests reject missing session credentials, foreign origins and extra fields. Import/seed jobs use the owned worker and can operate alongside a managed preview; seed creates no model call, saved task or delivery run by itself.

The final independent log is `.git/operator-preflight/pr-feedback-fixes-independent-final.log`. Local logs under `.git/` are not distributed in a clone.

## Browser evidence and repaired integration defect

An owned disposable dashboard was exercised at 1440px and 320px. The checks verified:

- No remote/model request on initial opening, selection or polling; immediate owned loading and stable keyboard heading focus; a delayed import never populated another selected project.
- Available failed-check/review text, partial-data notes and exact source links. Imported `<script>` text rendered inert. Open evidence, typed attribution and focus survived polling without horizontal overflow.
- A controlled HTTP 403 preserved the draft fields and permitted a later explicit retry. Creating the seeded conversation used no model call. The editable title survived reload and one explicit controlled chat reply; saving/reopening retained that title and provenance, produced one task, and started no planning.
- The accepted-fix screen hid new-PR creation controls and showed the existing-PR destination, old/new heads and outgoing changes. Separate attribution, consent and keyboard focus survived polling. One controlled ref update produced a saved receipt; reopening did not replay it. Subsequent readiness bound to the accepted new head without inheriting old-head passing evidence.

The first actual seeded-chat send exposed a real dashboard mutex deadlock: the send held the non-reentrant job lock while nested accepted-run context called a handoff reader that requested the same lock. The coordinator repaired the private mutex to use a reentrant lock, preserving cross-thread exclusion. `python tools/test_pr_feedback_dashboard.py` passed its separate bounded regression, and the resumed real browser send completed with exactly one controlled reply. The existing 44 task/dashboard/discussion regressions passed again after this repair.

Screenshots, stage records and fixture teardown evidence are under `.git/operator-preflight/pr-feedback-fixes-qa-001/`. Browser stages resumed from saved checkpoints after the repair and corrections to QA selectors; previously passing import/error checks were not represented as a new end-to-end rerun. Actual fixture teardown confirmed source, state and historical receipts unchanged in both projects, one saved task, one explicit controlled chat reply and one controlled ref update. All owned browser/server fixtures were closed. Lost-write recovery and concurrent-ref refusal were exercised in the independent contracts, rather than a second browser publication.

The final design detector returned no findings on the changed UI targets. The coordinator inspected the same desktop/narrow capture batch; no additional visual change was required.

## Implementation and regression checks

The engineering suites passed 11 feedback contracts and 14 publication contracts, with a focused two-test historical-receipt recheck and 16 legacy GitHub handoff tests. Publication transport tests exercised an isolated temporary bare Git repository, expected-head lease rejection and a local-graft ancestry attack without contacting GitHub.

Existing regression groups passed: task/dashboard/discussion (44), combined ledger/readiness (41), GitHub handoff/sync (48), and coordinator (50). A focused 14-test ledger rerun passed after the existing-PR guidance/intent change. These counts overlap; they are not a count of unique tests. New suites are registered in CI. Python/JavaScript syntax, identity policy and whitespace checks remain part of the final handoff.

## Live smoke and practical limits

The coordinator separately ran the bounded feedback adapter against the already merged NoShitSherlock PR. The read-only query succeeded but returned no review/check output, so this is schema/connectivity evidence only. Meaningful failure/review text and update/recovery scenarios were verified with controlled responses, not live GitHub mutations.

The browser plugin could not bootstrap because its module import required `node:process`, which this session's JavaScript runtime disallowed. Its troubleshooting guidance was read. UI verification therefore uses an owned, nonpersistent standalone Chromium context against the disposable dashboard fixture, not the user's browser or active dashboard.

No real provider call, product edit, GitHub push, PR creation/review/merge, deployment, permission change or branch repair was performed by QA. Repository policy and final merge decisions remain on GitHub. Colleague testing of a complete real project remains separate evidence.
