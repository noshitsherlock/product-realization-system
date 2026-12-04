# Scope revision verification

Verified locally on 2026-12-04 against the [approved scope](scope-revision-scope.md). Roles were split between product lead, engineer/coordinator and independent QA. This is implementation evidence, not a real provider trial or new product acceptance.

## Executable contracts

- Twelve implementation/CLI tests and eight independent coordinator/HTTP contracts passed. Coverage includes identical-text fresh identities, stale approval and duplicate refusal, attributed exact feedback, immutable archive bytes and lineage, unchanged checks/request/route/capacity, missing execution configuration, source/review drift, exhausted capacity and uncertain dispatch without replay. Explicit recovery rebinds revised scope to the inspected source; an orphan archive stops without overwriting evidence.
- All fifty existing coordinator tests passed, including original approval/engineering/verification/acceptance rules. Original unrevised scope hashes retain their legacy behavior.
- Existing dashboard tests (25), project task/setup/profile/overview tests (54), and observed-activity tests (8) passed. The activity regression confirms a revision is shown as planning rather than inheriting the earlier completed planning stage.
- JavaScript syntax checks, CI test registration and dependency consistency checks passed. The repository-wide check result is recorded below after completion.

## Independent browser observations

Actual Chromium exercised the running dashboard code at 1440px and 320px using disposable repositories, real loopback HTTP and controlled role responses:

- Actor and feedback text, textarea focus and disclosures survive polling. An injected HTTP 409 is shown beside the form and keeps the draft intact; real capability/origin/stale-request rejection is covered by the independent HTTP contracts.
- Keyboard submission keeps the saved request readable as read-only, with nearby owned-worker progress. Status focus survives polling and successful completion without jumping to the top of the document.
- Prior proposal, criteria, actor, exact feedback and outcome remain readable in history, including after reload. The same historical disclosure stays open through polling.
- Exhausted capacity shows an explanation and disables submission. No new planning call is dispatched.
- No JavaScript page errors or horizontal overflow occurred in the checked desktop/narrow states. Fixture receipts recorded only explicitly requested product-lead calls; engineering did not start from revision requests.

Two browser defects were found and corrected: hiding the pending form/progress, and transiently hiding focused progress when the completed-job response arrived before the new run-detail response. The final focused pending-to-completion check passed at both widths.

The design detector reported only the cream-palette warning. The user explicitly selected the warm Review desk, so this is not a request to change the palette. The existing operational layout and reduced-motion spinner behavior were preserved.

## Evidence and limits

Detailed logs/screenshots are local under `.git/operator-preflight/scope-revision-qa-001/` and repository-wide check logs under `.git/operator-preflight/scope-revision-001/`. The owned browser and fixture server stopped, and disposable repositories were removed. No real model call, existing product state, source update, publication or deployment was used for verification. Provider-specific outages and native app behavior were not retested; interruption semantics were exercised through coordinator contracts.

Repository-wide local gate: all 90 declared CI commands were exercised. The initial identity check caught a product-name literal in the preceding audit snapshot; it was corrected and the targeted identity recheck passed. Original failed-run logs and the passing recheck are both retained. No failures remain. Local validation used the provisioned environment with `pip check`; hosted CI performs the declared dependency install.
