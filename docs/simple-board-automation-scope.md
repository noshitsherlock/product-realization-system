# Simple project board and approved continuation

Date: 2026-12-22. Status: **approved for implementation by the user in conversation** after the recommendation of a board/backlog followed by explicitly approved automatic continuation. This document makes that authorized work concrete; it grants no live project execution, new provider allowance or release action.

## Problem and intended result

The operator still needs chat to understand what happened and which control comes next. A project view mixes queue navigation, execution details, verification history and approval controls. Saving a potential task requires more structure than an early idea usually has. Repeated already-authorized steps add clicks without adding understanding.

Make a simple board the default project surface. Preserve the existing detailed views as an explicit alternative. Add quick backlog capture and a bounded way to request the continuation steps that have already been reviewed. Do not equate moving a card with changing workflow authority.

## Slice one: board, backlog and task focus

Use five factual lifecycle columns: **Backlog → Planning → Building → Verification → Accepted**. Stage and attention are independent: a scope approval stays in Planning, while a verification decision stays in Verification. The prominent **Needs you** filter and card badge identify attention in every stage; they are not another lifecycle column. Running work names the Factory as next actor. Closed without acceptance remains accessible separately and must never appear Accepted.

Cards lead with title and priority, followed by one concise observed activity or pause reason, next actor and one navigation action. They do not display identifiers, budgets, logs, scope paragraphs or duplicated action menus. Accepted means the recorded local acceptance, with commit/publication still distinct. Project-profile attention is shown at project level rather than disguised as an implementation task.

**Quick add task** requires only a nonblank title; notes are optional. Saving creates a durable project-bound backlog item and starts no planning/model call. Users can add several ideas, reopen them after refresh and change priority while the item remains editable. A title-only item is explicitly an incomplete brief: it opens the details needed for planning rather than fabricating a problem or outcome. Existing fully specified tasks, discussions, run links, frozen planning inputs and history remain valid. Filtering the board or opening a card changes no project/run authority.

Selecting a card shows its current state, what happened, next actor and one action in a concise task workspace. Keep Activity, technical details, criteria, evidence and historical attempts accessible through explicit controls. Preserve the existing exact review forms and their consequences. Board/List preference, filters, typed quick-add input, keyboard focus and reading position must survive routine polling without stealing focus. Narrow screens use a readable stacked/list equivalent rather than forcing five narrow columns or horizontal page overflow.

## Slice two: explicitly approved automatic continuation

The coordinator already advances engineering, frozen checks and QA after exact scope approval until a real gate stops it. Preserve that behavior. The new option must explain the additional steps it can join, rather than relabel existing work as new unattended capability.

An operator may review and explicitly start **Run approved steps automatically** for a particular project/run and current reviewed authority. The review identifies current scope/candidate, already approved checks/allowance and any exact registered verifier it may run, plus the finite action sequence and pause conditions. It starts only supported ordinary coordinator operations, with immediate request/running feedback and an attributable durable record. A configured verifier must already have its own exact candidate-bound registration; automatic continuation cannot approve or prepare a future helper on the operator's behalf.

Allowed continuation can include ordinary already-approved ready work, an exact currently registered machine verifier, and QA continuation from a matching passing receipt. The existing per-run capacity remains authoritative. If engineering changes the candidate, an older verifier cannot authorize testing the new one; pause for the required current-candidate helper review. Evidence acquisition may spend zero role calls; QA uses its ordinary remaining slot. Each step is revalidated immediately before execution, and duplicate clicks cannot duplicate a process or call.

Stop visibly for scope review, missing/unregistered/stale helper, new dependencies or networking, genuine human observations, source drift, unavailable runtime, exhausted allowance, failed/interrupted verification, inconsistent state or another active worker. Explain the specific next action. Do not supply generic prerequisite text, retry uncertain work, approve more capacity, waive findings, accept a candidate, commit, push, merge, deploy, or start another backlog task. Refresh and server restart may display the saved outcome but never replay the sequence. Stopping automatic continuation stops dispatching subsequent steps; it must not claim to cancel an already running engineer/check safely unless the existing runtime supports that operation.

## Observable acceptance conditions

- **SB-01 — Factual board.** Saved tasks and unlinked runs appear once in the appropriate lifecycle stage. Needs-you filtering works across stages. Accepted and closed/unverified states stay distinct; a stale/incomplete record cannot become positive progress.
- **SB-02 — Fast durable capture.** A title-only idea and optional notes survive reload and project switching. Saving/filtering/navigation spend zero model calls. Empty titles and duplicate pending submissions are rejected safely. Incomplete briefs lead to completion of details before planning.
- **SB-03 — Stable accessible interaction.** At desktop and 320px, cards, filters and quick add are keyboard usable with visible focus and text status. Polling preserves input, focus and disclosures. Reduced motion retains feedback without decorative movement.
- **SB-04 — Focus with escape hatch.** Opening a card leads with observed state, next actor and one navigation action; technical evidence and the existing full view remain reachable. Navigation never submits approval or launches work.
- **SB-05 — Exact automatic authority.** A reviewed continuation is tied to current project/run/scope/source and exact optional verifier. Missing/wrong actor, altered review, source drift, wrong verifier or insufficient capacity cannot dispatch a model/helper operation.
- **SB-06 — Honest bounded execution.** A supported sequence runs its permitted operations once and updates observed stages. Verifier success may lead to separately pre-authorized QA; a failure, changed candidate, manual gate or exhausted budget pauses with a specific next action and preserves all prior evidence/counters. No approval or release action is inferred.
- **SB-07 — No replay.** Concurrent/repeated submissions cannot duplicate work. Reload/restart does not resume saved uncertain execution. Read-only navigation remains available during running work; conflicting mutations stay disabled.
- **SB-08 — Verified and documented.** Meaningful backend/HTTP and browser QA cover board states, quick capture and automatic authority/refusal paths. Inspect the rendered design at desktop and narrow widths. Update README, tester quickstart, PRODUCT/DESIGN and product feedback, distinguishing fixture/browser results from any actual provider/product run.

## Validation and boundaries

Implementation and tests use the current dependency-light Python and plain HTML/CSS/JavaScript stack. Prefer existing storage, project/task/run identities, executor and host-verification authority. No framework migration, third-party board service or arbitrary-command endpoint is included. Exercise mutations only in disposable fixtures; existing registered projects are for read-only inspection. The work is a shared-system improvement, not evidence that every arbitrary product can be delivered unattended.


## Bounded repository-check follow-up

Final validation exposed pre-existing identity-guard hits for the standard Cargo registry protocol identifier and a product-specific home-preference deny path from the previous native verifier. The follow-up preserves every deployment identity check, adds an exact canonical protocol-token exception with lookalike/same-line/owner regression cases, and strengthens native confinement to deny the entire real user Application Support directory. No registry policy or frozen registered helper bundle is changed. The new helper is tested separately as engineering compatibility evidence; the original product acceptance and all saved run states stay historical and unchanged.
