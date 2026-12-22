"""Fixed local browser observer. Plans contain no executable code or argv.

The trusted parent never imports candidate modules. App and browser each run in
their own local-only Codex sandbox; only private runtime copies are writable.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import time
import traceback
from urllib.parse import urlsplit
import urllib.request
import uuid

ENV_KEYS = {'PATH', 'HOME', 'USER', 'LOGNAME', 'SHELL', 'LANG', 'LC_ALL', 'LC_CTYPE', 'TMPDIR', 'TMP', 'TEMP', 'CODEX_HOME'}

# Fixed capture-only observer, installed before candidate scripts. All clicks
# count, including synthetic .click() duplicates; isTrusted stays explicit.
ACTIVATION_OBSERVER = r"""(() => {
  const limit = 128, events = [];
  let total = 0;
  const identity = Array.from(crypto.getRandomValues(new Uint32Array(4))).join('-');
  const attribute = Element.prototype.getAttribute;
  const closest = Element.prototype.closest;
  const text = Object.getOwnPropertyDescriptor(Node.prototype, 'textContent').get;
  const identify = element => ({
    tag: element.tagName.slice(0, 20),
    id: (attribute.call(element, 'id') || '').slice(0, 80),
    name: (attribute.call(element, 'aria-label') || text.call(element) || attribute.call(element, 'value') || '').trim().slice(0, 80)
  });
  window.addEventListener('click', event => {
    const element = event.target instanceof Element ? closest.call(event.target, 'button,input[type="button"],input[type="submit"],input[type="reset"]') : null;
    if (!element) return;
    total += 1;
    if (events.length < limit) events.push({sequence: total, type: 'click', is_trusted: event.isTrusted === true, target: identify(element)});
  }, true);
  Object.defineProperty(window, '__deliveryActivationRead', {configurable: false, writable: false,
    value: () => ({document_id: identity, total, limit, events: events.map(event => ({...event, target: {...event.target}}))})});
})()"""
ACTIVATION_READ = '() => typeof window.__deliveryActivationRead === "function" ? window.__deliveryActivationRead() : null'


def activation_snapshot(page):
    try:
        value = page.evaluate(ACTIVATION_READ)
        return value if isinstance(value, dict) else None
    except Exception:
        return None


def activation_delta(before, after, key):
    result = {'key': key, 'complete': False,
              'measurement': 'Button click events during reviewed key-down/key-up dispatch through the post-action snapshot; no application callback count is inferred.'}
    if (not before or not after or before.get('document_id') != after.get('document_id')
            or type(before.get('total')) is not int or type(after.get('total')) is not int):
        return dict(result, reason='The observation document changed or the activation observer was unavailable.')
    start, end = before['total'], after['total']
    events = [event for event in after.get('events', []) if start < event.get('sequence', -1) <= end]
    if start < 0 or end < start or end > after.get('limit', 0) or len(events) != end - start:
        return dict(result, reason='The bounded activation buffer cannot establish a complete interval.', click_count=max(0, end - start))
    trusted = sum(event.get('is_trusted') is True for event in events)
    return dict(result, complete=True, click_count=end-start, trusted_click_count=trusted,
                synthetic_click_count=len(events)-trusted,
                events=[{key: value for key, value in event.items() if key != 'sequence'} for event in events])

# Trusted observer code, never supplied by a model or the reviewed plan. These
# measurements describe the page; they do not add acceptance assertions.
DOM_OBSERVATION = """() => {
  const name = element => {
    const ids = (element.getAttribute('aria-labelledby') || '').split(/\\s+/).slice(0, 8);
    const labelled = ids.map(id => document.getElementById(id)?.textContent || '').join(' ').trim();
    return (labelled || element.getAttribute('aria-label') || element.innerText || element.title || '').trim().slice(0, 80);
  };
  const dimension = value => Number.isFinite(value) ? Math.round(value * 100) / 100 : null;
  const active = document.activeElement;
  const isButton = active instanceof HTMLButtonElement;
  const style = isButton ? getComputedStyle(active) : null;
  const scrollWidth = Math.max(document.documentElement.scrollWidth, document.body?.scrollWidth || 0);
  return {
    viewport_width: dimension(window.innerWidth), viewport_height: dimension(window.innerHeight),
    document_width: dimension(scrollWidth),
    no_horizontal_overflow: Number.isFinite(scrollWidth) && Number.isFinite(window.innerWidth) ? scrollWidth <= window.innerWidth : null,
    buttons: Array.from(document.querySelectorAll('button')).slice(0, 16).map(button => {
      const rect = button.getBoundingClientRect();
      return {name: name(button), width: dimension(rect.width), height: dimension(rect.height)};
    }),
    active_button: isButton ? {name: name(active), focus_visible: active.matches(':focus-visible'),
      outline_width: style.outlineWidth.slice(0, 40), outline_style: style.outlineStyle.slice(0, 40),
      outline_color: style.outlineColor.slice(0, 80), box_shadow: style.boxShadow.slice(0, 160)} : null
  };
}"""


# Fixed observer code. No plan-supplied JavaScript is interpolated. The shim is
# installed in every frame before app code; memory belongs to its case context.
# Neither the simulated API nor legacy execCommand can reach the OS clipboard.
MEMORY_CLIPBOARD = r"""mode => {
  const memory = window.__deliveryMemoryClipboard;
  if (typeof memory !== 'function') throw Error('Memory clipboard binding unavailable');
  const denied = () => Promise.reject(new DOMException('Clipboard access denied', 'NotAllowedError'));
  const clipboard = mode === 'unavailable' ? undefined : Object.freeze({
    writeText: mode === 'denied' ? denied : async value => { await memory('write', String(value)); },
    readText: mode === 'denied' ? denied : async () => memory('read')
  });
  for (const owner of [Navigator.prototype, navigator]) {
    Object.defineProperty(owner, 'clipboard', {value: clipboard, writable: false, configurable: false});
  }
  Object.defineProperty(window, '__deliveryClipboardIsolation', {value: mode, writable: false, configurable: false});
  const original = Document.prototype.execCommand;
  Object.defineProperty(Document.prototype, 'execCommand', {configurable: false, writable: false,
    value: function(command, ...args) {
      const operation = String(command);
      if (['copy', 'cut', 'paste'].includes(operation.trim().toLowerCase())) return false;
      return original.call(this, operation, ...args);
    }});
}"""
CLIPBOARD_READ = '() => navigator.clipboard.readText()'
CLIPBOARD_ISOLATION_CHECK = r"""() => {
  const mode = window.__deliveryClipboardIsolation;
  const descriptor = Object.getOwnPropertyDescriptor(navigator, 'clipboard');
  const native = Object.getOwnPropertyDescriptor(Navigator.prototype, 'clipboard');
  const legacy = Object.getOwnPropertyDescriptor(Document.prototype, 'execCommand');
  const modes = ['available', 'unavailable', 'denied'];
  if (!modes.includes(mode) || !descriptor || descriptor.configurable || descriptor.writable ||
      !native || native.configurable || native.writable || native.value !== descriptor.value ||
      !legacy || legacy.configurable || legacy.writable ||
      (mode === 'unavailable' ? descriptor.value !== undefined : !Object.isFrozen(descriptor.value))) return null;
  if (['copy', 'cut', 'paste'].some(command => document.execCommand(command) !== false)) return null;
  return mode;
}"""
CLOCK_EPOCH = '2024-01-01T00:00:00.000Z'


def memory_clipboard_binding(mode='available'):
    if mode not in {'available', 'unavailable', 'denied'}:
        raise ValueError('Unsupported simulated clipboard mode.')
    text = ''
    def binding(_source, operation, value=None):
        nonlocal text
        if mode != 'available':
            raise ValueError('Simulated clipboard access is unavailable or denied.')
        if operation == 'write' and isinstance(value, str):
            if len(value) > 64_000:
                raise ValueError('Simulated clipboard text exceeds 64000 characters.')
            text = value
            return None
        if operation == 'read' and value is None:
            return text
        raise ValueError('Unsupported simulated clipboard text operation.')
    return binding


def install_case_controls(page, case, *, isolated_clipboard=False, clipboard_preinstalled=False):
    """Install reviewed controls before the worker's automatic first navigation."""
    controls = {}
    clipboard_mode = 'unavailable' if isolated_clipboard else None
    for step in case['steps']:
        if step['action'] == 'clock_install':
            page.clock.install(time=CLOCK_EPOCH)
            page.clock.pause_at(CLOCK_EPOCH)
            controls['clock'] = 'paused browser virtual time'
        elif step['action'] == 'clipboard_mode':
            mode = step['value']
            if mode not in {'available', 'unavailable', 'denied'}:
                raise ValueError('Unsupported simulated clipboard mode.')
            clipboard_mode = mode
            controls['clipboard'] = 'simulated memory text API: ' + mode
        else:
            break
    if clipboard_mode is not None and not clipboard_preinstalled:
        page.expose_binding('__deliveryMemoryClipboard', memory_clipboard_binding(clipboard_mode))
        page.add_init_script('(' + MEMORY_CLIPBOARD + ')(' + json.dumps(clipboard_mode) + ')')
    return controls


