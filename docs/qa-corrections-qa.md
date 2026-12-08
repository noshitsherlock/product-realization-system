# Independent QA: mixed source failures and missing evidence

## Scope and evidence

Reviewed the explicit `QACorrections` route, CLI registration, protected dashboard action, and frontend action presentation. Executed independent tests against disposable Git repositories and fixture role reports, with real frozen local subprocess checks and a real loopback HTTP server. No model provider, product repository, external network, or human approval was used by these tests.

Command: `python3 tools/test_qa_corrections_independent.py`.

Result: 9 tests pass. The fixture labels identify synthetic reviewers; these are executable contracts, not actual product acceptance evidence.

## Verified behavior

- An offline detail/view read makes no role call and leaves saved state, source and report unchanged.
- A current mixed QA report can request corrections only when it requests changes, has an observed failed approved criterion, and identifies an existing safe source file. Missing, duplicate or unrecognized criteria and missing failure observations refuse the action.
- The exact canonical QA report, latest completed candidate-bound QA attempt, current source, historical approved proposal and scope artifacts remain bound. Stale hashes, wrong candidates, edited source, altered approval/proposal/scope JSON, edited scope Markdown and altered latest-attempt source all refuse before spending a role call.
- Invalid actors, unsafe or nonexistent source paths, exhausted fix rounds and insufficient remaining calls refuse without changing run state or source. Approved capacity is never increased.
- A valid correction uses the engineer, actual frozen checks and independent QA path. The source changes, the new checks bind the resulting candidate, and QA remains blocked when browser observations are absent. Original approval, definition and evidence checkpoint remain unchanged; acceptance is not created and no prerequisite is falsely recorded as resolved.
- CLI parsing requires the QA hash, candidate and actor. The real HTTP endpoint rejects missing session credentials, missing Origin, unsupported fields, empty values and oversized input. A stale hash dispatch fails without model calls or run-state changes; exact dispatch completes the correction path and retains the missing-evidence block.

## Findings and limits

The first fixture expectation incorrectly assumed ordinary prerequisite resume spent no call. Observed behavior before a host receipt is that resume repeats QA against unchanged source, consuming one call while leaving source failures unresolved. The test now records this behavior accurately. It is not a suitable source-correction action. This reinforces the need for the separate correction route rather than claiming verification prerequisites were resolved.

Historical scope validation was strengthened during review to verify the original pre-engineering scope artifacts without rebinding the changed candidate. The final contracts include rendered scope Markdown tampering.

Frontend integration was reviewed statically: it offers a dedicated correction action and states that missing evidence remains required. These focused tests do not establish browser usability or actual Factory Todo acceptance. Real product QA, browser observations, later publication and local update remain separate evidence.
