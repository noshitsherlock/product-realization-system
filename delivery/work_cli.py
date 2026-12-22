"""CLI presentation for real work; provider construction stays in cli.py."""
from __future__ import annotations

import json
from pathlib import Path
import sys

from delivery.execution.port import ExecutionPort
from delivery.work import Coordinator, WorkError


def register_work_parser(subparsers, handler):
    parser = subparsers.add_parser("work", help="real local lead/engineer/QA coordination with saved human gates")
    actions = parser.add_subparsers(dest="work_action", required=True)
    for action in ("start", "status", "resume", "qa-recovery-status", "prepare-qa-capacity", "review-selected-low-repair", "prepare-selected-low-capacity", "request-selected-low-repair", "review-qa-findings", "defer-qa-findings", "request-qa-corrections", "approve", "revise-scope", "accept", "recover", "extend", "approve-extension",
                   "verify-register", "verify", "verification-status", "verification-step", "verification-recover", "continue-verified", "record-verification", "handoff-status", "review-commit", "create-commit", "github-status", "review-github", "publish-github", "reconcile-github", "github-sync-status", "github-sync-check", "github-sync-review", "github-sync-update", "github-sync-reconcile", "dependencies-status", "dependencies-prepare", "dependencies-install", "dependencies-record", "dependencies-recover", "close-unaccepted", "retire", "create-follow-up"):
        help_text = {"extend": "prepare a limit-only continuation review; executes nothing",
                     "retire": "close a stopped run that still has capacity, without acceptance; history is kept",
                     "approve-extension": "approve an exact extension; use resume to execute"}.get(action)
        command = actions.add_parser(action, help=help_text)
        command.add_argument("--target", required=True, help="separate product Git repository root")
        command.add_argument("--id", required=True, help="stable work ID")
        command.add_argument('--execution-config', type=Path, help='operator-selected AI settings JSON; default: existing Codex login')
        command.set_defaults(func=handler)
        if action == 'prepare-qa-capacity':
            command.add_argument('--qa-hash', required=True)
            command.add_argument('--candidate', required=True)
        if action == 'review-qa-findings':
            command.add_argument('--reasons-file', type=Path, required=True)
        elif action == 'defer-qa-findings':
            command.add_argument('--review-hash', required=True)
            command.add_argument('--candidate', required=True)
            command.add_argument('--actor', required=True)
        if action == 'review-selected-low-repair':
            command.add_argument('--candidate', required=True)
            command.add_argument('--finding-index', type=int, action='append', required=True)
            command.add_argument('--constraints-file', type=Path)
        if action in {'prepare-selected-low-capacity', 'request-selected-low-repair'}:
            command.add_argument('--repair-hash', required=True)
            command.add_argument('--candidate', required=True)
            if action == 'request-selected-low-repair':
                command.add_argument('--actor', required=True)
        if action == "request-qa-corrections":
            command.add_argument("--qa-hash", required=True)
            command.add_argument("--candidate", required=True)
            command.add_argument("--actor", required=True)
        if action in {'close-unaccepted', 'retire'}:
            command.add_argument('--candidate', required=True)
            command.add_argument('--actor', required=True)
            command.add_argument('--reason', required=True)
        elif action == 'create-follow-up':
            command.add_argument('--closure-hash', required=True)
            command.add_argument('--actor', required=True)
            command.add_argument('--fields-file', type=Path, required=True)
        if action == 'dependencies-prepare':
            command.add_argument('--requests-file', type=Path, required=True)
        elif action in {'dependencies-install', 'dependencies-recover'}:
            command.add_argument('--review-hash', required=True)
            command.add_argument('--actor', required=True)
        elif action == 'dependencies-record':
            command.add_argument('--review-hash', required=True)
        if action == 'review-commit':
            command.add_argument('--message-file', type=Path, required=True)
            command.add_argument('--author-name', required=True)
            command.add_argument('--author-email', required=True)
        elif action == 'review-github':
            command.add_argument('--upstream', required=True, help='existing configured GitHub owner/repository receiving the PR')
            command.add_argument('--push-repository', required=True, help='existing configured writable repository or fork')
            command.add_argument('--base', default='', help='target branch; default: GitHub repository default')
            command.add_argument('--branch', required=True, help='new feature branch only')
            command.add_argument('--title', required=True)
            command.add_argument('--body-file', type=Path, required=True)
        elif action in {'publish-github', 'reconcile-github'}:
            command.add_argument('--review-hash', required=True)
            command.add_argument('--actor', required=True)
            if action == 'publish-github':
                command.add_argument('--candidate', required=True)
        elif action in {'github-sync-update', 'github-sync-reconcile'}:
            command.add_argument('--actor', required=True)
            if action == 'github-sync-update':
                command.add_argument('--review-hash', required=True)
        elif action == 'create-commit':
            command.add_argument('--review-hash', required=True)
            command.add_argument('--candidate', required=True)
            command.add_argument('--actor', required=True)
        if action == "verify-register":
            command.add_argument("--recipe-file", type=Path, required=True)
            command.add_argument("--actor", required=True)
        elif action == "verify":
            command.add_argument("--recipe-hash", required=True)
            command.add_argument("--candidate", required=True)
            command.add_argument("--actor", required=True)
        elif action == "verification-step":
            command.add_argument("--attempt-id", required=True)
            command.add_argument("--step", required=True)
            command.add_argument("--operation", choices=("capture", "next", "cancel"), required=True)
        elif action == "verification-recover":
            command.add_argument("--reason", required=True)
            command.add_argument("--confirm-stopped", action="store_true")
        elif action == "record-verification":
            command.add_argument("--receipt-hash", required=True)
            command.add_argument("--candidate", required=True)
            command.add_argument("--actor", required=True)
        elif action == "continue-verified":
            command.add_argument("--receipt-hash", required=True)
        if action == "start":
            command.add_argument("--request-file", type=Path, required=True)
            command.add_argument("--verification-planning", action="store_true", help="request an exact per-criterion verification plan before scope approval; existing scripts stay legacy unless selected")
            command.add_argument("--check", action="append", required=True, metavar='JSON_ARGV',
                                 help='operator-approved argv, e.g. ["python3", "-m", "unittest"] (repeatable)')
            command.add_argument("--check-network", choices=("none", "loopback"), default="none",
                                 help="frozen check policy: no network (default) or local loopback only")
            command.add_argument("--fix-limit", type=int, default=2)
            command.add_argument("--max-invocations", type=int, default=7)
            command.add_argument("--timeout-seconds", type=int, default=900)
        elif action == "approve":
            command.add_argument("--scope-hash", required=True)
            command.add_argument("--actor", required=True, help="human operator attribution; not authenticated identity")
        elif action == 'revise-scope':
            command.add_argument('--scope-hash', required=True)
            command.add_argument('--actor', required=True, help='human reviewer attribution; not authenticated identity')
            command.add_argument('--feedback-file', type=Path, required=True,
                help='UTF-8 feedback file outside product source; at most 4000 bytes; one planning call within remaining budget')
        elif action == "accept":
            command.add_argument("--candidate", required=True)
            command.add_argument("--actor", required=True)
        elif action == "resume":
            command.add_argument("--unblock-reason", default=None,
                                 help="explicitly retry a prerequisite-blocked role; limits are preserved")
        elif action == "recover":
            command.add_argument("--reason", required=True)
            command.add_argument("--confirm-stopped", action="store_true",
                                 help="operator has inspected/terminated previous execution and reviewed partial source changes")
        elif action == "extend":
            command.add_argument("--max-invocations", type=int, required=True, help="absolute cumulative role-call limit, at most 20")
            command.add_argument("--fix-limit", type=int, required=True, help="absolute cumulative fix limit, at most 5")
            command.add_argument("--reason", required=True)
        elif action == "approve-extension":
            command.add_argument("--extension-hash", required=True)
            command.add_argument("--actor", required=True, help="human operator attribution; not authenticated identity")


