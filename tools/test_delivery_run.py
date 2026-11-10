#!/usr/bin/env python3
"""`delivery run` (PRO-43): the CLI entry point drives all seven stage runners end to end, in
one invocation when every decision is answered up front, and resumes correctly across separate
invocations when a decision is left for later. Neither has ever been true of this system before
this slice — every demonstration prior was a hand-written, uncommitted script
(`demo-pro14-s2/README.md`'s own "Reproducing this" section says so), and none drove `outcomes`,
the seventh stage, in the same run as the other six (`demo-pro14-s2/README.md`: "`outcomes` is
not exercised here").

Exercises `delivery.cli.main(["run", ...])` directly — the actual entry point `bin/delivery`
calls — against a bare temporary target (no `delivery apply` run first: `delivery run` works
against plain core defaults when `.delivery/config.yaml` does not exist yet; see
`delivery.run._resolved_stages`). The fake orchestration adapter and fake forge are this
slice's only *default* adapter; wiring a real one is a later slice's acceptance criterion, not
this file's.

One case below (PRO-47 finding 3) is the exception: it calls `delivery.run.run_lifecycle`
directly with a minimal `ForgePort` stub that is not `FakeForge`, because that is the only way
to prove `run_lifecycle` itself never reaches for a `FakeForge`-only method — `cmd_run` always
supplies a real `FakeForge`, so driving everything through the CLI could never catch that.

Run: python tools/test_delivery_run.py
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from adapters.fake.adapter import FakeAdapter  # noqa: E402

from delivery import cli as cli_mod  # noqa: E402
from delivery.forge.port import ForgePort, PRHeadCIStatus  # noqa: E402
from delivery import run as run_mod  # noqa: E402

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: object = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + str(detail) if detail else ''}")


def _run_cli(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli_mod.main(argv)
    return code, buf.getvalue()


def _events(trail_path: Path) -> list[dict]:
    if not trail_path.exists():
        return []
    return [json.loads(line) for line in trail_path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _entered_count(events: list[dict], stage: str, work_item: str) -> int:
    return sum(
        1 for e in events
        if e.get("type") == "stage.entered" and e.get("stage") == stage and e.get("work_item") == work_item
    )


def _exited(events: list[dict], stage: str, work_item: str) -> dict | None:
    matches = [
        e for e in events
        if e.get("type") == "stage.exited" and e.get("stage") == stage and e.get("work_item") == work_item
    ]
    return matches[-1] if matches else None


def _trail_bytes(trail_path: Path) -> bytes | None:
    return trail_path.read_bytes() if trail_path.exists() else None


def _sidecar_path(trail_path: Path) -> Path:
    return trail_path.with_name(trail_path.name + ".fake-answers.json")


def _sidecar_bytes(trail_path: Path) -> bytes | None:
    path = _sidecar_path(trail_path)
    return path.read_bytes() if path.exists() else None


def case_one_invocation_completes_all_seven_stages_with_answers_supplied_up_front() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        code, out = _run_cli(
            [
                "run", "--target", str(target), "--work-item", "wi-oneshot",
                "--answer", "requirements=approve", "--answer", "release=approve",
            ]
        )
        record(code == 0, "a single invocation with both decisions pre-answered exits 0", f"code={code} output={out!r}")
        record("complete" in out, "the CLI reports completion", out)

        events = _events(target / run_mod.TRAIL_REL)
        for stage in run_mod.STAGE_ORDER:
            exited = _exited(events, stage, "wi-oneshot")
            record(exited is not None and exited.get("outcome") == "pass", f"{stage} exited pass in the one-shot run", exited)
            record(_entered_count(events, stage, "wi-oneshot") == 1, f"{stage} was entered exactly once", events)


def case_resume_after_pause_does_not_redo_completed_stages_or_reask_answered_decisions() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        work_item = "wi-resume"
        trail_path = target / run_mod.TRAIL_REL

        code1, out1 = _run_cli(["run", "--target", str(target), "--work-item", work_item])
        record(code1 == 2, "the first call, with no answers, pauses at requirements", f"code={code1} output={out1!r}")
        events1 = _events(trail_path)
        record(_exited(events1, "discovery", work_item) is not None, "discovery already exited before the pause", events1)
        record(_exited(events1, "requirements", work_item) is None, "requirements has not exited — it is the pause point", events1)
        record(_entered_count(events1, "architecture", work_item) == 0, "architecture was never entered before requirements is answered", events1)

        code2, out2 = _run_cli(
            ["run", "--target", str(target), "--work-item", work_item, "--answer", "requirements=approve"]
        )
        record(code2 == 2, "the second call answers requirements, runs ahead, and pauses again at release", f"code={code2} output={out2!r}")
        events2 = _events(trail_path)
        for stage in ("discovery", "requirements", "architecture", "implementation", "verification"):
            exited = _exited(events2, stage, work_item)
            record(exited is not None and exited.get("outcome") == "pass", f"{stage} exited pass by the second call", exited)
        record(_exited(events2, "release", work_item) is None, "release has not exited — it is the second pause point", events2)
        record(_entered_count(events2, "discovery", work_item) == 1, "discovery was not redone on the second call", events2)
        record(_entered_count(events2, "requirements", work_item) == 1, "requirements was not reopened/reasked on the second call", events2)

        code3, out3 = _run_cli(
            [
                "run", "--target", str(target), "--work-item", work_item,
                "--answer", "requirements=approve", "--answer", "release=approve",
            ]
        )
        record(code3 == 0, "the third call answers release and completes the run", f"code={code3} output={out3!r}")
        events3 = _events(trail_path)
        for stage in run_mod.STAGE_ORDER:
            exited = _exited(events3, stage, work_item)
            record(exited is not None and exited.get("outcome") == "pass", f"{stage} exited pass by the third call", exited)
            record(_entered_count(events3, stage, work_item) == 1, f"{stage} was entered exactly once across all three calls", events3)


def case_a_rejected_decision_stops_the_run_before_later_stages_ever_run() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        work_item = "wi-rejected"
        code, out = _run_cli(
            ["run", "--target", str(target), "--work-item", work_item, "--answer", "requirements=reject"]
        )
        record(code != 0, "a rejected requirements decision exits non-zero", f"code={code} output={out!r}")

        events = _events(target / run_mod.TRAIL_REL)
        exited = _exited(events, "requirements", work_item)
        record(exited is not None and exited.get("outcome") == "fail", "requirements exits fail on rejection", exited)
        for stage in ("architecture", "implementation", "verification", "release", "outcomes"):
            record(_entered_count(events, stage, work_item) == 0, f"{stage} never ran after requirements was rejected", events)


def case_an_invalid_answer_option_is_refused_rather_than_silently_ignored() -> None:
    """PRO-47 finding 5: a mistyped `--answer` used to be caught *inside* the adapter's
    `decide` callback, after `stage.entered`, every `artifact.produced`, and `gate.evaluated`
    were already written — leaving an open `stage.entered` with no pending decision
    (`paused_on_other`), which `classify_stage` refuses to resume automatically. Re-running
    with a corrected `--answer` raised `StageBlockedOnUnknownState` instead of recovering, so
    an ordinary typo permanently required hand-editing the evidence trail. The fix validates
    every `--answer` against its stage's declared option set before anything is called, so the
    trail must come out of a rejected answer completely untouched — not merely missing
    `requirements`'s exit, but with zero events at all."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        work_item = "wi-bad-answer"
        trail_path = target / run_mod.TRAIL_REL

        code, out = _run_cli(
            ["run", "--target", str(target), "--work-item", work_item, "--answer", "requirements=yolo"]
        )
        record(code != 0, "an answer naming an option the decision never offered exits non-zero", f"code={code} output={out!r}")
        record(not trail_path.exists(), "the trail is not even created by a rejected --answer", out)
        events = _events(trail_path)
        record(events == [], "the trail has zero events after a rejected --answer", events)
        record(_exited(events, "requirements", work_item) is None, "requirements never exits on a bad answer", events)

        # The same typo, corrected, must behave as an ordinary fresh run — not raise
        # `StageBlockedOnUnknownState` over a stage.entered the rejected answer never wrote.
        code2, out2 = _run_cli(
            [
                "run", "--target", str(target), "--work-item", work_item,
                "--answer", "requirements=approve", "--answer", "release=approve",
            ]
        )
        record(code2 == 0, "retrying with a corrected --answer completes normally", f"code={code2} output={out2!r}")


