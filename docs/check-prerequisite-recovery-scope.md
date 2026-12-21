# Recover missing offline Rust dependencies without AI repair

Date: 2026-12-21. Status: implemented and locally verified against all ten implementation/contract conditions; see [validation and limits](check-prerequisite-recovery-qa.md). Downloading dependencies for the actual product requires a separate exact review and explicit dashboard confirmation and remains pending. Product source changes, extra role calls and allowance increases are not included.

## Observed problem

The operator's real NoShitSherlock task, **Remember my last-used GUI filters** (`task-463175cb77bdf9e1ac5f6a86-r1`), stopped at project checks. Formatting passed. Both Clippy and tests exited before compilation with the same diagnostic:

```text
error: failed to download `ab_glyph v0.2.32`

Caused by:
  attempting to make an HTTP request, but --offline was specified
```

The existing coordinator treated this as a source defect, spent its one repair round and called engineering again. The unchanged missing cache then produced **Fix-round limit reached** and a capacity review. Three of the five approved role calls were used; two remain. This is a prerequisite failure, not evidence that the source failed compilation or that more AI capacity is needed.

The current source candidate is `ccab7fbb95ea5c7577ade7b3e092b2272c1c51d93323ef317fcb4a652f3712bd`. The unchanged lockfile contains 382 packages: one local root and 381 entries from the default crates.io registry. Its SHA-256 is `c453cf0e708e6c6f654630d5b2f96a22463dee8487bd66e14520433f1aca2b34`; `Cargo.toml` is `e6f41662f7db62ebda5254ac894a7b9e8934b9d4392d7e2b117b3b927c5b1b07`. These are observed references, not authority to replace any later review.

## Included slice

1. Recognize only verified, narrowly typed Cargo offline cache-miss diagnostics from the actual approved locked/offline Cargo checks. Stop new automatic engineer repairs for this condition. Preserve ordinary source failures and unknown failures under their existing rules.
2. Recognize the same condition in this already-paused run using its identity-verified saved check output. Explain that the cache is missing, three role calls were used, two remain, and the original repair was consumed. Do not rewrite or refund that history.
3. Offer an exact review to restore the existing locked dependency cache. Show candidate, manifest/lock bindings, package count/source, intended command, cache effects, network effects, timeout and operator identity. Preparing and reading the review performs no download, check or model call.
4. Require a separate explicit confirmation before downloading existing locked crates.io dependencies. Use Cargo's supported fetch behavior against a protected staged copy, without modifying product files or running a build, test, build script, engineer or QA. Bound the operation, record its result and owned process state, and preserve partial-cache/failed-operation history honestly. A successful fetch does not imply checks passed.
5. Allow explicit retry of the same frozen checks for the same candidate without consuming another model step or repair round. Keep the existing check sandbox and networking policy. Successful checks move to a paused verification/QA handoff; QA and product acceptance remain separate explicit steps. No automatic AI request follows this retry.
6. Route the dashboard to this prerequisite review ahead of the misleading capacity review. Preserve existing source, evidence, approval, capacity and job guards. A pending unrelated exact review must be resolved rather than silently discarded.

## Proposed operator language

- Status: **A build dependency is missing**.
- Explanation: **The checks stopped before compilation because offline mode could not find a locked dependency. Your code and previous work are saved. This recovery uses no AI step or repair round.**
- Primary action before a download review exists: **Review missing dependencies**.
- Exact consent action: **Download reviewed dependencies**. State explicitly that it contacts the public crates.io registry and writes the local Cargo cache; the current locked graph includes platform dependencies, not only the first missing crate named in the error.
- After a successful restore: **Retry approved checks**.
- After a passing retry: **Checks passed. Continue to verification**. Do not say the feature is accepted or start QA automatically.
- Failed/interrupted restore: **Dependency download needs attention** with the observed result and a reviewed recovery path. Never imply that refreshing the page restarts the operation.

Implementation may combine the explicitly reviewed restore and exact check retry into one clearly described action only if its effects are displayed before confirmation, both outcomes are separately recorded, and no model call or repair round is started. Separate actions are preferred for understanding and failure recovery.

## Acceptance conditions

