"""Trusted preview supervisor. Candidate code runs only in an isolated local sandbox.

The controller's stdin pipe is an ownership lease. EOF (including abrupt parent
exit) requests checked teardown; persisted PIDs never confer signal authority.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

LOG_BYTES = 4096
MAX_LOG_FILE = 1024 * 1024
LIFETIME_SECONDS = 2 * 60 * 60


def emit(status, logs, *, url=None, error=None, links=None):
    value = {'status': status, 'url': url, 'error': error, 'logs': logs}
    if links is not None:
        value.update(links)
    try:
        print(json.dumps(value), flush=True)
    except BrokenPipeError:
        pass


def tail(descriptor):
    size = os.fstat(descriptor).st_size
    data = os.pread(descriptor, min(LOG_BYTES, size), max(0, size - LOG_BYTES))
    cut = size > LOG_BYTES
    if size > MAX_LOG_FILE:
        # Child FDs use O_APPEND. Rotating via the retained descriptor cannot be
        # redirected by a candidate replacing the app-local pathname.
        os.ftruncate(descriptor, 0)
        cut = True
    return data.decode('utf-8', errors='replace'), cut


def output_files(app, label):
    descriptors = []
    for suffix in ('stdout', 'stderr'):
        path = app / ('.preview-' + label + '-' + suffix)
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_APPEND | os.O_NOFOLLOW, 0o600)
        descriptors.append(fd)
    return descriptors


def logs_for(descriptors):
    stdout, cut1 = tail(descriptors[0])
    stderr, cut2 = tail(descriptors[1])
    return {'stdout': stdout, 'stderr': stderr, 'truncated': cut1 or cut2}


def supervise(spec_path):
    spec = json.loads(spec_path.read_text())
    core = Path(spec['core']).resolve(strict=True)
    sys.path.insert(0, str(core))
    from adapters.web.runner import copy_starter_dependencies, environment, init_workspace, sandbox, source_bytes, stop
    from delivery.project_preview import _safe_relative, validate_snapshot
    from delivery.work import source_fingerprint
    stop_requested = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop_requested.set())
    signal.signal(signal.SIGINT, lambda *_: stop_requested.set())

    def ownership_pipe():
        try:
            while os.read(0, 1):
                pass
        finally:
            stop_requested.set()
            # Interrupt a trusted dependency-copy helper in this fresh owned
            # supervisor group; candidate servers use separately owned groups.
            os.killpg(os.getpgrp(), signal.SIGTERM)

    threading.Thread(target=ownership_pipe, daemon=True).start()
    children, descriptors = [], []
    logs = {'stdout': '', 'stderr': '', 'truncated': False}
    failure, ready, port = None, False, None
    gateway, links = None, None
    target = Path(spec['target']).resolve(strict=True)
    runtime = spec['runtime']
    begin = time.monotonic()
    workspace = None
    try:
        validate_snapshot(spec)
        lan = spec.get('lan')
        is_quiz_review = spec.get('purpose') == 'review' and runtime.get('review_interface') == 'jul-quiz-v1'
        if lan is not None:
            from adapters.web.participant_gateway import validate_lan
            validate_lan(lan)
            if not is_quiz_review:
                raise ValueError('Phone testing requires the fixed reviewed Jul-quiz interface.')
        if source_fingerprint(target) != spec['source_fingerprint']:
            raise ValueError('Accepted source changed before preview copying.')
        if stop_requested.is_set():
            return
        for tool in runtime['tools'].values():
            path = Path(tool['path'])
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != tool['sha256']:
                raise ValueError('Reviewed preview runtime bytes changed before dispatch.')
        # This tree is controller-owned, separate from the original project and
        # its user data. More-specific app write permission overlays the deny.
        with tempfile.TemporaryDirectory(prefix='delivery-preview-') as temp:
            workspace = Path(temp).resolve()
            app = workspace / 'app'
            init_workspace(app)
            frozen = workspace / 'frozen'
            frozen.mkdir()
            for name, encoded in runtime['files'].items():
                if name not in {'recipe.py', 'manifest.json', 'dependencies.json'}:
                    raise ValueError('Unexpected protected runtime metadata.')
                (frozen / name).write_bytes(bytes.fromhex(encoded))
            for item in spec['files']:
                relative = _safe_relative(item['path'])
                data = source_bytes(target, relative)
                if len(data) != item['bytes'] or hashlib.sha256(data).hexdigest() != item['sha256']:
                    raise ValueError('Accepted source changed while copying preview.')
                destination = app / relative
                destination.parent.mkdir(exist_ok=True, parents=True)
                destination.write_bytes(data)
            if source_fingerprint(target) != spec['source_fingerprint']:
                raise ValueError('Accepted source changed during preview copying.')
            app_frozen = app / '.git/delivery-starter'
            app_frozen.mkdir()
            for name in runtime['files']:
                (app_frozen / name).write_bytes((frozen / name).read_bytes())
            runtime_root = Path(sys.prefix).resolve()
            controller_children = [path.resolve() for path in core.iterdir() if path.resolve() != runtime_root]
            protected = [target, Path(runtime['git_dir']), *controller_children, spec_path.parent.parent]
            # The original Git common directory can differ for worktrees.
            common = subprocess.check_output(['git', '-C', str(target), 'rev-parse', '--path-format=absolute', '--git-common-dir'], text=True).strip()
            protected.append(Path(common))
            env = environment(app)
            # Account/API environment values are not inherited by the app.
            env = {key: value for key, value in env.items() if key not in {'CODEX_HOME', 'NODE_OPTIONS', 'PYTHONPATH', 'PYTHONHOME'}}
            nonce = os.urandom(24).hex()
            env['DELIVERY_SMOKE_TOKEN'] = nonce
            starter = runtime['starter_id']
            python = sys.executable
            if starter != 'local-web-v1':
                emit('preparing', logs)
                copied = copy_starter_dependencies(python, frozen, target, app / 'node_modules', env)
                logs = {'stdout': copied.stdout.decode('utf-8', errors='replace')[-LOG_BYTES:],
                        'stderr': copied.stderr.decode('utf-8', errors='replace')[-LOG_BYTES:],
                        'truncated': len(copied.stdout) > LOG_BYTES or len(copied.stderr) > LOG_BYTES}
                if copied.returncode:
                    raise ValueError('Reviewed dependency copy failed; no installer was run.')
                if stop_requested.is_set():
                    return
                marker = app / '.preview-build-started'
                build = sandbox([python, str(app_frozen / 'recipe.py'), 'compile'], app, marker, protected)
                build_descriptors = output_files(app, 'build')
                descriptors.extend(build_descriptors)
                compiler = subprocess.Popen(build, cwd=app, env=env, stdin=subprocess.DEVNULL,
                                            stdout=build_descriptors[0], stderr=build_descriptors[1], start_new_session=True)
                children.append((compiler, None))
                deadline = time.monotonic() + 180
                while compiler.poll() is None:
                    logs = logs_for(build_descriptors)
                    emit('preparing', logs)
                    if stop_requested.wait(.25):
                        break
                    if time.monotonic() >= deadline:
                        raise ValueError('Preview build reached its bounded timeout.')
                stop(compiler)
                logs = logs_for(build_descriptors)
                if stop_requested.is_set():
                    return
                if compiler.returncode or not marker.is_file():
                    raise ValueError('The isolated accepted-candidate build failed.')
            marker = app / '.preview-server-started'
            # Token is injected by trusted wrapper code, not original app data.
            if starter == 'local-web-v1':
                program = app / 'app.py'
                argv = [python, '-c', "import os,runpy,sys; os.environ['DELIVERY_SMOKE_TOKEN']=sys.argv.pop(1); p=sys.argv[1]; sys.argv=sys.argv[1:]; runpy.run_path(p,run_name='__main__')", nonce, str(program), '--port', '0']
            else:
                argv = [python, '-c', "import os,runpy,sys; os.environ['DELIVERY_SMOKE_TOKEN']=sys.argv.pop(1); p=sys.argv[1]; sys.argv=sys.argv[1:]; runpy.run_path(p,run_name='__main__')", nonce, str(app_frozen / 'recipe.py'), 'serve', '--port', '0']
            command = sandbox(argv, app, marker, protected)
            if lan is not None:
                command.extend(['--join-url', f"http://{lan['address']}:{lan['port']}/"])
            app_descriptors = output_files(app, 'server')
            descriptors.extend(app_descriptors)
            process = subprocess.Popen(command, cwd=app, env=env, stdin=subprocess.DEVNULL,
                                       stdout=app_descriptors[0], stderr=app_descriptors[1], start_new_session=True)
            children.append((process, None))
            deadline = time.monotonic() + (45 if starter != 'local-web-v1' else 15)
            while not stop_requested.is_set():
                logs = logs_for(app_descriptors)
                emit('starting', logs)
                for line in logs['stdout'].splitlines():
                    try:
                        value = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(value, dict) and type(value.get('port')) is int and 0 < value['port'] < 65536:
                        port = value['port']
                        break
                if port is not None:
                    # No proxy/environment URL may redirect this health probe.
                    class NoRedirect(urllib.request.HTTPRedirectHandler):
                        def redirect_request(self, *args, **kwargs):
                            raise ValueError('Preview health redirects are not allowed.')
                    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
                    with opener.open(f'http://127.0.0.1:{port}/health', timeout=3) as response:
                        if response.status != 200 or response.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                            raise ValueError('Owned preview health response was invalid.')
                        health = json.loads(response.read(4096))
                    if not isinstance(health, dict) or health.get('smoke_token') != nonce or not marker.is_file():
                        raise ValueError('Preview listener did not prove this owned invocation.')
                    children[-1] = (process, port)
                    ready = True
                    break
                if process.poll() is not None:
                    raise ValueError('Owned preview exited before readiness.')
                if time.monotonic() >= deadline:
                    raise ValueError('Owned preview startup timed out.')
                stop_requested.wait(.1)
            if ready:
                if is_quiz_review:
                    links = {'host_url': f'http://127.0.0.1:{port}/host',
                             'participant_url': f'http://127.0.0.1:{port}/', 'network_enabled': False, '_ownership_hash': hashlib.sha256(nonce.encode()).hexdigest()}
                if lan is not None:
                    from adapters.web.participant_gateway import ParticipantGateway
                    gateway = ParticipantGateway(lan['address'], lan['port'], port, nonce)
                    gateway.start()
                    gateway.probe()
                    if not gateway.healthy():
                        raise ValueError('The participant gateway did not become ready.')
                    links.update(participant_url=f"http://{lan['address']}:{lan['port']}/", network_enabled=True)
                while not stop_requested.is_set():
                    if process.poll() is not None:
                        raise ValueError('Owned preview server exited; its URL is no longer live.')
                    if gateway is not None:
                        if not gateway.healthy():
                            raise ValueError('The participant gateway exited; its URL is no longer live.')
                        gateway.probe()
                    logs = logs_for(app_descriptors)
                    emit('ready', logs, links=links, url=f'http://127.0.0.1:{port}' + ('/api/message' if starter == 'node-api-ts-v1' else '/'))
                    if time.monotonic() - begin > LIFETIME_SECONDS:
                        raise ValueError('Preview reached its two-hour lifetime. Start a fresh preview when needed.')
                    stop_requested.wait(.5)
            emit('stopping', logs)
            if gateway is not None:
                gateway.stop()
                gateway = None
            cleanup_errors = []
            for child, owned_port in reversed(children):
                try:
                    stop(child, owned_port)
                except Exception as exc:
                    cleanup_errors.append(str(exc))
            children.clear()
            if cleanup_errors:
                raise ValueError('Owned preview cleanup was not confirmed: ' + '; '.join(cleanup_errors))
    except Exception as exc:
        failure = str(exc)[:1200]
    finally:
        cleanup_errors = []
        if gateway is not None:
            try:
                gateway.stop()
            except Exception as exc:
                cleanup_errors.append(str(exc))
        for process, owned_port in reversed(children):
            try:
                stop(process, owned_port)
            except Exception as exc:
                cleanup_errors.append(str(exc))
        for fd in descriptors:
            try:
                os.close(fd)
            except OSError:
                pass
        if cleanup_errors:
            failure = 'Owned preview cleanup was not confirmed: ' + '; '.join(cleanup_errors)[:1000]
        emit('failed' if failure else 'stopped', logs, error=failure)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--spec', required=True, type=Path)
    args = parser.parse_args()
    supervise(args.spec)


if __name__ == '__main__':
    main()
