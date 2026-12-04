# Independent integration review: PR 26

The review covered the PR-specific retirement, browser-plan and observation changes, then checked the aligned dashboard against the newer GitHub handoff, sync, progress and historical-source behavior. Verification used disposable projects, synthetic role reports and the actual local dashboard. No real product was retired, modified or verified; no native helper, live model or GitHub mutation was started by this QA.

## Findings resolved during alignment

- Saved browser plans were being revalidated with the **new-generation** schema and timing-authoring rule. That falsely reported valid saved v1/v2 plans and previously valid timed v3 plans as failed. The saved reader now retains its frozen runtime contract; new planning still enforces the stricter authoring rules. Invalid frozen runtime actions remain blocked.
- The new Retire CLI action was missing from the model-free dispatch set. Alignment adds it and a CLI regression, so retirement does not initialize an AI runtime.
- The consumed-failure reader could count stray or malformed records as an actual prior failure, or fail on non-object JSON. It now checks proof identity/digest, consumed marker identity/candidate, a positive QA-attempt reference and failed report/hash before counting it.
- The browser runner labelled every case failed when a later case failed. Per-case status now distinguishes an actual pass in both viewports, an actual failed assertion and incomplete/not-run observations. Global source-integrity or cleanup failure blocks otherwise passing case evidence; the overall failed report remains failed.
- The compact header could replace historical accepted status with a generic accepted label, show a working icon for unconfirmed saved execution, and replace a specific backend owner with “Your move”. Alignment preserves those distinctions without replacing the compact layout.

The shared nonaccepting closure implementation already refused retirement while host verification was reserved or running. This was verified independently rather than changed speculatively. Retirement retains the exact saved candidate and evidence even after local source drift and cannot reopen or accept the result.

## Executable independent checks

`tools/test_pr26_independent.py` passed **nine independent tests**. Coverage includes saved-plan compatibility, invalid-runtime rejection, valid and malformed consumed-failure records, reserved/running host-verification retirement guards, immutable unaccepted evidence after drift, per-case browser outcomes and global evidence trust limits.

The partial-coverage change was traced through the reviewed-plan mapping and QA evidence checkpoint. Partial coverage is labelled partial, not declared/full coverage, and cannot satisfy the retry gate for a previously blocked criterion merely by changing its explanatory text. Coverage declarations remain separate from the independent QA report; this change adds no automatic passing evidence or acceptance authority.

## Bounded actual UI smoke

An owned headless Chromium session exercised the aligned dashboard at **1440×1000** and **320×900**. It recorded **22 passing observations** with zero browser runtime errors:

- A genuinely stopped disposable run was explicitly retired. It remained unaccepted, spent no additional role call, and preserved source and original evidence.
- The failed-plan UI makes a new plan the primary recommendation and retains a quiet, explicit retry of the same approved runtime plan. That retry is model-free; it is not a disabled action. Nothing dispatches automatically. Sending a failure to QA remains a separate explicit budgeted action.
- An unconfirmed saved running state shows inspection, has no working spinner and offers no Retire control.
- Historical accepted work retains its historical header. A specific nonstandard backend owner is preserved.
- GitHub handoff, sync, project navigation and all three handoff-progress components remain present after alignment. A focused DOM check confirmed neutral publication progress without a recovery invitation.
- Retired, failed-plan, unconfirmed and historical layouts had no horizontal page overflow.

The failed-browser view was scripted for the UI test; no browser verification plan was executed by that fixture. The retirement itself used the real coordinator path. One initial harness assertion expected the explicit runtime retry to be disabled; after the coordinating agent clarified the intended primary/secondary policy, the test continued from saved state and verified that policy without retiring the fixture again. This clarification was not treated as an implementation defect.

Private scripts, screenshots and protection results are retained under the operator's `pr-26-integration/qa` evidence directory. The narrow historical-source screenshot was visually inspected. The previously approved local Playwright/Chromium fallback was used; no browser or dependency download was required.

## Cleanup and merge limits

The owned dashboard and Chromium contexts were closed and all disposable repositories were cleaned up. All four fixture sources and original evidence digests matched their baselines. Only the deliberately retired fixture changed lifecycle status, to `closed_not_accepted`; no acceptance was created.

The coordinating agent owns repository-wide CI, policy conformance, PR alignment and merging. Its first complete CI run exposed a worktree-location containment-fixture issue and existing literal repository identities in test data. The worktree was moved out of `.git`, test identities were moved into fixture data and the required CI registrations were repaired without relaxing production identity checks. Final repository-wide results are separate evidence and must pass before merge. This independent report does not claim a hosted CI result, PR merge or release.


## Coordinating integration checks

The branch was aligned with `main` through the live-handoff fix. Conflict resolution preserved the compact queue/stage tracker plus existing GitHub publication, local sync, live progress and newest-first completed history. Retirement was added to the model-free CLI route; saved browser plans retain their reviewed runtime contract; consumed-failure guidance validates marker/proof identity; and actual per-case browser outcomes remain distinct from the overall failed report.

The repository CI now directly runs all 73 tools checks/tests, including the newer GitHub/sync/progress and independent integration suites, and includes the fresh native adapter contracts and eleven architecture decisions. Synthetic GitHub URL identity data moved to the existing fixtures seam. Concrete adapter contract imports have explicit named test exemptions; production containment rules were not relaxed. Scanner dependency exclusions now use repository-relative paths, so a checkout beneath an ancestor `.git` folder cannot accidentally evade scanning; an executable regression covers this case.

The 88-command local gate exercised every declared command using the provisioned validation environment (dependency health checked locally; hosted CI performs its declared install). Fixture import and checkout-location failures were corrected and the affected suites rerun: 29 sync/progress/integration contracts plus all containment/identity adversarial checks passed. Other targeted review suites passed 67 tests with one environment-dependent browser-runtime skip. Python compilation, JavaScript syntax and diff-whitespace checks passed. Raw initial/final logs remain private under the coordinating repository's `.git/operator-preflight/pr-26-integration/`. Consult the PR's hosted CI for the exact published head result; this document does not infer a hosted pass before it occurs.

### Hosted CI portability correction

The first hosted run failed the sync-independent suite because its shared disposable repository inherited the machine’s default Git branch. Reproduced locally by setting `init.defaultBranch=master`. The fixture now initializes `main` explicitly, matching its declared forge metadata and fetched ref; production ref checks are unchanged. All 25 independent GitHub handoff/sync tests passed with `init.defaultBranch=master` before the next hosted run.