- **AC-01 — Correct diagnosis.** The exact missing-archive/offline Cargo diagnostic from a matching frozen locked/offline check yields a prerequisite stop and a clear dependency-recovery action. A normal compile/test failure, forged or stale diagnostic, missing output identity, non-Cargo command, unrelated network failure or mixed source failure cannot gain this route.
- **AC-02 — No wasted repairs.** A new recognized cache failure starts no automatic engineer call and increments neither the repair count nor role-call count. The current legacy paused run becomes eligible through a read-only projection of its verified evidence; no original attempt, check log, repair event or allowance is changed merely by viewing it.
- **AC-03 — Exact review.** Preparing the review performs zero network requests, checks and AI calls. It binds the current candidate, approved scope/recipe, manifest/lock bytes, affected registry graph, check evidence and current recovery state. Missing actor/consent or changed binding is rejected before download or check execution. Unsaved consent is not carried across a changed review.
- **AC-04 — Narrow fetch.** Only the existing checksum-bound default public crates.io lock graph is supported. Reject unsupported git/private/custom registry, path/workspace/patch/configuration, symlink or manifest cases with an explanation. The command surface is fixed and argument-based, never derived from diagnostic prose. Downloading uses no application credentials, build/test scripts or unrestricted command execution and cannot modify actual product source, Cargo files or protected Git state.
- **AC-05 — Bounded and observable operation.** Restore has a finite timeout, bounded output and recorded ownership/result. Active work disables repeat execution; navigation/polling is read-only. Failure, cancellation or interruption never grants a success receipt or silently replays on restart. Existing unrelated cache data is not deleted or reset.
- **AC-06 — Exact no-AI retry.** Explicit retry runs only the approved frozen commands for the same candidate using the existing sandbox/network policy. It preserves role attempts, effective limits and consumed repairs. It records new results without overwriting old evidence. Source/check/config drift and uncertain or concurrent work remain blocked.
- **AC-07 — Honest continuation.** Passing checks reach a paused verification/QA state with one concrete next action. Failing checks keep their actual outcome visible. Neither restore nor retry marks criteria passed, reuses stale observations, runs QA, accepts a product or increases capacity. Normal subsequent QA still uses its ordinary remaining role slot.
- **AC-08 — Understandable dashboard.** The current task prioritizes dependency recovery over asking for AI capacity. Review, download and check stages show what is happening and what is next. Loading/errors, narrow layout, polling and draft/consent handling remain coherent. No terminal command or downloaded JSON is needed for the supported recovery.
- **AC-09 — Real-run preservation.** Tests first use isolated fixtures/temporary repositories. Any actual product recovery occurs only after its exact download review is approved through the dashboard. The source candidate, Cargo files, original scope, prior attempts, repair count, frozen command list and previous evidence remain attributable and unchanged except for newly appended authorized recovery/check records. Current consumed calls remain three and consumed repair rounds remain one until a later separately started ordinary role.
- **AC-10 — Independent proof and documentation.** Independent QA exercises positive and negative diagnosis, stale review/source/lock/config rejection, busy/interruption protection and no-AI check continuation. Native browser checks cover the supported dashboard route and controls. Record actual commands/results and distinguish fixtures from any real public download. README/tester guidance explains the new path and keeps unsupported Rust dependency changes explicit.

## Limits and safety boundaries

This restores dependencies already approved in the existing lockfile; it does not add, remove, update or resolve a replacement dependency graph. Cargo fetch uses a staged copy and `--locked`; inability to use that exact graph remains a visible blocker. Global or project configuration that changes the reviewed fetch destination or execution environment requires another supported reviewed capability, not a silent fallback. The implementation must not write Cargo cache internals directly based on an assumed unstable layout.

Scope does not include editing NoShitSherlock, broadening frozen check egress, general Rust dependency management, resetting histories, refunding the already consumed repair, granting more calls/repair rounds, automatically repairing arbitrary environment failures, running native product verification, product acceptance, commit/push/deployment, Paperclip, or a full prerequisite platform. Preserve Jul-quiz and other product data/runs.

The requested direct-help chat bubble and profile-language simplification remain queued for after this real test. Earlier detection of unsupported verification capabilities also remains separate; this slice prevents the evidenced cache problem from being mistaken for a source repair.

## Completion evidence

The implementation handoff must state which acceptance conditions were verified with deterministic fixtures, actual Cargo behavior, native browser controls and the current paused product. No live download, check retry or user action may be inferred from code/tests alone. If the supported recovery cannot safely restore this exact product cache, keep that limitation visible and preserve the original stopped run rather than using a terminal-only workaround to claim a GUI-only completion.
