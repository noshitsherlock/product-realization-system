"""Model-free readiness checks for the local tester alpha.

Only the explicit sandbox probe executes a reviewed command, in a disposable
repository. CLI output and credentials are never copied into public diagnostics.
"""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile


MIN_PYTHON = (3, 11)
PROBE_TIMEOUT = 10
MAX_PROBE_OUTPUT = 65_536


def _environment():
    # Read-only CLI probes need the normal login location, not API secrets.
    allowed = {'PATH', 'HOME', 'CODEX_HOME', 'TMPDIR', 'TMP', 'TEMP', 'SHELL',
               'USER', 'LOGNAME', 'LANG', 'LC_ALL', 'LC_CTYPE', 'SYSTEMROOT', 'SystemRoot'}
    return {key: value for key, value in os.environ.items() if key in allowed}


def _probe(argv, *, timeout=PROBE_TIMEOUT, cwd=None):
    """Bound process lifetime, captured output and owned descendants on timeout."""
    with tempfile.TemporaryFile() as output:
        try:
            process = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL,
                                       stdout=output, stderr=subprocess.STDOUT,
                                       env=_environment(), start_new_session=True)
        except OSError:
            return None, ''
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            if os.name == 'posix':
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            else:
                process.kill()
            process.wait(timeout=2)
            return None, ''
        if os.name == 'posix':
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        output.seek(0)
        return process.returncode, output.read(MAX_PROBE_OUTPUT).decode('utf-8', errors='replace')


def _workspace(path):
    if path is None:
        return False, 'No creation workspace selected.', 'Choose an existing folder with --workspace /absolute/path.'
    path = Path(path).expanduser().absolute()
    for component in (path, *path.parents):
        if component.is_symlink():
            return False, 'The creation workspace contains a symlink.', 'Use its canonical real directory path.'
    if not path.is_dir():
        return False, 'The creation workspace is not an existing directory.', 'Create a folder for generated projects, then pass its canonical path.'
    try:
        with tempfile.TemporaryFile(dir=path) as stream:
            stream.write(b'delivery-readiness')
            stream.flush()
    except OSError:
        return False, 'The creation workspace is not writable.', 'Choose a writable folder owned by your account.'
    return True, 'The existing creation workspace is writable.', ''


def _sandbox_probe(check_executor):
    """Check real loopback binding and protected Git metadata, without a model."""
    with tempfile.TemporaryDirectory(prefix='delivery-readiness-') as name:
        target = Path(name).resolve() / 'probe'
        target.mkdir()
        code, _ = _probe(['git', 'init', '--quiet', str(target)])
        if code != 0:
            return False
        marker = target / 'guest.started'
        # A JSON line can be mimicked by a host failure. Require the guest marker
        # and a successful command that proves both capabilities inside it.
        program = (
            "import pathlib,socket; "
            "s=socket.socket();s.bind(('127.0.0.1',0));s.close(); "
            "p=pathlib.Path('.git')/'delivery-write-must-fail'; "
            "exec(\"try:\\n p.write_text('forbidden')\\nexcept PermissionError:\\n pass\\nelse:\\n raise SystemExit(7)\"); "
            "print('delivery-readiness-ok')"
        )
        try:
            argv = check_executor.check_command([sys.executable, '-c', program], target, marker,
                                               network_mode='loopback')
            code, output = _probe(argv, timeout=30, cwd=target)
        except (OSError, ValueError):
            return False
        return (code == 0 and marker.is_file() and marker.read_bytes() == b'started'
                and 'delivery-readiness-ok' in output
                and not (target / '.git' / 'delivery-write-must-fail').exists())


