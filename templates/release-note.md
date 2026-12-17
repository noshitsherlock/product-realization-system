---
artifact: release-note
stage: release
role: release-manager
gate: release-readiness
decision: approve-release
---

# Release: <version or date> — <short name>

- **Commit:** <SHA being released>
- **Pull request:** <id>

<!--
  This is the document the `approve-release` decision is made on (ADR-0006). The human
  reading it is deciding whether to merge and ship, and they should be able to decide from
  this page plus the gate results it points at — not by going and assembling the evidence
  themselves.
-->

## What changed for users

<!--
  What someone can now do that they could not, or what now behaves differently. In their
  terms, not the implementation's.

  "Nothing user-visible" is a valid answer for internal work and must be written as one.
  Leaving the reader to infer it is what the gate criterion refuses.
  satisfies: release-readiness/release-note-states-user-visible-change
-->

## Gate results on this commit

<!--
  One row per blocking gate, with its outcome and where the result is on the trail. Every
  one must name the commit above — gates passing on an earlier commit of the same branch is
  the common version of this failure and the easiest to miss.
  satisfies: release-readiness/prior-gates-passed-on-commit

  | Stage | Gate | Outcome | Evaluated on |
  |---|---|---|---|
-->

| Stage | Gate | Outcome | Evaluated on |
|---|---|---|---|

## Rollback

<!--
  How this is undone, specifically: the command, the revert, the flag, the migration back.
  Say whether it has ever been exercised; a rollback path nobody has run is a plan, and the
  note should not imply otherwise.

  A project may set `require_rollback_plan: false` where rollback is structurally
  meaningless — a one-way migration, a first deployment. Then this section says which, and
  what the response is instead.
  satisfies: release-readiness/rollback-path-named
-->

## Open security findings

<!--
  Findings still open from the security review, each with who accepted the risk. "None" is
  the expected answer; the gate's default limit is zero.
-->

## Deployment

<!--
  What happens on merge, who does it, and how long before it is live. Steps that are manual
  are named as manual — they are the most common source of an unrecorded human
  intervention.
-->

## What to watch after release

<!--
  The first signals that this went wrong, where to see them, and for how long to look. The
  outcomes stage reads this; a release note that ends at the deployment has handed nobody
  anything to check.
-->


## Application source and publication status

Record application-source delivery separately from deployment and shared-system documentation:

- Application repository URL (or explicitly no remote configured):
- Branch and exact application commit:
- Local worktree status:
- Remote branch and observed commit, if publication was authorized:
- Deployed artifact/version and relationship to that source commit:
- Publication status: not authorized / local source only / committed locally / pushed and verified:
- Private credentials, event data and backups excluded from the publication:

A running deployment, a source ZIP under protected Git metadata, or a pushed framework-documentation commit does not establish that the application's source was committed or pushed. If those differ, state the gap directly. Do not initialize a repository or publish source without applicable user authorization.
