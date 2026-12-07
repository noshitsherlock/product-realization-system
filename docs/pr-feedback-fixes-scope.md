# Turn PR feedback into reviewed fix work

## Decision and purpose

The operator approved the recommended next slice on 2026-12-07: turn failed CI or requested changes on a factory-recorded pull request into a discussed, planned and independently verified fix, with a separate review before publishing accepted changes back to that PR's branch. This document records that implementation scope; it is not evidence that any product fix, publication or merge has been approved.

The problem is the gap between **Check PR readiness** showing a blocker and the operator having to reconstruct its context in **Add task**. The first slice should preserve a clear path from the observed feedback to the resulting work without treating remote comments as instructions or bypassing existing decisions.

## Approved behavior

1. In **Delivery & GitHub**, a factory-recorded open PR with observed failed CI or requested changes offers **Plan a fix**. It explains what context will be read and that drafting does not start engineering. Missing identity, unavailable feedback, a changed PR head or a closed/merged PR gives specific guidance rather than inventing a fixable current state.
2. An explicit bounded read gathers the relevant check information and review feedback for the recorded repository, PR and observed head. Retain check/review identity, source links, observation time, collection limits and any truncation or inaccessible information. Never fetch arbitrary URLs from check or comment prose. The existing readiness cache and synchronization evidence remain separate.
3. The operator can inspect the imported feedback, discuss the fix using the existing product-lead conversation, edit the proposed title/problem/outcome and save one backlog task. Remote text is supplied as untrusted evidence, never authority to run commands, reveal credentials, change the approved route or skip checks. Opening, polling, importing feedback and saving a draft do not spend a model call; sending a conversation message requests the usual explicit read-only call.
4. Bind the discussion and task to their source run, repository identity, PR number, observed head and imported feedback. Retries and reloads return the existing draft/task instead of creating duplicates or overwriting operator edits. Later observations must distinguish changed feedback or head from the original imported context. Do not equate edited task fields with edited provenance.
5. Saving, planning, approving the exact scope, engineering, independent QA, candidate acceptance and local commit keep their existing separate controls. The fix must use a reviewed check profile and existing call/fix bounds; feedback cannot silently raise capacity. Planning must not operate on a mismatching source baseline or silently checkout/reset/rebase the product.
6. Accepted fix work can be reviewed for publication to its original existing PR branch. Show the exact destination/fork, PR, previous remote head, accepted fix commit and complete outgoing range before a separate attributed publication confirmation. Re-read PR and repository identity, branch head and accepted source identity before writing. Require a proven fast-forward descendant and an atomic exact-old-head guard; never overwrite unrelated or concurrent branch work. Do not create a replacement PR, change the default branch, merge or deploy.
7. Record publication intent and a verified result. Ambiguous or interrupted publication requires explicit read-only reconciliation before any further mutation; ordinary polling must never replay it. Preserve the original acceptance, publication and local-update receipts as history.
8. Show the linked draft/task/run and whether work is drafted, planned, in progress, accepted or published. These are local workflow observations. Only subsequent actual GitHub observations may establish that a check passed, feedback was dismissed or the PR merged. A locally accepted fix must not mark remote feedback resolved by inference.

## Observable acceptance conditions

1. A recorded PR's failed check or changes-requested review starts the correct fix context; another repository, PR, run or head cannot populate or authorize it. Unrecorded PR discovery is not introduced.
2. Imported check/review context includes meaningful available failure/review text and links. Oversized, inaccessible, paginated or partial data stays bounded and visibly incomplete. Empty output is identified as unavailable, not fabricated.
3. Initial rendering, polling, opening saved discussions and reading task history make no GitHub/model calls. Each explicit import performs only the bounded read needed for the selected recorded PR. Each explicit chat send consumes only its existing conversation allowance.
4. A delayed response cannot replace another selected PR's panel or edits. Duplicate clicks, retries after a lost response and repeated imports for the same PR/head return the existing draft/task. Changed feedback does not silently overwrite an operator's draft.
5. The editable discussion-to-task path works through reload and keyboard use. Save task does not start planning; planning and revised scope still need their existing approvals. Linked provenance survives discussion save, task planning and resulting run history.
6. Changed local source, current remote head, PR state, repository/fork identity or candidate identity cannot be inherited as current authority. The operator gets actionable guidance. No automatic checkout, stash, rebase or reset is used to make the gate pass.
7. A disposable accepted fix that descends from the exact observed PR head has a reviewable outgoing range and can update that existing branch after separate confirmation. Wrong branch/repository, unrelated ancestry, dirty or changed source, a changed PR head and a concurrently advanced branch all refuse publication without altering the remote ref.
8. Repeated publication and lost-response/restart cases do not create a second PR or replay an uncertain write. Exact read-only reconciliation records an already successful update or leaves an inconclusive outcome blocked. A new review is required when the reviewed facts have changed.
9. Original publication, acceptance and sync histories remain readable. A fix publication never grants local-sync eligibility or merge authority; a later explicit readiness check reflects current head/check evidence without carrying old-head green status forward.
10. Desktop and narrow browser checks cover context import, loading/error/partial states, editing, conversation/task navigation and linked progress. Polling preserves selected delivery, drafts, disclosures, keyboard focus and existing publication/sync confirmations. Independent QA verifies protected HTTP actions, identity/stale guards, duplicate behavior, fast-forward publication and unchanged existing workflow gates.

## Boundaries and verification

Use disposable local repositories, controlled GitHub responses and controlled model reports for implementation tests. Exercise real request/worker boundaries and real Git ancestry/ref behavior where relevant; do not describe fixtures as successful product delivery or live GitHub publication. No real product source change, paid model call, PR comment/review submission, push, merge or deployment is needed to verify this slice. Any later real product execution/publication remains its own exact operator decision.

Exclude general issue import, arbitrary remote PR discovery, conflict resolution automation, automatic dependency/branch repair, branch-protection evaluation, marking conversations resolved on GitHub and automatic merging. Keep the existing warm Review desk design and distinguish **saved evidence**, **AI work**, **source edits** and **publication** in the interaction copy.

## Principal implementation risks

- The existing new-PR handoff deliberately permits only creation of a new feature branch. Updating an existing branch needs a separate exact review and fast-forward protocol; weakening the creation-only gate is not an acceptable shortcut.
- Readiness currently summarizes review decisions and check status. A useful fix needs actual available feedback text and immutable provenance, with its own bounded collection and clear limitations.
- A timestamp or refreshed response hash is not a suitable duplicate key. Use stable repository/PR/head identity for the linked draft, retaining the actual imported evidence separately.
- Discussion and task edits must not change imported evidence or silently relabel later feedback as addressed. Local task completion and GitHub resolution are different observations.
- Imported check output and review comments can contain secrets, instructions or adversarial links. Treat them as bounded untrusted text, avoid raw credential/log disclosure, and keep model/tool authority unchanged.
