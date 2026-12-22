"""Explicit, candidate-bound GitHub publication after an accepted local Git save.

This is separate from the deliberately read-only ForgePort. Views never use the
network. A reviewed publication may create exactly one new branch and draft PR;
it cannot overwrite an existing branch, create a repository/fork, or merge.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
import time
from urllib.parse import quote, urlencode

from delivery.accepted_handoff import AcceptedHandoff
from delivery.project_setup import _directory, _read
from delivery.work import WorkError, atomic_json, digest, now

REPOSITORY = re.compile(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}\Z')
SHA = re.compile(r'[a-f0-9]{40}\Z')
MAX_PACK = 128 * 1024 * 1024


def repository_name(value):
    if not isinstance(value, str) or not REPOSITORY.fullmatch(value) or value.split('/')[1] in {'.', '..'}:
        raise WorkError('Use an explicit GitHub repository in owner/name form.')
    return value.lower()


def remote_repository(value):
    if not isinstance(value, str):
        raise WorkError('GitHub remote URL is invalid.')
    match = re.fullmatch(r'(?:https://github\.com/|git@github\.com:)([A-Za-z0-9-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?', value)
    if not match:
        raise WorkError('Use an ordinary github.com HTTPS or git@github.com remote without credentials, query strings or custom transports.')
    return repository_name(match[1])


def field(value, label, maximum, *, multiline=False, empty=False):
    if not isinstance(value, str) or len(value.encode('utf-8')) > maximum:
        raise WorkError(f'{label} exceeds its supported size.')
    value = value.strip()
    if (not value and not empty) or any(ord(char) < 32 and (not multiline or char != '\n') for char in value) or '\x7f' in value:
        raise WorkError(f'Provide a valid {label}.')
    return value


class GitHubCLI:
    """Current user's gh authentication, explicit GitHub API and isolated transport.

    No repository-supplied configuration, hooks, credential helpers, URL rewrites
    or remote push URLs are executed. CLI errors are deliberately not echoed:
    they can contain credentials or private transport details.
    """
    def __init__(self):
        found = shutil.which('gh')
        self.executable = str(Path(found).resolve()) if found else None
        self.available = bool(self.executable)

    def _env(self):
        env = {key: value for key, value in os.environ.items() if key in {
            'PATH', 'HOME', 'LANG', 'LC_ALL', 'TMPDIR', 'TMP', 'TEMP', 'SYSTEMROOT',
            'GH_TOKEN', 'GITHUB_TOKEN', 'GH_CONFIG_DIR', 'HTTPS_PROXY', 'HTTP_PROXY', 'NO_PROXY'}}
        env.update(GH_HOST='github.com', GH_PROMPT_DISABLED='1', GIT_CONFIG_NOSYSTEM='1',
            GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT='0', GIT_PAGER='cat')
        return env

    def _api(self, endpoint, *, payload=None, missing=False):
        if not self.executable:
            raise WorkError('GitHub CLI is not installed. Install gh and sign in with gh auth login before reviewing publication.')
        argv = [self.executable, 'api', '--hostname', 'github.com', '--method', 'POST' if payload is not None else 'GET', endpoint]
        if payload is not None:
            argv += ['--input', '-']
        with tempfile.TemporaryDirectory(prefix='factory-github-api-') as directory:
            result = subprocess.run(argv, input=json.dumps(payload).encode() if payload is not None else None,
                capture_output=True, timeout=30, cwd=directory, env=self._env())
        if result.returncode:
            if missing and re.search(rb'HTTP 404\b', result.stderr):
                return None
            raise WorkError('GitHub could not verify this operation. Check gh authentication, repository access and connectivity; inspect the saved publication before retrying.')
        if len(result.stdout) > 4 * 1024 * 1024:
            raise WorkError('GitHub response exceeds the supported review size.')
        try:
            return json.loads(result.stdout)
        except (ValueError, UnicodeError) as error:
            raise WorkError('GitHub returned an unreadable response.') from error

    def account(self):
        return self._api('user')

    def repository(self, name):
        return self._api('repos/' + repository_name(name))

    def branch(self, repository, branch):
        value = self._api('repos/' + repository_name(repository) + '/git/ref/heads/' + quote(branch, safe=''), missing=True)
        return value.get('object', {}).get('sha') if value else None

    def pulls(self, upstream, push_repository, branch, base):
        query = urlencode(dict(state='all', head=push_repository.split('/')[0] + ':' + branch, base=base, per_page=100))
        return self._api('repos/' + repository_name(upstream) + '/pulls?' + query)

    def pull(self, upstream, number):
        return self._api('repos/' + repository_name(upstream) + '/pulls/' + str(number))

    def create_pull(self, upstream, payload):
        return self._api('repos/' + repository_name(upstream) + '/pulls', payload=payload)

    def push(self, local, commit, repository, branch):
        # Export raw reachable objects, never a checkout or user Git configuration.
        # A separate bare repository provides the transport with only these bytes.
        with tempfile.TemporaryDirectory(prefix='factory-github-push-') as directory:
            root = Path(directory)
            pack = root/'source.pack'
            env = self._env()
            with pack.open('wb') as output:
                command = ['git', '-c', 'core.fsmonitor=false', '-c', 'core.hooksPath=/dev/null',
                    '-C', str(local), 'pack-objects', '--stdout', '--revs']
                process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=output, stderr=subprocess.PIPE, env=env)
                try:
                    process.stdin.write((commit+'\n').encode()); process.stdin.close()
                    deadline = time.monotonic()+60
                    while process.poll() is None:
                        if pack.stat().st_size > MAX_PACK or time.monotonic() >= deadline:
                            raise WorkError('Committed history exceeds the bounded transport export; nothing was pushed.')
                        time.sleep(.05)
                    process.stderr.read(64*1024)
                except BaseException:
                    process.kill(); process.wait(timeout=5); raise
                finally:
                    process.stderr.close()
            if process.returncode or pack.stat().st_size > MAX_PACK:
                raise WorkError('Committed history could not be exported within the publication bound. Use manual Git; nothing was pushed.')
            bare = root/'transport.git'
            def run(args, *, data=None):
                result = subprocess.run(['git', '--no-pager', '-c', 'core.hooksPath=/dev/null',
                    '-c', 'core.fsmonitor=false', *args], input=data, capture_output=True, timeout=60, cwd=root, env=env)
                if result.returncode:
                    raise WorkError('The create-only branch publication was refused or interrupted. Inspect and reconcile its saved state; no overwrite or fallback push was attempted.')
                return result
            run(['init', '--bare', '--template=', str(bare)])
            run(['--git-dir='+str(bare), 'index-pack', '--stdin'], data=pack.read_bytes())
            # Empty expected value is a compare-and-create operation: even if a
            # branch races our read, the lease rejects it. Never use --force or a
            # lease with an existing SHA, and never fall back to a normal push.
            helper = '!' + shlex.quote(self.executable) + ' auth git-credential'
            pushed = run(['--git-dir='+str(bare), '-c', 'credential.helper=', '-c', 'credential.helper='+helper,
                '-c', 'credential.useHttpPath=true', 'push', '--porcelain', '--no-verify',
                '--force-with-lease=refs/heads/'+branch+':',
                'https://github.com/'+repository+'.git', commit+':refs/heads/'+branch])
            if not any(line.startswith(b'*\t') and b'[new branch]' in line for line in pushed.stdout.splitlines()):
                raise WorkError('Git did not confirm a newly created branch. Inspect GitHub state before creating any pull request.')


class GitHubHandoff:
    def __init__(self, work, adapter=None):
        self.work = work
        self.local = AcceptedHandoff(work)
        self.directory = work.directory/'github-handoff'
        self.review_path = self.directory/'review.json'
        self.intent_path = self.directory/'intent.json'
        self.receipt_path = self.directory/'receipt.json'
        self.adapter = adapter if adapter is not None else GitHubCLI()

    def _record(self, path):
        if path.is_symlink():
            raise WorkError('GitHub handoff records must not be symlinks.')
        if not path.exists():
            if path in {self.review_path, self.receipt_path}:
                # Existing-PR updates have their own canonical reviewed records.
                # Normalize successful history for offline readers only; never
                # write create-only authority or change the source PR receipt.
                from delivery.pr_fix_handoff import PRFixHandoff
                recorded = PRFixHandoff(self.work, self.adapter).recorded_publication()
                if recorded is not None:
                    return recorded['review' if path == self.review_path else 'receipt']
            return None
        _directory(path.parent)
        value = json.loads(_read(path, 4*1024*1024))
        if not isinstance(value, dict) or value.get('hash') != digest(value.get('binding')):
            raise WorkError('GitHub handoff record changed. Inspect it before continuing.')
        return value['binding']

    def _save(self, path, value):
        _directory(self.directory, create=True)
        atomic_json(path, dict(binding=value, hash=digest(value)))

    def _remotes(self):
        result = []
        names = self.local._text('remote').splitlines()
        if len(names) > 32:
            raise WorkError('Too many configured remotes for automatic publication.')
        for name in names:
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._/-]{0,99}', name):
                raise WorkError('An unsupported remote name requires manual Git setup.')
            urls = self.local._git('config', '--null', '--get-all', 'remote.'+name+'.url', allow_fail=True).stdout.split(b'\0')
            urls = [item.decode('utf-8') for item in urls if item]
            if len(urls) != 1:
                raise WorkError('Each publication remote must have exactly one unambiguous GitHub URL.')
            result.append(dict(name=name, repository=remote_repository(urls[0]), url=urls[0]))
        return result

    def _publication_index(self, head):
        # Local commits still bind raw index bytes under their exclusive lock.
        # Publication never writes that index: bind the validated staging
        # meaning instead of ctime/mtime/stat-cache bytes refreshed by status.
        self.local._index(head)
        entries = []
        for entry in self.local._git('ls-files', '--stage', '-z').stdout.split(b'\0'):
            if not entry:
                continue
            metadata, separator, path = entry.partition(b'\t')
            parts = metadata.split(b' ')
            if (not separator or not path or len(parts) != 3 or parts[2] != b'0'
                    or parts[0] not in {b'100644', b'100755', b'120000'}
                    or not re.fullmatch(rb'[a-f0-9]{40}|[a-f0-9]{64}', parts[1])
                    or not parts[1].strip(b'0')):
                raise WorkError('Publication requires a normal validated staging index. Inspect its entries manually.')
            entries.append((path, parts[0], parts[1]))
        self.local._index(head)
        canonical = b''.join(path + b'\0' + mode + b'\0' + oid + b'\0' for path, mode, oid in sorted(entries))
        return 'git-stage-entries-v1:' + hashlib.sha256(canonical).hexdigest()

    def _local(self, candidate=None):
        self.local._layout()
        state, files, receipt, current = self.local._accepted(candidate)
        self.local._no_other_work(current)
        head, branch = self.local._head()
        if not head or not SHA.fullmatch(head):
            raise WorkError('Create the accepted local commit before reviewing GitHub publication.')
        index = self._publication_index(head)
        tree = self.local._text('rev-parse', head+'^{tree}')
        if self.local._tree(files) != tree:
            raise WorkError('Create the accepted local commit before reviewing GitHub publication.')
        return dict(candidate=state['expected_fingerprint'], commit=head, tree=tree, local_branch=branch,
            source_fingerprint=current, manifest=self.local._manifest(files), index=index,
            local_receipt_hash=digest(receipt) if receipt else None)

    def _branch(self, value):
        value = field(value, 'feature branch', 180)
        if (not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._/-]*', value)
                or self.local._git('check-ref-format', 'refs/heads/'+value, allow_fail=True).returncode):
            raise WorkError('Choose a valid new feature branch, such as factory/my-task.')
        return value

    def _repository(self, name):
        value = self.adapter.repository(name)
        if (not isinstance(value, dict) or type(value.get('id')) is not int or value['id'] <= 0
                or repository_name(value.get('full_name')) != name
                or type(value.get('private')) is not bool):
            raise WorkError('GitHub repository identity could not be established.')
        default = field(value.get('default_branch'), 'default branch', 180)
        network = (value.get('source') or value.get('parent') or {}).get('id', value['id'])
        if type(network) is not int or network <= 0:
            raise WorkError('GitHub fork network identity is invalid.')
        visibility = value.get('visibility', 'private' if value['private'] else 'public')
        if visibility not in {'public', 'private', 'internal'}:
            raise WorkError('GitHub repository visibility could not be established.')
        return dict(id=value['id'], full_name=value['full_name'], private=value['private'], visibility=visibility,
            default_branch=default, permissions=dict(push=value.get('permissions', {}).get('push') is True),
            network_id=network)

    def _account(self):
        value = self.adapter.account()
        if not isinstance(value, dict) or type(value.get('id')) is not int or value['id'] <= 0 or not re.fullmatch(r'[A-Za-z0-9-]{1,39}', str(value.get('login', ''))):
            raise WorkError('The authenticated GitHub account could not be established.')
        return dict(id=value['id'], login=value['login'])

    def _inspect(self, upstream, push_repository, base, branch, *, permit_branch=False):
        account = self._account()
        up, push = self._repository(upstream), self._repository(push_repository)
        if up['network_id'] != push['network_id'] or not push['permissions']['push']:
            raise WorkError('Choose the upstream repository or an existing writable fork in the same GitHub network.')
        base = base or up['default_branch']
        self._branch(base)
        if branch in {base, up['default_branch'], push['default_branch']}:
            raise WorkError('Publication must use a new feature branch, never a base or default branch.')
        base_sha = self.adapter.branch(upstream, base)
        if not isinstance(base_sha, str) or not SHA.fullmatch(base_sha):
            raise WorkError('The selected upstream base branch could not be verified.')
        branch_sha = self.adapter.branch(push_repository, branch)
        if branch_sha is not None and (not isinstance(branch_sha, str) or not SHA.fullmatch(branch_sha)):
            raise WorkError('Feature branch identity could not be verified.')
        if branch_sha is not None and not permit_branch:
            raise WorkError('That feature branch already exists. Choose a new branch; publication never overwrites it.')
        return dict(account=account, upstream=up, push_repository=push, base=base, base_sha=base_sha), branch_sha

    def _commits(self, base, commit):
        if self.local._git('cat-file', '-e', base+'^{commit}', allow_fail=True).returncode:
            raise WorkError('The upstream base is not in this local history. Update/rebase the repository manually before reviewing publication.')
        if self.local._git('merge-base', '--is-ancestor', base, commit, allow_fail=True).returncode:
            raise WorkError('The selected upstream is unrelated or ahead of this accepted commit. Update/rebase manually; the factory will not rewrite history.')
        shas = self.local._text('rev-list', '--reverse', base+'..'+commit).splitlines()
        if not shas:
            raise WorkError('The accepted commit has no new changes above this upstream base.')
        if len(shas) > 100:
            raise WorkError('More than 100 unpublished commits require manual history review before publication.')
        if len(self.local._text('rev-list', commit).splitlines()) > 4096:
            raise WorkError('Committed history exceeds the supported publication bound; use manual Git.')
        return [dict(sha=sha, subject=self.local._text('show', '-s', '--format=%s', sha)[:400]) for sha in shas]

    def _historical_receipt(self, receipt, review):
        """Validate durable acceptance/publication lineage without current source.

        A later safe project sync must not invalidate an earlier successful PR.
        This read-only validation never authorizes reuse of its publishing review.
        """
        state = self.work.load()
        accepted = state.get('expected_fingerprint')
        acceptance = state.get('acceptance') or {}
        recorded = any(event.get('event') == 'handoff.accepted'
            and event.get('detail', {}).get('candidate') == accepted for event in state.get('events', []))
        if (state.get('status') != 'accepted' or not recorded or not acceptance.get('actor')
                or acceptance.get('candidate') != accepted or not review
                or receipt.get('status') != 'complete' or receipt.get('review_hash') != digest(review)
                or receipt.get('candidate') != accepted or review.get('candidate') != accepted
                or review.get('local', {}).get('candidate') != accepted
                or receipt.get('commit') != review.get('commit')
                or review.get('local', {}).get('commit') != review.get('commit')
                or not isinstance(receipt.get('commit'), str) or not SHA.fullmatch(receipt['commit'])):
            raise WorkError('Recorded publication does not match the saved accepted candidate and review.')
        for key in ('branch', 'base', 'base_sha'):
            if receipt.get(key) != review.get(key):
                raise WorkError('Recorded publication destination does not match its saved review.')
        for key in ('upstream', 'push_repository'):
            if receipt.get(key) != review.get(key, {}).get('full_name'):
                raise WorkError('Recorded publication repository does not match its saved review.')
            repository_name(receipt[key])
        number = receipt.get('number')
        if (type(number) is not int or number < 1
                or receipt.get('url') != 'https://github.com/'+receipt['upstream']+'/pull/'+str(number)
                or not isinstance(receipt.get('actor'), str) or not receipt['actor'].strip()):
            raise WorkError('Recorded publication link or attribution is invalid.')
        local_hash = review['local'].get('local_receipt_hash')
        if local_hash is not None:
            local = self.local._record(self.local.receipt_path)
            if (not local or digest(local) != local_hash or local.get('candidate') != accepted
                    or local.get('commit') != receipt['commit']):
                raise WorkError('The recorded local commit no longer matches publication history.')

    def view(self):
        result = dict(status='not_ready', reason=None, setup_help=None, configured=False, remotes=[],
            defaults=dict(upstream='', push_repository='', base='', branch='factory/'+self.work.run_id, title='', body=''),
            can_review=False, can_publish=False, can_reconcile=False, review=None, receipt=None, historical=False)
        try:
            recorded = self._record(self.receipt_path)
            saved = self._record(self.review_path)
            if saved:
                result['review'] = dict(saved, review_hash=digest(saved))
            if recorded:
                self._historical_receipt(recorded, saved)
                notice = ('This PR was recorded for the accepted version shown here. GitHub updates shows the current project; '
                    'the original acceptance and publication are preserved as history.')
                result.update(status='published', configured=True, receipt=recorded,
                    historical=True, reason=notice, notice=notice)
                result['defaults'].update(upstream=recorded['upstream'], push_repository=recorded['push_repository'],
                    base=recorded['base'], branch=recorded['branch'], title=saved['title'], body=saved['body'])
                return result
            local = self._local()
            remotes = self._remotes(); result['remotes'] = remotes
            origin = next((item for item in remotes if item['name'] == 'origin'), remotes[0] if remotes else None)
            upstream = next((item for item in remotes if item['name'] == 'upstream'), origin)
            state = self.work.load(); receipt = self.local._record(self.local.receipt_path)
            title = (receipt or {}).get('message', state.get('definition', {}).get('request', 'Accepted update')).splitlines()[0][:200]
            result['defaults'].update(upstream=upstream['repository'] if upstream else '',
                push_repository=origin['repository'] if origin else '', title=title,
                body='Accepted local update.\n\nAccepted candidate: '+local['candidate']+'\n\nQA: '+str((state.get('reports', {}).get('qa') or {}).get('summary', 'See the recorded task verification.'))[:3000])
            result['configured'] = bool(remotes)
            if not remotes:
                result.update(status='needs_setup', reason='This project has no configured GitHub remote.',
                    setup_help='Connect this app to its own existing GitHub repository with a published shared baseline. Repository creation and the initial baseline push need a separate review. Do not select a GitHub profile repository just because its name matches the app.')
                return result
            result['configured'] = True
            if not getattr(self.adapter, 'available', True):
                result.update(status='needs_setup', reason='Install GitHub CLI and sign in with gh auth login, then review the destination.')
                return result
            intent = self._record(self.intent_path)
            if intent and intent['status'] != 'complete':
                reconciled = intent.get('phase') in {'reconciled_absent', 'reconciled_branch'}
                result.update(status='branch_published' if intent.get('phase') == 'reconciled_branch' else 'ready' if reconciled else 'needs_inspection',
                    can_publish=reconciled, can_reconcile=not reconciled,
                    reason='The feature branch is published. Explicitly create its draft pull request.' if intent.get('phase') == 'reconciled_branch' else
                    'GitHub state was inspected. Review and explicitly publish again.' if reconciled else
                    'Publication may have partially completed. Inspect GitHub state before any further publication; nothing is replayed automatically.')
                return result
            stale = bool(saved and (saved['local'] != local or saved['remotes_hash'] != digest(remotes)))
            result.update(status='needs_review' if stale else 'ready', can_review=True, can_publish=bool(saved) and not stale,
                reason='Local source, commit or remotes changed. Review the current destination again.' if stale else None)
        except (WorkError, OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            result.update(status='unavailable', reason=str(error), can_review=False, can_publish=False, can_reconcile=False)
        return result

    def review(self, upstream, push_repository, base, branch, title, body):
        from delivery.project_tasks import TaskStore
        if TaskStore(self.work.target).pr_feedback_origin(self.work.run_id) is not None:
            raise WorkError('This feedback task updates its existing PR. Review the separate PR fix handoff instead of creating another PR.')
        upstream, push_repository = repository_name(upstream), repository_name(push_repository)
        branch = self._branch(branch)
        base = field(base, 'base branch', 180, empty=True)
        title, body = field(title, 'pull request title', 200), field(body, 'pull request body', 10000, multiline=True)
        with self.work.locked():
            if self._record(self.receipt_path):
                raise WorkError('This accepted candidate already has a published pull request.')
            intent = self._record(self.intent_path)
            if intent and intent['status'] != 'complete':
                raise WorkError('Inspect and reconcile the existing publication before changing its review.')
            local = self._local()
            remotes = self._remotes(); known = {item['repository'] for item in remotes}
            if upstream not in known or push_repository not in known:
                raise WorkError('Both selected repositories must match explicit, configured GitHub remotes. Set up the correct app repository or existing fork first.')
            requested_base = base
            remote, _ = self._inspect(upstream, push_repository, base, branch)
            commits = self._commits(remote['base_sha'], local['commit'])
            pulls = self.adapter.pulls(upstream, push_repository, branch, remote['base'])
            if not isinstance(pulls, list) or pulls:
                raise WorkError('This branch already has a pull request or its history cannot be verified. Choose a fresh branch.')
            review = dict(local=local, candidate=local['candidate'], commit=local['commit'],
                remotes_hash=digest(remotes), branch=branch, title=title, body=body, requested_base=requested_base,
                commits=commits, commit_count=len(commits), **remote)
            if self._local() != local or digest(self._remotes()) != review['remotes_hash']:
                raise WorkError('Local source or remotes changed during review. Review again.')
            self._save(self.review_path, review)
        return self.view()

    def _reviewed(self, review_hash, candidate=None):
        review = self._record(self.review_path)
        if not review or digest(review) != review_hash or candidate and review['candidate'] != candidate:
            raise WorkError('Review the exact GitHub destination and pull request before publishing.')
        if self._local(candidate) != review['local'] or digest(self._remotes()) != review['remotes_hash']:
            raise WorkError('Local source, commit, staging or remotes changed. Do not publish this stale review.')
        return review

    def _remote_current(self, review, *, permit_branch=False):
        current, branch_sha = self._inspect(repository_name(review['upstream']['full_name']),
            repository_name(review['push_repository']['full_name']), review['base'], review['branch'], permit_branch=permit_branch)
        if any(current[key] != review[key] for key in ('account', 'upstream', 'push_repository', 'base', 'base_sha')):
            raise WorkError('GitHub account, repository, permissions, visibility or base changed. Review the destination again; no publication was authorized for the new state.')
        return branch_sha

    def _pulls(self, review):
        values = self.adapter.pulls(review['upstream']['full_name'], review['push_repository']['full_name'], review['branch'], review['base'])
        if not isinstance(values, list) or len(values) > 1:
            raise WorkError('Pull request state is ambiguous. Inspect it manually; no duplicate is created.')
        return values

    def _verified_pull(self, review, value):
        number = value.get('number') if isinstance(value, dict) else None
        if type(number) is not int or number < 1:
            raise WorkError('The created pull request identity could not be verified.')
        value = self.adapter.pull(review['upstream']['full_name'], number)
        up, push = review['upstream'], review['push_repository']
        expected_url = 'https://github.com/'+up['full_name']+'/pull/'+str(number)
        if (not isinstance(value, dict) or value.get('number') != number or value.get('html_url') != expected_url
                or value.get('draft') is not True or value.get('state') != 'open' or value.get('merged') is True
                or value.get('title') != review['title'] or value.get('body') != review['body']
                or value.get('base', {}).get('ref') != review['base'] or value.get('base', {}).get('sha') != review['base_sha']
                or value.get('base', {}).get('repo', {}).get('id') != up['id']
                or value.get('head', {}).get('ref') != review['branch'] or value.get('head', {}).get('sha') != review['commit']
                or value.get('head', {}).get('repo', {}).get('id') != push['id']):
            raise WorkError('The observed pull request does not match the reviewed draft, repository, base and accepted commit. Inspect it manually; no duplicate is created.')
        return dict(number=number, url=expected_url)

    def _complete(self, review, intent, pull):
        receipt = dict(status='complete', review_hash=digest(review), candidate=review['candidate'], commit=review['commit'],
            upstream=review['upstream']['full_name'], push_repository=review['push_repository']['full_name'],
            branch=review['branch'], base=review['base'], base_sha=review['base_sha'],
            actor=intent['actor'], at=now(), **pull)
        self._save(self.receipt_path, receipt)
        self._save(self.intent_path, dict(intent, status='complete', phase='verified'))

    def publish(self, review_hash, candidate, actor):
        from delivery.project_tasks import TaskStore
        if TaskStore(self.work.target).pr_feedback_origin(self.work.run_id) is not None:
            raise WorkError('This feedback task updates its existing PR. Use its separately reviewed PR fix publication.')
        actor = field(actor, 'reviewer name', 200)
        with self.work.locked():
            review = self._reviewed(review_hash, candidate)
            receipt = self._record(self.receipt_path)
            if receipt:
                if receipt['review_hash'] != review_hash:
                    raise WorkError('Another pull request receipt already exists for this accepted candidate.')
                return self.view()
            intent = self._record(self.intent_path)
            if intent and intent['status'] != 'complete' and intent.get('phase') not in {'reconciled_absent', 'reconciled_branch'}:
                raise WorkError('Inspect and reconcile this publication before any new external action.')
            phase = intent.get('phase') if intent else None
            branch_sha = self._remote_current(review, permit_branch=phase == 'reconciled_branch')
            if phase == 'reconciled_branch' and branch_sha != review['commit']:
                raise WorkError('The reconciled feature branch no longer matches the accepted commit.')
            if self._pulls(review):
                raise WorkError('A pull request already exists. Reconcile it instead of creating another.')
            self._reviewed(review_hash, candidate)
            intent = dict(status='publishing', phase='push_started' if branch_sha is None else 'branch_published',
                review_hash=review_hash, candidate=candidate, commit=review['commit'], actor=actor, at=now())
            self._save(self.intent_path, intent)
            try:
                if branch_sha is None:
                    self.adapter.push(self.work.target, review['commit'], review['push_repository']['full_name'], review['branch'])
                if self.adapter.branch(review['push_repository']['full_name'], review['branch']) != review['commit']:
                    raise WorkError('The feature branch publication could not be confirmed.')
                intent.update(phase='branch_published'); self._save(self.intent_path, intent)
                self._reviewed(review_hash, candidate)
                if self._remote_current(review, permit_branch=True) != review['commit']:
                    raise WorkError('The feature branch changed before pull request creation. Inspect it before continuing.')
                if self._pulls(review):
                    raise WorkError('A pull request appeared during publication. Reconcile it before continuing.')
                intent.update(phase='pr_started'); self._save(self.intent_path, intent)
                payload = dict(title=review['title'], body=review['body'], base=review['base'],
                    head=review['push_repository']['full_name'].split('/')[0]+':'+review['branch'], draft=True, maintainer_can_modify=False)
                if review['push_repository']['id'] != review['upstream']['id']:
                    payload['head_repo'] = review['push_repository']['full_name'].split('/')[1]
                value = self.adapter.create_pull(review['upstream']['full_name'], payload)
                intent.update(phase='pr_verifying'); self._save(self.intent_path, intent)
                pull = self._verified_pull(review, value)
                if self.adapter.branch(review['push_repository']['full_name'], review['branch']) != review['commit']:
                    raise WorkError('The feature branch changed before the pull request receipt was recorded.')
                intent.update(phase='recording_receipt'); self._save(self.intent_path, intent)
                self._complete(review, intent, pull)
            except Exception:
                self._save(self.intent_path, dict(intent, status='uncertain'))
                raise
        return self.view()

    def reconcile(self, review_hash, actor):
        actor = field(actor, 'reviewer name', 200)
        with self.work.locked():
            review = self._reviewed(review_hash)
            receipt = self._record(self.receipt_path)
            if receipt:
                if receipt['review_hash'] != review_hash:
                    raise WorkError('A different publication receipt exists.')
                return self.view()
            intent = self._record(self.intent_path)
            if not intent or intent.get('review_hash') != review_hash:
                raise WorkError('There is no matching interrupted publication to inspect.')
            branch_sha = self._remote_current(review, permit_branch=True)
            values = self._pulls(review)
            if values:
                if branch_sha != review['commit']:
                    raise WorkError('The pull request branch does not match the accepted commit. Manual inspection is required.')
                verified = self._verified_pull(review, values[0])
                if self.adapter.branch(review['push_repository']['full_name'], review['branch']) != review['commit']:
                    raise WorkError('The feature branch changed while reconciling its pull request.')
                self._complete(review, intent, verified)
            else:
                if branch_sha not in {None, review['commit']}:
                    raise WorkError('The feature branch belongs to different work. Do not overwrite or replay publication.')
                self._save(self.intent_path, dict(intent, status='inspected',
                    phase='reconciled_absent' if branch_sha is None else 'reconciled_branch',
                    inspected_at=now(), inspected_by=actor))
        return self.view()
