# Hosted test deployment evidence

A request to host an existing candidate authorizes preparing the concrete deployment. Preserve the existing run, candidate, evidence and unused role allowance. A separately adapted cloud build is a new test candidate; it does not retroactively pass the original task or its physical checks.

## Prepare a reviewable build

Record the base candidate, isolated source location, changed-file hashes, cloud project and dedicated storage resource. Confirm the current plan and resource cost before creating services. Keep credentials outside uploaded source and Git; pass secrets through supported environment-variable input, never process arguments or recorded output. Never reuse another product's database.

Use current provider documentation. A process-local database or writable temporary directory is not durable multi-instance storage. Preserve the existing local startup and health interfaces when adapting a product for hosting.

## Verify the deployed system

Record each check as passed, failed or not run, with its actual command and artifact:

- Public participant URL opens without a provider account; canonical HTTPS link and decoded QR agree.
- Host-only operations require application authentication; cookie security, origin checks, session rotation and denied anonymous operations work at the actual public URL.
- A fresh database client and an independent process recover the round, identities and submitted state from the dedicated remote store.
- The declared participant capacity holds at the boundary, including concurrent attempts for the last available place. This checks enrollment correctness; it is not evidence of full concurrent browser load or projector readability.
- Real browser checks cover the hosted controls, keyboard behavior and narrow/wide layouts. Record browser/runtime failures and any actual fallback used.
- All owned synthetic test records are removed or reset before handoff; report the resulting event state. Do not remove unrelated or real user records.

A successful build, health endpoint or local test suite alone does not establish these results. Distinguish the deployment URL that was tested from the canonical domain; if promotion rebuilds the artifact, repeat applicable checks.

## Refine an event that already exists

Once users can join a hosted event, visual verification must use owned temporary local storage or an explicitly isolated test event. Do not sign into the live host or reset its roster to take screenshots: host login can revoke a real organizer session, and reset destroys event records. State fixtures may support visual layout checks, but label them simulated and verify actual round transitions separately on owned data. Keep production checks read-only and preserve the existing database, environment and host code during a static refinement.

Create a new source manifest and handoff for each deployed refinement rather than overwriting the prior evidence archive. Verify the changed presentation at shipped sizes, including progress accuracy, focus preservation, reduced motion and polling stability. Physical phone/projector reports remain separate from screenshots and source checks.

## Hand off a usable event

Provide participant and host URLs, a private way to retrieve the host code, expected first actions, data persistence/reset behavior, capacity tested, and any unverified physical observations. Do not put a host code into a shareable participant link. Keep office/projector observations visibly pending until actually reported.

Record the deployed artifact, time, target, resource identifiers and rollback/redeploy instructions. Keep deployment source outside ephemeral build output and provide a reviewable source archive or patch. A deployment is not a source commit, factory acceptance or permission to publish a repository.

## Factory automation gap

The current manual isolated deployment procedure does not provide a dashboard deployment action or a post-acceptance event-retest lifecycle. This gap remains open. Observable completion: the dashboard prepares a candidate-bound deployment review; explicit execution records the exact deployed artifact and storage identity; reports show technical checks and physical event checks separately; retesting appends evidence without rewriting original acceptance or consuming an unrelated paused run's allowance.


### Adding results views after a real event

Treat a completed event as user data, not a disposable verification fixture. Before changing its hosted application, take a private read-only snapshot of the current event and business records; exclude sessions, recovery credentials and tokens. Keep it outside source and publication archives. Confirm the current deployment still matches the expected artifact before replacing it.

Build host-only result endpoints as reads of stored matching assignments. Verify authorization, pre-reveal privacy, malformed-data handling and unchanged business rows using owned synthetic fixtures. A test host login against production may rotate the organizer session, so authenticated browser QA must use isolated data. After deployment, check unauthenticated access and compare every event/business record with the snapshot using SELECT-only access. Never reset a real round to prove a result view works.

Jul-quiz scoreboard evidence: 19 completed participants persisted as eight pairs and one trio. The slice adds current-round inspection, not historical round retention. Acceptance for a future archive: replacing a round leaves the prior roster, answers and saved groups retrievable by an authorized host, without exposing participant/session credentials. The subsequent named-quiz archive slice implements this product capability with immutable, host-only snapshots; preservation checks still need to be executed explicitly for each deployment.


### Verifying a named results archive

A durable saved result needs more than a copy of participant answer indexes: freeze the question text and options, recorded groups and scores in the same authenticated transaction. Bind the save to the round actually displayed by the operator. Make repeated save requests return the existing immutable copy so a lost response cannot silently duplicate or overwrite it. Resetting the live round must not delete saved copies.

Use a disposable local event to verify save → process restart → replace round → reopen saved results, including a changed question catalog. Check that the host-only list stays reachable before a new round finishes, that revoked/guest sessions cannot read names or answers, and that stale saves fail without writes. Do not create the first real event archive as a smoke test: the operator names and saves their real quiz through the finished UI. A results archive in the same database is not an external backup, a public sharing link or a retention/deletion policy.


### Independent organizers in one hosted application

When a user asks to give another organizer a host key, a second key to the same event is not isolation. Freeze the existing event, all archives and session fingerprints before introducing organizer spaces. Bind every read/write and storage namespace to the validated request path; a space ID is routing data, not authorization. Keep host and participant cookie names and paths distinct so simultaneous organizers in one browser cannot replace one another's sessions. Do not silently fall back to the original space when a requested space is unknown.

Use synthetic root and two child spaces to test the full lifecycle, not only login: join, submit, reveal, save, reset and reopen. Cross-use each host/guest credential against the other space's APIs, including saved results and organizer administration, and verify all protected rows remain unchanged. Check every rendered link, static asset, QR and fetch URL stays within its space. Creation must initialize isolated storage before committing its registry entry and expose a high-entropy host code only in its successful creation response; lists and URLs must not contain codes or hashes. Test creation failure rollback and simultaneous same-browser sessions.

The Jul-quiz implementation uses an additive registry and a closed mapping of validated per-space table identifiers, retaining the original tables. The operator creates the first real friend space through the finished host UI. Deployment smoke checks use unauthenticated requests and SELECT-only preservation comparisons; they do not provision real spaces or log in as the live host. This procedure is manual verification, not an automatic multi-tenant deployment gate.
