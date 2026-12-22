"""Read-only project delivery ledger over protected, attributed run records.

No network, model invocation, ref/index update or automatic run selection occurs.
All real actions remain in their exact selected run's existing guarded helpers.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path
import re

from delivery.accepted_handoff import AcceptedHandoff
from delivery.github_handoff import GitHubHandoff, SHA, repository_name
from delivery.github_sync import GitHubSync
from delivery.project_setup import _directory, _read
from delivery.pr_readiness import PRReadiness
from delivery.pr_merge import PRMerge
from delivery.pr_fix_handoff import PRFixHandoff
from delivery.work import Coordinator, RUN_ID, WorkError, digest, now, source_fingerprint

MAX_RUNS = 200
FINGERPRINT = re.compile(r'[a-f0-9]{64}\Z')
PR_STATES = {'open', 'draft', 'merged', 'closed'}


def timestamp(value):
    if not isinstance(value, str):
        raise WorkError('A saved delivery timestamp is invalid.')
    try:
        parsed = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError as error:
        raise WorkError('A saved delivery timestamp is invalid.') from error
    if parsed.tzinfo is None:
        raise WorkError('A saved delivery timestamp has no timezone.')
    return value


class ProjectDelivery:
    def __init__(self, target, coordinator_factory=None):
        anchor = Coordinator(Path(target), 'project-delivery')
        self.target, self.root = anchor.target, anchor.root
        self.coordinator_factory = coordinator_factory or (lambda run_id: Coordinator(self.target, run_id))

    def _local(self):
        work = Coordinator(self.target, 'project-delivery')
        local = AcceptedHandoff(work)
        result = dict(head=None, branch=None, clean=None, reason=None, manifest=None, fingerprint=None, ref=None, remotes_hash=None)
        try:
            local._layout()
            head, branch = local._head()
            result.update(head=head, ref=branch, branch=branch.removeprefix('refs/heads/'))
            before = source_fingerprint(self.target)
            files = local._files()
            result['manifest'] = local._manifest(files)
            if not head:
                # An unborn repository can still contain the exact accepted
                # candidate. Preserve normal source/index guards before exposing
                # its separately reviewed first local commit action.
                local._index(head)
                after = source_fingerprint(self.target)
                if before != after or local._head() != (head, branch):
                    raise WorkError('Local source changed while reading project delivery status. Refresh to inspect a stable snapshot.')
                result.update(fingerprint=after, reason='This project has no local Git commit yet.')
                return result
            try:
                local._index(head)
            except WorkError as error:
                result.update(clean=False, reason=str(error))
                return result
            clean = local._tree(files) == local._text('rev-parse', head+'^{tree}')
            after = source_fingerprint(self.target)
            if before != after or local._head() != (head, branch):
                raise WorkError('Local source changed while reading project delivery status. Refresh to inspect a stable snapshot.')
            result.update(clean=clean, fingerprint=after,
                reason=None if clean else 'The project has local changes. Preserve them before reviewing any update.')
            try:
                result['remotes_hash'] = digest(GitHubHandoff(work)._remotes())
            except (WorkError, OSError, ValueError, TypeError):
                pass  # Historical receipt display does not require current remotes.
        except (WorkError, OSError, ValueError, TypeError) as error:
            result.update(clean=None, reason=str(error))
        return result

    def _run_ids(self):
        if not self.root.exists():
            return [], []
        _directory(self.root)
        result, issues, seen = [], [], 0
        for path in self.root.iterdir():
            if not RUN_ID.fullmatch(path.name):
                continue
            if path.is_symlink():
                issues.append('Saved run '+path.name+' has unsafe linked metadata; it was not followed.')
                continue
            if not path.is_dir():
                continue
            _directory(path)
            state = path/'state.json'
            if not state.exists() and not state.is_symlink():
                continue
            seen += 1
            if seen > MAX_RUNS:
                raise WorkError('This project has more than 200 saved runs. Inspect its complete delivery history manually before using this ledger.')
            # Bound and refuse symlinks before Coordinator.load's normal guards.
            try:
                _read(state, 4*1024*1024)
            except (WorkError, OSError, ValueError) as error:
                issues.append('Run '+path.name+': '+str(error))
                continue
            result.append(path.name)
        return sorted(result), issues

    @staticmethod
    def _acceptance(state):
        candidate = state.get('expected_fingerprint')
        value = state.get('acceptance') or {}
        recorded = any(event.get('event') == 'handoff.accepted' and event.get('detail', {}).get('candidate') == candidate
            for event in state.get('events', []))
        if (state.get('status') != 'accepted' or not recorded or not isinstance(candidate, str)
                or not FINGERPRINT.fullmatch(candidate) or value.get('candidate') != candidate or not value.get('actor')):
            return None
        return dict(candidate=candidate, at=timestamp(value.get('at')))

    @staticmethod
    def _record(owner, path):
        try:
            value = owner._record(path)
        except (AttributeError, IndexError, KeyError, TypeError) as error:
            raise WorkError('A saved delivery record has malformed structured metadata. Inspect it before continuing.') from error
        if (path.exists() or path.is_symlink()) and not isinstance(value, dict):
            raise WorkError('A saved delivery record is malformed.')
        return value

    def _commit(self, local, accepted):
        receipt = self._record(local, local.receipt_path)
        if receipt is None:
            return None
        review = self._record(local, local.review_path)
        if (not accepted or not review or receipt.get('status') != 'complete'
                or receipt.get('candidate') != accepted['candidate'] or review.get('candidate') != accepted['candidate']
                or receipt.get('review_hash') != digest(review) or not isinstance(receipt.get('commit'), str)
                or not SHA.fullmatch(receipt['commit'])):
            raise WorkError('Saved local commit does not match the accepted candidate and its exact review.')
        for key in ('parent', 'tree', 'branch', 'manifest', 'message', 'author'):
            if receipt.get(key) != review.get(key):
                raise WorkError('Saved local commit mapping changed after its review.')
        return dict(sha=receipt['commit'], at=timestamp(receipt.get('at')))

    def _publication(self, publication):
        receipt = self._record(publication, publication.receipt_path)
        if receipt is None:
            return None, None
        review = self._record(publication, publication.review_path)
        publication._historical_receipt(receipt, review)
        return receipt, review

    def _update(self, sync, local):
        receipt = self._record(sync, sync.receipt_path)
        if receipt is None:
            return None
        review_hash = receipt.get('review_hash')
        if not isinstance(review_hash, str) or not FINGERPRINT.fullmatch(review_hash):
            raise WorkError('Saved local update has an invalid review identity.')
        history = self._record(sync, sync.directory/'receipts'/(review_hash+'.json'))
        if history != receipt:
            raise WorkError('Saved local update no longer matches its protected historical receipt.')
        if (not isinstance(receipt.get('old_head'), str) or not SHA.fullmatch(receipt['old_head'])
                or not isinstance(receipt.get('new_head'), str) or not SHA.fullmatch(receipt['new_head'])
                or not isinstance(receipt.get('branch'), str) or not receipt['branch'].startswith('refs/heads/')
                or not isinstance(receipt.get('manifest'), list)):
            raise WorkError('Saved local update identity is malformed.')
        repository_name(receipt.get('repository'))
        review = self._record(sync, sync.review_path)
        if review and digest(review) == review_hash:
            if (receipt['old_head'] != review.get('local', {}).get('head') or receipt['new_head'] != review.get('remote_sha')
                    or receipt['repository'] != review.get('repository', {}).get('full_name')
                    or receipt['branch'] != review.get('local', {}).get('branch')
                    or receipt.get('remote_branch') != review.get('remote_branch')
                    or receipt['manifest'] != review.get('new_manifest')):
                raise WorkError('Saved local update differs from its reviewed source transition.')
        matches = (local['clean'] is True and local['head'] == receipt['new_head'] and local['ref'] == receipt['branch']
            and local['manifest'] == receipt['manifest'] and local['fingerprint'] == receipt.get('new_source_fingerprint'))
        return dict(old_head=receipt['old_head'], new_head=receipt['new_head'], at=timestamp(receipt.get('at')),
            matches_local=matches)

    def _pull_request(self, receipt, review, sync, local):
        if receipt is None:
            return None
        result = dict(number=receipt['number'], url=receipt['url'], repository=receipt['upstream'], base=receipt['base'],
            state='not_checked', checked_at=None, recorded_at=timestamp(receipt.get('at')), stale=True, observation_source='publication_receipt')
        check = self._record(sync, sync.check_path)
        if check is None or check.get('pr') is None:
            return result
        observed = check['pr']
        if (not isinstance(observed, dict) or observed.get('number') != receipt['number']
                or observed.get('url') != receipt['url'] or observed.get('state') not in PR_STATES
                or check.get('repository', {}).get('id') != review['upstream']['id']
                or repository_name(check.get('repository', {}).get('full_name')) != repository_name(receipt['upstream'])
                or check.get('remote_branch') != receipt['base']):
            raise WorkError('Saved GitHub observation does not match this recorded pull request and destination.')
        checked_at = timestamp(check.get('checked_at'))
        stale = (local['clean'] is not True or check.get('local', {}).get('head') != local['head']
            or check.get('local', {}).get('branch') != local['ref']
            or check.get('local', {}).get('source_fingerprint') != local['fingerprint']
            or check.get('remotes_hash') != local['remotes_hash'])
        result.update(state=observed['state'], checked_at=checked_at, stale=stale, observation_source='github_sync')
        return result

    def _readiness_observation(self, work, receipt, current):
        """Use a newer exact PR observation, never sync/update authority."""
        readiness = PRReadiness(work)
        if receipt is None or current is None or not (readiness.snapshot_path.exists() or readiness.snapshot_path.is_symlink()):
            return current, []
        view = readiness.view()
        snapshot = view.get('snapshot')
        if not isinstance(snapshot, dict):
            return dict(current, stale=True), ['Saved PR readiness is unavailable; the earlier PR observation is retained as history.']
        observed_at = timestamp(snapshot.get('checked_at'))
        newer = current['checked_at'] is None or dt.datetime.fromisoformat(observed_at.replace('Z', '+00:00')) > dt.datetime.fromisoformat(current['checked_at'].replace('Z', '+00:00'))
        if not newer:
            return current, []
        pr = snapshot.get('pr') or {}
        binding = snapshot.get('binding') or {}
        if (snapshot.get('observed') is not True or pr.get('candidate_matches') is not True
                or pr.get('head_sha') != receipt['commit'] or pr.get('number') != receipt['number']
                or pr.get('url') != receipt['url'] or binding.get('receipt_hash') != digest(receipt)
                or repository_name(binding.get('upstream')) != repository_name(receipt['upstream'])
                or pr.get('state') not in {'open', 'merged', 'closed'}):
            return dict(current, stale=True), ['A newer readiness check does not verify this PR for the original accepted head; its earlier observation remains historical.']
        state = 'draft' if pr['state']=='open' and pr.get('draft') is True else pr['state']
        result = dict(current, state=state, checked_at=observed_at, stale=view.get('stale') is not False,
            observation_source='pr_readiness')
        return result, []

    def _merge_observation(self, work, receipt, current):
        if receipt is None or current is None or not (work.directory/'pr-merge'/'receipt.json').exists():
            return current, []
        value = PRMerge(work).view()
        record = value.get('receipt')
        if not record or value.get('status') == 'unavailable':
            return current, []
        at = timestamp(record.get('at'))
        if current.get('checked_at') and dt.datetime.fromisoformat(at.replace('Z', '+00:00')) < dt.datetime.fromisoformat(current['checked_at'].replace('Z', '+00:00')):
            return current, []
        outcome = record.get('outcome') or {}
        pr = outcome.get('pr') or {}
        if (pr.get('number') != receipt['number'] or pr.get('url') != receipt['url']
                or pr.get('head_sha') != receipt['commit']):
            return current, ['The saved PR action does not match this recorded publication.']
        merged = record.get('operation') == 'merge' and outcome.get('state') == 'merged'
        ready = record.get('operation') == 'ready' and outcome.get('state') == 'ready'
        if not merged and not ready:
            return current, []
        return dict(current, state='merged' if merged else 'open', checked_at=at, stale=False,
            observation_source='reviewed_pr_action'), []

    @staticmethod
    def _stages(item):
        accepted, commit, pr, update = (item[key] for key in ('accepted', 'commit', 'pull_request', 'update'))
        stages = [dict(id='accepted', label='Accepted', status='complete' if accepted else 'needs_attention',
            detail='Human acceptance is recorded for this exact version.' if accepted else 'Acceptance could not be validated.'),
            dict(id='commit', label='Saved locally', status='complete' if commit else 'not_recorded',
                detail='Local commit '+commit['sha'][:12]+' is recorded.' if commit else 'No local commit receipt is recorded. Open the local save review to inspect this version.'),
            dict(id='pull_request', label='Pull request', status='complete' if pr else 'not_recorded',
                detail='Draft pull request #'+str(pr['number'])+' was recorded.' if pr else 'No verified pull request receipt is recorded.')]
        state = pr['state'] if pr else None
        stages.append(dict(id='merged', label='Merged on GitHub', status='complete' if state == 'merged' else 'waiting' if state in {'open', 'draft'} else 'needs_attention' if state == 'closed' else 'not_recorded',
            detail='Merge was observed at '+pr['checked_at']+'. Check GitHub for a fresh observation.' if state == 'merged' else
            'The saved observation says '+state+'.' if state in {'open', 'draft', 'closed'} else 'Merge has not been observed. A recorded PR alone is not proof of merge.'))
        stages.append(dict(id='updated', label='Applied locally', status='complete' if update and update['matches_local'] else 'historical' if update else 'not_recorded',
            detail='The recorded fast-forward matches the current clean local version.' if update and update['matches_local'] else
            'An earlier local update is recorded; the current local version has moved.' if update else 'No applied local update receipt is recorded.'))
        return stages

    @staticmethod
    def _next(item):
        if item.get('pending_operation'):
            return dict(label='Inspect interrupted operation', target=item['pending_operation'],
                reason='Inspect the saved partial operation through its existing guarded controls before continuing.')
        if item['issues']:
            return dict(label='Inspect saved delivery records', target='local', reason='Some saved evidence needs inspection. Existing actions keep their normal guards.')
        if not item['commit']:
            if item.get('is_historical'):
                return dict(label='Inspect accepted version history', target='local',
                    reason='This accepted version differs from the current project. Its saved record stays available; a new local commit requires its exact source, not a historical acceptance.')
            return dict(label='Review local save', target='local', reason='Inspect this accepted version and its exact local Git save status.')
        if not item['pull_request']:
            if item.get('is_pr_fix'):
                return dict(label='Review update to the existing PR', target='publish', reason='Review the additional commits, files and expected PR head before separately publishing this accepted fix to the existing branch.')
            return dict(label='Review GitHub publication', target='publish', reason='Review the destination and draft PR separately before publishing this accepted version.')
        state = item['pull_request']['state']
        if state == 'merged' and item['update'] and item['update']['matches_local']:
            return dict(label='Check for newer GitHub updates', target='sync', reason='The recorded update matches locally; a fresh explicit check is needed to discover newer GitHub state.')
        if state == 'merged':
            return dict(label='Check and review local update', target='sync', reason='The merge was observed. Check the current project and review any fast-forward before applying it.')
        if state == 'closed':
            return dict(label='Inspect closed pull request', target='sync', reason='The saved observation is closed without a merge. Check GitHub before deciding what to do next.')
        return dict(label='Check GitHub status', target='sync', reason='A saved PR or earlier observation does not establish current review or merge status.')

    def _item(self, run_id, local, annotation):
        work = self.coordinator_factory(run_id)
        state = work.load()
        accepted = self._acceptance(state)
        paths = [work.directory/'local-handoff/commit.json', work.directory/'github-handoff/receipt.json', work.directory/'github-sync/receipt.json', work.directory/'pr-fix-handoff/receipt.json']
        if not accepted and not any(path.exists() or path.is_symlink() for path in paths):
            return None
        request = state.get('definition', {}).get('request', '')
        title = annotation.get('title') if isinstance(annotation.get('title'), str) else request.splitlines()[0] if isinstance(request, str) and request else run_id
        item = dict(run_id=run_id, title=title[:300], task_id=annotation.get('task_id') if isinstance(annotation.get('task_id'), str) else None,
            canonical=annotation.get('canonical') is True, accepted=accepted, commit=None, pull_request=None, update=None, issues=[])
        if not accepted:
            item['issues'].append('Saved delivery receipts do not have a matching accepted run decision.')
        commit_owner = AcceptedHandoff(work)
        publication = GitHubHandoff(work)
        sync = GitHubSync(work)
        fix = PRFixHandoff(work)
        fix_view = fix.view()
        item['is_pr_fix'] = fix_view.get('is_fix') is True
        try:
            item['commit'] = self._commit(commit_owner, accepted)
        except (WorkError, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError) as error:
            item['issues'].append(str(error))
        receipt, review = None, None
        try:
            receipt, review = self._publication(publication)
        except (WorkError, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError) as error:
            item['issues'].append(str(error))
        try:
            item['update'] = self._update(sync, local)
        except (WorkError, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError) as error:
            item['issues'].append(str(error))
        try:
            item['pull_request'] = self._pull_request(receipt, review, sync, local)
        except (WorkError, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError) as error:
            item['issues'].append(str(error))
            if receipt:
                item['pull_request'] = dict(number=receipt['number'], url=receipt['url'], repository=receipt['upstream'], base=receipt['base'],
                    state='not_checked', checked_at=None, recorded_at=receipt['at'], stale=True, observation_source='publication_receipt')
        try:
            item['pull_request'], readiness_issues = self._readiness_observation(work, receipt, item['pull_request'])
            item['pull_request'], merge_issues = self._merge_observation(work, receipt, item['pull_request'])
            readiness_issues += merge_issues
            item['issues'].extend(readiness_issues)
        except (WorkError, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError) as error:
            item['issues'].append(str(error))
        for owner, label in ((commit_owner, 'local save'), (publication, 'GitHub publication'), (sync, 'local GitHub update'), (fix, 'existing PR update')):
            try:
                intent = self._record(owner, owner.intent_path)
                if intent and intent.get('status') != 'complete':
                    item['issues'].append('A saved '+label+' operation needs inspection. Nothing is replayed by this ledger.')
                    item['pending_operation'] = 'sync' if owner is sync else 'publish' if owner in (publication, fix) else 'local'
            except (WorkError, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError) as error:
                item['issues'].append(str(error))
        matches_accepted = (bool(item['commit']) and local['clean'] is True and local['head'] == item['commit']['sha'])
        if not item['commit'] and accepted:
            matches_accepted = local['fingerprint'] == accepted['candidate']
        item['is_historical'] = not matches_accepted
        item['stages'] = self._stages(item)
        item['next_action'] = self._next(item)
        return item

    def view(self, annotations=None):
        observed_at = now()
        local = self._local()
        result = dict(items=[], local={key: local[key] for key in ('head', 'branch', 'clean', 'reason')}, observed_at=observed_at,
            issues=[], limitations=[
                'This ledger reads saved local evidence only. Opening it makes no GitHub request or AI call.',
                'Pull request status is a timestamped saved observation, not live GitHub state. Use an explicit Check GitHub action for new evidence.',
                'A matching recorded local update proves that version was applied; it does not prove GitHub has no newer commits.',
                'Choose a delivery record explicitly. No latest or current task is selected automatically.'])
        annotations = annotations if isinstance(annotations, dict) else {}
        try:
            run_ids, issues = self._run_ids();result['issues'].extend(issues)
        except (WorkError, OSError, ValueError, TypeError) as error:
            result['issues'].append(str(error));return result
        for run_id in run_ids:
            try:
                annotation = annotations.get(run_id, {})
                item = self._item(run_id, local, annotation if isinstance(annotation, dict) else {})
                if item:
                    result['items'].append(item)
            except (WorkError, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError) as error:
                # Never turn malformed protected state into a completed ledger row.
                result['issues'].append('Run '+run_id+': '+str(error))
        result['items'].sort(key=lambda item: (dt.datetime.fromisoformat(item['accepted']['at'].replace('Z', '+00:00')).timestamp()
            if item['accepted'] else float('-inf'), item['run_id']), reverse=True)
        return result
