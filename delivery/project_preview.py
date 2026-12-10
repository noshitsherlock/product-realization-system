"""Explicit accepted-candidate previews; observations never grant workflow authority."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import threading
import time

from delivery.project_setup import _directory, _json, _read
from delivery.project_starters import STARTERS
from delivery.work import WorkError, atomic_json, digest, git, now

CORE = Path(__file__).resolve().parent.parent
SUPPORTED = {'local-web-v1', 'react-ts-v1', 'next-ts-v1', 'node-api-ts-v1'}
ACTIVE = {'preparing', 'starting', 'ready', 'stopping'}
MAX_LOG = 4096
MAX_SOURCE_FILES = 256
MAX_SOURCE_BYTES = 8 * 1024 * 1024

# Capture compares owner and destination authority, never monitor bookkeeping.
CAPTURE_IDENTITY_FIELDS = ('status', 'project_id', 'run_id', 'candidate', 'preview_id', 'purpose',
    'review_interface', 'source_fingerprint', 'starter_id', 'kind', 'url', 'host_url',
    'participant_url', 'network_enabled', 'lan')


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def _safe_relative(name):
    if not isinstance(name, str):
        raise WorkError('Invalid accepted source path.')
    path = Path(name)
    denied = {'.git', '.local', '.env', '.codex', '.claude', '.agents', '.ssh', '.aws', '.config',
              '.netrc', '.npmrc', '.git-credentials', 'node_modules', '__pycache__', '.venv', 'venv'}
    if (not isinstance(name, str) or not name or path.is_absolute() or '..' in path.parts
            or any(part in denied or part.startswith('.env.') or part.startswith('.venv') for part in path.parts)
            or path.suffix.lower() in {'.pem', '.key', '.p12', '.pfx'}):
        raise WorkError('Preview cannot copy private, credential-bearing or unsupported source paths.')
    return path


def runtime_snapshot(target, *, verify_tools=False):
    target = Path(target).resolve(strict=True)
    git_dir = Path(git(target, 'rev-parse', '--path-format=absolute', '--git-dir'))
    directory = git_dir / 'delivery-starter'
    marker = directory / 'dependency-transition.json'
    if marker.exists() or marker.is_symlink():
        from delivery.dependency_updates import assert_dependency_consistent
        assert_dependency_consistent(target)
    if not directory.exists() and not directory.is_symlink():
        raise WorkError('This accepted project has no supported protected preview runtime. Use its recorded local run instructions.')
    _directory(directory)
    manifest_bytes = _read(directory / 'manifest.json')
    manifest = json.loads(manifest_bytes)
    if not isinstance(manifest, dict):
        raise WorkError('The protected runtime metadata is invalid.')
    recipe = _read(directory / 'recipe.py', 1024 * 1024)
    starter_id = manifest.get('starter_id', 'local-web-v1')
    if starter_id not in SUPPORTED:
        raise WorkError('This profile has no managed web preview. Use its recorded local run instructions.')
    trusted = CORE / 'starters' / STARTERS[starter_id]['directory'] / 'recipe.py'
    if (recipe != trusted.read_bytes() or manifest.get('recipe_hash') != _hash(recipe)
            or not isinstance(manifest.get('setup_hash'), str) or not re.fullmatch(r'[a-f0-9]{64}', manifest['setup_hash'])):
        raise WorkError('The protected runtime recipe is missing or changed; review its setup before previewing.')
    files = {'recipe.py': recipe.hex(), 'manifest.json': manifest_bytes.hex()}
    tools = {}
    if starter_id != 'local-web-v1':
        inventory = _read(directory / 'dependencies.json', 20 * 1024 * 1024)
        if not isinstance(json.loads(inventory), list):
            raise WorkError('The protected dependency inventory is invalid.')
        files['dependencies.json'] = inventory.hex()
        modules = target / 'node_modules'
        if modules.is_symlink() or not modules.is_dir():
            raise WorkError('Reviewed local dependencies are missing. Complete project setup before previewing.')
        if verify_tools:
            from delivery.project_prerequisites import check_prerequisites
            from delivery.project_setup import FactoryStore
            current = check_prerequisites(starter_id)
            if not current['ready'] or FactoryStore._toolchain(current) != manifest.get('toolchain'):
                raise WorkError('The reviewed local toolchain changed or is unavailable. Review project prerequisites.')
        for name in ('node', 'npm'):
            path = Path(manifest.get('toolchain', {}).get('tools', {}).get(name, ''))
            if not path.is_absolute() or not path.is_file() or not os.access(path, os.X_OK):
                raise WorkError('A reviewed runtime tool is unavailable; no installer was run.')
            resolved = path.resolve(strict=True)
            tools[name] = {'path': str(resolved), 'sha256': _hash(_read(resolved, 128 * 1024 * 1024))}
    python = Path(sys.executable).resolve(strict=True)
    tools['python'] = {'path': str(python), 'sha256': _hash(_read(python, 128 * 1024 * 1024))}
    return {'starter_id': starter_id, 'kind': 'api' if starter_id == 'node-api-ts-v1' else 'web',
            'files': files, 'tools': tools, 'git_dir': str(git_dir)}


def validate_snapshot(snapshot):
    files = snapshot.get('files')
    if not isinstance(files, list) or not files or len(files) > MAX_SOURCE_FILES:
        raise WorkError('Accepted source exceeds the preview file bound or is empty.')
    seen, size = set(), 0
    for item in files:
        relative = str(_safe_relative(item['path']))
        if relative in seen or type(item['bytes']) is not int or item['bytes'] < 0:
            raise WorkError('Invalid accepted preview manifest.')
        seen.add(relative)
        size += item['bytes']
        if not isinstance(item['sha256'], str) or not re.fullmatch(r'[a-f0-9]{64}', item['sha256']):
            raise WorkError('Invalid accepted source identity.')
    if size > MAX_SOURCE_BYTES:
        raise WorkError('Accepted source exceeds the 8 MiB preview copy bound.')


class PreviewManager:
    def __init__(self, state_dir, authorize, max_previews=3, authorize_review=None):
        self.directory = Path(os.path.abspath(state_dir))
        self.authorize = authorize
        self.authorize_review = authorize_review
        self.max_previews = max_previews
        self._lock = threading.RLock()
        self._owned = {}
        self._pool = ThreadPoolExecutor(max_workers=max_previews, thread_name_prefix='accepted-preview')
        self._closed = False

    def _record_path(self, project_id):
        if not isinstance(project_id, str) or not 1 <= len(project_id) <= 120:
            raise WorkError('Invalid preview project identity.')
        return self.directory / (digest(project_id) + '.json')

    def _save(self, record):
        _directory(self.directory, create=True)
        path = self._record_path(record['project_id'])
        if path.is_symlink():
            raise WorkError('Unsafe preview record.')
        record['updated_at'] = now()
        atomic_json(path, record)

    def availability(self, project_id, run_id, candidate, target):
        value = {'project_id': project_id, 'run_id': run_id, 'candidate': candidate, 'status': 'not_started',
                 'supported': False, 'starter_id': None, 'kind': None, 'reason': None, 'url': None}
        try:
            runtime = runtime_snapshot(target)
            value.update(supported=True, starter_id=runtime['starter_id'], kind=runtime['kind'])
        except (WorkError, OSError, ValueError, KeyError) as exc:
            value.update(status='unsupported', reason=str(exc))
        return value

    def status(self, project_id, run_id=None):
        with self._lock:
            owned = self._owned.get(project_id)
            if owned:
                result = json.loads(json.dumps(owned['record']))
            else:
                path = self._record_path(project_id)
                if not path.exists() and not path.is_symlink():
                    return None
                _directory(self.directory)
                result = _json(path)
                if result.get('project_id') != project_id:
                    raise WorkError('Preview record identity changed.')
                if result.get('status') in ACTIVE:
                    result.update(status='interrupted', url=None, error='No owned preview worker is attached to this dashboard. Start is never replayed.')
            if run_id is not None and result.get('run_id') != run_id:
                return None
            return result

    def active(self, project_id):
        with self._lock:
            item = self._owned.get(project_id)
            return bool(item and item['record']['status'] in ACTIVE)

    def _authorize(self, project_id, run_id, candidate, purpose):
        if purpose == 'accepted':
            return self.authorize(project_id, run_id, candidate)
        if purpose != 'review' or self.authorize_review is None:
            raise WorkError('Candidate review preview authorization is unavailable.')
        return self.authorize_review(project_id, run_id, candidate)

    def start(self, project_id, run_id, candidate, *, purpose='accepted', lan=None):
        snapshot = self._authorize(project_id, run_id, candidate, purpose)
        if snapshot.get('candidate') != candidate:
            raise WorkError('The accepted preview candidate changed.')
        validate_snapshot(snapshot)
        runtime = runtime_snapshot(snapshot['target'], verify_tools=True)
        if purpose == 'review':
            if runtime['starter_id'] != 'local-web-v1':
                raise WorkError('Review previews currently support the Python web starter only.')
            from delivery.review_preview import review_interface
            interface = review_interface(snapshot['target'], run_id)
            if interface:
                runtime['review_interface'] = interface
            runtime['review_adapters'] = {name: _hash(_read(CORE / name, 1024 * 1024)) for name in ('adapters/web/preview.py', 'adapters/web/participant_gateway.py')}
        if lan is not None:
            from delivery.review_preview import private_ipv4
            if purpose != 'review' or runtime.get('review_interface') != 'jul-quiz-v1':
                raise WorkError('Phone testing requires the trusted Jul-quiz interface.')
            if not isinstance(lan, dict) or set(lan) != {'address', 'port'} or type(lan['port']) is not int or not 1 <= lan['port'] <= 65535:
                raise WorkError('Invalid reviewed phone listener.')
            if not private_ipv4(lan['address']):
                raise WorkError('Phone testing requires a canonical private IPv4 address.')
        with self._lock:
            if self._closed:
                raise WorkError('Preview manager is closing.')
            if self.active(project_id):
                raise WorkError('This project already has an owned active preview. Stop it before starting another.')
            if sum(item['record']['status'] in ACTIVE for item in self._owned.values()) >= self.max_previews:
                raise WorkError('The local preview limit is reached. Stop another preview first.')
            record = {'status': 'preparing', 'project_id': project_id, 'run_id': run_id, 'candidate': candidate,
                      'source_fingerprint': snapshot['source_fingerprint'], 'starter_id': runtime['starter_id'], 'kind': runtime['kind'],
                      'url': None, 'started_at': now(), 'finished_at': None, 'error': None,
                      'logs': {'stdout': '', 'stderr': '', 'truncated': False}, 'supported': True, 'reason': None,
                      'preview_id': secrets.token_hex(16), 'purpose': purpose, 'lan': lan, 'review_interface': runtime.get('review_interface')}
            self._save(record)
            item = {'record': record, 'snapshot': snapshot, 'runtime': runtime, 'process': None,
                    'stop': threading.Event(), 'future': None}
            self._owned[project_id] = item
            item['future'] = self._pool.submit(self._perform, item)
            return json.loads(json.dumps(record))

    def _perform(self, item):
        from delivery.work import Coordinator
        try:
            with Coordinator(Path(item['snapshot']['target']), item['record']['run_id']).locked():
                self._perform_owned(item)
        except Exception as exc:
            with self._lock:
                item['record'].update(status='failed', url=None, error=str(exc)[:1200], finished_at=now())
                self._save(item['record'])

    def _perform_owned(self, item):
        record, snapshot, runtime = item['record'], item['snapshot'], item['runtime']
        process = None
        try:
            current = self._authorize(record['project_id'], record['run_id'], record['candidate'], record.get('purpose', 'accepted'))
            current_runtime = runtime_snapshot(snapshot['target'], verify_tools=True)
            if record.get('purpose') == 'review' and runtime.get('review_interface'):
                from delivery.review_preview import review_interface
                if review_interface(snapshot['target'], record['run_id']) != runtime['review_interface']:
                    raise WorkError('The trusted review interface changed.')
                current_runtime['review_interface'] = runtime['review_interface']
            if record.get('purpose') == 'review':
                current_runtime['review_adapters'] = {name: _hash(_read(CORE / name, 1024 * 1024)) for name in ('adapters/web/preview.py', 'adapters/web/participant_gateway.py')}
            if current != snapshot or current_runtime != runtime:
                raise WorkError('Accepted source or reviewed runtime changed before preview dispatch.')
            _directory(self.directory, create=True)
            launch = self.directory / ('launch-' + record['preview_id'])
            launch.mkdir(mode=0o700)
            spec = dict(snapshot, runtime=runtime, core=str(CORE), preview_id=record['preview_id'], purpose=record.get('purpose', 'accepted'), lan=record.get('lan'))
            spec_path = launch / 'spec.json'
            atomic_json(spec_path, spec)
            # Supervisor is trusted controller code. Candidate code only enters its managed sandbox.
            process = subprocess.Popen([sys.executable, '-I', '-u', str(CORE / 'adapters/web/preview.py'), '--spec', str(spec_path)],
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                       cwd=CORE, env={key: value for key, value in os.environ.items() if key in {'PATH', 'HOME', 'USER', 'LOGNAME', 'SHELL', 'LANG', 'LC_ALL', 'TMPDIR', 'TMP', 'TEMP', 'CODEX_HOME'}},
                                       text=True, start_new_session=True)
            with self._lock:
                item['process'] = process
                if item['stop'].is_set():
                    process.stdin.close()
            for line in process.stdout:
                if len(line) > 64000:
                    raise WorkError('Preview worker exceeded its bounded status protocol.')
                update = json.loads(line)
                if update.get('status') not in {'preparing', 'starting', 'ready', 'stopping', 'stopped', 'failed'}:
                    raise WorkError('Preview worker returned an invalid state.')
                with self._lock:
                    if '_ownership_hash' in update:
                        identity = update['_ownership_hash']
                        if not isinstance(identity, str) or not re.fullmatch(r'[a-f0-9]{64}', identity):
                            raise WorkError('Invalid private preview ownership identity.')
                        item['ownership_hash'] = identity
                    for key in ('status', 'url', 'host_url', 'participant_url', 'network_enabled', 'error', 'logs'):
                        if key in update:
                            record[key] = update[key]
                    if item['stop'].is_set() and record['status'] not in {'stopped', 'failed'}:
                        record['status'] = 'stopping'
                    if record['status'] != 'ready':
                        record.update(url=None, host_url=None, participant_url=None, network_enabled=False)
                    if record['status'] in {'stopped', 'failed'}:
                        record['finished_at'] = now()
                    self._save(record)
            process.wait(timeout=15)
            if record['status'] not in {'stopped', 'failed'}:
                raise WorkError('Preview worker exited without verified cleanup evidence.')
        except Exception as exc:
            with self._lock:
                record.update(status='failed', url=None, error=str(exc) if isinstance(exc, (WorkError, OSError, ValueError)) else 'Preview stopped unexpectedly; inspect local evidence.', finished_at=now())
                self._save(record)
        finally:
            if process:
                if not process.stdin.closed:
                    process.stdin.close()
                try:
                    process.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    # No arbitrary PID is used: this exact Popen created a fresh session.
                    import signal
                    os.killpg(process.pid, signal.SIGTERM)
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        with self._lock:
                            record.update(status='interrupted', url=None, error='Owned preview cleanup could not be confirmed; inspect local evidence.')
                            self._save(record)
                process.stdout.close()

    def capture_identity(self, project_id, run_id, candidate, preview_id):
        with self._lock:
            item = self._owned.get(project_id)
            if (not item or item['record'].get('purpose') != 'review'
                    or item['record'].get('project_id') != project_id
                    or item['record']['run_id'] != run_id or item['record']['candidate'] != candidate
                    or item['record']['preview_id'] != preview_id or item['record']['status'] != 'ready'
                    or item['record'].get('review_interface') != 'jul-quiz-v1'
                    or not item.get('ownership_hash') or not item.get('process') or item['process'].poll() is not None):
                raise WorkError('The exact ready owned quiz preview is unavailable for capture.')
            return {'record': json.loads(json.dumps({key: item['record'].get(key) for key in CAPTURE_IDENTITY_FIELDS})),
                    'runtime': json.loads(json.dumps(item['runtime'])), 'ownership_hash': item['ownership_hash'],
                    # Volatile controller identity is compared only in memory. It is
                    # never persisted or used to signal a historical PID.
                    'worker_identity': {'pid': item['process'].pid, 'instance': id(item['process'])}}

    def stop(self, project_id, run_id, candidate):
        with self._lock:
            item = self._owned.get(project_id)
            if not item or item['record']['run_id'] != run_id or item['record']['candidate'] != candidate:
                raise WorkError('This dashboard does not own that exact preview. No process was signalled.')
            if item['record']['status'] not in ACTIVE:
                return self.status(project_id, run_id)
            item['stop'].set()
            item['record'].update(status='stopping', url=None)
            self._save(item['record'])
            process = item['process']
            if process and not process.stdin.closed:
                process.stdin.close()
            future = item['future']
        try:
            future.result(timeout=35)
        except TimeoutError:
            raise WorkError('Owned preview shutdown is still uncertain. Inspect it before restarting.') from None
        return self.status(project_id, run_id)

    def restart(self, project_id, run_id, candidate, *, purpose='accepted', lan=None):
        if self.active(project_id):
            result = self.stop(project_id, run_id, candidate)
            if result['status'] != 'stopped':
                raise WorkError('Previous preview cleanup was not confirmed; restart refused.')
        return self.start(project_id, run_id, candidate, purpose=purpose, lan=lan)

    def close(self):
        with self._lock:
            self._closed = True
            records = [item['record'].copy() for item in self._owned.values() if item['record']['status'] in ACTIVE]
        for record in records:
            try:
                self.stop(record['project_id'], record['run_id'], record['candidate'])
            except WorkError:
                pass
        self._pool.shutdown(wait=True, cancel_futures=False)
