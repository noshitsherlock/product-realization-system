# Complete the GitHub journey inside the dashboard

Date: 2026-12-22. Status: the user approved implementing the remaining reviewed GitHub setup and merge steps after the Factory Tally rehearsal. This authorizes implementation and controlled tests, not creation, publication or merge of an actual project during this slice.

## Problem and intended result

The real [Factory Tally rehearsal](self-service-rehearsal.md) finished, but repository creation/initial-baseline setup and the normal PR merge required operator actions outside the dashboard. Merge attribution also failed once because a constructed public noreply address was not accepted; the user had to approve a different identity. The existing factory already supports reviewed feature publication, PR observations, informational feedback and clean fast-forward local updates.

Make that remaining journey available as clear, separately reviewed dashboard actions: **Set up GitHub → Publish a reviewed change → Review/merge the PR → Review/update the local project**. Preserve the existing warm Review desk, stable mounted controls, immediate working feedback and one current next action. Do not treat successful local acceptance, a proposed next action or a read-only readiness observation as permission for a remote mutation.

## Scope

### Create or connect the project's repository

Offer a new repository under the currently authenticated personal account, with **Private** as the default. Public publication requires an explicit visibility selection that remains visible in the exact review and consent. Alternatively connect an existing verified matching repository. Do not guess a destination from the GitHub username, app title or profile repository, create an organization repository, grant permissions or create a contributor fork in this slice.

Before mutation, show the exact account/owner, repository name and visibility, current accepted commit/local source identity, proposed remote connection and exact baseline/history that would become reachable on GitHub. Include the commit range and file/history facts needed to assess what is published; listing only the current changed files is insufficient. New personal repositories use the reviewed current local branch as their baseline branch. An existing repository is empty only when all advertised refs, including tags/notes, are absent; an empty branches list is insufficient. A verified empty existing repository may be seeded only with exact accepted HEAD on its reviewed default branch; a nonempty existing repository must grant push access and have a verified default SHA already known as a local ancestor. Existing local remotes are not overwritten. A dirty source/index, unrelated destination, conflicting origin, changed accepted candidate or unsupported history must stop with concrete guidance rather than silently overwrite or broaden publication.

Repository creation, initial baseline publication and local remote connection have distinct effects that must remain visible even if one confirmed setup performs them in sequence. Record verified partial outcomes. If the accepted initial commit itself becomes the reviewed remote baseline, explain that this saves the accepted baseline and does not create a feature PR; a later independently accepted change can be proposed against it.

Bound setup review to 100 commits, 4,096 historical path/blob versions and 32 MiB of historical file bytes, exposing author/committer emails and every historical file path in that bounded review. Refuse protected historical secret paths, symlinks/submodules and unsupported layouts instead of truncating the publication review into a false complete result. Existing signed-in CLI access is reused; no credential collection or scope/permission grant is included.

### Review draft readiness and merge normally

For an existing validated recorded PR, provide exact reviews for marking a draft ready and for a normal merge, with separate actions where both transitions are needed. Show the real repository/PR, current account, head/base identities, draft/merge state and exact chosen author identity. Do not silently substitute an address after GitHub rejects one. Keep the final identity in the operator review; do not copy private email values into public documentation or raw error text unnecessarily.

Readiness observations remain timestamped and may be partial. A missing check rollup, unknown review requirements or lack of observed blockers is not a CI pass or reviewer approval. GitHub's current rules and mutation response are authoritative. Recheck exact local/remote/review bindings immediately before the action, use the expected-head guard and record the actual resulting merge identity. The normal merge has an atomic expected-head guard, but its base can advance; record and validate actual merge parents rather than claiming the preflight freezes the base. Mark-ready has no equivalent atomic head guard; disclose that limitation rather than claiming a race-free exact-head ready mutation.

Only normal merge is in scope. No administrator bypass, auto-merge, force push, squash/rebase, branch deletion, collaborator/rule/visibility changes or deployment. Ready/merge do not alter local source; after a verified merge, point directly to the existing **Check GitHub → Review update → Update local project** flow, which retains its clean fast-forward-only review and separate confirmation.

### Preserve uncertain outcomes

Save an intent before every external mutation. A stopped request or error does not prove that GitHub performed nothing. Provide read-only outcome reconciliation for setup/ready/merge, bound to the exact saved operation. It may record completion only from matching authoritative facts. Changed identities, conflicting remote state or an inconclusive outcome remain blocked. A missing repository response after uncertain creation is not sufficient proof to discard the saved intent or authorize another create. An explicit local-only **Start a new setup review** decision may close an interrupted setup after actor attribution and unchecked acknowledgement that remote effects remain. It performs no network, deletion or rollback; attached/changed local configuration refuses. Preserve all original review/intent phases and the closed record, invalidate the old hash and refuse closed-intent reconciliation. Any next action needs a fresh exact review. Rendering, polling, navigation, browser reopen and dashboard restart must never replay a create, push, ready or merge mutation.

