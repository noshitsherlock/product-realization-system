# Timed browser checks, isolated clipboard checks and unaccepted closure

This follow-up extends [first-run reliability](first-run-reliability.md) with observed browser time, an isolated simulated clipboard API and honest closure of exhausted work. Independent working/broken browser and desktop/narrow QA passed. All 66 local CI check/test commands passed after relocating adapter-specific tests to their required boundary. Results use disposable fixtures, not a live-model delivery or replay of a private product. See [scope](timed-verification-closure-scope.md), [QA evidence and limits](timed-verification-closure-qa.md) and [current status](current-status.md).

## Review timed and clipboard browser cases

Fresh generated plans use schema version **3**, retaining the structural **12 cases, 12 steps per case, and a separately enforced 96 total actions**. Existing valid reviewed version-1 and version-2 plans retain their payloads, hashes and earlier capabilities; they are not silently upgraded. New capabilities require a new explicit plan review and candidate-bound execution. Preparation still requests a bounded model call; running a reviewed browser check is a protected host action with no model call.

| Action | Reviewed effect and bounds |
| --- | --- |
| `clock_install` | Once, first in the setup prefix before automatic application navigation. Install a browser-only clock paused at a fixed epoch. |
| `clock_advance` | Integer `count` of 1–600,000 milliseconds. At most 600,000 ms per case and 3,600,000 ms per plan. |
| `clipboard_mode` | Once in the setup prefix, `value` `available`, `unavailable` or `denied`. Available supplies an isolated in-memory `readText`/`writeText` API; unavailable leaves that API absent; denied rejects with `NotAllowedError`. |
| `assert_clipboard` | Compare the simulated clipboard's exact text, at most 2,000 characters, after an explicit clipboard mode. |

Setup actions count toward the same twelve-step case limit. The prefix runs before application scripts can capture the real API or schedule timers; late/duplicate setup or unsupported parameters are refused. Plans still use fixed semantic targets and assertions, not arbitrary scripts or selectors.

### Understand virtual-time evidence

Advancement uses Playwright fast-forward semantics: a due timer fires **at most once per advance**. Intermediate interval callbacks can be skipped. This can observe a five-minute browser auto-lock without a five-minute host sleep, but it does not prove that every intermediate interval callback ran. The real worker deadline remains enforced. The server clock, OS clock, filesystem timestamps and actual user wall-clock session are unchanged.

After advancing time, assert the result through ordinary semantic actions. For sensitive-content locking, a visible “locked” label is insufficient: use `assert_value` for empty input values and/or `assert_count` for removed sensitive text/nodes, as appropriate to the app. A hidden input retaining its secret must not pass merely because the lock screen appeared. These are isolated browser observations, not a native security assessment.

### Understand simulated clipboard evidence

The version-3 path grants no native clipboard permissions and avoids reading/writing the OS/user clipboard. Its default mode is unavailable unless the case declares another mode. `execCommand` copy/cut/paste fallback returns false. Clipboard text lives in a case-owned browser-context memory binding, shared across that case's reloads, frames and popups; it resets when the case/context closes. Writes are bounded to 64,000 characters, with exact assertions up to 2,000. The selected available/unavailable/denied mode belongs to that case. Before candidate navigation, a fail-closed blank-page bootstrap checks the immutable clipboard API/mode marker and native fallback guard; missing isolation blocks the case.

Each version-3 case receives a fresh browser context. Isolated cookies/localStorage/IndexedDB carry between cases within a viewport to preserve the reviewed app-data scenario, while clipboard memory never crosses the case boundary. No original user browser storage or real app data is copied.

Use only synthetic test values from the reviewed case. A copy case can assert the expected text, advance 30 seconds, then assert empty text. An unavailable or denied case can assert the app's visible error through existing semantic assertions. Independent actual Chromium working/broken fixtures passed. The backend-executed protected outer runner passed at desktop/narrow widths while deliberately broken clipboard clearing failed; QA independently inspected its source/data isolation and owned-child cleanup records. This was not a second independent outer-run execution. These checks do not prove a real desktop clipboard or OS permission implementation works.

A transient development refactor omitted the initialization script, so a fixture may have written the synthetic text `SECRET-VALUE` to the native clipboard. No clipboard read or restoration was attempted, and no native permission grant was observed. The previous clipboard content was therefore not known or restored. That attempt is not evidence that isolation held. The fail-closed bootstrap was added afterward; independent inspection and final actual-fixture checks verified the guarded implementation. The intended no-OS-clipboard boundary must not be confused with a claim that every development attempt met it.

Criterion mappings, explicit omissions, immutable observations/receipts and the substantive-evidence QA retry gate remain required. A passing planned case does not cover unrelated criteria automatically. Attribute/focus/minimum-size assertion verbs, configurable viewport widths and other unsupported behaviors remain separate work; testing 320px is still not proof of a specifically required 375px layout.

## Close exhausted work without acceptance

When a run is stopped because its approved limit is exhausted, **Close as not accepted** records a terminal `closed_not_accepted` decision. Review the saved candidate, consumed/effective limits and outstanding QA/coverage/blocker context, then give your local actor name and reason. Active or uncertain work and stale closure identity are refused rather than killed or replayed.

This is not acceptance with exceptions. Missing tests stay missing; QA does not become passed. The closure preserves the original definition, scope, approvals, reports, attempts, evidence, candidate and consumed budgets, and records an immutable decision hash. It cannot enable accepted-version preview/commit actions. The original run cannot resume, receive an extension or record ordinary acceptance after closure, but its clearly labelled history remains available. Closed tasks appear in a separate **Closed without acceptance** group, apart from **Completed** accepted work.