def case_a_reinvocation_against_an_already_complete_work_item_reports_zero_ran_stages() -> None:
    """PRO-47 finding 2: `cli.py:164` used to print `len(report.stages)/len(STAGE_ORDER)` —
    `report.stages` includes `already_done` entries, so a re-invocation that runs nothing at
    all still printed "7/7 stages passed". Drive a work item to completion, then invoke again
    with the same answers and assert the completion line says zero stages ran this time."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        argv = [
            "run", "--target", str(target), "--work-item", "wi-already-done",
            "--answer", "requirements=approve", "--answer", "release=approve",
        ]
        code1, out1 = _run_cli(argv)
        record(code1 == 0, "first invocation completes the run", f"code={code1} output={out1!r}")

        code2, out2 = _run_cli(argv)
        record(code2 == 0, "second invocation against the same work item also exits 0", f"code={code2} output={out2!r}")
        record(
            "0 ran and passed" in out2 and "7 already done" in out2,
            "the second invocation's completion line reports zero stages ran, seven already done",
            out2,
        )
        record("7/7 stages passed" not in out2, "the overcounting message is gone", out2)


def case_a_disabled_stage_is_reported_separately_from_stages_that_ran() -> None:
    """PRO-47 finding 2: a project that disables `outcomes` still reported "7/7 stages
    passed" after this loop only ran six of them. The completion line must count ran, already
    done, and disabled separately."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        config_dir = target / ".delivery"
        config_dir.mkdir(parents=True)
        (config_dir / "config.yaml").write_text("stages:\n  outcomes:\n    enabled: false\n", encoding="utf-8")

        code, out = _run_cli(
            [
                "run", "--target", str(target), "--work-item", "wi-disabled",
                "--answer", "requirements=approve", "--answer", "release=approve",
            ]
        )
        record(code == 0, "a run with outcomes disabled still exits 0", f"code={code} output={out!r}")
        record(
            "6 ran and passed" in out and "1 disabled" in out,
            "the completion line reports six ran and one disabled, not seven passed",
            out,
        )
        record("7/7 stages passed" not in out, "the overcounting message is gone", out)


