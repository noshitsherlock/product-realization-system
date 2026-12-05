# Project delivery and post-update history verification

Verified against the [authorized scope](project-github-handoff-scope.md). Product lead recorded the scope; engineering implemented the historical-receipt repair and project desk; independent QA reproduced the original bug and exercised the backend, protected HTTP endpoint and actual browser.

## The reported update

Read-only inspection of the reported product found a clean merged HEAD and a valid completed fast-forward receipt. The saved check already identified the PR as merged. The local update had succeeded; `GitHubHandoff.view()` incorrectly demanded a match to the old accepted source before displaying its existing publication receipt.

Independent QA reproduced that failure, then verified the repair after an actual reviewed local fast-forward in a disposable repository. Historical receipt bytes, original acceptance, index/config/source and role-call counts remain unchanged by repeated reads. An unpublished old candidate still cannot authorize review or publication. Saved receipt/review/acceptance/commit mappings must validate before a historical PR link is exposed. Altered mappings remain blocked.

## Executable checks

- 10 project-ledger tests passed: multiple records, no inferred merge/open state, exact cached PR matching, stale local/remote context, applied-update versus current HEAD, malformed metadata, pending operations, empty repositories and read-only repeated views.
- 16 publication tests and 11 independent publication contracts passed, including four added historical-receipt regressions.
- 4 independent project-delivery contracts passed. They cover the post-fast-forward bug, old unpublished candidate refusal, four distinct deliveries with merged/draft/unchecked/no-PR records, and the protected project API. Reads trigger no network methods, push, fetch, model call or source/coordinator/index/config write.
- Existing dashboard tests (25) passed. JavaScript syntax, Python compilation, repository identity, CI registration and whitespace checks passed. Synthetic repository identities use shared fixture data rather than leaking into core source.
- All 14 project-ledger/independent API contracts also passed with Git's global default branch forced to `master`, so the fixtures do not depend on the operator's `main` preference.

## Actual independent browser observations

Chromium used disposable repositories and controlled forges at 1440px and 320px:

- All four accepted versions remain selectable, with no automatic newest-run selection. An older merged PR and earlier applied update remain available even after current local HEAD advances. An unchecked recorded PR does not invent a current GitHub state.
- Rendering, selecting and polling caused zero forge requests and zero POSTs. An explicit Check GitHub issued one POST for the selected older run; only that run's controlled forge reads/fetch increased, with no publication effects. The owning desk showed its completion notice.
- A delayed earlier-run response could not replace the selected PR or its controls. A second project deliberately reused a run ID; selection stayed project-scoped, and publication title/body/focus survived two polling intervals. Returning to the original project restored its own selection.
- Historical published receipt guidance is informational, without the misleading Source/HEAD failure. Focused confirmation verified accurate no-PR wording, hidden new-publication controls for an earlier unpublished version, and retained task-history/sync access. A current committed version without a PR still offers its publication review.
- No JavaScript page errors or horizontal overflow occurred in the checked desktop/narrow states. Owned servers/browsers stopped and disposable repositories were cleaned up.

## Evidence and limits

Private before/after logs, HTTP snapshots, browser scripts, screenshots and final cleanup receipts are under `.git/operator-preflight/project-delivery-qa-001/`. The reported product was inspected without updating it again or rewriting acceptance. Actual Git commits/fast-forwards in tests belonged only to disposable targets.

The browser explicitly exercised Check GitHub, not a real remote push, merge or another product update. Existing exact publication and fast-forward mutation contracts remain authoritative. No real GitHub publication, deployment, AI execution or manually created PR discovery is claimed. The desk exposes factory-recorded history and explicitly checked observations; a recorded local update is not a promise that remote main can never advance again.

The design detector reported only its cream-palette warning. The user-selected warm Review desk direction was retained.
