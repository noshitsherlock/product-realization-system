# Revise proposed scope before building

## Decision and purpose

The user approved this slice after the factory journey audit. This document records that authorization; it is not an independent human approval or QA result. A local operator who receives an unsuitable scope must be able to request a corrected proposal without approving engineering or losing the original review.

## Approved scope

- Support revision only for an unapproved run in `awaiting_scope`. Display the exact current scope identity, proposed scope and acceptance criteria beside an attributed feedback form. Require the operator's name, substantive feedback and an explicit request identifying the proposal being revised. Reject stale or duplicate requests before spending capacity.
- One explicit revision request authorizes one bounded product-lead call using the run's saved execution route and available existing role-call capacity. Show that consequence before submission. No capacity increase is implied; insufficient capacity produces a clear refusal rather than a model call.
- Save the reviewed proposal identity, actor, exact submitted feedback and request outcome durably. Preserve the original proposal and all later proposals in readable revision history. Treat feedback as untrusted task guidance, not authority to change checks, execution policy or budgets.
- Produce a fresh scope review identity for every successful revision, including an unchanged proposal. The new proposal remains unapproved and requires its own separate scope approval. Old identities cannot approve the new proposal.
- Freeze the original request, project check recipe, execution route, limits and other approved execution constraints. Revision changes the proposed feature scope, not project source or execution authority.
- Persist reservation and completion so refresh, restart and retries cannot silently repeat a paid call. An uncertain or interrupted call uses existing explicit inspection/recovery behavior; opening the dashboard or loading a run never replays it. Do not invent a successful revision when completion is unknown.
- Add matching CLI commands/help and operator documentation. Keep the existing Review desk composition. Preserve feedback, attribution, focus, reading position and revision disclosures during polling on desktop and narrow windows; show busy, refusal and interruption states beside the decision.

## Observable acceptance

1. Given an unapproved `awaiting_scope` run with available capacity, the operator can review the current scope, enter a name and feedback, and explicitly request revision. Exactly one product-lead invocation receives the reviewed proposal and feedback through the saved route. Engineering and project source remain untouched.
2. The resulting proposal has a new review identity even when its text is unchanged. Its state is `awaiting_scope`, and implementation starts only after a separate approval of that exact identity. Approval with the former identity fails without changing state.
3. Original and revised scope, acceptance criteria, actor, exact feedback and outcome remain inspectable after reload and process restart. Display historical scope as history rather than as the current approval target.
4. Blank actor/feedback, stale identity, duplicate submission, unavailable capacity, an in-flight operation and any approved, ready, running, blocked or accepted run cannot start a revision call. Refusal preserves typed input and explains the next permitted action.
5. A pending reservation survives restart without automatic replay. An interrupted or uncertain attempt remains explicit and inspectable; recovery cannot silently repeat the call or spend beyond existing capacity. Recorded positive nondispatch evidence follows existing call-accounting rules.
6. Original request, frozen checks, execution route and budget ceilings remain identical across revision. Existing approval, engineering, verification, acceptance and local/GitHub handoffs retain their gates.
7. Browser and CLI can perform the same explicit revision transition and report the same durable history and refusals. Browser checks cover desktop and narrow layouts, keyboard operation, feedback/focus preservation during polling, and useful nearby failure messages.
8. Automated verification uses disposable fixtures and a controlled executor to observe invocation count, route, capacity accounting, stale identities, unchanged proposals, concurrent/duplicate requests and interruption/restart behavior. Evidence labels simulated model behavior honestly; a real paid call or product run is not required for this slice.

## Exclusions and risks

Exclude the other audited clarity/design changes, general conversation or in-place editing of generated scope, revision of approved/in-progress work, project-source edits, check or budget increases, automatic engineering, publication and deployment. This scope document authorizes no real model trial or mutation of an existing product.

The main risks are accidentally reusing a content-derived scope identity when the text does not change, competing approval/revision requests, and an ambiguous model-call outcome after interruption. Address these with durable revision identity, serialized exact-state validation and existing conservative recovery/accounting. Do not resolve uncertainty by replaying work.
