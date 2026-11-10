"""The `delivery` CLI: validate, apply, status, ledger, run. Python 3, standard library plus
the same PyYAML/jsonschema pair `tools/validate.py` already depends on (see this PR's
description for why that pair, and not `delivery`'s own code, is the dependency).

`cmd_run` is this module's one exception to never naming a concrete adapter: `delivery/run.py`
(the orchestration loop `cmd_run` calls into) is adapter-agnostic by construction (ADR-0002),
taking a `port_factory` and a `forge` as parameters — this function is where PRO-43 picks
`FakeAdapter` / `FakeForge` as this slice's default, the one concrete choice the loop itself
never makes, and where PRO-44 adds `--adapter paperclip` as a second, selectable choice for the
orchestration half (`PaperclipAdapter` over the real `HttpPaperclipTransport`) — the forge stays
`FakeForge` either way; see README's "known limitation" for why. `tools/check_containment.py`'s
`ALLOWED_FILES` names this file for exactly that reason, the same way it already names each
runner's own test module."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

CORE_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CORE_ROOT / "tools"))
from validate import validate_target  # noqa: E402

from adapters.fake.adapter import FakeAdapter  # noqa: E402
from adapters.fake.forge import FakeForge  # noqa: E402
from adapters.paperclip.adapter import PaperclipAdapter  # noqa: E402
from adapters.paperclip.transport import HttpPaperclipTransport  # noqa: E402

from delivery import apply as apply_mod
from delivery import ledger as ledger_mod
from delivery import run as run_mod
from delivery import status as status_mod
from delivery.orchestration.port import HumanDecision, pending_decisions
from delivery.stage_runner import (
    StageBlockedOnCandidateMismatch,
    describe_recorded_commit,
    last_recorded_commit,
)


def cmd_validate(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    problems, _ = validate_target(target)
    if problems:
        print(f"validate: {len(problems)} problem(s)\n")
        for p in problems:
            print(f"  {p}")
        return 1
    print(f"validate: clean — {target}")
    return 0


def cmd_apply(args: argparse.Namespace) -> int:
    return apply_mod.run_apply(Path(args.target).resolve(), force=args.force)


def cmd_status(args: argparse.Namespace) -> int:
    return status_mod.run_status(Path(args.target).resolve())


def cmd_ledger(args: argparse.Namespace) -> int:
    return ledger_mod.run_ledger(Path(args.target).resolve(), generated_at=args.generated_at)


def _parse_answers(raw: list[str]) -> dict[str, str]:
    """`["requirements=approve", "release=approve"]` -> `{"requirements": "approve", ...}`.
    Raises `ValueError` naming the bad entry rather than silently dropping it."""
    answers: dict[str, str] = {}
    for entry in raw:
        if "=" not in entry:
            raise ValueError(f"--answer {entry!r} is not STAGE=OPTION (missing '=')")
        stage_id, option_id = entry.split("=", 1)
        stage_id, option_id = stage_id.strip(), option_id.strip()
        if not stage_id or not option_id:
            raise ValueError(f"--answer {entry!r} is not STAGE=OPTION (empty stage or option)")
        answers[stage_id] = option_id
    return answers


def _stage_decision_options() -> dict[str, frozenset[str]]:
    """`{stage_id: {option ids}}` for every entry in `policies/human-decisions.yaml`'s
    `stage_decisions` — today, `requirements` and `release`. Read from the policy file rather
    than hardcoded, the same reason `delivery/ledger.py`'s own classification reads it rather
    than keeping a second copy of the same list that could silently drift from it."""
    policy = ledger_mod.load_human_decisions_policy()
    return {
        entry["stage"]: frozenset(entry.get("options") or ())
        for entry in policy.get("stage_decisions") or []
        if isinstance(entry, dict) and entry.get("stage")
    }


def _validate_answers(answers: dict[str, str], known_options: dict[str, frozenset[str]]) -> None:
    """Raise `ValueError` for any `--answer` naming an option its stage's decision does not
    offer, before the caller does anything that could write to the trail (PRO-47 finding 5).

    Before this existed, the only place a bad option was ever caught was inside
    `FakeAdapter._do_open_human_decision`'s `decide` callback (still checked there too, as a
    second, independent guard against the specific decision actually opened) — by which point
    `run_stage` had already recorded `stage.entered`, every `artifact.produced`, and
    `gate.evaluated` for a fresh stage. The `ValueError` propagated out of `open_human_decision`
    *before* `human.decision_requested` was ever appended, leaving the trail with an open
    `stage.entered` and no pending decision — exactly the `paused_on_other` state
    `delivery.stage_runner.run_stage` refuses to resume automatically. A typo in `--answer`
    then permanently required hand-editing the evidence trail to recover. Checking the full
    answer set up front, against the stage decisions' own declared option lists, means a typo
    is refused before a single event is written, and the command can simply be retried.

    A stage named in `answers` that declares no `stage_decisions` entry (not in
    `known_options`) is not an error here — the same as today, that answer is simply never
    consulted, because no decision is ever opened for a stage that does not require one.
    """
    for stage_id, option_id in answers.items():
        options = known_options.get(stage_id)
        if options is None:
            continue
        if option_id not in options:
            raise ValueError(
                f"--answer {stage_id}={option_id!r} is not one of this decision's options: "
                f"{sorted(options)}"
            )


def _make_port_factory(trail_path: Path, work_item: str, answers: dict[str, str], resolved_commit: str):
    """One `FakeAdapter` per stage call (PRO-43). Two separate mechanisms, for two separate
    moments a decision can need an answer:

    - **Opening fresh, this call**: the `decide` callback below answers it immediately if
      `--answer` named this stage, so a stage whose decision is opened and answered in the same
      `delivery run` invocation can resume and exit before the loop moves on (what makes "one
      invocation completes all seven stages" possible at all).
    - **Already open from an earlier invocation**: `decide` is not consulted for this — a
      resuming call reaches `OrchestrationPort.resume_human_decision`, never
      `open_human_decision`, so nothing here would otherwise run for it. `pending_decisions`
      finds that still-open handle on the trail and `FakeAdapter.answer` (a test/CLI-adapter
      helper, not part of the generic port — this is why this lives here and not in
      `delivery/run.py`) answers it before the runner is called, exactly standing in for "a
      human answered the card" on a real platform.

    The sidecar answer file next to `trail_path` (not this adapter instance) is `FakeAdapter`'s
    actual source of truth across calls, so a fresh instance per stage costs nothing and keeps
    one stage's answer from ever being offered to another's decision.

    `resolved_commit` (PRO-51, fix round 4 on PR #22) is the exact value `cmd_run` resolved via
    `run_mod.resolve_commit` and threads through to `run_lifecycle` — passed in rather than
    re-derived here, so the two cannot drift. The second bullet above used to answer *any*
    pending decision matching `(stage, work_item)` with no regard for which candidate commit it
    was opened against, and it wrote straight to the sidecar — `FakeAdapter`'s durable,
    cross-call source of truth — before `stage_runner.run_stage`'s own commit check (the second
    of the two independent enforcement points from PRO-49) ever ran. A caller resuming at a
    different commit was correctly refused by that later check, but only after this block had
    already persisted its `--answer` against the old candidate's decision; a later call at the
    *original* commit, answered or not, then read that persisted answer back and walked straight
    through — the exact harm ADR-0005 exists to prevent, reached a third way. This block now
    checks the same fact `run_stage` checks, the same way, before calling `port.answer` at all:
    a pending decision with no provable match to `resolved_commit` gets no write, here or in
    `stage_runner.run_stage` — neither the trail nor the sidecar. Back-compat default matches
    round 2: a pending decision with no recorded commit is refused, not waved through.
    """

    def factory(stage_id: str) -> FakeAdapter:
        def decide(prompt: str, options):
            option_id = answers.get(stage_id)
            if option_id is None:
                return None
            valid = {o.id for o in options}
            if option_id not in valid:
                raise ValueError(
                    f"--answer {stage_id}={option_id!r} is not one of this decision's options: "
                    f"{sorted(valid)}"
                )
            return HumanDecision(option_id=option_id, responder="delivery-run-cli")

        port = FakeAdapter(trail_path=trail_path, decide=decide)

        option_id = answers.get(stage_id)
        if option_id is not None:
            for handle in pending_decisions(trail_path):
                if handle.stage != stage_id or handle.work_item != work_item:
                    continue
                if option_id not in handle.option_ids:
                    raise ValueError(
                        f"--answer {stage_id}={option_id!r} is not one of this decision's "
                        f"options: {sorted(handle.option_ids)}"
                    )
                recorded_commit = last_recorded_commit(trail_path, stage_id, work_item)
                if recorded_commit != resolved_commit:
                    raise StageBlockedOnCandidateMismatch(
                        f"stage {stage_id!r} (work item {work_item!r}) has a pending human "
                        f"decision opened against {describe_recorded_commit(recorded_commit)}, "
                        f"but this run is for commit {resolved_commit!r} — refusing to let "
                        f"--answer {stage_id}={option_id!r} be recorded against a decision "
                        "opened for a different candidate. This check itself writes nothing — "
                        "neither the evidence trail nor FakeAdapter's sidecar answer file, which "
                        "an earlier round of this fix left reachable before this check existed "
                        "(PRO-51, fix round 4 on PR #22; same guarantee PRO-49's two enforcement "
                        "points already give the trail itself) — but a stage earlier than "
                        f"{stage_id!r} in this same run may already have run for real and "
                        "written its own trail evidence before this check was reached; the "
                        "trail is append-only, so that evidence stands regardless. Re-run at "
                        "the commit this decision was opened for to answer it, or use a new "
                        "--work-item to run a different candidate."
                    )
                port.answer(handle.id, option_id, responder="delivery-run-cli")

        return port

    return factory


def _project_key(target: Path) -> str:
    """The value to stamp as `project` on every evidence event a `PaperclipAdapter` records
    (`evidence/schema/event.schema.json`'s own description: "Project key from
    .delivery/config.yaml. Never a repository URL or owner" — and its `pattern` enforces that:
    lowercase, digits, hyphens only, nothing like `args.repository`'s `"owner/name"` shape).

    `FakeAdapter` never needed this: `_make_port_factory` never passes a `project` at all, so it
    falls back to `FakeAdapter`'s own schema-valid default (`"fake-project"`). Building a real
    `PaperclipAdapter` without an equally careful choice here raised `InvalidEvidenceEvent` on
    this command's very first `stage.entered` the moment `--repository` (default
    `"fake-owner/fake-repo"`) was reused as `project` instead — caught locally while wiring this
    in, not by a test, which is why `tools/test_delivery_run.py` now has a case for it.

    Read the same place `delivery/apply.py`'s own composition root reads it
    (`.delivery/config.yaml`'s `project.key`, already schema-pinned to this exact pattern), with
    the same bare-target fallback `delivery/run.py`'s `_resolved_stages` already uses for stage
    overrides: `delivery run` works against a target with no config yet (no `apply` required
    first), and evidence stamped with a fixed, schema-valid placeholder beats failing the run
    over a field nothing downstream reads back yet.
    """
    config_path = target / ".delivery" / "config.yaml"
    if config_path.is_file():
        doc = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        key = (doc.get("project") or {}).get("key")
        if key:
            return key
    return "delivery-run"


def _make_paperclip_port_factory(
    *, trail_path: Path, issue_id: str, project: str, run_id: str, core_version: str
):
    """One `PaperclipAdapter` per stage call (PRO-44), each wrapping a fresh
    `HttpPaperclipTransport` — the real thing, never a stub (`adapters/paperclip/transport.py`'s
    own module docstring: `HttpPaperclipTransport` is "used when this adapter actually runs
    inside a Paperclip agent," which is exactly what this composition root now does).

    Unlike `_make_port_factory`'s `FakeAdapter` factory above, there is no `decide` callback and
    no `--answer` short-circuit here: Paperclip answers a saved decision by a human acting on it
    through the control plane, on a later run — never through this process's own command line
    (ADR-0002 amendment). `cmd_run` refuses `--answer` outright when `--adapter paperclip` is
    selected, before this factory is ever built, rather than silently ignoring an option that
    cannot mean anything against a real adapter.

    Every `PaperclipAdapter` instance this returns is built with the *same* `issue_id` —
    `delivery run --paperclip-issue-id`'s value — regardless of which stage is asking or what
    this call's own `--work-item` is. `adapters/paperclip/adapter.py`'s `_do_open_human_decision`
    docstring is the other half of this: the delivery-lifecycle `work_item` string
    `stage_runner.run_stage` threads through the generic port contract is not a Paperclip issue
    id and must never be read as one, so both pauses in one `delivery run` invocation — and
    every resuming call after them — land on this one named issue.

    No fallback: `HttpPaperclipTransport` reads `PAPERCLIP_API_URL`, `PAPERCLIP_API_KEY`, and
    `PAPERCLIP_COMPANY_ID` from the environment at call time and raises `RuntimeError` naming
    the missing variable if one is absent — it never substitutes a default or a fake value.
    Any failure to reach the real control plane (a missing credential, a non-2xx response, an
    interaction that reached a terminal state with no answer) propagates up through
    `run_lifecycle` uncaught here, and `cmd_run`'s existing catch-all reports it and exits 3 —
    the same "stop and say so, never guess" discipline this CLI already applies to a corrupt
    evidence trail. This adapter never records a `pass` it could not honestly obtain, and it
    never falls back to `FakeAdapter` — if this factory cannot build a working transport, or the
    transport cannot reach Paperclip, the run stops here, not with a silently fake decision.
    """

    def factory(stage_id: str) -> PaperclipAdapter:
        return PaperclipAdapter(
            transport=HttpPaperclipTransport(),
            issue_id=issue_id,
            trail_path=trail_path,
            project=project,
            run=run_id,
            core_version=core_version,
        )

    return factory


def cmd_run(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    try:
        answers = _parse_answers(args.answer)
        _validate_answers(answers, _stage_decision_options())
        resolved_commit = run_mod.resolve_commit(args.work_item, args.commit)
    except ValueError as exc:
        print(f"run: {exc}")
        return 1

    if args.adapter == "paperclip":
        if not args.paperclip_issue_id:
            print("run: --adapter paperclip requires --paperclip-issue-id")
            return 1
        if answers:
            print(
                "run: --answer is not supported with --adapter paperclip — the requirements and "
                "release pauses become real interactions on --paperclip-issue-id "
                f"{args.paperclip_issue_id!r}; a human answers there, and this same command is "
                "re-run, unchanged, to pick the answer up"
            )
            return 1
    elif args.paperclip_issue_id:
        print("run: --paperclip-issue-id requires --adapter paperclip")
        return 1

    trail_path = target / run_mod.TRAIL_REL
    # The forge stays fake regardless of --adapter (PRO-44's stated known limitation): this
    # slice wires a real orchestration adapter, not a real forge. A real-repo pilot with real
    # GitHub Actions is Slice C, deferred by board decision — see README.
    forge = FakeForge(repository=args.repository)
    # This is the fake-only composition root (`tools/check_containment.py`'s `ALLOWED_FILES`
    # names this file for exactly this reason): `delivery.run.run_lifecycle` is
    # adapter-agnostic by construction and never scripts a concrete forge itself (PRO-47
    # finding 3 — it used to, which made `ci-green-on-head` tautological through this command
    # and crashed against any `ForgePort` that was not `FakeForge`). `resolved_commit` is the
    # same value `run_lifecycle` independently resolves and threads through to `verification`,
    # computed once here via `resolve_commit` so the two cannot drift apart.
    forge.script(
        args.pr_number, head_sha=resolved_commit, workflow="ci", status="completed",
        conclusion="success", run_id="1", run_attempt=1, run_url="https://example.invalid/actions/runs/1",
    )

    if args.adapter == "paperclip":
        port_factory = _make_paperclip_port_factory(
            trail_path=trail_path,
            issue_id=args.paperclip_issue_id,
            project=_project_key(target),
            run_id=args.work_item,
            core_version=apply_mod.core_version(),
        )
    else:
        port_factory = _make_port_factory(trail_path, args.work_item, answers, resolved_commit)

    try:
        report = run_mod.run_lifecycle(
            target=target,
            work_item=args.work_item,
            port_factory=port_factory,
            forge=forge,
            commit=resolved_commit,
            pr_number=args.pr_number,
            short_name=args.short_name,
            generated_at=args.generated_at,
        )
    except Exception as exc:  # noqa: BLE001 — caught to report cleanly, re-raised as exit 3
        # PRO-47 finding 6: this used to return 1, the same code an orderly gate stop returns
        # below — a raw `json.JSONDecodeError` from a corrupt trail and "a gate failed, as
        # designed" were indistinguishable to anything reading only `$?`. Everything that can
        # reach here (`CorruptEvidenceTrail`, `StageBlockedOnUnknownState`,
        # `StageBlockedOnCandidateMismatch`, a missing input artifact, ...) is this loop or a
        # runner refusing to guess past something it cannot honestly resolve — never a
        # `RunReport.stop_reason`, which is how every *orderly* stop (gate, pause) is reported
        # instead. See `build_parser`'s `p_run` help for the full exit-code table.
        #
        # R4 (PRO-51, fix round 4 on PR #22, documented only — no code change this round): exit
        # 3 is one code for two different shapes of "could not honestly resolve" — a trail this
        # loop cannot even parse (`CorruptEvidenceTrail`) and a trail it can parse perfectly well
        # but that proves the candidate changed (`StageBlockedOnCandidateMismatch`). A caller
        # reading only `$?` cannot tell "fix your trail" from "fix your --commit" apart from exit
        # 1 (an orderly gate stop) and exit 2 (paused), but also cannot tell them apart from each
        # other. Left as one code this round rather than split, because every caller today
        # (`tools/test_delivery_run.py`, this PR's own CI gates) only ever branches on
        # "3 vs. not 3"; splitting it is this ticket's call to make, not this round's, and would
        # cost every one of those call sites a second comparison for a distinction nothing yet
        # reads.
        print(f"run: unexpected error — {exc}")
        return 3

    print(f"delivery run: work_item={report.work_item} commit={report.commit}\n")
    for s in report.stages:
        if s.status == "exited":
            print(f"  {s.stage:<14} exited        outcome={s.outcome}")
        elif s.status == "already_done":
            print(f"  {s.stage:<14} already done  outcome={s.outcome}")
        elif s.status == "disabled":
            print(f"  {s.stage:<14} disabled (this project's config.yaml turned it off)")
        elif s.status == "paused":
            options = " | ".join(s.options)
            print(f"  {s.stage:<14} PAUSED        {s.prompt} ({options})")

    print()
    if report.stop_reason is None:
        ran_and_passed = sum(1 for s in report.stages if s.status == "exited")
        already_done = sum(1 for s in report.stages if s.status == "already_done")
        disabled = sum(1 for s in report.stages if s.status == "disabled")
        print(
            f"run: complete — {len(report.stages)}/{len(run_mod.STAGE_ORDER)} stages accounted for "
            f"({ran_and_passed} ran and passed, {already_done} already done, {disabled} disabled)"
        )
        return 0
    if report.stop_reason == "paused":
        paused = report.stages[-1]
        if args.adapter == "paperclip":
            print(
                f"run: paused at {paused.stage!r} — a real interaction is now open on "
                f"--paperclip-issue-id {args.paperclip_issue_id!r}; once a human answers it "
                f"there, re-run this same command with --work-item {report.work_item} --commit "
                f"{report.commit} --adapter paperclip --paperclip-issue-id "
                f"{args.paperclip_issue_id!r} (unchanged, no --answer) to continue"
            )
        else:
            print(
                f"run: paused at {paused.stage!r} awaiting a human decision — re-run this same "
                f"command with --work-item {report.work_item} --commit {report.commit} and "
                f"--answer {paused.stage}=<option> to continue"
            )
        return 2
    stopped = report.stages[-1]
    print(f"run: stopped — {stopped.stage!r} did not pass its gate (outcome={stopped.outcome})")
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="delivery", description="The core/config install seam (ADR-0001).")
    sub = parser.add_subparsers(dest="command", required=True)

    p_validate = sub.add_parser("validate", help="validate a target repository's .delivery/config.yaml")
    p_validate.add_argument("--target", default=".", help="path to the target repository (default: .)")
    p_validate.set_defaults(func=cmd_validate)

    p_apply = sub.add_parser("apply", help="install the core into a target repository")
    p_apply.add_argument("--target", required=True, help="path to the target repository")
    p_apply.add_argument(
        "--force", action="store_true", help="overwrite hand-edited generated files (records an evidence event)"
    )
    p_apply.set_defaults(func=cmd_apply)

    p_status = sub.add_parser("status", help="report installed core_version, enabled stages, override count")
    p_status.add_argument("--target", default=".", help="path to the target repository (default: .)")
    p_status.set_defaults(func=cmd_status)

    p_ledger = sub.add_parser("ledger", help="render the derived process ledger from a target's evidence trail")
    p_ledger.add_argument("--target", default=".", help="path to the target repository (default: .)")
    p_ledger.add_argument(
        "--generated-at",
        default=None,
        help="RFC 3339 timestamp to stamp the ledger with (default: now). Set this for reproducible output.",
    )
    p_ledger.set_defaults(func=cmd_ledger)

    p_run = sub.add_parser(
        "run",
        help="run all seven lifecycle stages end to end against a selectable orchestration adapter",
        description=(
            "Drives discovery -> requirements -> architecture -> implementation -> verification "
            "-> release -> outcomes, in that order, against the existing stage runners "
            "(delivery/stage_runner.py). A stage already closed in the trail for --work-item is "
            "never redone, PROVIDED --commit (or its --work-item-derived default) names the same "
            "commit it was closed for; a --work-item re-run at a different commit refuses outright "
            "(exit 3) rather than reporting someone else's evidence as this commit's own "
            "(PRO-49) — use a new --work-item to run a different candidate. A stage with a "
            "required human decision pauses the run (exit 2). With --adapter fake (default), "
            "--answer supplies this call's decision for it immediately; re-running the same "
            "command with that decision now answered, at the SAME commit, resumes from where it "
            "paused. With --adapter paperclip (PRO-44), the pause opens a real interaction on "
            "--paperclip-issue-id instead, --answer is refused, and a human answers on that issue "
            "before the same command, re-run unchanged, picks it up — see --adapter's own help. A "
            "gate that does not pass (fail or blocked) stops the run (exit 1). The forge stays "
            "fake regardless of --adapter — no real PR or CI in this slice. "
            "Exit codes: 0 complete, 1 a gate did not pass or bad command-line input (--answer, "
            "--commit, --adapter/--paperclip-issue-id), 2 paused awaiting a human decision, 3 an "
            "unexpected error — a corrupt evidence trail, a --commit that disagrees with this "
            "work item's trail, or the paperclip adapter failing to reach Paperclip — distinct "
            "from an orderly stop."
        ),
    )
    p_run.add_argument("--target", required=True, help="path to the target repository")
    p_run.add_argument(
        "--work-item", default="run",
        help="work item id scoping this lifecycle instance in the trail (default: run)",
    )
    p_run.add_argument(
        "--commit", default=None,
        help="candidate commit sha threaded through every stage (default: derived from --work-item)",
    )
    p_run.add_argument(
        "--pr-number", type=int, default=1,
        help="pull request number the fake forge resolves verification's CI check against (default: 1)",
    )
    p_run.add_argument(
        "--short-name", default="sample change",
        help="short name used in the generated artifacts (default: 'sample change')",
    )
    p_run.add_argument(
        "--repository", default="fake-owner/fake-repo",
        help="repository name recorded against the fake forge (default: fake-owner/fake-repo)",
    )
    p_run.add_argument(
        "--answer", action="append", default=[], metavar="STAGE=OPTION",
        help=(
            "answer a stage's pending human decision, e.g. requirements=approve or "
            "release=approve (repeatable; see --help output above for when this is needed). "
            "Only valid with --adapter fake (default) — refused with --adapter paperclip."
        ),
    )
    p_run.add_argument(
        "--generated-at", default=None,
        help="RFC 3339 timestamp stamped on the outcomes stage's embedded ledger (default: now)",
    )
    p_run.add_argument(
        "--adapter", choices=["fake", "paperclip"], default="fake",
        help=(
            "orchestration adapter the requirements and release pauses go through (PRO-44). "
            "'fake' (default): in-memory, no network, answered via --answer. 'paperclip': opens "
            "real interactions on --paperclip-issue-id against a live Paperclip instance "
            "(reads PAPERCLIP_API_URL, PAPERCLIP_API_KEY, PAPERCLIP_COMPANY_ID from the "
            "environment; stops with a non-zero exit and no fallback if it cannot reach "
            "Paperclip) — a human answers on that issue, and re-running this same command, "
            "unchanged, picks the answer up. The forge stays fake either way: no real PR or CI "
            "in this slice (see README's 'known limitation')."
        ),
    )
    p_run.add_argument(
        "--paperclip-issue-id", default=None, metavar="ISSUE_ID",
        help=(
            "the Paperclip issue every decision this run opens is posted to and polled from. "
            "Required with, and only valid with, --adapter paperclip."
        ),
    )
    p_run.set_defaults(func=cmd_run)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
