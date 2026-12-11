# Review: accept the verified quiz with one known storage limitation

Status: proposed, not approved. No product acceptance or extra allowance has been recorded.

## Exact candidate and evidence

Candidate `777c71570c26af2f682739ac7e9fc56e9fd73c2d2580509ea62db7d77ed72d08`. The final real independent QA passed all10effective software criteria. All31unit tests and fresh browser/phone verification passed. QA kept its overall `changes_requested` verdict for one newly reported low finding at `quiz.py:116`. Fourteen product AI steps and four repair rounds are used; no more are requested by this proposal.

## Known limitation to review

Independent QA report digest: `45cf13ea7391ffb93ca3438db6091bead80bb88875148795d8d545100aa8feba`.

Exact recorded finding:

> A custom database can be placed directly in a shared writable sticky directory. The sticky bit restricts removal and renaming of existing entries while allowing other local users to create entries for SQLite sidecars that do not yet exist. Sidecar ownership is checked at startup, so a foreign entry can prevent the quiz from reopening an otherwise valid database. The passing storage tests use private temporary directories and do not cover this configuration. No candidate-bound deferral covers this finding.

Exact blocking statement:

> The shared writable custom storage directory finding remains open and has no candidate-bound reviewed deferral.

A caller can explicitly choose a custom database directly inside a shared writable sticky directory. Another local user can create SQLite sidecar entries there before they exist and prevent the quiz from reopening. This is an availability issue in that custom configuration. The default application-owned data directory is private (`0700`) and the database is private (`0600`); the default storage finding was resolved. The shared writable configuration is not needed for the planned event. The currently hosted test build remains separate and unchanged.

Proposed operating boundary: use the default private storage directory, or another private non-shared directory. Track support for shared writable custom storage as a later hardening task. This decision does not claim that the custom configuration was repaired or that the QA verdict is passing.

## Proposed factory action

Add a narrow explicit operator acceptance review for this exhausted, unchanged candidate. It must show the exact low finding and its blocking statement, current software criteria results, current source/check/phone bindings, operating boundary and attributed reason. The operator must explicitly approve that known limitation and local acceptance. This is a separate human risk decision; it must not overwrite the independent QA report or its verdict.

Allow the action only when every exact effective software criterion has recorded passing evidence, required current machine/phone gates pass, all source findings are low, and the reviewed finding and blocking statement match the frozen candidate/report exactly. Failed criteria, missing evidence, unknown/unreviewed blockers, medium/high/critical findings, tampered records, changed source/runtime or blank actors remain blocking. A historical result never becomes current evidence through this decision. The intended office-projector check remains Pending under its separately approved amendment.

Independently verify these boundaries on disposable fixtures before applying the operator decision. Preserve all original scope, QA, evidence, budget and acceptance records; append the attributed limitation/acceptance receipt. Keep the existing non-exhausted QA-review flow intact. No additional product AI call, source edit, dependency, phone retest, network exposure, deployment, repository publication or paid service is included.

## Decision requested

Approve the documented private-storage operating boundary and this candidate-bound local acceptance with the known low limitation, after the guarded factory action and its independent checks are complete. Alternatively, keep the candidate unaccepted and scope another code repair separately. Preparing this review grants neither acceptance nor new capacity.
