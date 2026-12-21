# Offline dependency prerequisite recovery: local validation

## Observed defect and resulting behavior

The real NoShitSherlock GUI-filter task used three of five AI steps and its single repair round before stopping on missing `ab_glyph v0.2.32` in the offline Cargo cache. Formatting passed; Clippy and tests could not start compilation. The repeated engineer invocation did not change that prerequisite.

The factory now recognizes the exact identity-verified missing-cache diagnostic before requesting a repair. An already stopped matching candidate can use the same recovery without rewriting its history. The queue and task detail recommend dependency recovery rather than additional AI capacity.

The supported sequence is **Review missing dependencies → Download reviewed dependencies → Retry approved checks**. Preparing a review performs no network, check or model work. Download requires separate consent for the exact existing checksum-bound public lock graph. Retry runs the original frozen checks with their original sandbox/network policy; it neither increments repairs nor starts QA. A passing retry pauses for verification/QA. Other failures retain their actual source/check outcome and normal reviewed repair requirements.

## Local checks

- Owner lifecycle tests: 3 passed.
- Independent prerequisite, HTTP and authority checks: 14 passed, including summary/detail routing, exact consent, stale evidence, unsupported input/configuration, duplicate requests, interruption, legacy history preservation, and separate restore/check retry.
- Owner adapter checks: 3 passed, including 12 actual operating-system sandbox boundary assertions.
- Independent adapter command/input checks: 4 passed.
- Existing affected coordinator suite: 50 passed.
- Existing dashboard suite: 25 passed; recovery backend suite: 11 passed.
- Repository validation: 44 checks passed. CI coverage references all 108 named test/check scripts; containment and whitespace checks passed.

The actual sandbox probe used a controlled fake Cargo executable, not a real registry fetch. It proved staged-source reads, denied staged-source writes, denied original source/Git/core access, denied Cargo binary/configuration writes, denied a controlled loopback connection, and allowed only the designated cache/output writes. No registry request, dependency download, model request, application build script or real product mutation was performed by this probe.

The dedicated download profile permits only `index.crates.io` and `static.crates.io`, with no local binding or upstream-proxy bypass. It starts from read-only permissions and grants exact cache/output writes. Source snapshots live outside protected project/Git metadata. The isolated Python wrapper prevents project startup hooks; custom Cargo configuration, Git/private registries, workspaces and path dependencies remain unsupported. The review binds the worker/tool bytes, source manifest, Cargo files, approved checks and existing failure evidence. It includes the fixed command and bounds: 240-second worker, 310-second supervisor, 128,000-byte captured Cargo output, 1,200 MiB cache growth, 64 MiB snapshot and at most 1,024 lock packages.

## Native dashboard proof

The standalone local runner is `tools/prerequisites_browser_independent.py`. Its evidence is separate from backend fixtures and remote CI. All 29 assertions passed at 1440 and 320 pixels: recovery navigation, exact review, consent, visible allowance, busy state, polling, review-change consent reset and narrow layout. It made two fixture review-preparation POSTs and zero downloads or model calls, with no JavaScript errors. Screenshots were inspected. The queue names the missing dependency; optional closure is collapsed and no longer claims the AI allowance is exhausted. This runner does not operate the user's open browser or download actual dependencies.

Independent QA passed all ten implementation/contract conditions and preserved 85 existing source files and 47 prior run files byte-for-byte, with no added product run files during testing. The download itself remains pending real user consent. Test records and screenshots are retained privately under `.git/operator-preflight/check-prerequisite-recovery-001/qa/`; they are not public product data or remote CI evidence.

## Actual product and remaining limits

Operator follow-through later on 2026-12-21: the operator explicitly ran the reviewed restore and check retry. The saved download journal records `completed`, return code zero and a started sandbox guest. The current candidate remains `ccab7fbb95ea5c7577ade7b3e092b2272c1c51d93323ef317fcb4a652f3712bd`; formatting, Clippy and tests all passed. The operator then separately resumed QA, which used the fourth ordinary role slot. QA reported 47 passing tests and one ignored fixture, blocked six GUI criteria without sufficient evidence, and found preference-file safety defects. This confirms the cache-recovery path, not product acceptance or native GUI proof. The earlier pending-download statements below describe the implementation handoff before those operator actions.

The user's current candidate and all prior source/run files are preserved. Consumed calls remain three; consumed repairs remain one. No repair is refunded and no allowance is extended. A real cache download and same-candidate check retry remain unverified until the user approves and starts them. A successful download will not establish that the feature compiles or passes native persistence tests.

Cargo's documented `fetch --locked` behavior is used rather than writing undocumented cache archive layouts. All platform entries may be needed: this product's existing graph has 381 public registry packages, so the review does not promise a one-package download. Failed partial downloads remain in the cache; an uncertain operation blocks automatic replay and exposes its saved ownership/result for inspection. This is not a general Rust dependency-update or interrupted-operation reconciliation platform.

No-model cache readiness before the first engineer call remains a follow-up. Contextual help chat and simpler profile wording remain queued until the current real feature test finishes. See the [scope](check-prerequisite-recovery-scope.md) for all ten acceptance conditions.
