# Independent QA: simple board and approved continuation

Verified locally on 2026-12-22 against the user-approved [scope](simple-board-automation-scope.md). Independent QA changed test/report files only. No live product repository, AI provider account, personal browser session or running operator dashboard was modified by these tests.

## Result

All eight scope criteria have sufficient local implementation and fixture evidence. The board and continuation paths passed **15 independent backend tests** and **60 full-dashboard browser assertions**. All browser checks used the actual dashboard assets at 1440px and 320px, with reduced motion at the narrow size. JavaScript errors: **zero**.

| Criterion | Independent evidence |
| --- | --- |
| SB-01 — Factual board | Five lifecycle stages; attention independent of phase; checks/QA in Verification; stale worker needs attention; closed and unconfirmed acceptance cannot become Accepted; canonical task/run deduplication; observed automatic worker owns the next action. |
| SB-02 — Fast durable capture | Actual Git-backed HTTP title/notes capture; blank/oversized/unexpected fields and wrong origin/token rejected without ghost tasks; persistence after reload and project switching; real priority ordering and optimistic revisions; incomplete capture cannot plan even with an adopted profile. |
| SB-03 — Stable accessible interaction | Actual keyboard input, visible focus, notes/disclosure preservation across polling, project-specific draft retention, literal markup rendering and no horizontal page overflow. Pending capture accepts only one POST despite repeated click/Enter attempts. |
| SB-04 — Focus with escape hatch | Default Board and explicit persisted Overview; card opens an honest editable brief with empty problem/outcome, Plan disabled and no execution. Accepted means local acceptance; GitHub/deployment are explicitly separate. |
| SB-05 — Reviewed automatic authority | Exact current candidate/review, actor and literal boolean consent required. Missing/manual helper, source drift and changed registered helper refuse before dispatch. Ordinary approval and acceptance remain separate controls. |
| SB-06 — Honest bounded execution | One explicit start runs an actual owned synthetic verifier followed by exactly one ordinary synthetic QA call, stopping at candidate acceptance. Source, original definition/limits and repair counters stay preserved. A checkpoint change after the helper prevents QA and leaves the historical receipt without current authority. |
| SB-07 — No replay | Duplicate reservation/perform, another launch and reload cannot replay work. Actual Pause button remains usable during a running automatic helper; after helper completion it prevents QA. A fresh explicit review then uses the existing receipt and runs QA only, without rerunning the helper. |
| SB-08 — Verified and documented | Independent executable suites and full-dashboard runners are retained. Desktop/narrow board and paused-automation screenshots were visually inspected. Product, setup and feedback documentation is maintained by the coordinator. |

## Commands and evidence

From the factory checkout:

```sh
python3 tools/test_simple_board_independent.py
python3 tools/test_automatic_continuation_independent.py
.venv/bin/python tools/simple_board_browser_independent.py
.venv/bin/python tools/automatic_continuation_browser_independent.py
```

- Backend: **8 board tests + 7 automatic-continuation tests passed**.
- Board browser: **37 assertions**, six actual capture/priority HTTP writes, no unexpected execution request. A deliberately held synthetic engineering worker stayed running while another idea was saved; capture itself dispatched no role.
- Continuation browser: **23 assertions**, seven expected prepare/start/pause HTTP requests. Desktop completed helper → QA with one start. Narrow-screen testing paused after the current helper, retained its passing receipt, then explicitly reviewed and continued QA without a helper rerun.
- Browser fixture roles are the repository's labelled synthetic executor. Helper subprocesses, protected metadata, frozen checks, HTTP and Chromium interaction are real; the helper's observations explicitly identify synthetic authority evidence.

Private local JSON, screenshots and logs are retained under `.git/operator-preflight/simple-board-automation-001/qa/`. They are not bundled into public documentation as a claim about a user's project or provider account.

## Defects resolved during this review

- Separate priority-request state from capture-request state so the capture button returns to **Add to backlog** without a stale saving spinner.
- Preserve the meaningful paused-sequence reason when its old review naturally becomes historical after successful verification.
- Keep the explicitly scoped Pause action reachable through global busy/click guards while the matching automatic worker is running.

The initial capture-disabled assertion used a label that changes while saving; that assertion was corrected to a stable submit-button locator. It did not establish a separate button-reenabling defect.

## Practical limits

This verifies factory workflow using disposable projects, synthetic model roles and owned helper subprocesses. It is not a new live-provider delivery pilot, physical desktop test, GitHub publication or deployment test. Automatic continuation is conditional on existing approved authority and supported exact current-candidate verification; it cannot invent evidence or grant the next approval. The existing detailed review remains available and intentionally contains more information than the board.

## Final read-only live check and repository maintenance

After restarting the idle dashboard with the same four registered projects and execution configuration, a read-only browser check opened the actual NoShitSherlock board at 1440px and 320px, confirmed its five columns and accepted filter task, opened that task and returned using Back to board. It sent no POSTs and recorded no JavaScript errors. All fourteen pre-existing product run state files retained identical hashes, and the registry bytes were preserved.

Repository-wide validation found older identity-guard hits for the standard Cargo registry identifier and a product-specific native preference deny path. The correction retains all owner/organization/deployment checks, exempts only the exact delimited canonical package protocol identifier, and replaces the product-specific native path with a stronger denial of the entire real user Application Support directory. New protocol-identity fixtures, the original bypass checks and the bounded native-driver tests cover the change. A separate unregistered engineering compatibility run executed eighteen existing candidate cases and two baseline cases successfully. This is additional confinement compatibility evidence; it does not replace the original frozen verifier bundles, receipts, acceptance or product history.


## Repository-gate maintenance addendum

The final repository identity gate found five existing hits from the earlier Cargo/native-verification slice, rather than a board identity dependency. The bounded maintenance keeps the canonical Cargo registry source token literal and reviewable while preserving the general repository/owner ban. The native supervisor now denies the entire local `Library/Application Support` directory instead of naming a product-specific subdirectory; this strengthens the denied surface without granting a new read, write or network capability.

Independent review confirmed the scanner examines every repository match on a line and continues applying account/organization rules separately. Its single exact canonical protocol-token exception cannot hide a second deployment repository URL or owner literal. Positive and negative raw examples remain in the existing explicit fixture-data allowlist; ordinary core files and the test source are not broadly exempted.

Maintenance checks passed:

```sh
python3 tools/test_identity_protocol.py
python3 tools/test_identity_bypass.py
python3 tools/check_identity.py
python3 tools/test_gui_filter_driver_independent.py
```

The new protocol suite passed four tests; the existing identity-bypass suite passed three assertions; the actual repository identity gate was clean; seven native-driver boundary tests passed. Additional independent in-memory checks rejected all 22 negative fixture cases in five mixed-token arrangements (**110 assertions**) and rejected each through the actual temporary-repository scanner with canonical tokens on both sides (**22 scanner assertions**). These include bare/other repository URLs, known owner literals, lookalike prefixes and URL suffixes. The previously documented deliberate-obfuscation limits remain; this is not a general URL parser or a broader identity-scanner redesign.

The coordinator separately executed the stronger-denial native driver against owned source copies. QA inspected that engineering-only compatibility output: 18 candidate cases and two baseline cases passed, inventory descriptors were equal, and baseline/candidate manual corrections remained three versus zero at both widths. The run created no Host receipt or new product-verification registration. It is not a new acceptance decision. All **14 saved live run-state hashes** matched the pre-slice snapshot after this maintenance. The accepted product source, frozen historical helper bundles and local acceptance remain historical records rather than being rewritten to claim the new engineering test.