def install_context_clipboard(context, case):
    mode = next((step['value'] for step in case['steps'] if step['action'] == 'clipboard_mode'), 'unavailable')
    if mode not in {'available', 'unavailable', 'denied'}:
        raise ValueError('Unsupported simulated clipboard mode.')
    # Context registration precedes new_page, so popups and every frame inherit
    # the guard too; closing a popup after its scripts run is insufficient.
    context.expose_binding('__deliveryMemoryClipboard', memory_clipboard_binding(mode))
    context.add_init_script('(' + MEMORY_CLIPBOARD + ')(' + json.dumps(mode) + ')')


def prepare_case_page(page, case, *, isolated_clipboard=False, clipboard_preinstalled=False):
    controls = install_case_controls(page, case, isolated_clipboard=isolated_clipboard, clipboard_preinstalled=clipboard_preinstalled)
    modes = [step['value'] for step in case['steps'] if step['action'] == 'clipboard_mode']
    mode = modes[0] if modes else 'unavailable' if isolated_clipboard else None
    if mode is not None:
        # An empty browser-owned document executes init scripts before any app
        # navigation. Missing/broken installation fails before candidate code
        # can call a native clipboard API. Never read or probe the OS clipboard.
        page.goto('about:blank', wait_until='domcontentloaded', timeout=5000)
        if page.evaluate(CLIPBOARD_ISOLATION_CHECK) != mode:
            raise ValueError('Clipboard isolation was not installed; refusing to load candidate code.')
    return controls


