# Jul-quiz final software follow-up

Status: approved by the operator on 11 December 2026. The original proposed scope and actual approval are preserved in protected operator-preflight records. Exact reviewed capacity is14 cumulative AI steps and4 repair rounds; execution permits only one engineer repair and one independent QA review. Product acceptance remains separate and conditional on current passing evidence.

## Current evidence

Candidate `0b2016b935dd49644a553a3cf74c32f6d3d689734a8ae2dee0bf3551ea566f35`, original run `first-feature`: real independent QA passed 9 of 10 software criteria. It requested an organiser-approved palette reference, concurrency proof for final answers/progress at100 participants, and resolution of one low local-storage-permissions finding. Current allowance is12 of 12 AI steps and3 of 3 repair rounds. The intended office projector remains Pending separately.

## Exact proposed work

1. Treat the following incumbent Forefront-inspired palette as the organiser-approved visual reference. Scope approval approves these actual colours for the quiz; it does not assert official brand certification. Verify the app against this reference at1440px with its readable QR/link/counts.

| Role | Colour |
| --- | --- |
| Plum surface | `#35152b` |
| Mulberry accent | `#7f2656` |
| Cream text/surfaces | `#fcf3e7` |
| Pink accent | `#f7afc9` |
| Gold accent | `#f9cc69` |

2. Harden local storage creation/ownership checks in `quiz.py` so app-owned storage directories are owner-only (`0700`) and SQLite database files are owner-only (`0600`). Preserve all saved records. Do not chmod unrelated existing parent directories or follow an unsafe replacement link. Cover existing databases and new-file creation without an initially world-readable window.
3. Add bounded real loopback HTTP tests under `tests/` for100 participants, concurrent last submissions and simultaneous progress reads, exactly one completed reveal, correct counts, no duplicate/omitted group membership, and state retained after restart. Record actual command results and timing; do not claim a100-phone event or intended-distance projector proof.
4. Rerun the existing frozen checks and trusted verification for the resulting candidate. Show any changed-source evidence requirements before continuing; historical phone/software observations stay attributed and are not silently relabeled as proof of the new version.
5. Request one new independent QA review of all effective software criteria. Local acceptance remains separate and conditional on all software and required current evidence passing. The office check stays Pending.

Only `quiz.py`, focused tests and README may change in the product. No theme redesign, question/matching change, new network exposure, deployment, repository publication or paid service is included. The currently hosted test build remains separate.

## Proposed allowance

At most two additional product AI steps: one engineer repair and one independent QA review. Cumulative limit12→14; repair limit3→4 for this single bounded repair. No automatic additional repair round, retry allowance, historical refund or budget reset. Preparing this proposal spends no product step and grants no extension. Exact coordinator review/extension bindings must be prepared and explicitly approved before execution.

## Observable completion

Owner-only storage tests pass without data loss or unrelated directory changes; real100-person HTTP concurrency/reveal/poll checks pass; the approved palette reference is visible to QA; all effective software criteria pass on the current candidate before local acceptance. Prior reports, original scope, amendment, acceptance history and spent capacity remain preserved. A new failure stops for its own review.


## Implementation progress

The approved coordinator engineer step completed at cumulative step 13 and repair round 4. Only `quiz.py`, the two focused test files and README changed. The frozen compile, unit and smoke checks passed; the unit suite now contains 31 passing tests, including private storage and the 100-participant concurrent completion/restart case. The five current CSS palette values match the approved reference.

Fresh current-candidate browser verification passed. The previous amendment is preserved as historical and a new explicit amendment defers only the projector on the repaired candidate. The earlier phone observation belongs to the old source; the final QA step remains reserved until the current phone proof is valid. The currently hosted test build remains unchanged.


## Final bounded follow-up result

The repaired candidate passed all10effective software criteria and all31unit tests. Fresh current-candidate browser proof and the user's new phone observation were captured; the temporary preview stopped cleanly. The reserved final QA step was used, bringing the totals to14/14AIsteps and4/4repairrounds.

QA resolved the default storage issue but kept `changes_requested` for one new low availability finding involving an explicitly chosen custom database in a shared writable sticky directory. No local acceptance, extra allowance, new source edit or hosted-build update was recorded. The office projector remains Pending separately. A [candidate-bound known-limitation review](jul-quiz-low-storage-limitation-review.md) is prepared for the operator; it is not approved or implemented by this record.
