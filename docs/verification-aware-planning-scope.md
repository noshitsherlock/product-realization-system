# Verification-aware planning before scope approval

Date: 2026-12-22. Status: the user approved the recommended planning follow-up: show how criteria can be verified, expose manual/device/prerequisite work early, and make the remaining AI allowance understandable. This authorizes implementation and controlled tests, not a new provider execution, product change, allowance increase or remote mutation.

## Problem and intended result

The Factory Tally rehearsal repeatedly needed scope corrections because proposed runtime requirements exceeded the available browser observations. Later QA calls discovered missing source/activation proof, and a seven-call allowance could be exhausted while verification was still incomplete. The factory should expose these likely verification steps before engineering approval instead of presenting a plausible-sounding plan as proof that the whole journey is automated.

On a newly planned run, the scope review must answer: **What will establish each criterion? What needs a person, device or setup? How does that route fit the remaining approved allowance?** Keep the existing Review desk and **Do this next** flow. Scope, criteria, plan and allowance assumptions remain visible in the same decision; **Request changes** remains the explicit way to steer an unapproved proposal.

## New versioned proposal contract

Add a versioned verification-planning contract by default for new real dashboard runs created through supported factory entry points. Frozen already-reserved task definitions remain unchanged. Direct coordinator callers preserve their legacy default and may explicitly opt in; the CLI exposes `--verification-planning` on `work start` rather than silently changing existing automation. Bind that choice to the run definition and generated scope identity. A contract-bearing proposal associates every exact acceptance criterion with an observable verification approach, expected observation and prerequisites or human/device involvement. An approach can use current frozen checks, browser observations, source review, an existing supported host route, or explicitly pending manual/device work. Unsupported or unmapped work must remain visibly named, not silently dropped or labeled automated.

The contract describes a proposed approach. A model-declared method or capability is not execution evidence. Read-only host capability facts must be distinguished from model declarations, and neither can prove the app meets a criterion. A source-review approach does not become a browser/device observation merely because it is easier to produce. Structurally invalid replies follow the existing bounded planning-failure/retry rules and retain any charged attempt; an honest unsupported/manual declaration is not itself a malformed reply.

Keep text and row collections bounded and explain incomplete/unavailable mappings without silently inventing or weakening a criterion. Unresolved, missing or unsupported mapping facts keep approval unavailable in the new contract, while retaining the proposal and its issues for revision. The existing **Request changes → Request revised scope** route must be obvious where the user needs a different verification approach. A visibly pending manual/device requirement may remain in an explicitly approved scope; approval does not mark that observation passed or authorize an unavailable verification capability.

Legacy saved runs/proposals keep their original definitions, bytes, scope hashes and approval identities. Do not backfill invented historical plans, invalidate old approvals or introduce a new approval blocker merely because an older proposal lacks this contract. A new task can use the new contract without migrating the older run.

## Allowance advisory

Show the run's actual consumed calls, current approved cumulative limit and remaining allowance alongside a transparent route breakdown. Separate minimum coordinator work from verification-related planning/review and an optional repair assumption. Frozen checks, opening the review and executing a configured verifier do not each consume a model call; explicit model planning, engineering and independent QA do.

For example, the observed ordinary browser route may still need engineering, an initial QA, browser planning and another QA: four calls after scope approval, before optional revisions/repairs. The minimum engineer-plus-QA pair alone must not be described as the entire browser journey. A repair commonly adds engineering and QA; another scope revision or genuinely new evidence review can add calls. Describe assumptions and uncertainty rather than guaranteeing a completion estimate or sufficient remaining budget.

This advisory neither raises limits nor transfers unused capacity between runs. It is not a new paid-service budget, spending permission, automatic extension or a replacement for the existing exhausted-run guard. A shortfall should explain the likely route and available review/change choices without silently widening scope, weakening criteria or treating a warning as a new hard approval policy.

## Authority and implementation boundaries