## Retire a stopped run that still has capacity

A run can stop with calls left and no useful way forward, for example after its target source or HEAD changed outside the saved handoff, or when a newer task supersedes it. **Retire run** (under its own disclosure in the task, or `delivery work retire --target … --id … --candidate … --actor … --reason …`) records the same immutable `closed_not_accepted` decision with `trigger: retired`. It is offered only for stopped runs waiting on you (`blocked`, `ready`, `awaiting_scope`, `awaiting_dependencies`) with no in-flight attempt. Running, interrupted and acceptance-pending runs cannot be retired. Retirement uses no role call, adopts no changed files, and cannot be undone; the run then appears as **Retired** in the closed group, and a follow-up draft can be saved from it as with exhausted closure.

If the source was changed or committed outside the factory, you can close the **saved candidate** without adopting the current source. The mismatch remains explicit. Closing does not reset a worktree/index, restore old files, validate the external commit or rewrite historical acceptance.

## Create an explicit linked follow-up

After closure, **Save follow-up task** is a separate action. Review/edit its title, problem and outcome, and identify the actor; the dashboard draft starts at Normal priority, which can be edited in the normal task editor. The draft's provenance points to the exact closure hash, original run/candidate and outstanding context. Repeated requests create one deterministic draft rather than duplicate tasks or overwrite unrelated draft edits. **Open follow-up task** takes you to the saved draft without planning it.

Creating this draft starts no model, installs nothing, changes no source/index and grants no profile/scope/candidate approval. It is a historical pointer, not a snapshot copy, revert or source-adoption action. Open the saved follow-up, review/adopt its normal check profile if needed, and explicitly choose Plan task. That later run follows the usual new scope, finite budget, checks, QA and acceptance decisions against the actually current source. The original exhausted run and its consumed totals remain visible and unchanged; a linked draft is not a hidden reset.

## CLI parity

Inspect the same saved target/run before closing. These terminal decisions require no model/runtime readiness and cannot resume delivery:

```sh
.venv/bin/python bin/delivery work close-unaccepted --target /path/to/project --id feature-1 \
  --candidate '<saved-candidate-from-status>' --actor 'Your Name' \
  --reason 'Closing this exhausted run without accepting its missing evidence.'
.venv/bin/python bin/delivery work create-follow-up --target /path/to/project --id feature-1 \
  --closure-hash '<hash-returned-by-close>' --actor 'Your Name' \
  --fields-file /path/outside/project/follow-up.json
```

The fields file is a JSON object with `title`, `problem`, `outcome` and `priority` (`high`, `normal` or `low`). For example:

```json
{"title":"Verify the remaining timer behavior","problem":"The closed run lacks the required runtime observations.","outcome":"Produce relevant evidence and complete a separately reviewed delivery.","priority":"normal"}
```

Use the exact saved candidate and returned closure hash; do not substitute the current externally changed source fingerprint. Keep this operator input outside product source to avoid introducing an unrelated source change. Follow-up creation saves a draft only; check-profile review, planning and scope approval remain later explicit actions. `bin/delivery work close-unaccepted --help` and `bin/delivery work create-follow-up --help` show the required inputs.

## Verification observed so far

Independent GUI QA passed **26 desktop/narrow assertions**. Independent actual-browser verification passed **five methods plus the targeted negative-case follow-up**. The closure/HTTP/CLI suite passed eight tests and the adapter isolation contracts passed three; the 16 first-run regressions also passed. The protected outer runner passed working desktop/narrow cases and rejected broken clearing, with source/data preservation and owned-child cleanup independently inspected. All **66 local CI check/test commands passed after the test-placement correction**. The [QA report](timed-verification-closure-qa.md) distinguishes test methods, assertions, local commands and verification limits.

## Copyable colleague handoff

> The next follow-up makes two previously missing observations expressible: bounded browser virtual-clock advancement and a per-case simulated clipboard API. It can test a five-minute auto-lock/DOM clearing and a 30-second clipboard clear without changing your OS clock or touching your clipboard. Due timers fire at most once per advance; this is browser/API simulation evidence, not proof about every real-time interval or the native clipboard.
>
> Exhausted stopped work also gets an honest Close as not accepted decision and an optional separate linked follow-up draft. Missing evidence remains missing, the old candidate/history/budget stay recorded, and no new model call starts from closing or saving the draft. This does not waive password-manager security criteria, reset the original 20-call run, adopt manual edits or automatically accept the app.
>
> A development fixture briefly omitted clipboard initialization and may have written the synthetic text `SECRET-VALUE` to the development machine's native clipboard; no read or native permission grant was observed. A fail-closed isolation bootstrap now blocks candidate navigation if the shim/guard is missing. Independent inspection and actual guarded runtime fixtures passed afterward; we did not read or restore the development machine's previous clipboard contents.
>
> Independent working/broken browser checks and 26 desktop/narrow assertions passed. All 66 local CI check/test commands passed after moving adapter-specific tests behind the architecture boundary. Keep the original project and private evidence intact: these changes have not replayed or modified your private pman state.

Record actual runtime/browser observations, fixture-role reports and any other-machine trial separately. Keep real secrets, original app data, native clipboard content, private launch links and raw operator logs out of public evidence. No paid model, real-product mutation, budget increase, push, merge or deployment is included in verification of this slice.
