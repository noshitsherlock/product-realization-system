"""Loopback control room over the existing coordinator; no new workflow authority."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import stat
import threading
from typing import Callable
from urllib.parse import urlsplit

from delivery.execution.port import ExecutionPort
from delivery.work import Coordinator, RUN_ID, WorkError, git, now, target_root
from delivery.project_setup import FactoryStore, LIMITS
from delivery.project_tasks import TaskStore
from delivery.accepted_handoff import AcceptedHandoff
from delivery.github_handoff import GitHubHandoff
from delivery.github_sync import GitHubSync
from delivery.project_delivery import ProjectDelivery
from delivery.pr_readiness import PRReadiness
from delivery.github_setup import GitHubSetup
from delivery.pr_merge import PRMerge
from delivery.verification_planning import VerificationPlanning
from delivery.qa_corrections import QACorrections
from delivery.qa_recovery import QARecovery
from delivery.qa_dispositions import QADispositions
from delivery.planning_retry import PlanningRetry
from delivery.interruption_recovery import InterruptionRecovery
from delivery.pr_feedback import PRFeedback
from delivery.pr_fix_handoff import PRFixHandoff
from delivery.dependency_updates import DependencyUpdates
from delivery.task_discussions import DiscussionStore
from delivery.host_verification import HostVerification
from delivery.automatic_continuation import AutomaticContinuation
from delivery.browser_verification import BrowserVerification
from delivery.browser_toolkit import toolkit_status
from delivery.run_activity import project_activity
from delivery.project_overview import present_run, present_task, project_groups, run_title, verification, run_guidance

ASSETS = Path(__file__).with_name("dashboard_assets")
MAX_BODY = 16_384
MAX_STATE = 8 * 1024 * 1024


@dataclass(frozen=True)
class Project:
    id: str
    label: str
    target: Path


def parse_projects(values: list[str]) -> dict[str, Path]:
    projects = {}
    for value in values:
        label, separator, location = value.partition("=")
        if not separator or not label.strip() or len(label) > 80 or label in projects:
            raise WorkError("Each --project must be a unique label=/absolute/repository/root.")
        path = Path(location).expanduser()
        if not path.is_absolute():
            raise WorkError("Registered project paths must be absolute repository roots.")
        projects[label] = target_root(path)
    return projects


class Dashboard:
    def __init__(self, projects: dict[str, Path], executor_factory: Callable[[Path], ExecutionPort] | None = None,
                 factory_store: FactoryStore | None = None, execution_info: dict | None = None, browser_recipe_factory=None, preview_manager_factory=None):
        if len(projects) > 32:
            raise WorkError("Register at most 32 projects in one local dashboard.")
        self.projects = {}
        roots = set()
        for index, (label, path) in enumerate(projects.items(), 1):
            if not isinstance(label, str) or not label.strip() or len(label) > 80:
                raise WorkError("Project labels must contain 1–80 characters.")
            target = target_root(Path(path))
            if target in roots:
                raise WorkError("Register each repository once.")
            roots.add(target)
            project = Project(f"project-{index}", label, target)
            self.projects[project.id] = project
        self.execution_info = dict(execution_info) if execution_info else None
        def checked_executor(target):
            # Startup diagnostics are informative snapshots; dispatch performs a
            # fresh model-free probe so a repaired runtime can resume safely.
            executor = executor_factory(target)
            if self.execution_info is not None and hasattr(executor, 'execution_binding'):
                executor.execution_explicit = True
            return executor
        self.executor_factory = checked_executor if executor_factory else None
        self.browser_recipe_factory = browser_recipe_factory
        self.factory_store = factory_store
        if factory_store is not None:
            factory_store.register_projects(projects)
            self._reload_projects()
        # Conversation context includes run views, which read owned job progress
        # under this same mutex. Keep cross-thread exclusion and allow those
        # nested reads while reserving one explicit conversation turn.
        self._lock = threading.RLock()
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="delivery-dashboard")
        self._future = None
        self._job = None
        self.automation_session = secrets.token_hex(16)
        self.previews = preview_manager_factory(self._authorize_preview) if preview_manager_factory else None
        if self.previews is not None:
            self.previews.authorize_review = self._authorize_review_preview

    def close(self):
        # Running work is not replayed or killed by the web layer. Normal close
        # waits for it; a forcibly stopped process retains the core's inflight state.
        if self.previews is not None:
            self.previews.close()
        self._pool.shutdown(wait=True, cancel_futures=True)

    def _authorize_preview(self, project_id, run_id, candidate):
        return AcceptedHandoff(self.coordinator(project_id, run_id)).authorize(candidate)

    def _authorize_review_preview(self, project_id, run_id, candidate):
        from delivery.review_preview import ReviewPreview
        return ReviewPreview(self.coordinator(project_id, run_id, execute=False), self.previews, project_id).authorize(candidate)

    def _preview_busy(self, project_id):
        return self.previews is not None and self.previews.active(project_id)

    def _handoff_operation(self, project_id, run_id, actions, owner=None):
        """Only this dashboard's matching live worker can establish progress."""
        with self._lock:
            if (self._future is None or self._future.done() or not self._job
                    or self._job.get('status') != 'running'
                    or self._job.get('project_id') != project_id or self._job.get('run_id') != run_id
                    or self._job.get('action') not in actions):
                return None
            job = self._job.copy()
        labels = {'review-commit': 'Preparing the local change review', 'create-commit': 'Creating the local commit',
                  'review-github': 'Checking the GitHub destination', 'publish-github': 'Preparing publication',
                  'reconcile-github': 'Checking the saved publication outcome',
                  'check-github-sync': 'Checking GitHub for updates', 'review-github-sync': 'Preparing the incoming change review',
                  'update-github-sync': 'Preparing the local update', 'reconcile-github-sync': 'Inspecting the saved local update',
                  'check-pr-readiness': 'Reading PR checks, reviews and merge status',
            'review-github-setup': 'Reviewing repository, visibility and committed history',
            'execute-github-setup': 'Applying reviewed GitHub repository setup',
            'reconcile-github-setup': 'Inspecting repository setup without replay',
            'close-github-setup': 'Closing the interrupted setup locally',
            'review-pr-merge': 'Reviewing the exact PR action and merge identity',
            'execute-pr-merge': 'Applying the reviewed PR action',
            'reconcile-pr-merge': 'Inspecting the PR outcome without replay',
                  'collect-pr-feedback': 'Reading failed checks and requested changes',
                  'seed-pr-feedback': 'Preparing the saved fix conversation',
                  'review-pr-fix': 'Reviewing the exact update to the existing PR',
                  'publish-pr-fix': 'Publishing the reviewed fix to the existing PR',
                  'reconcile-pr-fix': 'Inspecting the saved PR update outcome'}
        phase = 'preparing'
        label = labels[job['action']]
        if owner is not None and job.get('review_hash'):
            try:
                record = owner._record(owner.intent_path)
                fresh = (record and record.get('review_hash') == job['review_hash']
                         and isinstance(record.get('at'), str) and isinstance(job.get('started_at'), str)
                         and datetime.fromisoformat(record['at']) >= datetime.fromisoformat(job['started_at'])
                         and (not job.get('candidate') or record.get('candidate') == job['candidate']))
                if fresh:
                    stages = {'publish-github': {'push_started': 'Uploading the reviewed branch',
                               'branch_published': 'Branch uploaded; checking GitHub', 'pr_started': 'Creating and verifying the draft pull request',
                               'pr_verifying': 'Verifying the created pull request', 'recording_receipt': 'Recording the verified pull request',
                               'verified': 'Recording the verified pull request'},
                              'create-commit': {'prepared': 'Saving the reviewed local commit', 'verified': 'Recording the local commit'},
                              'update-github-sync': {'prepared': 'Preparing the reviewed local files',
                               'writing_files': 'Applying the reviewed files', 'installing_index': 'Saving the reviewed Git index',
                               'updating_ref': 'Moving the local branch forward', 'verified': 'Recording the verified local update'}}
                    if record.get('phase', record.get('status')) in stages.get(job['action'], {}):
                        phase = record.get('phase', record.get('status')); label = stages[job['action']][phase]
            except (WorkError, OSError, ValueError, TypeError, KeyError):
                # Missing/stale/mid-write metadata cannot turn a live request into
                # an interruption, nor does it justify inventing a later stage.
                pass
        return {'active': True, 'action': job['action'], 'phase': phase, 'label': label, 'job_id': job['id']}

    @staticmethod
    def _working_handoff(value, operation):
        if operation is None:
            return value
        value.update(status='working', operation=operation, reason=None)
        for key in ('can_review', 'can_publish', 'can_check', 'can_update', 'can_reconcile', 'can_collect', 'can_seed', 'can_execute', 'can_close'):
            if key in value: value[key] = False
        return value

    def handoff(self, project_id, run_id, coordinator):
        local = AcceptedHandoff(coordinator)
        publication = GitHubHandoff(coordinator)
        sync = GitHubSync(coordinator)
        value = self._working_handoff(local.view(), self._handoff_operation(project_id, run_id,
            {'review-commit', 'create-commit'}, local))
        value['github'] = self._working_handoff(publication.view(), self._handoff_operation(project_id, run_id,
            {'review-github', 'publish-github', 'reconcile-github'}, publication))
        fix = PRFixHandoff(coordinator)
        fix_view = fix.view()
        if fix_view.get('is_fix'):
            value['pr_fix'] = self._working_handoff(fix_view, self._handoff_operation(project_id, run_id,
                {'review-pr-fix', 'publish-pr-fix', 'reconcile-pr-fix'}, fix))
        value['github_sync'] = self._working_handoff(sync.view(), self._handoff_operation(project_id, run_id,
            {'check-github-sync', 'review-github-sync', 'update-github-sync', 'reconcile-github-sync'}, sync))
        active = self._handoff_operation(project_id, run_id,
            {'review-commit', 'create-commit', 'review-github', 'publish-github', 'reconcile-github',
             'check-github-sync', 'review-github-sync', 'update-github-sync', 'reconcile-github-sync',
             'review-pr-fix', 'publish-pr-fix', 'reconcile-pr-fix'})
        if active:
            # Dependent panels can see transient source identities or an intent
            # owned by the other live step. They must wait, not invite recovery.
            for dependent in (value, value['github'], value['github_sync'], *([value['pr_fix']] if 'pr_fix' in value else [])):
                if not dependent.get('operation') and dependent.get('reason'):
                    self._working_handoff(dependent, active)
                    dependent.pop('operation', None)
                    dependent.update(status='waiting', reason=None)

        preview = {'status': 'unsupported', 'supported': False, 'url': None,
                   'reason': 'Managed preview is not configured. Use the project README to run it manually.'}
        if value['accepted'] and self.previews is not None:
            preview = self.previews.availability(project_id, run_id, value['candidate'], coordinator.target)
            observed = self.previews.status(project_id, run_id)
            if observed: preview.update(observed)
        if value.get('reason') and preview.get('status') not in {'preparing', 'starting', 'ready', 'stopping'}:
            preview.update(supported=False, reason=value['reason'], url=None)
        value['preview'] = preview
        if self._preview_busy(project_id):
            value['can_review'] = False
            if not value['reason']: value['reason'] = 'Stop the managed preview before reviewing or creating a local commit.'
        return value

    def dependency_view(self, coordinator, state):
        declared = coordinator.dependency_declarations(state)
        if not declared: return None
        value = {'declared': declared, 'scope_approved': bool(state.get('approval')),
                 'recorded': bool(state.get('dependency_updates')), 'state': None, 'error': None,
                 'can_prepare': False, 'can_install': False, 'can_record': False, 'can_recover': False, 'can_resume': False}
        try:
            saved = DependencyUpdates(coordinator).status()
            value['state'] = saved
            transaction = (saved or {}).get('transaction') or {}
            pending = transaction.get('status') in {'applying', 'uncertain', 'promoting', 'needs_inspection'}
            at_gate = state['status'] == 'awaiting_dependencies' and state['phase'] == 'engineer'
            receipt = (saved or {}).get('receipt')
            value['can_recover'] = bool(at_gate and pending)
            value['can_record'] = bool(at_gate and receipt and not pending and not value['recorded'])
            if state['status'] in {'awaiting_scope', 'awaiting_dependencies'} and not pending and not receipt:
                coordinator._assert_source(state)
                value['can_prepare'] = True
                value['can_install'] = bool(at_gate and saved and saved.get('review_hash'))
            value['can_resume'] = bool(value['recorded'] and state['status'] == 'ready' and state['phase'] == 'engineer' and self.executor_factory is not None)
        except (WorkError, OSError, ValueError, TypeError, KeyError) as error:
            value['error'] = str(error) if isinstance(error, WorkError) else 'Dependency records need inspection before continuing.'
        return value

    def closure_view(self, project_id, work, state):
        from delivery.run_closure import limits_view
        limits = limits_view(work, state)
        record = state.get('closure')
        if not limits['exhausted'] and not record and not limits['can_retire']:
            return None
        binding = (record or {}).get('binding') or {}
        followup = self.task_store(project_id).followup_for(work.run_id, record['closure_hash']) if record else None
        qa = state.get('reports', {}).get('qa') or {}
        outstanding = [item for item in qa.get('acceptance', []) if item.get('verdict') != 'pass']
        busy = self._preview_busy(project_id)
        return {'limits': limits, 'record': record, 'can_close': bool(limits['can_close'] and not busy),
                'can_retire': bool(limits['can_retire'] and not limits['exhausted'] and not busy),
                'followup': {'id': followup['id'], 'fields': followup['fields']} if followup else None,
                'unresolved': outstanding, 'blockers': qa.get('blockers', []),
                'defaults': {'title': ('Follow up: ' + run_title(state))[:120],
                             'problem': 'The original run closed without acceptance. Review its preserved candidate, QA findings and closure reason before choosing follow-up work.',
                             'outcome': 'Resolve the outstanding implementation or verification gaps through a new reviewed scope. This draft does not restore historical source or reuse old approvals.',
                             'priority': 'normal'}}

    def submit_closure(self, project_id, run_id, body):
        fields = {'close-unaccepted': {'action', 'candidate', 'actor', 'reason'}, 'retire': {'action', 'candidate', 'actor', 'reason'},
                  'create-follow-up': {'action', 'closure_hash', 'actor', 'fields'}}
        action = body.get('action')
        if action not in fields or set(body) != fields[action]:
            raise WorkError('Unknown closure action or unsupported fields.')
        if not isinstance(body.get('actor'), str) or not body['actor'].strip() or len(body['actor'].encode()) > 200:
            raise WorkError('Name the operator recording this decision.')
        identity = body.get('candidate') if action in {'close-unaccepted', 'retire'} else body.get('closure_hash')
        if not isinstance(identity, str) or len(identity) != 64 or any(char not in 'abcdef0123456789' for char in identity):
            raise WorkError('Review the exact saved candidate or closure hash.')
        if action in {'close-unaccepted', 'retire'}:
            if not isinstance(body['reason'], str) or not body['reason'].strip() or len(body['reason'].encode()) > 4000:
                raise WorkError('Explain why this run is being closed without acceptance.')
        else:
            TaskStore.fields(body['fields'])
        work = self.coordinator(project_id, run_id)
        if self._preview_busy(project_id):
            raise WorkError('Stop the project preview before closing or saving a follow-up.')
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is still running. Wait for it to finish.')
            self._job = {'id': secrets.token_hex(8), 'project_id': project_id, 'run_id': run_id,
                         'action': action, 'status': 'running', 'started_at': now(), 'error': None}
            job = self._job.copy()
            self._future = self._pool.submit(self._perform_closure, project_id, work, body.copy(), job['id'])
            return job

    def _perform_closure(self, project_id, work, body, job_id):
        error, task_id = None, None
        try:
            if body['action'] == 'close-unaccepted':
                work.close_not_accepted(body['candidate'], body['actor'], body['reason'])
            elif body['action'] == 'retire':
                work.retire(body['candidate'], body['actor'], body['reason'])
            else:
                task = self.task_store(project_id).create_followup(work.run_id, body['closure_hash'], body['actor'], body['fields'])
                task_id = task['id']
        except (WorkError, OSError, ValueError, TypeError, KeyError) as failure:
            error = str(failure) if isinstance(failure, WorkError) else 'The closure action stopped. Inspect its saved decision or task before retrying.'
        except Exception:
            error = 'The closure action stopped unexpectedly. No work is replayed automatically.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now(), followup_task_id=task_id)

    def submit_dependencies(self, project_id, run_id, body):
        fields = {'dependencies-prepare': {'action', 'requests'},
                  'dependencies-install': {'action', 'review_hash', 'actor'},
                  'dependencies-record': {'action', 'review_hash'},
                  'dependencies-recover': {'action', 'review_hash', 'actor'}}
        action = body.get('action')
        if action not in fields or set(body) != fields[action]:
            raise WorkError('Unknown dependency action or unsupported fields.')
        if action == 'dependencies-prepare':
            if not isinstance(body['requests'], list) or not 1 <= len(body['requests']) <= 4:
                raise WorkError('Prepare at most four declared package additions.')
        else:
            Coordinator._dependency_review_hash(body['review_hash'])
            if 'actor' in body: Coordinator._dependency_actor(body['actor'])
        work = self.coordinator(project_id, run_id)
        if self._preview_busy(project_id):
            raise WorkError('Stop the project preview before reviewing or installing dependencies.')
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is still running. Wait for it to finish.')
            self._job = {'id': secrets.token_hex(8), 'project_id': project_id, 'run_id': run_id,
                         'action': action, 'status': 'running', 'started_at': now(), 'error': None}
            job = self._job.copy()
            self._future = self._pool.submit(self._perform_dependencies, work, body.copy(), job['id'])
            return job

    def _perform_dependencies(self, work, body, job_id):
        error = None
        try:
            if body['action'] == 'dependencies-prepare': work.prepare_dependencies(body['requests'])
            elif body['action'] == 'dependencies-install': work.install_dependencies(body['review_hash'], body['actor'])
            elif body['action'] == 'dependencies-record': work.record_dependencies(body['review_hash'])
            else: work.recover_dependencies(body['review_hash'], body['actor'])
        except (WorkError, OSError, ValueError, TypeError, KeyError) as failure:
            error = str(failure) if isinstance(failure, WorkError) else 'Dependency work stopped. Inspect the saved transaction before retrying; no action is replayed automatically.'
        except Exception:
            error = 'Dependency work stopped unexpectedly. Inspect the saved transaction before another action.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now())

    def submit_handoff(self, project_id, run_id, body):
        fields = {'preview-start': {'action', 'candidate'}, 'preview-stop': {'action', 'candidate'},
                  'preview-restart': {'action', 'candidate'},
                  'review-commit': {'action', 'message', 'author_name', 'author_email'},
                  'create-commit': {'action', 'candidate', 'review_hash', 'actor'}}
        action = body.get('action')
        if action not in fields or set(body) != fields[action] or any(not isinstance(value, str) or not value.strip() or len(value.encode()) > 4000 for value in body.values()):
            raise WorkError('Unknown local handoff action or unsupported fields.')
        work = self.coordinator(project_id, run_id)
        if action.startswith('preview-') and self.previews is None:
            raise WorkError('Managed preview is unavailable. Use the project run instructions.')
        if action in {'review-commit', 'create-commit'} and self._preview_busy(project_id):
            raise WorkError('Stop the managed preview before creating a local commit review.')
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is still running. Wait for it to finish.')
            self._job = {'id': secrets.token_hex(8), 'project_id': project_id, 'run_id': run_id,
                         'action': action, 'status': 'running', 'started_at': now(), 'error': None}
            job = self._job.copy()
            self._job.update({key: body[key] for key in ('review_hash', 'candidate') if key in body})
            self._future = self._pool.submit(self._perform_handoff, project_id, work, body.copy(), job['id'])
            return job

    def submit_pr_feedback(self, project_id, run_id, body):
        fields = {'collect-pr-feedback': {'action'},
                  'seed-pr-feedback': {'action', 'feedback_hash', 'actor'},
                  'review-pr-fix': {'action'},
                  'publish-pr-fix': {'action', 'review_hash', 'candidate', 'actor'},
                  'reconcile-pr-fix': {'action', 'review_hash', 'actor'}}
        action = body.get('action')
        if action not in fields or set(body) != fields[action]:
            raise WorkError('Supply only the selected feedback or PR update action and its exact review fields.')
        if any(not isinstance(value, str) or not value.strip() or len(value.encode()) > 4000 for value in body.values()):
            raise WorkError('Feedback actions require bounded nonempty text fields.')
        if action in {'review-pr-fix', 'publish-pr-fix'} and self._preview_busy(project_id):
            raise WorkError('Stop project preview before reviewing or publishing the accepted fix.')
        work = self.coordinator(project_id, run_id)
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is still running. Wait for it to finish.')
            self._job = {'id': secrets.token_hex(8), 'project_id': project_id, 'run_id': run_id,
                         'action': action, 'status': 'running', 'started_at': now(), 'error': None}
            job = self._job.copy()
            self._job.update({key: body[key] for key in ('review_hash', 'candidate') if key in body})
            self._future = self._pool.submit(self._perform_pr_feedback, work, body.copy(), job['id'])
        return job

    def _perform_pr_feedback(self, work, body, job_id):
        error, result = None, {}
        try:
            action = body['action']
            if action == 'collect-pr-feedback':
                PRFeedback(work).collect()
            elif action == 'seed-pr-feedback':
                discussion = PRFeedback(work).seed_discussion(body['feedback_hash'], body['actor'])
                result['discussion_id'] = discussion['id']
            elif action == 'review-pr-fix':
                PRFixHandoff(work).review()
            elif action == 'publish-pr-fix':
                PRFixHandoff(work).publish(body['review_hash'], body['candidate'], body['actor'])
            else:
                PRFixHandoff(work).reconcile(body['review_hash'], body['actor'])
        except (WorkError, OSError, ValueError, TypeError, KeyError) as failure:
            error = str(failure) if isinstance(failure, WorkError) else 'Feedback work stopped. Inspect the saved result before retrying; no action is replayed automatically.'
        except Exception:
            error = 'Feedback work stopped unexpectedly. Inspect the saved result before another action.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now(), **result)

    def submit_github_completion(self, project_id, run_id, body):
        fields = {
            'review-github-setup': {'action', 'mode', 'repository', 'visibility'},
            'execute-github-setup': {'action', 'review_hash', 'actor'},
            'reconcile-github-setup': {'action', 'actor'},
            'close-github-setup': {'action', 'review_hash', 'actor'},
            'review-pr-merge': {'action', 'email', 'operation'},
            'execute-pr-merge': {'action', 'review_hash', 'actor'},
            'reconcile-pr-merge': {'action', 'actor'},
        }
        action = body.get('action')
        if (action not in fields or set(body) != fields[action]
                or any(not isinstance(value, str) or len(value.encode()) > 1000
                    or (not value.strip() and key != 'email') for key, value in body.items())):
            raise WorkError('Unknown GitHub setup or PR action, or unsupported fields.')
        work = self.coordinator(project_id, run_id)
        if self._preview_busy(project_id):
            raise WorkError('Stop the managed preview before reviewing or changing GitHub setup or the PR.')
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is still running. Wait for its result.')
            self._job = dict(id=secrets.token_hex(8), project_id=project_id, run_id=run_id,
                action=action, status='running', started_at=now(), error=None)
            if 'review_hash' in body: self._job['review_hash'] = body['review_hash']
            job = self._job.copy()
            self._future = self._pool.submit(self._perform_github_completion, body.copy(), work, job['id'])
        return job

    def _perform_github_completion(self, body, work, job_id):
        error = None
        try:
            action = body['action']
            owner = GitHubSetup(work) if action.endswith('github-setup') else PRMerge(work)
            if action == 'review-github-setup': owner.review(body['mode'], body['repository'], body['visibility'])
            elif action == 'review-pr-merge': owner.review(body['email'], body['operation'])
            elif action == 'close-github-setup': owner.close_review(body['review_hash'], body['actor'])
            elif action.startswith('execute-'): owner.execute(body['review_hash'], body['actor'])
            else: owner.reconcile(body['actor'])
        except (WorkError, OSError, ValueError, TypeError, KeyError) as failure:
            error = str(failure) if isinstance(failure, WorkError) else 'GitHub action stopped. Inspect the saved outcome before continuing; nothing will replay automatically.'
        except Exception:
            error = 'GitHub action stopped unexpectedly. Inspect its saved outcome before continuing.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now())

    def submit_pr_readiness(self, project_id, run_id, body):
        if body != {'action': 'check-pr-readiness'}:
            raise WorkError('Supply only the selected PR readiness check action.')
        work = self.coordinator(project_id, run_id)
        readiness = PRReadiness(work)
        view = readiness.view()
        if not view['can_check']:
            raise WorkError(view.get('reason') or 'A verified recorded PR is required before checking readiness.')
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is still running. Wait for it to finish.')
            self._job = {'id': secrets.token_hex(8), 'project_id': project_id, 'run_id': run_id,
                         'action': 'check-pr-readiness', 'status': 'running', 'started_at': now(), 'error': None}
            job = self._job.copy()
            self._future = self._pool.submit(self._perform_pr_readiness, readiness, job['id'])
        return job

    def _perform_pr_readiness(self, readiness, job_id):
        error = None
        try:
            readiness.check()
        except (WorkError, OSError, ValueError, TypeError, KeyError) as failure:
            error = str(failure) if isinstance(failure, WorkError) else 'Readiness could not be read. Inspect the saved observation before checking again.'
        except Exception:
            error = 'Readiness check stopped unexpectedly. No GitHub changes were made.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now())

    def submit_github_sync(self, project_id, run_id, body):
        fields = {'check-github-sync': {'action'}, 'review-github-sync': {'action'},
                  'update-github-sync': {'action', 'review_hash', 'actor'},
                  'reconcile-github-sync': {'action', 'actor'}}
        action = body.get('action')
        if (action not in fields or set(body) != fields[action]
                or any(not isinstance(value, str) or not value.strip() or len(value.encode()) > 1000 for value in body.values())):
            raise WorkError('Unknown GitHub sync action or unsupported fields.')
        work = self.coordinator(project_id, run_id)
        if self._preview_busy(project_id):
            raise WorkError('Stop the managed preview before checking or updating the local project.')
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is still running. Wait for it to finish.')
            self._job = {'id': secrets.token_hex(8), 'project_id': project_id, 'run_id': run_id,
                         'action': action, 'status': 'running', 'started_at': now(), 'error': None}
            job = self._job.copy()
            self._job.update({key: body[key] for key in ('review_hash', 'candidate') if key in body})
            self._future = self._pool.submit(self._perform_github_sync, work, body.copy(), job['id'])
        return job

    def _perform_github_sync(self, work, body, job_id):
        error = None
        try:
            sync = GitHubSync(work)
            if body['action'] == 'check-github-sync': sync.check()
            elif body['action'] == 'review-github-sync': sync.review()
            elif body['action'] == 'update-github-sync': sync.update(body['review_hash'], body['actor'])
            else: sync.reconcile(body['actor'])
        except (WorkError, OSError, ValueError, TypeError, KeyError) as failure:
            error = str(failure) if isinstance(failure, WorkError) else 'GitHub sync stopped. Inspect the saved state; no update is replayed automatically.'
        except Exception:
            error = 'GitHub sync stopped unexpectedly. Inspect the saved update before another action.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now())

    def submit_github(self, project_id, run_id, body):
        if self.task_store(project_id).pr_feedback_origin(run_id) is not None:
            raise WorkError('This fix belongs to an existing PR. Use Review PR update and its separate confirmation.')
        fields = {'review-github': {'action', 'upstream', 'push_repository', 'base', 'branch', 'title', 'body'},
                  'publish-github': {'action', 'candidate', 'review_hash', 'actor'},
                  'reconcile-github': {'action', 'review_hash', 'actor'}}
        action = body.get('action')
        if (action not in fields or set(body) != fields[action]
                or any(not isinstance(value, str) or len(value.encode()) > (10000 if key == 'body' else 1000)
                       or (not value.strip() and key not in {'base', 'body'}) for key, value in body.items())):
            raise WorkError('Unknown GitHub handoff action or unsupported fields.')
        work = self.coordinator(project_id, run_id)
        if self._preview_busy(project_id):
            raise WorkError('Stop the managed preview before reviewing or publishing accepted work.')
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is still running. Wait for it to finish.')
            self._job = {'id': secrets.token_hex(8), 'project_id': project_id, 'run_id': run_id,
                         'action': action, 'status': 'running', 'started_at': now(), 'error': None}
            job = self._job.copy()
            self._job.update({key: body[key] for key in ('review_hash', 'candidate') if key in body})
            self._future = self._pool.submit(self._perform_github, work, body.copy(), job['id'])
        return job

    def _perform_github(self, work, body, job_id):
        error = None
        try:
            handoff = GitHubHandoff(work)
            if body['action'] == 'review-github':
                handoff.review(*(body[key] for key in ('upstream', 'push_repository', 'base', 'branch', 'title', 'body')))
            elif body['action'] == 'publish-github':
                handoff.publish(body['review_hash'], body['candidate'], body['actor'])
            else:
                handoff.reconcile(body['review_hash'], body['actor'])
        except (WorkError, OSError, ValueError, TypeError, KeyError) as failure:
            error = str(failure) if isinstance(failure, WorkError) else 'GitHub handoff stopped. Inspect the saved state before another action; nothing is replayed automatically.'
        except Exception:
            error = 'GitHub handoff stopped unexpectedly. Inspect the saved operation before another action.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now())

    def _perform_handoff(self, project_id, work, body, job_id):
        error = None
        try:
            action = body['action']
            if action.startswith('preview-'):
                operation = {'preview-start': self.previews.start, 'preview-stop': self.previews.stop,
                             'preview-restart': self.previews.restart}[action]
                operation(project_id, work.run_id, body['candidate'])
            elif action == 'review-commit':
                AcceptedHandoff(work).review(body['message'], body['author_name'], body['author_email'])
            else:
                AcceptedHandoff(work).commit(body['review_hash'], body['candidate'], body['actor'])
        except (WorkError, OSError, ValueError, TypeError) as failure:
            error = str(failure) if isinstance(failure, WorkError) else 'Local handoff stopped. Inspect the saved state; no action is replayed automatically.'
        except Exception:
            error = 'Local handoff stopped unexpectedly. Inspect the saved operation before retrying.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now())

    def project(self, project_id: str) -> Project:
        self._reload_projects()
        try:
            return self.projects[project_id]
        except KeyError:
            raise WorkError("Unknown registered project.") from None

    def coordinator(self, project_id: str, run_id: str, *, execute: bool = False) -> Coordinator:
        project = self.project(project_id)
        if not RUN_ID.fullmatch(run_id):
            raise WorkError("Invalid work ID.")
        executor = self.executor_factory(project.target) if execute and self.executor_factory else None
        coordinator = Coordinator(project.target, run_id, executor)
        if self.factory_store is not None:
            from delivery.source_baseline import from_setup
            coordinator.source_baseline_provider = lambda state: from_setup(self.factory_store, project.target, run_id, state)
        # The coordinator validates identity/authority. Before its normal JSON
        # loader, also refuse unsafe metadata and bound web read size.
        for path in (coordinator.root, coordinator.directory):
            if path.exists() and (path.is_symlink() or not path.is_dir()):
                raise WorkError("Unsafe work metadata is unavailable.")
        for filename, maximum in (("state.json", MAX_STATE), ("scope.json", 1024 * 1024),
                                  ("scope.md", 1024 * 1024), ("brief.md", 1024 * 1024), ("plan.md", 1024 * 1024)):
            path = coordinator.directory / filename
            if path.exists() or path.is_symlink():
                info = path.lstat()
                if not stat.S_ISREG(info.st_mode) or info.st_size > maximum:
                    raise WorkError("Unsafe or oversized work metadata is unavailable.")
        return coordinator

    @staticmethod
    def allowed_actions(state: dict) -> list[str]:
        if state.get("inflight") or state["status"] in {"interrupted", "running", "accepted"}:
            return []
        if state["status"] == "awaiting_scope":
            return ["approve", "revise-scope"]
        if state["status"] == "awaiting_acceptance":
            return ["accept"]
        if state["status"] == "ready":
            return ["resume"]
        if state["status"] == "blocked":
            records = state.get('extensions', [])
            if (records and records[-1]['approval'] is None
                    and records[-1]['proposal'].get('next_action', {}).get('action') in {'qa_recovery', 'qa_disposition', 'gui_filter_repair'}):
                proposal = records[-1]['proposal']
                fresh = (proposal.get('checkpoint') == Coordinator._extension_checkpoint(state)
                         and bool(state.get('events')) and state['events'][-1].get('event') == 'extension.proposed')
                return ['approve-extension'] if fresh else []
            if QACorrections.applicable(state):
                return ["request-qa-corrections", "resume"]
            if state.get("blocked_kind") in {"prerequisite", "execution_readiness", "handoff"}:
                return ["resume"]
            if state.get("blocked_kind") == "limit" and state.get("limit_pending"):
                pending = state.get('limit_pending') or {}
                if len(state['attempts']) >= 20 or (pending.get('action') == 'fix' and state['fix_rounds'] >= 5):
                    return []
                records = state.get("extensions", [])
                if records and records[-1]['approval'] is None:
                    proposal = records[-1]['proposal']
                    if (proposal.get('checkpoint') != Coordinator._extension_checkpoint(state)
                            or not state.get('events') or state['events'][-1].get('event') != 'extension.proposed'):
                        return []
                    return ['approve-extension']
                return ['extend']
        return []

    def project_list(self) -> list[dict]:
        self._reload_projects()
        return [{"id": p.id, "label": p.label, "path": str(p.target)} for p in self.projects.values()]

    def _reload_projects(self) -> None:
        if self.factory_store is not None:
            self.projects = {item["id"]: Project(item["id"], item["label"], Path(item["target"]))
                             for item in self.factory_store.projects()}

    def factory_configuration(self) -> dict:
        if self.factory_store is not None:
            result = self.factory_store.configuration()
        else:
            result = {"enabled": False, "workspace": None,
                      "starter": {"id": "local-web-v1", "name": "Local web app",
                                  "description": "Configure a workspace to create projects."}, "defaults": LIMITS.copy()}
        if self.execution_info:
            result['execution'] = self.execution_info.copy()
        return result

    def _factory(self) -> FactoryStore:
        if self.factory_store is None:
            raise WorkError("Project setup is not configured. Start the dashboard with --workspace.")
        return self.factory_store

    def intake_action(self, intake_id: str, body: dict) -> tuple[int, dict]:
        action = body.get("action")
        expected = {"save": {"action", "fields"}, "review": {"action"}, "check-prerequisites": {"action"},
                    "approve": {"action", "setup_hash", "actor"}, "retry": {"action", "setup_hash", "actor"}}
        if action not in expected or set(body) != expected[action]:
            raise WorkError("Unknown setup action or unsupported fields.")
        store = self._factory()
        if action == "save":
            return 200, {"intake": store.save(body["fields"], intake_id)}
        if action == "review":
            return 200, {"intake": store.review(intake_id)}
        if action == "check-prerequisites":
            store.get(intake_id)
            with self._lock:
                if self._future is not None and not self._future.done():
                    raise WorkError("Another dashboard action is still running. Wait for it to finish.")
                self._job = {"id": secrets.token_hex(8), "intake_id": intake_id,
                             "project_id": None, "run_id": None, "action": action,
                             "status": "running", "started_at": now(), "error": None}
                job = self._job.copy()
                self._future = self._pool.submit(self._perform_prerequisites, intake_id, job['id'])
                return 202, {"job": job}
        if not isinstance(body["setup_hash"], str) or not isinstance(body["actor"], str):
            raise WorkError("Setup decisions require an exact hash and an actor.")
        if self.executor_factory is None:
            raise WorkError("No execution adapter is configured for project planning.")
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError("Another dashboard action is still running. Wait for it to finish.")
            decision = store.approve if action == "approve" else store.retry
            intake = decision(intake_id, body["setup_hash"], body["actor"])
            self._job = {"id": secrets.token_hex(8), "intake_id": intake_id,
                         "project_id": intake["project_id"], "run_id": intake["run_id"], "action": "setup",
                         "status": "running", "started_at": now(), "error": None}
            job = self._job.copy()
            self._future = self._pool.submit(self._perform_intake, intake_id, job["id"])
            return 202, {"job": job}

    def _perform_prerequisites(self, intake_id: str, job_id: str) -> None:
        error = None
        try:
            self._factory().check_prerequisites(intake_id)
        except (WorkError, OSError, ValueError, TypeError) as exc:
            error = str(exc) if isinstance(exc, WorkError) else "Tool checks stopped. Save the current idea and try Check again."
        except Exception:
            error = "Tool checks stopped unexpectedly. No software was installed."
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now())

    def _perform_intake(self, intake_id: str, job_id: str) -> None:
        error = None
        intake = {"project_id": None, "run_id": None}
        try:
            intake = self._factory().perform(intake_id, self.executor_factory)
        except (WorkError, OSError, ValueError, TypeError) as exc:
            error = str(exc) if isinstance(exc, WorkError) else "Project setup stopped. Inspect its saved progress before retrying."
        except Exception:
            error = "Project setup stopped unexpectedly. Inspect its saved progress; execution is not replayed automatically."
        if error:
            try:
                intake = self._factory().get(intake_id)
            except (WorkError, OSError, ValueError, TypeError):
                pass
        with self._lock:
            if self._job and self._job["id"] == job_id:
                self._job.update(status="failed" if error else "completed", error=error, finished_at=now(),
                                 project_id=intake["project_id"], run_id=intake["run_id"])

    def task_store(self, project_id: str) -> TaskStore:
        project = self.project(project_id)
        return TaskStore(project.target, lambda run_id: self.coordinator(project_id, run_id), self.factory_store,
                         active_run=lambda run_id: bool(self._job and self._job.get("project_id") == project_id
                                                        and self._job.get("run_id") == run_id
                                                        and self._future and not self._future.done()))

    def discussion_store(self, project_id: str) -> DiscussionStore:
        return DiscussionStore(self.project(project_id).target)

    def _discussion_active(self, project_id: str, discussion_id: str) -> bool:
        return bool(self._job and self._job.get('project_id') == project_id
                    and self._job.get('discussion_id') == discussion_id
                    and self._future and not self._future.done())

    def discussions(self, project_id: str) -> dict:
        store = self.discussion_store(project_id)
        values = store.list()
        for index, value in enumerate(values):
            if self._discussion_active(project_id, value['id']):
                values[index] = store.get(value['id'], active=True)
        return {'discussions': values, 'available': self.executor_factory is not None}

    def discussion(self, project_id: str, discussion_id: str) -> dict:
        return self.discussion_store(project_id).get(discussion_id, active=self._discussion_active(project_id, discussion_id))

    def discussion_context(self, project_id: str) -> dict:
        project = self.project(project_id)
        board = self.tasks(project_id)
        items = [item for group in board['overview']['groups'] for item in group['items'] if item['kind'] != 'profile']
        profile = board['profile'] or {}
        context = {'project': project.label, 'captured_at': now(),
                'sources': ['Saved task descriptions and priorities', 'Recorded coordinator status and verification summaries',
                            'Engineer/QA-reported outcomes (claims, not source inspection)', 'Check-profile readiness'],
                'limitations': ['Source files are not inspected for this conversation.',
                                'Recorded acceptance is local; commit and release are not tracked.',
                                'Saved context can be incomplete. Label proposed work and assumptions explicitly.'],
                'profile': {'approved': bool(profile.get('approval')), 'fresh': bool(profile.get('fresh'))},
                'tasks': [], 'recorded_work': [], 'truncated': False}
        candidates = {'tasks': [{'title': task['fields']['title'], 'problem': task['fields']['problem'][:1200],
                                 'desired_outcome': task['fields']['outcome'][:1200], 'priority': task['fields']['priority']}
                                for task in board['tasks'][:24]],
                      'recorded_work': [{key: item.get(key) for key in ('title', 'status_label', 'summary', 'summary_source',
                                                                     'current_activity', 'verification_summary')}
                                        for item in items[:24]]}
        for key, values in candidates.items():
            for value in values:
                if len(json.dumps(context[key] + [value], ensure_ascii=False).encode()) > 14_000:
                    break
                context[key].append(value)
        context['truncated'] = len(context['tasks']) < len(board['tasks']) or len(context['recorded_work']) < len(items)
        return context

    def discussion_action(self, project_id: str, discussion_id: str, body: dict) -> tuple[int, dict]:
        store = self.discussion_store(project_id)
        if body.get('action') == 'save-task' and set(body) == {'action', 'revision', 'fields'}:
            task = store.save_task(discussion_id, body['revision'], body['fields'])
            return 200, {'task': self.task(project_id, task['id']), 'discussion': self.discussion(project_id, discussion_id)}
        if body.get('action') != 'send' or set(body) not in ({'action', 'revision', 'message'}, {'action', 'revision', 'message', 'draft'}):
            raise WorkError('Unknown conversation action or unsupported fields.')
        if self.executor_factory is None:
            raise WorkError('No execution adapter is configured for conversations. Manual task entry remains available.')
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is still running. Your message has not been sent.')
            context = self.discussion_context(project_id)
            feedback_context = store.feedback_context(discussion_id)
            if feedback_context:
                context.update(feedback_context)
            if 'draft' in body:
                draft = body['draft']
                if not isinstance(draft, dict) or set(draft) != {'title', 'problem', 'outcome', 'priority'}:
                    raise WorkError('Supply only the editable task draft fields.')
                for key, maximum in [('title', 120), ('problem', 4000), ('outcome', 4000)]:
                    if not isinstance(draft[key], str) or len(draft[key]) > maximum or '\0' in draft[key]:
                        raise WorkError('The editable task draft is invalid or too long.')
                if draft['priority'] not in ('high', 'normal', 'low'):
                    raise WorkError('Choose a valid draft priority.')
                context['editable_draft'] = draft
                context['editable_draft_note'] = 'Operator-edited proposal, not a saved task or approved scope.'
                while len(json.dumps(context, ensure_ascii=False).encode()) > 38_000 and (context['tasks'] or context['recorded_work']):
                    key = max(('tasks', 'recorded_work'), key=lambda name: len(json.dumps(context[name], ensure_ascii=False).encode()))
                    context[key].pop()
                    context['truncated'] = True
            discussion = store.reserve(discussion_id, body['revision'], body['message'], context)
            self._job = {'id': secrets.token_hex(8), 'project_id': project_id, 'discussion_id': discussion_id,
                         'action': 'discuss-task', 'status': 'running', 'started_at': now(), 'error': None}
            job = self._job.copy()
            self._future = self._pool.submit(self._perform_discussion, store, discussion_id, job['id'])
            return 202, {'job': job, 'discussion': discussion}

    def _perform_discussion(self, store: DiscussionStore, discussion_id: str, job_id: str) -> None:
        error = None
        try:
            value = store.perform(discussion_id, self.executor_factory(store.target))
            if value.get('status') != 'ready':
                error = value.get('error') or 'The conversation reply did not finish. Your message is saved.'
        except Exception:
            error = 'The conversation stopped. Reopen its saved messages; it will not restart automatically.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now())

    def tasks(self, project_id: str) -> dict:
        store = self.task_store(project_id)
        tasks = store.list()
        runs = self.runs(project_id, linked_tasks={run_id: task for task in tasks for run_id in task['run_ids']})
        by_id = {run['id']: run for run in runs}
        for task in tasks:
            self._present_task(task, by_id.get(task['canonical_run_id']))
        grouped = {run_id for task in tasks for run_id in task["run_ids"]}
        unlinked = [run for run in runs if run['id'] not in grouped]
        profile = store.profile()
        from delivery.project_board import project_board
        overview = project_groups(tasks, unlinked, profile)
        overview['board'] = project_board(tasks, runs, profile)
        return {"tasks": tasks, "unlinked_runs": unlinked, "profile": profile, "overview": overview}

    @staticmethod
    def _present_task(task: dict, run: dict | None) -> dict:
        task['presentation'] = present_task(task, run if run and run.get('presentation') else None)
        task.update(section=task['presentation']['section'], reason=task['presentation']['current_activity'],
                    next_action=task['presentation']['next_action'])
        return task

    def task(self, project_id: str, task_id: str) -> dict:
        task = self.task_store(project_id).get(task_id)
        run = None
        if task['canonical_run_id']:
            try:
                run = self.detail(project_id, task['canonical_run_id'], summary=True,
                                  linked_tasks={task['canonical_run_id']: task})
            except (WorkError, OSError, ValueError, TypeError, KeyError):
                pass
        return self._present_task(task, run)

    def profile_action(self, project_id: str, body: dict) -> dict:
        store = self.task_store(project_id)
        if set(body) == {"action", "run_id"} and body["action"] == "propose":
            return {"profile": store.propose_profile(body["run_id"])}
        if set(body) == {"action", "profile_hash", "actor"} and body["action"] == "approve":
            return {"profile": store.approve_profile(body["profile_hash"], body["actor"])}
        raise WorkError("Unknown profile action or unsupported fields.")

    def task_action(self, project_id: str, task_id: str, body: dict) -> tuple[int, dict]:
        if body.get('action') == 'plan' and self._preview_busy(project_id):
            raise WorkError('Stop the project preview before planning new coordinator work.')
        store = self.task_store(project_id)
        action = body.get("action")
        if action == 'prioritize':
            if set(body) != {'action', 'revision', 'priority'}:
                raise WorkError('Supply only the current revision and backlog priority.')
            return 200, {'task': store.prioritize(task_id, body['revision'], body['priority'])}
        expected = {"save": {"action", "revision", "fields"},
                    "link-history": {"action", "revision", "run_ids", "canonical_run_id"},
                    "plan": {"action", "revision", "profile_hash"}}
        if action not in expected or set(body) != expected[action]:
            raise WorkError("Unknown task action or unsupported fields.")
        if action == "save":
            return 200, {"task": store.save(body["fields"], task_id, body["revision"])}
        if action == "link-history":
            return 200, {"task": store.link_history(task_id, body["revision"], body["run_ids"], body["canonical_run_id"])}
        if self.executor_factory is None:
            raise WorkError("No execution adapter is configured for task planning.")
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError("Another dashboard action is still running. Wait for it to finish.")
            task = store.reserve_plan(task_id, body["revision"], body["profile_hash"])
            self._job = {"id": secrets.token_hex(8), "project_id": project_id, "task_id": task_id,
                         "run_id": task["run_id"], "action": "plan-task", "status": "running",
                         "started_at": now(), "error": None}
            job = self._job.copy()
            self._future = self._pool.submit(self._perform_task, store, task_id, job["id"])
            return 202, {"job": job}

    def _perform_task(self, store: TaskStore, task_id: str, job_id: str) -> None:
        error = None
        try:
            store.perform_plan(task_id, self.executor_factory)
        except (WorkError, OSError, ValueError, TypeError) as exc:
            error = str(exc) if isinstance(exc, WorkError) else "Task planning stopped. Inspect its saved state."
        except Exception:
            error = "Task planning stopped unexpectedly. Inspect saved state; work is not replayed."
        with self._lock:
            if self._job and self._job["id"] == job_id:
                self._job.update(status="failed" if error else "completed", error=error, finished_at=now())

    def runs(self, project_id: str, *, linked_tasks: dict | None = None) -> list[dict]:
        project = self.project(project_id)
        if linked_tasks is None:
            linked_tasks = {run_id: task for task in self.task_store(project_id)._values() for run_id in task['run_ids']}
        root = Path(git(project.target, "rev-parse", "--path-format=absolute", "--git-dir")) / "delivery-work"
        if root.is_symlink() or (root.exists() and not root.is_dir()):
            raise WorkError("Unsafe work metadata is unavailable.")
        if not root.exists():
            return []
        result = []
        for directory in sorted(root.iterdir(), reverse=True):
            if not RUN_ID.fullmatch(directory.name):
                continue
            if directory.is_symlink() or not directory.is_dir():
                result.append({"id": directory.name, "status": "unavailable", "phase": "unknown", "reason": "Unsafe work metadata is unavailable.", "actions": []})
                continue
            try:
                result.append(self.detail(project_id, directory.name, summary=True, linked_tasks=linked_tasks))
            except (WorkError, OSError, ValueError, TypeError, KeyError):
                result.append({"id": directory.name, "status": "unavailable", "phase": "unknown", "reason": "Saved work could not be read safely. Inspect it with the CLI.", "actions": []})
        for item in result:
            if 'presentation' not in item:
                item['title'] = item['id']
                item['presentation'] = present_run(dict(item, run_id=item['id']))
        return result

    def project_delivery(self, project_id):
        project = self.project(project_id)
        annotations = {run['id']: {'title': run.get('title', run['id']),
            'task_id': run.get('presentation', {}).get('task_id'),
            'canonical': run.get('presentation', {}).get('is_canonical', True)} for run in self.runs(project_id)}
        return ProjectDelivery(project.target, coordinator_factory=lambda run_id: self.coordinator(project_id, run_id)).view(annotations)

    def verification_setup(self, project_id, run_id):
        run = self.detail(project_id, run_id)
        needs = run.get('verification_needs')
        if not needs:
            raise WorkError('No current recorded QA verification gap is available for this saved candidate.')
        return {'request': dict(needs['setup_request'],
                    request_type='verification_setup_review', status=needs['status'],
                    verification=needs['verification'], eligibility_constraint=needs['eligibility_constraint'],
                    capacity=run['budgets'],
                    instruction='Read-only operator review packet. No helper, evidence, permission or capacity is created by downloading it.'),
                'notice': 'Review and separately authorize a suitable verifier through the existing workflow. This download does not unblock the run.'}

    @staticmethod
    def current_summary(state: dict) -> str:
        """Describe the current handoff, never reuse a planning claim as completion."""
        proposal = state.get("proposal") or {}
        status = state["status"]
        if status == "awaiting_scope" or state["phase"] == "lead":
            return proposal.get("summary") or "Scope planning is in progress."
        roles = ("qa", "engineer") if status in {"accepted", "awaiting_acceptance"} or state["phase"] == "qa" else ("engineer", "qa")
        for role in roles:
            report = state.get("reports", {}).get(role) or {}
            text = report.get("summary")
            if isinstance(text, str) and text.strip():
                return text
        if status == "accepted":
            return "Human acceptance is recorded for this candidate."
        if status == "awaiting_acceptance":
            return "This candidate is awaiting human acceptance."
        return proposal.get("summary") or "Saved coordinator work"

    def detail(self, project_id: str, run_id: str, *, summary: bool = False, linked_tasks: dict | None = None) -> dict:
        coordinator = self.coordinator(project_id, run_id)
        state = coordinator.load()
        effective = coordinator.effective_limits(state)
        actions = self.allowed_actions(state)
        proposal = state.get("proposal") or {}
        if linked_tasks is None:
            linked_tasks = {key: task for task in self.task_store(project_id)._values() for key in task['run_ids']}
        linked_task = linked_tasks.get(run_id)
        job_active = bool(self._job and self._job.get('project_id') == project_id and self._job.get('run_id') == run_id
                          and self._future and not self._future.done())
        automatic_active = bool(job_active and self._job.get('action') == 'start-automatic-continuation')
        verification_active = bool(job_active and self._job.get("action") == "verify")
        # A reviewed verifier may be active while the coordinator honestly
        # remains blocked at QA. That is not an independent QA role running.
        active = bool(job_active and not verification_active and (not automatic_active or state.get('status') == 'running'))
        presentation = present_run(state, live=active, task=linked_task)
        presentation.update(task_id=linked_task['id'] if linked_task else None,
                            canonical_run_id=linked_task['canonical_run_id'] if linked_task else run_id,
                            is_canonical=not linked_task or linked_task['canonical_run_id'] == run_id)
        result = {"id": state["run_id"], "status": state["status"], "phase": state["phase"],
                  "title": run_title(state, linked_task), "presentation": presentation,
                  "reason": state.get("reason"), "blocked_kind": state.get("blocked_kind"),
                  "updated_at": state.get("updated_at", state.get("created_at")),
                  "summary": self.current_summary(state), "actions": actions,
                  "budgets": {"original": {k: state["definition"][k] for k in ("max_invocations", "fix_limit")},
                              "effective": effective, "consumed": {"max_invocations": len(state["attempts"]), "fix_limit": state["fix_rounds"]}},
                  "approved_extensions": sum(item["approval"] is not None for item in state.get("extensions", []))}
        result['execution_profile'] = state['definition'].get('execution_profile')
        result['scope_revision'] = coordinator.scope_revision_view(state)
        if self.executor_factory is None:
            result['scope_revision'].update(can_revise=False, reason='Connect an AI execution route before requesting a revised scope.')
        result['execution_readiness'] = state.get('execution_readiness')
        saved_gate = state.get('qa_evidence_gate') or {}
        result['qa_evidence_gate'] = saved_gate if (state['status'] == 'blocked' and state['phase'] == 'qa'
            and saved_gate.get('candidate') == state['expected_fingerprint']) else None
        host = HostVerification(coordinator, active=lambda: verification_active)
        host_brief = host.view()
        browser_active = bool(job_active and self._job.get('action') == 'prepare-browser')
        browser = BrowserVerification(coordinator, self.browser_recipe_factory).view(active=browser_active)
        if browser.get('available'):
            browser['toolkit'] = toolkit_status()
            browser['can_prepare'] = browser['can_prepare'] and browser['toolkit']['available'] and self.executor_factory is not None
            browser['can_review'] = browser['can_review'] and browser['toolkit']['available']
        result['browser_verification'] = browser
        if host_brief.get("configured") and state["status"] == "blocked" and (state.get("blocked_kind") == "prerequisite" or host_brief.get('evidence_only')):
            progress = host_brief.get("progress") or {}
            if host_brief.get("status") == "running":
                action_required = progress.get("status") == "action_required"
                presentation.update(section="needs_decision" if action_required else "in_progress",
                                    status_label="Verification needs your action" if action_required else "Verifying desktop behavior",
                                    summary=progress.get("instructions") or progress.get("instruction") or "The host verifier is collecting evidence.",
                                    current_activity=progress.get("label") or "Host verification is running.",
                                    next_action="Follow verification", consequence="Follow the current verification step. No QA call is made until you continue after a passing result.")
            elif host_brief.get('status') == 'additional_required':
                message = host_brief['notice']
                presentation.update(status_label='Additional verification needed', summary=message,
                    current_activity=message, next_action='Review missing verification')
                result['summary'] = message
            elif host_brief.get("status") == "passed":
                presentation.update(status_label="Verification evidence ready", next_action="Review verification",
                                    current_activity="Host verification finished. Review the evidence before continuing to QA.",
                                    consequence="Continue to QA uses the existing approved role budget; candidate acceptance remains separate.")
            elif host_brief.get("status") in {"failed", "blocked", "cancelled", "interrupted", "unavailable"}:
                presentation.update(status_label="Verification needs attention", next_action="Review verification",
                                    summary=host_brief.get("permission_help") or host_brief.get("summary") or "Inspect the saved verification before continuing.",
                                    current_activity="Verification has not produced a matching passing receipt.",
                                    consequence="Read the missing step or permission. QA stays blocked until matching evidence passes.")
            else:
                presentation.update(status_label="Verification needed", next_action="Run verification",
                                    current_activity="Run the reviewed host check to collect the missing verification evidence.",
                                    consequence="Review the local verification checks and start evidence collection.")
        presentation['guidance'] = run_guidance(state, presentation, live=active, host=host_brief,
                                               actions=actions, job_active=job_active)
        if browser.get('available') and state['status'] == 'blocked' and state.get('blocked_kind') == 'prerequisite' and state['phase'] == 'qa':
            browser_next = None
            if browser['status'] == 'preparing':
                browser_next = ('Preparing browser checks', 'Factory', 'The product lead is preparing a bounded browser plan using the remaining approved role budget.', 'View browser planning')
                presentation['section'] = 'in_progress'
            elif browser.get('plan_hash') and (browser.get('already_failed') or browser.get('plan_problem')):
                browser_next = ('Browser plan failed', 'You', 'This plan failed and its failure was already reviewed. Prepare a revised plan that addresses the finding instead of sending the same evidence to QA again.', 'Prepare a new plan')
            elif browser.get('can_review_failure'):
                browser_next = ('Browser check failed', 'You', 'The observed assertion failed. Review the saved evidence, then send that exact failure to QA for a bounded fix review.', 'Review failed browser check')
            elif browser['status'] == 'stale':
                browser_next = ('Browser checks need review again', 'You', 'The candidate changed. Review these checks against the new source before running fresh verification.', 'Review browser checks')
            elif not host_brief.get('can_continue') and host_brief.get('status') not in {'running', 'reserved'} and (not host_brief.get('can_run') or browser['status'] in {'review', 'failed', 'missing', 'interrupted'}):
                browser_next = ('Review browser checks' if browser['can_review'] else 'Browser verification needed', 'You',
                                browser.get('error') or 'QA needs browser observations. Prepare and review a declarative check plan, then run it against an isolated app copy.', 'Review browser checks' if browser['can_review'] else 'Prepare browser checks')
            if browser_next:
                label, owner, happened, next_action = browser_next
                presentation.update(status_label=label, next_action=next_action, current_activity=happened)
                presentation['guidance'].update(state=label, owner=owner, happened=happened, action=next_action, target='browser',
                                               consequence='Preparing consumes one approved role call. Running observed checks starts no model; continuing to QA remains explicit.')
        if result.get('qa_evidence_gate'):
            message = result['qa_evidence_gate']['message']
            host_brief.update(can_continue=False, can_run=False, error=message)
            presentation.update(status_label='QA needs different evidence', next_action='Review missing coverage', current_activity=message)
            presentation['guidance'].update(state='Missing evidence', owner='You', target='browser' if browser.get('available') else 'verification',
                action='Review missing coverage', happened=message,
                consequence='Prepare relevant observed checks or correct the candidate. Rerunning the same receipt spends no additional QA call.')
        elif state.get('blocked_kind') == 'handoff':
            presentation.update(status_label='Engineer handoff needs review', next_action='Review handoff report', current_activity=state.get('reason') or 'The engineer report needs a corrected handoff.')
            presentation['guidance'].update(state='Handoff needs review', owner='You', target='review', action='Review handoff report',
                happened=state.get('reason') or 'Implementation and verification were not separated correctly.',
                consequence='Review the saved engineer report, then explicitly request a corrected report within the existing scope and approved call limit. No checks are treated as passed.')
        elif state.get('blocked_kind') == 'execution_readiness':
            presentation.update(status_label='Execution needs attention', next_action='Retry readiness check', current_activity=state.get('reason') or 'The selected runtime is not ready.')
            presentation['guidance'].update(state='Runtime not ready', owner='You', target='browser' if (state.get('execution_readiness') or {}).get('action') == 'browser_plan' else 'review',
                action='Review execution readiness', happened=state.get('reason') or 'Readiness stopped execution before a role call.',
                consequence='Correct the named runtime/profile issue, then explicitly retry. Readiness is checked again before work starts.')
        closure = self.closure_view(project_id, coordinator, state)
        if closure:
            result['run_closure'] = closure
            closed = bool(closure['record'])
            retired = closed and closure['record']['binding'].get('trigger') == 'retired'
            closed_label = 'Retired' if retired else 'Closed without acceptance'
            if closed or closure['limits']['absolute_ceiling']:
                presentation.update(section='closed' if closed else 'needs_decision',
                    status_label=closed_label if closed else 'Capacity exhausted',
                    next_action='Open follow-up task' if closure['followup'] else 'Save follow-up task' if closed else 'Review exhausted run',
                    current_activity='The original decision, candidate and spent capacity are preserved.' if closed else closure['limits']['reason'])
                presentation['guidance'].update(state=closed_label if closed else 'Capacity exhausted', owner='You', target='closure',
                    action='Open follow-up task' if closure['followup'] else 'Save follow-up task' if closed else 'Review exhausted run',
                    happened=presentation['current_activity'],
                    consequence='Saving a follow-up creates a separate draft only. Planning, scope approval and future model calls remain explicit.' if closed else 'Close this result without accepting unverified work. You can then save a separately reviewed follow-up draft.')
        dependencies = self.dependency_view(coordinator, state)
        if dependencies is not None:
            result['dependency_update'] = dependencies
            if state['status'] == 'awaiting_dependencies':
                presentation.update(section='needs_decision', status_label='Review dependencies', next_action='Review dependencies',
                                    current_activity='Scope is approved. Dependency installation needs its own exact review.')
                presentation['guidance'].update(state='Dependency review', owner='You', target='dependencies', action='Review dependencies',
                    happened='The approved task declares new packages. No installation or engineering starts automatically.',
                    consequence='Prepare the exact graph, approve its project-local installation, then explicitly resume engineering within the same budget.')
            elif dependencies['can_resume']:
                presentation.update(next_action='Resume engineering', current_activity='The reviewed dependencies are installed and recorded. Engineering is ready to start.')
                presentation['guidance'].update(state='Ready for engineering', owner='You', target='dependencies', action='Resume engineering',
                    happened='The exact dependency installation is recorded against the original scope.',
                    consequence='Resume starts engineering within the existing approved checks and role-call limits.')
        handoff = self.handoff(project_id, run_id, coordinator)
        if handoff['accepted']:
            result['accepted_handoff'] = handoff
            if not summary:
                result['pr_feedback'] = self._working_handoff(PRFeedback(coordinator).view(),
                    self._handoff_operation(project_id, run_id, {'collect-pr-feedback', 'seed-pr-feedback'}))
                result['github_setup'] = self._working_handoff(GitHubSetup(coordinator).view(),
                    self._handoff_operation(project_id, run_id, {'review-github-setup', 'execute-github-setup', 'reconcile-github-setup', 'close-github-setup'}))
                result['pr_merge'] = self._working_handoff(PRMerge(coordinator).view(),
                    self._handoff_operation(project_id, run_id, {'review-pr-merge', 'execute-pr-merge', 'reconcile-pr-merge'}))
                result['pr_readiness'] = self._working_handoff(PRReadiness(coordinator).view(),
                    self._handoff_operation(project_id, run_id, {'check-pr-readiness'}))
            saved = handoff.get('commit')
            guide = presentation['guidance']
            guide['delivery'] = [{'label': 'Accepted locally', 'status': 'Recorded'},
                                 {'label': 'Git commit', 'status': saved['commit'][:12] if saved else 'Not recorded'},
                                 {'label': 'Publication', 'status': 'Separate decision'}]
            guide.update(action='Try and save accepted version', target='handoff',
                         consequence='Preview uses temporary data. Review the full candidate changes before explicitly creating a local commit. Publication stays separate.')
            if saved or handoff['status'] == 'matches_head':
                guide.update(action='Choose next task', target='project',
                             consequence='Return to your project for its next pending decision or saved task. Publication remains separate.')
            if handoff['status'] == 'matches_head':
                guide['delivery'][1]['status'] = 'Already matches HEAD'
            if saved: guide.update(state='Accepted and committed locally', happened='The accepted candidate has a recorded local Git commit.')
            if handoff['status'] == 'historical':
                guide.update(state='Historical accepted version', happened=handoff['reason'],
                    action='Choose next task', target='project',
                    consequence='Read the saved result as history. Plan new work from the current local source; new changes need their own checks and acceptance.')
            github = handoff.get('github') or {}
            if github.get('receipt'):
                guide['delivery'][2]['status'] = 'Draft pull request recorded'
                if handoff['status'] != 'historical':
                    guide.update(state='Accepted and proposed on GitHub', happened='The accepted commit has a recorded draft pull request. Merging remains separate.')
            elif saved and github.get('configured') and handoff['status'] != 'historical':
                guide.update(action='Review GitHub handoff', target='handoff',
                    consequence='Optionally review the exact repository and new branch before explicitly publishing a draft pull request. No merge occurs.')

            if summary:
                result['accepted_handoff'] = {key: handoff[key] for key in ('accepted', 'candidate', 'status', 'can_review', 'reason', 'commit')}
        if host_brief.get('status') == 'additional_required':
            presentation['guidance'].update(state='Waiting for verifier preparation', owner='Factory operator',
                happened=host_brief['notice'], action='Review missing verification', target='host',
                consequence='The factory operator must prepare the additional check. No action is needed from you until that reviewed check is available; your previous evidence is preserved.')
        qa_capacity_exhausted = (host_brief.get('can_continue') is True
            and len(state.get('attempts', [])) >= coordinator.effective_limits(state)['max_invocations'])
        if qa_capacity_exhausted:
            message = 'The verification passed. Record its result; QA stays paused because all approved role calls are used. Review further QA capacity separately.'
            presentation.update(next_action='Record result; review QA capacity', current_activity=message)
            presentation['guidance'].update(state='Verification passed; QA capacity needed', owner='You',
                happened=message, action='Record result; review QA capacity', target='host',
                consequence='Recording uses the existing receipt path and does not increase limits or start an unapproved QA call.')
        from delivery.verification_needs import verification_needs
        needs = verification_needs(state, host=host_brief, browser=browser)
        result['verification_needs'] = needs
        if needs and needs['verification']['status'] not in {'running', 'reserved'}:
            ready = needs['status'] == 'ready_for_review'
            label = 'Evidence ready for review' if ready else 'Verification setup needed' if needs['status'] == 'setup_needed' else 'Verification evidence needed'
            if state.get('status') == 'blocked' and state.get('blocked_kind') == 'limit':
                label = 'Call limit reached · ' + ('evidence ready' if ready else 'needs evidence')
            message = (f"QA reports {len(needs['passing'])} criteria passed; {len(needs['missing'])} still need observations. "
                       + ('Review the recorded verification before asking QA to assess it.' if ready else
                          'More AI calls cannot supply the missing observations.'))
            presentation.update(section='needs_decision', status_label=label, summary=message,
                next_action=needs['next_action'], current_activity=message,
                consequence='Review the exact missing criteria and available verification setup. Capacity and closure remain separate optional decisions.')
            presentation['guidance'].update(state=label, owner='You', happened=message, action=needs['next_action'], target='host' if host_brief.get('configured') and (host_brief.get('can_run') or host_brief.get('can_record') or host_brief.get('status') == 'recorded') else 'evidence',
                consequence='Review the frozen verification controls. Evidence-only actions do not approve capacity or run QA.' if host_brief.get('evidence_only') else 'This view is read-only. It does not create a verifier, collect evidence, approve capacity or resume work.')
            result['summary'] = message
        corrections = QACorrections(coordinator).view()
        result['qa_corrections'] = corrections
        result['qa_recovery'] = QARecovery(coordinator).view()
        from delivery.event_observations import EventObservations
        result['event_observations'] = EventObservations(coordinator).view()
        from delivery.quiz_verification import QuizVerification
        result['quiz_verification'] = QuizVerification(coordinator).view()
        from delivery.review_preview import ReviewPreview
        result['review_preview'] = ReviewPreview(coordinator, self.previews, project_id).view()
        from delivery.guided_verification import GuidedVerification
        result['guided_verification'] = GuidedVerification(coordinator, self.previews, project_id).view()
        from delivery.software_completion import SoftwareCompletion
        from delivery.checks_history import ChecksHistory
        result['software_completion'] = SoftwareCompletion(coordinator).view()
        result['checks_history'] = ChecksHistory(coordinator, self.previews, project_id).view()
        from delivery.selected_low_repairs import SelectedLowRepairs
        result['selected_low_repair'] = SelectedLowRepairs(coordinator).view()
        if result['qa_recovery']['available'] and result['quiz_verification']['supported']:
            result['qa_recovery']['manual_checks'] = result['event_observations'].get('checks', [])
        if corrections['can_request']:
            presentation.update(status_label='QA source corrections needed', next_action='Request source corrections')
            presentation['guidance'].update(state='QA source corrections needed', owner='You', target='review',
                action='Review QA corrections', happened='QA identified source defects and still needs verification. Correct the reported source failures before collecting final evidence.',
                consequence='Uses one approved fix round and the existing engineer/checks/QA path. Missing verification remains required; no scope, check or allowance changes.')
        elif 'request-qa-corrections' in actions:
            actions.remove('request-qa-corrections')
        from delivery.check_prerequisites import CheckPrerequisites
        result['check_prerequisites'] = CheckPrerequisites(coordinator).view()
        from delivery.gui_filter_verification import GuiFilterVerification
        result['gui_filter_verification'] = GuiFilterVerification(coordinator).view()
        result['automatic_continuation'] = self._automatic_service(project_id, run_id, coordinator=coordinator).view()
        automatic = result['automatic_continuation']
        if automatic_active and automatic.get('status') in {'reserved', 'dispatching', 'running', 'pause_requested'}:
            label = (automatic.get('journal') or {}).get('current_step') or 'Requested automatic continuation'
            presentation.update(section='in_progress', status_label=label, current_activity=label, next_action='View activity')
            presentation['guidance'].update(state=label, owner='Factory', happened=label, action='View activity', target='activity',
                consequence='Follow the reviewed sequence. New decisions stay paused; opening activity starts no work.')
        current_job = self.job()
        if (current_job and current_job.get('status') == 'running'
                and current_job.get('project_id') == project_id and current_job.get('run_id') == run_id
                and current_job.get('action') in {'prepare-check-prerequisites', 'restore-check-prerequisites', 'retry-prerequisite-checks'}):
            result['check_prerequisites']['active_action'] = current_job['action']
        if summary:
            if result['check_prerequisites'].get('available') or result['gui_filter_verification'].get('supported'):
                from delivery.recovery import apply_recovery
                apply_recovery(result)
                presentation['summary'] = result['recovery']['why']
            if dependencies is not None:
                result['dependency_update'] = {key: dependencies[key] for key in ('declared', 'scope_approved', 'recorded', 'error')}
            return result
        if state["status"] == "awaiting_scope":
            coordinator._assert_proposal_artifacts(state)
        pending = None
        if state.get("extensions") and state["extensions"][-1]["approval"] is None:
            record = state["extensions"][-1]
            coordinator._assert_extension_artifacts(record)
            item = record["proposal"]
            pending = {key: item[key] for key in ("number", "candidate", "used", "current_limits", "proposed_limits", "reason", "blocked_reason", "next_action", "definition_digest", "checkpoint")}
            pending["extension_hash"] = coordinator.extension_digest(state)
            pending['stale'] = item.get('checkpoint') != coordinator._extension_checkpoint(state) or not state.get('events') or state['events'][-1].get('event') != 'extension.proposed'
            if pending['stale']:
                pending['review_notice'] = 'This proposal predates a changed evidence checkpoint and cannot be approved. Its original history is preserved; no automatic rebase or approval has occurred.'
        result["activity"] = project_activity(coordinator.directory, state, live=active)
        if job_active and (self._job or {}).get('action', '').startswith('dependencies-'):
            result['activity']['current'].update(role='host_dependencies', status='running', live=True,
                label='Preparing exact dependency review' if self._job['action'] == 'dependencies-prepare' else 'Verifying the reviewed dependency transaction', started_at=self._job['started_at'])
            result['activity']['notice'] = 'This is a fixed host operation, not a model call. No role budget is reset; diagnostics are saved when the bounded process finishes.'
        result["verification_task"] = host_brief
        if host_brief.get("status") == "running":
            progress = host_brief.get("progress") or {}
            result["activity"]["current"].update(label=progress.get("label") or "Host verification is running", status="waiting" if progress.get("status") == "action_required" else "running", live=True)
            result["activity"]["notice"] = progress.get("instructions") or progress.get("instruction") or "Verification is collecting host evidence."
            result["activity"]["current"].update(role="host_verification", started_at=result["verification_task"].get("started_at"))
        elif result["verification_task"].get("configured") and state["status"] == "blocked" and (state.get("blocked_kind") == "prerequisite" or result['verification_task'].get('evidence_only')):
            check = result["verification_task"]
            if check.get("can_continue") or check.get("can_run"):
                result["activity"]["current"].update(label="Verification passed; continue to QA" if check.get("can_continue") else "Host verification needed", status="waiting", live=False, role="host_verification", started_at=None)
                result["activity"]["notice"] = "Use Continue to QA above to request the next independent review." if check.get("can_continue") else "Use Run verification above. The factory will explain the exact native-app actions and record the observations."
        if host_brief.get('status') == 'recorded' and host_brief.get('evidence_only'):
            result['activity']['current'].update(label='Evidence recorded; review QA capacity', status='waiting', live=False, role='host_verification', started_at=None)
            result['activity']['notice'] = host_brief.get('notice')
        elif host_brief.get('can_record') and host_brief.get('evidence_only'):
            result['activity']['current'].update(label='Verification passed; record evidence', status='waiting', live=False, role='host_verification', started_at=None)
            result['activity']['notice'] = 'Record the passed evidence without changing capacity or running QA. Another QA review requires a separately approved capacity decision.'
        elif needs and not active and host_brief.get('status') not in {'running', 'reserved'}:
            result['activity']['current'].update(label='QA needs observed verification before it can finish', status='waiting', live=False, role='qa', started_at=None)
            result['activity']['notice'] = 'Review the exact missing criteria and verification setup. More AI calls cannot supply observations; capacity and closure remain separate decisions.'
        if host_brief.get('status') == 'additional_required' and not active:
            result['activity']['current'].update(label='Saved evidence is valid; additional verification needed',
                status='waiting', live=False, role='host_verification', started_at=None)
            result['activity']['notice'] = host_brief['notice']
        elif qa_capacity_exhausted and not active:
            result['activity']['current'].update(label='Verification passed; record result and review QA capacity',
                status='waiting', live=False, role='host_verification', started_at=None)
            result['activity']['notice'] = 'Use Record result; review QA capacity. Another QA call requires a separately approved capacity decision.'
        result['verification'] = verification(state, active)
        result["verification_planning"] = VerificationPlanning(coordinator).view(state)
        planning_review = result['verification_planning']
        if state['status'] == 'awaiting_scope' and planning_review.get('enabled'):
            presentation['guidance']['consequence'] = 'Scope approval includes the exact planned checks and any manual prerequisites. It records no test evidence, grants no new helper or access, and does not increase the AI allowance.'
            if not planning_review['approval_allowed']:
                presentation.update(next_action='Change verification plan', current_activity='The proposed checks have unresolved or unsupported coverage. Building waits for a revised plan.')
                presentation['guidance'].update(state='Verification plan needs changes', owner='You', target='review',
                    action='Change verification plan', happened=presentation['current_activity'])

        result.update(scope={"brief": proposal.get("brief", ""), "scope": proposal.get("scope", ""),
                             "plan": proposal.get("implementation_plan", ""), "criteria": proposal.get("acceptance_criteria", []),
                             "prerequisites": proposal.get("execution_prerequisites", []),
                             "scope_hash": coordinator.scope_digest(state) if state["status"] == "awaiting_scope" else None},
                      candidate=state["expected_fingerprint"],
                      checks={"argv": state["definition"]["checks"], "network": state["definition"].get("check_network", "none"), "timeout_seconds": state["definition"]["timeout_seconds"]},
                      handoff={"engineer": state.get("reports", {}).get("engineer", {}).get("summary"),
                               "qa": state.get("reports", {}).get("qa", {}).get("summary"),
                               "checks": [{key: check.get(key) for key in ("argv", "returncode", "candidate", "network_mode", "guest_started")} for check in state.get("check_results", [])]},
                      extension=pending)
        recovery = result['qa_recovery']
        event = result['event_observations']
        if recovery['available'] and result['quiz_verification']['supported']:
            if not recovery.get('findings_current') and event.get('enabled') and event.get('receipt_hash'):
                recovery.update(stage='qa' if event.get('ready') else 'manual',
                                status='ready_for_qa' if event.get('ready') else 'manual_checks_pending',
                                reason=None if event.get('ready') else 'Technical checks are recorded. Complete the candidate-bound event observations before requesting QA.')
            recovery_label = {'capacity': 'Review repair allowance', 'repair': 'Review source repair',
                              'verification': 'Collect technical evidence', 'manual': 'Your event checks',
                              'qa': 'Ready for QA review'}.get(recovery.get('stage'), 'Review QA recovery')
            presentation['status_label'] = recovery_label
            presentation['guidance'].update(action='Resolve QA blockers', target='qa-recovery', owner='You',
                state=recovery_label, happened='The saved QA review separates source findings, machine checks and event observations.',
                consequence='Reviews use no AI. Capacity approval, source repair, local verification and independent QA remain separate actions.')
        result['qa_disposition'] = QADispositions(coordinator).view()
        result['planning_retry'] = PlanningRetry(coordinator).view()
        result['interruption_recovery'] = InterruptionRecovery(coordinator).view(active=job_active)
        from delivery.qa_evidence import review_readiness
        result['qa_review_readiness'] = review_readiness(coordinator, state) if not job_active else {'ready': False}
        if result['planning_retry']['available']:
            result['actions'].append('retry-planning')
        if automatic_active and automatic.get('status') in {'reserved', 'dispatching', 'running', 'pause_requested'}:
            if state.get('status') != 'running':
                result['activity']['current'].update(label=(automatic.get('journal') or {}).get('current_step') or 'Requested automatic continuation',
                    role='automatic_continuation', status='waiting' if automatic.get('status') in {'reserved', 'dispatching'} else 'running',
                    live=True, started_at=(automatic.get('journal') or {}).get('started_at'))
            result['activity']['notice'] = 'The explicitly requested sequence is active. The recorded operation finishes before a requested pause; no new decision is required yet.'
        from delivery.recovery import apply_recovery
        apply_recovery(result)
        if result.get('qa_review_readiness', {}).get('ready'):
            presentation['summary'] = result['recovery']['why']
            result['summary'] = result['recovery']['why']
        if result['check_prerequisites'].get('available') or result['gui_filter_verification'].get('supported'):
            presentation['summary'] = result['recovery']['why']
        return result

    def job(self) -> dict | None:
        with self._lock:
            return self._job.copy() if self._job else None

    def _automatic_service(self, project_id, run_id, *, coordinator=None, execute=False):
        work = coordinator or self.coordinator(project_id, run_id, execute=execute)
        def active():
            with self._lock:
                return bool(self._job and self._job.get('project_id') == project_id
                    and self._job.get('run_id') == run_id and self._job.get('action') == 'start-automatic-continuation'
                    and self._job.get('status') == 'running' and self._future and not self._future.done())
        return AutomaticContinuation(work, session=self.automation_session, active=active)

    def submit_automatic_continuation(self, project_id, run_id, body):
        action = body.get('action')
        fields = {
            'prepare-automatic-continuation': {'action', 'candidate'},
            'start-automatic-continuation': {'action', 'candidate', 'review_hash', 'actor', 'confirmed'},
            'pause-automatic-continuation': {'action', 'sequence_id', 'actor'},
        }
        if (action not in fields or set(body) != fields[action]
                or any(not isinstance(value, str) or not value.strip() or len(value.encode()) > 4000
                    for key, value in body.items() if key != 'confirmed')
                or ('confirmed' in body and body['confirmed'] is not True)):
            raise WorkError('Review the exact automatic-continuation request and name its operator.')
        if action == 'pause-automatic-continuation':
            # This cooperative request must remain responsive while the existing
            # coordinator holds its run lock for the current bounded operation.
            with self._lock:
                service = self._automatic_service(project_id, run_id)
                service.pause(body['sequence_id'], body['actor'])
                return self._job.copy()
        if self._preview_busy(project_id):
            raise WorkError('Stop the owned app preview before automatic continuation.')
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is running. Follow its progress first.')
            service = self._automatic_service(project_id, run_id, execute=action == 'start-automatic-continuation')
            if action == 'start-automatic-continuation':
                if service.work.executor is None:
                    raise WorkError('Choose an available AI execution route before automatic continuation.')
                service.reserve(body['candidate'], body['review_hash'], body['actor'], body['confirmed'])
            self._job = {'id': secrets.token_hex(8), 'project_id': project_id, 'run_id': run_id,
                'action': action, 'status': 'running', 'started_at': now(), 'error': None}
            job = self._job.copy()
            self._future = self._pool.submit(self._perform_automatic_continuation, service, body.copy(), job['id'])
            return job

    def _perform_automatic_continuation(self, service, body, job_id):
        error, outcome = None, None
        try:
            if body['action'] == 'prepare-automatic-continuation':
                service.prepare(body['candidate'])
                outcome = {'status': 'review_prepared', 'reason': 'Review the exact sequence before explicitly starting it.'}
            else:
                outcome = service.perform()
                if outcome.get('status') == 'failed':
                    error = outcome.get('reason')
        except (WorkError, OSError, ValueError, TypeError, KeyError) as failure:
            error = str(failure) if isinstance(failure, WorkError) else 'Automatic continuation stopped. Inspect the saved records; it will not replay.'
        except Exception:
            error = 'Automatic continuation stopped unexpectedly. Inspect the saved work; it will not replay.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now(), outcome=outcome)

    def submit_gui_filter_verification(self, project_id, run_id, body):
        action = body.get('action')
        fields = {
            'prepare-gui-filter-capacity': {'action', 'candidate', 'contract_hash'},
            'request-gui-filter-repair': {'action', 'candidate', 'contract_hash', 'actor'},
            'prepare-gui-filter-verification': {'action', 'candidate'},
            'register-gui-filter-verification': {'action', 'candidate', 'review_hash', 'actor', 'confirmed'},
        }
        if (action not in fields or set(body) != fields[action]
                or any(not isinstance(value, str) or not value.strip() or len(value.encode()) > 4000
                       for key, value in body.items() if key != 'confirmed')
                or ('confirmed' in body and body['confirmed'] is not True)):
            raise WorkError('Review the exact GUI-filter repair or verification and its named operator.')
        if self._preview_busy(project_id):
            raise WorkError('Stop the owned app preview before source repair or isolated verification.')
        coordinator = self.coordinator(project_id, run_id, execute=action == 'request-gui-filter-repair')
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is still running. Wait for its result.')
            self._job = {'id': secrets.token_hex(8), 'project_id': project_id, 'run_id': run_id,
                         'action': action, 'status': 'running', 'started_at': now(), 'error': None}
            job = self._job.copy()
            self._future = self._pool.submit(self._perform_gui_filter_verification, coordinator, body.copy(), job['id'])
        return job

    def _perform_gui_filter_verification(self, coordinator, body, job_id):
        error = None
        try:
            from delivery.gui_filter_verification import GuiFilterVerification
            service = GuiFilterVerification(coordinator)
            action, candidate = body['action'], body['candidate']
            if action == 'prepare-gui-filter-capacity':
                service.prepare_capacity(candidate, body['contract_hash'])
            elif action == 'request-gui-filter-repair':
                service.request_repair(candidate, body['contract_hash'], body['actor'])
            elif action == 'prepare-gui-filter-verification':
                service.prepare_verification(candidate)
            else:
                service.register_verification(candidate, body['review_hash'], body['actor'])
        except (WorkError, OSError, ValueError, TypeError, KeyError) as failure:
            error = str(failure) if isinstance(failure, WorkError) else 'The native GUI review changed. Inspect the current candidate before continuing.'
        except Exception:
            error = 'The native GUI action stopped unexpectedly. Inspect its saved review; it will not replay automatically.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now())

    def submit_check_prerequisites(self, project_id, run_id, body):
        action = body.get('action')
        fields = {
            'prepare-check-prerequisites': {'action', 'candidate'},
            'restore-check-prerequisites': {'action', 'candidate', 'review_hash', 'actor', 'confirmed'},
            'retry-prerequisite-checks': {'action', 'candidate', 'actor'},
        }
        if (action not in fields or set(body) != fields[action]
                or any(not isinstance(value, str) or not value.strip() or len(value.encode()) > 4000
                       for key, value in body.items() if key != 'confirmed')
                or ('confirmed' in body and body['confirmed'] is not True)):
            raise WorkError('Review the exact dependency recovery and explicitly confirm its effects.')
        if self._preview_busy(project_id):
            raise WorkError('Stop the owned app before restoring dependencies or retrying project checks.')
        coordinator = self.coordinator(project_id, run_id, execute=action == 'retry-prerequisite-checks')
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is still running. Wait for it to finish.')
            self._job = {'id': secrets.token_hex(8), 'project_id': project_id, 'run_id': run_id,
                         'action': action, 'status': 'running', 'started_at': now(), 'error': None}
            job = self._job.copy()
            self._future = self._pool.submit(self._perform_check_prerequisites, coordinator, body.copy(), job['id'])
        return job

    def _perform_check_prerequisites(self, coordinator, body, job_id):
        error = None
        try:
            from delivery.check_prerequisites import CheckPrerequisites
            service = CheckPrerequisites(coordinator)
            if body['action'] == 'prepare-check-prerequisites':
                service.review(body['candidate'])
            elif body['action'] == 'restore-check-prerequisites':
                service.restore(body['candidate'], body['review_hash'], body['actor'])
            else:
                result = service.retry(body['candidate'], body['actor'])
                if not result['passed']:
                    error = 'Project checks did not pass. Inspect the new results; no AI step or repair round was used.'
        except (WorkError, OSError, ValueError, TypeError, KeyError) as failure:
            error = str(failure) if isinstance(failure, WorkError) else 'Dependency recovery stopped. Inspect its saved review and result.'
        except Exception:
            error = 'Dependency recovery stopped unexpectedly. Inspect its recorded operation before retrying.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now())

    def submit_interruption_recovery(self, project_id, run_id, body):
        if (set(body) != {'action', 'review_hash', 'actor', 'reason', 'confirmed'}
                or body.get('confirmed') is not True
                or any(not isinstance(body.get(key), str) or not body[key].strip()
                       or len(body[key].encode()) > 2000 for key in ('review_hash', 'actor'))
                or not isinstance(body.get('reason'), str) or len(body['reason'].encode()) > 2000):
            raise WorkError('Review the exact interrupted attempt, name the operator and explicitly confirm recovery. A note is optional.')
        coordinator = self.coordinator(project_id, run_id)
        if self._preview_busy(project_id):
            raise WorkError('Stop the owned test preview before recovering interrupted work.')
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is still running. Wait for it to finish.')
            view = InterruptionRecovery(coordinator).view()
            if not view['can_recover'] or body['review_hash'] != view['review_hash']:
                raise WorkError(view.get('reason') or 'The interruption review changed. Refresh and review it again.')
            self._job = {'id': secrets.token_hex(8), 'project_id': project_id, 'run_id': run_id,
                         'action': body['action'], 'status': 'running', 'started_at': now(), 'error': None}
            job = self._job.copy()
            self._future = self._pool.submit(self._perform_interruption_recovery, coordinator, body.copy(), job['id'])
            return job

    def _perform_interruption_recovery(self, coordinator, body, job_id):
        try:
            InterruptionRecovery(coordinator).recover(body['review_hash'], body['actor'], body['reason'], body['confirmed'])
            error = None
        except (WorkError, OSError, ValueError, TypeError, KeyError) as failure:
            error = str(failure) if isinstance(failure, WorkError) else 'Recovery could not confirm the stopped attempt. Nothing was replayed.'
        except Exception:
            error = 'Recovery stopped unexpectedly. Inspect the saved attempt; no AI request was started.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now())

    def submit_planning_retry(self, project_id, run_id, body):
        if (set(body) != {'action', 'candidate', 'attempt', 'review_hash', 'actor'}
                or type(body.get('attempt')) is not int
                or any(not isinstance(body.get(key), str) or not body[key].strip() or len(body[key].encode()) > 4000
                       for key in ('candidate', 'review_hash', 'actor'))):
            raise WorkError('Review the exact candidate, failed planning attempt, review hash and named operator.')
        coordinator = self.coordinator(project_id, run_id, execute=True)
        view = PlanningRetry(coordinator).view()
        if (not view['available'] or body['candidate'] != view['candidate']
                or body['attempt'] != view['attempt'] or body['review_hash'] != view['review_hash']):
            raise WorkError(view.get('reason') or 'This planning retry is no longer available. Review it again.')
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is still running.')
            self._job = {'id': secrets.token_hex(8), 'project_id': project_id, 'run_id': run_id,
                         'action': body['action'], 'status': 'running', 'started_at': now(), 'error': None}
            job = self._job.copy()
            self._future = self._pool.submit(self._perform_planning_retry, coordinator, body.copy(), job['id'])
        return job

    def _perform_planning_retry(self, coordinator, body, job_id):
        try:
            PlanningRetry(coordinator).request(body['candidate'], body['attempt'], body['review_hash'], body['actor'])
            error = None
        except (WorkError, OSError, ValueError, TypeError, KeyError) as exc:
            error = str(exc) if isinstance(exc, WorkError) else 'The planning retry could not be completed safely.'
        except Exception:
            error = 'Unexpected planning retry error. Inspect the saved attempt before requesting another call.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now())

    def submit_qa_disposition(self, project_id, run_id, body):
        action = body.get('action')
        fields = {'prepare-qa-disposition': {'action', 'candidate', 'reasons'},
                  'approve-qa-disposition': {'action', 'candidate', 'review_hash', 'actor'},
                  'prepare-qa-disposition-capacity': {'action', 'candidate', 'qa_hash'}}
        if action not in fields or set(body) != fields[action]:
            raise WorkError('Unknown finding-review action or unsupported fields.')
        for key, value in body.items():
            if key == 'reasons':
                if (not isinstance(value, dict) or not 1 <= len(value) <= 10
                        or any(not isinstance(k, str) or not isinstance(v, str) or not v.strip()
                               or len(v) > 2000 or '\0' in v for k, v in value.items())):
                    raise WorkError('Supply one bounded technical reason for every exact low finding.')
            elif not isinstance(value, str) or not value.strip() or len(value.encode()) > 4000:
                raise WorkError('Finding-review fields must be bounded nonempty strings.')
        coordinator = self.coordinator(project_id, run_id)
        view = QADispositions(coordinator).view()
        allowed = {'prepare-qa-disposition': 'can_prepare', 'approve-qa-disposition': 'can_approve',
                   'prepare-qa-disposition-capacity': 'can_prepare_capacity'}
        if not view[allowed[action]] or body['candidate'] != view['candidate']:
            raise WorkError(view.get('reason') or 'Finding review is not available for this candidate.')
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is still running.')
            self._job = {'id': secrets.token_hex(8), 'project_id': project_id, 'run_id': run_id,
                         'action': action, 'status': 'running', 'started_at': now(), 'error': None}
            job = self._job.copy()
            self._future = self._pool.submit(self._perform_qa_disposition, coordinator, body.copy(), job['id'])
        return job

    def _perform_qa_disposition(self, coordinator, body, job_id):
        try:
            review = QADispositions(coordinator)
            if body['action'] == 'prepare-qa-disposition':
                review.review(body['reasons'], candidate=body['candidate'])
            elif body['action'] == 'prepare-qa-disposition-capacity':
                review.prepare_capacity(body['qa_hash'], body['candidate'])
            else:
                review.approve(body['review_hash'], body['candidate'], body['actor'])
            error = None
        except (WorkError, OSError, ValueError, TypeError, KeyError) as exc:
            error = str(exc) if isinstance(exc, WorkError) else 'The finding review could not be completed safely.'
        except Exception:
            error = 'Unexpected finding-review error; saved approvals were not replayed.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now())

    def submit_selected_low(self, project_id, run_id, body):
        action = body.get('action')
        fields = {'prepare-selected-low-review': {'action', 'candidate', 'finding_indices'},
                  'prepare-selected-low-capacity': {'action', 'candidate', 'repair_hash'},
                  'request-selected-low-repair': {'action', 'candidate', 'repair_hash', 'actor'}}
        if (action not in fields or set(body) != fields[action]
                or any(not isinstance(value, str) or not value.strip() or len(value.encode()) > 4000
                       for key, value in body.items() if key != 'finding_indices')
                or ('finding_indices' in body and (not isinstance(body['finding_indices'], list)
                    or not 1 <= len(body['finding_indices']) <= 64
                    or any(type(index) is not int or index < 0 for index in body['finding_indices'])))):
            raise WorkError('Unknown selected-finding action or unsupported fields.')
        if self._preview_busy(project_id):
            raise WorkError('Stop the owned app before preparing or requesting a source correction.')
        coordinator = self.coordinator(project_id, run_id, execute=action == 'request-selected-low-repair')
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is still running. Wait for it to finish.')
            self._job = {'id': secrets.token_hex(8), 'project_id': project_id, 'run_id': run_id,
                         'action': action, 'status': 'running', 'started_at': now(), 'error': None}
            job = self._job.copy()
            self._future = self._pool.submit(self._perform_selected_low, coordinator, body.copy(), job['id'])
            return job

    def _perform_selected_low(self, coordinator, body, job_id):
        error = None
        try:
            from delivery.selected_low_repairs import SelectedLowRepairs
            review = SelectedLowRepairs(coordinator)
            if body['action'] == 'prepare-selected-low-review':
                review.prepare(body['candidate'], body['finding_indices'])
            elif body['action'] == 'prepare-selected-low-capacity':
                review.prepare_capacity(body['repair_hash'], body['candidate'])
            else:
                review.request(body['repair_hash'], body['candidate'], body['actor'])
        except (WorkError, OSError, ValueError, TypeError, KeyError) as failure:
            error = str(failure) if isinstance(failure, WorkError) else 'The selected-finding action stopped. Review its current exact candidate and saved review.'
        except Exception:
            error = 'The selected-finding action stopped unexpectedly. Inspect its saved review before retrying.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now())

    def submit_project_checks(self, project_id, run_id, body):
        if (set(body) != {'action', 'candidate', 'actor'}
                or any(not isinstance(body[key], str) or not body[key].strip() or len(body[key]) > 120
                       for key in ('candidate', 'actor'))):
            raise WorkError('Supply only the current candidate and named operator for frozen checks.')
        if self._preview_busy(project_id):
            raise WorkError('Stop the owned test app before rerunning project checks.')
        coordinator = self.coordinator(project_id, run_id, execute=True)
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is still running.')
            self._job = {'id': secrets.token_hex(8), 'project_id': project_id, 'run_id': run_id,
                         'action': body['action'], 'status': 'running', 'started_at': now(), 'error': None}
            job = self._job.copy()
            self._future = self._pool.submit(self._perform_project_checks, coordinator, body.copy(), job['id'])
            return job

    def _perform_project_checks(self, coordinator, body, job_id):
        error = None
        try:
            from delivery.project_checks import ProjectChecks
            result = ProjectChecks(coordinator).run(body['candidate'], body['actor'])
            if not result['passed']:
                error = 'Project checks did not pass. Inspect the saved results; QA remains paused.'
        except (WorkError, OSError, ValueError, TypeError, KeyError) as failure:
            error = str(failure)
        except Exception:
            error = 'Project checks stopped unexpectedly. Inspect the saved checkpoint before retrying.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now())

    def submit_guided_verification(self, project_id, run_id, body):
        action = body.get('action')
        fields = {'save-test-draft': {'action', 'candidate', 'draft'},
                  'finish-testing': {'action', 'candidate', 'draft_hash'}}
        if (action not in fields or set(body) != fields[action]
                or not isinstance(body.get('candidate'), str)
                or (action == 'finish-testing' and (not isinstance(body.get('draft_hash'), str) or len(body['draft_hash']) != 64))):
            raise WorkError('Unknown guided testing action or unsupported fields.')
        from delivery.guided_verification import clean_draft
        if action == 'save-test-draft':
            clean_draft(body['draft'])
        if self.previews is None:
            raise WorkError('Managed previews are unavailable in this dashboard.')
        coordinator = self.coordinator(project_id, run_id, execute=False)
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is still running. Wait for it to finish.')
            self._job = {'id': secrets.token_hex(8), 'project_id': project_id, 'run_id': run_id,
                         'action': action, 'status': 'running', 'started_at': now(), 'error': None}
            job = self._job.copy()
            self._future = self._pool.submit(self._perform_guided_verification, coordinator, project_id, body.copy(), job['id'])
            return job

    def _perform_guided_verification(self, coordinator, project_id, body, job_id):
        error = None
        try:
            from delivery.guided_verification import GuidedVerification
            guided = GuidedVerification(coordinator, self.previews, project_id)
            if body['action'] == 'save-test-draft':
                guided.save_draft(body['candidate'], body['draft'])
            else:
                guided.finish(body['candidate'], body['draft_hash'])
        except (WorkError, OSError, ValueError, TypeError, KeyError) as failure:
            error = str(failure) if isinstance(failure, WorkError) else 'Guided testing did not finish. Your saved notes remain available; review the current version and capture before retrying.'
        except Exception:
            error = 'Guided testing stopped unexpectedly. Your saved notes remain available; no AI or acceptance action was started.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now())

    def submit_review_preview(self, project_id, run_id, body):
        fields = {'review-preview-start': {'action', 'candidate'},
                  'review-preview-stop': {'action', 'candidate'},
                  'review-preview-restart': {'action', 'candidate'},
                  'prepare-phone-preview': {'action', 'candidate', 'address'},
                  'enable-phone-preview': {'action', 'candidate', 'review_hash', 'actor', 'confirmed'},
                  'disable-phone-preview': {'action', 'candidate'}}
        action = body.get('action')
        if (action not in fields or set(body) != fields[action]
                or any(not isinstance(value, str) or not value.strip() or len(value.encode()) > 4000
                       for key, value in body.items() if key != 'confirmed')
                or ('confirmed' in body and body['confirmed'] is not True)):
            raise WorkError('Unknown review preview action or unsupported fields.')
        if self.previews is None:
            raise WorkError('Managed previews are unavailable in this dashboard.')
        coordinator = self.coordinator(project_id, run_id, execute=False)
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is still running. Wait for it to finish.')
            self._job = {'id': secrets.token_hex(8), 'project_id': project_id, 'run_id': run_id,
                         'action': action, 'status': 'running', 'started_at': now(), 'error': None}
            job = self._job.copy()
            self._future = self._pool.submit(self._perform_review_preview, coordinator, project_id, body.copy(), job['id'])
            return job

    def _perform_review_preview(self, coordinator, project_id, body, job_id):
        error = None
        try:
            from delivery.review_preview import ReviewPreview
            preview = ReviewPreview(coordinator, self.previews, project_id)
            action, candidate = body['action'], body['candidate']
            if action == 'review-preview-start':
                preview.start(candidate)
            elif action == 'review-preview-stop':
                preview.stop(candidate)
            elif action == 'review-preview-restart':
                preview.restart(candidate)
            elif action == 'prepare-phone-preview':
                preview.prepare_phone(candidate, body['address'])
            elif action == 'enable-phone-preview':
                preview.enable_phone(candidate, body['review_hash'], body['actor'], body['confirmed'])
            else:
                preview.disable_phone(candidate)
        except (WorkError, OSError, ValueError, TypeError, KeyError) as failure:
            error = str(failure) if isinstance(failure, WorkError) else 'The review preview did not complete. Inspect its local status before retrying.'
        except Exception:
            error = 'Review preview stopped unexpectedly. No evidence or acceptance was recorded.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now())

    def submit(self, project_id: str, run_id: str, body: dict) -> dict:
        if body.get('action') == 'recover-interrupted':
            return self.submit_interruption_recovery(project_id, run_id, body)
        if body.get('action') in {'prepare-automatic-continuation', 'start-automatic-continuation', 'pause-automatic-continuation'}:
            return self.submit_automatic_continuation(project_id, run_id, body)
        if body.get('action') in {'prepare-gui-filter-capacity', 'request-gui-filter-repair', 'prepare-gui-filter-verification', 'register-gui-filter-verification'}:
            return self.submit_gui_filter_verification(project_id, run_id, body)
        if body.get('action') in {'prepare-check-prerequisites', 'restore-check-prerequisites', 'retry-prerequisite-checks'}:
            return self.submit_check_prerequisites(project_id, run_id, body)
        if body.get('action') in {'review-software-completion', 'approve-software-completion', 'review-checks-retest', 'run-checks-retest'}:
            return self.submit_software_completion(project_id, run_id, body)
        if body.get('action') == 'refresh-project-checks':
            return self.submit_project_checks(project_id, run_id, body)
        if body.get('action') == 'retry-planning':
            return self.submit_planning_retry(project_id, run_id, body)
        if body.get('action') in {'prepare-qa-disposition', 'approve-qa-disposition', 'prepare-qa-disposition-capacity'}:
            return self.submit_qa_disposition(project_id, run_id, body)
        if body.get('action') in {'prepare-selected-low-review', 'prepare-selected-low-capacity', 'request-selected-low-repair'}:
            return self.submit_selected_low(project_id, run_id, body)
        if body.get('action') in {'save-test-draft', 'finish-testing'}:
            return self.submit_guided_verification(project_id, run_id, body)
        if body.get('action') in {'review-preview-start', 'review-preview-stop', 'review-preview-restart',
                                 'prepare-phone-preview', 'enable-phone-preview', 'disable-phone-preview'}:
            return self.submit_review_preview(project_id, run_id, body)
        if body.get('action') in {'collect-pr-feedback', 'seed-pr-feedback', 'review-pr-fix', 'publish-pr-fix', 'reconcile-pr-fix'}:
            return self.submit_pr_feedback(project_id, run_id, body)
        if body.get('action') in {'review-github-setup', 'execute-github-setup', 'reconcile-github-setup', 'close-github-setup',
                'review-pr-merge', 'execute-pr-merge', 'reconcile-pr-merge'}:
            return self.submit_github_completion(project_id, run_id, body)
        if body.get('action') == 'check-pr-readiness':
            return self.submit_pr_readiness(project_id, run_id, body)
        if body.get('action') in {'close-unaccepted', 'retire', 'create-follow-up'}:
            return self.submit_closure(project_id, run_id, body)
        if body.get('action') in {'dependencies-prepare', 'dependencies-install', 'dependencies-record', 'dependencies-recover'}:
            return self.submit_dependencies(project_id, run_id, body)
        if body.get('action') in {'check-github-sync', 'review-github-sync', 'update-github-sync', 'reconcile-github-sync'}:
            return self.submit_github_sync(project_id, run_id, body)
        if body.get('action') in {'review-github', 'publish-github', 'reconcile-github'}:
            return self.submit_github(project_id, run_id, body)
        if body.get('action') in {'preview-start', 'preview-stop', 'preview-restart', 'review-commit', 'create-commit'}:
            return self.submit_handoff(project_id, run_id, body)
        if body.get('action') == 'review-quiz-failure':
            return self.submit_quiz_failure(project_id, run_id, body)
        if body.get('action') == 'prepare-quiz-verification':
            return self.submit_quiz_verification(project_id, run_id, body)
        if body.get('action') == 'record-event-observation':
            return self.submit_event_observation(project_id, run_id, body)
        if self._preview_busy(project_id):
            raise WorkError('Stop this project preview before starting or changing coordinator work.')
        if body.get('action') in {'prepare-browser', 'rebind-browser', 'run-browser', 'review-browser-failure'}:
            return self.submit_browser(project_id, run_id, body)
        if body.get("action") in {"verify", "verification-step", "continue-verified", "record-verification"}:
            return self.submit_verification(project_id, run_id, body)
        allowed_fields = {
            "approve": {"action", "scope_hash", "actor"}, "accept": {"action", "candidate", "actor"},
            "revise-scope": {"action", "scope_hash", "actor", "feedback"},
            "request-qa-corrections": {"action", "qa_hash", "candidate", "actor"},
            "prepare-qa-capacity": {"action", "qa_hash", "candidate"},
            "approve-extension": {"action", "extension_hash", "actor"},
            "resume": {"action", "unblock_reason"}, "extend": {"action", "max_invocations", "fix_limit", "reason"}}
        action = body.get("action")
        if action not in allowed_fields or set(body) - allowed_fields[action]:
            raise WorkError("Unknown action or unsupported action fields.")
        required = allowed_fields[action] - ({"unblock_reason"} if action == "resume" else set())
        if not required <= set(body):
            raise WorkError("Required action fields are missing.")
        for key, value in body.items():
            if key in {"max_invocations", "fix_limit"}:
                if type(value) is not int:
                    raise WorkError("Extension limits must be whole numbers.")
            elif not isinstance(value, str) or len(value.encode()) > 10_000 or (key != "unblock_reason" and not value.strip()):
                raise WorkError("Action fields must be nonempty bounded strings.")
        coordinator = self.coordinator(project_id, run_id,
                                       execute=action in {'approve', 'resume', 'revise-scope', 'request-qa-corrections'})
        state = coordinator.load()
        if action != 'prepare-qa-capacity' and action not in self.allowed_actions(state):
            raise WorkError("That action is not available for the current saved state. Refresh and review it again.")
        if action == 'prepare-qa-capacity':
            review, _ = QARecovery(coordinator)._capacity_basis(state)
            if body['qa_hash'] != review['qa_hash'] or body['candidate'] != review['candidate']:
                raise WorkError('QA recovery changed. Review the current exact candidate and findings.')
        if action in {"approve", "resume", "revise-scope", "request-qa-corrections"} and coordinator.executor is None:
            raise WorkError("No execution adapter is configured for this dashboard.")
        if action == "resume" and state.get("blocked_kind") in {"prerequisite", "handoff"} and not body.get("unblock_reason", "").strip():
            raise WorkError("Explain which prerequisite was resolved before resuming.")
        if action == "resume" and state.get("blocked_kind") == "prerequisite" and HostVerification(coordinator).required:
            raise WorkError("Use Run verification and Continue to QA for this configured prerequisite.")
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError("Another dashboard action is still running. Wait for it to finish.")
            self._job = {"id": secrets.token_hex(8), "project_id": project_id, "run_id": run_id,
                         "action": action, "status": "running", "started_at": now(), "error": None}
            job = self._job.copy()
            self._future = self._pool.submit(self._perform, coordinator, body.copy(), job["id"])
            return job

    def submit_browser(self, project_id: str, run_id: str, body: dict) -> dict:
        action = body.get('action')
        fields = {'prepare-browser': {'action'}, 'rebind-browser': {'action', 'plan_hash', 'candidate'},
                  'run-browser': {'action', 'plan_hash', 'candidate', 'actor'},
                  'review-browser-failure': {'action', 'plan_hash', 'candidate', 'actor', 'failure_hash'}}
        if action not in fields or set(body) != fields[action] or any(not isinstance(value, str) or not value.strip() or len(value) > 4000 for value in body.values()):
            raise WorkError('Browser-check action fields are missing or unsupported.')
        coordinator = self.coordinator(project_id, run_id, execute=action in {'prepare-browser', 'review-browser-failure'})
        browser = BrowserVerification(coordinator, self.browser_recipe_factory)
        if not browser.eligible() or self.browser_recipe_factory is None:
            raise WorkError('Browser verification is available only for the supported local-web workflow.')
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is still running. Wait for it to finish.')
            if action == 'rebind-browser':
                browser.rebind(body['plan_hash'], body['candidate'])
                return {'id': secrets.token_hex(8), 'project_id': project_id, 'run_id': run_id, 'action': action,
                        'status': 'completed', 'started_at': now(), 'finished_at': now(), 'error': None}
            if action in {'prepare-browser', 'run-browser'} and not toolkit_status()['available']:
                raise WorkError('The managed browser toolkit is missing. Run ./start to install it before requesting browser checks.')
            if action in {'prepare-browser', 'review-browser-failure'} and coordinator.executor is None:
                raise WorkError('No model harness is configured for this browser-check decision.')
            host = None
            if action == 'run-browser':
                review = browser.register(body['plan_hash'], body['candidate'], body['actor'])
                host = HostVerification(coordinator)
                host.reserve(review['recipe_hash'], body['candidate'], body['actor'])
            self._job = {'id': secrets.token_hex(8), 'project_id': project_id, 'run_id': run_id,
                         'action': 'verify' if action == 'run-browser' else action, 'status': 'running', 'started_at': now(), 'error': None}
            job = self._job.copy()
            if host:
                self._future = self._pool.submit(self._perform_verification, host, {'action': 'verify'}, job['id'])
            else:
                self._future = self._pool.submit(self._perform_browser, browser, body.copy(), job['id'])
            return job

    def _perform_browser(self, browser, body, job_id):
        error = None
        try:
            if body['action'] == 'prepare-browser':
                result = browser.prepare(browser.work.executor)
                if result.get('status') != 'review':
                    error = result.get('error') or 'Browser checks need inspection before continuing.'
            else:
                browser.review_failure(body['plan_hash'], body['candidate'], body['actor'], body['failure_hash'])
        except (WorkError, OSError, ValueError, TypeError, KeyError) as exc:
            error = str(exc) if isinstance(exc, WorkError) else 'Browser-check preparation stopped. Inspect the saved state.'
        except Exception:
            error = 'Browser-check preparation stopped unexpectedly. It is not replayed automatically.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now())

    def submit_quiz_failure(self, project_id, run_id, body):
        required = {'action', 'failure_hash', 'candidate', 'actor'}
        if (set(body) != required
                or any(not isinstance(value, str) or not value.strip() or len(value.encode()) > 4000 for value in body.values())):
            raise WorkError('Supply only the current failed-check hash, candidate and operator.')
        from delivery.quiz_failures import QuizFailures
        coordinator = self.coordinator(project_id, run_id, execute=True)
        if coordinator.executor is None:
            raise WorkError('No saved QA execution adapter is configured.')
        current = QuizFailures(coordinator).view()
        if (not current['can_review'] or current['failure_hash'] != body['failure_hash']
                or current['candidate'] != body['candidate']):
            raise WorkError(current.get('reason') or 'The failed checks changed; review their current observations.')
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is still running. Wait for it to finish.')
            self._job = {'id': secrets.token_hex(8), 'project_id': project_id, 'run_id': run_id,
                         'action': body['action'], 'status': 'running', 'started_at': now(), 'error': None}
            job = self._job.copy()
            self._future = self._pool.submit(self._perform_quiz_failure, coordinator, body.copy(), job['id'])
            return job

    def _perform_quiz_failure(self, coordinator, body, job_id):
        error = None
        try:
            from delivery.quiz_failures import QuizFailures
            QuizFailures(coordinator).review(body['failure_hash'], body['candidate'], body['actor'])
        except (WorkError, OSError, ValueError, TypeError, KeyError) as failure:
            error = str(failure) if isinstance(failure, WorkError) else 'Failed-check review stopped. Inspect the saved state; no result was accepted.'
        except Exception:
            error = 'Failed-check review stopped unexpectedly; it will not be replayed automatically.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now())

    def submit_quiz_verification(self, project_id, run_id, body):
        if (set(body) != {'action', 'candidate', 'actor'}
                or any(not isinstance(value, str) or not value.strip() or len(value.encode()) > 4000 for value in body.values())):
            raise WorkError('Supply only the current candidate and operator for local quiz-check setup.')
        coordinator = self.coordinator(project_id, run_id, execute=False)
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is still running. Wait for it to finish.')
            self._job = {'id': secrets.token_hex(8), 'project_id': project_id, 'run_id': run_id,
                         'action': body['action'], 'status': 'running', 'started_at': now(), 'error': None}
            job = self._job.copy()
            self._future = self._pool.submit(self._perform_quiz_verification, coordinator, body.copy(), job['id'])
            return job

    def _perform_quiz_verification(self, coordinator, body, job_id):
        error = None
        try:
            from delivery.quiz_verification import QuizVerification
            QuizVerification(coordinator).prepare(body['candidate'], body['actor'])
        except (WorkError, OSError, ValueError, TypeError, KeyError) as failure:
            error = str(failure) if isinstance(failure, WorkError) else 'The local check setup was not prepared. Review the current candidate.'
        except Exception:
            error = 'Local check setup stopped unexpectedly; no QA or acceptance was recorded.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now())

    def submit_software_completion(self, project_id, run_id, body):
        from delivery.software_completion import SoftwareCompletion
        from delivery.checks_history import ChecksHistory
        action = body.get('action')
        fields = {
            'review-software-completion': {'action', 'candidate', 'actor'},
            'approve-software-completion': {'action', 'candidate', 'actor', 'review_hash'},
            'review-checks-retest': {'action', 'candidate', 'actor', 'check_id'},
            'run-checks-retest': {'action', 'candidate', 'actor', 'check_id', 'review_hash'},
        }
        expected = fields.get(action, set())
        if action == 'run-checks-retest' and body.get('check_id') == 'event-projector':
            expected = expected | {'observation'}
        if (not expected or set(body) != expected or any(not isinstance(v, str) or not v.strip() or len(v) > 120
                for k, v in body.items() if k != 'observation')):
            raise WorkError('Supply only exact supported software completion or retest fields.')
        coordinator = self.coordinator(project_id, run_id, execute=action == 'run-checks-retest' and body.get('check_id') == 'technical')
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is still running.')
            completion = SoftwareCompletion(coordinator)
            checks = ChecksHistory(coordinator, self.previews, project_id)
            if action == 'review-software-completion':
                return {'review': completion.review(body['candidate'], body['actor'])}
            if action == 'approve-software-completion':
                return completion.approve(body['review_hash'], body['candidate'], body['actor'])
            if action == 'review-checks-retest':
                return {'review': checks.review(body['candidate'], body['check_id'], body['actor'])}
            checks.reserve(body['review_hash'], body['candidate'], body['check_id'], body['actor'], body.get('observation'))
            self._job = {'id': secrets.token_hex(8), 'project_id': project_id, 'run_id': run_id,
                         'action': action, 'status': 'running', 'started_at': now(), 'error': None}
            job = self._job.copy()
            self._future = self._pool.submit(self._perform_checks_retest, checks, body['review_hash'], job['id'])
            return job

    def _perform_checks_retest(self, checks, review_hash, job_id):
        error = None
        try:
            result = checks.perform(review_hash)
            if result.get('status') != 'passed':
                error = result.get('error') or 'Retest failed. Inspect its saved evidence.'
        except (WorkError, OSError, ValueError, TypeError, KeyError) as failure:
            error = str(failure)
        except Exception:
            error = 'Retest interrupted. Inspect retained evidence; no acceptance changed.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now())

    def submit_event_observation(self, project_id, run_id, body):
        required = {'action', 'candidate', 'receipt_hash', 'check_id', 'actor',
                    'environment_url', 'observation', 'evidence_reference', 'observed'}
        if (set(body) != required or type(body.get('observed')) is not bool
                or any(not isinstance(value, str) or len(value.encode()) > 4000
                       or (not value.strip() and key != 'evidence_reference')
                       for key, value in body.items() if key != 'observed')):
            raise WorkError('Supply the exact bounded event-observation fields and an explicit observed flag.')
        coordinator = self.coordinator(project_id, run_id, execute=False)
        with self._lock:
            if self._future is not None and not self._future.done():
                raise WorkError('Another dashboard action is still running. Wait for it to finish.')
            self._job = {'id': secrets.token_hex(8), 'project_id': project_id, 'run_id': run_id,
                         'action': body['action'], 'status': 'running', 'started_at': now(), 'error': None}
            job = self._job.copy()
            self._future = self._pool.submit(self._perform_event_observation, coordinator, body.copy(), job['id'])
            return job

    def _perform_event_observation(self, coordinator, body, job_id):
        error = None
        try:
            from delivery.event_observations import EventObservations
            EventObservations(coordinator).record(**{key: value for key, value in body.items() if key != 'action'})
        except (WorkError, OSError, ValueError, TypeError, KeyError) as failure:
            error = str(failure) if isinstance(failure, WorkError) else 'The observation was not recorded. Review its current candidate and evidence.'
        except Exception:
            error = 'Observation recording stopped unexpectedly; no QA or acceptance was recorded.'
        with self._lock:
            if self._job and self._job['id'] == job_id:
                self._job.update(status='failed' if error else 'completed', error=error, finished_at=now())

    def submit_verification(self, project_id: str, run_id: str, body: dict) -> dict:
        action = body.get("action")
        fields = {"verify": {"action", "recipe_hash", "candidate", "actor"},
                  "verification-step": {"action", "attempt_id", "step", "operation"},
                  "continue-verified": {"action", "receipt_hash"},
                  "record-verification": {"action", "receipt_hash", "candidate", "actor"}}
        if set(body) != fields[action] or any(not isinstance(value, str) or len(value) > 4000 or
                (not value.strip() and not (key == "step" and body.get("operation") == "cancel")) for key, value in body.items()):
            raise WorkError("Verification action fields are missing or unsupported.")
        coordinator = self.coordinator(project_id, run_id, execute=False)
        host = HostVerification(coordinator, active=lambda: bool(self._job and self._job.get("project_id") == project_id and self._job.get("run_id") == run_id and self._job.get("action") == "verify" and self._future and not self._future.done()))
        with self._lock:
            running = self._future is not None and not self._future.done()
            if action == "verification-step":
                if running and (not self._job or self._job.get("project_id") != project_id or self._job.get("run_id") != run_id or self._job.get("action") != "verify"):
                    raise WorkError("Another dashboard action is running; its verification controls are separate.")
                current = host.view()
                if current.get("status") != "running" or current.get("attempt_id") != body["attempt_id"]:
                    raise WorkError("No matching verification process is active.")
                host.step(body["attempt_id"], body["step"], body["operation"])
                return self._job.copy() if running else {"id": body["attempt_id"], "project_id": project_id, "run_id": run_id,
                                                        "action": "verify", "status": "running", "started_at": current.get("started_at"),
                                                        "error": None, "external": True}
            if running:
                raise WorkError("Another dashboard action is running. Wait for it to finish.")
            if action == "verify":
                host.reserve(body["recipe_hash"], body["candidate"], body["actor"])
            elif action == 'record-verification':
                current = host.view()
                if not current.get('can_record') or current.get('receipt_hash') != body['receipt_hash'] or current.get('candidate') != body['candidate']:
                    raise WorkError('Review the exact passed evidence and candidate before recording it; no QA will run.')
            else:
                state = coordinator.load()
                coordinator._assert_source(state)
                if host.evidence_only(state):
                    raise WorkError('Record evidence first. QA remains paused until a separately reviewed capacity decision.')
                current = host.view()
                if current.get('can_continue') is not True or current.get('receipt_hash') != body['receipt_hash']:
                    raise WorkError('Saved evidence does not resolve the current prerequisite. Review the missing verification before requesting QA.')
                host.receipt(state, body["receipt_hash"])
                coordinator.executor = self.coordinator(project_id, run_id, execute=True).executor
                if coordinator.executor is None:
                    raise WorkError("No execution adapter is configured for QA continuation.")
            self._job = {"id": secrets.token_hex(8), "project_id": project_id, "run_id": run_id,
                         "action": action, "status": "running", "started_at": now(), "error": None}
            job = self._job.copy()
            self._future = self._pool.submit(self._perform_verification, host, body.copy(), job["id"])
            return job

    def _perform_verification(self, host, body, job_id):
        error = None
        try:
            if body["action"] == "verify":
                result = host.perform()
                if result.get("status") != "passed":
                    error = result.get("error") or (result.get("report") or {}).get("summary") or "Verification requires attention. Read the recorded instructions."
            elif body['action'] == 'record-verification':
                host.record(body['receipt_hash'], body['candidate'], body['actor'])
            else:
                host.work.resume(verification_receipt=body["receipt_hash"])
        except (WorkError, OSError, ValueError, TypeError, KeyError) as exc:
            error = str(exc) if isinstance(exc, WorkError) else "Verification stopped. Inspect its saved evidence before retrying."
        except Exception:
            error = "Verification stopped unexpectedly; unfinished work is not replayed automatically."
        with self._lock:
            if self._job and self._job["id"] == job_id:
                self._job.update(status="failed" if error else "completed", error=error, finished_at=now())

    def _perform(self, coordinator: Coordinator, body: dict, job_id: str) -> None:
        error, outcome = None, None
        try:
            action = body["action"]
            if action == "approve":
                coordinator.approve(body["scope_hash"], body["actor"])
            elif action == "revise-scope":
                coordinator.revise_scope(body["scope_hash"], body["actor"], body["feedback"])
            elif action == "request-qa-corrections":
                QACorrections(coordinator).request(body["qa_hash"], body["candidate"], body["actor"])
            elif action == 'prepare-qa-capacity':
                QARecovery(coordinator).prepare_capacity(body['qa_hash'], body['candidate'])
            elif action == "accept":
                coordinator.accept(body["candidate"], body["actor"])
            elif action == "approve-extension":
                coordinator.approve_extension(body["extension_hash"], body["actor"])
            elif action == "extend":
                coordinator.extend(max_invocations=body["max_invocations"], fix_limit=body["fix_limit"], reason=body["reason"])
            else:
                coordinator.resume(body.get("unblock_reason"))
        except (WorkError, OSError, ValueError, TypeError) as exc:
            error = str(exc)
        except Exception:
            error = "The action could not finish. Inspect the saved coordinator state with the CLI."
        if error is None:
            try:
                saved = coordinator.load()
                from delivery.verification_needs import current_qa_evidence_gap
                outcome = {'status': saved['status'], 'phase': saved['phase'],
                           'verification_needed': current_qa_evidence_gap(saved) is not None}
            except Exception:
                # Presentation metadata must never strand a finished worker.
                outcome = None
        with self._lock:
            if self._job and self._job["id"] == job_id:
                self._job.update(status="failed" if error else "completed", error=error, finished_at=now(), outcome=outcome)


class DashboardServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, projects: dict[str, Path], port: int = 8765,
                 executor_factory: Callable[[Path], ExecutionPort] | None = None,
                 factory_store: FactoryStore | None = None, execution_info: dict | None = None, browser_recipe_factory=None, preview_manager_factory=None):
        if type(port) is not int or not 0 <= port <= 65535:
            raise WorkError("Dashboard port must be between 0 and 65535.")
        self.dashboard = Dashboard(projects, executor_factory, factory_store, execution_info, browser_recipe_factory, preview_manager_factory)
        self.token = secrets.token_urlsafe(32)
        try:
            super().__init__(("127.0.0.1", port), DashboardHandler)
        except BaseException:
            self.dashboard.close()
            raise
        self.origin = f"http://127.0.0.1:{self.server_address[1]}"
        self.launch_url = self.origin + "/#token=" + self.token

    def server_close(self):
        super().server_close()
        self.dashboard.close()


class DashboardHandler(BaseHTTPRequestHandler):
    server: DashboardServer

    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def log_message(self, format, *args):
        # Never log request paths, fragment/session credentials or project data.
        pass

    def _reply(self, status: int, value, content_type: str = "application/json"):
        data = json.dumps(value, ensure_ascii=False).encode() if content_type == "application/json" else value
        self.send_response(status)
        self.send_header("Content-Type", content_type + ("; charset=utf-8" if content_type.startswith("text/") or content_type == "application/json" else ""))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def _guard(self, *, api: bool, mutation: bool = False) -> bool:
        host = self.headers.get_all("Host", [])
        origin = self.headers.get_all("Origin", [])
        if host != [self.server.origin.removeprefix("http://")] or (origin and origin != [self.server.origin]) or (mutation and origin != [self.server.origin]):
            self._reply(403, {"error": "This dashboard only accepts its own local origin."})
            return False
        try:
            parsed = urlsplit(self.path)
        except ValueError:
            self._reply(400, {"error": "Unsupported request URL."})
            return False
        if parsed.scheme or parsed.netloc or parsed.query or parsed.fragment:
            self._reply(400, {"error": "Unsupported request URL."})
            return False
        if api:
            tokens = self.headers.get_all("X-Delivery-Token", [])
            try:
                valid = len(tokens) == 1 and hmac.compare_digest(tokens[0], self.server.token)
            except (TypeError, ValueError):
                valid = False
            if not valid:
                self._reply(401, {"error": "Open the launch link printed by the dashboard command to connect this browser."})
                return False
        return True

    def do_GET(self):
        api = self.path.startswith("/api/")
        if not self._guard(api=api):
            return
        assets = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
                  "/simple_board.js": ("simple_board.js", "text/javascript"),
            "/next_step_desk.js": ("next_step_desk.js", "text/javascript"),
            "/next_step_desk.css": ("next_step_desk.css", "text/css"),
            "/automatic_continuation.js": ("automatic_continuation.js", "text/javascript"),
            "/simple_board.css": ("simple_board.css", "text/css"),
            "/next_step_brief.css": ("next_step_brief.css", "text/css"),
            "/discussions.js": ("discussions.js", "text/javascript"),
                  "/browser_checks.js": ("browser_checks.js", "text/javascript"),
                  "/project_setups.js": ("project_setups.js", "text/javascript"),
                  "/accepted_handoff.js": ("accepted_handoff.js", "text/javascript"),
            "/software_completion.js": ("software_completion.js", "text/javascript"),
            "/checks_history.js": ("checks_history.js", "text/javascript"),
                      "/github_handoff.js": ("github_handoff.js", "text/javascript"),
                      "/github_sync.js": ("github_sync.js", "text/javascript"),
                      "/scope_revisions.js": ("scope_revisions.js", "text/javascript"),
                      "/next_actions.js": ("next_actions.js", "text/javascript"),
                      "/project_delivery.js": ("project_delivery.js", "text/javascript"),
                      "/pr_readiness.js": ("pr_readiness.js", "text/javascript"),
            "/github_setup.js": ("github_setup.js", "text/javascript"),
            "/pr_merge.js": ("pr_merge.js", "text/javascript"),
            "/verification_planning.js": ("verification_planning.js", "text/javascript"),
            "/verification_planning.css": ("verification_planning.css", "text/css"),
                      "/pr_feedback.js": ("pr_feedback.js", "text/javascript"),
                      "/journey.css": ("journey.css", "text/css"),
                      "/project_delivery.css": ("project_delivery.css", "text/css"),
                  "/guided_verification.js": ("guided_verification.js", "text/javascript"),
            "/guided_verification.css": ("guided_verification.css", "text/css"),
            "/review_preview.js": ("review_preview.js", "text/javascript"),
            "/review_preview.css": ("review_preview.css", "text/css"),
            "/qa_recovery.js": ("qa_recovery.js", "text/javascript"),
            "/qa_disposition.js": ("qa_disposition.js", "text/javascript"),
            "/planning_retry.js": ("planning_retry.js", "text/javascript"),
            "/interruption_recovery.js": ("interruption_recovery.js", "text/javascript"),
            "/check_prerequisites.js": ("check_prerequisites.js", "text/javascript"),
            "/gui_filter_verification.js": ("gui_filter_verification.js", "text/javascript"),
            "/recovery.css": ("recovery.css", "text/css"),
                  "/qa_recovery.css": ("qa_recovery.css", "text/css"),
                  "/verification_needs.js": ("verification_needs.js", "text/javascript"),
                  "/run_closure.js": ("run_closure.js", "text/javascript"),
                  "/dependency_review.js": ("dependency_review.js", "text/javascript"), "/style.css": ("style.css", "text/css")}
        if self.path in assets:
            filename, content_type = assets[self.path]
            self._reply(200, (ASSETS / filename).read_bytes(), content_type)
            return
        try:
            parts = self.path.split("/")
            if self.path == "/api/projects":
                result = {"projects": self.server.dashboard.project_list()}
            elif self.path == "/api/factory":
                result = self.server.dashboard.factory_configuration()
            elif self.path == "/api/intakes":
                store = self.server.dashboard.factory_store
                result = {"intakes": store.list() if store else []}
            elif len(parts) == 4 and parts[1:3] == ["api", "intakes"]:
                result = {"intake": self.server.dashboard._factory().get(parts[3])}
            elif self.path == "/api/job":
                result = {"job": self.server.dashboard.job()}
            elif len(parts) == 5 and parts[1:3] == ['api', 'projects'] and parts[4] == 'discussions':
                result = self.server.dashboard.discussions(parts[3])
            elif len(parts) == 6 and parts[1:3] == ['api', 'projects'] and parts[4] == 'discussions':
                result = {'discussion': self.server.dashboard.discussion(parts[3], parts[5])}
            elif len(parts) == 5 and parts[1:3] == ["api", "projects"] and parts[4] == "tasks":
                result = self.server.dashboard.tasks(parts[3])
            elif len(parts) == 6 and parts[1:3] == ["api", "projects"] and parts[4] == "tasks":
                result = {"task": self.server.dashboard.task(parts[3], parts[5])}
            elif len(parts) == 5 and parts[1:3] == ["api", "projects"] and parts[4] == "profile":
                result = {"profile": self.server.dashboard.task_store(parts[3]).profile()}
            elif len(parts) == 5 and parts[1:3] == ["api", "projects"] and parts[4] == "delivery":
                result = {"delivery": self.server.dashboard.project_delivery(parts[3])}
            elif len(parts) == 5 and parts[1:3] == ["api", "projects"] and parts[4] == "runs":
                result = {"runs": self.server.dashboard.runs(parts[3])}
            elif len(parts) == 7 and parts[1:3] == ["api", "projects"] and parts[4] == "runs" and parts[6] == "verification-setup":
                result = self.server.dashboard.verification_setup(parts[3], parts[5])
            elif len(parts) == 6 and parts[1:3] == ["api", "projects"] and parts[4] == "runs":
                result = {"run": self.server.dashboard.detail(parts[3], parts[5])}
            else:
                self._reply(404, {"error": "Unknown dashboard route."})
                return
            self._reply(200, result)
        except (WorkError, OSError, ValueError, TypeError, KeyError):
            self._reply(409, {"error": "This saved work is unavailable or changed. Inspect it with the CLI."})

    def do_POST(self):
        if not self._guard(api=True, mutation=True):
            return
        parts = self.path.split("/")
        intake_route = self.path == "/api/intakes" or (len(parts) == 5 and parts[1:3] == ["api", "intakes"] and parts[4] == "actions")
        task_route = (parts[1:3] == ["api", "projects"] and
                      ((len(parts) == 5 and parts[4] == "tasks") or
                       (len(parts) == 7 and parts[4] == "tasks" and parts[6] == "actions") or
                       (len(parts) == 6 and parts[4:] == ["profile", "actions"])))
        discussion_route = (parts[1:3] == ['api', 'projects'] and
                            ((len(parts) == 5 and parts[4] == 'discussions') or
                             (len(parts) == 7 and parts[4] == 'discussions' and parts[6] == 'actions')))
        if not intake_route and not task_route and not discussion_route and (len(parts) != 7 or parts[1:3] != ["api", "projects"] or parts[4] != "runs" or parts[6] != "actions"):
            self._reply(404, {"error": "Unknown dashboard action route."})
            return
        try:
            lengths = self.headers.get_all("Content-Length", [])
            if len(lengths) != 1 or not lengths[0].isdigit() or self.headers.get("Transfer-Encoding") or self.headers.get_content_type() != "application/json":
                raise WorkError("Send one bounded application/json body.")
            length = int(lengths[0])
            if not 0 < length <= (48 * 1024 if intake_route else 64 * 1024 if discussion_route else MAX_BODY):
                raise WorkError("Action body is too large or empty.")
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(body, dict):
                raise WorkError("Action body must be a JSON object.")
            if discussion_route:
                if len(parts) == 5:
                    if body:
                        raise WorkError('Create a conversation with an empty object. Sending a message is a separate action.')
                    self._reply(201, {'discussion': self.server.dashboard.discussion_store(parts[3]).create()})
                else:
                    status, result = self.server.dashboard.discussion_action(parts[3], parts[5], body)
                    self._reply(status, result)
            elif task_route:
                if len(parts) == 5:
                    store = self.server.dashboard.task_store(parts[3])
                    if body.get('action') == 'capture':
                        if set(body) - {'action', 'title', 'notes', 'priority'} or 'title' not in body:
                            raise WorkError('Capture an idea with a title, optional notes and priority only.')
                        task = store.capture(body['title'], body.get('notes', ''), body.get('priority', 'normal'))
                    else:
                        task = store.save(body)
                    self._reply(201, {'task': task})
                elif parts[4] == "profile":
                    self._reply(200, self.server.dashboard.profile_action(parts[3], body))
                else:
                    status, result = self.server.dashboard.task_action(parts[3], parts[5], body)
                    self._reply(status, result)
            elif self.path == "/api/intakes":
                self._reply(201, {"intake": self.server.dashboard._factory().save(body)})
            elif intake_route:
                status, result = self.server.dashboard.intake_action(parts[3], body)
                self._reply(status, result)
            else:
                job = self.server.dashboard.submit(parts[3], parts[5], body)
                if body.get('action') in {'review-software-completion', 'review-checks-retest'}:
                    self._reply(200, job)
                elif body.get('action') == 'approve-software-completion':
                    self._reply(200, {'software_completion': job})
                else:
                    self._reply(202, {"job": job})
        except (WorkError, OSError, ValueError, TypeError, KeyError) as exc:
            self._reply(409, {"error": str(exc) if isinstance(exc, WorkError) else "Invalid dashboard action request."})

    def do_OPTIONS(self):
        self._reply(403, {"error": "Cross-origin dashboard access is disabled."})
