# Dashboard GitHub completion: independent backend QA

Date: 2026-12-22. Scope: `dashboard-github-completion-scope.md`.

## Result

Independent backend checks passed. The final complete 21-method independent suite passed in 56.530 seconds. The owner setup, merge and HTTP suites also passed (19, 10 and 4 methods respectively), making 54 backend/HTTP cases in the final recorded run. All cases use disposable local repositories and scripted provider-shaped responses. No actual GitHub repository was created, published, marked ready or merged by these checks.

Commands executed from the system repository:

```sh
python3 tools/test_github_completion_independent.py -v
python3 tools/test_github_completion_independent.py \
  IndependentCompletionTests.test_merge_remote_accepted_head_preserves_dirty_local_source \
  IndependentCompletionTests.test_changed_publication_binding_refuses_remote_mutation -v
```

The second command was an earlier focused check before the final complete rerun. An earlier development run exposed a test fixture mistake: its existing repository was already public, so setting `private=False` did not create drift. The assertion was corrected to change the value to `True`; the rerun passed. This was not a production defect.

## Observed contracts

| Scope | Independent evidence |
| --- | --- |
| GHC-01 | Private/public creation review matches the recorded effect. Existing public connection discloses observed public visibility before consent. Historical deleted plaintext versions and author/committer emails appear in history review. |
| GHC-02 | Repository ID, visibility and default-branch drift refuse connection before effects. Existing config lock survives refusal. Deleted historical `.env` and symlink paths are rejected. |
| GHC-03 | Lost creation followed by missing lookup keeps inspection required and prevents another create/review. Foreign creation marker refuses attribution. Lost push can reconcile and continue without a second push. Tags and notes prevent treating a repository as empty, both before review and after review. |
| GHC-04 | Draft-ready and merge require different reviews. Empty/injected author emails are rejected. Account, visibility, head and base drift refuse mutation. Pending checks and unknown review state do not become passes. |
| GHC-05 | Lost merge reply remains inspection-only across service reconstruction; explicit reconciliation records the matching result without replay. Wrong observed merge author cannot become success. Offline views perform no provider observations. |
| GHC-06 | Remote merging of the reviewed accepted/published head leaves dirty local source and coordinator state unchanged. Changed publication binding refuses mutation. Local synchronization remains a separate action. |
| GHC-07 | Browser/HTTP evidence is owned by the coordinating agent; this backend report alone does not establish this criterion. |
| GHC-08 | Scope and usage documentation reviewed for the distinctions below. |

## Boundaries

These tests verify coordinator decisions and recorded partial outcomes against controlled adapters. They do not prove live GitHub authentication, permissions, policy enforcement or provider interoperability. HTTP session protections, browser layouts, animation and duplicate-click behavior require the separate controlled HTTP/browser results.

Repository setup requires its accepted clean local snapshot. PR merge instead targets the exact accepted and published remote commit; unrelated dirty local edits stay local and separately block local fast-forward synchronization. Neither merge nor reconciliation implicitly pulls a project.

Historical secret-path filtering and bounded history disclosure are not universal secret-content scanning. Normal merge uses the reviewed head guard; GitHub may advance the base while handling the request. Mark-ready has no atomic expected-head parameter. The UI and usage documentation must retain these limitations and must not present absent hosted checks or reviews as CI/reviewer approval.

## Final integration review

The independent reviewer inspected the final integration changes and the coordinating agent's actual 320 px browser screenshot. This caught a next-action defect that the initial 66 passing browser assertions had missed: after normal merge and local fast-forward, the summary incorrectly requested repository setup again. The cause was treating a visible historical-candidate error panel as evidence that repository setup was required.

The repair hides setup for an already recorded publication or historical acceptance, and requests setup only when setup is actually available and no PR is recorded. New browser assertions explicitly require that the post-update/reload view hides setup, does not say “Set up the repository first”, and keeps the local-update action. This illustrates why the initial passing browser count alone did not establish correct next-action semantics.

The reviewer also inspected the config-lock ownership repair and its new regression. After successful config replacement, cleanup no longer deletes a new lock created by another Git operation. Failure cleanup checks the original device/inode before removing its own lock. The final 19-method owner setup suite passed in 33.188 seconds after this change and the interrupted-setup recovery checks.

The coordinating agent's repaired merge-only browser rerun recorded **29 passing assertions and no JavaScript errors** at 1440 px and 320 px. The reviewed test performs actual loopback HTTP actions and an actual disposable Git merge/fast-forward, with scripted GitHub adapters. Its new post-update/reload assertions passed: repository setup stays hidden, the incorrect setup instruction is absent, and the next action stays in the GitHub update flow. These are owner-produced browser results reviewed by independent QA, not independently executed browser evidence.

## Interrupted setup recovery

The final local-only “Start a new setup review” recovery was independently reviewed. It requires an operator name and an unchecked acknowledgment that any published repository/history remains on GitHub. It refuses changed config/remotes and closes local authority without contacting GitHub, deleting remote data or replaying effects. Hash-addressed archives preserve original reviews and intent phases.

During review, independent QA found that the first implementation allowed reconciliation of a closed intent to restore its old execution authority. The repair refuses closed-intent reconciliation before any provider observation. Independent QA then executed both targeted owner regressions:

```sh
python3 tools/test_github_setup.py \
  SetupTests.test_explicit_local_close_keeps_uncertain_history_and_requires_fresh_review \
  SetupTests.test_closed_intent_cannot_be_reopened_by_reconciliation -v
```

Both passed in 4.481 seconds: close performs no provider lookup, preserves archived evidence, requires a fresh review hash, and neither reconciliation nor execution can reopen the old hash.

## Final owner integration evidence

The coordinating agent's final complete browser artifact records **76 passing assertions**, and its separate keyboard artifact records **6 passing assertions**. Both report zero JavaScript errors. Independent QA inspected those JSON results and the final narrow navigation/copy changes; these remain owner-executed browser checks, separate from the independent 21-method backend suite and two independently executed recovery regressions above.

The full run includes 1440 px and 320 px setup, public existing-empty connection, separate ready/normal merge, real disposable local fast-forward, reload without replay, corrected post-update guidance, and interrupted-setup recovery. The keyboard checks cover the native controls and explicit review/consent path. Final owner logs also record 43 existing handoff/readiness/ledger regression checks passing, in addition to the 54 new backend/HTTP cases.

The final job-notice navigation sends setup/publication actions to Share changes, synchronization actions to Local update, and PR actions to PR & feedback. The merged receipt describes separate merge/local-update receipts instead of repeating an obsolete next instruction after update.

After restarting the idle main dashboard, the owner recorded four projects loaded, new assets served, no page errors, unchanged project registry, and all 14 recorded real state hashes unchanged. This is launch/isolation evidence, not a new real-project delivery or live-provider test. No actual external repository/provider effects were performed by this implementation slice.

Final status: no outstanding defect from this scoped independent review. The live-provider and atomicity limitations above remain explicit.
