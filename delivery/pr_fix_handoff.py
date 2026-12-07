"""Separately reviewed fast-forward publication to a feedback task's existing PR.

Views are offline. Each write is accepted-candidate bound and uses an explicit
expected-old-head lease after proving ancestry. No PR creation or merge occurs.
"""
from __future__ import annotations

import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import time

from delivery.github_handoff import GitHubCLI, GitHubHandoff, SHA, MAX_PACK, field, repository_name
from delivery.project_setup import _directory
from delivery.project_tasks import TaskStore
from delivery.pr_readiness import PRReadiness
from delivery.work import Coordinator, WorkError, atomic_json, digest, now


class PRFixCLI(GitHubCLI):
    def push_update(self, local, commit, repository, branch, expected_head):
        repository = repository_name(repository)
        if not SHA.fullmatch(str(commit)) or not SHA.fullmatch(str(expected_head)) or commit == expected_head:
            raise WorkError('Name distinct exact existing and accepted commits before updating a PR.')
        # Repeat ancestry proof at the transport boundary; the explicit lease
        # alone permits rewrites and is never sufficient authorization.
        env = self._env()
        env['GIT_NO_REPLACE_OBJECTS'] = '1'
        proof = subprocess.run(['git', '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false',
            '-C', str(local), 'merge-base', '--is-ancestor', expected_head, commit],
            capture_output=True, timeout=30, env=env)
        if proof.returncode:
            raise WorkError('The accepted fix is not a fast-forward of the reviewed PR head.')
        if subprocess.run(['git', 'check-ref-format', 'refs/heads/'+branch], capture_output=True,
                timeout=10, env=env).returncode or branch.startswith('-'):
            raise WorkError('The existing PR branch is invalid.')
        with tempfile.TemporaryDirectory(prefix='factory-pr-fix-push-') as directory:
            root = Path(directory)
            pack = root/'source.pack'
            with pack.open('wb') as output:
                process = subprocess.Popen(['git', '-c', 'core.fsmonitor=false', '-c', 'core.hooksPath=/dev/null',
                    '-C', str(local), 'pack-objects', '--stdout', '--revs'], stdin=subprocess.PIPE,
                    stdout=output, stderr=subprocess.PIPE, env=env)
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
                raise WorkError('Committed history could not be exported within the publication bound.')
            bare = root/'transport.git'
            def run(args, *, data=None):
                result = subprocess.run(['git', '--no-pager', '-c', 'core.hooksPath=/dev/null',
                    '-c', 'core.fsmonitor=false', *args], input=data, capture_output=True,
                    timeout=60, cwd=root, env=env)
                if result.returncode:
                    raise WorkError('The reviewed PR update was refused or interrupted. Inspect and reconcile its saved state; no fallback push was attempted.')
                return result
            run(['init', '--bare', '--template=', str(bare)])
            run(['--git-dir='+str(bare), 'index-pack', '--stdin'], data=pack.read_bytes())
            # Prove the raw exported graph again in the isolated store. Local
            # grafts/replacement metadata cannot supply ancestry for a write.
            run(['--git-dir='+str(bare), 'merge-base', '--is-ancestor', expected_head, commit])
            helper = '!'+shlex.quote(self.executable)+' auth git-credential'
            pushed = run(['--git-dir='+str(bare), '-c', 'credential.helper=', '-c', 'credential.helper='+helper,
                '-c', 'credential.useHttpPath=true', 'push', '--porcelain', '--no-verify',
                '--force-with-lease=refs/heads/'+branch+':'+expected_head,
                'https://github.com/'+repository+'.git', commit+':refs/heads/'+branch])
            if not any(line.startswith((b' \t', b'+\t')) and b'[rejected]' not in line for line in pushed.stdout.splitlines()):
                raise WorkError('Git did not confirm the reviewed existing-branch update. Reconcile its outcome before continuing.')


