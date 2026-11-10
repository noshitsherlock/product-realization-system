#!/usr/bin/env python3
"""Prove `HttpPaperclipTransport` (adapters/paperclip/transport.py) speaks the real
Paperclip control-plane contract — not a stub standing in for it.

PRO-4 review finding: `tools/test_orchestration_port.py` only ever exercises `PaperclipAdapter`
against `StubTransport`, a hand-written double implementing the `PaperclipTransport` Protocol.
That suite can prove the *port* contract holds; it can never catch `HttpPaperclipTransport`
itself sending the wrong request body or misreading a response, because the stub replaces
that code entirely. This file is what closes that gap: it patches `urllib.request.urlopen`
with a fake that scripts realistic request/response fixtures and records every call, so the
assertions below are against the exact bytes this transport puts on the wire and the exact
JSON shapes it is willing to parse back.

Fixtures are modeled on this agent's own installed `paperclip` skill docs
(`skills/paperclip/references/api-reference.md`), which is the authoritative description of
the control plane this adapter actually talks to — see transport.py's module docstring for
which parts are a documented worked example versus an inferred-by-convention guess.

The `answered` fixtures specifically (`case_poll_decision_answered*`) are modeled on the
installed control plane's own interaction-resolution source for `ask_user_questions`
(`answerQuestions`'s persisted `result: {version, answers, summaryMarkdown}` plus the
interaction row's own `resolvedByAgentId`/`resolvedByUserId` columns), not on this parser's
own inferred field names — the PRO-4 review caught exactly that circularity in the previous
version of this file (`selectedOptionIds` nested under `result.resolvedByUserId`, a shape the
real response never produces), so these fixtures now carry the real `optionIds`-per-answer,
row-level-resolver shape instead.

Same discipline as tools/test_negative.py, tools/test_apply.py and tools/test_containment.py:
reject and accept cases are both mandatory.

Run: python tools/test_paperclip_transport.py
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from adapters.paperclip.transport import HttpPaperclipTransport  # noqa: E402

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: str = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + detail if detail else ''}")


# ---------------------------------------------------------------------------
# A fake urlopen: scripts realistic responses by (method, path), records every call made
# against it so assertions can check the exact request this transport sent.
# ---------------------------------------------------------------------------

BASE_URL = "https://paperclip.example.test/api"


class FakeResponse:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *exc: Any) -> bool:
        return False


class FakeUrlopen:
    """Replaces `urllib.request.urlopen` for the duration of a test. `script(...)` registers
    one scripted response per (method, path); `calls` records every request actually made.
    """

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self._responses: dict[tuple[str, str], tuple[int, dict[str, Any] | list[Any] | None]] = {}

    def script(
        self, method: str, path: str, *, status: int = 200, body: dict[str, Any] | list[Any] | None = None
    ) -> None:
        self._responses[(method, path)] = (status, body)

    def __call__(self, request: urllib.request.Request, timeout: float | None = None) -> FakeResponse:
        method = request.get_method()
        assert request.full_url.startswith(BASE_URL[: -len("/api")])
        path = request.full_url[len(BASE_URL) - len("/api") :]
        raw_body = request.data
        self.calls.append(
            {
                "method": method,
                "path": path,
                "body": json.loads(raw_body) if raw_body else None,
                "authorization": request.get_header("Authorization"),
                "content_type": request.get_header("Content-type"),
            }
        )
        key = (method, path)
        if key not in self._responses:
            raise AssertionError(f"FakeUrlopen: no response scripted for {method} {path}")
        status, body = self._responses[key]
        if status >= 400:
            raise urllib.error.HTTPError(request.full_url, status, "scripted error", {}, None)
        return FakeResponse(json.dumps(body if body is not None else {}).encode("utf-8"))


def with_fake_transport(fn):
    """Patch urllib.request.urlopen and the three env vars the transport reads, for one case."""

    def wrapped(*args: Any, **kwargs: Any) -> Any:
        fake = FakeUrlopen()
        real_urlopen = urllib.request.urlopen
        env_backup = {
            k: os.environ.get(k) for k in ("PAPERCLIP_API_URL", "PAPERCLIP_API_KEY", "PAPERCLIP_COMPANY_ID")
        }
        os.environ["PAPERCLIP_API_URL"] = BASE_URL
        os.environ["PAPERCLIP_API_KEY"] = "test-secret-token-do-not-leak"
        os.environ["PAPERCLIP_COMPANY_ID"] = "company-7"
        urllib.request.urlopen = fake  # type: ignore[assignment]
        try:
            return fn(fake, *args, **kwargs)
        finally:
            urllib.request.urlopen = real_urlopen
            for k, v in env_backup.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    return wrapped


# ---------------------------------------------------------------------------
# create_work_item
# ---------------------------------------------------------------------------


@with_fake_transport
def case_create_work_item(fake: FakeUrlopen) -> None:
    fake.script(
        "POST",
        "/api/companies/company-7/issues",
        body={"id": "issue-child-99", "identifier": "PRS-42", "title": "Do the thing", "status": "todo"},
    )
    transport = HttpPaperclipTransport()
    work_item = transport.create_work_item(title="Do the thing", parent_issue_id="issue-parent-1")
    record(work_item == "issue-child-99", "create_work_item returns the created issue id")
    call = fake.calls[0]
    record(call["body"] == {"title": "Do the thing", "parentId": "issue-parent-1"}, "create_work_item request body")
    record(call["authorization"] == "Bearer test-secret-token-do-not-leak", "create_work_item sends bearer auth")


# ---------------------------------------------------------------------------
# create_decision — request shape
# ---------------------------------------------------------------------------


@with_fake_transport
def case_create_decision_request_shape(fake: FakeUrlopen) -> None:
    fake.script(
        "POST",
        "/api/issues/issue-release-1/interactions",
        body={
            "id": "interaction-abc",
            "issueId": "issue-release-1",
            "kind": "ask_user_questions",
            "status": "pending",
        },
    )
    transport = HttpPaperclipTransport()
    decision_id = transport.create_decision(
        issue_id="issue-release-1",
        prompt="Approve release 1.4.0?",
        options=[{"id": "approve", "label": "Approve"}, {"id": "reject", "label": "Reject"}],
        request_key="approve-release:commit-aaa",
    )
    record(decision_id == "interaction-abc", "create_decision returns the interaction id")

    call = fake.calls[0]
    record(call["method"] == "POST", "create_decision posts")
    record(call["path"] == "/api/issues/issue-release-1/interactions", "create_decision targets the issue-scoped route")
    body = call["body"]
    record(body["kind"] == "ask_user_questions", "create_decision uses ask_user_questions, not a standalone decision")
    record("idempotencyKey" in body and isinstance(body["idempotencyKey"], str), "create_decision sets an idempotency key")
    question_set = body["payload"]["questionSet"]
    record(question_set["schema"] == "paperclip.question_set.v1", "create_decision sets the question-set schema")
    questions = question_set["questions"]
    record(len(questions) == 1, "create_decision sends exactly one question")
    q = questions[0]
    record(q["id"] == "decision", "create_decision's question id is the one poll_decision later matches answers against")
    record(q["answerMode"] == "single_select", "create_decision uses single_select for a pick-one-of-N decision")
    record(q["required"] is True, "create_decision marks the decision question required")
    record(
        q["options"] == [{"id": "approve", "label": "Approve"}, {"id": "reject", "label": "Reject"}],
        "create_decision forwards options verbatim as id/label pairs",
    )
    # Not a standalone decision: no issueIds/ruleKey/effects fields invented by the old code.
    record("issueIds" not in body, "create_decision body carries no issueIds (that was the wrong endpoint's field)")
    record("ruleKey" not in body, "create_decision body carries no ruleKey (standalone-decision-only field)")


@with_fake_transport
def case_create_decision_idempotency_key_follows_the_request_key(fake: FakeUrlopen) -> None:
    """Paperclip deduplicates interactions on `idempotencyKey`, so what that key is derived
    from is the control plane's whole definition of "the same decision you already asked".

    It used to be a digest of the prompt and option ids, and this case used to assert that —
    that the key was stable for identical wording and changed when the wording changed. Both
    halves were the PRO-18 defect stated as a requirement: `approve-release` asks the same
    sentence every time, so a fresh approval opened after rework hashed to the key of the
    *previous* approval, and the control plane handed back the already-answered card. The key
    now follows the caller's `request_key`, and wording is not identity.
    """
    fake.script("POST", "/api/issues/issue-1/interactions", body={"id": "i-1", "status": "pending"})
    transport = HttpPaperclipTransport()
    options = [{"id": "yes", "label": "Yes"}, {"id": "no", "label": "No"}]
    transport.create_decision(issue_id="issue-1", prompt="Ship it?", options=options, request_key="attempt-1")
    transport.create_decision(issue_id="issue-1", prompt="Ship it?", options=options, request_key="attempt-1")
    keys = [c["body"]["idempotencyKey"] for c in fake.calls]
    record(keys[0] == keys[1], "create_decision's idempotency key is stable across retries of one attempt")

    # The regression that mattered: same words, different attempt, and it must be a different
    # card — otherwise the human is shown an approval they already gave for something else.
    fake.script("POST", "/api/issues/issue-1/interactions", body={"id": "i-2", "status": "pending"})
    transport.create_decision(issue_id="issue-1", prompt="Ship it?", options=options, request_key="attempt-2")
    record(
        fake.calls[2]["body"]["idempotencyKey"] != keys[0],
        "create_decision's idempotency key changes for a new attempt with identical wording",
        f"both were {keys[0]!r}",
    )

    # And the converse: rewording the same attempt is still that attempt. A retry whose prompt
    # was regenerated — a re-rendered evidence pack, a reformatted option label — must not
    # mint a second card, which is exactly what content-derived keys did.
    fake.script("POST", "/api/issues/issue-1/interactions", body={"id": "i-1", "status": "pending"})
    transport.create_decision(
        issue_id="issue-1",
        prompt="Ship it? (regenerated pack)",
        options=[{"id": "yes", "label": "Yes, ship"}, {"id": "no", "label": "No"}],
        request_key="attempt-1",
    )
    record(
        fake.calls[3]["body"]["idempotencyKey"] == keys[0],
        "create_decision's idempotency key is unchanged when one attempt's wording changes",
        f"{fake.calls[3]['body']['idempotencyKey']!r} != {keys[0]!r}",
    )

    # Scoping: the same attempt key against a different issue is a different decision.
    fake.script("POST", "/api/issues/issue-2/interactions", body={"id": "i-3", "status": "pending"})
    transport.create_decision(issue_id="issue-2", prompt="Ship it?", options=options, request_key="attempt-1")
    record(
        fake.calls[4]["body"]["idempotencyKey"] != keys[0],
        "create_decision's idempotency key is scoped to the issue as well as the attempt",
    )

    # The key is derived, never echoed: a request key is caller-supplied free text and could
    # carry anything, so what reaches the wire is a digest of it rather than the thing itself.
    record(
        all("attempt-" not in c["body"]["idempotencyKey"] for c in fake.calls),
        "create_decision digests the request key rather than putting it on the wire verbatim",
        str([c["body"]["idempotencyKey"] for c in fake.calls]),
    )


# ---------------------------------------------------------------------------
# poll_decision — pending / answered / withdrawn (cancelled) / issue_closed (expired) / not found
# ---------------------------------------------------------------------------


@with_fake_transport
def case_poll_decision_pending(fake: FakeUrlopen) -> None:
    """`GET /api/issues/:issueId/interactions` returns a bare JSON array (PRO-44, 2026-11-10,
    verified live) — every fixture in this section scripts that shape now, not
    `{"interactions": [...]}`. `case_poll_decision_tolerates_dict_wrapped_listing` below is the
    one case still exercising the dict-wrapped fallback, which this transport tolerates but has
    never actually observed."""
    fake.script(
        "GET",
        "/api/issues/issue-1/interactions",
        body=[{"id": "interaction-1", "status": "pending"}],
    )
    transport = HttpPaperclipTransport()
    result = transport.poll_decision(decision_id="interaction-1", issue_id="issue-1")
    record(result is None, "poll_decision returns None while pending")


@with_fake_transport
def case_poll_decision_tolerates_dict_wrapped_listing(fake: FakeUrlopen) -> None:
    """The one case for the fallback branch (PRO-44): `{"interactions": [...]}` has never been
    observed against the real control plane (the verified shape is the bare array every other
    case in this section now scripts), but `poll_decision` tolerates it rather than crashing if
    some other listing variant ever wraps it that way."""
    fake.script(
        "GET",
        "/api/issues/issue-1/interactions",
        body={"interactions": [{"id": "interaction-1", "status": "pending"}]},
    )
    transport = HttpPaperclipTransport()
    result = transport.poll_decision(decision_id="interaction-1", issue_id="issue-1")
    record(result is None, "poll_decision also accepts a dict-wrapped {'interactions': [...]} listing")


def _answered_interaction(
    *,
    answers: list[dict[str, Any]],
    resolved_by_user_id: str | None = None,
    resolved_by_agent_id: str | None = None,
) -> dict[str, Any]:
    """The real persisted shape `answerQuestions` writes for an `ask_user_questions`
    interaction, taken from the installed control plane's interaction-resolution source —
    not from this transport's own parsing code. `result` carries only
    `{version, answers, summaryMarkdown}` (no `outcome` key: that only appears on the other
    interaction kinds' results); the resolver identity is a column on the row itself.
    """
    return {
        "id": "interaction-1",
        "status": "answered",
        "result": {"version": 1, "answers": answers, "summaryMarkdown": None},
        "resolvedByAgentId": resolved_by_agent_id,
        "resolvedByRunId": None,
        "resolvedByUserId": resolved_by_user_id,
        "resolvedAt": "2026-10-29T12:00:00.000Z",
    }


@with_fake_transport
def case_poll_decision_answered_real_persisted_shape(fake: FakeUrlopen) -> None:
    """Regression test for the PRO-4 review finding: the previous fixture asserted against
    `selectedOptionIds` nested under `result.resolvedByUserId` — the parser's own guessed
    shape, not the real one. This uses the actual persisted shape instead (per-answer
    `optionIds`, row-level `resolvedByUserId`).
    """
    fake.script(
        "GET",
        "/api/issues/issue-1/interactions",
        body=[
            _answered_interaction(
                answers=[{"questionId": "decision", "optionIds": ["approve"]}],
                resolved_by_user_id="local-board",
            )
        ],
    )
    transport = HttpPaperclipTransport()
    result = transport.poll_decision(decision_id="interaction-1", issue_id="issue-1")
    record(result is not None, "poll_decision returns a result once answered")
    record(result["option_id"] == "approve", "poll_decision reads the selected option from 'optionIds', not 'selectedOptionIds'")
    record(result["responder"] == "local-board", "poll_decision reads resolvedByUserId from the interaction row, not from result")


@with_fake_transport
def case_poll_decision_answered_resolved_by_agent(fake: FakeUrlopen) -> None:
    """An agent (not a human) can resolve an `anyone`-policy interaction; the parser must
    fall back to `resolvedByAgentId` when `resolvedByUserId` is absent — both are row-level
    columns, neither nested under `result`."""
    fake.script(
        "GET",
        "/api/issues/issue-1/interactions",
        body=[
            _answered_interaction(
                answers=[{"questionId": "decision", "optionIds": ["reject"]}],
                resolved_by_agent_id="agent-42",
            )
        ],
    )
    transport = HttpPaperclipTransport()
    result = transport.poll_decision(decision_id="interaction-1", issue_id="issue-1")
    record(result["responder"] == "agent-42", "poll_decision falls back to resolvedByAgentId when resolvedByUserId is absent")


@with_fake_transport
def case_poll_decision_answer_matched_by_question_id(fake: FakeUrlopen) -> None:
    """`answers` is an array keyed by `questionId`; the parser must find the decision's own
    question rather than assuming it is first, in case a future payload ever carries more
    than one question on the same card."""
    fake.script(
        "GET",
        "/api/issues/issue-1/interactions",
        body=[
            _answered_interaction(
                answers=[
                    {"questionId": "some-other-question", "optionIds": ["decoy"]},
                    {"questionId": "decision", "optionIds": ["approve"]},
                ],
                resolved_by_user_id="local-board",
            )
        ],
    )
    transport = HttpPaperclipTransport()
    result = transport.poll_decision(decision_id="interaction-1", issue_id="issue-1")
    record(
        result["option_id"] == "approve",
        "poll_decision matches the answer by questionId rather than taking answers[0]",
    )


@with_fake_transport
def case_poll_decision_answer_wrong_question_id_rejected(fake: FakeUrlopen) -> None:
    fake.script(
        "GET",
        "/api/issues/issue-1/interactions",
        body=[
            _answered_interaction(
                answers=[{"questionId": "some-other-question", "optionIds": ["approve"]}],
                resolved_by_user_id="local-board",
            )
        ],
    )
    transport = HttpPaperclipTransport()
    try:
        transport.poll_decision(decision_id="interaction-1", issue_id="issue-1")
        record(False, "poll_decision raises when the answers array has no entry for its own questionId")
    except RuntimeError as exc:
        record("decision" in str(exc), "poll_decision names the expected questionId in its error", str(exc))


@with_fake_transport
def case_poll_decision_answer_multiple_option_ids_rejected(fake: FakeUrlopen) -> None:
    """Defensive check, not a server round-trip: the control plane itself refuses more than
    one `optionIds` entry for a `single`-selection required question, but this parser does
    not take that invariant on faith — it is the same posture as the missing-field check
    below, applied to the other way a response can fail to be a clean single-select."""
    fake.script(
        "GET",
        "/api/issues/issue-1/interactions",
        body=[
            _answered_interaction(
                answers=[{"questionId": "decision", "optionIds": ["approve", "reject"]}],
                resolved_by_user_id="local-board",
            )
        ],
    )
    transport = HttpPaperclipTransport()
    try:
        transport.poll_decision(decision_id="interaction-1", issue_id="issue-1")
        record(False, "poll_decision raises rather than silently pick one of several selected options")
    except RuntimeError as exc:
        record("exactly one" in str(exc), "poll_decision states the single-select requirement in its error", str(exc))


@with_fake_transport
def case_poll_decision_withdrawn_is_cancelled(fake: FakeUrlopen) -> None:
    """PRO-44, 2026-11-10, verified live: a withdrawn interaction's top-level `status` is
    `"cancelled"`, not `"withdrawn"` — opening and withdrawing a real interaction and reading
    the listing back is what caught this. Before the fix, this fixture scripted `status:
    "withdrawn"` (a guess, like the listing shape above), which made the dedicated withdrawal
    branch pass against a status value the real server never sends; `poll_decision` now reads
    `result.outcome` instead, which is where the server actually carries it."""
    fake.script(
        "GET",
        "/api/issues/issue-1/interactions",
        body=[
            {"id": "interaction-1", "status": "cancelled", "result": {"outcome": "withdrawn", "reason": "stale ask"}}
        ],
    )
    transport = HttpPaperclipTransport()
    try:
        transport.poll_decision(decision_id="interaction-1", issue_id="issue-1")
        record(False, "poll_decision raises on a withdrawn (status 'cancelled', outcome 'withdrawn') decision")
    except RuntimeError as exc:
        message = str(exc)
        record("withdrawn" in message, "poll_decision names withdrawal in its error", message)
        # Distinguishes the dedicated withdrawal branch (reads result.outcome) from the generic
        # terminal-status fallback (reads status) — both messages happen to contain the word
        # "withdrawn" if the fallback fires on this fixture's outcome, but only the dedicated
        # branch surfaces the reason.
        record("stale ask" in message, "poll_decision surfaces the withdrawal reason, not just the status", message)


@with_fake_transport
def case_poll_decision_issue_closed_is_expired(fake: FakeUrlopen) -> None:
    fake.script(
        "GET",
        "/api/issues/issue-1/interactions",
        body=[{"id": "interaction-1", "status": "cancelled", "result": {"outcome": "issue_closed"}}],
    )
    transport = HttpPaperclipTransport()
    try:
        transport.poll_decision(decision_id="interaction-1", issue_id="issue-1")
        record(False, "poll_decision raises when the issue closed before the decision was answered")
    except RuntimeError as exc:
        record("issue_closed" in str(exc), "poll_decision names the terminal status in its error", str(exc))


@with_fake_transport
def case_poll_decision_not_found(fake: FakeUrlopen) -> None:
    fake.script("GET", "/api/issues/issue-1/interactions", body=[])
    transport = HttpPaperclipTransport()
    try:
        transport.poll_decision(decision_id="interaction-missing", issue_id="issue-1")
        record(False, "poll_decision raises when the decision id is not in the issue's interaction list")
    except RuntimeError as exc:
        record("interaction-missing" in str(exc), "poll_decision names the missing decision id", str(exc))


@with_fake_transport
def case_poll_decision_answered_with_unparseable_result(fake: FakeUrlopen) -> None:
    fake.script(
        "GET",
        "/api/issues/issue-1/interactions",
        body=[{"id": "interaction-1", "status": "answered", "result": {"outcome": "answered"}}],
    )
    transport = HttpPaperclipTransport()
    try:
        transport.poll_decision(decision_id="interaction-1", issue_id="issue-1")
        record(False, "poll_decision raises rather than mis-parse a result missing 'answers'")
    except RuntimeError as exc:
        record("answers" in str(exc), "poll_decision names the missing 'answers' field", str(exc))


@with_fake_transport
def case_poll_decision_answer_missing_option_ids(fake: FakeUrlopen) -> None:
    fake.script(
        "GET",
        "/api/issues/issue-1/interactions",
        body=[
            _answered_interaction(
                answers=[{"questionId": "decision", "optionIds": []}],
                resolved_by_user_id="local-board",
            )
        ],
    )
    transport = HttpPaperclipTransport()
    try:
        transport.poll_decision(decision_id="interaction-1", issue_id="issue-1")
        record(False, "poll_decision raises rather than mis-parse an answer with empty 'optionIds'")
    except RuntimeError as exc:
        record("optionIds" in str(exc), "poll_decision names the offending field", str(exc))


# ---------------------------------------------------------------------------
# HTTP errors and credential hygiene
# ---------------------------------------------------------------------------


@with_fake_transport
def case_http_error_is_reported_without_leaking_the_token(fake: FakeUrlopen) -> None:
    fake.script("POST", "/api/companies/company-7/issues", status=404)
    transport = HttpPaperclipTransport()
    try:
        transport.create_work_item(title="x", parent_issue_id="p")
        record(False, "create_work_item raises on an HTTP error response")
    except RuntimeError as exc:
        message = str(exc)
        record("404" in message, "the HTTP status code is reported", message)
        record("test-secret-token-do-not-leak" not in message, "the bearer token never appears in the error")


def case_missing_env_var_names_the_variable_not_a_value() -> None:
    env_backup = {k: os.environ.get(k) for k in ("PAPERCLIP_API_URL", "PAPERCLIP_API_KEY", "PAPERCLIP_COMPANY_ID")}
    os.environ.pop("PAPERCLIP_API_URL", None)
    os.environ["PAPERCLIP_API_KEY"] = "should-never-appear-in-the-error"
    os.environ["PAPERCLIP_COMPANY_ID"] = "company-7"
    try:
        transport = HttpPaperclipTransport()
        transport.create_work_item(title="x", parent_issue_id="p")
        record(False, "create_work_item raises when PAPERCLIP_API_URL is unset")
    except RuntimeError as exc:
        message = str(exc)
        record("PAPERCLIP_API_URL" in message, "the error names the missing variable", message)
        record("should-never-appear-in-the-error" not in message, "the error never includes another variable's value")
    finally:
        for k, v in env_backup.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


# ---------------------------------------------------------------------------

CASES = [
    case_create_work_item,
    case_create_decision_request_shape,
    case_create_decision_idempotency_key_follows_the_request_key,
    case_poll_decision_pending,
    case_poll_decision_tolerates_dict_wrapped_listing,
    case_poll_decision_answered_real_persisted_shape,
    case_poll_decision_answered_resolved_by_agent,
    case_poll_decision_answer_matched_by_question_id,
    case_poll_decision_answer_wrong_question_id_rejected,
    case_poll_decision_answer_multiple_option_ids_rejected,
    case_poll_decision_withdrawn_is_cancelled,
    case_poll_decision_issue_closed_is_expired,
    case_poll_decision_not_found,
    case_poll_decision_answered_with_unparseable_result,
    case_poll_decision_answer_missing_option_ids,
    case_http_error_is_reported_without_leaking_the_token,
    case_missing_env_var_names_the_variable_not_a_value,
]


def main() -> int:
    for case in CASES:
        case()
    if failures:
        print(f"test_paperclip_transport: FAIL — {len(failures)} of {len(failures) + passes} assertion(s) failed")
        for failure in failures:
            print(f"  - {failure}")
        return 1
    print(f"test_paperclip_transport: clean — {passes} assertion(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
