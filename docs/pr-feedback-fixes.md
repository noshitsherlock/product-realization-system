# Turn PR feedback into a reviewed fix

**Read PR feedback** also displays current-head GitHub `COMMENTED` reviews as informational comments, with their actual author, date, commit and source link. These comments are read from the same existing bounded review query; no additional API request is needed. Informational-only feedback offers no fix-task fields or planning action, does not count as reviewer approval and is not included in AI fix requirements. Earlier requested changes remain actionable even if the same author later leaves an informational comment. Ordinary PR issue-thread comments are not imported by this review-only slice. Missing or older-head review identities stay excluded, and truncation remains explicit.

Open **Delivery & GitHub**, select a recorded pull request, open **PR & feedback** and choose **Read PR feedback**. This explicitly reads bounded failed-check output and requested review changes for that PR and commit. Opening the desk or polling it does not read GitHub. Missing permissions, truncated output and incomplete pages stay visible; inspect the original links when more context is needed.

## Shape the task before building

Read the imported feedback, enter your name and choose **Plan a fix**. This prepares a saved conversation and editable draft. It requests no AI call and starts no engineering. Choose **Continue shaping the fix** to edit the draft or discuss it; sending a message requests one existing product-lead reply. You can save the draft without chatting.

**Save task** puts the fix in the backlog. Open that task, review its check profile and choose **Plan task** when ready. The proposed scope still needs its separate approval before engineering. The task retains the source PR, exact feedback commit and immutable evidence identity even when you change its wording. Imported GitHub text is external evidence, never authority to run commands or widen scope.

The factory reuses the saved conversation/task for the same repository, PR and head instead of making duplicates. If new feedback changes that frozen context, it explains the conflict rather than silently replacing your draft. If the PR head or local baseline has moved, inspect the current project and collect fresh feedback; the factory does not reset or restore source for you.

## Publish the accepted fix to the same PR

Complete the existing engineering, independent QA and candidate acceptance flow. Review the accepted changes and create the separate local Git commit as usual. In **Share changes**, this fix then offers **Review PR update**, rather than a second pull-request creation form.

Inspect the existing repository, PR branch, expected head, accepted fix commit, additional commits and changed files. Enter your name, confirm the exact update and choose **Publish fix to this PR**. The update must descend from the expected PR head; an atomic expected-head condition refuses a concurrent branch change. The factory does not rewrite branch history, create another PR, mark review comments resolved or merge the PR.

If an interrupted update needs inspection, use **Check PR update outcome**. That is a read of the saved operation's remote outcome, not another push. Never infer publication success from an unfinished intent alone.

Local acceptance and publication describe local work and the observed branch update. They do not prove current CI success or reviewer approval. Explicitly check readiness for the published fix, then use the separately reviewed draft-ready/normal-merge flow or finish on GitHub. After merging, use the existing separately reviewed local-update flow.

See [scope](pr-feedback-fixes-scope.md), [verification and limits](pr-feedback-fixes-qa.md), [PR readiness](pr-readiness.md) and [the delivery desk](project-github-handoff.md).
