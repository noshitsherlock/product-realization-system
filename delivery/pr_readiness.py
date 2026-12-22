"""Explicit, bounded read-only PR observations; no merge or sync authority.

The cached view never queries GitHub. One explicit check reads a static GraphQL
query and stores a protected snapshot separately from publication and sync.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import fcntl
import json
import os
import subprocess
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from delivery.github_handoff import GitHubCLI, GitHubHandoff, SHA, repository_name
from delivery.project_setup import _directory, _read
from delivery.work import WorkError, atomic_json, digest, now, source_fingerprint

MAX_SNAPSHOT = 1024 * 1024
PAGE_LIMIT = 100
QUERY = '''query FactoryPullRequestReadiness($owner: String!, $name: String!, $number: Int!) {
  viewer { databaseId login }
  repository(owner: $owner, name: $name) {
    databaseId nameWithOwner
    pullRequest(number: $number) {
      number url state merged isDraft headRefName baseRefName headRefOid baseRefOid
      headRepository { databaseId nameWithOwner }
      baseRepository { databaseId nameWithOwner }
      mergeable mergeStateStatus reviewDecision
      reviews(first: 100) {
        totalCount pageInfo { hasNextPage hasPreviousPage }
        nodes { id author { login } state submittedAt commit { oid } url }
      }
      commits(last: 1) {
        nodes { commit { oid statusCheckRollup {
          state contexts(first: 100) {
            totalCount pageInfo { hasNextPage hasPreviousPage }
            nodes {
              __typename
              ... on CheckRun { id name status conclusion detailsUrl checkSuite { commit { oid } } }
              ... on StatusContext { id context state targetUrl commit { oid } }
            }
          }
        } } }
      }
    }
  }
}'''
STATUS_VALUES = {'draft', 'failing_checks', 'changes_requested', 'conflicts', 'pending_checks',
    'review_required', 'unknown', 'changed_head', 'behind', 'blocked', 'merged', 'closed', 'no_observed_blockers'}


def safe_url(value):
    if value is None:
        return None
    if not isinstance(value, str) or not value or len(value.encode('utf-8')) > 2048 or any(ord(char) <= 32 for char in value) or '\\' in value:
        return None
    try:
        parsed = urlsplit(value)
        if (parsed.scheme not in {'http', 'https'} or not parsed.hostname
                or parsed.username is not None or parsed.password is not None):
            return None
        parsed.port
        credential_keys = {'token', 'access_token', 'auth', 'authorization', 'api_key', 'apikey', 'password', 'secret', 'credential', 'signature'}
        for part in (parsed.query, parsed.fragment):
            if any(key.lower().replace('-', '_') in credential_keys for key, _ in parse_qsl(part, keep_blank_values=True)):
                return None
    except ValueError:
        return None
    return value


def text(value, maximum=300):
    if not isinstance(value, str) or not value.strip() or len(value.encode('utf-8')) > maximum or any(ord(char) < 32 for char in value):
        raise WorkError('A GitHub observation contains invalid text.')
    return value


def timestamp(value):
    if not isinstance(value, str):
        raise WorkError('A GitHub observation timestamp is unavailable.')
    try:
        parsed = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError as error:
        raise WorkError('A GitHub observation timestamp is invalid.') from error
    if parsed.tzinfo is None:
        raise WorkError('A GitHub observation timestamp has no timezone.')
    return value


class PRReadinessCLI(GitHubCLI):
    def readiness(self, repository, number):
        repository = repository_name(repository)
        if type(number) is not int or not 1 <= number <= 2**31-1:
            raise WorkError('The recorded PR number is unsupported.')
        owner, name = repository.split('/')
        # GraphQL uses POST for a static read-only query. No mutation, URL from
        # PR/check prose, implicit push, permission increase or auto pagination.
        return self._api('graphql', payload={'query': QUERY, 'variables': {'owner': owner, 'name': name, 'number': number}})


def connection(value, issues, label):
    if not isinstance(value, dict) or not isinstance(value.get('nodes'), list):
        issues.append(label+' are unavailable or permission-filtered.')
        return [], False
    nodes = value['nodes']
    count, page = value.get('totalCount'), value.get('pageInfo')
    complete = (type(count) is int and 0 <= count <= PAGE_LIMIT and count == len(nodes)
        and isinstance(page, dict) and page.get('hasNextPage') is False and page.get('hasPreviousPage') is False)
    if len(nodes) > PAGE_LIMIT:
        raise WorkError('GitHub observation exceeds the supported page bound.')
    if not complete:
        issues.append(label+' are incomplete; pagination or permissions prevent a full observation.')
    return nodes, complete


def decision(snapshot):
    pr, checks, reviews, conflicts = (snapshot[key] for key in ('pr', 'checks', 'reviews', 'conflicts'))
    url = pr['url']
    if pr['candidate_matches'] is False:
        result = ('changed_head', 'Review the changed PR head',
            'The PR head differs from the accepted commit. Its current checks are not proof for the original candidate; review the new version before relying on it.')
    elif pr['state'] == 'merged':
        result = ('merged', 'View the merged pull request', 'GitHub reports this PR merged. Local project updates remain a separate reviewed step.')
    elif pr['state'] == 'closed':
        result = ('closed', 'Inspect the closed pull request', 'GitHub reports this PR closed without merging. Decide the next work on GitHub; no publication is replayed here.')
    elif conflicts['status'] == 'conflicting':
        result = ('conflicts', 'Resolve the merge conflicts', 'GitHub reports conflicts. Review and resolve them before requesting another readiness check.')
    elif checks['status'] == 'failing':
        result = ('failing_checks', 'Inspect the failing CI checks', 'Open the failed check links, fix the failure, then explicitly check this PR again.')
    elif reviews['status'] == 'changes_requested':
        result = ('changes_requested', 'Address the review feedback', 'GitHub reports requested changes. Review the feedback on GitHub and request a new review after addressing it.')
    elif pr['draft'] is True:
        result = ('draft', 'Finish the draft review on GitHub', 'This PR is still a draft. Review the work and mark it ready on GitHub when appropriate.')
    elif checks['status'] == 'pending':
        result = ('pending_checks', 'Wait for CI, then check again', 'Some CI checks are queued or running. This view does not refresh GitHub automatically.')
    elif reviews['status'] == 'required':
        result = ('review_required', 'Request the required review', 'GitHub still requires review. Open the PR to request or complete the required reviews.')
    elif conflicts['merge_state'] == 'BEHIND':
        result = ('behind', 'Review the out-of-date PR branch', 'GitHub reports the PR branch behind its base. Review the branch update on GitHub before continuing.')
    elif conflicts['merge_state'] in {'BLOCKED', 'HAS_HOOKS', 'UNSTABLE'}:
        result = ('blocked', 'Inspect GitHub’s remaining requirements', 'GitHub reports an additional merge condition. Its repository rules remain authoritative; inspect the PR on GitHub.')
    elif (snapshot['complete'] and pr['state'] == 'open' and pr['candidate_matches'] is True
            and checks['status'] == 'passing' and reviews['status'] == 'approved'
            and conflicts['status'] == 'clear' and conflicts['merge_state'] == 'CLEAN'):
        result = ('no_observed_blockers', 'Review and finish on GitHub',
            'This snapshot shows no observed blockers. Complete the final review on GitHub, which enforces repository rules and controls any merge.')
    else:
        result = ('unknown', 'Inspect the PR on GitHub',
            'Readiness is not fully observed. Review the unavailable or incomplete information, or explicitly check again; do not infer merge readiness.')
    return result[0], {'label': result[1], 'reason': result[2], 'url': url}


def empty_snapshot(binding, context, issues):
    result = dict(schema_version=1, binding=binding, context=context, checked_at=now(), observed=False,
        account=None, repository=None,
        pr=dict(number=binding['number'], url=binding['url'], state='unknown', draft=None,
            head_sha=None, base_sha=None, accepted_head_sha=binding['commit'], candidate_matches=None),
        checks=dict(status='unknown', complete=False, items=[]),
        reviews=dict(status='unknown', complete=False, items=[]), conflicts=dict(status='unknown', merge_state='UNKNOWN'),
        complete=False, issues=list(issues))
    result['status'], result['next_action'] = decision(result)
    return result


def normalize(response, binding, context):
    issues = []
    snapshot = empty_snapshot(binding, context, issues)
    if not isinstance(response, dict) or not isinstance(response.get('data'), dict):
        snapshot['issues'] = ['GitHub did not return a readable PR observation.']
        return snapshot
    if response.get('errors'):
        issues.append('GitHub returned a partial GraphQL response; some fields or permissions are unavailable.')
    data = response['data']
    viewer, repository = data.get('viewer'), data.get('repository')
    if (not isinstance(viewer, dict) or type(viewer.get('databaseId')) is not int or viewer['databaseId'] <= 0
            or not isinstance(repository, dict) or repository.get('databaseId') != binding['upstream_id']
            or repository_name(repository.get('nameWithOwner')) != repository_name(binding['upstream'])):
        raise WorkError('GitHub account or repository identity does not match the recorded PR.')
    snapshot['account'] = dict(id=viewer['databaseId'], login=text(viewer.get('login'), 200))
    snapshot['repository'] = dict(id=repository['databaseId'], full_name=repository['nameWithOwner'])
    pr = repository.get('pullRequest')
    if (not isinstance(pr, dict) or type(pr.get('number')) is not int or pr['number'] != binding['number']
            or pr.get('url') != binding['url'] or pr.get('baseRefName') != binding['base_ref']
            or pr.get('headRefName') != binding['head_ref']
            or not isinstance(pr.get('headRepository'), dict) or pr['headRepository'].get('databaseId') != binding['push_id']
            or repository_name(pr['headRepository'].get('nameWithOwner')) != repository_name(binding['push_repository'])
            or not isinstance(pr.get('baseRepository'), dict) or pr['baseRepository'].get('databaseId') != binding['upstream_id']
            or repository_name(pr['baseRepository'].get('nameWithOwner')) != repository_name(binding['upstream'])
            or not isinstance(pr.get('headRefOid'), str) or not SHA.fullmatch(pr['headRefOid'])
            or not isinstance(pr.get('baseRefOid'), str) or not SHA.fullmatch(pr['baseRefOid'])
            or pr.get('state') not in {'OPEN', 'MERGED', 'CLOSED'} or type(pr.get('isDraft')) is not bool
            or type(pr.get('merged')) is not bool or (pr['state'] == 'MERGED') != pr['merged']):
        raise WorkError('GitHub did not confirm the exact recorded PR, repositories, branch destination and head/base identity.')
    head = pr['headRefOid']
    snapshot.update(observed=True, pr=dict(number=pr['number'], url=binding['url'], state=pr['state'].lower(), draft=pr['isDraft'],
        head_sha=head, base_sha=pr['baseRefOid'], accepted_head_sha=binding['commit'], candidate_matches=head == binding['commit']))
    if head != binding['commit']:
        issues.append('The observed PR head differs from the original accepted commit. A fresh review is required for the changed version.')
    mergeable, merge_state = pr.get('mergeable'), pr.get('mergeStateStatus')
    conflicts = 'conflicting' if mergeable == 'CONFLICTING' or merge_state == 'DIRTY' else 'clear' if mergeable == 'MERGEABLE' else 'unknown'
    snapshot['conflicts'] = dict(status=conflicts, merge_state=merge_state if isinstance(merge_state, str) else 'UNKNOWN')
    if mergeable not in {'MERGEABLE', 'CONFLICTING'} or merge_state not in {'CLEAN', 'DIRTY', 'BLOCKED', 'BEHIND', 'DRAFT', 'HAS_HOOKS', 'UNSTABLE'}:
        issues.append('GitHub mergeability is still unknown or unavailable. No automatic polling occurs.')

    commits = pr.get('commits', {}).get('nodes') if isinstance(pr.get('commits'), dict) else None
    commit = commits[0].get('commit') if isinstance(commits, list) and len(commits) == 1 and isinstance(commits[0], dict) else None
    rollup = commit.get('statusCheckRollup') if isinstance(commit, dict) and commit.get('oid') == head else None
    check_nodes, checks_complete = connection(rollup.get('contexts') if isinstance(rollup, dict) else None, issues, 'CI checks')
    checks = []; seen = set()
    for node in check_nodes:
        try:
            if not isinstance(node, dict):
                raise WorkError('A CI check is malformed.')
            identity = text(node.get('id'), 200)
            if identity in seen:
                raise WorkError('Duplicate CI check identities prevent a complete observation.')
            seen.add(identity)
            kind = node.get('__typename')
            if kind == 'CheckRun':
                name, status, conclusion, url = node.get('name'), node.get('status'), node.get('conclusion'), node.get('detailsUrl')
                sha = node.get('checkSuite', {}).get('commit', {}).get('oid')
                if status not in {'COMPLETED', 'IN_PROGRESS', 'PENDING', 'QUEUED', 'REQUESTED', 'WAITING'} or (status == 'COMPLETED' and conclusion not in {
                        'SUCCESS', 'FAILURE', 'CANCELLED', 'TIMED_OUT', 'ACTION_REQUIRED', 'NEUTRAL', 'SKIPPED', 'STALE', 'STARTUP_FAILURE'}):
                    raise WorkError('A CI check outcome is unknown.')
            elif kind == 'StatusContext':
                name, status, conclusion, url = node.get('context'), 'COMPLETED', node.get('state'), node.get('targetUrl')
                sha = node.get('commit', {}).get('oid')
                if conclusion not in {'SUCCESS', 'FAILURE', 'ERROR', 'PENDING', 'EXPECTED'}:
                    raise WorkError('A commit status outcome is unknown.')
                if conclusion in {'PENDING', 'EXPECTED'}:
                    status = 'PENDING'
            else:
                raise WorkError('An unrecognized CI result type prevents a complete observation.')
            if sha != head:
                raise WorkError('A CI result does not belong to the observed PR head.')
            if url is not None and safe_url(url) is None:
                raise WorkError('An unsafe CI result link was omitted.')
            checks.append(dict(name=text(name), status=status, conclusion=conclusion, url=safe_url(url), kind=kind))
        except (WorkError, AttributeError, KeyError, TypeError) as error:
            issues.append(str(error));checks_complete=False
    failing = any(item['conclusion'] in {'FAILURE', 'ERROR', 'CANCELLED', 'TIMED_OUT', 'ACTION_REQUIRED', 'STALE', 'STARTUP_FAILURE'} for item in checks)
    pending = any(item['status'] != 'COMPLETED' for item in checks)
    check_status = 'failing' if failing else 'pending' if pending else 'unknown' if not checks_complete else 'none' if not checks else 'passing' if all(item['conclusion']=='SUCCESS' for item in checks) else 'completed'
    if not isinstance(rollup, dict) or rollup.get('state') not in {'SUCCESS', 'FAILURE', 'ERROR', 'PENDING', 'EXPECTED'}:
        checks_complete=False;issues.append('The CI rollup is unavailable or unknown.')
    elif rollup['state'] in {'FAILURE', 'ERROR'}:
        check_status='failing'
    elif rollup['state'] in {'PENDING', 'EXPECTED'}:
        check_status='pending'
    if not checks_complete and check_status not in {'failing', 'pending'}:
        check_status = 'unknown'
    snapshot['checks'] = dict(status=check_status, complete=checks_complete, items=checks)

    review_nodes, reviews_complete = connection(pr.get('reviews'), issues, 'Reviews')
    reviews = []; seen = set()
    for node in review_nodes:
        try:
            if not isinstance(node, dict):
                raise WorkError('A review is malformed.')
            identity = text(node.get('id'), 200)
            if identity in seen:
                raise WorkError('Duplicate review identities prevent a complete observation.')
            seen.add(identity)
            state = node.get('state')
            if state not in {'APPROVED', 'CHANGES_REQUESTED', 'COMMENTED', 'DISMISSED', 'PENDING'}:
                raise WorkError('A review state is unknown.')
            at = node.get('submittedAt')
            if at is not None:
                timestamp(at)
            elif state != 'PENDING':
                raise WorkError('A submitted review timestamp is unavailable.')
            sha = node.get('commit', {}).get('oid')
            if not isinstance(sha, str) or not SHA.fullmatch(sha):
                raise WorkError('A review commit identity is unavailable.')
            url = node.get('url')
            if url is not None and safe_url(url) is None:
                raise WorkError('An unsafe review link was omitted.')
            reviews.append(dict(author=text(node.get('author', {}).get('login'), 200), state=state,
                at=at, commit=sha, current_head=sha==head, url=safe_url(url)))
        except (WorkError, AttributeError, KeyError, TypeError) as error:
            issues.append(str(error));reviews_complete=False
    review_decision = pr.get('reviewDecision')
    review_status = {'APPROVED':'approved', 'CHANGES_REQUESTED':'changes_requested', 'REVIEW_REQUIRED':'required'}.get(review_decision,'unknown')
    if review_status == 'unknown':
        reviews_complete=False;issues.append('GitHub review requirements or decision are not fully observed.')
    opinions = {}
    for item in reviews:
        if item['state'] not in {'APPROVED', 'CHANGES_REQUESTED', 'DISMISSED'} or item['at'] is None:
            continue
        at = dt.datetime.fromisoformat(item['at'].replace('Z', '+00:00')).timestamp()
        prior = opinions.get(item['author'])
        if prior is None or at > prior[0]:
            opinions[item['author']] = (at, item)
        elif at == prior[0] and item['state'] != prior[1]['state']:
            reviews_complete=False;issues.append('Simultaneous conflicting review opinions are ambiguous; inspect the review on GitHub.')
            if item['state'] == 'CHANGES_REQUESTED':
                opinions[item['author']] = (at, item)
    if any(item['state']=='CHANGES_REQUESTED' for _, item in opinions.values()):
        review_status='changes_requested'
    if review_status == 'approved' and not any(item['state']=='APPROVED' and item['current_head'] for _, item in opinions.values()):
        review_status='unknown';reviews_complete=False
        issues.append('No current approval for the observed PR head was available; earlier or superseded review commits are not proof for this version.')
    if not reviews_complete and review_status == 'approved':
        review_status='unknown'
    snapshot['reviews'] = dict(status=review_status, complete=reviews_complete, items=reviews)
    snapshot['issues'] = list(dict.fromkeys(issues))
    snapshot['complete'] = (checks_complete and reviews_complete and not snapshot['issues']
        and mergeable in {'MERGEABLE', 'CONFLICTING'} and merge_state in {'CLEAN', 'DIRTY', 'BLOCKED', 'BEHIND', 'DRAFT', 'HAS_HOOKS', 'UNSTABLE'})
    snapshot['status'], snapshot['next_action'] = decision(snapshot)
    return snapshot


class PRReadiness:
    def __init__(self, work, adapter=None):
        self.work = work
        self.adapter = adapter if adapter is not None else PRReadinessCLI()
        self.directory = work.directory/'pr-readiness'
        self.snapshot_path = self.directory/'snapshot.json'

    def _binding(self):
        publication = GitHubHandoff(self.work)
        receipt = publication._record(publication.receipt_path)
        review = publication._record(publication.review_path)
        if not receipt:
            raise WorkError('A verified recorded pull request is required before checking PR readiness.')
        publication._historical_receipt(receipt, review)
        if type(receipt['number']) is not int or not 1 <= receipt['number'] <= 2**31-1:
            raise WorkError('The recorded PR number is unsupported.')
        return dict(target=str(self.work.target), run_id=self.work.run_id, candidate=receipt['candidate'], commit=receipt['commit'],
            receipt_hash=digest(receipt), review_hash=digest(review), upstream=receipt['upstream'], upstream_id=review['upstream']['id'],
            push_repository=receipt['push_repository'], push_id=review['push_repository']['id'],
            head_ref=receipt['branch'], base_ref=receipt['base'], number=receipt['number'], url=receipt['url'])

    def _context(self):
        result = dict(source=None, remotes_hash=None, issues=[])
        try:
            result['source'] = source_fingerprint(self.work.target)
        except (OSError, ValueError, WorkError):
            result['issues'].append('Current local source could not be compared with the saved observation.')
        try:
            result['remotes_hash'] = digest(GitHubHandoff(self.work)._remotes())
        except (OSError, ValueError, WorkError):
            result['issues'].append('Current remote configuration could not be compared with the saved observation.')
        return result

    @contextlib.contextmanager
    def _locked(self):
        # A pure GitHub read must not claim the source/preview target lock.
        _directory(self.directory, create=True)
        descriptor = os.open(self.directory/'.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        with os.fdopen(descriptor, 'w') as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise WorkError('Another PR readiness check is running. Nothing was replayed.') from None
            try:
                yield
            finally:
                fcntl.flock(stream, fcntl.LOCK_UN)

    def _save(self, path, value):
        _directory(path.parent, create=True)
        if path.is_symlink():
            raise WorkError('PR readiness metadata must not be a symlink.')
        if len(json.dumps(value, ensure_ascii=False).encode()) > MAX_SNAPSHOT:
            raise WorkError('PR readiness observation exceeds its supported size.')
        atomic_json(path, dict(binding=value, hash=digest(value)))

    def _record(self):
        path = self.snapshot_path
        if path.is_symlink():
            raise WorkError('PR readiness metadata must not be a symlink.')
        if not path.exists():
            return None
        _directory(path.parent)
        record = json.loads(_read(path, MAX_SNAPSHOT+1000))
        if not isinstance(record, dict) or not isinstance(record.get('binding'), dict) or record.get('hash') != digest(record['binding']):
            raise WorkError('Saved PR readiness evidence changed. Check again only after inspecting its cache.')
        value = record['binding']
        if (value.get('schema_version') != 1 or value.get('status') not in STATUS_VALUES
                or not isinstance(value.get('binding'), dict) or not isinstance(value.get('context'), dict)
                or type(value.get('complete')) is not bool or not isinstance(value.get('issues'), list)
                or not isinstance(value.get('pr'), dict) or value['pr'].get('url') != value['binding'].get('url')
                or safe_url(value['pr'].get('url')) is None or value.get('next_action', {}).get('url') != value['pr']['url']):
            raise WorkError('Saved PR readiness metadata is malformed.')
        timestamp(value.get('checked_at'))
        for section in ('checks', 'reviews'):
            items = value.get(section, {}).get('items')
            if not isinstance(items, list) or len(items)>PAGE_LIMIT:
                raise WorkError('Saved PR readiness page is malformed.')
            for item in items:
                if not isinstance(item, dict) or item.get('url') is not None and safe_url(item['url']) is None:
                    raise WorkError('Saved PR readiness link is unsafe.')
        if value['complete'] and (value['issues'] or value['checks'].get('complete') is not True or value['reviews'].get('complete') is not True):
            raise WorkError('Saved PR readiness completeness does not match its observed sections.')
        head = value['pr'].get('head_sha')
        if head is not None and (not isinstance(head, str) or not SHA.fullmatch(head)
                or value['pr'].get('candidate_matches') != (head == value['binding'].get('commit'))):
            raise WorkError('Saved PR readiness head identity is inconsistent.')
        expected, action = decision(value)
        if value['status'] != expected or value['next_action'] != action:
            raise WorkError('Saved PR readiness decision does not match its observed facts.')
        return value

    def view(self):
        result = dict(status='not_checked', can_check=False, reason=None, snapshot=None, stale=False, issues=[],
            limitations=['This is a saved GitHub observation, not live status. Only an explicit check reads GitHub.',
                'At most 100 checks and 100 reviews are read. Missing permissions, further pages or unknown mergeability remain incomplete.',
                'Readiness alone grants no merge authority. Use the separate exact PR action review; GitHub repository rules remain authoritative.',
                'Publication, local sync, acceptance and AI capacity are unchanged by a readiness check.',
                'Account and permission observations describe the last explicit query; they are not a live authentication check.'])
        try:
            binding = self._binding()
            result['can_check'] = getattr(self.adapter, 'available', True)
            if not result['can_check']:
                result['reason'] = 'Install GitHub CLI and sign in before checking PR readiness.'
            snapshot = self._record()
            if snapshot is None:
                return result
            if snapshot['binding'] != binding:
                result.update(status='unavailable', stale=True,
                    reason='The recorded PR changed since this cached observation. Check the selected recorded PR again; the earlier cache is preserved.')
                return result
            context = self._context()
            stale = (bool(context['issues']) or context['source'] != snapshot['context'].get('source')
                or context['remotes_hash'] != snapshot['context'].get('remotes_hash'))
            result.update(status='observed', snapshot=snapshot, stale=stale, issues=list(snapshot['issues'])+context['issues'])
            if stale:
                result['reason'] = 'The local project or remote configuration changed since this saved observation. Check explicitly for fresh PR status.'
        except (WorkError, OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            result.update(status='unavailable', reason=str(error), snapshot=None, can_check=False)
        return result

    def check(self):
        binding = self._binding()
        if not getattr(self.adapter, 'available', True):
            raise WorkError('Install GitHub CLI and sign in before checking PR readiness.')
        with self._locked():
            if self._binding() != binding:
                raise WorkError('The recorded PR changed before the readiness check.')
            context = self._context()
            try:
                response = self.adapter.readiness(binding['upstream'], binding['number'])
                snapshot = normalize(response, binding, context)
            except (WorkError, OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
                snapshot = empty_snapshot(binding, context, ['GitHub readiness could not be fully read or its identity could not be verified. Check CLI login, repository access and the recorded PR, then retry explicitly.'])
            if self._binding() != binding:
                raise WorkError('The recorded PR changed during the check. No cached observation was adopted for the new record.')
            self._save(self.directory/'history'/(digest(snapshot)+'.json'), snapshot)
            self._save(self.snapshot_path, snapshot)
        return self.view()
