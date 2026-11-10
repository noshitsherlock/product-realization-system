#!/usr/bin/env python3
"""The orchestration port contract suite (ADR-0002): one set of cases, run unchanged against
every adapter.

If a case only passes against one adapter, the port is a description of that adapter, not a
port — the whole point of this file is to make that failure visible rather than assumed. Two
adapters exist at M1: `FakeAdapter` (in-memory) and `PaperclipAdapter` (exercised here against
a stub transport, per M1-3 scope — no network in tests).

Same discipline as tools/test_negative.py and tools/test_apply.py: reject cases and accept
cases are both mandatory, so the suite cannot pass by refusing everything a port might
legitimately be asked to do.

Run: python tools/test_orchestration_port.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Sequence

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from adapters.fake.adapter import FakeAdapter  # noqa: E402
from adapters.paperclip.adapter import PaperclipAdapter  # noqa: E402
from delivery.orchestration.port import (  # noqa: E402
    BlockingNotSupported,
    DecisionHandle,
    DecisionOption,
    HumanDecision,
    InvalidEvidenceEvent,
    OrchestrationPort,
    pending_decisions,
)
from validate import load_schema  # noqa: E402

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: str = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + detail if detail else ''}")


# ---------------------------------------------------------------------------
# Stub transport: no network, scriptable resolution timing and answer content.
# ---------------------------------------------------------------------------


class StubTransport:
    def __init__(
        self,
        *,
        answer: dict[str, Any] | None = None,
        resolve_after_polls: int = 0,
    ) -> None:
        self._next_work_item = 1
        self._decisions: dict[str, list[dict[str, str]]] = {}
        self._decisions_by_key: dict[tuple[str, str], str] = {}
        self._decision_issue_ids: dict[str, str] = {}
        self._poll_counts: dict[str, int] = {}
        self._answer = answer
        self._resolve_after_polls = resolve_after_polls

    def create_work_item(self, *, title: str, parent_issue_id: str) -> str:
        work_item = f"stub-work-{self._next_work_item}"
        self._next_work_item += 1
        return work_item

    def create_decision(
        self, *, issue_id: str, prompt: str, options: Sequence[dict[str, str]], request_key: str
    ) -> str:
        # Models the real control plane's deduplication on `idempotencyKey`: posting the same
        # key against the same issue returns the interaction that already exists rather than
        # creating a second one (adapters/paperclip/transport.py). A stub that minted a fresh
        # id per call would let the port claim a retry guarantee the platform does not
        # actually give, and would equally hide the opposite defect — a new attempt resolving
        # to an old decision — which is the one PRO-18 found.
        key = (issue_id, request_key)
        if key in self._decisions_by_key:
            return self._decisions_by_key[key]
        decision_id = f"stub-decision-{len(self._decisions) + 1}"
        self._decisions_by_key[key] = decision_id
        self._decisions[decision_id] = list(options)
        self._decision_issue_ids[decision_id] = issue_id
        self._poll_counts[decision_id] = 0
        return decision_id

    def poll_decision(self, *, decision_id: str, issue_id: str) -> dict[str, Any] | None:
        # The real transport can only list interactions scoped to the issue they were opened
        # against (adapters/paperclip/transport.py); a caller passing the wrong issue id is
        # exactly the bug that shape prevents, so the stub holds the same line.
        if self._decision_issue_ids[decision_id] != issue_id:
            raise AssertionError(
                f"poll_decision: decision {decision_id!r} was opened against issue "
                f"{self._decision_issue_ids[decision_id]!r}, not {issue_id!r}"
            )
        self._poll_counts[decision_id] += 1
        if self._poll_counts[decision_id] <= self._resolve_after_polls:
            return None
        if self._answer is not None:
            return self._answer
        first = self._decisions[decision_id][0]
        return {"option_id": first["id"], "responder": "stub-human", "reason": None}


# ---------------------------------------------------------------------------
# Adapter factories under test.
# ---------------------------------------------------------------------------


def make_fake(trail_path: Path) -> OrchestrationPort:
    return FakeAdapter(trail_path=trail_path, project="contract-case", run="run-1", core_version="0.0.0-test")


def make_paperclip(trail_path: Path, **transport_kwargs: Any) -> OrchestrationPort:
    transport = StubTransport(**transport_kwargs)
    return PaperclipAdapter(
        transport=transport,
        issue_id="issue-root",
        trail_path=trail_path,
        project="contract-case",
        run="run-1",
        core_version="0.0.0-test",
    )


ADAPTERS: dict[str, Callable[[Path], OrchestrationPort]] = {
    "fake": make_fake,
    "paperclip (stub transport)": make_paperclip,
}


# ---------------------------------------------------------------------------
# Contract cases. Each takes a fresh trail_path and an adapter factory, and is run against
# every adapter in ADAPTERS so a label always says which adapter failed.
# ---------------------------------------------------------------------------


def case_accept_create_work_item_returns_stable_distinct_ids(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    port = make(tmp / "trail.jsonl")
    first = port.create_work_item(title="first thing")
    second = port.create_work_item(title="second thing", parent=first)
    record(bool(first) and isinstance(first, str), f"{label}: create_work_item returns a non-empty string id")
    record(first != second, f"{label}: two calls to create_work_item return distinct ids", f"both were {first!r}")


def case_reject_create_work_item_empty_title(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    port = make(tmp / "trail.jsonl")
    try:
        port.create_work_item(title="")
        record(False, f"{label}: create_work_item('') must raise", "it returned normally")
    except ValueError:
        record(True, f"{label}: create_work_item('') must raise")
    except Exception as exc:  # noqa: BLE001 — a crash is a failure, not a rejection
        record(False, f"{label}: create_work_item('') must raise ValueError, not crash", f"raised {type(exc).__name__}: {exc}")


def _trail_events(trail_path: Path, event_type: str | None = None) -> list[dict[str, Any]]:
    if not trail_path.exists():
        return []
    events = [json.loads(line) for line in trail_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [e for e in events if event_type is None or e.get("type") == event_type]


def case_accept_open_then_resume_returns_offered_option(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    """The amended contract (ADR-0002, M1-10): open returns a handle without blocking, and
    resume returns the answer."""
    trail_path = tmp / "trail.jsonl"
    port = make(trail_path)
    options = [DecisionOption(id="ship", label="Ship it"), DecisionOption(id="hold", label="Hold")]
    handle = port.open_human_decision(request_key="attempt-ship", prompt="Ship the release?", options=options, stage="release")
    record(isinstance(handle, DecisionHandle), f"{label}: open_human_decision returns a DecisionHandle")
    record(bool(handle.id), f"{label}: the handle carries a non-empty decision id")
    record(handle.option_ids == ("ship", "hold"), f"{label}: the handle carries the offered option ids", str(handle.option_ids))

    decision = port.resume_human_decision(handle)
    record(isinstance(decision, HumanDecision), f"{label}: resume_human_decision returns a HumanDecision once answered")
    if decision is not None:
        record(
            decision.option_id in {"ship", "hold"},
            f"{label}: the returned option_id is one of the offered options",
            f"got {decision.option_id!r}",
        )


def case_accept_open_and_answer_are_each_recorded_once(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    """Both halves land in the trail, exactly once each, and both satisfy the schema.

    The "once" half is the point: `resume_human_decision` is designed to be called on every
    later run until the answer arrives, so recording the answered event per call would make
    the ledger's human-intervention count measure polling frequency. Same defect shape as
    the override count that counted apply runs (ADR-0001)."""
    trail_path = tmp / "trail.jsonl"
    port = make(trail_path)
    handle = port.open_human_decision(
        request_key="attempt-approve",
        prompt="Approve?",
        options=[DecisionOption(id="yes", label="Yes"), DecisionOption(id="no", label="No")],
        stage="release",
    )
    requested = _trail_events(trail_path, "human.decision_requested")
    record(len(requested) == 1, f"{label}: open_human_decision records exactly one human.decision_requested", f"got {len(requested)}")

    port.resume_human_decision(handle)
    port.resume_human_decision(handle)
    port.resume_human_decision(handle)
    answered = _trail_events(trail_path, "human.decision_answered")
    record(
        len(answered) == 1,
        f"{label}: three resume calls after the answer record human.decision_answered exactly once",
        f"got {len(answered)}",
    )

    validator = load_schema("evidence/schema/event.schema.json")
    for event in requested + answered:
        errors = list(validator.iter_errors(event))
        record(not errors, f"{label}: {event.get('type')} satisfies evidence/schema/event.schema.json", str(errors))
    if answered:
        record(
            answered[0]["decision"].get("selected_option_id") in {"yes", "no"},
            f"{label}: the answered event names the option the human chose",
            str(answered[0].get("decision")),
        )
        record(
            answered[0]["decision"]["id"] == requested[0]["decision"]["id"],
            f"{label}: requested and answered share one decision id, so they correlate",
        )


def case_accept_handle_round_trips_through_the_trail(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    """The handle must survive the process that created it — that is the whole reason the
    split exists. `pending_decisions` reads the trail, not memory."""
    trail_path = tmp / "trail.jsonl"
    port = make(trail_path)
    handle = port.open_human_decision(request_key="attempt-proceed", prompt="Proceed?", options=[DecisionOption(id="go", label="Go")], stage="release")

    recovered = pending_decisions(trail_path)
    record(len(recovered) == 1, f"{label}: an opened, unanswered decision is pending in the trail", f"got {len(recovered)}")
    if recovered:
        record(recovered[0] == handle, f"{label}: the recovered handle equals the one open returned", f"{recovered[0]} != {handle}")
        # Resuming from the *recovered* handle, not the original: this is what a later run has.
        decision = port.resume_human_decision(recovered[0])
        record(decision is not None and decision.option_id == "go", f"{label}: a recovered handle resumes to the answer")

    record(pending_decisions(trail_path) == [], f"{label}: an answered decision is no longer pending", str(pending_decisions(trail_path)))


def case_accept_retrying_one_attempt_reuses_its_handle(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    """Same `request_key`, repeated opens: one handle, one request event (PRO-18).

    A fresh adapter instance per open, because that is what a retry is here — a later
    heartbeat constructs its own adapter and knows nothing but the trail path and its own
    request key. Run against every adapter deliberately: the fake's platform has no
    deduplication at all, so if this only passes against the Paperclip stub, the guarantee
    belongs to Paperclip rather than to the port."""
    trail_path = tmp / "trail.jsonl"
    options = [DecisionOption(id="approve", label="Approve"), DecisionOption(id="reject", label="Reject")]
    handles = [
        make(trail_path).open_human_decision(
            request_key="approve-release:commit-aaa",
            prompt="Approve the release?",
            options=options,
            stage="release",
        )
        for _ in range(3)
    ]
    record(
        len({h.id for h in handles}) == 1,
        f"{label}: three opens of one request_key return one decision handle",
        f"got ids {sorted({h.id for h in handles})}",
    )
    record(handles[0] == handles[-1], f"{label}: the retried handle is equal, not merely same-id", f"{handles[0]} != {handles[-1]}")
    requested = _trail_events(trail_path, "human.decision_requested")
    record(
        len(requested) == 1,
        f"{label}: three opens of one request_key record exactly one human.decision_requested",
        f"got {len(requested)}",
    )
    if requested:
        record(
            requested[0]["decision"].get("request_key") == "approve-release:commit-aaa",
            f"{label}: the request event carries the attempt's request_key",
            str(requested[0].get("decision")),
        )
    record(
        len(pending_decisions(trail_path)) == 1,
        f"{label}: the retried attempt is one pending decision, not three",
        str(pending_decisions(trail_path)),
    )


def case_accept_a_new_attempt_with_identical_wording_is_a_new_decision(
    tmp: Path, make: Callable[[Path], OrchestrationPort], label: str
) -> None:
    """The half that content-hashed identity got wrong (PRO-18).

    `approve-release` asks the same sentence every time. A second attempt — after a rejection
    and rework, against a different commit — differs from the first in nothing a hash of the
    question could see. It must still be a decision of its own, answered on its own.

    This case holds the line every adapter owes: two attempts, two decisions, two request
    events, and an answer that lands against the attempt it belongs to. That the *platform*
    must not hand back an already-answered decision is the same defect one layer down, and is
    `case_an_earlier_approval_cannot_satisfy_a_later_attempt` — it needs a control plane that
    survives between runs, which the per-adapter factories here deliberately do not provide."""
    trail_path = tmp / "trail.jsonl"
    port = make(trail_path)
    options = [DecisionOption(id="approve", label="Approve"), DecisionOption(id="reject", label="Reject")]
    first = port.open_human_decision(
        request_key="approve-release:commit-aaa",
        prompt="Approve the release?",
        options=options,
        stage="release",
    )
    answered_first = port.resume_human_decision(first)

    second = port.open_human_decision(
        request_key="approve-release:commit-bbb",
        prompt="Approve the release?",
        options=options,
        stage="release",
    )
    record(
        second.id != first.id,
        f"{label}: a new request_key with identical wording opens a different decision",
        f"both were {first.id!r}",
    )
    requested = _trail_events(trail_path, "human.decision_requested")
    record(len(requested) == 2, f"{label}: two attempts record two request events", f"got {len(requested)}")
    record(
        answered_first is not None and len(_trail_events(trail_path, "human.decision_answered")) == 1,
        f"{label}: answering the first attempt records one answer, against the first decision only",
    )
    answered = _trail_events(trail_path, "human.decision_answered")
    if answered:
        record(
            answered[0]["decision"]["id"] == first.id,
            f"{label}: the recorded answer belongs to the attempt that was actually answered",
            f"answered {answered[0]['decision']['id']!r}, expected {first.id!r}",
        )


def case_reject_reusing_a_request_key_for_a_different_question(
    tmp: Path, make: Callable[[Path], OrchestrationPort], label: str
) -> None:
    """A key too coarse to tell two decisions apart would hand the second caller the first
    one's handle, and the human would answer a question nobody asked them. The key cannot
    detect its own collisions, so the port checks the question instead."""
    trail_path = tmp / "trail.jsonl"
    port = make(trail_path)
    port.open_human_decision(
        request_key="release-gate",
        prompt="Approve the release?",
        options=[DecisionOption(id="approve", label="Approve"), DecisionOption(id="reject", label="Reject")],
        stage="release",
    )
    try:
        port.open_human_decision(
            request_key="release-gate",
            prompt="Roll back the release?",
            options=[DecisionOption(id="approve", label="Approve"), DecisionOption(id="reject", label="Reject")],
            stage="release",
        )
        record(False, f"{label}: one request_key reused for a different question must raise", "it returned normally")
    except ValueError:
        record(True, f"{label}: one request_key reused for a different question must raise")
    except Exception as exc:  # noqa: BLE001 — a crash is a failure, not a rejection
        record(
            False,
            f"{label}: a reused request_key must raise ValueError, not crash",
            f"raised {type(exc).__name__}: {exc}",
        )
    record(
        len(_trail_events(trail_path, "human.decision_requested")) == 1,
        f"{label}: the refused open records nothing",
    )


def case_reject_open_human_decision_without_a_request_key(
    tmp: Path, make: Callable[[Path], OrchestrationPort], label: str
) -> None:
    """Required, not defaulted: there is no value the port could pick that is not either a
    duplicate of every retry or a collision with every repeat of the same question."""
    port = make(tmp / "trail.jsonl")
    for bad, description in ((" ", "blank"), ("", "empty")):
        try:
            port.open_human_decision(
                request_key=bad, prompt="Approve?", options=[DecisionOption(id="yes", label="Yes")]
            )
            record(False, f"{label}: a {description} request_key must raise", "it returned normally")
        except ValueError:
            record(True, f"{label}: a {description} request_key must raise")
        except Exception as exc:  # noqa: BLE001
            record(
                False,
                f"{label}: a {description} request_key must raise ValueError, not crash",
                f"raised {type(exc).__name__}: {exc}",
            )


def case_reject_open_human_decision_no_options(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    port = make(tmp / "trail.jsonl")
    try:
        port.open_human_decision(request_key="attempt-anything", prompt="Anything?", options=[])
        record(False, f"{label}: open_human_decision with no options must raise", "it returned normally")
    except ValueError:
        record(True, f"{label}: open_human_decision with no options must raise")
    except Exception as exc:  # noqa: BLE001 — a crash is a failure, not a rejection
        record(
            False,
            f"{label}: open_human_decision with no options must raise ValueError, not crash",
            f"raised {type(exc).__name__}: {exc}",
        )


def case_reject_open_human_decision_duplicate_option_ids(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    """Two options sharing an id makes the answer ambiguous, and the handle's option list is
    what a resuming run validates against."""
    port = make(tmp / "trail.jsonl")
    try:
        port.open_human_decision(
            request_key="attempt-which",
            prompt="Which?",
            options=[DecisionOption(id="same", label="First"), DecisionOption(id="same", label="Second")],
        )
        record(False, f"{label}: duplicate option ids must raise", "it returned normally")
    except ValueError:
        record(True, f"{label}: duplicate option ids must raise")
    except Exception as exc:  # noqa: BLE001
        record(False, f"{label}: duplicate option ids must raise ValueError, not crash", f"raised {type(exc).__name__}: {exc}")


def case_reject_open_human_decision_empty_prompt(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    port = make(tmp / "trail.jsonl")
    try:
        port.open_human_decision(request_key="attempt-blank-prompt", prompt="   ", options=[DecisionOption(id="a", label="A")])
        record(False, f"{label}: an empty prompt must raise", "it returned normally")
    except ValueError:
        record(True, f"{label}: an empty prompt must raise")
    except Exception as exc:  # noqa: BLE001
        record(False, f"{label}: an empty prompt must raise ValueError, not crash", f"raised {type(exc).__name__}: {exc}")


def case_reject_adapter_returning_unknown_option_id(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    # Exercises the port's own validation, not adapter-specific misbehaviour: a FakeAdapter
    # with an injected `decide` lets us prove the base class actually checks the answer it
    # gets back, for every adapter, rather than trusting it.
    trail_path = tmp / "trail.jsonl"
    port = FakeAdapter(
        trail_path=trail_path,
        decide=lambda _p, _opts: HumanDecision(option_id="not-an-offered-option"),
    )
    handle = port.open_human_decision(request_key="attempt-x", prompt="x", options=[DecisionOption(id="a", label="A")])
    try:
        port.resume_human_decision(handle)
        record(False, "port: an adapter returning an unoffered option_id must raise", "it returned normally")
    except ValueError:
        record(True, "port: an adapter returning an unoffered option_id must raise")
    except Exception as exc:  # noqa: BLE001 — a crash is a failure, not a rejection
        record(
            False,
            "port: an adapter returning an unoffered option_id must raise ValueError, not crash",
            f"raised {type(exc).__name__}: {exc}",
        )
    record(
        _trail_events(trail_path, "human.decision_answered") == [],
        "port: a rejected answer records no human.decision_answered event",
    )


def case_accept_record_evidence_appends_one_valid_line(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    trail_path = tmp / "trail.jsonl"
    port = make(trail_path)
    port.record_evidence({"type": "artifact.produced", "artifact": {"kind": "doc", "path": "docs/x.md"}})

    lines = [line for line in trail_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    record(len(lines) == 1, f"{label}: record_evidence appends exactly one JSONL line", f"got {len(lines)}")
    if not lines:
        return  # Nothing was written at all — the one assertion above already says so.

    validator = load_schema("evidence/schema/event.schema.json")
    event = json.loads(lines[0])
    errors = list(validator.iter_errors(event))
    record(not errors, f"{label}: the recorded event satisfies evidence/schema/event.schema.json", str(errors))
    record(event.get("project") == "contract-case", f"{label}: the recorded event carries the adapter's project")


def case_reject_record_evidence_schema_invalid_event(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    """PRO-26: an event that fails evidence/schema/event.schema.json must raise at
    `record_evidence` and must not reach the trail.

    `actor` is `additionalProperties: false` (id, role, model are not among the allowed
    keys) — this is the exact shape the PRO-25 stage-runner demonstration produced by
    passing `actor={"kind": "agent", "id": "pro-25-demo"}` straight through from a caller,
    and which the port used to accept without complaint. The trail is append-only
    (ADR-0003): once a bad line like this is written, `tools/validate.py` is the only thing
    that ever notices, and by then it cannot be removed. This case proves the defect is
    caught before the write, not just reported after it.
    """
    trail_path = tmp / "trail.jsonl"
    port = make(trail_path)
    before = trail_path.read_text(encoding="utf-8") if trail_path.exists() else ""
    try:
        port.record_evidence(
            {
                "type": "stage.entered",
                "stage": "discovery",
                "actor": {"kind": "agent", "id": "pro-25-demo"},
            }
        )
        record(False, f"{label}: record_evidence with a schema-invalid actor must raise", "it returned normally")
    except InvalidEvidenceEvent:
        record(True, f"{label}: record_evidence with a schema-invalid actor must raise InvalidEvidenceEvent")
    except Exception as exc:  # noqa: BLE001 — a crash of the wrong shape is still a failure
        record(
            False,
            f"{label}: record_evidence with a schema-invalid actor must raise InvalidEvidenceEvent, not crash",
            f"raised {type(exc).__name__}: {exc}",
        )
    after = trail_path.read_text(encoding="utf-8") if trail_path.exists() else ""
    record(
        after == before,
        f"{label}: a rejected event leaves the evidence trail byte-for-byte unchanged",
        f"before={before!r} after={after!r}",
    )


def case_reject_record_evidence_invalid_timestamp(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    """A date-time schema annotation alone must not let an invalid trail line through."""
    trail_path = tmp / "trail.jsonl"
    port = make(trail_path)
    before = trail_path.read_bytes() if trail_path.exists() else b""
    try:
        port.record_evidence({"type": "stage.entered", "stage": "discovery", "at": "not-a-date"})
        record(False, f"{label}: invalid timestamp must be refused before append")
    except InvalidEvidenceEvent as exc:
        record("RFC 3339" in str(exc), f"{label}: invalid timestamp names the format problem", str(exc))
    after = trail_path.read_bytes() if trail_path.exists() else b""
    record(after == before, f"{label}: invalid timestamp leaves the trail unchanged")


def case_accept_report_cost_uses_current_work_item(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    trail_path = tmp / "trail.jsonl"
    port = make(trail_path)
    work_item = port.create_work_item(title="billable thing")
    port.report_cost(amount=1.25, currency="USD")

    lines = [json.loads(line) for line in trail_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    cost_events = [e for e in lines if e.get("type") == "cost.sampled"]
    record(len(cost_events) == 1, f"{label}: report_cost emits exactly one cost.sampled event", f"got {len(cost_events)}")
    if cost_events:
        record(
            cost_events[0].get("work_item") == work_item,
            f"{label}: the cost event is attached to the current work item",
            f"got {cost_events[0].get('work_item')!r}, expected {work_item!r}",
        )
        record(cost_events[0]["cost"]["amount"] == 1.25, f"{label}: the cost amount round-trips")


def case_reject_report_cost_without_a_work_item(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    port = make(tmp / "trail.jsonl")
    try:
        port.report_cost(amount=1.0)
        record(False, f"{label}: report_cost with no current work item must raise", "it returned normally")
    except ValueError:
        record(True, f"{label}: report_cost with no current work item must raise")
    except Exception as exc:  # noqa: BLE001 — a crash is a failure, not a rejection
        record(
            False,
            f"{label}: report_cost with no current work item must raise ValueError, not crash",
            f"raised {type(exc).__name__}: {exc}",
        )


CASES: list[Callable[[Path, Callable[[Path], OrchestrationPort], str], None]] = [
    case_accept_create_work_item_returns_stable_distinct_ids,
    case_reject_create_work_item_empty_title,
    case_accept_open_then_resume_returns_offered_option,
    case_accept_open_and_answer_are_each_recorded_once,
    case_accept_handle_round_trips_through_the_trail,
    case_accept_retrying_one_attempt_reuses_its_handle,
    case_accept_a_new_attempt_with_identical_wording_is_a_new_decision,
    case_reject_reusing_a_request_key_for_a_different_question,
    case_reject_open_human_decision_without_a_request_key,
    case_reject_open_human_decision_no_options,
    case_reject_open_human_decision_duplicate_option_ids,
    case_reject_open_human_decision_empty_prompt,
    case_accept_record_evidence_appends_one_valid_line,
    case_reject_record_evidence_schema_invalid_event,
    case_reject_record_evidence_invalid_timestamp,
    case_accept_report_cost_uses_current_work_item,
    case_reject_report_cost_without_a_work_item,
]


def case_pending_decision_resumes_to_none_then_to_the_answer(
    tmp: Path, port: OrchestrationPort, settle: Callable[[DecisionHandle], None], label: str
) -> None:
    """The state the old contract could not express: asked, not yet answered.

    `resume` returning None is an ordinary outcome, not an error and not a timeout. Nothing
    is recorded for it — a decision nobody has answered is not a human intervention."""
    trail_path = Path(port._trail_path)  # noqa: SLF001 — asserting on the trail this port writes
    handle = port.open_human_decision(
        request_key="attempt-pending",
        prompt="Proceed?",
        options=[DecisionOption(id="yes", label="Yes"), DecisionOption(id="no", label="No")],
        stage="release",
    )
    first = port.resume_human_decision(handle)
    record(first is None, f"{label}: resume before the human answers returns None", f"got {first!r}")
    record(
        _trail_events(trail_path, "human.decision_answered") == [],
        f"{label}: an unanswered decision records no human.decision_answered event",
    )
    record(len(pending_decisions(trail_path)) == 1, f"{label}: it stays pending in the trail")

    settle(handle)

    second = port.resume_human_decision(handle)
    record(second is not None, f"{label}: resume after the human answers returns the decision")
    record(len(_trail_events(trail_path, "human.decision_answered")) == 1, f"{label}: now exactly one answered event exists")
    record(pending_decisions(trail_path) == [], f"{label}: and it is no longer pending")


class ControlPlaneStub:
    """One control plane across many runs: deduplicates on the key, and only answers what a
    human actually answered.

    `StubTransport` above is rebuilt per adapter instance, which is right for the cases that
    exercise the port's own trail bookkeeping but wrong for this one — the PRO-18 defect was
    *in the platform's* notion of decision identity, and a transport that forgets everything
    between runs cannot carry it. This one persists, so "the platform handed back a decision
    it had already answered" is a thing the test can actually observe.
    """

    def __init__(self) -> None:
        self.by_key: dict[tuple[str, str], str] = {}
        self.answers: dict[str, dict[str, Any]] = {}
        self.created = 0

    def create_work_item(self, *, title: str, parent_issue_id: str) -> str:
        return "stub-work-1"

    def create_decision(
        self, *, issue_id: str, prompt: str, options: Sequence[dict[str, str]], request_key: str
    ) -> str:
        key = (issue_id, request_key)
        if key in self.by_key:
            return self.by_key[key]
        self.created += 1
        decision_id = f"interaction-{self.created}"
        self.by_key[key] = decision_id
        return decision_id

    def poll_decision(self, *, decision_id: str, issue_id: str) -> dict[str, Any] | None:
        return self.answers.get(decision_id)


def case_an_earlier_approval_cannot_satisfy_a_later_attempt(tmp: Path) -> None:
    """PRO-18, against a control plane that remembers: a release approved, then reworked, then
    put up for approval again must wait for a second answer.

    Before `request_key`, the platform's idempotency key was a digest of the prompt and option
    ids. `approve-release` asks the same words every time, so the second attempt hashed to the
    first one's key, the control plane returned the already-answered interaction, and
    `resume_human_decision` returned the previous approval on its first call — a changed
    release shipping on an approval given for a different commit. This is the regression."""
    trail_path = tmp / "trail.jsonl"
    transport = ControlPlaneStub()

    def run() -> PaperclipAdapter:
        """A fresh adapter per run, sharing only the trail and the control plane."""
        return PaperclipAdapter(
            transport=transport,
            issue_id="issue-root",
            trail_path=trail_path,
            project="contract-case",
            run="run-1",
            core_version="0.0.0-test",
        )

    options = [DecisionOption(id="approve", label="Approve"), DecisionOption(id="reject", label="Reject")]
    prompt = "Approve the release?"

    first = run().open_human_decision(
        request_key="approve-release:commit-aaa", prompt=prompt, options=options, stage="release"
    )
    transport.answers[first.id] = {"option_id": "approve", "responder": "sponsor", "reason": "rc1 is fine"}
    answered_first = run().resume_human_decision(first)
    record(
        answered_first is not None and answered_first.option_id == "approve",
        "stale-approval: the first attempt is approved",
        str(answered_first),
    )

    # Rejection, rework, a different commit — and the same sentence put to the human again.
    second = run().open_human_decision(
        request_key="approve-release:commit-bbb", prompt=prompt, options=options, stage="release"
    )
    record(
        second.id != first.id,
        "stale-approval: a second attempt gets its own decision on the platform, not the "
        "answered one back",
        f"both were {first.id!r}",
    )
    resumed = run().resume_human_decision(second)
    record(
        resumed is None,
        "stale-approval: the second attempt is unanswered until a human answers IT — an "
        "earlier approval must not satisfy it",
        f"got {resumed!r}, which is the previous commit's approval",
    )
    record(
        len(_trail_events(trail_path, "human.decision_answered")) == 1,
        "stale-approval: nothing is recorded as answered for an attempt nobody answered",
    )

    # And the second attempt still works normally once it IS answered.
    transport.answers[second.id] = {"option_id": "reject", "responder": "sponsor", "reason": "rc2 regressed"}
    settled = run().resume_human_decision(second)
    record(
        settled is not None and settled.option_id == "reject",
        "stale-approval: the second attempt resolves to its own answer, which may differ from "
        "the first's",
        str(settled),
    )
    answered = _trail_events(trail_path, "human.decision_answered")
    record(
        [e["decision"]["id"] for e in answered] == [first.id, second.id],
        "stale-approval: the trail records one answer per attempt, in order",
        str([e["decision"]["id"] for e in answered]),
    )
    record(
        [e["decision"]["request_key"] for e in answered]
        == ["approve-release:commit-aaa", "approve-release:commit-bbb"],
        "stale-approval: each answer names the attempt it answers",
        str([e["decision"].get("request_key") for e in answered]),
    )


def case_retry_across_runs_opens_one_decision_on_the_platform(tmp: Path) -> None:
    """The other direction, same control plane: retrying one attempt must not leave the human
    a second card to answer.

    The port's trail check already prevents a second *request event*; this is about the
    platform. `request_key` is the interaction's idempotency key, so a retry that gets past
    the trail check — a trail that was never written because the run died mid-flight, a
    concurrent run — still lands on one interaction."""
    trail_path = tmp / "trail.jsonl"
    transport = ControlPlaneStub()
    options = [DecisionOption(id="approve", label="Approve"), DecisionOption(id="reject", label="Reject")]

    ids = []
    for run_index in range(4):
        # A fresh trail each time models the worst case: every run believes it is the first,
        # so the port's own deduplication contributes nothing and only the key is left.
        adapter = PaperclipAdapter(
            transport=transport,
            issue_id="issue-root",
            trail_path=tmp / f"trail-{run_index}.jsonl",
            project="contract-case",
            run=f"run-{run_index}",
            core_version="0.0.0-test",
        )
        ids.append(
            adapter.open_human_decision(
                request_key="approve-release:commit-aaa",
                prompt="Approve the release?",
                options=options,
                stage="release",
            ).id
        )

    record(
        len(set(ids)) == 1,
        "retry-on-platform: four runs retrying one attempt against a trail-less restart still "
        "open one interaction, because the key is the platform's idempotency key",
        f"got {sorted(set(ids))}",
    )
    record(
        transport.created == 1,
        "retry-on-platform: the control plane created exactly one decision",
        f"created {transport.created}",
    )


def case_paperclip_targets_configured_issue_regardless_of_lifecycle_work_item(tmp: Path) -> None:
    """PRO-44: `delivery run` wires this adapter in by giving it one `issue_id` at construction
    and then driving it through `delivery.stage_runner.run_stage`, which calls
    `open_human_decision(..., work_item=work_item, ...)` with the delivery-lifecycle work item
    string (`--work-item`, `"run"` by default) on every call — that argument is
    `OrchestrationPort`'s own generic contract (a trail-scoping label), not a Paperclip concept,
    and nothing in this wiring ever calls `create_work_item` to mint a real per-stage issue
    (PRO-44's explicit non-goals: no second forge, no mirroring evidence).

    Before PRO-44, `_do_open_human_decision`/`_do_resume_human_decision` read that argument as
    an issue-id override (`work_item or self._issue_id` / `handle.work_item or self._issue_id`),
    so every decision this wiring opens would have been sent to whatever string `--work-item`
    happened to be, never to the one issue `delivery run --paperclip-issue-id` actually names.
    This plants exactly that shape — a non-None `work_item` that is not a real issue id — and
    checks the platform call still lands on the configured issue. Reverting the adapter's fix
    (restoring `work_item or self._issue_id` / `handle.work_item or self._issue_id`) makes this
    case fail, with the stub's recorded issue id `"run"` instead of `"issue-root"`."""
    trail_path = tmp / "trail.jsonl"
    transport = StubTransport()
    port = PaperclipAdapter(
        transport=transport,
        issue_id="issue-root",
        trail_path=trail_path,
        project="contract-case",
        run="run-1",
        core_version="0.0.0-test",
    )
    handle = port.open_human_decision(
        request_key="attempt-work-item-is-not-an-issue",
        prompt="Approve?",
        options=[DecisionOption(id="approve", label="Approve")],
        work_item="run",  # delivery's own --work-item default — never a Paperclip issue id
        stage="requirements",
    )
    record(
        transport._decision_issue_ids.get(handle.id) == "issue-root",  # noqa: SLF001
        "paperclip: open_human_decision targets the configured issue_id even when a non-None, "
        "non-issue work_item is supplied",
        f"got {transport._decision_issue_ids.get(handle.id)!r}",
    )
    answer = port.resume_human_decision(handle)
    record(
        answer is not None,
        "paperclip: resume_human_decision polls the same configured issue the decision was "
        "opened against, and resolves it",
        str(answer),
    )


def case_paperclip_refuses_to_pretend_it_can_block(tmp: Path) -> None:
    """The M1-3 finding, now a control instead of a docstring: an adapter whose platform
    answers on a later run must refuse `await_human_decision` rather than degrade into a
    sleep loop."""
    port = make_paperclip(tmp / "trail.jsonl")
    record(port.supports_blocking is False, "paperclip: declares supports_blocking = False")
    try:
        port.await_human_decision(request_key="attempt-await", prompt="Proceed?", options=[DecisionOption(id="yes", label="Yes")])
        record(False, "paperclip: await_human_decision must be refused", "it returned normally")
    except BlockingNotSupported:
        record(True, "paperclip: await_human_decision raises BlockingNotSupported")
    except Exception as exc:  # noqa: BLE001
        record(False, "paperclip: await_human_decision must raise BlockingNotSupported", f"raised {type(exc).__name__}: {exc}")
    record(
        _trail_events(tmp / "trail.jsonl", "human.decision_requested") == [],
        "paperclip: a refused await opens no decision — nothing is left dangling on the platform",
    )


def case_fake_may_block_because_it_honestly_can(tmp: Path) -> None:
    port = make_fake(tmp / "trail.jsonl")
    record(port.supports_blocking is True, "fake: declares supports_blocking = True")
    decision = port.await_human_decision(request_key="attempt-await", prompt="Proceed?", options=[DecisionOption(id="yes", label="Yes")])
    record(decision.option_id == "yes", "fake: await_human_decision returns the answer", str(decision))
    record(
        len(_trail_events(tmp / "trail.jsonl", "human.decision_answered")) == 1,
        "fake: the blocking helper still records exactly one answered event",
    )


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="orchestration-port-test-") as tmp_str:
        tmp = Path(tmp_str)
        for adapter_label, factory in ADAPTERS.items():
            for i, case in enumerate(CASES):
                case_dir = tmp / f"{adapter_label.split()[0]}-{i}"
                case_dir.mkdir()
                case(case_dir, factory, adapter_label)

        (tmp / "unknown-option").mkdir()
        case_reject_adapter_returning_unknown_option_id(tmp / "unknown-option", make_fake, "fake")

        # The pending case, once per adapter, with the adapter-specific way a human answers.
        (tmp / "pending-fake").mkdir()
        fake_pending = FakeAdapter(
            trail_path=tmp / "pending-fake" / "trail.jsonl",
            project="contract-case",
            run="run-1",
            core_version="0.0.0-test",
            decide=lambda _p, _opts: None,
        )
        case_pending_decision_resumes_to_none_then_to_the_answer(
            tmp / "pending-fake", fake_pending, lambda h: fake_pending.answer(h.id, "yes"), "fake"
        )

        (tmp / "pending-paperclip").mkdir()
        # resolve_after_polls=1: the stub reports unanswered on the first poll and answered
        # on the second, which is the two-run shape this whole amendment is about.
        paperclip_pending = make_paperclip(tmp / "pending-paperclip" / "trail.jsonl", resolve_after_polls=1)
        case_pending_decision_resumes_to_none_then_to_the_answer(
            tmp / "pending-paperclip", paperclip_pending, lambda _h: None, "paperclip (stub transport)"
        )

        # PRO-18, against a control plane that persists across runs rather than one rebuilt
        # per adapter — decision-attempt identity is a property of the platform too.
        (tmp / "stale-approval").mkdir()
        case_an_earlier_approval_cannot_satisfy_a_later_attempt(tmp / "stale-approval")
        (tmp / "retry-on-platform").mkdir()
        case_retry_across_runs_opens_one_decision_on_the_platform(tmp / "retry-on-platform")

        (tmp / "pc-issue-targeting").mkdir()
        case_paperclip_targets_configured_issue_regardless_of_lifecycle_work_item(tmp / "pc-issue-targeting")

        (tmp / "pc-no-block").mkdir()
        case_paperclip_refuses_to_pretend_it_can_block(tmp / "pc-no-block")
        (tmp / "fake-block").mkdir()
        case_fake_may_block_because_it_honestly_can(tmp / "fake-block")

    if failures:
        print(f"test_orchestration_port: {len(failures)} failure(s), {passes} passed\n")
        for f in failures:
            print(f"  FAIL {f}")
        print(
            "\nA failure here means the port contract diverges between adapters, or an "
            "adapter is trusted without being checked (ADR-0002)."
        )
        return 1

    print(f"test_orchestration_port: clean — {passes} assertion(s) across {len(ADAPTERS)} adapter(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
