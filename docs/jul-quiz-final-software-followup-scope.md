# Jul-quiz final software follow-up

Status: proposed, not approved. The completed factory slice used the original final QA allowance and honestly stopped on remaining software findings. It did not accept the product or increase its allowance.

## Current evidence

Candidate `0b2016b935dd49644a553a3cf74c32f6d3d689734a8ae2dee0bf3551ea566f35`, original run `first-feature`: real independent QA passed9of10softwarecriteria. It requested an organiser-approved palette reference, concurrency proof for final answers/progress at100participants, and resolution of one low local-storage-permissions finding. Current allowance is12of12AIsteps and3of3repairrounds. The intended office projector remains Pending separately.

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
3. Add bounded real loopback HTTP tests under `tests/` for100participants, concurrent last submissions and simultaneous progress reads, exactly one completed reveal, correct counts, no duplicate/omitted group membership, and state retained after restart. Record actual command results and timing; do not claim a100-phone event or intended-distance projector proof.
4. Rerun the existing frozen checks and trusted verification for the resulting candidate. Show any changed-source evidence requirements before continuing; historical phone/software observations stay attributed and are not silently relabeled as proof of the new version.
5. Request one new independent QA review of all effective software criteria. Local acceptance remains separate and conditional on all software and required current evidence passing. The office check stays Pending.

Only `quiz.py`, focused tests and README may change in the product. No theme redesign, question/matching change, new network exposure, deployment, repository publication or paid service is included. The currently hosted test build remains separate.

## Proposed allowance

At most two additional product AI steps: one engineer repair and one independent QA review. Cumulative limit12→14; repair limit3→4 for this single bounded repair. No automatic additional repair round, retry allowance, historical refund or budget reset. Preparing this proposal spends no product step and grants no extension. Exact coordinator review/extension bindings must be prepared and explicitly approved before execution.

## Observable completion

Owner-only storage tests pass without data loss or unrelated directory changes; real100-person HTTP concurrency/reveal/poll checks pass; the approved palette reference is visible to QA; all effective software criteria pass on the current candidate before local acceptance. Prior reports, original scope, amendment, acceptance history and spent capacity remain preserved. A new failure stops for its own review.