- Preserve exact existing acceptance criteria, frozen check commands/network policy, source boundaries, role accounting, repairs, independent QA and candidate acceptance authority.
- A planning row does not prepare/register/run a recipe, install a dependency/browser, launch a helper, obtain credentials, enable networking or fill a human observation.
- Scope revision retains the run's selected contract and uses the existing explicit, charged planning request. Changed proposal/plan facts require the new exact scope review; an old approval cannot authorize the revision.
- Unsupported capabilities need an honest existing recovery/manual path or a separately scoped capability change. Do not imply generalized automatic verification of arbitrary native, mobile, deployment or physical-event behavior.
- No live provider call, product source edit, external API mutation or new account is needed for implementation verification. Use disposable runs, controlled role replies and actual local HTTP/browser interactions.

## Observable acceptance conditions

| ID | Condition |
| --- | --- |
| VAP-01 | A new contract-bearing proposal presents a criterion-by-criterion verification approach, expected observation, prerequisites and manual/device responsibility, preserving every exact criterion and distinguishing supported, pending and unsupported/unmapped facts. |
| VAP-02 | The scope review exposes this information before engineering approval at desktop and 320px. Missing/unsupported/unresolved mapping issues retain the proposal but block new-contract approval with **Request changes** reachable. A valid explicit manual/device plan can be approved while its observation stays visibly pending; it is never presented as passed or waived. |
| VAP-03 | Read-only capability facts and proposed methods are labeled as planning context, separate from actual receipts/checks/QA. Approval or page reads do not create evidence, register or run a helper, install anything, obtain access or start another model request. |
| VAP-04 | The allowance view uses actual used/current/remaining totals and a bounded baseline/minimum/verification/optional-repair breakdown with assumptions and uncertainty. Browser-route overhead is not hidden. Shortfall remains advisory; approved limits, spent calls and existing exhaustion guards stay unchanged. |
| VAP-05 | Legacy saved proposal bytes, hashes, definitions and approval outcomes remain unchanged; missing new metadata does not retroactively block those users. New dashboard first-project, saved-task and supported feedback-task entry points select the versioned contract consistently, while frozen existing definitions and legacy direct/CLI callers preserve their contract unless explicitly opted in. |
| VAP-06 | Exact-criterion association, structural validation, unsupported/manual declarations and explicit scope revision are exercised. Invalid output retains existing accounting/refusal behavior; no silent criterion drop, fake capability, automatic retry or budget increase occurs. |
| VAP-07 | Independent backend checks and actual HTTP/browser tests cover new/legacy views, revision/drift, manual/prerequisite/unsupported rows, low-allowance advice, polling/edit/consent stability and narrow keyboard/layout behavior, without live provider/product/remote effects. |
| VAP-08 | README, tester quickstart, PRODUCT and feedback/usage docs explain the early review and its limits, report actual test evidence and distinguish declared verification feasibility from executed proof or universal unattended delivery. |

## Evidence and completion

Record the actual schema/contract choice, tested new/legacy entry points, generated scope identities, advisory arithmetic and refusal/revision behavior. Report independent backend and browser observations separately from synthetic role content. Update [product feedback](product-feedback.md) with concrete reusable improvements and any remaining gap; documentation alone cannot close planner feasibility.

This slice does not implement a generalized browser-plan editor, new verification capabilities, completed-provider-report adoption, autonomous allowance management, repository release policy or deployment. The final handoff must state which early planning decisions are now executable and which still require an explicit later human/device/capability review.


## Observed implementation result

The completed controlled checks passed 35 new backend/HTTP tests (eight owner, 21 independent including unsafe parent-directory refusal, and six HTTP), 94 existing regressions (50 coordinator and 44 integration), and 49 actual local HTTP/Chromium assertions across 1440px and 320px with no JavaScript errors. They exercise explicit manual-pending approval without proof, unresolved/missing mapping revision, legacy hash/approval preservation, capacity advice, capability/context/index drift, charged structural failures and field/focus stability through polling. Valid mappings show one criterion list; gaps retain the original criteria and issues. The allowance view leads with used/current/remaining totals and a minimum/optional-repair scenario, with full arithmetic under Details.

CI coverage recognized all 129 guarded test/check files, repository validation passed 44 checks and diff checks were clean. No real provider call, product edit or external-service effect was performed. See [independent QA](verification-aware-planning-qa.md) for executable observations and limitations. Preapproval allowance information remains advisory; an actual preapproval adjustment interface and generic manual-evidence recorder/setup remain separate work. The slice exposes an early criterion/capability/prerequisite review; it does not prove that every later full plan fits its bounds or that all manual/physical proof is automated.
