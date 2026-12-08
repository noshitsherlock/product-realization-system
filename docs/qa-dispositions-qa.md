# Independent QA: exact low-finding dispositions

## Evidence and result

Command: `python3 tools/test_qa_dispositions_independent.py`.

Eight independent contract tests use disposable Git repositories, fixture role reports, real frozen subprocess checks, and synthetic host-verification subprocesses. No model provider, product source, external network or actual operator acceptance is used. Synthetic actors are test labels.

## Verified boundaries

- The ordinary no-disposition contract remains strict: residual findings prevent candidate handoff.
- A stopped engineer following current QA may return to independent QA only when the attempt completed without source changes and the engineer reports a blocked handoff without changed files.
- Every exact criterion must have observed passing evidence; frozen checks must pass on the same candidate. Failed, blocked or absent criteria, empty evidence, remaining blockers and higher-severity findings cannot be deferred.
- Separate bounded reasons must cover every exact finding. Review and approval make no model call or source edit, preserve original scope/definition/checks/capacity/fix count, and create no candidate acceptance.
- The positive flow actually runs review, explicit technical approval, resume and another independent QA fixture. Only the resulting QA acceptance reaches `awaiting_acceptance`; the exact residual findings remain in the QA report, prompt context and handoff.
- Changed, omitted, additional and more-severe findings remain blocking even if the later QA fixture says `accept`.
- Wrong hashes/candidates, invalid actors, exhausted call capacity, changed source, edited scope/QA report/blocked-engineer report/review, altered original approval, failed checks or changed frozen check commands, changed receipt and source-changing attempt records refuse without spending another role call. Scope, report and review symlinks are rejected.
- A real synthetic host helper produces an exact receipt and artifact. That proof remains intact through disposition and later QA. Changing its original artifact prevents disposition approval. A separate mocked failure also verifies that required host context is consulted rather than waived.
- CLI parsing requires a reasons file for review and exact review hash, candidate and operator for approval.

## Honesty and limitations

The keyboard-focus and large-data performance findings in the fixture remain explicit limitations. The QA instruction forbids hiding deferred issues or claiming an accessibility, security or performance concern was fixed. The handoff retains both descriptions and technical reasons. This mechanism records a conscious residual limitation; it provides no conformance evidence and does not change the acceptance criteria.

The tests do not establish actual Factory Todo browser behavior, actual human acceptance or publication authorization. No dashboard action was added in this slice. The coordinator added `python tools/test_qa_dispositions_independent.py` to CI alongside the existing coordinator contracts.