def handle_work(args, executor: ExecutionPort | None) -> int:
    try:
        coordinator = Coordinator(Path(args.target), args.id, executor)
        action = args.work_action
        if action in {'review-selected-low-repair', 'prepare-selected-low-capacity', 'request-selected-low-repair'}:
            from delivery.selected_low_repairs import SelectedLowRepairs
            selected = SelectedLowRepairs(coordinator)
            if action == 'review-selected-low-repair':
                from delivery.project_setup import _read
                constraints = json.loads(_read(args.constraints_file, 65536)) if args.constraints_file else None
                result = selected.prepare(args.candidate, args.finding_index, constraints)
            elif action == 'prepare-selected-low-capacity':
                result = selected.prepare_capacity(args.repair_hash, args.candidate)
            else:
                result = selected.request(args.repair_hash, args.candidate, args.actor)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        if action in {'qa-recovery-status', 'prepare-qa-capacity'}:
            from delivery.qa_recovery import QARecovery
            recovery = QARecovery(coordinator)
            result = recovery.prepare_capacity(args.qa_hash, args.candidate) if action == 'prepare-qa-capacity' else recovery.view()
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        if action in {'review-qa-findings', 'defer-qa-findings'}:
            from delivery.qa_dispositions import QADispositions
            from delivery.project_setup import _read
            disposition = QADispositions(coordinator)
            if action == 'review-qa-findings':
                result = disposition.review(json.loads(_read(args.reasons_file, 24000).decode('utf-8')))
            else:
                result = disposition.approve(args.review_hash, args.candidate, args.actor)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        if action in {'close-unaccepted', 'retire'}:
            close = coordinator.retire if action == 'retire' else coordinator.close_not_accepted
            state = close(args.candidate, args.actor, args.reason)
            print(json.dumps({'status': state['status'], 'closure': state['closure']}, indent=2, ensure_ascii=False))
            return 0
        if action == 'create-follow-up':
            from delivery.project_tasks import TaskStore
            from delivery.project_setup import _read
            fields = json.loads(_read(args.fields_file, 16000).decode('utf-8'))
            task = TaskStore(coordinator.target).create_followup(args.id, args.closure_hash, args.actor, fields)
            print(json.dumps({'task': task, 'note': 'Draft saved only. Check-profile adoption, planning and scope approval remain separate.'}, indent=2, ensure_ascii=False))
            return 0
        if action.startswith('dependencies-'):
            from delivery.dependency_updates import DependencyUpdates
            from delivery.project_setup import _read
            if action == 'dependencies-prepare':
                coordinator.prepare_dependencies(json.loads(_read(args.requests_file, 16000).decode('utf-8')))
            elif action == 'dependencies-install': coordinator.install_dependencies(args.review_hash, args.actor)
            elif action == 'dependencies-record': coordinator.record_dependencies(args.review_hash)
            elif action == 'dependencies-recover': coordinator.recover_dependencies(args.review_hash, args.actor)
            state = coordinator.load()
            result = {'status': state['status'], 'declared': coordinator.dependency_declarations(state),
                      'recorded': bool(state.get('dependency_updates')), 'update': DependencyUpdates(coordinator).status()}
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        if action in {'github-sync-status', 'github-sync-check', 'github-sync-review', 'github-sync-update', 'github-sync-reconcile'}:
            from delivery.github_sync import GitHubSync
            sync = GitHubSync(coordinator)
            if action == 'github-sync-check': result = sync.check()
            elif action == 'github-sync-review': result = sync.review()
            elif action == 'github-sync-update': result = sync.update(args.review_hash, args.actor)
            elif action == 'github-sync-reconcile': result = sync.reconcile(args.actor)
            else: result = sync.view()
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        if action in {'github-status', 'review-github', 'publish-github', 'reconcile-github'}:
            from delivery.github_handoff import GitHubHandoff
            from delivery.project_setup import _read
            handoff = GitHubHandoff(coordinator)
            if action == 'review-github':
                result = handoff.review(args.upstream, args.push_repository, args.base, args.branch, args.title,
                    _read(args.body_file, 10000).decode('utf-8'))
            elif action == 'publish-github':
                result = handoff.publish(args.review_hash, args.candidate, args.actor)
            elif action == 'reconcile-github':
                result = handoff.reconcile(args.review_hash, args.actor)
            else:
                result = handoff.view()
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        if action in {'handoff-status', 'review-commit', 'create-commit'}:
            from delivery.accepted_handoff import AcceptedHandoff
            from delivery.project_setup import _read
            handoff = AcceptedHandoff(coordinator)
            if action == 'review-commit':
                result = handoff.review(_read(args.message_file, 4000).decode('utf-8'), args.author_name, args.author_email)
            elif action == 'create-commit':
                result = handoff.commit(args.review_hash, args.candidate, args.actor)
            else:
                result = handoff.view()
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        if action in {"verify-register", "verify", "verification-status", "verification-step", "verification-recover", "continue-verified", "record-verification"}:
            from delivery.host_verification import HostVerification
            host = HostVerification(coordinator)
            if action == "verify-register":
                result = host.register(json.loads(args.recipe_file.read_text()), args.actor)
            elif action == "verify":
                host.reserve(args.recipe_hash, args.candidate, args.actor)
                result = host.perform()
            elif action == "verification-step":
                result = host.step(args.attempt_id, args.step, args.operation)
            elif action == "verification-recover":
                result = host.recover(args.reason, args.confirm_stopped)
            elif action == "record-verification":
                result = host.record(args.receipt_hash, args.candidate, args.actor)
            elif action == "continue-verified":
                state = coordinator.resume(verification_receipt=args.receipt_hash)
                print(f"work {coordinator.run_id}: {state['status']} ({state['phase']})")
                return 2 if state["status"] == "awaiting_acceptance" else 1
            else:
                result = host.view()
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0 if result.get("status") in {"passed", "continued", "recorded"} else 2 if result.get("status") in {"review", "reserved", "running"} else 1
        if action == "start":
            checks = [json.loads(value) for value in args.check]
            state = coordinator.create(args.request_file.read_text(), checks, fix_limit=args.fix_limit,
                                       max_invocations=args.max_invocations, timeout_seconds=args.timeout_seconds,
                                       check_network=getattr(args, "check_network", "none"),
                                       verification_planning=getattr(args, "verification_planning", False))
        elif action == "status":
            state = coordinator.load()
        elif action == 'revise-scope':
            from delivery.project_setup import _read
            state = coordinator.revise_scope(args.scope_hash, args.actor, _read(args.feedback_file, 4000).decode('utf-8'))
        elif action == "approve":
            state = coordinator.approve(args.scope_hash, args.actor)
        elif action == "request-qa-corrections":
            from delivery.qa_corrections import QACorrections
            state = QACorrections(coordinator).request(args.qa_hash, args.candidate, args.actor)
        elif action == "accept":
            state = coordinator.accept(args.candidate, args.actor)
        elif action == "recover":
            state = coordinator.recover(args.reason, args.confirm_stopped)
        elif action == "extend":
            state = coordinator.extend(max_invocations=args.max_invocations, fix_limit=args.fix_limit, reason=args.reason)
        elif action == "approve-extension":
            state = coordinator.approve_extension(args.extension_hash, args.actor)
        else:
            state = coordinator.resume(args.unblock_reason)
        print(f"work: {state['run_id']} — {state['status']} (phase: {state['phase']})")
        print(f"target: {state['target']}")
        print(f"saved records: {coordinator.directory}")
        print(f"project check network: {state['definition'].get('check_network', 'none')}")
        profile = state['definition'].get('execution_profile')
        if profile:
            print(f"execution profile: {profile['harness']} / {profile['provider']} / {profile.get('model') or 'CLI default model'}; check runner: {profile['check_runner']}")
        else:
            print('execution profile: legacy/unbound. Continue with the intended --execution-config explicitly; historical run metadata is unchanged.')

        limits = coordinator.effective_limits(state)
        print(f"original limits: {state['definition']['max_invocations']} role calls; {state['definition']['fix_limit']} fix rounds")
        print(f"role calls: {len(state['attempts'])}/{limits['max_invocations']}; "
              f"fix rounds: {state['fix_rounds']}/{limits['fix_limit']} (consumed/approved effective limit)")
        print(f"approved extensions: {sum(record['approval'] is not None for record in state.get('extensions', []))}")
        pending_extension = state.get("extensions") and state["extensions"][-1]["approval"] is None
        if pending_extension:
            number = state["extensions"][-1]["proposal"]["number"]
            print(f"extension hash: {coordinator.extension_digest(state)}")
            print(f"Read {coordinator.directory / 'extensions' / f'{number:02d}.md'} before approving.")
            print("Next: delivery work approve-extension --target <same target> --id <same id> --extension-hash <hash above> --actor <human>")
        elif action == "approve-extension":
            print("Extension approval recorded; no role or check executed. Next: delivery work resume --target <same target> --id <same id>")
        if state.get("reason"):
            print(f"reason: {state['reason']}")
        revision = coordinator.scope_revision_view(state)
        if revision['history']:
            print(f"scope revision: {revision['current_revision']} (previous proposals and attributed feedback are preserved)")
            for item in revision['history']:
                print(f"revision {item['number']}: {item['status']} — requested by {item['actor']}")
                print(f"feedback: {item['feedback']}")
                print(f"previous scope: {item['parent_scope_hash']}")
                archive = coordinator.directory / 'scope-revisions' / format(item['number'], '02d')
                print(f"archive: {archive}")
        if state["status"] == "awaiting_scope":
            print(f"scope hash: {coordinator.scope_digest(state)}")
            print(f"Request changes uses {revision['cost']} planning call; {revision['remaining_calls']} calls remain in the existing budget.")
            if revision['can_revise']:
                print('Or: delivery work revise-scope --target <same target> --id <same id> --scope-hash <hash above> --actor <human> --feedback-file /outside/project/feedback.txt')
            elif revision['reason']:
                print('Scope changes unavailable: ' + revision['reason'])
            print(f"Read brief.md, scope.md and plan.md in the saved-records directory before approving.")
            print("Next: delivery work approve --target <same target> --id <same id> --scope-hash <hash above> --actor <human>")
        elif state['status'] == 'awaiting_dependencies':
            print('Scope approved; package installation needs a separate exact review.')
            print('Next: delivery work dependencies-status --target <same target> --id <same id>')
            print('Prepare an exact dependency review, explicitly approve installation, then resume engineering.')
        elif state["status"] == "awaiting_acceptance":
            print(f"candidate: {state['expected_fingerprint']}")
            print(f"Read {coordinator.directory / 'handoff.md'}; no merge or deployment performed.")
        elif state['status'] == 'closed_not_accepted':
            print('Closed without acceptance. Original candidate, evidence and spent capacity are preserved.')
            print('closure hash: ' + state['closure']['closure_hash'])
            print('Next: delivery work create-follow-up --target <same target> --id <same id> --closure-hash <hash above> --actor <human> --fields-file <JSON task fields>')
        elif state["status"] == "accepted":
            print("Human handoff acceptance recorded. No merge, deployment or source-service change performed.")
        if state["status"] == "accepted":
            return 0
        if state["status"] in {"awaiting_scope", "awaiting_acceptance", "awaiting_dependencies"} or pending_extension or action == "approve-extension":
            return 2
        return 1
    except (WorkError, OSError, ValueError, TypeError) as exc:
        print(f"work: refused — {exc}", file=sys.stderr)
        return 3
