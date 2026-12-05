# PR readiness verification

This verifies the [approved readiness slice](pr-readiness-scope.md). See [the operator guide](pr-readiness.md) for use.

## Automated evidence

The implementation suite passed 17 contracts. Independent QA passed 10 additional contracts, including protected HTTP requests and compatibility with an active managed preview. Controlled responses cover identity mismatches, old-head checks and reviews, partial pages, restricted permissions, failures, drafts, conflicts, changed heads, and merged/closed PRs. A newer readiness observation can update the ledger's observed PR state, but cannot create local-update eligibility.

Existing regressions also passed: dashboard (25), project delivery ledger (14), GitHub sync (16), and owned handoff progress (5). Python compilation, JavaScript syntax, identity policy, CI registration and whitespace checks passed. Both new suites are registered in CI.

Reproduce the new contracts with:

```sh
python tools/test_pr_readiness.py
python tools/test_pr_readiness_independent.py
```

Local command logs are retained under `.git/operator-preflight/pr-readiness-*.log` and `.git/operator-preflight/pr-readiness-qa-001/`. These are local evidence, not files included in a clone.

## Browser evidence

Independent Chromium checks at 1440px and 320px verified explicit loading, partial and failed observations, changed-head guidance, terminal PR states, correct GitHub/check links, and isolation when changing the selected delivery during a delayed read. Initial loading, selection and polling made no readiness requests. Existing sync actor input, confirmation checkbox, eligibility and focus survived polling; check/review disclosures stayed open.

QA found that disabling a keyboard-focused check button could move focus to the document body. The check now focuses its stable section heading before disabling the button. The focused recheck passed during pending work, completion and polling at both widths. An injected HTTP 403 also replaced an older positive heading with an explicit request failure, retained its last-checked observation below, and did not trigger an automatic retry. The owned browser fixture was stopped after verification.

The final design detector returned no findings on the readiness component and shared stylesheet. Browser observations, rather than that static result alone, establish the interaction checks above.

## Live read and limits

A separate read-only query against the already recorded NoShitSherlock PR confirmed that the static GraphQL query works with GitHub. It observed a matching accepted head and a merged PR, while preserving unknown check/review/mergeability data as incomplete. This smoke used the adapter directly: it did not refresh the product's saved readiness or alter its source, acceptance, publication or sync metadata.

Automated scenario coverage uses disposable repositories and controlled GitHub responses. It does not establish access to every repository's protected check data or prove complete branch-rule compliance. No PR was created, reviewed, marked ready or merged during verification; no model calls or deployments were performed. The final merge decision remains on GitHub.
