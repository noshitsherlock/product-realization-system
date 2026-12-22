# Save locally and propose a change on GitHub

Acceptance, local commit, publication, merge and deployment are separate actions. The factory can save accepted work locally and then publish a reviewed feature branch with a draft pull request. Neither step starts another AI session.

## Save the accepted version

Open the accepted task's **Try and save accepted version** panel. Stop a managed preview if one is active. Enter a commit message and author name/email, then choose **Review changes**. Inspect the complete accepted delta, including earlier local work that is part of this candidate. Confirm the review and choose **Create local commit**. The resulting receipt records the real local commit ID. It does not publish anything.

See [the local handoff guide](accepted-handoff.md) for staging restrictions, preview behavior and interrupted local commits.

## Review the GitHub destination

Under **Share for review**, enter the upstream `owner/repository`, the repository you can push to, a new feature branch, and the PR title/description. Leave the target branch blank to use GitHub's verified default branch, or explicitly choose another existing branch. Select **Review GitHub handoff**.

This explicit read-only action uses the local signed-in GitHub CLI account to check repository identity, visibility, permissions, fork relationships, the exact base commit and the unpublished commit range. Ordinary dashboard polling does not contact GitHub. Authentication is managed with GitHub CLI; the factory does not ask for a token in the dashboard or change Git credential settings.

Review every commit listed, not just the last task. Publishing a Git commit sends its reachable history. The upstream and push destination must be existing configured GitHub remotes with shared history; the app name or GitHub username is never used to invent a repository. A different repository, base, title, description or branch needs a new review. Changes in source, HEAD, accepted commit, remote identity or reviewed base also invalidate publication.

Publication binds the validated staged file paths, modes and object identities, rather than incidental index stat-cache bytes that ordinary Git inspection can refresh. Actual staged changes, conflicts, special index flags and unsafe metadata still block publication. Local commit creation keeps its separate raw-index/exclusive-lock guard. Older publication reviews using the previous identity need a fresh review; recorded receipts and history are not rewritten.

Reopening the task or reloading the dashboard restores the saved publication review fields, including the originally requested target-branch choice. Edits you make during the current page session take priority and remain through polling or back navigation. Changed draft fields still require a fresh exact review; restoring a review never submits or publishes it automatically.

### No GitHub remote yet

The panel explains the missing setup and does not offer publication. First choose a separate repository for the actual app. A GitHub profile repository with the same name as your username is not automatically an app repository.

Creating a repository, publishing its initial baseline, adding a Git remote and creating forks are separate setup actions requiring their own review. The handoff does not do them automatically. An empty or unrelated GitHub repository cannot receive a meaningful feature PR until a reviewed baseline with shared history exists. Do not select the factory's own repository as the destination for a product's files.

### Daniel and other read-only contributors

A public upstream remains read-only. Work in an existing writable fork and configure both the upstream and fork as local Git remotes. In the review, select the upstream as **Repository receiving the pull request** and your fork as **Repository you can push to**. The feature branch goes to the fork; the draft PR targets the upstream. This does not grant collaborators direct push rights.

## Explicitly publish

Enter your decision name, confirm the exact reviewed destination/history and choose **Publish branch and open draft PR**. The factory rechecks the approved publication facts, transfers the exact accepted commit to a new feature branch, creates a draft PR, and verifies the returned PR identity before recording its link.

The Git transfer uses a creation-only empty expected-ref lease. It atomically refuses a branch that already exists, including one created during a race; it can never overwrite an existing branch. It does not change the local branch, stage files, push the target/default branch, run repository hooks, force-update an existing ref, merge, or deploy. Credential transport is isolated from repository-supplied Git configuration.

Opening the recorded PR link shows GitHub's current state. The saved receipt is historical evidence of what the factory observed, not a claim that the PR remains draft or unmerged forever.

## While a step is running

Each click immediately shows a working acknowledgement and disables repeat actions. Publication then follows the observed upload, create, verify and receipt stages. An unfinished record is not labelled interrupted while this dashboard still owns its matching active worker. When the operation actually finishes, its verified result or genuine recovery state replaces progress. See [live handoff progress](handoff-progress.md).

## Partial or interrupted publication

A stopped or ambiguous push/PR request is not automatically replayed. Choose **Check publication outcome** to perform read-only reconciliation of the saved exact branch, commit and PR identity.

- If the exact branch and matching PR exist, the factory records the verified receipt.
- If the branch exists with the accepted commit but no PR was created, the panel explains that the branch is published and offers a separate **Create draft pull request** confirmation. That action does not push again.
- If neither exists and reconciliation establishes that outcome, another explicit publication confirmation is required.
- A conflicting branch, changed destination/base, unexpected PR or inconclusive result stays blocked for inspection. Refresh never authorizes another mutation.

## CLI

These actions are model-free. Store PR text outside the product source so it does not change the accepted version.

```sh
.venv/bin/python bin/delivery work github-status --target /path/to/app --id feature-1
.venv/bin/python bin/delivery work review-github --target /path/to/app --id feature-1 \
  --upstream owner/app --push-repository contributor/app --branch factory/feature-1 \
  --title 'Describe the accepted change' --body-file /path/to/pr-description.txt
.venv/bin/python bin/delivery work publish-github --target /path/to/app --id feature-1 \
  --review-hash '<exact-review-hash>' --candidate '<accepted-candidate>' --actor 'Your name'
.venv/bin/python bin/delivery work reconcile-github --target /path/to/app --id feature-1 \
  --review-hash '<exact-review-hash>' --actor 'Your name'
```

`review-github` contacts GitHub but publishes nothing. `publish-github` is the explicit authorization for the reviewed external effects. `reconcile-github` only inspects the saved outcome. The existing read-only forge/CI verification port remains unchanged.


## Supported bounds

The first adapter supports ordinary `github.com` HTTPS/SSH remotes, the current GitHub CLI account, an existing local upstream-base ancestor, at most 100 unpublished commits, 4,096 reachable commits and a 128 MiB transfer pack. Unsupported/custom transports, unrelated or ahead-of-local bases and larger histories need manual Git handling. It does not create repositories/forks, initialize remote baselines, change permissions, or infer a product destination. Tests use disposable local repositories and scripted GitHub responses; a successful actual remote publication remains a separately authorized observation.


## After the PR merges

Use the separate [GitHub sync flow](github-sync.md) to check actual merged/default-branch state and review incoming changes. Only an explicit clean fast-forward update changes local source; PR publication or merge never pulls automatically. Old acceptance stays historical.

## Project-wide history

Use **Delivery & GitHub** to choose among recorded accepted versions and PRs. A successful local update changes HEAD, so the earlier accepted version becomes historical. Its validated publication receipt and PR link remain readable; this is not a failed sync and does not permit a new publication of unrelated current source. A missing or invalid receipt is never manufactured. See [the project desk](project-github-handoff.md).
