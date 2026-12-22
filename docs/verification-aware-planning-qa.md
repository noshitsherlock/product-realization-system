# Verification-aware planning: independent QA

Date: 2026-12-22. Status: bounded independent backend checks passed; owner HTTP/browser integration results reviewed.

## Approved boundaries

New real-run planning receives a versioned verification map before scope approval. Legacy proposals, their hashes and their existing approval behavior remain unchanged. A planned method is not passing evidence. Explicit manual/device checks may be deferred until the relevant stage; an unsupported or unresolved automated verification route cannot silently become an executable promise.

Capacity is advisory. It must include charged attempts and the effective approved allowance, identify minimum remaining roles including any browser planner, and distinguish optional repair assumptions. It must not extend/refund calls, reserve spending or infer future success.

All independent checks use disposable repositories and fake role executors. No actual provider calls, real product changes, publication or deployment are authorized by this QA slice.

## Bounded independent checks

- Exact acceptance-criterion coverage: no omitted, extra or duplicate criterion mappings; supported method and concrete observable assertion required.
- Server-side approval refusal for an invalid map or unresolved automated prerequisite, while preserving the exact saved scope and request-changes path.
- Explicit deferred manual checks remain visible and approvable as plans, without a completion/evidence claim.
- Source review is labeled as source review; it cannot represent runtime proof or a passing check.
- Capacity distinguishes used/effective/remaining calls, minimum next roles and optional repair assumptions without mutating authority.
- New-run opt-in covers actual creation paths; legacy proposal/hash/approval behavior remains stable and is not retroactively blocked.
- Owner HTTP/browser artifacts will be reviewed separately and labeled as owner-executed evidence.

## Results

Independent backend suite: **21 tests passed in 3.603 seconds**.

```sh
python3 tools/test_verification_planning_independent.py -v
```

The suite uses its own role-executor wrapper to construct exact candidate/definition/capability-bound maps, then exercises the production coordinator and read-only planning service against disposable Git repositories. Approval and revision tests use scripted roles; they do not establish actual model quality or real-product correctness.

| Acceptance area | Observed independent result |
| --- | --- |
| VAP-01 / VAP-06 | Missing, invented and duplicate criterion mappings refuse. Blank assertions/prerequisites, fabricated or incompatible capabilities, invalid/duplicate indexes and binding drift refuse. |
| VAP-02 / VAP-03 | Deferred manual/device rows remain explicitly manual and may be approved without producing observations/check results. Source review describes static inspection and does not become runtime evidence or a passed row. |
| VAP-04 | Used calls, effective approved allowance and remaining capacity are reflected without state changes. Low allowance stays advisory. Browser route counts four minimum remaining roles, and scope revision remains charged. |
| VAP-05 | Legacy direct-run proposal has no new definition/map field, retains its original scope-hash formula and completes its original approval path. New opt-in records v1 and a strict schema. Its planner prompt uses only the project-specific trusted catalog; the broad legacy capability hint remains only in legacy prompts. |
| VAP-06 | Structurally unknown method or missing plan field consumes the one attempted planner call and blocks without automatic retry. Semantically unmapped proposals remain awaiting scope, allow explicit revision and reject server approval without modifying state. A corrected revision gets a new scope hash. |
| VAP-07 | Known byte-identical managed browser recipe exposes planning capabilities; changing its recipe removes support and invalidates the plan. HTTP/browser and creation-path integration are covered by separately reviewed owner evidence below. |

Early independent code review identified use of the original allowance instead of effective approved extensions and omission of deferred manual follow-up uncertainty. Both were corrected before the final suite. No outstanding backend defect was found in the bounded checks.

During test development, the independent executor initially overrode the wrong fixture method and the legacy expected hash used an incorrect key. These test-harness mistakes were corrected before the passing run; they were not product defects.


## Final integration evidence (owner-executed)

Independent QA reviewed the final root integration diffs, the actual 320 px manual-review screenshot, and the final browser JSON artifact. The owner browser run records **49 passing assertions and no JavaScript errors** through actual loopback HTTP/Chromium at 1440 px and 320 px. It covers explicit manual responsibilities, unsupported/unresolved-plan approval refusal after polling, an attributed revision with exactly one additional charged planner call, fresh scope/history preservation, honest legacy display, stable review drafts/focus, no source/state changes merely from review, and advisory low allowance.

The final UI places the per-criterion verification plan before approval, removes the redundant criterion list only when exact coverage is valid, keeps the full list for gaps/legacy review, and shows a concise allowance explanation with detailed assumptions available. “Change this plan” opens the existing scope-revision path. The current approval hash and server-side guard remain authoritative.

The owner HTTP suite records **6 tests passing**, covering direct approval refusal before engineering, session/Origin enforcement, new task and first-project opt-in, preservation of previously frozen legacy task definitions, and the explicit CLI opt-in/legacy default. These are owner-executed results, distinct from the independent 21-case suite above.

Independent QA additionally extended the existing trusted-browser test with a parent-directory symlink case and executed that focused test: **1 passed in 0.164 seconds**. Identical recipe/manifest bytes reached through a symlinked `delivery-starter` directory expose no browser capability, and the old map refuses approval. The independent suite remains 21 methods; this focused rerun does not add another method to its count.

The coordinator also reported 44 existing task/setup/scope-revision regressions and 50 legacy coordinator checks passing, with CI coverage/validation and diff checks complete. These supporting owner results do not replace the independently observed planning contracts.

## Limits and final finding

No outstanding defect remains from the scoped independent review. This verifies planning-contract enforcement and the reviewed UI path with controlled roles, not the quality of arbitrary future model plans. An observable assertion is required to be nonblank and explicitly stated; the system does not prove that every natural-language assertion is sufficient for its criterion. Independent QA and actual evidence remain later gates.

A trusted browser recipe identifies a supported route, not installed dependencies/toolkit, physical phone/projector access, native OS proof or eventual passing observations. Manual deferral is visible planning, not waived acceptance. Capacity remains an estimate; failed attempts, repairs and later evidence reviews can need further explicitly reviewed allowance. No actual provider, product, remote, publication or deployment effects occurred in these tests.

Owner runtime handoff: the normal dashboard was restarted only while idle. Its four-project registry and all fourteen real product run-state hashes stayed unchanged. A fresh local browser loaded the new planning script and stylesheet without JavaScript errors. Protected records: `real-state-before-dashboard-restart.json` and `real-state-after-dashboard-restart.json` under the planning preflight directory. This is a local runtime check, not a live-provider planning run.
