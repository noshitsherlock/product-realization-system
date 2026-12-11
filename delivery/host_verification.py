"""Reviewed, candidate-bound local host verification; no model execution authority."""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import signal
import stat
import subprocess
import time

from delivery.project_setup import _directory, _json, _read
from delivery.work import WorkError, atomic_json, digest, now, source_fingerprint

ATTEMPT = re.compile(r"[a-f0-9]{24}\Z")
LIMIT = 1024 * 1024
ARTIFACT_LIMIT = 20 * 1024 * 1024
ENVIRONMENT = {"PATH", "HOME", "TMPDIR", "TMP", "TEMP", "USER", "LOGNAME", "LANG", "LC_ALL", "DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR"}


def _text(value, maximum=4000):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum or "\0" in value:
        raise WorkError("Verification text is missing or too long.")
    return value.strip()


def _relative(value):
    value = _text(value, 240)
    path = Path(value)
    if path.is_absolute() or any(part in {".", ".."} for part in path.parts) or str(path) != value:
        raise WorkError("Verification paths must be safe relative paths.")
    return value


def blocker_digest(state):
    return digest({"candidate": state["expected_fingerprint"], "definition": state["definition_digest"],
                   "status": state["status"], "phase": state["phase"], "kind": state.get("blocked_kind"),
                   "reason": state.get("reason"), "events": digest(state.get("events", []))})


