"""The delivery CLI composition root.

Reusable configuration/lifecycle commands, an explicitly sample-driven `run`
demonstration, and real `work` coordination. Concrete runtime construction belongs
here; reusable coordinator and stage logic depend only on their ports.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

CORE_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CORE_ROOT / "tools"))
from validate import validate_target  # noqa: E402

from adapters.fake.adapter import FakeAdapter  # noqa: E402
from adapters.fake.forge import FakeForge  # noqa: E402

from delivery import apply as apply_mod
from delivery import init as init_mod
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


def cmd_init(args: argparse.Namespace) -> int:
    return init_mod.run_init(Path(args.target).resolve(), force=args.force)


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


def _project_key(target: Path) -> str:
    """This target's `project.key` from `.delivery/config.yaml`, or `FakeAdapter`'s own
    `"fake-project"` default when no config exists yet (`delivery run` works against plain
    core defaults with no `apply` or `init` run first, same as `delivery.run._resolved_stages`)
    or the config does not declare one (PRO-59, G3) — a malformed or unreadable config is
    treated the same as a missing one rather than crashing a run over a cosmetic ledger
    header."""
    config_path = target / ".delivery" / "config.yaml"
    if not config_path.is_file():
        return "fake-project"
    try:
        doc = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except yaml.YAMLError:
        return "fake-project"
    key = ((doc or {}).get("project") or {}).get("key") if isinstance(doc, dict) else None
    return key if isinstance(key, str) and key else "fake-project"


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


def _make_port_factory(
    trail_path: Path, work_item: str, answers: dict[str, str], resolved_commit: str, project: str,
):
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

    `project` (PRO-59, G3) is this target's real `project.key` from `.delivery/config.yaml`
    when one exists, resolved once by `cmd_run` and threaded through here rather than left at
    `FakeAdapter`'s own `"fake-project"` default — every event this run's `FakeAdapter`
    instances write is stamped with it, which is what makes the ledger's "Project key(s)"
    header show this project's own key instead of looking like fixture output.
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

        port = FakeAdapter(trail_path=trail_path, decide=decide, project=project)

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


def cmd_run(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    try:
        answers = _parse_answers(args.answer)
        _validate_answers(answers, _stage_decision_options())
        resolved_commit = run_mod.resolve_commit(args.work_item, args.commit)
    except ValueError as exc:
        print(f"run: {exc}")
        return 1

    trail_path = target / run_mod.TRAIL_REL
    project = _project_key(target)
    gen_at = args.generated_at or datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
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

    try:
        report = run_mod.run_lifecycle(
            target=target,
            work_item=args.work_item,
            port_factory=_make_port_factory(trail_path, args.work_item, answers, resolved_commit, project),
            forge=forge,
            commit=resolved_commit,
            pr_number=args.pr_number,
            short_name=args.short_name,
            generated_at=gen_at,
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
        exit_code = 0
    elif report.stop_reason == "paused":
        paused = report.stages[-1]
        print(
            f"run: paused at {paused.stage!r} awaiting a human decision — re-run this same "
            f"command with --work-item {report.work_item} --commit {report.commit} and "
            f"--answer {paused.stage}=<option> to continue"
        )
        exit_code = 2
    else:
        stopped = report.stages[-1]
        print(f"run: stopped — {stopped.stage!r} did not pass its gate (outcome={stopped.outcome})")
        exit_code = 1

    if not args.no_ledger:
        # G4 (PRO-59): render the ledger at the end of the same command, so a run is
        # self-explaining without a second `delivery ledger` invocation. Every exit reached
        # here came from a `RunReport` `run_lifecycle` actually returned (complete, a gate
        # stop, or a pause) — never from the early `ValueError` return above (nothing ran) or
        # the `except Exception` return below it (the trail may not even parse), so the trail
        # this reads is always one `build_report` can meaningfully render.
        print()
        ledger_report = ledger_mod.build_report(trail_path, generated_at=gen_at)
        print(ledger_mod.render_markdown(ledger_report), end="")

    return exit_code


def make_executor(settings, *, explicit_route=False):
    """The composition root alone selects the model and protected check harness."""
    if getattr(settings, 'harness', 'codex') == 'claude-code':
        from adapters.claude.executor import ClaudeExecutor
        executor = ClaudeExecutor(settings=settings)
    else:
        from adapters.codex.executor import CodexExecutor
        executor = CodexExecutor(settings=settings)
    executor.execution_explicit = bool(explicit_route)
    return executor


def cmd_work(args: argparse.Namespace) -> int:
    from adapters.codex.executor import CodexExecutor
    from delivery.execution.settings import load_settings
    from delivery.work_cli import handle_work
    from delivery.work import WorkError
    if args.work_action in {'handoff-status', 'review-commit', 'create-commit', 'github-status', 'review-github', 'publish-github', 'reconcile-github', 'github-sync-status', 'github-sync-check', 'github-sync-review', 'github-sync-update', 'github-sync-reconcile', 'close-unaccepted', 'retire', 'create-follow-up', 'record-verification'} or args.work_action.startswith('dependencies-'):
        return handle_work(args, None)
    try:
        settings = load_settings(getattr(args, 'execution_config', None))
    except (WorkError, OSError, ValueError):
        print('work: execution settings are invalid or unavailable. Check the operator-selected file.', file=sys.stderr)
        return 3
    return handle_work(args, make_executor(settings, explicit_route=getattr(args, 'execution_config', None) is not None))


def cmd_doctor(args: argparse.Namespace) -> int:
    import json
    from adapters.codex.executor import CodexExecutor
    from delivery.execution.settings import load_settings
    from delivery.onboarding import doctor
    from adapters.claude.executor import runtime_status
    from delivery.work import WorkError
    try:
        settings = load_settings(args.execution_config)
        report = doctor(settings, args.workspace, args.check_sandbox, port=args.port,
                        check_executor=CodexExecutor() if args.check_sandbox else None, check_browser=args.check_browser, runtime_preflight=runtime_status, execution_preflight=lambda: make_executor(settings, explicit_route=True).preflight(checks_only=True))
    except (WorkError, OSError, ValueError):
        print('doctor: execution settings or workspace are invalid or unavailable.', file=sys.stderr)
        return 3
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print('Delivery readiness: ' + report['status'])
        for check in report['checks']:
            print(f"  {check['status']}: {check['label']} — {check['message']}")
            if check.get('remediation'):
                print('    ' + check['remediation'])
        print('No model was called. Provider/model compatibility requires a separate explicit trial.')
    return 0 if report['ready'] else 2


def cmd_dashboard(args: argparse.Namespace) -> int:
    from adapters.codex.executor import CodexExecutor
    from adapters.web.recipe import recipe as browser_recipe
    from delivery.project_preview import PreviewManager
    from delivery.execution.settings import load_settings
    from delivery.dashboard import DashboardServer, parse_projects
    from delivery.project_setup import FactoryStore
    from delivery.work import WorkError, git
    try:
        settings = load_settings(getattr(args, 'execution_config', None))
        state_dir = args.state_dir or Path(git(CORE_ROOT, "rev-parse", "--path-format=absolute", "--git-dir")) / "control-room"
        factory_store = FactoryStore(state_dir, workspace=args.workspace)
        execution_info = settings.public_view()
        if settings.harness == 'claude-code':
            import shutil
            from adapters.claude.executor import runtime_status
            from delivery.execution.readiness import runtime_diagnostic
            execution_info['runtime'] = runtime_diagnostic(shutil.which(settings.model_binary), settings, runtime_status)
        server = DashboardServer(parse_projects(args.project), port=args.port,
                                 executor_factory=lambda target: make_executor(settings, explicit_route=True), factory_store=factory_store,
                                 execution_info=execution_info, browser_recipe_factory=lambda record: browser_recipe(record, python=sys.executable),
                                 preview_manager_factory=lambda authorize: PreviewManager(state_dir / 'previews', authorize))
    except (WorkError, OSError, ValueError) as exc:
        print(f"dashboard: refused — {exc}", file=sys.stderr)
        return 3
    print("Local delivery dashboard. Open this per-launch link in your browser:", flush=True)
    print(server.launch_url, flush=True)
    print("Keep the launch link private. Ctrl-C closes the server; running coordinator work finishes first.", flush=True)
    if getattr(args, 'open_browser', False):
        import webbrowser
        try:
            if not webbrowser.open(server.launch_url):
                print('The browser did not open automatically. Open the launch link above.', flush=True)
        except Exception:
            print('The browser did not open automatically. Open the launch link above.', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="delivery", description="The core/config install seam (ADR-0001).")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser(
        "init", help="scaffold a default .delivery/config.yaml in a target repository"
    )
    p_init.add_argument("--target", default=".", help="path to the target repository (default: .)")
    p_init.add_argument(
        "--force", action="store_true",
        help="overwrite an existing .delivery/config.yaml (refused by default)",
    )
    p_init.set_defaults(func=cmd_init)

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
        help="run all seven lifecycle stages end to end against the fake orchestration adapter",
        description=(
            "Drives discovery -> requirements -> architecture -> implementation -> verification "
            "-> release -> outcomes, in that order, against the existing stage runners "
            "(delivery/stage_runner.py). A stage already closed in the trail for --work-item is "
            "never redone, PROVIDED --commit (or its --work-item-derived default) names the same "
            "commit it was closed for; a --work-item re-run at a different commit refuses outright "
            "(exit 3) rather than reporting someone else's evidence as this commit's own "
            "(PRO-49) — use a new --work-item to run a different candidate. A stage with a "
            "required human decision pauses the run (exit 2) unless --answer supplies this call's "
            "decision for it; re-running the same command with that decision now answered, at the "
            "SAME commit, resumes from where it paused, rather than starting over. A gate that "
            "does not pass (fail or blocked) stops the run (exit 1). Runs against the fake "
            "orchestration adapter and a fake forge — no network, no real PR or CI. "
            "Exit codes: 0 complete, 1 a gate did not pass or bad command-line input (--answer, "
            "--commit), 2 paused awaiting a human decision, 3 an unexpected error — a corrupt "
            "evidence trail, or a --commit that disagrees with this work item's trail — distinct "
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
            "release=approve (repeatable; see --help output above for when this is needed)"
        ),
    )
    p_run.add_argument(
        "--generated-at", default=None,
        help="RFC 3339 timestamp stamped on the outcomes stage's embedded ledger (default: now)",
    )
    p_run.add_argument(
        "--no-ledger", action="store_true",
        help="skip rendering the process ledger at the end of this command (default: render it)",
    )
    p_run.set_defaults(func=cmd_run)

    p_dashboard = sub.add_parser("dashboard", help="local browser control room for explicitly registered projects")
    p_dashboard.add_argument("--project", action="append", default=[], metavar="LABEL=/ABSOLUTE/ROOT",
                             help="register an existing project Git root (repeatable); no automatic discovery")
    p_dashboard.add_argument("--port", type=int, default=8765, help="127.0.0.1 listener port (default: 8765; 0 selects a free port)")
    p_dashboard.add_argument("--workspace", type=Path, help="existing operator-approved root for new project folders")
    p_dashboard.add_argument("--state-dir", type=Path, help="protected durable registry/intake state (default: core Git metadata)")
    p_dashboard.add_argument('--execution-config', type=Path, help='operator-selected AI settings JSON; default: existing Codex login')
    p_dashboard.add_argument('--open', dest='open_browser', action='store_true', help='open this launch session in the browser')
    p_dashboard.set_defaults(func=cmd_dashboard)

    p_doctor = sub.add_parser('doctor', help='check local alpha prerequisites without a model call')
    p_doctor.add_argument('--workspace', type=Path, help='existing directory for new projects')
    p_doctor.add_argument('--execution-config', type=Path, help='operator-selected AI settings JSON')
    p_doctor.add_argument('--port', type=int, default=8765, help='check dashboard port; 0 selects a free port')
    p_doctor.add_argument('--check-sandbox', action='store_true', help='run an owned local, model-free sandbox probe')
    p_doctor.add_argument('--check-browser', action='store_true', help='launch and close the managed Chromium browser; no model call')
    p_doctor.add_argument('--json', action='store_true', help='print a machine-readable readiness report')
    p_doctor.set_defaults(func=cmd_doctor)

    from delivery.work_cli import register_work_parser
    register_work_parser(sub, cmd_work)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