def case_an_invalid_commit_format_is_rejected() -> None:
    """PRO-47 finding 4: `_COMMIT_RE` had no test covering it at all — deleting the check
    entirely left the rest of this suite green. A commit that is not lowercase hex of 7-40
    characters must be refused before any stage runs."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        code, out = _run_cli(
            ["run", "--target", str(target), "--work-item", "wi-bad-commit", "--commit", "NOT-HEX!"]
        )
        record(code != 0, "a malformed --commit is refused rather than accepted", f"code={code} output={out!r}")
        record("commit" in out.lower(), "the refusal names the commit as the problem", out)
        events = _events(target / run_mod.TRAIL_REL)
        record(events == [], "a malformed --commit leaves no trail events at all", events)


def case_a_corrupt_trail_exits_differently_from_an_orderly_gate_stop() -> None:
    """PRO-47 finding 6: before this fix, a corrupt trail (a raw `json.JSONDecodeError`
    bubbling out of `delivery.run._read_events`) and an orderly gate stop both exited `1` — a
    caller reading only `$?` could not tell "a real bug" from "the system worked as designed
    and stopped". They must now be distinguishable: exit `3` for the unexpected case, exit `1`
    reserved for an orderly stop."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        work_item = "wi-corrupt"

        # First, an ordinary rejected decision — the orderly stop this must stay distinct from.
        code_gate, out_gate = _run_cli(
            ["run", "--target", str(target / "gate"), "--work-item", work_item, "--answer", "requirements=reject"]
        )
        record(code_gate == 1, "an orderly gate stop (rejected decision) exits 1", f"code={code_gate} output={out_gate!r}")

        # Then, a trail corrupted after a clean first run.
        corrupt_target = target / "corrupt"
        code1, out1 = _run_cli(["run", "--target", str(corrupt_target), "--work-item", work_item])
        record(code1 == 2, "the first call pauses normally", f"code={code1} output={out1!r}")

        trail_path = corrupt_target / run_mod.TRAIL_REL
        with trail_path.open("a", encoding="utf-8") as f:
            f.write("{not valid json\n")

        code2, out2 = _run_cli(
            ["run", "--target", str(corrupt_target), "--work-item", work_item, "--answer", "requirements=approve"]
        )
        record(code2 == 3, "a corrupt trail exits 3, not 1", f"code={code2} output={out2!r}")
        record(code2 != code_gate, "a corrupt trail and an orderly gate stop exit differently", (code2, code_gate))


class StubRealForge(ForgePort):
    """The minimal real-contract `ForgePort`: implements only what the abstract base
    declares, nothing `FakeForge` adds on top (`script`, `script_unavailable`). PRO-47 finding
    3 — `delivery/run.py`'s `run_lifecycle` used to call `forge.script(...)` itself, a method
    that exists only on `FakeForge`; a `ForgePort` this minimal reproduced the reviewer's
    `AttributeError: 'StubRealForge' object has no attribute 'script'` directly."""

    name = "stub-real"

    def __init__(self, *, repository: str, head_sha: str) -> None:
        self.repository = repository
        self._head_sha = head_sha

    def get_pr_head_ci_status(self, *, pr_number: int) -> PRHeadCIStatus:
        return PRHeadCIStatus(
            head_sha=self._head_sha, workflow="ci", status="completed", conclusion="success",
            run_id="1", run_attempt=1, run_url="https://example.invalid/actions/runs/1",
        )


