"""Reviewed personal repository bootstrap or matching-history connection.

Views are offline. Each external effect has a durable intent; uncertain effects
require explicit read-only reconciliation before a reviewed continuation.
"""
from __future__ import annotations
import hashlib
import os
import re
import secrets
import stat
import shlex
import subprocess
import tempfile
from delivery.accepted_handoff import MAX_BYTES, MAX_FILE, safe_path
from delivery.github_handoff import GitHubCLI, GitHubHandoff, SHA, field, repository_name
from delivery.project_setup import _directory, _read
from delivery.work import WorkError, digest, now


class GitHubSetupCLI(GitHubCLI):
    def lookup(self, name):
        return self._api('repos/'+repository_name(name), missing=True)

    def branches(self, name):
        return self._api('repos/'+repository_name(name)+'/branches?per_page=100')

    def references(self, name):
        # Read all advertised refs, not only heads: tags/notes are history too.
        name = repository_name(name)
        helper = '!' + shlex.quote(self.executable) + ' auth git-credential'
        with tempfile.TemporaryDirectory(prefix='factory-github-refs-') as directory:
            result = subprocess.run(['git', '-c', 'credential.helper=', '-c', 'credential.helper='+helper,
                '-c', 'credential.useHttpPath=true', 'ls-remote', '--refs', '--',
                'https://github.com/'+name+'.git'], cwd=directory, env=self._env(),
                capture_output=True, timeout=30)
        if result.returncode or len(result.stdout) > 1024*1024:
            raise WorkError('All remote references could not be inspected. Empty history was not assumed.')
        refs = []
        for line in result.stdout.splitlines():
            parts = line.split(b'\t')
            if len(parts) != 2 or not SHA.fullmatch(parts[0].decode('ascii')) or not parts[1].startswith(b'refs/'):
                raise WorkError('The remote reference listing was incomplete or unsupported.')
            refs.append(parts[1].decode('utf-8'))
        return refs

    def create_repository(self, name, private, description):
        return self._api('user/repos', payload=dict(name=name, private=private,
            description=description, auto_init=False))


