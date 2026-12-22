# Run approved steps automatically

Automatic continuation joins steps that already have current, explicit authority. It does not choose another backlog task or grant new approvals.

The coordinator already runs engineering, frozen checks and independent QA after scope approval until a real gate stops it. The new option adds a reviewed way to continue stopped approved work and, for supported registered machine verifiers, run verification and then request ordinary QA with one explicit start.

## Use it

1. Open a supported stopped task and choose **Review automatic continuation**. This prepares a review without running a helper or requesting AI work.
2. Read the ordered steps and **Exact steps, limits and verification effects**. The review identifies the current project/run, approved scope, candidate, consumed and total allowance, and any exact registered verifier.
3. Enter your name, confirm the sequence, and choose **Run approved steps automatically**. The initial click is acknowledged immediately; the recorded current operation and pause reason remain visible while polling.
4. Review the resulting candidate or the next explicit decision. Successful verification can request ordinary QA only within the reviewed allowance. Acceptance stays separate.

The mode is offered for approved ready engineering/check/QA work, or for a stopped QA run with a current registered machine verifier or passing receipt. The first automatic verifier IDs are the reviewed remembered-GUI-filter, local-browser and Jul-quiz technical recipes. Guided clipboard/desktop recipes still use their interactive controls. An unavailable option does not imply the factory has run the missing step.

## What runs and what pauses

A registered helper runs once under its existing frozen command, candidate, effects and timeout. If it produces current passing evidence, automatic continuation validates that receipt before requesting the normal coordinator QA path. If the receipt already exists and is valid, only QA continuation is requested. Failure or uncertain work is never retried automatically.

Ordinary coordinator continuation can include multiple already-approved engineering, check, QA and repair phases within the existing finite allowance. It stops wherever the coordinator stops. A helper prepared for an old candidate cannot authorize a new engineering candidate; registration or any new helper effects still need a separate exact review.

Scope approval, new dependencies or networking, missing access, manual observations, changed source, exhausted allowance and acceptance remain decisions. Automation cannot increase capacity, waive findings, invent evidence, register a helper, accept, commit, push, merge, deploy or start another task.

**Pause after current operation** is cooperative. The current model, checks or verifier operation finishes safely; the next operation is not dispatched. An ordinary coordinator continuation is one bounded operation and may itself contain several approved phases. This control does not force-kill a model or promise immediate cancellation. A pause and a next-operation claim are serialized so a received pause cannot silently start a later operation.

## Durability and review boundaries

The protected continuation review binds the candidate, approved scope and definition, effective limits, consumed calls/repairs, attempt and event history, check results, and exact optional recipe/receipt. Changed bindings invalidate Start. Actor and consent are required. The dashboard shares its existing single execution worker with other project actions.

Selecting a task, preparing a review, polling, filtering, opening history, reloading or restarting the dashboard launches no continuation. A saved sequence from another launch is displayed as interrupted and is never replayed. A new explicit review is required to continue from the actual current checkpoint. Old review and journal versions remain under protected local Git metadata.

## Validation

`python3 tools/test_automatic_continuation.py` uses temporary Git repositories, actual owned helper subprocesses and explicitly synthetic AI replies. It exercises one-start verifier-to-QA flow, passing-receipt reuse, source/helper/limit drift, actor/consent guards, cooperative pause, restart/no-replay and the shared dashboard action worker. These are framework authority/flow tests, not evidence that an arbitrary real product or provider works unattended. The broader board validation distinguishes browser checks and live read-only observations from disposable execution fixtures.
