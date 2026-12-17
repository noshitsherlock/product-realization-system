# Blocked-run recovery validation

## Purpose and boundaries

This slice follows the blocked Jul-quiz delivery experience. It preserves that run's history and leaves the deployed application, organizer keys and event data untouched. The recovery interface now explains why work stopped, what is retained, and which reviewed action can move it forward. Acceptance, a local commit, publication and deployment are separate states.

The implementation was reviewed by separate product-lead, engineer and independent-QA roles. Deterministic fixtures exercise states that should not be manufactured in a live product. A separate real-AI counter project exercises ordinary dashboard setup, scope review, implementation and recovery using the installed Codex login. Assistant-operated pilot decisions are attributed to a delegated test operator; they are not personal observations or approvals from the user.

## Reusable fixes

- One final recovery projection supplies the recommended action after the other run views are assembled. Navigation does not start work.
- Eligible LOW findings can be reviewed through the dashboard using the existing exact-candidate disposition mechanism. A limitation remains a limitation; fresh independent QA and acceptance remain required. An optional allowance review reserves exactly one QA step without adding a repair round or starting a call.
- Failed planning has an exact-attempt, candidate-bound retry review. Failed history remains recorded, readiness is rechecked, and retry consumes an ordinary role slot.
- Known provider-capacity reconnects are shown as waiting activity. A valid final completion can resolve a preceding reconnect; ambiguous, failed and malformed streams remain rejected.
- Generic web evidence recovery uses browser checks instead of event-specific phone/projector instructions. Prepared plans take precedence over optional replanning.
- A browser case can contain twelve steps, allowing dependent interactions and their intermediate assertions to stay on one page. Bounds remain twelve cases and 96 total actions, with unchanged actions, network restrictions and timeouts.
- Fresh, verified browser observations can support an independent assessment of a partially asserted criterion. The partial explanation stays visible. Neither eligibility nor a successful runtime report automatically passes the criterion. Repeated equivalent observations do not earn another QA call.
- Project-level delivery status takes a stable source snapshot even before the first Git commit. An unchanged accepted app can reach local-save review; source drift and unsafe staging remain guarded.
- Reopening a saved local-commit review restores its reviewed message and author. Unsaved edits still take precedence and keep confirmation disabled until their own exact review.
- The Codex adapter uses the installed CLI's supported network-permission configuration. Model-free negative checks preserve protected Git writes and external-network denial while allowing the reviewed loopback check.

## Real-AI pilot evidence

The isolated counter's approved scope is deliberately small: native Increment/Reset buttons, same-page reset sequencing, reload to zero, keyboard use, visible focus, and layouts at 320 and 1440 pixels. Existing startup, health and frozen host checks must remain intact.

The seven-step cumulative allowance is fixed; no eighth role call is authorized. The observed sequence before final independent review was:

1. A real product-lead response completed after reconnect, but the old adapter rejected the stream. Its failed record is retained.
2. The reviewed dashboard retry produced the scope; the delegated operator reviewed and approved it.
3. Engineering implemented the feature and the frozen compile, unit and loopback HTTP checks passed.
4. Independent QA blocked the browser criteria because its guest browser could not render. This was an actual evidence gap, not a deliberately changed verdict.
5. The first browser-plan proposal split a required reset sequence across fresh pages. It was rejected without execution and retained unchanged.
6. A fresh proposal within the corrected per-case bound preserved the complete sequence. The reviewed trusted browser run passed six cases at both widths without a model call.
7. Fresh independent QA assessed the current source, frozen checks, browser observations and screenshots. It accepted all eight criteria with zero findings and zero blockers. All seven role slots were used; no repair round or extra allowance was added.

Captured observations include native buttons, keyboard Enter/Space behavior, visible two-pixel focus outlines, viewport-sized document widths, and no page errors. The operator also inspected screenshots. The plan's partial assertions for focus and layout remain explicit; independent QA assessed the supplemental facts separately rather than changing those declarations.

The assessed source candidate was `0d69cc8822b6e8e258e61e8061360d602744349d918b6284ce367e7c5479ca24`; the final QA report SHA-256 was `d625665e026b9833fa008b496524f05880798001746d9548ba1e3f5d72451566`. The delegated operator separately recorded acceptance and reviewed the full initial seven-file Git tree through dashboard controls. The exact local commit is `6010a2eac0b72992b6c31bf1ef4f2da2169c5631`, tree `3eba0a252a5968801b9a17d0b506f5b2b4deebde`, with no parent. The working tree is clean and no remote is configured. No pilot publication or deployment occurred.

The pilot's commit confirmation required refilling the same reviewed message/author after reopening the page: the old UI initialized those fields from defaults instead of the saved review. These were ordinary GUI inputs and did not alter the exact approved review. The subsequent hydration fix is verified separately; it is not retroactively claimed as part of the pilot's successful click.

## Verification types and remaining work

Independent HTTP and native-browser checks cover LOW review, exact capacity review, failed-planning retry, stale and invalid actions, draft preservation, generic browser routing and narrow layouts. Adapter tests cover recovered completion and rejection cases. These fixture tests establish those transitions and guards; they do not prove a real model produced or accepted the counter.

Focused repeatable checks include:

```sh
.venv/bin/python tools/test_recovery_backend.py
.venv/bin/python tools/test_blocked_run_recovery_independent.py
.venv/bin/python tools/blocked_run_recovery_browser_independent.py
.venv/bin/python tools/blocked_run_recovery_generic_browser_independent.py
.venv/bin/python tools/blocked_run_handoff_reload_independent.py
.venv/bin/python tools/test_partial_browser_evidence.py
.venv/bin/python tools/test_partial_browser_evidence_independent.py
```

The frozen partial-evidence implementation passed five managed-receipt tests and six independent tests. These check the first assessment, repeat captures, legacy checkpoints, missing or unmapped proof, candidate/spec binding, screenshot tampering and source drift. Negative focus measurements remain facts for assessment; no test treats eligibility as acceptance. The eleven recovery backend checks and eight existing independent LOW-disposition checks also passed. Repository validation passed 44 checks, CI coverage references all 106 checked test/check scripts, and containment and whitespace checks passed. These are local results, not a claim that remote CI ran.

The final unborn-repository correction passed all fifteen accepted-handoff and ten project-delivery tests. Two additional independent checks used real temporary Git repositories: exact acceptance reached first-save review without creating a commit, while changed source and staged work stayed guarded. The original pilot acceptance, source and seven-call total were preserved during this core repair.

The saved-review hydration fix passed ten native-browser assertions: a fresh load restored the reviewed message and author, while edits retained priority through polling/navigation and kept commit confirmation disabled. The probe made zero POST requests, started no model, and created no commit. Independent QA also corroborated the real pilot's accepted receipt, exact first commit/tree, clean worktree, absent remotes and unchanged seven-call total, completing the local delivery criterion.

The native browser runs use the installed standalone Chromium. The embedded browser bootstrap was unavailable because of its `node:process` import failure; it is not reported as passing.

A follow-up should check verification feasibility before engineering: identify required runtimes, dependent browser sequences and likely evidence gaps before spending implementation or QA calls. A richer dashboard plan-revision conversation is also outstanding. The existing Prepare another plan action works, but this slice does not add that conversation.
