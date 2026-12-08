# Review low findings without changing the approved task

Default delivery still blocks on QA findings. An operator can separately review a narrow deferral only when every exact approved criterion has observed passing evidence, every frozen host check passed on the unchanged candidate, required host observations remain valid, and QA has no blockers. Every finding must be explicitly classified `low` by independent QA. Failed or missing criteria, medium/high findings, changed source and exhausted QA capacity remain ineligible.

Factory Todo exposed the difference: its duplicate-title task passed all seven criteria, but QA recorded stale accessibility state in an excluded client file and the growing scan cost of the explicitly approved SQLite design. The subsequent engineer correctly stopped without edits. Neither a source permission nor a claim of bounded performance can be manufactured from a prerequisite explanation.

The operator may choose to defer those exact low findings for this one candidate. This is a technical risk decision, not a finding being fixed. Use a separate reason for each finding hash:

```sh
.venv/bin/python bin/delivery work review-qa-findings \
  --target /absolute/path/to/project --id RUN_ID --reasons-file /private/reasons.json
.venv/bin/python bin/delivery work defer-qa-findings \
  --target /absolute/path/to/project --id RUN_ID \
  --review-hash EXACT_REVIEW_HASH --candidate EXACT_CANDIDATE --actor 'Your name'
```

The first action prepares an exact review. The second records the decision and returns the unchanged candidate to **Ready**, with QA next. Neither runs a model. Explicit resume uses one remaining approved AI step for independent QA. The reviewer must preserve the exact deferred findings in its report and disclose their limitations; new or more severe findings remain blocking. Candidate acceptance is still separate. The handoff lists each original finding, operator, reason and review identity.

The review binds original scope approval, canonical QA report, candidate, checks and host receipt. It cannot change source, add file permissions, alter acceptance criteria, broaden scope, replace verification or reset consumed steps/fixes. Approval is not available for a changed or inflight attempt. This slice exposes the setup through the operator CLI; it does not add an ordinary dashboard risk-waiver button.

See [independent verification](qa-dispositions-qa.md) and [the real pilot](factory-todo-real-pilot.md).

The real Todo pilot exercised this gate after all seven feature criteria and the candidate-bound host recipe passed. A separate independent QA invocation reverified the evidence, retained both exact low findings and accepted the candidate with their limitations disclosed. The unchanged product was then separately accepted, committed and published. See [the complete evidence and residual issues](factory-todo-real-pilot.md).