def doctor(settings, workspace: Path | None, check_sandbox=False, *, port=8765, binary='codex', check_executor=None, check_browser=False, runtime_preflight=None, execution_preflight=None):
    """Return safe, machine-readable readiness; never invoke a model or log in."""
    checks = []

    def add(identifier, label, status, message, remediation=''):
        checks.append({'id': identifier, 'label': label, 'status': status,
                       'message': message, 'remediation': remediation})

    system = platform.system()
    if system == 'Darwin':
        add('platform', 'Operating system', 'passed', 'macOS is the first supported tester-alpha platform.')
    elif system == 'Linux':
        add('platform', 'Operating system', 'warning', 'Linux runtime is not yet verified for this tester alpha.',
            'Use macOS for the verified alpha path; direct dashboard use on Linux remains experimental.')
    else:
        add('platform', 'Operating system', 'failed', 'This alpha requires the Unix execution and locking boundary.',
            'Use macOS. Native Windows support is not implemented.')
    python_ok = sys.version_info >= MIN_PYTHON
    add('python', 'Python', 'passed' if python_ok else 'failed',
        'Python 3.11 or newer is available.' if python_ok else 'Python 3.11 or newer is required.',
        '' if python_ok else 'Install Python 3.11+ and run ./start again.')
    dependencies_ok = all(importlib.util.find_spec(name) is not None for name in ('yaml', 'jsonschema'))
    add('dependencies', 'Python dependencies', 'passed' if dependencies_ok else 'failed',
        'PyYAML and jsonschema are installed.' if dependencies_ok else 'Required Python dependencies are missing.',
        '' if dependencies_ok else 'Run ./start to install the declared requirements into this checkout’s .venv.')

    git_path = shutil.which('git')
    git_ok = bool(git_path and _probe([git_path, '--version'])[0] == 0)
    add('git', 'Git', 'passed' if git_ok else 'failed', 'Git is available.' if git_ok else 'Git is unavailable.',
        '' if git_ok else 'Install Git and make it available on PATH.')
    workspace_ok, message, remediation = _workspace(workspace)
    add('workspace', 'Creation workspace', 'passed' if workspace_ok else 'failed', message, remediation)

    port_ok = type(port) is int and 0 <= port <= 65535
    if port_ok:
        try:
            with socket.socket() as listener:
                # Match the dashboard server (allow_reuse_address): closed connections still in
                # TIME_WAIT after a restart must not fail the check; a live listener still does.
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                listener.bind(('127.0.0.1', port))
                listener.listen()
        except OSError:
            port_ok = False
    add('port', 'Dashboard listener', 'passed' if port_ok else 'failed',
        'A local dashboard listener can be opened.' if port_ok else 'The selected local port is unavailable or invalid.',
        '' if port_ok else 'Keep the existing dashboard if it is yours, or choose another port with --port 0. No process was stopped.')

    path = shutil.which(binary)
    version_ok = False
    capabilities_ok = False
    if path:
        code, output = _probe([path, '--version'])
        version_ok = code == 0 and re.search(r'\bcodex(?:-cli)?\s+\d+\.\d+\.\d+', output) is not None
        if version_ok:
            exec_code, exec_help = _probe([path, 'exec', '--help'])
            sandbox_code, sandbox_help = _probe([path, 'sandbox', '--help'])
            features_code, features = _probe([path, 'features', 'list'])
            capabilities_ok = (exec_code == sandbox_code == features_code == 0
                               and all(flag in exec_help for flag in ('--ignore-user-config', '--output-schema', '--json', '--sandbox'))
                               and '--permission-profile' in sandbox_help and '--enable' in sandbox_help
                               and re.search(r'^network_proxy\s', features, re.MULTILINE) is not None)
    add('codex', 'Codex CLI', 'passed' if version_ok else 'failed',
        'Codex CLI is installed.' if version_ok else 'A usable Codex CLI installation was not found.',
        '' if version_ok else 'Install the official Codex CLI and ensure codex is on PATH. The launcher does not install it.')
    add('capabilities', 'Protected execution capabilities', 'passed' if capabilities_ok else 'failed',
        'Structured output, isolated configuration and named sandbox profiles are available.' if capabilities_ok else
        'This CLI is missing a required execution or sandbox capability.',
        '' if capabilities_ok else 'Update Codex CLI. The factory needs exec --ignore-user-config/--output-schema and named sandbox permissions with network_proxy.')

    preflight = settings.preflight()
    claude_mode = settings.public_view().get('harness') == 'claude-code'
    claude_path = shutil.which('claude') if claude_mode else None
    runtime = None
    if claude_mode:
        from delivery.execution.readiness import runtime_diagnostic
        runtime = runtime_diagnostic(claude_path, settings, runtime_preflight)
        claude_ok = runtime['status'] == 'ready'
        add('claude', 'Claude Code runtime', 'passed' if claude_ok else 'failed',
            runtime['message'], runtime['remediation'])
        add('claude-confinement', 'Whole-process confinement',
            'passed' if runtime['confinement'] == 'verified' else 'failed',
            'The Claude process and descendants are externally confined.' if runtime['confinement'] == 'verified' else
            'Whole-process confinement is unavailable or unverified.',
            '' if runtime['confinement'] == 'verified' else runtime['remediation'])
        credential_ok = runtime['auth'] == 'ready'
        message = 'Selected Claude authentication is available. This setup check makes no model request.' if credential_ok else 'Selected Claude authentication is missing, expired or unverified.'
        remediation = '' if credential_ok else runtime['remediation']
    elif settings.public_view().get('provider') == 'codex-login':
        credential_ok = bool(path and version_ok and _probe([path, 'login', 'status'])[0] == 0)
        message = 'Codex reports an existing login.' if credential_ok else 'Codex does not report a usable existing login.'
        remediation = '' if credential_ok else 'Run codex login in your terminal, then rerun the doctor. This check never starts login.'
    else:
        credential_ok = bool(preflight.get('ready'))
        message = preflight['message']
        remediation = '' if credential_ok else 'Set the selected API-key environment variable in your terminal before starting the dashboard.'
    add('credentials', 'Selected AI credentials', 'passed' if credential_ok else 'failed', message, remediation)

    if check_sandbox:
        eligible = system in {'Darwin', 'Linux'} and dependencies_ok and git_ok and capabilities_ok and check_executor is not None
        sandbox_ok = bool(eligible and _sandbox_probe(check_executor))
        add('sandbox', 'Model-free sandbox probe', 'passed' if sandbox_ok else 'failed',
            'A disposable sandbox allowed loopback binding and denied Git metadata writes.' if sandbox_ok else
            'No protected check runner was supplied for the requested probe.' if check_executor is None else
            'The disposable sandbox probe could not prove loopback access and protected metadata.',
            '' if sandbox_ok else 'Use delivery doctor --check-sandbox with its configured check runner; review OS sandbox support and Codex installation. No unsandboxed fallback or model call was made.')
    else:
        add('sandbox', 'Model-free sandbox probe', 'not_run', 'No sandbox command was executed.',
            'Use --check-sandbox before your first build to exercise the protected local check runner.')
    if check_browser:
        from delivery.browser_toolkit import probe_toolkit
        browser = probe_toolkit()
        add('browser', 'Managed browser toolkit', 'passed' if browser['available'] and browser['verified'] else 'failed', browser['message'], browser['remediation'])
    else:
        add('browser', 'Managed browser toolkit', 'not_run', 'No browser was launched.', 'Use --check-browser to verify the managed Chromium installation.')
    if execution_preflight is not None:
        try:
            startup = execution_preflight()
            if (not isinstance(startup, dict) or type(startup.get('ready')) is not bool
                    or any(not isinstance(startup.get(key), str) or len(startup[key]) > 2000
                           or any(ord(char) < 32 or ord(char) == 127 for char in startup[key])
                           for key in ('code', 'message', 'remediation'))):
                raise ValueError('Unsafe runtime diagnostic')
        except (ValueError, OSError):
            startup = {'ready': False, 'message': 'Model-free protected runtime startup could not be verified.',
                       'remediation': 'Review the selected CLI installation and run doctor again.'}
        add('execution-startup', 'Model-free protected startup', 'passed' if startup['ready'] else 'failed', startup['message'], startup['remediation'])
    failed = any(check['status'] == 'failed' for check in checks)
    limited = any(check['status'] == 'warning' for check in checks)
    return {'ready': not failed and not limited, 'status': 'blocked' if failed else 'limited' if limited else 'ready',
            'checks': checks, 'execution': dict(settings.public_view(), **({'runtime': runtime} if runtime is not None else {})),
            'model_called': False, 'provider_connection_verified': False,
            'sandbox_verified': any(check['id'] == 'sandbox' and check['status'] == 'passed' for check in checks),
            'browser_verified': any(check['id'] == 'browser' and check['status'] == 'passed' for check in checks)}
