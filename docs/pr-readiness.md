# Read PR readiness before continuing

Open **Delivery & GitHub**, select a recorded PR, open **PR & feedback** and choose **Check PR readiness**. The factory reads that PR's draft status, checks, reviews and conflict/merge status. It requests no AI work, changes no PR and does not update local source. This is separate from **Check GitHub**, which checks the local project's synchronization target.

The readiness panel keeps the last-checked time visible. It shows a draft or ready-for-review label only from observed draft data, separate check/review/conflict states, the observed PR head and whether the response is complete or partial. Expand **Checks** or **Reviews** for the individual observations and available links. Opening and polling the desk does not contact GitHub automatically.

## The next action

Failed checks, requested changes, conflicts, pending checks, required review and draft state have different next guidance. A changed PR head asks you to review the updated head; earlier acceptance and CI evidence cannot verify new commits. Merged or closed PRs retain their observed terminal state rather than being presented as merge-ready.

**No observed blockers; confirm on GitHub** is not merge permission. It means the bounded response had no observed blocker. Repository rules, current status and the final merge decision remain on GitHub. There is no factory merge, mark-ready or review-submission action in this slice.

Unknown mergeability, missing permissions, absent/old check evidence, unavailable review requirements, API errors and further pages remain unknown or partial. A failed refresh records that uncertainty instead of silently reusing an earlier positive result. The request reads at most 100 checks and 100 reviews; incomplete collections never become an all-clear result. Check manually on GitHub when the response cannot answer the question.

## History and source identity

The saved observation is bound to the exact recorded repository, PR, accepted commit and observed head/base. Its context becomes stale when local source or remotes change. Readiness does not rewrite acceptance, publication receipts or sync checks.

The project ledger can use a newer validated, head-matching readiness observation for the PR state and observed-merge stage. It never uses that observation as permission to publish, update local source or inherit the original QA result. A local update still needs its separate exact sync review and confirmation.

GitHub access uses the existing signed-in GitHub CLI. A read-permission problem in this optional panel does not replace or corrupt the existing sync workflow. If the recorded PR or cached metadata cannot be verified, inspect the explanation and its source before checking again.

See [scope](pr-readiness-scope.md), [verification and limits](pr-readiness-qa.md), [the delivery desk](project-github-handoff.md) and [safe local updates](github-sync.md).