def case_run_lifecycle_is_adapter_agnostic_and_fails_closed_on_a_candidate_head_mismatch() -> None:
    """PRO-47 finding 3: drives `run_lifecycle` directly (not through `cli.cmd_run`, which
    always supplies `FakeForge`) with `StubRealForge`, scripted to report a live head that is
    NOT the candidate commit this run asserts. Two things must both hold: `run_lifecycle` must
    not crash reaching for a `FakeForge`-only method, and the mismatch must stop the run before
    `release` — not be silently scripted away as a pass, which is what `forge.script(...)`
    living inside `run_lifecycle` used to do (it stamped `head_sha` from the same
    `resolved_commit` it was about to ask about, so the candidate/head mismatch path required
    by the board after PRO-38/PRO-41 could never fire through this command)."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        work_item = "wi-mismatch"
        candidate_commit = run_mod.default_commit(work_item)
        live_head = "f" * 40
        assert live_head != candidate_commit
        trail_path = target / run_mod.TRAIL_REL
        forge = StubRealForge(repository="acme/widgets", head_sha=live_head)

        try:
            report = run_mod.run_lifecycle(
                target=target,
                work_item=work_item,
                port_factory=lambda _stage_id: FakeAdapter(trail_path=trail_path),
                forge=forge,
                commit=candidate_commit,
                pr_number=7,
            )
        except AttributeError as exc:
            record(False, "run_lifecycle does not reach for a FakeForge-only method", repr(exc))
            return

        record(report.stop_reason == "gate", "a candidate/head mismatch stops the run", report)
        verification = next((s for s in report.stages if s.stage == "verification"), None)
        record(verification is not None, "verification was reached", report.stages)
        record(
            verification is not None and verification.outcome != "pass",
            "verification does not pass when the forge-resolved head does not match the candidate",
            verification,
        )

        events = _events(trail_path)
        record(_entered_count(events, "release", work_item) == 0, "release never ran after the mismatch", events)


def case_a_completed_work_item_refuses_a_different_candidate_commit_rather_than_reusing_it() -> None:
    """PRO-49 (board rejection of PR #22's first round), reproduction 1. The board's own
    repro: complete `wi-bind` at commit A with both approvals, then re-run the **same**
    `--work-item` at a **different** `--commit`, with no `--answer` at all. Before this fix,
    `delivery/run.py`'s `_closed_outcome` matched `(stage, work_item)` alone — no commit — so
    this second call exited 0 reporting "0 ran and passed, 7 already done": every stage's
    commit-A evidence was silently credited to commit B. This must now refuse outright, before
    writing anything: trail bytes identical before and after the second call, and no trace of
    commit B anywhere in it."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        work_item = "wi-bind"
        trail_path = target / run_mod.TRAIL_REL
        commit_a = "aaaa1111aaaa1111aaaa1111aaaa1111aaaa1111"
        commit_b = "bbbb2222bbbb2222bbbb2222bbbb2222bbbb2222"

        code1, out1 = _run_cli(
            [
                "run", "--target", str(target), "--work-item", work_item, "--commit", commit_a,
                "--answer", "requirements=approve", "--answer", "release=approve",
            ]
        )
        record(code1 == 0, "completing wi-bind at commit A exits 0", f"code={code1} output={out1!r}")
        trail_after_first = _trail_bytes(trail_path)
        record(trail_after_first is not None, "a trail exists after the first call", trail_after_first)

        code2, out2 = _run_cli(["run", "--target", str(target), "--work-item", work_item, "--commit", commit_b])
        record(
            code2 != 0 and "already done" not in out2.lower(),
            "re-running wi-bind at commit B with no answers does not exit 0 reporting stages already done",
            f"code={code2} output={out2!r}",
        )

        trail_after_second = _trail_bytes(trail_path)
        record(
            trail_after_second == trail_after_first,
            "the trail is byte-identical before and after the refused commit-B run",
            (trail_after_first, trail_after_second),
        )
        record(
            commit_b not in (trail_after_second or b"").decode("utf-8"),
            "commit B appears nowhere in the trail",
            trail_after_second,
        )
        events = _events(trail_path)
        for stage in run_mod.STAGE_ORDER:
            exited = _exited(events, stage, work_item)
            record(
                exited is not None and exited.get("commit") == commit_a,
                f"{stage}'s recorded commit is still exactly commit A",
                exited,
            )


def case_a_completed_work_item_at_the_same_commit_is_still_reported_already_done() -> None:
    """The acceptance guard for the fix above: binding reuse to the commit must not break the
    ordinary idempotent re-run this system has always supported. Same work item, same commit,
    re-run with no new answers: still "already done", still exit 0, trail unchanged (nothing
    to write — every stage is already closed for the exact candidate being asked about)."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        work_item = "wi-same-commit"
        commit_a = "cccc3333cccc3333cccc3333cccc3333cccc3333"
        trail_path = target / run_mod.TRAIL_REL
        argv = [
            "run", "--target", str(target), "--work-item", work_item, "--commit", commit_a,
            "--answer", "requirements=approve", "--answer", "release=approve",
        ]
        code1, out1 = _run_cli(argv)
        record(code1 == 0, "the first call completes at commit A", f"code={code1} output={out1!r}")
        trail_after_first = _trail_bytes(trail_path)

        code2, out2 = _run_cli(
            ["run", "--target", str(target), "--work-item", work_item, "--commit", commit_a]
        )
        record(code2 == 0, "re-running at the SAME commit still exits 0", f"code={code2} output={out2!r}")
        record(
            "7 already done" in out2,
            "re-running at the same commit reports all seven stages already done",
            out2,
        )
        trail_after_second = _trail_bytes(trail_path)
        record(
            trail_after_second == trail_after_first,
            "re-running at the same commit writes nothing new to the trail",
            (trail_after_first, trail_after_second),
        )


def case_a_completed_work_item_reruns_with_a_short_commit_prefix_are_accepted_not_refused() -> None:
    """PRO-55, round 5 on PR #22, finding D. `_closed_stage`'s commit comparison
    (`delivery/run.py`) used to be plain `==`, but `_COMMIT_RE` accepts anything from 7 to 40
    hex characters, so a `--commit 19ba720`-style short, honest prefix of the full commit this
    work item actually completed at used to be wrongly refused as a different candidate.
    `commits_match` fixes that by comparing prefixes, not bytes — re-running with a short prefix
    of the exact same candidate must report "already done", not refuse.

    Also proves this is a prefix match, not "any short commit is fine": a same-length commit
    that is merely similar but genuinely a different candidate is still refused."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        work_item = "wi-prefix-reuse"
        commit_full = "19ba720aaaa1111aaaa1111aaaa1111aaaa1111"
        commit_prefix = commit_full[:7]
        trail_path = target / run_mod.TRAIL_REL

        code1, out1 = _run_cli(
            [
                "run", "--target", str(target), "--work-item", work_item, "--commit", commit_full,
                "--answer", "requirements=approve", "--answer", "release=approve",
            ]
        )
        record(code1 == 0, "completing wi-prefix-reuse at the full commit exits 0", f"code={code1} output={out1!r}")
        trail_after_first = _trail_bytes(trail_path)

        code2, out2 = _run_cli(
            ["run", "--target", str(target), "--work-item", work_item, "--commit", commit_prefix]
        )
        record(code2 == 0, "re-running with a short prefix of the same candidate exits 0", f"code={code2} output={out2!r}")
        record(
            "7 already done" in out2,
            "re-running with a short prefix of the same candidate reports all seven stages already done",
            out2,
        )
        trail_after_second = _trail_bytes(trail_path)
        record(
            trail_after_second == trail_after_first,
            "re-running with a matching short prefix writes nothing new to the trail",
            (trail_after_first, trail_after_second),
        )

        unrelated_same_length = "bbbbbbb"
        code3, out3 = _run_cli(
            ["run", "--target", str(target), "--work-item", work_item, "--commit", unrelated_same_length]
        )
        record(
            code3 != 0 and "already done" not in out3.lower(),
            "a same-length commit that is not a prefix of the recorded one is still refused",
            f"code={code3} output={out3!r}",
        )


def case_a_changed_candidate_mid_trail_is_rejected_before_any_new_commit_evidence_is_written() -> None:
    """PRO-49, reproduction 2 — the partial-trail case. Pause at `requirements` on commit A
    (exit 2: `discovery` has already closed for commit A), then resume the SAME work item at
    commit B with answers for both decisions. Before this fix, this was only caught at
    `release`, after `requirements`, `architecture`, `implementation` and `verification` had
    each already appended commit-B evidence on top of `discovery`'s commit-A evidence — a
    permanently mixed trail. It must now be rejected before the second call writes anything at
    all: `discovery` is already closed (for commit A) when the second call starts, so the
    commit mismatch is caught there, before `requirements` (the actual pause point) is ever
    looked at again."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        work_item = "wi-mix"
        commit_a = "aaaa1111aaaa1111aaaa1111aaaa1111aaaa1111"
        commit_b = "bbbb2222bbbb2222bbbb2222bbbb2222bbbb2222"
        trail_path = target / run_mod.TRAIL_REL

        code1, out1 = _run_cli(
            ["run", "--target", str(target), "--work-item", work_item, "--commit", commit_a]
        )
        record(code1 == 2, "the first call pauses at requirements on commit A", f"code={code1} output={out1!r}")
        events1 = _events(trail_path)
        record(_exited(events1, "discovery", work_item) is not None, "discovery already closed for commit A", events1)
        record(_exited(events1, "requirements", work_item) is None, "requirements is the pause point, not yet exited", events1)
        trail_after_first = _trail_bytes(trail_path)

        code2, out2 = _run_cli(
            [
                "run", "--target", str(target), "--work-item", work_item, "--commit", commit_b,
                "--answer", "requirements=approve", "--answer", "release=approve",
            ]
        )
        record(code2 != 0, "resuming the same work item at a different commit is refused", f"code={code2} output={out2!r}")
        record(code2 != 2, "the refusal is not reported as an ordinary pause", f"code={code2} output={out2!r}")

        trail_after_second = _trail_bytes(trail_path)
        record(
            trail_after_second == trail_after_first,
            "the trail is byte-identical before and after the refused commit-B resume — "
            "no partial, mixed-commit evidence is written",
            (trail_after_first, trail_after_second),
        )
        record(
            commit_b not in (trail_after_second or b"").decode("utf-8"),
            "commit B appears nowhere in the trail — not even partially, as reproduction 2 used to leave it",
            trail_after_second,
        )
        events2 = _events(trail_path)
        for stage in ("architecture", "implementation", "verification", "release", "outcomes"):
            record(
                _entered_count(events2, stage, work_item) == 0,
                f"{stage} was never entered by the rejected commit-B resume",
                events2,
            )


def case_an_eager_answer_for_a_pending_decision_is_commit_bound_before_it_writes_the_sidecar() -> None:
    """PRO-51, fix round 4 on PR #22 — T1, the exploit, closed. `_make_port_factory`'s eager
    per-stage answer used to filter a pending decision by `(stage, work_item)` alone, no commit
    comparison, and write straight to `FakeAdapter`'s sidecar answer file — the adapter's actual
    source of truth across calls — before `stage_runner.run_stage`'s own commit check (round 2's
    second enforcement point) ever ran. A resuming call at the wrong commit was still correctly
    refused, but only *after* its `--answer` had already been persisted against the *old*
    candidate's decision: a later call back at the original commit, with no `--answer` at all,
    read that persisted answer off the sidecar and walked straight through — an approval given
    for one candidate, spent on another, routed through the sidecar instead of the trail (the
    same class of defect PRO-49 closed twice over for the trail itself, reached a third way).

    `discovery` is disabled here so `requirements` is the first stage this loop ever calls a
    runner for. That is deliberate, not incidental: `requirements` only ever *pauses* here, it
    never *closes*, so `run_lifecycle`'s own already-closed-stage check (`delivery/run.py`'s
    `_closed_stage`, exercised directly by `tools/test_delivery_run.py`'s other PRO-49 cases)
    never has anything to compare commits against and does not fire first — if `discovery` ran
    and closed ahead of `requirements`, *that* check would catch the commit-B re-run before this
    case ever reached the eager-answer block this fix actually changes, and T1 would be
    exercising the wrong defect."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        work_item = "wi-eager-bind"
        commit_a = "aaaa1111aaaa1111aaaa1111aaaa1111aaaa1111"
        commit_b = "bbbb2222bbbb2222bbbb2222bbbb2222bbbb2222"
        trail_path = target / run_mod.TRAIL_REL

        # Materialize discovery's artifact (a fixed path, not partitioned by --work-item) under
        # a throwaway work item, then disable discovery for the scenario's own work item — so
        # `requirements` below is the first stage THIS work item's run ever calls a runner for,
        # without `run_lifecycle`'s already-closed-stage check (`delivery/run.py`'s
        # `_closed_stage`) having a closed `discovery` to compare commits against and fire on
        # first, ahead of the eager-answer block this case actually exercises.
        prep_code, prep_out = _run_cli(
            [
                "run", "--target", str(target), "--work-item", "wi-eager-bind-prep", "--commit", commit_a,
                "--short-name", "sample change (prep, discovery artifact only)",
            ]
        )
        record(prep_code == 2, "the prep run produces discovery's artifact and pauses at requirements", f"code={prep_code} output={prep_out!r}")
        config_dir = target / ".delivery"
        (config_dir / "config.yaml").write_text("stages:\n  discovery:\n    enabled: false\n", encoding="utf-8")

        code1, out1 = _run_cli(["run", "--target", str(target), "--work-item", work_item, "--commit", commit_a])
        record(code1 == 2, "the first call pauses at requirements on commit A", f"code={code1} output={out1!r}")
        events1 = _events(trail_path)
        record(_exited(events1, "requirements", work_item) is None, "requirements has not exited — it is the pause point", events1)
        trail_after_first = _trail_bytes(trail_path)
        sidecar_after_first = _sidecar_bytes(trail_path)

        code2, out2 = _run_cli(
            [
                "run", "--target", str(target), "--work-item", work_item, "--commit", commit_b,
                "--answer", "requirements=approve",
            ]
        )
        record(code2 != 0, "step 2 — resuming at a different commit with --answer is refused", f"code={code2} output={out2!r}")
        record(code2 != 2, "step 2's refusal is not reported as an ordinary pause", f"code={code2} output={out2!r}")

        trail_after_second = _trail_bytes(trail_path)
        record(
            trail_after_second == trail_after_first,
            "step 2 — the trail is byte-identical across the refused commit-B resume",
            (trail_after_first, trail_after_second),
        )
        sidecar_after_second = _sidecar_bytes(trail_path)
        record(
            sidecar_after_second == sidecar_after_first,
            "step 2 — the sidecar answers file is byte-identical across the refused commit-B "
            "resume: the eager answer must not have reached FakeAdapter.answer at all",
            (sidecar_after_first, sidecar_after_second),
        )

        # The assertion that actually matters (per the brief: the first three can pass while
        # the harm remains). Re-run at the ORIGINAL commit, no --answer at all. If the eager
        # block's write ever reached the sidecar despite step 2's refusal, this walks straight
        # through on an approval no human ever gave for commit A.
        code3, out3 = _run_cli(["run", "--target", str(target), "--work-item", work_item, "--commit", commit_a])
        record(
            code3 == 2,
            "step 3 — re-running at the ORIGINAL commit with no --answer still STOPS FOR A "
            "HUMAN at requirements, rather than walking through on the commit-B attempt's "
            "sidecar-persisted answer",
            f"code={code3} output={out3!r}",
        )
        events3 = _events(trail_path)
        record(_exited(events3, "requirements", work_item) is None, "step 3 — requirements still has not exited at commit A", events3)


