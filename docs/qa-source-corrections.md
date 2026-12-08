# Request source corrections while evidence is missing

Factory Todo's first real QA pass found both a failing blank-title criterion and missing browser observations. Resuming the missing-observation checkpoint could repeat QA without requesting the known source correction.

The dashboard now offers **Request source corrections** when the current independent QA report requests changes, records a failed approved criterion with evidence, and names an existing source file. Review the findings and submit the separately bound action. The existing engineer and QA roles run within the original scope, fix allowance and AI step limit. At least two approved AI steps must remain.

This action does not resolve a prerequisite or certify browser behavior. Missing observations stay missing and can block the subsequent QA pass. Evidence-only reports cannot request source changes through this action. Changed source, reports, scope artifacts or approval identity invalidate the reviewed action.

The terminal equivalent is:

```sh
.venv/bin/python bin/delivery work request-qa-corrections \
  --target /absolute/path/to/project --id RUN_ID \
  --qa-hash REVIEWED_QA_HASH --candidate REVIEWED_CANDIDATE \
  --actor 'Your name'
```

The original scope binds the pre-engineering source. Validation preserves that historical binding and separately verifies the current candidate and completed QA attempt; it never reinterprets an old approval as approval of new source.

Independent verification: [QA report](qa-corrections-qa.md). Factory Todo exercised the actual dashboard action and returned to QA with browser/restart observations still explicitly blocked. That demonstrates correction routing, not completion of the full pilot.