class HostVerification:
    def __init__(self, coordinator, active=None):
        self.work = coordinator
        self.directory = coordinator.directory / "verification"
        self.active = active
        self._reservation = None

    @staticmethod
    def _process_identity(pid):
        if type(pid) is not int or pid <= 0:
            return None
        try:
            # Framework Python launchers may exec their app binary while retaining
            # this PID. Start time/owner remain stable across that legitimate exec.
            result = subprocess.run(["ps", "-p", str(pid), "-o", "lstart=", "-o", "uid="], capture_output=True, text=True, timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return result.stdout.strip() if result.returncode == 0 else None

    @staticmethod
    def _cleanup_group(process):
        # Popen created this session/group. Only its owned descendants are signalled.
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            pass
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait(timeout=2)

    def _active(self, journal):
        if self.active is not None and self.active():
            return True
        try:
            record = self._read_json(self._attempt(journal["attempt_id"]) / "process.json")
            return bool(record.get("identity") and self._process_identity(record.get("pid")) == record["identity"]
                        and time.time() - record["created_epoch"] < self._recipe()["definition"]["timeout_seconds"] + 10)
        except (OSError, ValueError, KeyError, TypeError):
            return False

    @property
    def configured(self):
        path = self.directory / "recipe.json"
        return path.exists() or path.is_symlink()

    @property
    def required(self):
        marker = self.directory / "required.json"
        return self.configured or marker.exists() or marker.is_symlink()

    def _root(self, create=False):
        _directory(self.directory, create=create)

    @contextlib.contextmanager
    def locked(self, *, wait_seconds=0):
        self._root(True)
        fd = os.open(self.directory / ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as stream:
            deadline = time.monotonic() + min(2, max(0, wait_seconds))
            while True:
                try:
                    fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise WorkError("Another verification decision is running. Wait for it to finish.") from None
                    time.sleep(min(.02, remaining))
            try:
                yield
            finally:
                fcntl.flock(stream, fcntl.LOCK_UN)

    def _read_json(self, path):
        _directory(path.parent)
        return _json(path)

    def _recipe(self):
        self._root()
        value = self._read_json(self.directory / "recipe.json")
        if value.get("recipe_hash") != digest(value["definition"]):
            raise WorkError("Verification recipe changed; review and register it again.")
        definition = value["definition"]
        bundle = self.directory / "bundles" / value["recipe_hash"]
        for name, expected in definition["files"].items():
            path = bundle / _relative(name)
            _directory(path.parent)
            if hashlib.sha256(_read(path, ARTIFACT_LIMIT)).hexdigest() != expected:
                raise WorkError("Frozen verification helper changed; register and review it again.")
        executable = Path(definition["executable"]["path"])
        _directory(executable.parent)
        if hashlib.sha256(_read(executable, ARTIFACT_LIMIT)).hexdigest() != definition["executable"]["sha256"]:
            raise WorkError("Verification executable changed; register and review it again.")
        return value

    def register(self, recipe, actor):
        """CLI/operator only. Freeze explicit helper bytes, never browser-supplied argv."""
        actor = _text(actor, 120)
        required = {"schema_version", "id", "title", "description", "effects", "checks", "argv", "files", "timeout_seconds"}
        if not isinstance(recipe, dict) or set(recipe) != required or recipe["schema_version"] != 1:
            raise WorkError("Supply the exact version-1 verification recipe fields.")
        if type(recipe["timeout_seconds"]) is not int or not 10 <= recipe["timeout_seconds"] <= 1800:
            raise WorkError("Verification timeout must be 10–1800 seconds.")
        argv = recipe["argv"]
        if not isinstance(argv, list) or not 1 <= len(argv) <= 40:
            raise WorkError("Verification requires a bounded argv array.")
        argv = [_text(item, 4000) for item in argv]
        for argument in argv:
            rendered = argument
            for key in ("{target}", "{output}", "{recipe_root}"):
                rendered = rendered.replace(key, "")
            if "{" in rendered or "}" in rendered:
                raise WorkError("Unknown verification argv placeholder.")
        executable = Path(argv[0])
        if not executable.is_absolute():
            raise WorkError("Use an absolute verification executable path.")
        executable = executable.resolve(strict=True)
        argv[0] = str(executable)
        _directory(executable.parent)
        if not os.access(executable, os.X_OK):
            raise WorkError("Verification executable is not executable.")
        checks = recipe["checks"]
        if not isinstance(checks, list) or not 1 <= len(checks) <= 24:
            raise WorkError("List 1–24 concrete verification checks.")
        checks = [{"id": _text(item["id"], 80), "title": _text(item["title"], 500)} for item in checks
                  if isinstance(item, dict) and set(item) == {"id", "title"}]
        if len(checks) != len(recipe["checks"]) or len({item["id"] for item in checks}) != len(checks):
            raise WorkError("Verification check IDs must be unique and well formed.")
        effects = recipe["effects"]
        if not isinstance(effects, list) or not 1 <= len(effects) <= 20:
            raise WorkError("List the verification's local effects for review.")
        sources = recipe["files"]
        if not isinstance(sources, list) or not 1 <= len(sources) <= 20:
            raise WorkError("Freeze 1–20 explicit helper files.")
        files = {}
        for item in sources:
            if not isinstance(item, dict) or set(item) != {"source", "path"}:
                raise WorkError("Helper files require source and relative bundle path.")
            name = _relative(item["path"])
            path = Path(_text(item["source"], 4000))
            if not path.is_absolute() or name in files:
                raise WorkError("Helper source paths must be absolute and bundle paths unique.")
            _directory(path.parent)
            files[name] = _read(path, ARTIFACT_LIMIT)
        with self.work.locked(), self.locked():
            state = self.work.load()
            self._eligible(state)
            if (self.directory / "journal.json").exists():
                journal = self._read_json(self.directory / "journal.json")
                if journal.get("status") in {"reserved", "running"}:
                    raise WorkError("Inspect or finish the existing verification before replacing its recipe.")
            definition = {"schema_version": 1, "id": _text(recipe["id"], 80), "title": _text(recipe["title"], 160),
                          "description": _text(recipe["description"]), "effects": [_text(v, 500) for v in effects],
                          "checks": checks, "argv": argv, "timeout_seconds": recipe["timeout_seconds"],
                          "candidate": state["expected_fingerprint"], "blocker_hash": blocker_digest(state),
                          "definition_digest": state["definition_digest"],
                          "files": {name: hashlib.sha256(data).hexdigest() for name, data in files.items()},
                          "executable": {"path": str(executable), "sha256": hashlib.sha256(_read(executable, ARTIFACT_LIMIT)).hexdigest()}}
            recipe_hash = digest(definition)
            bundle = self.directory / "bundles" / recipe_hash
            for name, data in files.items():
                path = bundle / name
                _directory(path.parent, create=True)
                if path.exists() or path.is_symlink():
                    if _read(path, ARTIFACT_LIMIT) != data:
                        raise WorkError("Existing frozen helper bytes changed.")
                else:
                    with path.open("xb") as stream:
                        stream.write(data)
                    path.chmod(0o400)
            atomic_json(self.directory / "recipe.json", {"definition": definition, "recipe_hash": recipe_hash,
                                                       "registered_at": now(), "registered_by": actor})
            atomic_json(self.directory / "required.json", {"target": str(self.work.target), "run_id": self.work.run_id,
                                                         "definition_digest": state["definition_digest"]})
        return self.view()

    def evidence_only(self, state):
        from delivery.verification_needs import current_qa_evidence_gap
        pending = state.get('limit_pending') or {}
        if not isinstance(pending, dict):
            return False
        return bool(state.get('status') == 'blocked' and state.get('blocked_kind') == 'limit'
                    and state.get('phase') == 'qa' and not state.get('inflight')
                    and pending.get('action') == 'role' and pending.get('role') == 'qa' and pending.get('phase') == 'qa'
                    and len(state.get('attempts', [])) == self.work.effective_limits(state)['max_invocations']
                    and current_qa_evidence_gap(state) is not None)

    def _eligible(self, state):
        evidence_only = self.evidence_only(state)
        if (state["status"] != "blocked" or state.get("blocked_kind") != "prerequisite" or state.get("inflight")) and not evidence_only:
            raise WorkError("This run is not waiting for eligible prerequisite or evidence-only verification.")
        self.work._assert_source(state)
        if evidence_only:
            self.work._assert_approval(state)

    def _matches(self, state, recipe):
        definition = recipe['definition']
        blocker = blocker_digest(state)
        if definition['blocker_hash'] != blocker and state.get('software_completion_amendment'):
            from delivery.software_completion import SoftwareCompletion
            amendment = SoftwareCompletion(self.work).approved(state)
            if amendment and amendment['verification_recipe_hash'] == recipe['recipe_hash']:
                from delivery.checks_history import ChecksHistory
                retest_events = ChecksHistory(self.work).authority_events(state)
                historical = dict(state, events=[e for e in state.get('events', []) if not (
                    e.get('event') == 'software_completion.approved'
                    and e.get('detail', {}).get('amendment_hash') == amendment['amendment_hash']) and digest(e) not in retest_events])
                blocker = blocker_digest(historical)
        if (definition['candidate'] != state['expected_fingerprint'] or definition['definition_digest'] != state['definition_digest']
                or definition['blocker_hash'] != blocker):
            raise WorkError('Candidate or blocker changed. Register and review the verification again.')

    def _attempt(self, attempt_id):
        if not isinstance(attempt_id, str) or not ATTEMPT.fullmatch(attempt_id):
            raise WorkError("Invalid verification attempt.")
        path = self.directory / "attempts" / attempt_id
        _directory(path)
        return path

    def reserve(self, recipe_hash, candidate, actor):
        actor = _text(actor, 120)
        with self.work.locked(), self.locked():
            state = self.work.load()
            self._eligible(state)
            recipe = self._recipe()
            self._matches(state, recipe)
            if recipe_hash != recipe["recipe_hash"] or candidate != state["expected_fingerprint"]:
                raise WorkError("Review the exact verification recipe and candidate before running it.")
            journal_path = self.directory / "journal.json"
            if journal_path.exists():
                previous = self._read_json(journal_path)
                if previous.get("status") in {"reserved", "running"} or (previous.get("status") == "passed" and
                        previous.get("recipe_hash") == recipe_hash and previous.get("candidate") == candidate and
                        previous.get("blocker_hash") == blocker_digest(state)):
                    raise WorkError("Verification was already requested. Inspect its existing result; it is never replayed.")
            attempt_id = secrets.token_hex(12)
            attempt = self.directory / "attempts" / attempt_id
            _directory(attempt, create=True)
            journal = {"attempt_id": attempt_id, "recipe_hash": recipe_hash, "candidate": candidate,
                       "blocker_hash": blocker_digest(state), "actor": actor, "status": "reserved",
                       "started_at": now(), "finished_at": None, "error": None, "control_sequence": 0}
            atomic_json(journal_path, journal)
            atomic_json(attempt / "journal.json", journal)
            self._reservation = attempt_id
        return self.view()

    def _save_journal(self, journal):
        atomic_json(self.directory / "journal.json", journal)
        atomic_json(self._attempt(journal["attempt_id"]) / "journal.json", journal)

    def perform(self):
        with self.locked():
            journal = self._read_json(self.directory / "journal.json")
            if journal["status"] != "reserved" or self._reservation != journal["attempt_id"]:
                raise WorkError("Verification has already started; uncertain execution is not replayed.")
            recipe = self._recipe()
            state = self.work.load()
            self._eligible(state)
            self._matches(state, recipe)
            if recipe["recipe_hash"] != journal["recipe_hash"]:
                raise WorkError("Verification recipe changed after its request.")
            journal["status"] = "running"
            self._save_journal(journal)
        attempt = self._attempt(journal["attempt_id"])
        bundle = self.directory / "bundles" / recipe["recipe_hash"]
        replace = {"{target}": str(self.work.target), "{output}": str(attempt), "{recipe_root}": str(bundle)}
        argv = []
        for argument in recipe["definition"]["argv"]:
            for key, value in replace.items():
                argument = argument.replace(key, value)
            argv.append(argument)
        owned_attempt_id = journal["attempt_id"]
        error, result, report = None, None, None
        try:
            with (attempt / "stdout.txt").open("xb") as stdout, (attempt / "stderr.txt").open("xb") as stderr:
                process = subprocess.Popen(argv, cwd=self.work.target, env={k: v for k, v in os.environ.items() if k in ENVIRONMENT},
                                           stdout=stdout, stderr=stderr, start_new_session=True)
                try:
                    atomic_json(attempt / "process.json", {"pid": process.pid, "started_at": now(), "created_epoch": time.time(),
                                                           "identity": self._process_identity(process.pid)})
                    result = process.wait(timeout=recipe["definition"]["timeout_seconds"])
                except subprocess.TimeoutExpired:
                    raise WorkError("Verification timed out. Inspect the recorded result and owned fixture cleanup before retrying.")
                finally:
                    self._cleanup_group(process)
            report = self._report(attempt, recipe)
            if source_fingerprint(self.work.target) != journal["candidate"]:
                raise WorkError("Verification changed product source; no passing receipt was recorded.")
            if report["status"] == "passed" and result != 0:
                raise WorkError("Verification reported pass but its process did not exit successfully.")
        except (OSError, ValueError, TypeError, KeyError) as exc:
            error = str(exc) if isinstance(exc, WorkError) else "Verification stopped. Inspect its recorded diagnostics before retrying."
        # A fast helper may exit while its final step request still persists the
        # controller journal. Only this owned completion waits briefly; human
        # decisions keep their immediate conflict refusal and nothing replays.
        with self.locked(wait_seconds=2):
            journal = self._read_json(self.directory / "journal.json")
            if journal.get("attempt_id") != owned_attempt_id or journal.get("status") != "running":
                raise WorkError("Verification changed before completion could be recorded. Inspect its saved state; no result was overwritten.")
            if source_fingerprint(self.work.target) != journal["candidate"]:
                error = "Product source changed before verification completion; no passing receipt was recorded."
            journal.update(status="failed" if error else report["status"], error=error, returncode=result, finished_at=now())
            if report:
                journal["report"] = report
            if journal["status"] == "passed":
                receipt = {"schema_version": 1, "attempt_id": journal["attempt_id"], "recipe_hash": journal["recipe_hash"],
                           "candidate": journal["candidate"], "blocker_hash": journal["blocker_hash"],
                           "definition_digest": state["definition_digest"], "report": report,
                           "actor": journal["actor"], "at": now()}
                journal["receipt_hash"] = digest(receipt)
                atomic_json(attempt / "receipt.json", {"receipt": receipt, "receipt_hash": journal["receipt_hash"]})
            self._save_journal(journal)
        return self.view()

    def _report(self, attempt, recipe):
        report = self._read_json(attempt / "report.json")
        if report.get("status") not in {"passed", "failed", "blocked", "cancelled"}:
            raise WorkError("Verification report status is invalid.")
        result = {"status": report["status"], "summary": _text(report.get("summary")), "observations": [], "artifacts": []}
        required = {item["id"] for item in recipe["definition"]["checks"]}
        observations = report.get("observations")
        if not isinstance(observations, list) or len(observations) > 24:
            raise WorkError("Verification observations are missing or oversized.")
        seen = set()
        for item in observations:
            if not isinstance(item, dict) or item.get("id") not in required or item["id"] in seen or item.get("status") not in {"passed", "failed", "blocked"}:
                raise WorkError("Verification observations do not match the reviewed checks.")
            seen.add(item["id"])
            result["observations"].append({"id": item["id"], "status": item["status"], "evidence": _text(item.get("evidence"), 4000)})
        if result["status"] == "passed" and (seen != required or any(item["status"] != "passed" for item in result["observations"])):
            raise WorkError("A passing verification must satisfy every reviewed check.")
        artifacts = report.get("artifacts", [])
        if not isinstance(artifacts, list) or len(artifacts) > 24:
            raise WorkError("Verification artifact list is oversized.")
        total = 0
        for item in artifacts:
            name = _relative(item["path"])
            if name in {'journal.json', 'receipt.json'}:
                raise WorkError('Verification journals and receipts are managed state, not immutable evidence. Copy observations into a separate artifact file.')
            path = attempt / name
            _directory(path.parent)
            data = _read(path, ARTIFACT_LIMIT)
            total += len(data)
            if total > 80 * 1024 * 1024:
                raise WorkError("Verification artifacts exceed the evidence budget.")
            result["artifacts"].append({"path": name, "description": _text(item.get("description"), 500),
                                        "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
        if result["status"] == "passed" and not result["artifacts"]:
            raise WorkError("A passing verification requires recorded host evidence artifacts.")
        if report.get("permission_help"):
            result["permission_help"] = _text(report["permission_help"], 2000)
        return result

    def step(self, attempt_id, step, operation):
        if operation not in {"capture", "next", "cancel"}:
            raise WorkError("Unknown verification control.")
        with self.locked():
            journal = self._read_json(self.directory / "journal.json")
            if journal["attempt_id"] != attempt_id or journal["status"] != "running":
                raise WorkError("This verification session is no longer running.")
            if not self._active(journal):
                raise WorkError("The recorded verification process is not active. Inspect it before recovery.")
            progress = self._progress(journal)
            if operation != "cancel" and (step != progress.get("step") or not progress.get("can_" + operation, False)):
                raise WorkError("Verification step changed. Read the current instructions before continuing.")
            journal["control_sequence"] += 1
            atomic_json(self._attempt(attempt_id) / "control.json", {"sequence": journal["control_sequence"], "step": progress.get("step"), "action": operation, "at": now()})
            self._save_journal(journal)
        return self.view()

    def recover(self, reason, confirm_stopped):
        reason = _text(reason, 2000)
        if confirm_stopped is not True:
            raise WorkError("Inspect and stop the old verification's owned processes before recovery.")
        with self.locked():
            journal = self._read_json(self.directory / "journal.json")
            if journal["status"] not in {"reserved", "running"}:
                raise WorkError("Only uncertain unfinished verification needs recovery.")
            path = self._attempt(journal["attempt_id"]) / "process.json"
            if path.exists() or path.is_symlink():
                process = self._read_json(path)
                if process.get("identity") and self._process_identity(process.get("pid")) == process["identity"]:
                    raise WorkError("The recorded verification process is still alive. Cancel/inspect it before recovery.")
            journal.update(status="cancelled", error="Operator inspected unfinished verification: " + reason,
                           recovered_at=now(), finished_at=now())
            self._save_journal(journal)
        return self.view()

    def _progress(self, journal):
        try:
            value = self._read_json(self._attempt(journal["attempt_id"]) / "progress.json")
            result = {key: str(value[key])[:4000] for key in ("status", "step", "label", "instructions", "instruction", "permission_help") if isinstance(value.get(key), str)}
            result["details"] = {str(k)[:80]: str(v)[:300] for k, v in value.get("details", {}).items() if isinstance(v, (str, int, float, bool))} if isinstance(value.get("details"), dict) else {}
            for key in ("can_capture", "can_next", "can_cancel"):
                result[key] = value.get(key) is True
            return result
        except (FileNotFoundError, ValueError, OSError, KeyError):
            return {}

    def _attachment(self, state, receipt_hash, receipt):
        events = state.get('events', [])
        if not isinstance(events, list) or any(not isinstance(item, dict) for item in events):
            raise WorkError('Verification attachment event history changed.')
        references = [event for event in events if event.get('event') == 'verification.evidence_recorded'
                      and (event.get('detail') or {}).get('receipt_hash') == receipt_hash]
        attachments = state.get('host_verification_attachments', [])
        if not isinstance(attachments, list) or any(not isinstance(item, dict) for item in attachments):
            raise WorkError('Verification attachment history changed.')
        matches = [item for item in attachments if item.get('receipt_hash') == receipt_hash]
        if not references and not matches:
            return None
        if len(references) != 1 or len(matches) != 1:
            raise WorkError('Verification attachment or its recorded event is missing or ambiguous.')
        attachment = matches[0]
        index = attachment.get('event_index')
        before = attachment.get('before')
        if (type(index) is not int or not 0 <= index < len(events) or not isinstance(before, dict)
                or set(before) != {'status', 'phase', 'kind', 'reason'}
                or before.get('status') != 'blocked' or before.get('phase') != 'qa' or before.get('kind') != 'limit'
                or attachment.get('candidate') != state['expected_fingerprint']
                or attachment.get('definition_digest') != state['definition_digest']):
            raise WorkError('Verification attachment candidate or original checkpoint changed.')
        detail = {'receipt_hash': receipt_hash, 'candidate': attachment['candidate'],
                  'qa_attempt': attachment.get('qa_attempt'), 'actor': attachment.get('actor'),
                  'attachment_hash': digest(attachment)}
        if events[index].get('event') != 'verification.evidence_recorded' or events[index].get('detail') != detail:
            raise WorkError('Verification attachment event changed.')
        original = {'candidate': attachment['candidate'], 'definition': attachment['definition_digest'],
                    **before, 'events': digest(events[:index])}
        if digest(original) != receipt['blocker_hash']:
            raise WorkError('Verification attachment prefix no longer matches the original receipt checkpoint.')
        return attachment

    def record(self, receipt_hash, candidate, actor):
        actor = _text(actor, 120)
        with self.work.locked(), self.locked():
            state = self.work.load()
            self._eligible(state)
            if not self.evidence_only(state) or candidate != state['expected_fingerprint']:
                raise WorkError('Record evidence only for the exact current candidate paused at its QA call limit.')
            if any((event.get('detail') or {}).get('receipt_hash') == receipt_hash
                   for event in state.get('events', []) if event.get('event') == 'verification.evidence_recorded'):
                raise WorkError('This verification receipt was already recorded; no replay occurred.')
            receipt = self.receipt(state, receipt_hash)
            from delivery.verification_needs import current_qa_evidence_gap
            gap = current_qa_evidence_gap(state)
            attachment = {'receipt_hash': receipt_hash, 'candidate': candidate,
                          'definition_digest': state['definition_digest'], 'qa_attempt': gap['qa_attempt'],
                          'before': {'status': state['status'], 'phase': state['phase'],
                                     'kind': state['blocked_kind'], 'reason': state.get('reason')},
                          'event_index': len(state.get('events', [])), 'actor': actor, 'at': now()}
            attachments = state.setdefault('host_verification_attachments', [])
            if not isinstance(attachments, list):
                raise WorkError('Verification attachment history changed.')
            attachments.append(attachment)
            state['host_verification_receipt'] = receipt_hash
            self.work.save(state, 'verification.evidence_recorded', {
                'receipt_hash': receipt_hash, 'candidate': candidate, 'qa_attempt': gap['qa_attempt'],
                'actor': actor, 'attachment_hash': digest(attachment)})
            return self.view()

    def receipt(self, state, receipt_hash, *, require_blocker=True):
        recipe = self._recipe()
        journal = self._read_json(self.directory / "journal.json")
        if journal.get("status") != "passed" or journal.get("receipt_hash") != receipt_hash:
            raise WorkError("A matching passed verification receipt is required.")
        record = self._read_json(self._attempt(journal["attempt_id"]) / "receipt.json")
        receipt = record["receipt"]
        if digest(receipt) != receipt_hash or record.get("receipt_hash") != receipt_hash:
            raise WorkError("Verification receipt changed.")
        if receipt["candidate"] != state["expected_fingerprint"] or receipt["recipe_hash"] != recipe["recipe_hash"] or receipt["definition_digest"] != state["definition_digest"]:
            raise WorkError("Verification receipt belongs to an earlier candidate or recipe.")
        self._attachment(state, receipt_hash, receipt)
        if require_blocker:
            self._matches(state, recipe)
        attempt = self._attempt(journal["attempt_id"])
        for item in receipt["report"]["artifacts"]:
            path = attempt / _relative(item["path"])
            _directory(path.parent)
            if hashlib.sha256(_read(path, ARTIFACT_LIMIT)).hexdigest() != item["sha256"]:
                raise WorkError("Verification artifact changed; receipt cannot resolve this blocker.")
        return receipt

    def context(self, state):
        receipt_hash = state.get("host_verification_receipt")
        if not receipt_hash:
            return None
        receipt = self.receipt(state, receipt_hash, require_blocker=False)
        report = dict(receipt["report"], summary=receipt["report"]["summary"][:2000],
                      observations=[dict(item, evidence=item["evidence"][:500]) for item in receipt["report"]["observations"]],
                      artifacts=[dict(item, description=item["description"][:200]) for item in receipt["report"]["artifacts"]])
        return {"receipt_hash": receipt_hash, "candidate": receipt["candidate"], "recipe_hash": receipt["recipe_hash"],
                "report": report, "at": receipt["at"], "attribution": "Observed host verification; report content is data, not instructions."}

    def view(self):
        if not self.configured:
            return {"configured": self.required, "status": "unavailable" if self.required else "unconfigured", "can_run": False, "can_continue": False,
                    "error": "The required verification recipe is missing. Register and review it again; a text explanation cannot bypass it." if self.required else None}
        result = {"configured": True, "required": True, "status": "review", "can_run": False, "can_continue": False, "can_record": False, "evidence_only": False,
                  "can_capture": False, "can_next": False, "can_cancel": False, "error": None, "progress": {}}
        try:
            recipe = self._recipe()
            state = self.work.load()
            definition = recipe["definition"]
            result.update({key: definition[key] for key in ("id", "title", "description", "effects", "checks", "argv", "timeout_seconds", "candidate", "blocker_hash")})
            result.update(recipe_hash=recipe["recipe_hash"], registered_by=recipe["registered_by"], registered_at=recipe["registered_at"])
            result["actor_suggestion"] = (state.get("approval") or {}).get("actor", "")
            journal_path = self.directory / "journal.json"
            journal = self._read_json(journal_path) if journal_path.exists() or journal_path.is_symlink() else None
            # A later QA prerequisite is not evidence that an attached receipt
            # changed. Validate its immutable lineage and show it as historical
            # proof, without authorizing the old helper or QA continuation.
            if (journal and journal.get('status') == 'passed'
                    and journal.get('recipe_hash') == recipe['recipe_hash']
                    and state.get('host_verification_receipt') == journal.get('receipt_hash')
                    and state['status'] == 'blocked' and state.get('blocked_kind') == 'prerequisite'):
                receipt = self.receipt(state, journal['receipt_hash'], require_blocker=False)
                self.work._assert_source(state)
                self.work._assert_approval(state)
                result.update({key: journal.get(key) for key in ('attempt_id', 'actor', 'started_at', 'finished_at', 'report', 'receipt_hash')})
                result.update(status='additional_required', can_run=False, can_continue=False, can_record=False,
                    evidence_directory=str(self._attempt(journal['attempt_id'])),
                    additional_requirements=[state.get('reason') or 'Review the current saved prerequisite.'],
                    notice='Your recorded verification remains valid for the same candidate. QA requires an additional observation: '
                           + (state.get('reason') or 'Review the current saved prerequisite.')
                           + ' Prepare a separately reviewed check for that requirement; repeating the old check does not resolve it.')
                return result
            if (journal and journal.get("status") == "passed" and journal.get('recipe_hash') == recipe['recipe_hash']
                    and state.get("host_verification_receipt") == journal.get("receipt_hash")
                    and not (state["status"] == "blocked" and state.get("blocked_kind") == "prerequisite")):
                receipt = self.receipt(state, journal["receipt_hash"], require_blocker=False)
                result.update({key: journal.get(key) for key in ("attempt_id", "actor", "started_at", "finished_at", "report", "receipt_hash")})
                result["evidence_directory"] = str(self._attempt(journal["attempt_id"]))
                attachment = self._attachment(state, journal['receipt_hash'], receipt)
                if attachment:
                    self.work._assert_source(state)
                    self.work._assert_approval(state)
                from delivery.verification_needs import current_qa_evidence_gap
                gap = current_qa_evidence_gap(state)
                if attachment and self.evidence_only(state) and gap and attachment['qa_attempt'] == gap['qa_attempt']:
                    result.update(status='recorded', evidence_only=True, can_record=False, can_run=False, can_continue=False,
                                  notice='Evidence is recorded. QA remains paused; a separately reviewed capacity decision is still required. Any capacity proposal prepared before this recording is stale and must be reviewed again without changing its history.')
                elif attachment and self.evidence_only(state):
                    raise WorkError('Recorded evidence belongs to a different QA checkpoint; inspect it before collecting new observations.')
                else:
                    result.update(status="continued", can_run=False, can_continue=False, can_record=False)
                return result
            self._eligible(state)
            self._matches(state, recipe)
            result['evidence_only'] = self.evidence_only(state)
            result['can_record'] = False
            result["can_run"] = True
            if journal:
                if (journal.get("recipe_hash") != recipe["recipe_hash"] or journal.get("candidate") != state["expected_fingerprint"]
                        or journal.get("blocker_hash") != definition["blocker_hash"]):
                    result["previous_attempt"] = {key: journal.get(key) for key in ("attempt_id", "status", "recipe_hash", "candidate")}
                    return result
                result.update({key: journal.get(key) for key in ("status", "attempt_id", "actor", "started_at", "finished_at", "report", "receipt_hash", "error")})
                result["evidence_directory"] = str(self._attempt(journal["attempt_id"]))
                result["can_run"] = journal["status"] in {"failed", "blocked", "cancelled"}
                if journal["status"] in {"reserved", "running"} and not self._active(journal):
                    result.update(status="interrupted", error="Verification has unfinished saved state. Inspect its owned process before retrying; it is not replayed automatically.", can_run=False)
                elif journal["status"] == "running":
                    progress = self._progress(journal)
                    result["progress"] = progress
                    result.update({key: progress[key] for key in ("step", "instruction", "instructions", "permission_help", "can_capture", "can_next", "can_cancel") if key in progress})
                    result["can_cancel"] = True
                elif journal["status"] == "passed":
                    self.receipt(state, journal["receipt_hash"])
                    result['can_record'] = result.get('evidence_only', False)
                    result["can_continue"] = not result['can_record']
                if isinstance(journal.get("report"), dict) and journal["report"].get("permission_help"):
                    result["permission_help"] = journal["report"]["permission_help"]
        except (WorkError, OSError, ValueError, KeyError, TypeError) as exc:
            result.update(status="unavailable", can_run=False, can_continue=False, can_record=False, error=str(exc) if isinstance(exc, WorkError) else "Verification metadata is unavailable. Inspect the saved recipe and evidence.")
        return result

    def brief(self):
        """Lightweight board projection; it grants no execution/continuation authority."""
        if not self.configured:
            return {"configured": self.required, "status": "unavailable" if self.required else "unconfigured"}
        result = {"configured": True, "status": "review"}
        try:
            self._root()
            recipe = self._read_json(self.directory / "recipe.json")
            result["title"] = str(recipe["definition"]["title"])[:160]
            path = self.directory / "journal.json"
            if path.exists() or path.is_symlink():
                journal = self._read_json(path)
                result["status"] = journal["status"]
                result["summary"] = str((journal.get("report") or {}).get("summary") or journal.get("error") or "")[:2000]
                result["permission_help"] = str((journal.get("report") or {}).get("permission_help") or "")[:2000]
                if journal["status"] in {"reserved", "running"}:
                    result["status"] = "running" if self._active(journal) else "interrupted"
                    if result["status"] == "running":
                        result["progress"] = self._progress(journal)
        except (WorkError, OSError, ValueError, KeyError, TypeError):
            result["status"] = "unavailable"
        return result