def case_an_eager_answer_at_the_same_commit_still_fires_and_completes_the_run() -> None:
    """PRO-51, fix round 4 on PR #22 — T2, the acceptance case. Commit-binding the eager answer
    in `_make_port_factory` must not turn an ordinary same-candidate resume into a refusal: pause
    at `requirements` on commit A, then resume at the SAME commit A supplying
    `--answer requirements=approve` (and `release=approve`, reached once requirements clears).
    The eager answer must still fire and the run must still complete, exactly as it did before
    this fix — this is the case most likely to break by over-correcting T1."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        work_item = "wi-eager-same-commit"
        commit_a = "cccc4444cccc4444cccc4444cccc4444cccc4444"
        trail_path = target / run_mod.TRAIL_REL

        code1, out1 = _run_cli(["run", "--target", str(target), "--work-item", work_item, "--commit", commit_a])
        record(code1 == 2, "the first call pauses at requirements", f"code={code1} output={out1!r}")

        code2, out2 = _run_cli(
            [
                "run", "--target", str(target), "--work-item", work_item, "--commit", commit_a,
                "--answer", "requirements=approve", "--answer", "release=approve",
            ]
        )
        record(
            code2 == 0,
            "resuming at the SAME commit with --answer completes the run — commit-binding does "
            "not break the ordinary resume path",
            f"code={code2} output={out2!r}",
        )
        events2 = _events(trail_path)
        for stage in run_mod.STAGE_ORDER:
            exited = _exited(events2, stage, work_item)
            record(exited is not None and exited.get("outcome") == "pass", f"{stage} exited pass", exited)


def case_adapter_paperclip_requires_a_paperclip_issue_id() -> None:
    """PRO-44 AC1: selecting the paperclip adapter without naming the target issue is a
    command-line mistake, not a run that proceeds against nothing. Refused before anything
    touches the trail or the network."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        code, out = _run_cli(
            ["run", "--target", str(target), "--work-item", "wi-pc-no-issue", "--adapter", "paperclip"]
        )
        record(
            code == 1, "missing --paperclip-issue-id with --adapter paperclip is refused, exit 1",
            f"code={code} output={out!r}",
        )
        record("--paperclip-issue-id" in out, "the error names the missing option", out)
        record(
            not (target / run_mod.TRAIL_REL).exists(),
            "nothing is written to the trail before this check runs", out,
        )