def observe_dom(page):
    try:
        return page.evaluate(DOM_OBSERVATION)
    except Exception:
        return {'viewport_width': None, 'viewport_height': None, 'document_width': None,
                'no_horizontal_overflow': None, 'buttons': None, 'active_button': None,
                'error': 'DOM measurements unavailable.'}


def case_outcome(case_id, viewports):
    """What actually happened to one case: its own failure, or that it never ran."""
    for view in viewports:
        found = (view.get('results') or {}).get(case_id)
        if found and found.get('status') != 'passed':
            return f"{view['name']} failed: {' '.join((found.get('error') or 'assertion failed').split())}"
    ran = [view['name'] for view in viewports if case_id in (view.get('results') or {})]
    if not ran:
        return 'not run (stopped after an earlier failure)'
    return 'passed in ' + '+'.join(ran) + (' only' if len(ran) < 2 else '')


def case_status(case_id, viewports, *, trustworthy=True):
    """Keep case observations separate from another case's overall failure."""
    if not trustworthy:
        return 'blocked'
    results = [view.get('results', {}).get(case_id) for view in viewports]
    if any(isinstance(result, dict) and result.get('status') == 'failed' for result in results):
        return 'failed'
    if ({view.get('name') for view in viewports} == {'narrow', 'desktop'} and len(viewports) == 2
            and all(isinstance(result, dict) and result.get('status') == 'passed' for result in results)):
        return 'passed'
    return 'blocked'


def case_evidence(case_id, viewports, passed, *, status=None):
    """Compact actual measurements for the coordinator's 500-character context."""
    parts = ['semantic=' + (status or ('passed' if passed else 'failed')) + ('' if passed else ' (' + case_outcome(case_id, viewports) + ')')]
    for view in viewports:
        metrics = view.get('metrics', {}).get(case_id) or {}
        samples = [item for item in metrics.get('keyboard_activation', [])
                   if item.get('key') in {'Enter', 'Space'} or item.get('click_count') or not item.get('complete')]
        if samples:
            parts.append(view['name'] + ':pressClicks=' + ','.join(
                f"{item.get('key')}:{item.get('click_count', 'unknown')}(native={item.get('trusted_click_count', '?')},script={item.get('synthetic_click_count', '?')},complete={item.get('complete')})"
                for item in samples[:4]))
    for name in ('narrow', 'desktop'):
        view = next((view for view in viewports if view['name'] == name), {'name': name})
        metrics = view.get('metrics', {}).get(case_id)
        if not metrics:
            parts.append(view['name'] + ': metrics=null')
            continue
        buttons = metrics.get('buttons')
        buttons = 'null' if buttons is None else ','.join(
            f"{item['name'][:16]}:{item['width']}x{item['height']}" for item in buttons[:4])
        focuses = metrics.get('keyboard_focus')
        focus = next((item['active_button'] for item in reversed(focuses or []) if item.get('active_button')), None)
        focus_text = 'null' if focus is None else (f"{focus['name'][:16]}:fv={focus['focus_visible']} "
                     f"outline={focus['outline_width']}/{focus['outline_style']}/{focus.get('outline_color', 'null')[:32]}")
        parts.append(f"{view['name']}:{metrics.get('viewport_width')}x{metrics.get('viewport_height')} "
                     f"doc={metrics.get('document_width')} noOverflow={metrics.get('no_horizontal_overflow')} "
                     f"buttons=[{buttons}] keyFocus={focus_text}")
    return '; '.join(parts)[:500]


def write(path, value):
    temporary = path.with_suffix(path.suffix + '.new')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2))
    temporary.replace(path)


def read(path, limit=1_000_000):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > limit:
        raise ValueError('Unsafe or oversized runtime evidence.')
    return json.loads(path.read_text())


def environment(workspace):
    result = {key: value for key, value in os.environ.items() if key in ENV_KEYS}
    temporary = workspace / '.runtime-tmp'
    temporary.mkdir(exist_ok=True)
    result.update(TMPDIR=str(temporary), TMP=str(temporary), TEMP=str(temporary), PYTHONDONTWRITEBYTECODE='1')
    result['PLAYWRIGHT_BROWSERS_PATH'] = str(Path(sys.prefix) / 'delivery-browsers')
    return result


def init_workspace(path):
    path.mkdir()
    empty = path / '.empty-template'
    empty.mkdir()
    subprocess.run(['git', 'init', '-q', f'--template={empty}', str(path)], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)


