# Project delivery and GitHub

After selecting a delivery, use **PR & feedback**, **Share changes**, **Local update** or **History**. Each section keeps the existing exact controls and saved evidence; switching sections contacts no service and preserves entered fields and confirmations. The current local HEAD stays visible separately from historical observations.

Choose a project, then **Delivery & GitHub**. The desk lists accepted versions recorded by this factory, including older deliveries. Choose the delivery you want to inspect; the newest completed task is not selected automatically. This view does not discover unrelated, manually created repository PRs.

The current local branch, HEAD and cleanliness appear separately from each accepted candidate. Each delivery shows recorded acceptance, local save, PR, observed merge and applied local update. A missing receipt is labeled **not recorded**, not assumed to be missing from the repository. An earlier accepted version is history, not permission to publish current files.

## Recorded history and current observations

A PR receipt proves that publication was recorded at that time. It does not prove that the PR is currently open or still a draft. The desk shows a PR state only when a saved check matches that exact recorded PR, repository and base branch, with its last-checked time. An unchecked recorded PR says **Recorded; not checked**. Changed local context marks the saved observation as stale; it does not invent a fresh remote result.

An applied-update receipt records an exact old/new local transition. Matching the current clean HEAD means the local project is still at that recorded update, not that it is globally up to date with GitHub now. Later work can advance local HEAD while older receipts remain readable.

Rendering, polling and selecting a delivery request no GitHub operation or model reply. Use **Check GitHub** explicitly to refresh the selected delivery's GitHub/default-branch observation. The existing per-task source, preview, active-work, remote-identity and interrupted-operation checks remain in force.

For failed CI or requested changes, **Read PR feedback → Plan a fix** prepares a bound, editable conversation. The existing task flow still requires saving, planning and scope approval. After accepting and committing the fix, a separate **Review PR update** targets that same PR branch with an exact expected-head guard. See [PR feedback fixes](pr-feedback-fixes.md).

## Continue the selected delivery

Use **Check PR readiness** above the lifecycle history to read the selected PR's CI/review/conflict state, with links, a timestamp and a truthful next action. This optional read-only check has its own cache and permissions handling; it does not replace **Check GitHub** or authorize a local update. Missing or partial evidence never becomes merge permission. See [the readiness guide](pr-readiness.md).

- **Review accepted task and local save** opens that exact task's existing candidate/change/commit review. A historical delivery instead offers **Inspect accepted task history**. New commits require a matching accepted candidate and the existing explicit review.
- The selected **Share for review** section reuses the existing exact destination/history/feature-branch review and separate publication confirmation. A historical published receipt remains a link to the original PR. A historical version with no recorded PR explains its limitation instead of offering to publish unrelated current source.
- **GitHub updates** reuses **Check GitHub → Review update → Update local project** for the selected run. The review names exact incoming commits/files and the old/new local identities before a separate confirmation.

Updates remain clean, reviewed fast-forwards only. Dirty, diverged, squashed/rebased, stale or uncertain transitions require inspection/manual guidance; this view adds no reset, stash, rebase, automatic pull, merge or deployment. Input, focus and disclosures are preserved through polling. Switching records hides the old controls until the selected run's response arrives; a delayed response cannot select another PR.

## The post-merge acceptance message

The reported `Source or HEAD changed since acceptance` message came from the old publication panel after a successful local update. The original task's candidate properly became historical; publication history was incorrectly checked as if it were a new publication action. The fix validates and displays the saved receipt without requiring current HEAD to equal the old accepted source. New publication/commit/review actions still require their matching current candidate.

The inspected product had a clean merged HEAD and an exact completed update receipt, so no additional product update or acceptance rewrite was needed. Original acceptance, PR and sync records stay unchanged. See [verification](project-github-handoff-qa.md), [scope](project-github-handoff-scope.md), [publication](github-handoff.md) and [sync safeguards](github-sync.md).
