"""Bounded, read-only activity projection over coordinator-owned local evidence."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import stat

from delivery.work import CHECK_DIRECTORY, WorkError

TAIL_BYTES = 128 * 1024
EVENT_LIMIT = 50
ITEM_LIMIT = 30
OUTPUT_BYTES = 4096
ATTEMPT_DIRECTORY = re.compile(r"attempts/[0-9]{2}-(?:product_lead|engineer|qa)\Z")
ROLES = {"product_lead": "Product lead", "engineer": "Engineer", "qa": "Independent QA", "checks": "Project checks"}
STAGES = (("planning", "Planning"), ("scope", "Scope approval"), ("engineering", "Engineering"),
          ("checks", "Project checks"), ("qa", "Independent QA"), ("acceptance", "Candidate acceptance"))
EVENTS = {
    "run.closed_not_accepted": "Run closed without acceptance; original evidence preserved",
    "execution.not_started": "Execution did not start; no role call charged",
    "execution.uncertain": "Dispatch uncertain; reserved role call remains charged",
    "execution.retry_requested": "Runtime readiness retry requested",
    "browser.preflight_blocked": "Browser planning stopped at runtime readiness",
    "dependencies.requested": "Dependency review needed before engineering",
    "dependencies.review_prepared": "Exact dependency review prepared",
    "dependencies.install_requested": "Reviewed dependency installation requested",
    "dependencies.applied": "Dependency installation verified and recorded",
    "dependencies.recovered": "Dependency transaction recovery recorded",
    "run.created": "Planning requested", "scope.requested": "Scope ready for your review",
    "scope.approved": "Scope approved", "scope.revision_requested": "Scope changes requested",
    "implementation.submitted": "Implementation submitted",
    "checks.passed": "Project checks passed", "handoff.ready": "Candidate ready for your review",
    "handoff.accepted": "Candidate accepted", "run.interrupted": "Execution interrupted",
    "run.recovered": "Run recovered; review the next decision", "fix.requested": "Correction round requested",
    "run.blocked": "Run stopped at a blocker", "extension.proposed": "Capacity extension ready for review",
    "extension.approved": "Capacity extension approved", "prerequisite.operator_resolved": "Prerequisite marked resolved",
    "check.started": "Project check started", "check.finished": "Project check finished",
}


def _text(value, maximum=600):
    if not isinstance(value, str):
        return ""
    # Terminal escape/control bytes are not meaningful in this text-only view.
    value = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", value)
    value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", value)
    return value[:maximum]


def _tail(root: Path, relative: str):
    """Walk with directory FDs: neither a parent nor the leaf may be a symlink."""
    parts = Path(relative).parts
    if not parts or Path(relative).is_absolute() or any(p in {".", ".."} for p in parts):
        raise WorkError("Unsafe activity path.")
    descriptor = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in (*root.absolute().parts[1:], *parts[:-1]):
            next_descriptor = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = next_descriptor
        leaf = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=descriptor)
        try:
            info = os.fstat(leaf)
            if not stat.S_ISREG(info.st_mode):
                raise WorkError("Activity must be a regular local file.")
            offset = max(0, info.st_size - TAIL_BYTES)
            os.lseek(leaf, offset, os.SEEK_SET)
            data = os.read(leaf, min(info.st_size, TAIL_BYTES))
            if offset:
                # The first partial line is never parsed as an event.
                data = data.partition(b"\n")[2]
            return data, bool(offset)
        finally:
            os.close(leaf)
    finally:
        os.close(descriptor)


def _status(value, exit_code=None):
    if not isinstance(value, str):
        value = ""
    if value in {"in_progress", "running"}:
        return "running"
    if value in {"failed", "declined"} or (type(exit_code) is int and exit_code != 0):
        return "failed"
    if value in {"completed", "succeeded"}:
        return "completed"
    return "recorded"


def _role_items(root, attempt):
    relative = attempt.get("directory")
    if not isinstance(relative, str) or not ATTEMPT_DIRECTORY.fullmatch(relative):
        return [], True
    try:
        data, truncated = _tail(root, relative + "/stdout.jsonl")
    except FileNotFoundError:
        return [], False
    except (OSError, WorkError):
        return [], True
    records = {}
    # Complete lines only; an active writer may be halfway through a JSON event.
    lines = data.split(b"\n")[:-1]
    for index, line in enumerate(lines):
        try:
            event = json.loads(line)
        except (UnicodeDecodeError, ValueError):
            continue
        if not isinstance(event, dict) or not isinstance(event.get("type"), str):
            continue
        waiting_id = f"attempt-{attempt.get('number', 0)}:provider-capacity"
        if event['type'] == 'error':
            message = event.get('message')
            if (isinstance(message, str) and re.fullmatch(
                    r'Reconnecting\.\.\. [1-5]/5 \(Selected model is at capacity\. Please try a different model\.\)', message)):
                records[waiting_id] = {'id': waiting_id, 'kind': 'provider_wait',
                    'label': 'Waiting for AI capacity', 'status': 'waiting',
                    'output': 'The selected AI reports capacity pressure and is retrying. No new tool work has been observed since that notice.'}
            else:
                records.pop(waiting_id, None)
            continue
        if event['type'] in {'turn.completed', 'turn.failed'}:
            records.pop(waiting_id, None)
            continue
        if event['type'] not in {"item.started", "item.updated", "item.completed"}:
            continue
        item = event.get("item")
        if not isinstance(item, dict):
            continue
        kind = item.get("type")
        if not isinstance(kind, str):
            continue
        # Any new typed item is actual provider progress, even if its private
        # reasoning/tool payload must not be shown in the public activity view.
        records.pop(waiting_id, None)
        identifier = item.get("id")
        if not isinstance(identifier, str) or not identifier or len(identifier) > 160:
            identifier = str(index)
        identity = f"attempt-{attempt.get('number', 0)}:{identifier}"
        status = _status(item.get("status"), item.get("exit_code"))
        if kind == "command_execution":
            entry = {"id": identity, "kind": "command", "label": "Agent command", "status": status,
                     "command": _text(item.get("command"), 1000), "output": _text(item.get("aggregated_output")[-OUTPUT_BYTES:] if isinstance(item.get("aggregated_output"), str) else "", OUTPUT_BYTES)}
            truncated |= (isinstance(item.get("command"), str) and len(item["command"]) > 1000) or (isinstance(item.get("aggregated_output"), str) and len(item["aggregated_output"]) > OUTPUT_BYTES)
            if type(item.get("exit_code")) is int:
                entry["exit_code"] = item["exit_code"]
        elif kind == "agent_message":
            text = item.get("text")
            # Structured final reports are private artifacts; only their summary is useful here.
            if isinstance(text, str) and text.lstrip().startswith("{"):
                try:
                    report = json.loads(text)
                    text = report.get("summary", "") if isinstance(report, dict) else ""
                except ValueError:
                    text = ""
            if not _text(text):
                continue
            entry = {"id": identity, "kind": "message", "label": "Agent update", "status": "recorded", "output": _text(text)}
        elif kind in {"mcp_tool_call", "web_search", "file_change", "tool_call"}:
            # Tool arguments/results and patch contents can contain prompts or private context.
            labels = {"mcp_tool_call": "Agent used a tool", "web_search": "Agent searched", "file_change": "Agent changed files", "tool_call": "Agent used a tool"}
            entry = {"id": identity, "kind": "tool", "label": labels[kind], "status": status}
        else:
            continue  # reasoning, prompts and unknown future event types are never projected
        records[identity] = entry
    return list(records.values())[-ITEM_LIMIT:], truncated or len(records) > ITEM_LIMIT


def _stages(state, live):
    phase = state.get("phase")
    status = state.get("status")
    current = {"lead": "planning", "engineer": "engineering", "checks": "checks", "qa": "qa", "handoff": "acceptance"}.get(phase, "planning")
    events = [event for event in state.get("events", []) if isinstance(event, dict)]
    last_revision = max((i for i, event in enumerate(events) if event.get("event") == "scope.revision_requested"), default=-1)
    last_fix = max((i for i, event in enumerate(events) if event.get("event") == "fix.requested"), default=-1)
    names = {event.get("event") for event in events if isinstance(event.get("event"), str)}
    cycle = {event.get("event") for event in events[last_fix + 1:] if isinstance(event.get("event"), str)}
    completed = set()
    if any(event.get("event") == "scope.requested" for event in events[last_revision + 1:]):
        completed.add("planning")
    if "scope.approved" in names:
        completed.add("scope")
    if "implementation.submitted" in cycle:
        completed.add("engineering")
    if "checks.passed" in cycle:
        completed.add("checks")
    if "handoff.ready" in cycle:
        completed.add("qa")
    if "handoff.accepted" in names:
        completed.add("acceptance")
    result = []
    for key, label in STAGES:
        value = "completed" if key in completed else "pending"
        if key == current and key not in completed:
            if status == "blocked":
                value = "blocked"
            elif status == "interrupted":
                value = "interrupted"
            elif status == "running":
                value = "running" if live else "waiting"
        if (key == "engineering" and status == "awaiting_dependencies") or (key == "scope" and status == "awaiting_scope") or (key == "acceptance" and status == "awaiting_acceptance"):
            value = "waiting"
        result.append({"id": key, "label": label, "status": value})
    return result


def project_activity(root: Path, state: dict, *, live=False):
    """No execution adapter or mutation is reachable from this evidence projection."""
    status = state.get("status")
    inflight = state.get("inflight") or {}
    role = inflight.get("role") or {"lead": "product_lead", "engineer": "engineer", "checks": "checks", "qa": "qa"}.get(state.get("phase"))
    labels = {"closed_not_accepted": "Closed without acceptance; no work is running", "awaiting_dependencies": "Waiting for your dependency review; engineering is paused", "awaiting_scope": "Waiting for your scope approval", "awaiting_acceptance": "Waiting for your candidate acceptance",
              "accepted": "Candidate accepted", "blocked": "Blocked; review the next action", "interrupted": "Interrupted; inspect before recovery",
              "ready": "Ready for your next action"}
    current_status = {"closed_not_accepted": "closed", "awaiting_dependencies": "waiting", "awaiting_scope": "waiting", "awaiting_acceptance": "waiting", "accepted": "completed"}.get(status, status)
    label = labels.get(status, f"{ROLES.get(role, 'Coordinator')} is working" if live else "Saved execution needs inspection")
    if status == "running" and not live:
        current_status = "waiting"
    started = inflight.get("started_at")
    if not started:
        for event in reversed(state.get("events", [])):
            if event.get("event") in {"execution.started", "check.started"}:
                started = event.get("at")
                break
    events = []
    source_events = state.get("events", [])
    for index, event in enumerate(source_events[-EVENT_LIMIT:], max(0, len(source_events) - EVENT_LIMIT)):
        name = event.get("event")
        detail = event.get("detail") or {}
        label_event = EVENTS.get(name)
        if name in {"execution.started", "execution.finished", "report.recorded"}:
            actor = ROLES.get(detail.get("role"), "Agent")
            label_event = actor + {"execution.started": " started", "execution.finished": " finished", "report.recorded": " report recorded"}[name]
        if label_event:
            entry_status = "recorded"
            if name == "check.finished":
                entry_status = "completed" if detail.get("returncode") == 0 and detail.get("guest_started") else "failed"
            elif name == "execution.finished":
                entry_status = _status(detail.get("status"))
            events.append({"id": f"event-{index}", "at": event.get("at"), "label": label_event, "status": entry_status})
    items, truncated = [], len(source_events) > EVENT_LIMIT
    attempts = state.get("attempts") or []
    if attempts:
        items, cut = _role_items(root, attempts[-1])
        truncated |= cut
    provider_wait = None
    if status == 'running' and live and inflight and attempts and inflight.get('directory') == attempts[-1].get('directory'):
        if any(item.get('kind') == 'provider_wait' for item in items):
            label = 'Waiting for AI capacity'
            current_status = 'waiting'
            provider_wait = {'reason': 'capacity', 'retrying': True}
    if not provider_wait:
        for item in items:
            if item.get('kind') == 'provider_wait':
                item.update(label='AI capacity notice', status='recorded',
                            output='The selected AI reported capacity pressure during this saved attempt.')
    checks = state.get("check_results") or []
    check = inflight if inflight.get("role") == "checks" else (checks[-1] if checks else None)
    if check:
        relative = check.get("directory")
        if isinstance(relative, str) and CHECK_DIRECTORY.fullmatch(relative):
            streams = []
            for name in ("stdout", "stderr"):
                try:
                    data, cut = _tail(root, relative + f"/{name}.txt")
                    stream_limit = (OUTPUT_BYTES - 32) // 2
                    text = _text(data[-stream_limit:].decode("utf-8", errors="replace"), stream_limit)
                    if text:
                        streams.append(f"{name}:\n{text}")
                    truncated |= cut or len(data) > stream_limit
                except FileNotFoundError:
                    pass
                except (OSError, WorkError):
                    truncated = True
            items.append({"id": "check:" + relative, "kind": "check", "label": "Project check output",
                          "status": "running" if role == "checks" and status == "running" and live else ("completed" if check.get("returncode") == 0 and check.get("guest_started") else "failed") if "returncode" in check else "recorded",
                          "output": "\n\n".join(streams)})
        else:
            truncated = True
    # Enforce one total output budget rather than one potentially large budget per item.
    budget = OUTPUT_BYTES
    for item in reversed(items):
        output = item.get("output", "")
        encoded = output.encode("utf-8")
        if len(encoded) > budget:
            item["output"] = encoded[:budget].decode("utf-8", errors="ignore")
            truncated = True
        budget -= len(item.get("output", "").encode("utf-8"))
    truncated |= len(items) > ITEM_LIMIT
    items = items[-ITEM_LIMIT:]
    notice = "New commands and output appear as they are recorded. Quiet periods can occur while the agent is working."
    if provider_wait:
        notice = 'The selected AI is retrying after reporting capacity pressure. No new tool work has been observed since that notice. The same role request remains active; opening activity starts no new request.'
    if status == "awaiting_scope":
        notice = "Review the scope below to continue. Engineering waits for your approval."
    elif status == "awaiting_acceptance":
        notice = "Checks and independent QA have finished. Review the candidate below."
    if status == "running" and not live:
        notice = "Saved activity is shown. This dashboard cannot confirm an active worker; inspect the run before recovery."
    if truncated:
        notice += " Recent activity is limited; full evidence remains in local Git metadata."
    return {"current": {"label": label, "status": current_status, "started_at": started, "role": role, "live": bool(live and status == "running"), "provider_wait": provider_wait},
            "stages": _stages(state, live), "events": events, "items": items,
            "updated_at": state.get("updated_at"), "truncated": bool(truncated), "notice": notice}
