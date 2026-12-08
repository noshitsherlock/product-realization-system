# Review and update local source from GitHub

In the project delivery desk, select the delivery and open **Local update** to find the explicit GitHub check, incoming-change review and update controls. Opening this section does not fetch or change files.

After a pull request merges, choose **Delivery & GitHub** in the project toolbar, then explicitly select its recorded delivery. The desk keeps older PRs accessible instead of choosing the newest completed task. Its selected **GitHub updates** panel reuses the same exact check/review/update flow. You can also find that panel within the original accepted task, including historical acceptance. See [the project desk](project-github-handoff.md).

## Check the actual repository and PR

Choose **Check GitHub**. This explicit action uses the local GitHub CLI account to read the configured upstream repository, its current default-branch commit and any PR recorded for this task. Git data is fetched into separate protected storage. Your local files, staging and checked-out branch stay unchanged. Normal dashboard polling reads saved/local facts and does not fetch.

The panel distinguishes a PR's saved publication receipt from its newly observed draft, open, closed or merged state. A merged PR does not automatically update the app or mean that all local/remote history matches.

- **Up to date:** the checked local and upstream commits match.
- **Updates available:** the local commit is an ancestor of newer upstream work and a clean fast-forward can be reviewed.
- **Local commits ahead:** publish or finish the local work's PR first; there is no remote update to apply.
- **Diverged:** histories differ. This includes some squash/rebase merge outcomes. Reconcile manually; the factory does not reset or rewrite a branch to make a pull succeed.
- **Local changes:** preserve or finish unstaged/staged/untracked work before updating. The factory does not stash it.
- **Inspection needed:** a prior transition is incomplete. Do not retry it blindly.

The latest check is timestamped. Saved checks can become stale; the update action rechecks actual local and GitHub identities rather than trusting a screenshot or old status.

## Review, then explicitly update

Choose **Review update** to prepare a fresh exact review. It shows the configured repository/default branch, local branch and old/new commits, incoming commit range and per-file changes. Textual previews label truncation and binary files. Inspect complete files separately if the preview is insufficient.

Enter your decision name, confirm the exact update and choose **Update local project**. Only this action may move the local branch and apply source files. The factory rechecks the clean source/index/ref, active work, account/repository/remotes, default branch and exact upstream SHA. A moved remote, local edit or new project operation invalidates the review.

The implementation imports verified objects, writes reviewed regular source bytes without executing target Git filters/hooks, installs the owned index and moves the branch using the reviewed old-commit guard. It performs no automatic merge, reset, rebase, stash, PR merge, branch deletion or deployment. Unsupported source layouts and collisions require manual handling. Do not treat a failed or partial update as successful merely because one file changed.

## History and verification

A successful update records old/new Git identities in an immutable sync receipt and retains a latest-receipt pointer. Repeated confirmation of the same completed review does not apply the update twice.

Original task scope, QA and acceptance remain untouched. If local source/HEAD has changed, an older task reads **Historical accepted version**. Its original evidence is still accessible, but it cannot authorize preview, commit or publication of different source. Incoming remote changes do not inherit that task's QA result. New work starts from the explicitly updated local project through the normal planning/check/acceptance flow.

## Interrupted updates

An intent is saved before changing user source, index or refs. If a transition is interrupted, **Inspect interrupted update** checks its saved identities. It may record completion only when the exact reviewed final files, index and ref already match. Otherwise the partial state remains blocked for manual inspection. It never replays file writes, moves a ref, resets staging or deletes a foreign lock in order to manufacture success.

Preserved owned locks and transaction records can be needed to understand what happened. Do not delete locks or run a hard reset merely to dismiss the status.

## CLI

All sync actions are model-free. Replace the path and run ID with an accepted task for your project.

```sh
.venv/bin/python bin/delivery work github-sync-status --target /path/to/app --id feature-1
.venv/bin/python bin/delivery work github-sync-check --target /path/to/app --id feature-1
.venv/bin/python bin/delivery work github-sync-review --target /path/to/app --id feature-1
.venv/bin/python bin/delivery work github-sync-update --target /path/to/app --id feature-1 \
  --review-hash '<exact-review-hash>' --actor 'Your name'
.venv/bin/python bin/delivery work github-sync-reconcile --target /path/to/app --id feature-1 \
  --actor 'Your name'
```

Status reads local/saved facts. Check/review query GitHub and fetch isolated objects. Update needs its exact review and explicit attribution. Reconciliation inspects saved state; it does not retry the update. Actual product updates remain the user's action even when implementation tests pass.


## Bounds and verification

The adapter supports at most 512 regular source files, 8 MiB per file, 32 MiB total source, 4,096 reachable commits and 100 incoming commits in a review. Symlinks and file/directory type transitions require manual handling. See [independent QA](github-sync-qa.md) for disposable local-Git/browser results and the separately observed live read-only check. Those observations do not claim an actual user-project update.
