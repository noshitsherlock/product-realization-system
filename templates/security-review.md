---
artifact: security-review
stage: verification
role: quality-security-reviewer
gate: verification
---

# Security review: <change>

- **Commit:** <head SHA the review applies to>
- **Reviewer:** <role or person>

## Checklist

<!--
  Every item gets a verdict. The gate rejects a missing verdict, and rejects
  `not-applicable` with no reason: "not applicable" is a legitimate and common answer, and
  "not applicable" with nothing after it is an unanswered question formatted as an answer.

  verdict: pass | fail | not-applicable
  satisfies: verification/security-checklist-complete

  The items are deliberately technology-neutral. A project whose risks are not covered here
  adds items in `.delivery/overrides/templates/security-review.md` — and if the addition
  would be right for every project, it belongs in the core instead.
-->

| # | Item | Verdict | Note |
|---|---|---|---|
| S1 | **Input handling** — data crossing a trust boundary is validated before use. | | |
| S2 | **Output handling** — data rendered or interpolated is encoded for its destination. | | |
| S3 | **Authentication** — the change does not create a path that skips it. | | |
| S4 | **Authorisation** — every new operation checks that this actor may perform it, on this object. | | |
| S5 | **Secrets** — no credential, token or key appears in code, config, logs, fixtures, test data or this document. | | |
| S6 | **Dependencies** — new or upgraded dependencies are named, with their source and why. | | |
| S7 | **Data at rest and in transit** — what is stored and sent, and whether anything newly sensitive is. For local persistent data, record actual directory/file modes for new creation and existing-data upgrades; do not rely only on the ambient umask. | | |
| S8 | **Logging** — new log lines carry no personal or secret data; failures are still diagnosable. | | |
| S9 | **Error handling** — failures do not leak internal detail to an untrusted caller, and do not fail open. | | |
| S10 | **Denial of service** — unbounded work, unbounded input, or an unbounded retry introduced by this change. | | |
| S11 | **Permissions and blast radius** — the change does not widen what the running system can reach. Check ownership and unsafe links when securing local data, and preserve unrelated parent directories. | | |
| S12 | **Reversibility** — if this turns out to be wrong, it can be withdrawn without a data loss. | | |

## Findings

<!--
  One row per finding, open or resolved. The release gate counts the open ones against
  `max_open_security_findings`, and an open finding needs a named human who accepted the
  risk — the point of the threshold is to buy an explicit decision, not silence.
  satisfies: release-readiness/open-security-findings-within-limit

  | id | Finding | Severity | Status | Accepted by, if open |
  |---|---|---|---|---|
-->

| id | Finding | Severity | Status | Accepted by, if open |
|---|---|---|---|---|

## What was not reviewed

<!--
  Scope limits: parts of the system this review did not look at, and why. A review whose
  boundary is unstated reads as covering everything.
-->