class PRFixHandoff:
    def __init__(self, work, adapter=None):
        self.work = work
        self.adapter = adapter if adapter is not None else PRFixCLI()
        self.publication = GitHubHandoff(work, self.adapter)
        self.directory = work.directory/'pr-fix-handoff'
        self.review_path = self.directory/'review.json'
        self.intent_path = self.directory/'intent.json'
        self.receipt_path = self.directory/'receipt.json'

    def _record(self, path):
        return self.publication._record(path)

    def _save(self, path, value):
        _directory(self.directory, create=True)
        if path.is_symlink():
            raise WorkError('PR fix handoff metadata must not be a symlink.')
        atomic_json(path, dict(binding=value, hash=digest(value)))

    def _origin(self):
        origin = TaskStore(self.work.target).pr_feedback_origin(self.work.run_id)
        if origin is None:
            return None
        origin = {key: value for key, value in origin.items() if key != 'feedback'}
        if origin.get('source_run_id') == self.work.run_id:
            raise WorkError('A feedback fix cannot name itself as its original publication.')
        source = Coordinator(self.work.target, origin['source_run_id'])
        if PRReadiness(source)._binding() != origin['binding']:
            raise WorkError('The original recorded PR changed. Review fresh feedback before publishing a fix.')
        if not SHA.fullmatch(str(origin.get('head_sha'))) or not SHA.fullmatch(str(origin.get('base_sha'))):
            raise WorkError('The feedback head or base identity is unavailable.')
        return origin

    def _remote(self, origin, head):
        binding = origin['binding']
        context, branch_sha = self.publication._inspect(repository_name(binding['upstream']), repository_name(binding['push_repository']),
            binding['base_ref'], binding['head_ref'], permit_branch=True)
        if (context['upstream']['id'] != binding['upstream_id'] or context['push_repository']['id'] != binding['push_id']
                or branch_sha != head or context['base_sha'] != origin['base_sha']):
            raise WorkError('The PR repository, branch head or base changed. Check fresh feedback and review a new task before updating it.')
        pr = self.adapter.pull(binding['upstream'], binding['number'])
        if (not isinstance(pr, dict) or type(pr.get('number')) is not int or pr['number'] != binding['number']
                or pr.get('html_url') != binding['url'] or pr.get('state') != 'open' or pr.get('merged') is True
                or pr.get('head', {}).get('repo', {}).get('id') != binding['push_id']
                or pr.get('head', {}).get('ref') != binding['head_ref'] or pr.get('head', {}).get('sha') != head
                or pr.get('base', {}).get('repo', {}).get('id') != binding['upstream_id']
                or pr.get('base', {}).get('ref') != binding['base_ref'] or pr.get('base', {}).get('sha') != origin['base_sha']):
            raise WorkError('The original open PR no longer matches the reviewed feedback. No branch was updated.')
        return context

    def _review(self, review_hash=None, candidate=None, *, current=True):
        review = self._record(self.review_path)
        if not review or (review_hash is not None and digest(review) != review_hash):
            raise WorkError('Review the exact accepted PR fix before publishing.')
        origin = self._origin()
        if review.get('origin') != origin or review.get('expected_head') != origin['head_sha']:
            raise WorkError('The feedback origin changed since this publication review.')
        if candidate is not None and candidate != review['candidate']:
            raise WorkError('The accepted fix candidate changed since this review.')
        state = self.work.load()
        acceptance = state.get('acceptance') or {}
        recorded = any(event.get('event') == 'handoff.accepted' and event.get('detail', {}).get('candidate') == review['candidate']
            for event in state.get('events', []))
        if (state['status'] != 'accepted' or state.get('expected_fingerprint') != review['candidate']
                or acceptance.get('candidate') != review['candidate'] or not acceptance.get('actor') or not recorded):
            raise WorkError('Only the separately accepted fix can update its PR.')
        local_hash = review['local'].get('local_receipt_hash')
        if local_hash is not None:
            local_receipt = self.publication.local._record(self.publication.local.receipt_path)
            if (not local_receipt or digest(local_receipt) != local_hash or local_receipt.get('candidate') != review['candidate']
                    or local_receipt.get('commit') != review['commit']):
                raise WorkError('The recorded local save no longer matches this PR fix review.')
        if current:
            local = self.publication._local(review['candidate'])
            if local != review['local'] or digest(self.publication._remotes()) != review['remotes_hash']:
                raise WorkError('Local source, commit, staging or remotes changed. Review the current accepted fix again.')
        return review

    @staticmethod
    def _visible_review(review):
        return dict(review, review_hash=digest(review)) if review else None

    def _historical_receipt(self, receipt, review):
        if (not review or receipt.get('status') != 'complete' or receipt.get('review_hash') != digest(review)
                or receipt.get('candidate') != review.get('candidate') or receipt.get('commit') != review.get('commit')
                or receipt.get('expected_head') != review.get('expected_head') or receipt.get('url') != review.get('url')):
            raise WorkError('The saved PR update receipt does not match its exact accepted review.')
        self._review(digest(review), receipt['candidate'], current=False)

    def recorded_publication(self):
        """Normalize verified existing-PR history for offline ledger/sync readers.

        Canonical fix metadata stays separate. This does not save a create-only
        review, grant creation authority or rewrite the original PR receipt.
        """
        receipt, review = self._record(self.receipt_path), self._record(self.review_path)
        if receipt is None:
            return None
        self._historical_receipt(receipt, review)
        remote = review['remote']
        compatible_review = dict(review, upstream=remote['upstream'], push_repository=remote['push_repository'],
            account=remote['account'], base=remote['base'], base_sha=remote['base_sha'],
            publication_kind='existing_pr_fix', title='Accepted fix for PR #'+str(review['number']),
            body='Separately accepted and reviewed feedback fix. Original PR publication remains historical.')
        compatible_receipt = dict(receipt, review_hash=digest(compatible_review), base=remote['base'],
            base_sha=remote['base_sha'], publication_kind='existing_pr_fix', fix_review_hash=digest(review))
        return dict(review=compatible_review, receipt=compatible_receipt)

    def view(self):
        result = dict(is_fix=False, status='not_applicable', origin=None, reason=None, review=None, receipt=None,
            can_review=False, can_publish=False, can_reconcile=False)
        try:
            origin = self._origin()
            if origin is None:
                return result
            result.update(is_fix=True, origin=origin, status='needs_local_save')
            review, receipt, intent = (self._record(path) for path in (self.review_path, self.receipt_path, self.intent_path))
            result['review'] = self._visible_review(review)
            if receipt:
                self._historical_receipt(receipt, review)
                result.update(status='published', receipt=receipt)
                return result
            if intent and intent.get('phase') not in {'complete', 'reconciled_absent'}:
                result.update(status='needs_attention', reason='Inspect the saved PR update outcome before retrying.', can_reconcile=True)
                return result
            self.publication._local()
            if not self.adapter.available:
                raise WorkError('Install GitHub CLI and sign in before reviewing this PR update.')
            result.update(status='ready', can_review=True)
            if review:
                try:
                    self._review()
                    result.update(status='reviewed', can_publish=True)
                except WorkError as error:
                    result.update(status='stale', reason=str(error))
        except (WorkError, OSError, ValueError, TypeError, KeyError) as error:
            result.update(reason=str(error), can_review=False, can_publish=False)
        return result

    def review(self):
        with self.work.locked():
            origin = self._origin()
            if origin is None:
                raise WorkError('This accepted run is not linked to recorded PR feedback.')
            if self._record(self.receipt_path):
                return self.view()
            intent = self._record(self.intent_path)
            if intent and intent.get('phase') not in {'complete', 'reconciled_absent'}:
                raise WorkError('Reconcile the saved PR update before preparing another review.')
            local = self.publication._local()
            remotes = self.publication._remotes()
            binding = origin['binding']
            if not any(item['repository'] in {repository_name(binding['upstream']), repository_name(binding['push_repository'])} for item in remotes):
                raise WorkError('Configure the recorded PR repository or fork as a project remote before reviewing its fix.')
            remote = self._remote(origin, origin['head_sha'])
            if self.publication.local._git('merge-base', '--is-ancestor', origin['head_sha'], local['commit'],
                    allow_fail=True, extra_env={'GIT_NO_REPLACE_OBJECTS': '1', 'GIT_CONFIG_GLOBAL': os.devnull}).returncode:
                raise WorkError('The accepted fix is not a fast-forward of the feedback head.')
            commits = self.publication._commits(origin['head_sha'], local['commit'])
            raw_files = self.publication.local._text('diff', '--name-status', '--no-renames', origin['head_sha'], local['commit'])
            files = [dict(status=line.split('\t', 1)[0], name=line.split('\t', 1)[1]) for line in raw_files.splitlines() if '\t' in line]
            review = dict(schema_version=1, origin=origin, expected_head=origin['head_sha'], candidate=local['candidate'],
                commit=local['commit'], local=local, remotes_hash=digest(remotes), remote=remote, commits=commits,
                files=files, branch=binding['head_ref'], number=binding['number'], url=binding['url'], at=now())
            if self.publication._local(local['candidate']) != local or digest(self.publication._remotes()) != review['remotes_hash']:
                raise WorkError('Local source changed while preparing this review.')
            self._save(self.review_path, review)
        return self.view()

    def _receipt(self, review, actor):
        binding = review['origin']['binding']
        receipt = dict(status='complete', review_hash=digest(review), candidate=review['candidate'], commit=review['commit'],
            expected_head=review['expected_head'], number=binding['number'], url=binding['url'], upstream=binding['upstream'],
            push_repository=binding['push_repository'], branch=binding['head_ref'], actor=actor, at=now())
        self._save(self.receipt_path, receipt)
        return receipt

    def publish(self, review_hash, candidate, actor):
        actor = field(actor, 'operator name', 200)
        with self.work.locked():
            receipt = self._record(self.receipt_path)
            if receipt:
                review = self._review(review_hash, candidate, current=False)
                self._historical_receipt(receipt, review)
                return self.view()
            review = self._review(review_hash, candidate)
            intent = self._record(self.intent_path)
            if intent and intent.get('phase') not in {'complete', 'reconciled_absent'}:
                raise WorkError('Reconcile the saved PR update before retrying; publication is never replayed automatically.')
            if self._remote(review['origin'], review['expected_head']) != review['remote']:
                raise WorkError('The GitHub account, permissions or repository context changed. Review the update again.')
            self._review(review_hash, candidate)
            intent = dict(status='publishing', phase='push_started', review_hash=review_hash, actor=actor, at=now())
            self._save(self.intent_path, intent)
            binding = review['origin']['binding']
            try:
                self.adapter.push_update(self.work.target, review['commit'], binding['push_repository'], binding['head_ref'], review['expected_head'])
                self._remote(review['origin'], review['commit'])
                self._receipt(review, actor)
                intent.update(status='complete', phase='complete'); self._save(self.intent_path, intent)
            except Exception as error:
                intent.update(status='needs_attention'); self._save(self.intent_path, intent)
                raise WorkError('The PR update outcome needs inspection. Reconcile it before retrying; no fallback push or PR creation was attempted.') from error
        return self.view()

    def reconcile(self, review_hash, actor):
        actor = field(actor, 'operator name', 200)
        with self.work.locked():
            review = self._review(review_hash, current=False)
            receipt = self._record(self.receipt_path)
            if receipt:
                self._historical_receipt(receipt, review)
                return self.view()
            intent = self._record(self.intent_path)
            if not intent or intent.get('review_hash') != review_hash:
                raise WorkError('There is no matching interrupted PR update to inspect.')
            binding = review['origin']['binding']
            head = self.adapter.branch(binding['push_repository'], binding['head_ref'])
            if head not in {review['expected_head'], review['commit']}:
                raise WorkError('The PR branch contains different work. Inspect it manually; no push is safe to replay.')
            self._remote(review['origin'], head)
            if head == review['commit']:
                self._receipt(review, actor)
                intent.update(status='complete', phase='complete')
            else:
                intent.update(status='not_applied', phase='reconciled_absent')
            intent.update(inspected_by=actor, inspected_at=now()); self._save(self.intent_path, intent)
        return self.view()