def case_paperclip_issue_id_requires_adapter_paperclip() -> None:
    """The reverse mistake: naming an issue id without selecting the adapter that would use it
    is refused rather than silently ignored by the default (fake) adapter."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        code, out = _run_cli(
            [
                "run", "--target", str(target), "--work-item", "wi-pc-stray-issue",
                "--paperclip-issue-id", "some-issue",
            ]
        )
        record(
            code == 1, "--paperclip-issue-id with the default (fake) adapter is refused, exit 1",
            f"code={code} output={out!r}",
        )
        record("--adapter paperclip" in out, "the error names what --paperclip-issue-id requires", out)


def case_answer_is_refused_with_adapter_paperclip() -> None:
    """`--answer` injects an answer into `FakeAdapter`'s own sidecar file (ADR-0002 amendment) —
    it has no meaning against a real control plane, where a human answers the interaction
    itself, not this command line. Accepting it silently would either be ignored (confusing) or
    imply the CLI could speak for a human it never asked; refused instead, before anything
    touches the trail."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        code, out = _run_cli(
            [
                "run", "--target", str(target), "--work-item", "wi-pc-answer",
                "--adapter", "paperclip", "--paperclip-issue-id", "some-issue",
                "--answer", "requirements=approve",
            ]
        )
        record(code == 1, "--answer with --adapter paperclip is refused, exit 1", f"code={code} output={out!r}")
        record("--answer" in out and "paperclip" in out, "the error explains why", out)
        record(
            not (target / run_mod.TRAIL_REL).exists(),
            "nothing is written to the trail before this check runs", out,
        )