class GitHubSetup(GitHubHandoff):
    def __init__(self, work, adapter=None):
        super().__init__(work, adapter if adapter is not None else GitHubSetupCLI())
        self.directory = work.directory/'github-setup'
        self.review_path = self.directory/'review.json'
        self.intent_path = self.directory/'intent.json'
        self.receipt_path = self.directory/'receipt.json'

    def _save(self, path, value):
        if path in {self.review_path, self.intent_path, self.receipt_path}:
            archive = self.directory/'history'/path.stem/(digest(value)+'.json')
            _directory(archive.parent, create=True)
            super()._save(archive, value)
        super()._save(path, value)

    def _record(self, path):
        # Setup records have no publication/fix-record fallback.
        if path.is_symlink():
            raise WorkError('GitHub setup metadata must not be linked.')
        if not path.exists():
            return None
        _directory(path.parent)
        import json
        value = json.loads(_read(path, 4*1024*1024))
        if not isinstance(value, dict) or value.get('hash') != digest(value.get('binding')):
            raise WorkError('Saved GitHub setup changed. Inspect its protected records.')
        return value['binding']

    def _config(self):
        path = self.local.git_dir/'config'
        data = _read(path, 1024*1024)
        if not stat.S_ISREG(path.lstat().st_mode) or path.is_symlink():
            raise WorkError('Git configuration must be a regular local file.')
        includes = self.local._git('config', '--local', '--get-regexp', r'^(include|includeif)\.', allow_fail=True)
        if includes.stdout:
            raise WorkError('Included Git configuration needs manual repository connection.')
        return data

    def _snapshot(self):
        result = self._local()
        result['config_hash'] = hashlib.sha256(self._config()).hexdigest()
        result['remotes'] = self._remotes()
        return result

    def _history(self, head):
        shas = self.local._text('rev-list', '--max-count=101', '--reverse', head).splitlines()
        if len(shas) > 100:
            raise WorkError('Initial publication supports at most 100 commits. Review larger history manually.')
        commits, files, blobs = [], {}, {}
        for sha in shas:
            parts = self.local._git('show', '-s', '--format=%s%x00%an%x00%ae%x00%cn%x00%ce', sha).stdout.rstrip(b'\n').decode('utf-8').split('\0')
            if len(parts) != 5:
                raise WorkError('Committed attribution could not be reviewed.')
            subject, author, email, committer, committer_email = [field(p, 'committed attribution', 1000, empty=True) for p in parts]
            commits.append(dict(sha=sha, subject=subject, author=author, email=email, committer=committer, committer_email=committer_email))
            raw = self.local._git('ls-tree', '-r', '-l', '-z', sha).stdout
            if len(raw) > 1024*1024:
                raise WorkError('Committed file history exceeds the setup review limit.')
            for entry in filter(None, raw.split(b'\0')):
                metadata, path = entry.split(b'\t', 1)
                mode, kind, oid, size = metadata.split()
                name = path.decode('utf-8'); safe_path(name)
                if mode not in {b'100644', b'100755'} or kind != b'blob' or int(size) > MAX_FILE:
                    raise WorkError('Historical links, submodules or oversized files require manual publication.')
                blobs[oid] = int(size)
                files[name, oid] = dict(path=name, object=oid.decode(), bytes=int(size))
                if len(files) > 4096 or sum(blobs.values()) > MAX_BYTES:
                    raise WorkError('Committed file history exceeds the bounded setup review.')
        return dict(commits=commits, files=list(files.values()), bytes=sum(blobs.values()))

    def _repo(self, value, name):
        if (not isinstance(value, dict) or type(value.get('id')) is not int or value['id'] <= 0
                or repository_name(value.get('full_name')) != name or type(value.get('private')) is not bool
                or value.get('archived') or value.get('disabled')
                or value.get('visibility', 'private' if value['private'] else 'public') != ('private' if value['private'] else 'public')
                or value.get('permissions', {}).get('push') is not True):
            raise WorkError('The selected repository is unavailable, archived or lacks push access.')
        branch = self._branch(value.get('default_branch'))
        return dict(id=value['id'], full_name=name, private=value['private'], default_branch=branch)

    def _observe_existing(self, name, value):
        repo = self._repo(value, name)
        head = self.adapter.branch(name, repo['default_branch'])
        if head is None:
            if self.adapter.branches(name) != [] or self.adapter.references(name) != []:
                raise WorkError('The default branch is unavailable. Inspect the existing repository manually.')
        elif not isinstance(head, str) or not SHA.fullmatch(head):
            raise WorkError('The remote branch identity could not be verified.')
        return repo, head

    def _terminal(self, intent):
        return not intent or intent.get('status') in {'complete', 'closed'}

    def view(self):
        result = dict(status='unavailable', reason=None, can_review=False, can_execute=False,
            can_reconcile=False, can_close=False, review=None, receipt=None, defaults=dict(mode='create', repository='', visibility='private'))
        try:
            receipt = self._record(self.receipt_path)
            if receipt:
                result.update(status='complete', receipt=receipt)
                return result
            intent = self._record(self.intent_path)
            review = self._record(self.review_path)
            result['review'] = dict(review, review_hash=digest(review)) if review else None
            if review and intent and not self._terminal(intent):
                result['can_close'] = (hashlib.sha256(self._config()).hexdigest() == review['local']['config_hash']
                    and self._remotes() == review['local']['remotes'])
            snapshot = self._snapshot()
            if snapshot['remotes'] and not (intent and not self._terminal(intent)):
                result.update(status='configured', reason='This project already has a remote. Existing publication and update controls remain available.')
                return result
            if not getattr(self.adapter, 'available', True):
                raise WorkError('Install GitHub CLI and sign in before reviewing repository setup.')
            result.update(status='needs_setup', can_review=self._terminal(intent))
            if intent and not self._terminal(intent):
                result.update(status='needs_inspection', can_reconcile=True,
                    reason='Inspect the saved setup outcome before continuing. Nothing is replayed automatically.')
            closed_review = intent and intent.get('status') == 'closed' and intent.get('review_hash') == digest(review)
            if review and not closed_review and snapshot == review['local'] and (self._terminal(intent) or intent.get('status') == 'reconciled'):
                result.update(status='reviewed', can_execute=True, reason=None)
            elif review and result['can_review']:
                result['reason'] = 'Prepare a fresh setup review; the previous attempt was closed locally.' if closed_review else 'Local source, commit or Git configuration changed. Prepare a new setup review.'
        except (WorkError, OSError, ValueError, KeyError, TypeError) as error:
            result.update(status='unavailable', reason=str(error), can_review=False, can_execute=False)
        return result

    def review(self, mode, repository, visibility='private'):
        name = repository_name(repository)
        if mode not in {'create', 'connect'} or visibility not in {'private', 'public'}:
            raise WorkError('Choose create or connect and an explicit repository visibility.')
        with self.work.locked():
            if self._record(self.receipt_path) or not self._terminal(self._record(self.intent_path)):
                raise WorkError('Inspect the existing setup outcome before preparing another review.')
            local = self._snapshot()
            if local['remotes']:
                raise WorkError('A remote is already configured. Factory setup never replaces existing remotes.')
            account = self._account()
            remote = self.adapter.lookup(name)
            marker = 'Created by Factory setup '+secrets.token_hex(16)
            if mode == 'create':
                if name.split('/')[0] != account['login'].lower():
                    raise WorkError('Create repositories under the signed-in personal account. Connect existing organization repositories separately.')
                if remote is not None:
                    raise WorkError('That repository already exists or is inaccessible. Choose Connect an existing repository to inspect it.')
                repo, remote_sha = None, None
                branch = self._branch(local['local_branch'].removeprefix('refs/heads/'))
            else:
                repo, remote_sha = self._observe_existing(name, remote)
                visibility = 'private' if repo['private'] else 'public'
                branch = repo['default_branch']
                if remote_sha and self.local._git('merge-base', '--is-ancestor', remote_sha, local['commit'], allow_fail=True).returncode:
                    raise WorkError('The existing default branch is unrelated, ahead or unavailable locally. No remote was connected. Use a matching repository or update history manually.')
            seed = remote_sha is None
            history = self._history(local['commit']) if seed else dict(commits=[], files=[], bytes=0)
            review = dict(mode=mode, repository=name, visibility=visibility, account=account, local=local,
                remote=repo, remote_sha=remote_sha, branch=branch, seed=seed, description=marker, history=history,
                effects=['Create an empty personal repository'] if mode == 'create' else [])
            if seed:
                review['effects'].append('Publish the reviewed reachable history as the initial baseline; this does not create a PR')
            review['effects'].append('Connect this local project as origin; never replace an existing remote')
            if self._snapshot() != local:
                raise WorkError('The local project changed during setup review. Prepare a fresh review.')
            self._save(self.review_path, review)
        return self.view()

    def _same_local(self, review, attached=False):
        current = self._snapshot()
        expected = dict(review['local'])
        if attached:
            expected['config_hash'] = self._attached_hash(review)
            expected['remotes'] = [dict(name='origin', repository=review['repository'], url=self._url(review))]
        if current != expected:
            raise WorkError('Source, HEAD, staging or Git configuration changed since setup review. No setup effect was replayed.')

    def _url(self, review):
        return 'https://github.com/'+review['repository']+'.git'

    def _suffix(self, review):
        return ('\n[remote "origin"]\n\turl = '+self._url(review)+'\n\tfetch = +refs/heads/*:refs/remotes/origin/*\n').encode()

    def _attached_hash(self, review):
        # Only used while pre-attachment bytes remain available to execute, or
        # compared with the recorded expected hash by reconciliation.
        intent = self._record(self.intent_path) or {}
        return intent.get('attached_config_hash')

    def _attach(self, review, intent):
        self._same_local(review)
        path = self.local.git_dir/'config'; before = self._config(); after = before+self._suffix(review)
        lock = path.with_name('config.lock')
        intent.update(phase='attach_started', attached_config_hash=hashlib.sha256(after).hexdigest())
        self._save(self.intent_path, intent)
        descriptor = os.open(lock, os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW, 0o600)
        owned = os.fstat(descriptor); installed = False
        try:
            with os.fdopen(descriptor, 'wb') as stream:
                stream.write(after); stream.flush(); os.fsync(stream.fileno())
            self._same_local(review)
            os.replace(lock, path); installed = True
        finally:
            if not installed:
                try:
                    current = lock.lstat()
                    if (current.st_dev, current.st_ino) == (owned.st_dev, owned.st_ino): lock.unlink()
                except FileNotFoundError:
                    pass
        self._same_local(review, attached=True)

    def _identity(self, review, raw, intent):
        repo = self._repo(raw, review['repository'])
        if repo['private'] != (review['visibility'] == 'private'):
            raise WorkError('Repository visibility changed. Inspect it manually before continuing.')
        if review['mode'] == 'connect':
            if repo != review['remote']:
                raise WorkError('The reviewed existing repository identity changed.')
        elif (raw.get('description') != review['description'] or
                (raw.get('owner') or {}).get('id') != review['account']['id'] or
                intent.get('repository_id', repo['id']) != repo['id']):
            raise WorkError('The created repository could not be attributed to this exact setup. No effect will be replayed.')
        return repo

    def _complete_setup(self, review, intent):
        self._same_local(review, attached=True)
        receipt = dict(review_hash=digest(review), repository=review['repository'], repository_id=intent['repository_id'],
            visibility=review['visibility'], branch=review['branch'], baseline=review['local']['commit'] if review['seed'] else None,
            remote_sha=review['local']['commit'] if review['seed'] else review['remote_sha'], at=now(), actor=intent['actor'],
            effects=review['effects'])
        self._save(self.receipt_path, receipt); intent.update(status='complete', phase='verified'); self._save(self.intent_path, intent)

    def execute(self, review_hash, actor):
        actor = field(actor, 'your name for repository setup', 200)
        with self.work.locked():
            review = self._record(self.review_path); intent = self._record(self.intent_path)
            if not review or digest(review) != review_hash or self._record(self.receipt_path):
                raise WorkError('A matching uncompleted setup review is required.')
            if intent and intent.get('status') == 'closed' and intent.get('review_hash') == review_hash:
                raise WorkError('This setup attempt was closed locally. Prepare a fresh review before another action.')
            if intent and not self._terminal(intent) and intent.get('status') != 'reconciled':
                raise WorkError('Inspect the interrupted setup before any explicit continuation.')
            self._same_local(review)
            if self._account() != review['account']:
                raise WorkError('The signed-in GitHub account changed. Prepare a fresh review.')
            continuation = intent and intent.get('status') == 'reconciled'
            if not continuation:
                intent = dict(review_hash=review_hash, status='pending', phase='prepared', actor=actor, at=now())
            else:
                if intent['review_hash'] != review_hash:
                    raise WorkError('The interrupted setup belongs to another review.')
                intent.update(status='pending', actor=actor)
            self._save(self.intent_path, intent)
            raw = self.adapter.lookup(review['repository'])
            if review['mode'] == 'create' and not continuation:
                if raw is not None:
                    raise WorkError('A repository now exists at this name. Inspect setup; it will not be overwritten.')
                intent['phase'] = 'create_started'; self._save(self.intent_path, intent)
                raw = self.adapter.create_repository(review['repository'].split('/')[1], review['visibility']=='private', review['description'])
            repo = self._identity(review, raw, intent); intent['repository_id'] = repo['id']; self._save(self.intent_path, intent)
            current = self.adapter.branch(review['repository'], review['branch'])
            if review['seed']:
                if current is None:
                    if self.adapter.branches(review['repository']) != [] or self.adapter.references(review['repository']) != []:
                        raise WorkError('This repository is no longer empty. No baseline will be pushed.')
                    self._same_local(review)
                    intent['phase'] = 'push_started'; self._save(self.intent_path, intent)
                    self.adapter.push(self.work.target, review['local']['commit'], review['repository'], review['branch'])
                elif not continuation or current != review['local']['commit']:
                    raise WorkError('The destination branch changed. No baseline was pushed.')
                if self.adapter.branch(review['repository'], review['branch']) != review['local']['commit']:
                    raise WorkError('Initial baseline could not be verified. Inspect setup outcome.')
            elif current != review['remote_sha']:
                raise WorkError('The reviewed remote branch changed. Nothing was connected.')
            verified_repo = self._identity(review, self.adapter.lookup(review['repository']), intent)
            if review['seed'] and verified_repo['default_branch'] != review['branch']:
                raise WorkError('The published baseline is not the observed default branch. Inspect GitHub before connecting.')
            self._attach(review, intent)
            self._complete_setup(review, intent)
        return self.view()

    def reconcile(self, actor):
        actor = field(actor, 'your name for setup inspection', 200)
        with self.work.locked():
            review, intent = self._record(self.review_path), self._record(self.intent_path)
            if not review or not intent or digest(review) != intent.get('review_hash'):
                raise WorkError('There is no matching interrupted setup to inspect.')
            if self._record(self.receipt_path): return self.view()
            if intent.get('status') == 'closed':
                raise WorkError('This attempt was closed locally. Its authority cannot be reopened by inspection; prepare a fresh setup review.')
            if self._account() != review['account']:
                raise WorkError('Restore the reviewed GitHub account before inspecting setup.')
            attached = self._snapshot()['config_hash'] == intent.get('attached_config_hash')
            self._same_local(review, attached=attached)
            raw = self.adapter.lookup(review['repository'])
            if raw is None:
                raise WorkError('GitHub did not return this repository. A missing or permission-filtered response cannot prove that creation failed. Restore access and inspect again; creation will not replay.')
            repo = self._identity(review, raw, intent); intent['repository_id'] = repo['id']
            current = self.adapter.branch(review['repository'], review['branch'])
            expected = review['local']['commit'] if review['seed'] else review['remote_sha']
            if current != expected and not (review['seed'] and current is None and self.adapter.branches(review['repository']) == [] and self.adapter.references(review['repository']) == []):
                raise WorkError('The remote branch does not match the reviewed setup. Inspect it manually.')
            inspections = intent.setdefault('inspections', [])
            inspections.append(dict(at=now(), actor=actor, remote_sha=current))
            if len(inspections) > 100:
                raise WorkError('Setup inspection history is full. Inspect the protected records manually.')
            if attached:
                if current != expected: raise WorkError('The configured remote has no verified baseline.')
                self._complete_setup(review, intent)
            else:
                intent.update(status='reconciled', phase='inspected'); self._save(self.intent_path, intent)
        return self.view()

    def close_review(self, review_hash, actor):
        """Explicitly abandon local authority, without undoing remote effects."""
        actor = field(actor, 'your name for closing setup', 200)
        with self.work.locked():
            review, intent = self._record(self.review_path), self._record(self.intent_path)
            if (not review or digest(review) != review_hash or not intent
                    or intent.get('review_hash') != review_hash or self._terminal(intent)
                    or self._record(self.receipt_path)):
                raise WorkError('Only the matching interrupted setup can be closed locally.')
            self.local._layout()
            if (hashlib.sha256(self._config()).hexdigest() != review['local']['config_hash']
                    or self._remotes() != review['local']['remotes']):
                raise WorkError('Git configuration changed. Inspect the existing setup instead of closing it.')
            self._save(self.review_path, review)
            self._save(self.intent_path, intent)
            intent.update(status='closed', phase='explicitly_closed', closed_at=now(), closed_by=actor)
            self._save(self.intent_path, intent)
        return self.view()
