"""Exact recovery of observed offline Cargo cache prerequisites, without AI work.

This is not a dependency-update mechanism. The unchanged lock graph, candidate,
frozen diagnostics and operator review bind a separate cache-only operation.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import tomllib

from delivery.project_setup import _directory, _read
from delivery.work import WorkError, atomic_json, digest, now, source_fingerprint

CORE = Path(__file__).resolve().parents[1]
REGISTRY = 'registry+https://github.com/rust-lang/crates.io-index'
OFFLINE = re.compile(r"error: failed to download `([A-Za-z0-9_-]{1,100}) v([0-9][A-Za-z0-9.+-]{0,80})`\n\nCaused by:\n  attempting to make an HTTP request, but --offline was specified\n?\Z")
EFFECTS = ('Download only dependencies already pinned in Cargo.lock from index.crates.io and static.crates.io into the existing local Cargo cache. '
           'Cargo fetch --locked runs in an isolated source snapshot; no build, test, build script, source edit, AI call, repair round, QA or acceptance is started. '
           'All platform dependencies in the locked graph may be downloaded (240-second timeout, at most 1.2 GB cache growth and 128 KB captured Cargo output). '
           'Partial cache downloads remain if interrupted. Frozen checks stay offline and are retried separately.')


def _actor(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 120 or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise WorkError('Name the operator authorizing this exact prerequisite action.')
    return value.strip()


def offline_cargo_failure(work, state):
    """Strictly recognize a complete set of current, hash-verified check failures."""
    checks = state.get('check_results', [])
    if not checks or [c.get('argv') for c in checks] != state['definition']['checks']:
        return None
    found = []
    try:
        from delivery.work import CHECK_DIRECTORY, DIAGNOSTIC_FILE_BYTES
        for record in checks:
            if (record.get('candidate') != state['expected_fingerprint'] or record.get('error')
                    or record.get('guest_started') is not True or type(record.get('returncode')) is not int):
                return None
            if not any(e.get('event') == 'check.finished' and e.get('detail') == record for e in state['events']):
                return None
            relative = record.get('directory', '')
            if not isinstance(relative, str) or not CHECK_DIRECTORY.fullmatch(relative):
                return None
            outputs = {}
            for name in ('stdout', 'stderr'):
                content, identity = work._read_owned(relative + '/' + name + '.txt', DIAGNOSTIC_FILE_BYTES)
                if identity != record.get('output_identity', {}).get(name):
                    return None
                outputs[name] = content.decode('utf-8', errors='strict')
            if record['returncode'] == 0:
                continue
            argv = record['argv']
            if (Path(argv[0]).name not in {'cargo', 'cargo.exe'} or '--offline' not in argv
                    or '--locked' not in argv or len(argv) < 2 or argv[1] not in {'test', 'clippy', 'check', 'build'}
                    or outputs['stdout'].strip()):
                return None
            match = OFFLINE.fullmatch(outputs['stderr'])
            if not match:
                return None
            found.append({'package': match[1], 'version': match[2], 'argv': argv, 'directory': relative})
    except (OSError, ValueError, UnicodeError, WorkError, KeyError, TypeError):
        return None
    if not found:
        return None
    return dict(package=found[0]['package'], version=found[0]['version'], failures=found)


class CheckPrerequisites:
    def __init__(self, work):
        self.work = work
        self.directory = work.directory / 'check-prerequisites'

    def _record(self, path):
        if not path.exists() and not path.is_symlink():
            return None
        value = json.loads(_read(path, 4 * 1024 * 1024))
        if not isinstance(value, dict) or value.get('hash') != digest(value.get('binding')):
            raise WorkError('Prerequisite review or execution record changed; inspect it before continuing.')
        return value['binding']

    def _save(self, path, value):
        _directory(path.parent, create=True)
        atomic_json(path, {'binding': value, 'hash': digest(value)})

    def _eligible(self, state, candidate):
        if (state.get('status') != 'blocked' or state.get('phase') != 'checks'
                or state.get('blocked_kind') not in {'limit', 'prerequisite'} or state.get('inflight')
                or state.get('acceptance') or state.get('closure')):
            raise WorkError('Recover prerequisites only for a stopped, unaccepted checks candidate.')
        self.work._assert_source(state)
        from delivery.qa_dispositions import QADispositions
        scope = QADispositions(self.work)._scope(state)
        if candidate != state['expected_fingerprint']:
            raise WorkError('Candidate changed. Review the current prerequisite again.')
        if state.get('extensions') and state['extensions'][-1].get('approval') is None:
            raise WorkError('Resolve the pending allowance review before prerequisite recovery.')
        failure = offline_cargo_failure(self.work, state)
        if not failure:
            raise WorkError('No exact, current offline Cargo cache failure is available for this recovery.')
        return scope, failure

    def _cargo(self, state, failure):
        from delivery.accepted_handoff import AcceptedHandoff
        target = self.work.target
        for directory in (target, *target.parents, Path.home()):
            for name in ('.cargo/config', '.cargo/config.toml', 'rust-toolchain', 'rust-toolchain.toml'):
                path = directory / name
                if path.exists() or path.is_symlink():
                    raise WorkError('Cargo configuration or toolchain overrides require a separately reviewed prerequisite setup.')
        cargo_home = Path.home() / '.cargo'
        for name in ('config', 'config.toml'):
            if (cargo_home / name).exists() or (cargo_home / name).is_symlink():
                raise WorkError('Custom Cargo home configuration requires separate review.')
        if os.environ.get('CARGO_HOME') or os.environ.get('RUSTUP_HOME') or os.environ.get('RUSTUP_TOOLCHAIN'):
            raise WorkError('Custom Cargo/Rustup locations or toolchains require separate review.')
        _directory(cargo_home)
        for name in ('registry', '.package-cache', '.package-cache-mutate', '.global-cache', '.global-cache-wal', '.global-cache-shm', '.global-cache-journal'):
            if (cargo_home / name).is_symlink():
                raise WorkError('Linked Cargo cache paths require manual inspection.')
        manifest_bytes = _read(target / 'Cargo.toml', 128_000)
        lock_bytes = _read(target / 'Cargo.lock', 2 * 1024 * 1024)
        manifest, lock = tomllib.loads(manifest_bytes.decode()), tomllib.loads(lock_bytes.decode())
        if any(key in manifest for key in ('workspace', 'patch', 'replace')) or not isinstance(manifest.get('package'), dict):
            raise WorkError('Only a standalone Cargo package with an unchanged public-registry lock is supported.')
        package = manifest['package']
        if any(key in package for key in ('workspace', 'links')):
            raise WorkError('Cargo workspace/native-link setup requires separate review.')
        def dependency_tables(value):
            if isinstance(value, dict):
                for key, child in value.items():
                    if key in {'dependencies', 'dev-dependencies', 'build-dependencies'}:
                        if not isinstance(child, dict):
                            raise WorkError('Malformed Cargo dependency table.')
                        for item in child.values():
                            if isinstance(item, dict) and any(k in item for k in ('path', 'git', 'registry', 'registry-index', 'workspace')):
                                raise WorkError('Path, Git, custom registry and inherited dependencies are outside cache recovery.')
                    else:
                        dependency_tables(child)
        dependency_tables(manifest)
        packages = lock.get('package')
        if lock.get('version') not in {3, 4} or not isinstance(packages, list) or not 1 <= len(packages) <= 1024:
            raise WorkError('Cargo.lock is missing or exceeds the supported locked-graph bound.')
        graph, roots, seen = [], 0, set()
        for item in packages:
            name, version = item.get('name'), item.get('version')
            if (not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', name)
                    or not isinstance(version, str) or not re.fullmatch(r'[0-9][A-Za-z0-9.+-]{0,80}', version)
                    or (name, version) in seen):
                raise WorkError('Malformed or duplicate Cargo lock package.')
            seen.add((name, version))
            if not item.get('source'):
                roots += 1
                if name != package.get('name') or version != package.get('version') or item.get('checksum'):
                    raise WorkError('Only the root package may omit a public-registry source.')
                continue
            if item['source'] != REGISTRY or not re.fullmatch(r'[a-f0-9]{64}', str(item.get('checksum', ''))):
                raise WorkError('Every downloaded package must have an exact crates.io checksum; Git and other registries are refused.')
            graph.append({key: item[key] for key in ('name', 'version', 'checksum')})
        if roots != 1 or not graph or any((f['package'], f['version']) not in {(p['name'], p['version']) for p in graph} for f in failure['failures']):
            raise WorkError('The missing archive is not an exact member of this unchanged lock graph.')
        files = AcceptedHandoff(self.work)._files()
        total = sum(item['bytes'] for item in files)
        if total > 64 * 1024 * 1024:
            raise WorkError('Source snapshot exceeds the 64 MB cache-recovery bound.')
        cargo = Path(failure['failures'][0]['argv'][0])
        if not cargo.is_absolute():
            cargo = Path(shutil.which(str(cargo)) or '')
        if not cargo.is_file() or not os.access(cargo, os.X_OK):
            raise WorkError('The approved Cargo executable is unavailable.')
        worker = CORE / 'adapters' / 'cargo' / 'cache.py'
        return dict(manifest_sha256=hashlib.sha256(manifest_bytes).hexdigest(), lock_sha256=hashlib.sha256(lock_bytes).hexdigest(),
            packages=sorted(graph, key=lambda p: (p['name'], p['version'])), cargo=str(cargo),
            cargo_sha256=hashlib.sha256(_read(cargo.resolve(), 32 * 1024 * 1024)).hexdigest(),
            cargo_home=str(cargo_home), worker_sha256=hashlib.sha256(_read(worker, 128_000)).hexdigest(),
            source_manifest=AcceptedHandoff(self.work)._manifest(files),
            command=[str(cargo),'fetch','--locked','--manifest-path','<isolated source snapshot>/Cargo.toml'],
            registry_hosts=['index.crates.io','static.crates.io'],
            bounds={'worker_timeout_seconds':240,'supervisor_timeout_seconds':310,'max_log_bytes':128_000,
                    'max_cache_growth_bytes':1200*1024*1024,'max_snapshot_bytes':64*1024*1024,'max_packages':1024})

    def _basis(self, state, candidate):
        scope, failure = self._eligible(state, candidate)
        cargo = self._cargo(state, failure)
        return dict(target=str(self.work.target), run_id=self.work.run_id, candidate=candidate,
            scope_hash=scope, definition_digest=state['definition_digest'], checks_digest=digest(state['check_results']),
            attempts_digest=digest(state['attempts']), fix_rounds=state['fix_rounds'], limits=self.work.effective_limits(state),
            events_digest=digest(state['events']), failure=failure, cargo=cargo,
            effects=f"Restore the existing {len(cargo['packages'])}-package public crates.io lock graph, including all platform dependencies. " + EFFECTS)

    def _operation(self, journal):
        value = {key: journal.get(key) for key in ('status','actor','started_at','finished_at','output')}
        if journal.get('error'):
            value['error'] = str(journal['error'])[:2000]
        value['result'] = {key: journal.get('result', {}).get(key) for key in ('returncode','guest_started')}
        path = Path(journal['output']) / 'process.json'
        try:
            process = json.loads(_read(path, 4000))
            value['process'] = {key: process.get(key) for key in ('pid','completed','returncode')}
        except (OSError, ValueError, WorkError, TypeError):
            value['process'] = None
        return value

    def view(self):
        result = dict(available=False, status='unavailable', reason=None, candidate=None, package=None, version=None,
            packages_count=0, review=None, can_prepare=False, can_restore=False, can_retry=False, effects=EFFECTS)
        try:
            state = self.work.load()
            _, failure = self._eligible(state, state['expected_fingerprint'])
            result.update(available=True,status='unsupported',candidate=state['expected_fingerprint'],
                          package=failure['package'],version=failure['version'])
            basis = self._basis(state, state['expected_fingerprint'])
            result.update(available=True, status='review', reason='Approved offline checks need an existing locked dependency in the local cache. Engineering cannot repair this prerequisite offline.',
                candidate=state['expected_fingerprint'], package=basis['failure']['package'], version=basis['failure']['version'],
                packages_count=len(basis['cargo']['packages']), can_prepare=True, can_retry=True,
                calls_used=len(state['attempts']), calls_total=basis['limits']['max_invocations'], fixes_used=state['fix_rounds'],effects=basis['effects'])
            review = self._record(self.directory / 'review.json')
            if review and review['basis'] == basis:
                result.update(review=dict(review, review_hash=digest(review)), status='review_ready', can_restore=True, can_prepare=False)
            journal = self._record(self.directory / 'journal.json')
            if journal:
                value = dict(journal)
                # Do not let a journal-provided path read arbitrary host files.
                if Path(value.get('output', '')).parent != self.directory or not Path(value.get('output','')).name.startswith('attempt-'):
                    raise WorkError('Unsafe prerequisite operation evidence path.')
                result['operation'] = self._operation(value)
            if journal and journal['status'] in {'running', 'interrupted'}:
                result.update(status='interrupted', can_prepare=False, can_restore=False, can_retry=False,
                    reason='A cache restoration is unfinished. Inspect its saved process and output; it is not replayed automatically.')
            elif (journal and journal['status'] in {'completed', 'failed'} and journal.get('candidate') == basis['candidate']
                    and review and journal.get('review_hash') == digest(review)):
                result.update(status='restored' if journal['status'] == 'completed' else 'restore_failed', can_restore=False,
                    can_prepare=journal['status'] != 'completed',
                    reason='The locked-cache download finished. Retry the exact approved offline checks separately.' if journal['status'] == 'completed' else 'The cache download failed. Inspect the saved result before preparing another exact review.')
        except (WorkError, OSError, ValueError, KeyError, TypeError) as error:
            result['reason'] = str(error)
        return result

    def review(self, candidate):
        with self.work.locked():
            state = self.work.load(); basis = self._basis(state, candidate)
            journal = self._record(self.directory / 'journal.json')
            if journal and journal['status'] in {'running', 'interrupted'}:
                raise WorkError('Inspect the unfinished cache action; automatic replay is blocked.')
            review = {'basis': basis, 'created_at': now()}
            _directory(self.directory, create=True)
            path = self.directory / 'review.json'
            if path.exists():
                previous = self._record(path)
                archive = self.directory / ('review-' + digest(previous) + '.json')
                if not archive.exists():
                    archive.write_bytes(_read(path, 4 * 1024 * 1024))
            self._save(path, review)
            return dict(review, review_hash=digest(review), **{key: basis[key] for key in ('candidate', 'effects')},
                packages_count=len(basis['cargo']['packages']))

    def _run_fetch(self, spec, output):
        spec_path = output / 'spec.json'; atomic_json(spec_path, spec)
        environment = {key: value for key, value in os.environ.items() if key in {'PATH','HOME','LANG','LC_ALL','TMPDIR','TMP','TEMP','SYSTEMROOT'}}
        with (output / 'stdout.txt').open('xb') as stdout, (output / 'stderr.txt').open('xb') as stderr:
            process = subprocess.Popen([sys.executable, '-I', str(CORE / 'adapters' / 'cargo' / 'cache.py'), '--spec', str(spec_path)],
                cwd=output, env=environment, stdin=subprocess.PIPE, stdout=stdout, stderr=stderr, start_new_session=True)
            atomic_json(output / 'process.json', {'pid': process.pid, 'completed': False})
            try:
                process.wait(timeout=310)
            except BaseException:
                try: os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError: pass
                try: process.wait(timeout=3)
                except subprocess.TimeoutExpired: pass
                try: os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError: pass
                process.wait()
                raise
            finally:
                if process.stdin: process.stdin.close()
                atomic_json(output / 'process.json', {'pid': process.pid, 'completed': process.poll() is not None, 'returncode': process.returncode})
                runtime_output = Path(spec['output'])
                for name in ('cargo-stdout.txt', 'cargo-stderr.txt', 'guest-started', 'result.json'):
                    path = runtime_output / name
                    if path.exists() or path.is_symlink():
                        if name.startswith('cargo-'):
                            descriptor = os.open(path, os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
                            with os.fdopen(descriptor,'rb') as stream:
                                if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                                    raise WorkError('Unsafe Cargo output file.')
                                (output / name).write_bytes(stream.read(64_000))
                        else:
                            (output / name).write_bytes(_read(path, 256_000))
        result_path = output / 'result.json'
        if process.returncode or not result_path.exists():
            raise WorkError('Locked dependency download failed. Inspect its saved bounded output; checks and QA have not run.')
        return json.loads(_read(result_path, 256_000))

    def restore(self, candidate, review_hash, actor):
        actor = _actor(actor)
        with self.work.locked():
            state = self.work.load(); basis = self._basis(state, candidate)
            review = self._record(self.directory / 'review.json')
            if not review or review['basis'] != basis or digest(review) != review_hash:
                raise WorkError('Source, checks, lock graph or prerequisite review changed. Prepare and review it again.')
            previous = self._record(self.directory / 'journal.json')
            if previous and (previous['status'] in {'running','interrupted'} or previous.get('review_hash') == review_hash):
                raise WorkError('This reviewed download was already started. Inspect its saved result; it is never replayed.')
            if previous:
                archive = self.directory / ('journal-' + digest(previous) + '.json')
                if not archive.exists():
                    archive.write_bytes(_read(self.directory / 'journal.json', 4 * 1024 * 1024))
            output = self.directory / ('attempt-' + review_hash[:24]); _directory(output, create=True)
            if any(output.iterdir()):
                raise WorkError('Owned cache attempt already contains evidence; automatic reuse is refused.')
            journal = dict(status='running', candidate=candidate, review_hash=review_hash, actor=actor, started_at=now(), output=str(output))
            try:
                # Sandbox work never sits below the original protected Git/source
                # ancestor. Only bounded evidence returns to control metadata.
                with tempfile.TemporaryDirectory(prefix='delivery-cargo-cache-') as temporary:
                    scratch = Path(temporary).resolve(); snapshot = scratch / 'source'; snapshot.mkdir(mode=0o700)
                    runtime_output = scratch / 'output'; runtime_output.mkdir(mode=0o700)
                    from delivery.accepted_handoff import AcceptedHandoff
                    for item in AcceptedHandoff(self.work)._files():
                        path = snapshot / item['path']; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(item['_data']); path.chmod(item['mode'])
                    if self._basis(state, candidate) != basis:
                        raise WorkError('Source changed while preparing the cache snapshot.')
                    self._save(self.directory / 'journal.json', journal)
                    result = self._run_fetch(dict(core=str(CORE), original=str(self.work.target), original_git=str(self.work.root.parent),
                        target=str(snapshot), output=str(runtime_output), cargo=basis['cargo'], review_hash=review_hash), output)
                if result.get('returncode') != 0 or result.get('guest_started') is not True:
                    raise WorkError('The locked registry-cache fetch did not complete successfully.')
                if source_fingerprint(self.work.target) != candidate or self._cargo(state, basis['failure']) != basis['cargo']:
                    raise WorkError('Original source or reviewed prerequisite inputs changed during download. No success is recorded.')
                journal.update(status='completed', finished_at=now(), result=result)
                self._save(self.directory / 'journal.json', journal)
            except BaseException as error:
                journal.update(status='failed' if isinstance(error, Exception) else 'interrupted', finished_at=now(), error=str(error)[:2000])
                self._save(self.directory / 'journal.json', journal)
                raise
            return self.view()

    def retry(self, candidate, actor):
        actor = _actor(actor)
        with self.work.locked():
            state = self.work.load(); self._basis(state, candidate)
            journal = self._record(self.directory / 'journal.json')
            if journal and journal['status'] in {'running','interrupted'}:
                raise WorkError('Inspect the unfinished dependency download before retrying checks.')
            before_attempts, fixes = len(state['attempts']), state['fix_rounds']
            state.update(status='ready', phase='checks', inflight=None, reason=None, blocked_kind=None, limit_pending=None)
            self.work.save(state, 'checks.prerequisite_retry_requested', {'candidate':candidate, 'actor':actor, 'AI_steps':0, 'repair_rounds':0})
            passed = self.work._checks(state)
            if len(state['attempts']) != before_attempts or state['fix_rounds'] != fixes:
                raise WorkError('Prerequisite retry unexpectedly changed role or repair history.')
            if passed:
                state.update(phase='qa', inflight=None)
                self.work.save(state, 'checks.passed', {'candidate':candidate, 'prerequisite_retry':True})
                self.work._block(state, 'The approved offline checks passed. Collect any required app observations, then explicitly continue to independent QA. No AI step or repair round was used by this retry.', 'prerequisite')
            elif state.get('status') != 'blocked':
                if offline_cargo_failure(self.work, state):
                    self.work._block(state, 'The approved offline checks still need a locked dependency in the local cache. Inspect prerequisite recovery; no engineering or QA was started.', 'prerequisite')
                elif fixes >= self.work.effective_limits(state)['fix_limit']:
                    state['limit_pending'] = {'action':'fix','phase':'checks','reason':'Observed project checks failed.'}
                    self.work._block(state, 'Dependency recovery did not produce passing checks. The saved output now needs source/toolchain review, and no repair round remains. Review repair capacity separately; no engineering or QA was started.', 'limit')
                else:
                    self.work._block(state, 'The approved checks now report a source/toolchain failure rather than a missing cache prerequisite. Inspect the saved output before explicitly resuming the existing repair workflow; no engineering or QA was started.', 'prerequisite')
            return dict(passed=bool(passed), candidate=candidate, AI_steps=0, repair_rounds=0)