def case_adapter_paperclip_fails_closed_with_no_credentials_rather_than_falling_back_to_fake() -> None:
    """PRO-44 AC5: if the paperclip adapter cannot reach Paperclip, the run must stop with a
    clear, non-zero exit — never fall back to `FakeAdapter`, and never record a pass it could
    not obtain. This plants the simplest version of "cannot reach Paperclip" (no credentials at
    all in the environment) and checks all three things that distinguish failing closed from a
    silent fallback: the exit code, that the error names the missing variable (not a value, and
    not a confusing traceback), and that the stage which actually needed Paperclip never exits —
    because a fallback to `FakeAdapter` would have auto-answered it and let the run complete."""
    env_backup = {k: os.environ.get(k) for k in ("PAPERCLIP_API_URL", "PAPERCLIP_API_KEY", "PAPERCLIP_COMPANY_ID")}
    for k in env_backup:
        os.environ.pop(k, None)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            work_item = "wi-pc-no-creds"
            code, out = _run_cli(
                [
                    "run", "--target", str(target), "--work-item", work_item,
                    "--adapter", "paperclip", "--paperclip-issue-id", "throwaway-issue",
                ]
            )
            record(
                code == 3, "no credentials: the run fails closed with exit 3, not a silent success",
                f"code={code} output={out!r}",
            )
            record(
                "PAPERCLIP_API_URL" in out and "not set" in out,
                "the error names the missing environment variable, not a credential value", out,
            )
            events = _events(target / run_mod.TRAIL_REL)
            record(
                _exited(events, "discovery", work_item) is not None,
                "discovery, which needs no human decision, still completed for real before the "
                "failure — the trail is not corrupted, just incomplete",
                events,
            )
            record(
                _exited(events, "requirements", work_item) is None,
                "requirements — the stage that actually needed Paperclip — never recorded a "
                "stage.exited; a fallback to FakeAdapter would have auto-answered it and let the "
                "run complete",
                events,
            )
            discovery_events = [e for e in events if e.get("stage") == "discovery"]
            record(
                bool(discovery_events) and all(e.get("project") == "delivery-run" for e in discovery_events),
                "evidence was stamped with the paperclip composition root's project key, not "
                "FakeAdapter's own 'fake-project' default — confirming this ran against the real "
                "adapter wiring, not a silent fallback",
                discovery_events,
            )
    finally:
        for k, v in env_backup.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