def source_bytes(target, relative):
    """Walk source through no-follow descriptors before reading any bytes."""
    descriptor = os.open(target, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for component in relative.parts[:-1]:
            child = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        file_descriptor = os.open(relative.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=descriptor)
        with os.fdopen(file_descriptor, 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > 8 * 1024 * 1024:
                raise ValueError('Unsafe source-copy file.')
            return stream.read(8 * 1024 * 1024 + 1)
    finally:
        os.close(descriptor)


def copy_starter_dependencies(python, starter_root, target, destination, env):
    # The bundle is outside the product's .git/delivery-starter layout. Bind
    # source explicitly while retaining the frozen metadata as authority.
    # Isolated Python excludes product-local import hooks from this host step.
    program = ("import runpy,sys; from pathlib import Path; "
               "ns=runpy.run_path(sys.argv[1]); fn=ns['copy_dependencies']; "
               "fn.__globals__.update(ROOT=Path(sys.argv[2]),META=Path(sys.argv[1]).parent); "
               "fn(sys.argv[3])")
    return subprocess.run([python, '-I', '-c', program, str(starter_root / 'recipe.py'),
                           str(target), str(destination)], cwd=target, env=env,
                          stdin=subprocess.DEVNULL, capture_output=True, timeout=180)


def sandbox(argv, workspace, marker, protected):
    from adapters.codex.executor import CodexExecutor
    command = CodexExecutor().check_command(argv, workspace, marker, network_mode='loopback')
    # Explicit read overlays prevent inherited /tmp allowances from exposing the
    # original source/controller or the other worker's workspace.
    read_roots = {Path('/tmp'), Path('/private/tmp'), Path(tempfile.gettempdir()).resolve(), Path(sys.prefix).resolve()}
    filesystem = {str(path): 'read' for path in read_roots}
    for path in protected:
        filesystem[str(Path(path).resolve())] = 'deny'
    for name in ('.codex', '.claude', '.ssh', '.aws', '.config', '.netrc', '.npmrc',
                 '.git-credentials', '.gnupg', '.kube', '.docker', '.azure',
                 'Library/Keychains', 'Library/Application Support/Google/Chrome',
                 'Library/Application Support/Firefox', 'Library/Safari'):
        path = Path.home() / name
        filesystem[str(path.resolve())] = 'deny'
    if os.environ.get('CODEX_HOME'):
        filesystem[str(Path(os.environ['CODEX_HOME']).resolve())] = 'deny'
    # The reviewed Python environment is software, not operator state. It may
    # be nested below the denied core checkout, so its explicit read entry is
    # more specific than the checkout denial.
    filesystem[str(Path(sys.prefix).resolve())] = 'read'
    filesystem[str(workspace)] = 'write'
    filesystem[str(workspace / '.git')] = 'read'
    if (workspace / 'node_modules').is_dir():
        filesystem[str(workspace / 'node_modules')] = 'read'
    table = ','.join(json.dumps(path) + '=' + json.dumps(mode) for path, mode in sorted(filesystem.items()))
    profile = ('permissions.delivery-checks={extends=":workspace",network={enabled=true,'
               'allow_local_binding=true,domains={}},filesystem={' + table + '}}')
    for index, value in enumerate(command):
        if value.startswith('permissions.delivery-checks='):
            command[index] = profile
            break
    else:
        raise ValueError('The protected browser sandbox profile could not be constructed.')
    return command


def _group_alive(group):
    snapshot = subprocess.run(['ps', '-axo', 'pgid=,stat='], check=True,
                              capture_output=True, text=True, timeout=3)
    for line in snapshot.stdout.splitlines():
        fields = line.split()
        if len(fields) != 2 or not fields[0].isdigit():
            raise ValueError('Owned process-group cleanup could not be inspected.')
        if int(fields[0]) == group and not fields[1].startswith('Z'):
            return True
    return False


def stop(process, port=None):
    # Darwin may reject a duplicate killpg after the owned group has exited.
    # Inspect actual group membership; never suppress EPERM for live children.
    if not getattr(process, '_delivery_stopped', False):
        def terminate(sig):
            try:
                os.killpg(process.pid, sig)
            except ProcessLookupError:
                pass
            except PermissionError:
                if process.poll() is None or _group_alive(process.pid):
                    raise

        if process.poll() is None or _group_alive(process.pid):
            terminate(signal.SIGTERM)
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            pass
        if _group_alive(process.pid):
            terminate(signal.SIGKILL)
        process.wait(timeout=3)
        for _ in range(30):
            if not _group_alive(process.pid):
                break
            time.sleep(.025)
        else:
            raise ValueError('An owned process group did not terminate during cleanup.')
        process._delivery_stopped = True
    if port:
        for _ in range(30):
            with socket.socket() as connection:
                connection.settimeout(.1)
                if connection.connect_ex(('127.0.0.1', port)) != 0:
                    return
            time.sleep(.05)
        raise ValueError('An owned application listener did not close during cleanup.')


def readonly_storage(app, on, saved_modes):
    local = app / '.local'
    if local.is_symlink():
        raise ValueError('Copied local storage became a symlink.')
    if on:
        if saved_modes:
            raise ValueError('Copied local storage is already read-only.')
        if not local.is_dir():
            raise ValueError('The reviewed read-only test needs copied .local storage to exist first.')
        entries = [local, *local.rglob('*')]
        for path in entries:
            info = path.lstat()
            if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
                raise ValueError('Copied local storage contains an unsupported file.')
            saved_modes.append((path, stat.S_IMODE(info.st_mode)))
        for path, mode in reversed(saved_modes):
            path.chmod(mode & ~0o222)
    else:
        for path, mode in saved_modes:
            if path.exists() and not path.is_symlink():
                path.chmod(mode)
        saved_modes.clear()


def worker(config_path):
    config = read(config_path)
    workspace = config_path.parent
    os.environ['PLAYWRIGHT_BROWSERS_PATH'] = str(Path(sys.prefix) / 'delivery-browsers')
    from playwright.sync_api import sync_playwright, expect
    observed, screenshots, errors, rejected = [], [], [], []
    origin = config['origin']
    sequence = 0

    def control(case_index, step_index, operation):
        nonlocal sequence, origin
        sequence += 1
        request = workspace / f'control-{sequence}.json'
        response = workspace / f'response-{sequence}.json'
        write(request, {'sequence': sequence, 'case': case_index, 'step': step_index, 'operation': operation})
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if response.exists():
                result = read(response)
                if result.get('error'):
                    raise ValueError(result['error'])
                origin = result.get('origin', origin)
                return
            time.sleep(.05)
        raise ValueError('The owned application control did not finish in time.')

    def locator(page, target):
        if target['by'] == 'label':
            return page.get_by_label(target['name'], exact=True)
        if target['by'] == 'text':
            return page.get_by_text(target['name'], exact=True)
        if target['name']:
            return page.get_by_role(target['role'], name=target['name'], exact=True)
        return page.get_by_role(target['role'])

    with sync_playwright() as runtime:
        def launch_browser():
            return runtime.chromium.launch(headless=True, downloads_path=str(workspace / '.downloads'),
                                           args=['--disable-background-networking', '--single-process', '--no-zygote'])
        browser = launch_browser()
        def new_context(storage_state=None):
            options = {'storage_state': storage_state} if storage_state is not None else {}
            context = browser.new_context(viewport=config['viewport'], permissions=[], service_workers='block', accept_downloads=False, **options)
            context.add_init_script(ACTIVATION_OBSERVER)
            def route(request):
                parsed = urlsplit(request.request.url)
                current = urlsplit(origin)
                if parsed.scheme in {'http', 'https'} and parsed.scheme == current.scheme and parsed.netloc == current.netloc:
                    request.continue_()
                else:
                    rejected.append(request.request.url[:500])
                    request.abort()
            context.route('**/*', route)
            context.route_web_socket('**/*', lambda websocket: websocket.close())
            context.on('page', lambda page: page.on('popup', lambda popup: popup.close()))
            return context
        context = new_context()
        try:
            for case_index, case in enumerate(config['plan']['cases']):
                isolated_clipboard = config['plan']['schema_version'] >= 3
                if isolated_clipboard:
                    if case_index:
                        # Preserve application data between cases while isolating
                        # browser API simulation, including IndexedDB state.
                        storage_state = context.storage_state(indexed_db=True)
                        context.close()
                        # Chromium's fixed single-process confinement runtime
                        # cannot safely reuse a browser after context teardown.
                        # Relaunch inside the same bounded worker/process group.
                        browser.close()
                        browser = launch_browser()
                        context = new_context(storage_state)
                    install_context_clipboard(context, case)
                page = context.new_page()
                page.on('pageerror', lambda error: errors.append(str(error)[:1000]))
                controls = prepare_case_page(page, case, isolated_clipboard=isolated_clipboard, clipboard_preinstalled=isolated_clipboard)
                page.goto(origin + '/', wait_until='domcontentloaded', timeout=10_000)
                steps, failure, keyboard_focus, keyboard_activation = [], None, [], []
                try:
                    for step_index, step in enumerate(case['steps']):
                        if time.monotonic() > config['deadline']:
                            raise ValueError('The bounded browser-check deadline was reached.')
                        action = step['action']
                        item = locator(page, step['target']) if step['target'] else None
                        if item is None and action in {'assert_text', 'assert_contains'}:
                            item = page.locator('body')
                        value = None
                        if action == 'clock_install':
                            value = controls['clock']
                        elif action == 'clock_advance':
                            page.clock.fast_forward(step['count'])
                            value = {'advanced_ms': step['count'], 'clock': 'browser virtual time'}
                        elif action == 'clipboard_mode':
                            value = controls['clipboard']
                        elif action == 'assert_clipboard':
                            value = page.evaluate(CLIPBOARD_READ)
                            if value != step['value']:
                                raise ValueError('Simulated clipboard text does not equal the reviewed expected value.')
                        elif action == 'visit':
                            page.goto(origin + step['path'], wait_until='domcontentloaded', timeout=10_000)
                        elif action == 'fill':
                            item.fill(step['value'], timeout=5000)
                        elif action == 'press':
                            before_activation = activation_snapshot(page)
                            if item is None:
                                page.keyboard.press(step['value'])
                            else:
                                item.press(step['value'], timeout=5000)
                            value = activation_delta(before_activation, activation_snapshot(page), step['value'])
                            keyboard_activation.append(dict(value, step=step_index))
                        elif action == 'click':
                            item.click(timeout=5000)
                        elif action == 'assert_text':
                            expect(item).to_have_text(step['value'], timeout=5000)
                            value = item.inner_text()[:2000]
                        elif action == 'assert_contains':
                            expect(item).to_contain_text(step['value'], timeout=5000)
                            value = item.inner_text()[:2000]
                        elif action == 'assert_value':
                            expect(item).to_have_value(step['value'], timeout=5000)
                            value = item.input_value()[:2000]
                        elif action == 'assert_count':
                            expect(item).to_have_count(step['count'], timeout=5000)
                            value = item.count()
                        elif action == 'assert_visible':
                            expect(item).to_be_visible(timeout=5000)
                            value = True
                        elif action == 'reload':
                            page.reload(wait_until='domcontentloaded', timeout=10_000)
                        elif action == 'restart':
                            path = urlsplit(page.url).path
                            control(case_index, step_index, 'restart')
                            page.goto(origin + path, wait_until='domcontentloaded', timeout=10_000)
                        elif action == 'storage_readonly':
                            control(case_index, step_index, 'storage_' + step['value'])
                        if action == 'press':
                            focus = observe_dom(page)
                            keyboard_focus.append({'step': step_index, 'active_button': focus.get('active_button'),
                                                   'error': focus.get('error')})
                        steps.append({'action': action, 'status': 'passed', 'observed': value})
                except Exception as error:
                    failure = str(error)[:2000]
                finally:
                    # The parent restores copied storage between cases, including a failed case.
                    control(case_index, -1, 'restore_storage')
                    if case_index < 8:
                        name = f'case-{case_index + 1}.png'
                        page.screenshot(path=str(workspace / name), full_page=True, timeout=5000)
                        screenshots.append(name)
                    metrics = observe_dom(page)
                    metrics['keyboard_focus'] = keyboard_focus
                    metrics['keyboard_activation'] = keyboard_activation
                    page.close()
                observed.append({'id': case['id'], 'status': 'failed' if failure else 'passed', 'steps': steps, 'error': failure,
                                 'metrics': metrics})
                write(workspace / 'browser-observations.json', {'cases': observed, 'screenshots': screenshots,
                                                              'page_errors': errors, 'external_requests_blocked': rejected})
                if failure:
                    break
        finally:
            context.close()
            browser.close()
    write(workspace / 'browser-observations.json', {'cases': observed, 'screenshots': screenshots,
                                                  'page_errors': errors, 'external_requests_blocked': rejected})
    if errors or rejected or len(observed) != len(config['plan']['cases']) or any(case['status'] != 'passed' for case in observed):
        raise ValueError('Browser observations did not satisfy every reviewed check.')


def run(args):
    sys.path.insert(0, args.core)
    from delivery.browser_verification import validate_plan
    from delivery.work import source_fingerprint, digest
    target, output = Path(args.target).resolve(), Path(args.output).resolve()
    spec = read(Path(args.spec))
    plan = validate_plan(spec['plan'])
    assert spec['target'] == str(target) and source_fingerprint(target) == spec['candidate'], 'Candidate changed before browser verification.'
    binding = {key: spec[key] for key in ('target', 'run_id', 'candidate', 'definition_digest', 'plan')}
    assert digest(binding) == spec['plan_hash'], 'Reviewed browser plan hash changed.'
    output.mkdir(exist_ok=True, parents=True)
    host = {'candidate': spec['candidate'], 'plan_hash': spec['plan_hash'], 'viewports': [], 'children': [], 'cleanup_verified': True}
    artifacts, observations, failure = [], [], None
    children = []
    starter = spec.get('starter_runtime')
    if starter and starter.get('id') not in {'react-ts-v1', 'next-ts-v1'}:
        raise ValueError('Unsupported reviewed browser starter.')
    starter_root = Path(args.spec).parent / 'starter'
    if starter:
        for item in starter['files']:
            if item['path'] not in {'recipe.py', 'manifest.json', 'dependencies.json'}:
                raise ValueError('Unexpected protected starter helper.')
            path = starter_root / item['path']
            if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != item['sha256']:
                raise ValueError('The reviewed starter runtime changed.')
    deadline = time.monotonic() + (540 if starter else 150)
    def launch_app(app, protected, label):
        marker = app / f'.guest-{uuid.uuid4().hex}'
        stdout, stderr = app / f'.stdout-{label}', app / f'.stderr-{label}'
        nonce = uuid.uuid4().hex
        env = environment(app)
        env['DELIVERY_SMOKE_TOKEN'] = nonce
        with stdout.open('wb') as out, stderr.open('wb') as err:
            entry = app / '.git' / 'delivery-starter' / 'recipe.py' if starter else app / 'app.py'
            command = [args.python, '-c', "import os,runpy,sys; os.environ['DELIVERY_SMOKE_TOKEN']=sys.argv.pop(1); p=sys.argv[1]; sys.argv=sys.argv[1:]; runpy.run_path(p,run_name='__main__')", nonce, str(entry)]
            if starter:
                command.append('serve')
            command.extend(['--port', '0'])
            process = subprocess.Popen(sandbox(command, app, marker, protected),
                                       cwd=app, stdout=out, stderr=err, stdin=subprocess.DEVNULL,
                                       env=env, start_new_session=True)
        children.append((process, None))
        limit = min(deadline, time.monotonic() + (45 if starter else 15))
        while time.monotonic() < limit:
            for line in stdout.read_text(errors='replace').splitlines():
                try:
                    value = json.loads(line)
                except ValueError:
                    continue
                port = value.get('port') if isinstance(value, dict) else None
                if type(port) is int and 0 < port < 65536:
                    with urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=3) as response:
                        health = json.load(response)
                    if health.get('smoke_token') != nonce or not marker.is_file():
                        raise ValueError('Owned application health/start evidence did not match: ' + json.dumps({'health': health, 'marker': marker.is_file()}))
                    children[-1] = (process, port)
                    host['children'].append({'pid': process.pid, 'port': port, 'kind': 'app', 'guest_started': True})
                    return process, port
            if process.poll() is not None:
                raise ValueError('The protected app exited before reporting its owned listener: ' + stderr.read_text(errors='replace')[-8000:])
            time.sleep(.05)
        raise ValueError('Owned app startup timed out.')
    try:
        with tempfile.TemporaryDirectory(prefix='delivery-browser-') as name:
            base = Path(name).resolve()
            for viewport_name, width, height in [('desktop', 1440, 960), ('narrow', 320, 844)]:
                app, browser = base / (viewport_name + '-app'), base / (viewport_name + '-browser')
                init_workspace(app)
                init_workspace(browser)
                if len(spec['files']) > 256 or sum(entry['bytes'] for entry in spec['files']) > 8 * 1024 * 1024:
                    raise ValueError('Reviewed source manifest exceeds the copy bound.')
                for entry in spec['files']:
                    relative = Path(entry['path'])
                    if (relative.is_absolute() or '..' in relative.parts or relative.name.startswith('.env.')
                            or any(part in {'.git', '.local', '.env', '.codex', '.claude', '.agents'} for part in relative.parts)):
                        raise ValueError('Unsafe source-copy path.')
                    data = source_bytes(target, relative)
                    if hashlib.sha256(data).hexdigest() != entry['sha256'] or len(data) != entry['bytes']:
                        raise ValueError('Candidate source changed during runtime copying.')
                    destination = app / relative
                    destination.parent.mkdir(exist_ok=True, parents=True)
                    destination.write_bytes(data)
                original_git = subprocess.check_output(['git', '-C', str(target), 'rev-parse', '--path-format=absolute', '--git-dir'], text=True).strip()
                original_common = subprocess.check_output(['git', '-C', str(target), 'rev-parse', '--path-format=absolute', '--git-common-dir'], text=True).strip()
                core_git = subprocess.check_output(['git', '-C', args.core, 'rev-parse', '--path-format=absolute', '--git-dir'], text=True).strip()
                core_root = Path(args.core).resolve()
                runtime_root = Path(sys.prefix).resolve()
                # Deny controller contents individually: the bundled Python runtime
                # needs parent traversal, and macOS deny rules override child allows.
                controller_children = [path.resolve() for path in core_root.iterdir()
                                       if path.resolve() != runtime_root]
                private_roots = [target, target / '.git', Path(original_git), Path(original_common), *controller_children, Path(core_git)]
                protected = [*private_roots, browser]
                if starter:
                    frozen = app / '.git' / 'delivery-starter'
                    frozen.mkdir()
                    for item in starter['files']:
                        shutil.copyfile(starter_root / item['path'], frozen / item['path'])
                    # Only the reviewed, hash-bound helper runs on the host. This
                    # operation verifies/copies dependency bytes; it imports no
                    # application modules and performs no network/install.
                    copied = copy_starter_dependencies(args.python, starter_root, target, app / 'node_modules', environment(app))
                    if copied.returncode:
                        raise ValueError('Reviewed dependency bytes could not be copied; restore the approved installation before verification.')
                    command = sandbox([args.python, str(frozen / 'recipe.py'), 'compile'], app, app / '.compile-started', protected)
                    log = output / f'{viewport_name}-compile.txt'
                    # Node inspects inherited stdio metadata during startup. The
                    # immutable output is below the denied original target, so
                    # keep its live log in the owned copy and publish afterwards.
                    guest_log = app / ('.compile-' + uuid.uuid4().hex + '.log')
                    descriptor = os.open(guest_log, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                    with os.fdopen(descriptor, 'w+b') as stream:
                        compiler = subprocess.Popen(command, cwd=app, env=environment(app), stdin=subprocess.DEVNULL,
                            stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
                        children.append((compiler, None))
                        host['children'].append({'pid': compiler.pid, 'kind': 'compile'})
                        try:
                            compiler.wait(timeout=min(180, max(1, deadline - time.monotonic())))
                        finally:
                            try:
                                stop(compiler)
                            finally:
                                # Retain this host-owned descriptor: candidate
                                # build code may replace its workspace pathname.
                                stream.seek(0)
                                log.write_bytes(stream.read(64_000))
                                artifacts.append({'path': log.name, 'description': 'Protected compile of the isolated JavaScript candidate copy.'})
                    if compiler.returncode or not (app / '.compile-started').is_file():
                        raise ValueError('The isolated JavaScript build did not complete successfully.')
                process, port = launch_app(app, protected, 'initial')
                origin = f'http://127.0.0.1:{port}'
                config = {'plan': plan, 'origin': origin, 'viewport': {'width': width, 'height': height}, 'deadline': deadline}
                config_path = browser / 'config.json'
                write(config_path, config)
                marker = browser / '.worker-started'
                log = browser / '.worker.log'
                worker_program = browser / '.git' / 'browser-worker.py'
                worker_program.write_bytes(Path(__file__).read_bytes())
                with log.open('wb') as out:
                    worker_process = subprocess.Popen(sandbox([args.python, str(worker_program), '--worker', str(config_path),
                        '--python', args.python], browser, marker, [*private_roots, app]),
                        cwd=browser, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                        env=environment(browser), start_new_session=True)
                children.append((worker_process, None))
                modes, sequence = [], 0
                try:
                    while worker_process.poll() is None and time.monotonic() < deadline:
                        request_path = browser / f'control-{sequence + 1}.json'
                        if request_path.exists():
                            request = read(request_path, 2000)
                            sequence += 1
                            case_index, step_index = request.get('case'), request.get('step')
                            if type(case_index) is not int or not 0 <= case_index < len(plan['cases']):
                                raise ValueError('Unreviewed browser control case.')
                            operation = request.get('operation')
                            if operation == 'restore_storage' and step_index == -1:
                                readonly_storage(app, False, modes)
                            else:
                                step = plan['cases'][case_index]['steps'][step_index]
                                if operation == 'restart' and step['action'] == 'restart':
                                    previous_port = port
                                    stop(process, port)
                                    for retry in range(3):
                                        process, port = launch_app(app, protected, f'{sequence}-{retry}')
                                        if port != previous_port:
                                            break
                                        stop(process, port)
                                    else:
                                        raise ValueError('Restart could not acquire a distinct owned listener.')
                                    origin = f'http://127.0.0.1:{port}'
                                elif operation == 'storage_' + str(step['value']) and step['action'] == 'storage_readonly':
                                    readonly_storage(app, step['value'] == 'on', modes)
                                else:
                                    raise ValueError('Unreviewed browser control operation.')
                            write(browser / f'response-{sequence}.json', {'origin': origin})
                        time.sleep(.025)
                    if worker_process.poll() is None:
                        raise ValueError('The browser evidence deadline was reached.')
                    if not marker.is_file():
                        shutil.copyfile(log, output / f'{viewport_name}-worker-error.txt')
                        artifacts.append({'path': f'{viewport_name}-worker-error.txt', 'description': 'Observed protected browser failure.'})
                        raise ValueError('The protected browser worker did not start; inspect its bounded diagnostics.')
                    if worker_process.returncode != 0:
                        (output / f'{viewport_name}-worker-error.txt').write_bytes(log.read_bytes()[:64_000])
                        artifacts.append({'path': f'{viewport_name}-worker-error.txt', 'description': 'Observed protected browser assertion diagnostics.'})
                    result_path = browser / 'browser-observations.json'
                    if not result_path.exists():
                        raise ValueError('The browser did not produce machine observations.')
                    result = read(result_path)
                    write(output / f'{viewport_name}-observations.json', result)
                    artifacts.append({'path': f'{viewport_name}-observations.json', 'description': 'Actual semantic browser actions and assertions.'})
                    for screenshot in result['screenshots']:
                        destination = f'{viewport_name}-{screenshot}'
                        shutil.copyfile(browser / screenshot, output / destination)
                        artifacts.append({'path': destination, 'description': 'Observed candidate-copy browser state.'})
                    host['viewports'].append({'name': viewport_name, 'cases': [case['id'] for case in result['cases']],
                                              'metrics': {case['id']: case.get('metrics') for case in result['cases']},
                                              'results': {case['id']: {'status': case.get('status'),
                                                          'error': str(case.get('error') or '').split('Call log:')[0].strip()[:220]}
                                                          for case in result['cases']},
                                              'worker_pid': worker_process.pid})
                    if (worker_process.returncode != 0 or len(result['cases']) != len(plan['cases'])
                            or any(case['status'] != 'passed' for case in result['cases'])
                            or result['page_errors'] or result['external_requests_blocked']):
                        host['failure_kind'] = 'assertion'
                        raise ValueError('The browser did not satisfy every reviewed observable predicate.')
                finally:
                    readonly_storage(app, False, modes)
                    stop(worker_process)
                    stop(process, port)
    except Exception:
        failure = traceback.format_exc()
        (output / 'failure.txt').write_text(failure)
        artifacts.append({'path': 'failure.txt', 'description': 'Observed browser verification failure.'})
    finally:
        for process, port in children:
            try:
                stop(process, port)
            except Exception:
                host['cleanup_verified'] = False
                failure = failure or 'Owned child cleanup could not be verified.'
        host['cleanup'] = [{'pid': process.pid, 'returncode': process.poll()} for process, _ in children]
        if source_fingerprint(target) != spec['candidate']:
            failure = failure or 'Original candidate source changed during verification.'
        host['source_unchanged'] = source_fingerprint(target) == spec['candidate']
        if failure and not host.get('failure_kind'):
            host['failure_kind'] = 'runtime'
        if not host['source_unchanged']:
            host['failure_kind'] = 'integrity'
        write(output / 'host-observations.json', host)
        artifacts.append({'path': 'host-observations.json', 'description': 'Source binding and owned child cleanup.'})
        for case in plan['cases']:
            observed_status = case_status(case['id'], host['viewports'],
                trustworthy=host['source_unchanged'] and host['cleanup_verified'])
            observations.append({'id': case['id'], 'status': observed_status,
                                 'evidence': case_evidence(case['id'], host['viewports'], observed_status == 'passed', status=observed_status)})
        write(output / 'report.json', {'status': 'failed' if failure else 'passed',
            'summary': 'Local-only browser observations failed; original source/data were not used as runtime storage.' if failure else 'All reviewed browser checks passed on desktop/narrow isolated candidate copies; original source/data unchanged and owned children reaped.',
            'observations': observations, 'artifacts': artifacts[:24]})
    return 1 if failure else 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--worker', type=Path)
    parser.add_argument('--python', required=True)
    parser.add_argument('--target')
    parser.add_argument('--output')
    parser.add_argument('--spec')
    parser.add_argument('--core')
    args = parser.parse_args()
    if Path(sys.prefix).resolve() != Path(args.python).parent.parent.resolve():
        os.execv(args.python, [args.python, *sys.argv])
    if args.worker:
        worker(args.worker.resolve())
        return 0
    return run(args)


if __name__ == '__main__':
    raise SystemExit(main())