## Acceptance conditions

| ID | Observable condition |
| --- | --- |
| GHC-01 | A missing-remote project can review a personal new repository with private default/explicit public choice, or a verified existing matching destination. Exact source, accepted commit, account, visibility, baseline/history and remote effects are inspectable before actor attribution and unchecked consent authorize setup. |
| GHC-02 | Setup revalidates the reviewed local and GitHub identities. Dirty/staged/conflicted work, source/HEAD/account/remote drift, ambiguous ownership, unrelated history, existing destination conflicts and unsupported baseline layouts refuse without an unreviewed write or default-branch overwrite. |
| GHC-03 | Controlled tests observe verified create/connect/baseline receipts and partial-outcome handling. Read-only reconciliation never blindly repeats creation, baseline push or remote connection; no actual external project is changed by implementation tests. |
| GHC-04 | A recorded draft PR can be separately reviewed/marked ready, then separately reviewed/merged normally with exact PR/head/account/base/author facts and explicit consent. Changed head, mismatched review, closed/merged/draft state, unknown identity and server rejection are represented honestly. Missing/partial CI does not become a pass, and no server rule is bypassed. |
| GHC-05 | Ready/merge save exact intents and verify actual outcomes. Uncertain replies and process interruption lead to read-only reconciliation, not automatic retry. Polling, reload and restart produce no mutation; a conflicting or unverifiable result remains blocked. |
| GHC-06 | After observed merge, the dashboard clearly directs the operator to the existing local-update review. Merge alone does not pull; only a separate clean fast-forward confirmation changes local source. Historical acceptance and publication/merge/update receipts remain distinct and readable. After the update, historical-candidate setup unavailability must not be misread as a missing repository or show another setup action. |
| GHC-07 | Independent actual-HTTP/browser tests at desktop and 320px cover the intended journey, keyboard labels/focus, immediate busy acknowledgement, double-click prevention, draft/polling stability, exact-review drift and refusal/reconciliation cases. Existing publication, local commit, feedback and sync regressions remain intact. |
| GHC-08 | README, tester quickstart, PRODUCT and relevant usage/feedback docs explain the complete path, its separate decisions and practical limits. Reports distinguish controlled Git/GitHub-response tests from the earlier actual operator-assisted rehearsal and make no new actual publication, merge, CI or deployment claim. |

## Verification and release boundary

Use disposable Git repositories, actual local HTTP/browser interactions and controlled GitHub responses. Run focused backend and independent browser checks plus relevant existing publication/readiness/sync/local-commit regressions. Real provider calls are unnecessary for these model-free handoff actions. Preserve all existing projects and saved run states.

Feed observed reusable defects and the concrete implementation/verification evidence back into [product feedback](product-feedback.md). This slice implements the identified dashboard handoff gaps; it does not close planner-feasibility, completed-but-unrecorded provider-report adoption, enterprise/multiuser hosting, generalized Git divergence recovery or deployment automation.

The implementation uses a confirmation checkbox with explicit **PUBLIC** text for every public setup that publishes the baseline/history. Exact final action labels and workflow are in [the usage guide](dashboard-github-completion.md); independent and browser evidence is recorded separately in [the QA report](dashboard-github-completion-qa.md).


## Observed implementation verification

The completed controlled checks passed 54 backend/HTTP tests (19 setup, ten merge, four HTTP and 21 independent) and 43 existing ledger/readiness/handoff regressions. Actual local HTTP/Chromium verification passed 76 full-journey assertions at 1440px and 320px plus six focused keyboard assertions. It exercised private/public creation, public empty-existing connection, separate mark-ready/normal merge, real disposable local fast-forward, reload/correct next action and lost-create/local-close/fresh-review recovery. A corrected keyboard-test wait accounts for a review still making its actor field editable; it was not a product-code repair.

CI coverage recognized all 125 guarded test/check files, repository validation passed 44 checks and diff checks were clean. The main dashboard restarted only while idle, loaded the new assets with four projects and no page errors, and preserved its registry and all fourteen real-product run-state hashes. See [independent QA](dashboard-github-completion-qa.md) for executable evidence and limitations. All GitHub responses were controlled and Git objects/local fast-forwards were disposable; no actual GitHub or AI-provider mutation, hosted CI run or deployment is claimed for this implementation slice.