CASES = [
    case_one_invocation_completes_all_seven_stages_with_answers_supplied_up_front,
    case_resume_after_pause_does_not_redo_completed_stages_or_reask_answered_decisions,
    case_a_rejected_decision_stops_the_run_before_later_stages_ever_run,
    case_an_invalid_answer_option_is_refused_rather_than_silently_ignored,
    case_a_reinvocation_against_an_already_complete_work_item_reports_zero_ran_stages,
    case_a_disabled_stage_is_reported_separately_from_stages_that_ran,
    case_an_invalid_commit_format_is_rejected,
    case_run_lifecycle_is_adapter_agnostic_and_fails_closed_on_a_candidate_head_mismatch,
    case_a_corrupt_trail_exits_differently_from_an_orderly_gate_stop,
    case_a_completed_work_item_refuses_a_different_candidate_commit_rather_than_reusing_it,
    case_a_completed_work_item_at_the_same_commit_is_still_reported_already_done,
    case_a_completed_work_item_reruns_with_a_short_commit_prefix_are_accepted_not_refused,
    case_a_changed_candidate_mid_trail_is_rejected_before_any_new_commit_evidence_is_written,
    case_an_eager_answer_for_a_pending_decision_is_commit_bound_before_it_writes_the_sidecar,
    case_an_eager_answer_at_the_same_commit_still_fires_and_completes_the_run,
    case_adapter_paperclip_requires_a_paperclip_issue_id,
    case_paperclip_issue_id_requires_adapter_paperclip,
    case_answer_is_refused_with_adapter_paperclip,
    case_adapter_paperclip_fails_closed_with_no_credentials_rather_than_falling_back_to_fake,
]


def main() -> int:
    for case in CASES:
        try:
            case()
        except Exception as exc:  # noqa: BLE001
            failures.append(f"{case.__name__}: raised {exc!r}")
    print(f"test_delivery_run: {passes} passed, {len(failures)} failed")
    for f in failures:
        print(f"  FAIL: {f}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
