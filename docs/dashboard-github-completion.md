# From an accepted version to an updated local project

Use **Delivery & GitHub** for the selected project, then select the accepted delivery you want to share. Setup, publication, draft readiness, merge and local update are separate decisions. These GitHub handoff actions request no AI work. Opening or polling a panel never authorizes a remote write. The existing installed, signed-in GitHub CLI account supplies access; the dashboard does not collect tokens or grant permissions.

## Set up the project's GitHub repository

First save the accepted version with the existing local change review and commit confirmation. A repository setup must identify an exact committed baseline; it cannot safely publish unreviewed working files.

If the project has no configured GitHub destination, open **Connect your project to GitHub**. Choose **Repository setup**, enter **Repository (owner/name)** and, for a new repository, choose **Who can see the repository?**. Then choose **Review repository setup**. Choose either a new repository under your authenticated personal account or a verified existing matching repository. A new repository defaults to **Private**. Select **Public** explicitly only when you intend to publish the reviewed reachable history publicly; visibility is part of the exact review, not merely a display preference.

Inspect the account, owner/name, visibility, current accepted commit, proposed baseline/history and remote connection. Publishing a commit also publishes its reachable history. The review must identify the baseline and files/history being shared; an accepted latest change does not establish that every older commit is appropriate for GitHub.

After actor attribution and explicit consent, choose **Confirm repository setup**. Public publication requires the confirmation checkbox with explicit **PUBLIC** text, including when a verified empty public repository will receive the baseline; this covers all reviewed reachable history. A new personal repository uses the reviewed current local branch as its baseline branch. A verified empty existing repository can receive only the exact accepted HEAD on its reviewed default branch. For an existing nonempty repository, the verified default-branch SHA must already be a known local ancestor; connection does not overwrite that branch. Follow the actual recorded stages. After **Repository connected**, baseline publication offers **Plan the next change**, which opens the project task conversation. If the accepted initial commit became the remote baseline, there is no feature PR yet; plan and accept a later change before the feature-branch/PR flow. A matching existing nonempty destination instead offers **Back to project**, where the accepted change can use the normal publication review.

An existing destination must grant the signed-in account push access and have a verified compatible identity/history, or be verified empty across all advertised refs, including tags and notes. An empty branches list alone is not proof of an empty repository. Existing local remotes are not overwritten. A conflicting origin, unrelated history, dirty source/staging or a changed review stops setup. The dashboard does not overwrite a nonempty remote default branch, change repository permissions or infer that a username/profile repository is this app. It uses the already signed-in CLI account and does not request new credentials or permission scopes.

Inspect the complete bounded history review, including author/committer emails and historical file paths. Setup supports at most 100 commits, 4,096 historical path/blob versions and 32 MiB of historical file bytes. Historical protected-secret paths, symlinks/submodules and unsupported histories are refused. This path check is a safety boundary, not a proof that arbitrary source contains no secrets; review the actual history before publishing.

## Publish an accepted change

Use the existing [GitHub handoff](github-handoff.md) to review the exact destination, base, unpublished commit range, new feature branch and draft PR text. Recheck that the intended accepted commit is selected. Confirm the separate publication only after reviewing these facts.

If the branch or PR outcome is uncertain, use the saved operation's read-only outcome check. A successful baseline setup does not authorize an arbitrary subsequent push, and a successful push does not authorize another PR or merge.

## Review draft readiness and merge

For the recorded PR, inspect **PR & feedback**. The readiness check reads timestamped draft, CI, review and conflict observations. Missing or partial evidence remains unknown; an empty check list is not a successful CI run, and an informational automated comment is not colleague approval.

In **Review the next GitHub action**, choose **Action to review**. For a draft, choose **Mark a draft ready for review**, then **Review mark-ready**. Read the exact review, enter your name, explicitly consent and choose **Mark ready for review**. Readiness is still separate from merge.

For the normal merge, choose **Create a normal merge commit** and enter **Merge author email**, then **Review normal merge**. The address is permanently recorded in the merge commit and visible to repository readers; no address is guessed. Read the actual authenticated account, repository/PR, head/base, current state and chosen identity, then enter your name, explicitly consent and choose **Merge reviewed PR**. A changed head or review must be reviewed again. If GitHub rejects the author identity, inspect and explicitly review a valid alternative; the factory must not silently substitute a private email.

Known blocked, pending or failed checks, unknown required facts and an unverified identity prevent the action. A positively observed absence of configured checks/review requirements can appear as **none**; that does not claim CI ran or a reviewer approved.

Only normal merge is supported. GitHub applies its current permissions and repository rules. The factory does not bypass protections, enable auto-merge, force push, squash/rebase, delete branches, grant permissions or deploy the app. The merge uses an atomic expected-head guard. A preflight base observation is not an atomic freeze of GitHub's base branch; the result records the actual verified merge and parent identities. Mark-ready has no equivalent atomic head guard, so its preflight/reconciled observation must not be reported as a race-free exact-head mutation. Successful receipts read **Ready for review observed** or **Normal merge recorded**. After a confirmed merge, the old action form is hidden and the local-update handoff replaces another merge action.

## Update the local project

The merge targets the exact accepted/published remote head; unrelated dirty local edits stay local and are not silently committed or accepted. They can still block the separate local update.

After a verified merge, use **Check GitHub → Review update → Update local project**. Review the incoming commits and file changes and confirm the exact clean fast-forward separately. Merge does not automatically pull or change local source.

A successful update records the previous and new commits and preserves the earlier acceptance as history. The updated source does not inherit an older task's QA result. New work starts from the explicitly updated version. Dirty, diverged or unsupported histories remain blocked rather than stashed, reset or rebased. See [local updates](github-sync.md).

## A stopped action is not permission to retry

Setup offers **Inspect setup outcome** when its result may be incomplete or uncertain. Inspection starts no mutation; any safe continuation remains a separate explicit confirmation. If you need to abandon an interrupted setup and choose a different reviewed path, use **Start a new setup review**. Enter your name and confirm its unchecked acknowledgement: this closes only the local attempt. Any repository or history already created remains on GitHub. It performs no network request, deletion, rollback or new setup automatically. The original review and every intent phase remain archived; the old review cannot be executed or reconciled back into authority. Attached remotes or changed Git configuration prevent this local closure and require inspection instead. A fresh exact review and separate consent are required for another action.

Draft-ready/merge offer the read-only **Check operation outcome** action. Setup, draft-ready and merge store exact intents and expose read-only outcome reconciliation when a request may have stopped. Reconciliation may record an already-completed matching outcome, but never repeats a create, push, ready or merge mutation. Conflicting or inconclusive results stay blocked. A missing repository response after an uncertain creation is not proof that creation failed and does not by itself authorize a retry. Reloading the browser or restarting the dashboard launches no saved mutation.

New-repository creation covers the authenticated personal account; existing connections require verified matching history and push access. Organization provisioning, contributor-fork creation, arbitrary history repair, permissions/rule changes, deployment and unattended release policy remain outside this path. See [the approved implementation scope](dashboard-github-completion-scope.md). The earlier [Factory Tally rehearsal](self-service-rehearsal.md) records real operator-assisted setup and merge. [Independent implementation QA](dashboard-github-completion-qa.md) reports the new controlled tests separately; these tests do not claim another actual project publication.
