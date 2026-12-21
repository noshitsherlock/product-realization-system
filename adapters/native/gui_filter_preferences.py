"""Frozen, offline egui control/paint verification. No physical desktop claim.

The host runs this trusted supervisor. Candidate and baseline code run only in
an isolated sandbox; their reports are data for independent QA, not approval.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import signal
import stat
import subprocess
import sys
import tempfile
import time

REPORT_LIMIT = 4 * 1024 * 1024
SOURCE_LIMIT = 64 * 1024 * 1024
LOG_LIMIT = 4 * 1024 * 1024
STAGE_LIMIT = 4 * 1024 * 1024 * 1024
VIEWPORTS = {(1440, 960), (900, 760)}
DESIRED = {'scope': 'listeners', 'runtime': 'node', 'purpose': 'watcher'}
PIDS = [991201, 991202, 991203, 991204]
TARGET_IDS = [991201]
CANDIDATE_TEST = 'gui::tests::native_filter_verification'
BASELINE_TEST = 'gui::tests::native_filter_baseline_verification'
CACHE_FILES = ('.package-cache', '.package-cache-mutate', '.global-cache', '.global-cache-wal', '.global-cache-shm', '.global-cache-journal')
CHILDREN = []


def sha(data):
    return hashlib.sha256(data).hexdigest()


def tool_hash(path):
    path = Path(path).resolve(); before = path.stat()
    if not stat.S_ISREG(before.st_mode) or before.st_size > 512 * 1024 * 1024:
        raise ValueError('Reviewed tool exceeds the bounded executable limit.')
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for data in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(data)
    after = path.stat()
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
        raise ValueError('Reviewed tool changed during identity verification.')
    return result.hexdigest()


def stop_owned(process):
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait()


def interrupted(signum, _frame):
    for process in list(CHILDREN):
        stop_owned(process)
    raise SystemExit(128 + signum)


def stage_size(stage):
    total = count = 0
    for directory, _, names in os.walk(stage, followlinks=False):
        for name in names:
            try:
                info = (Path(directory) / name).lstat()
            except FileNotFoundError:
                continue
            if stat.S_ISREG(info.st_mode):
                total += info.st_size
            count += 1
            if total > STAGE_LIMIT or count > 120_000:
                raise ValueError('The owned GUI build/output exceeds its storage bound.')


def regular(path, limit=REPORT_LIMIT):
 path = Path(path)
 descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
 try:
  info = os.fstat(descriptor)
  if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
   raise ValueError('Expected bounded verification file: ' + path.name)
  with os.fdopen(descriptor, 'rb', closefd=False) as stream:
   data = stream.read(limit + 1)
  after = os.fstat(descriptor)
  if len(data) > limit or (info.st_size, info.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
   raise ValueError('Verification file changed or exceeded its read bound: ' + path.name)
  return data
 finally:
  os.close(descriptor)

def write_json(path, value):
    path = Path(path)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    temp.chmod(0o600)
    os.replace(temp, path)


def relative(name):
    path = Path(name)
    if (not isinstance(name, str) or not name or path.is_absolute()
            or any(part in {'..', '.git'} for part in path.parts) or str(path) != name or '\\' in name):
        raise ValueError('Unsafe source path in frozen verification input.')
    return path


def validate_spec(spec):
    if (spec.get('schema_version') != 1 or spec.get('test_name') != CANDIDATE_TEST
            or spec.get('baseline_test_name') != BASELINE_TEST
            or len(spec.get('criteria', [])) != 10 or len(set(spec['criteria'])) != 10
            or not re.fullmatch('[a-f0-9]{40,64}', spec.get('baseline_commit', ''))
            or not re.fullmatch('[a-f0-9]{40,64}', spec.get('baseline_tree', ''))
            or not re.fullmatch('[a-f0-9]{64}', spec.get('candidate', ''))):
        raise ValueError('The fixed GUI-filter verification specification does not match.')
    for key in ('target', 'original_git', 'core'):
        if not Path(spec[key]).is_absolute():
            raise ValueError('Verification roots must be absolute.')
    for key in ('cargo', 'codex', 'executable'):
        tool = spec[key]
        if not Path(tool['path']).is_absolute() or tool_hash(tool['path']) != tool['sha256']:
            raise ValueError('A reviewed verification tool changed: ' + key)
    checks = spec.get('frozen_checks', [])
    if (len(checks) != 3 or [item.get('argv', [None, None])[1] for item in checks] != ['fmt', 'clippy', 'test']
            or any(item.get('candidate') != spec['candidate'] or item.get('returncode') != 0 for item in checks)):
        raise ValueError('Matching passing frozen Cargo checks are required.')
    for item in spec['contract']['toolkit_files']:
        file = Path(__file__).parent / Path(item['path']).name
        if sha(regular(file, 2 * 1024 * 1024)) != item['sha256']:
            raise ValueError('Frozen verifier helper changed: ' + file.name)


def candidate_copy(spec, destination):
    source = Path(spec['target']); total = 0; names = set()
    for item in spec['source_manifest']:
        name = relative(item['path'])
        if str(name) in names:
            raise ValueError('Duplicate source file in verification manifest.')
        names.add(str(name))
        for parent in (source / name, *(source / name).parents):
            if parent == source.parent:
                break
            if parent.is_symlink():
                raise ValueError('Linked source paths cannot enter native verification.')
        data = regular(source / name, SOURCE_LIMIT)
        if sha(data) != item['sha256'] or len(data) != item['bytes']:
            raise ValueError('Candidate source changed after review: ' + str(name))
        total += len(data)
        if total > SOURCE_LIMIT or len(names) > 1024:
            raise ValueError('Verification source snapshot exceeds its bound.')
        target = destination / name; target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data); target.chmod(int(item['mode']) & 0o777)
    return {'files': len(names), 'bytes': total}


def git_read(spec, *args):
    env = {key: value for key, value in os.environ.items() if key in {'PATH', 'HOME', 'LANG', 'LC_ALL', 'SYSTEMROOT'}}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT='0')
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', '-c', 'core.hooksPath=' + os.devnull,
        '-C', spec['target'], *args], env=env, stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=30).stdout


def baseline_copy(spec, destination):
    tree = git_read(spec, 'rev-parse', spec['baseline_commit'] + '^{tree}').decode().strip()
    if tree != spec['baseline_tree']:
        raise ValueError('The immutable baseline tree no longer matches the review.')
    total = count = 0
    for record in git_read(spec, 'ls-tree', '-r', '-l', '-z', spec['baseline_commit']).split(b'\0'):
        if not record:
            continue
        metadata, raw_name = record.split(b'\t', 1); mode, kind, oid, size = metadata.split()
        if mode not in {b'100644', b'100755'} or kind != b'blob' or not re.fullmatch(b'[a-f0-9]{40,64}', oid):
            raise ValueError('Baseline links/submodules are outside this verifier.')
        expected_size = int(size)
        if expected_size < 0 or total + expected_size > SOURCE_LIMIT or count >= 1024:
         raise ValueError('Baseline export exceeds its bound.')
        name = relative(raw_name.decode('utf-8')); data = git_read(spec, 'cat-file', 'blob', oid.decode())
        if len(data) != expected_size:
         raise ValueError('Baseline blob size changed during export.')
        total += len(data); count += 1
        if total > SOURCE_LIMIT or count > 1024:
            raise ValueError('Baseline source export exceeds its bound.')
        path = destination / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(data); path.chmod(int(mode, 8) & 0o777)
    instrument = runpy.run_path(str(Path(__file__).with_name('gui_filter_baseline_instrument.py')))
    return {'tree': tree, 'files': count, 'bytes': total, 'instrumentation': instrument['instrument'](destination)}


def sandbox_command(spec, stage, source, report_dir, marker, test_name):
    stage, source, report_dir = map(Path, (stage, source, report_dir))
    home = Path(spec['cargo']['cargo_home']); real_home = Path.home()
    paths = {':slash_tmp': 'read', ':tmpdir': 'read', '/tmp': 'read', '/private/tmp': 'read',
        str(stage): 'write', str(source): 'read', spec['target']: 'deny', spec['original_git']: 'deny',
        spec['core']: 'deny', str(home): 'read'}
    for name in CACHE_FILES:
        paths[str(home / name)] = 'write'
    for name in ('.codex', '.claude', '.ssh', '.aws', '.config', '.netrc', '.git-credentials', '.gnupg', '.kube', '.docker', '.azure', 'Library/Keychains', 'Library/Application Support/noshitsherlock'):
        paths[str((real_home / name).resolve())] = 'deny'
    for name in ('credentials', 'credentials.toml', 'config', 'config.toml'):
        paths[str(home / name)] = 'deny'
    for parent in (source, *source.parents):
        for name in ('.cargo/config', '.cargo/config.toml', 'rust-toolchain', 'rust-toolchain.toml'):
            path = parent / name
            if path.exists() or path.is_symlink():
                raise ValueError('Undisclosed Cargo/toolchain override at the verification boundary.')
            paths[str(path)] = 'deny'
    if os.environ.get('CODEX_HOME'):
        paths[str(Path(os.environ['CODEX_HOME']).resolve())] = 'deny'
    table = ','.join(json.dumps(key) + '=' + json.dumps(value) for key, value in sorted(paths.items()))
    profile = 'permissions.gui-filter-verification={extends=":read-only",network={enabled=false},filesystem={' + table + '}}'
    private_home = stage / 'home'; private_home.mkdir(exist_ok=True)
    temporary = stage / 'tmp'; temporary.mkdir(exist_ok=True)
    env = {'PATH': os.environ.get('PATH', ''), 'HOME': str(private_home), 'LANG': 'C', 'LC_ALL': 'C',
        'CARGO_HOME': str(home), 'RUSTUP_HOME': str(real_home / '.rustup'), 'RUSTUP_AUTO_INSTALL': '0',
        'CARGO_NET_OFFLINE': 'true', 'CARGO_CACHE_AUTO_CLEAN_FREQUENCY': 'never', 'CI': '1',
        'CARGO_TARGET_DIR': str(stage / 'target'), 'TMPDIR': str(temporary), 'TMP': str(temporary), 'TEMP': str(temporary),
        'SHERLOCK_VERIFICATION_REPORT_DIR': str(report_dir)}
    shim = ('import json,os,sys; e=json.loads(sys.argv[1]); f=os.open(sys.argv[2],os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600); '
            'os.write(f,b"started");os.close(f);os.execvpe(sys.argv[3],sys.argv[3:],e)')
    return [spec['codex']['path'], 'sandbox', '--permission-profile', 'gui-filter-verification', '-c', profile,
        '-C', str(source), '--', spec['executable']['path'], '-I', '-c', shim, json.dumps(env), str(marker),
        spec['cargo']['path'], 'test', '--locked', '--offline', '--manifest-path', str(source / 'Cargo.toml'),
        '--bin', 'sherlock', test_name, '--', '--ignored', '--exact', '--nocapture', '--test-threads=1']


def run_phase(spec, stage, source, report_dir, log, test_name):
    marker = report_dir / 'guest-started'; command = sandbox_command(spec, stage, source, report_dir, marker, test_name)
    env = {key: value for key, value in os.environ.items() if key in {'PATH', 'HOME', 'LANG', 'LC_ALL', 'SYSTEMROOT', 'CODEX_HOME'}}
    with log.open('xb') as stream:
        process = subprocess.Popen(command, cwd=source, env=env, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
        CHILDREN.append(process); deadline = time.monotonic() + 780; storage_check = 0
        try:
            while process.poll() is None:
                if time.monotonic() > deadline or log.stat().st_size > LOG_LIMIT:
                    raise TimeoutError('The bounded GUI verification phase exceeded its time/output limit.')
                if time.monotonic() >= storage_check:
                    stage_size(stage); storage_check = time.monotonic() + 2
                time.sleep(.2)
            stage_size(stage)
            if process.returncode or not marker.is_file():
                raise ValueError('The offline GUI harness failed; inspect ' + log.name)
        finally:
            stop_owned(process); CHILDREN.remove(process)
    text = regular(log, LOG_LIMIT).decode('utf-8', errors='replace')
    if not re.search(r'test result: ok\. 1 passed; 0 failed;', text):
        raise ValueError('The fixed ignored GUI harness was not observed passing exactly once.')


def desired(observed):
    return (isinstance(observed, dict) and isinstance(observed.get('controls'), dict)
        and all(observed['controls'].get(key) == value for key, value in DESIRED.items())
        and observed.get('visible_ids') == TARGET_IDS)


def validate_report(report, kind):
    inventory = report.get('inventory', {})
    pids = inventory.get('pids')
    if kind == 'candidate':
        entries = inventory.get('entries')
        if not isinstance(entries, list) or not all(isinstance(item, dict) for item in entries):
            raise ValueError('The candidate inventory entries are missing.')
        observed_pids = [item.get('pid') for item in entries]
        if observed_pids != PIDS or (pids is not None and pids != observed_pids):
            raise ValueError('The candidate inventory entries do not match the fixed controlled fixture.')
        pids = observed_pids
    if report.get('schema_version') != 1 or report.get('kind') != kind or pids != PIDS:
        raise ValueError('The actual GUI report does not match the fixed controlled inventory/protocol.')
    cases = report.get('cases')
    ids = {f'AC-{i:02d}' for i in range(1, 11) if i != 9} if kind == 'candidate' else {'baseline-restore'}
    expected = {(name, viewport) for name in ids for viewport in VIEWPORTS}; observed = {}
    if not isinstance(cases, list) or len(cases) != len(expected):
        raise ValueError('Required criterion/viewport observations are missing.')
    for case in cases:
        identity = (case.get('id'), tuple(case.get('viewport', [])))
        if (identity not in expected or identity in observed or case.get('status') != 'passed'
                or not isinstance(case.get('actions'), list) or not isinstance(case.get('controls'), dict)
                or not isinstance(case.get('visible_ids'), list) or not isinstance(case.get('storage'), dict)
                or not isinstance(case.get('observations'), list) or not case['observations']):
            raise ValueError('A GUI observation is incomplete, duplicated or failed.')
        if kind == 'baseline':
            first = case.get('first_inventory_after_relaunch')
            if (not isinstance(first, dict) or first.get('controls') != {'display':'projects', 'scope':'development', 'runtime':None, 'purpose':None}
                or first.get('visible_ids') != PIDS or not isinstance(first.get('paint'), list) or not first['paint']):
             raise ValueError('The baseline first-inventory/default-control paint observation is missing.')
            changes = [action for action in case['actions'] if action.get('phase') == 'after_relaunch'
                and action.get('input') == 'pointer' and action.get('before') != action.get('after')]
            if (case.get('manual_filter_changes') != 3 or len(changes) != 3
                    or {action.get('control') for action in changes} != {'scope', 'runtime', 'purpose'} or not desired(case)
                    or desired(case.get('first_inventory_after_relaunch'))):
                raise ValueError('The observed immutable-baseline three-change comparison is missing.')
        elif case['id'] in {'AC-02', 'AC-10'}:
            if not desired(case) or not desired(case.get('first_inventory_after_relaunch')):
                raise ValueError('Restored controls and first-inventory intersection were not observed.')
            if case['id'] == 'AC-10' and case.get('manual_filter_changes_after_relaunch') != 0:
                raise ValueError('Candidate relaunch still required manual filter corrections.')
        observed[identity] = case
    return observed


def main():
    signal.signal(signal.SIGTERM, interrupted); signal.signal(signal.SIGINT, interrupted)
    parser = argparse.ArgumentParser(); parser.add_argument('--spec', type=Path, required=True); parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(); output = args.output.resolve(); output.mkdir(parents=True, exist_ok=True)
    artifacts = []; observations = []; status = 'failed'; summary = 'GUI verification did not complete.'
    def artifact(path, description):
        if Path(path).is_file() and not Path(path).is_symlink(): artifacts.append({'path':Path(path).name, 'description':description})
    def progress(label):
        write_json(output / 'progress.json', {'status':'running', 'label':label, 'instructions':'This automatic check needs no desktop interaction.', 'can_capture':False, 'can_next':False, 'can_cancel':False})
    try:
        spec = json.loads(regular(args.spec)); validate_spec(spec)
        progress('Preparing isolated baseline and candidate snapshots')
        with tempfile.TemporaryDirectory(prefix='factory-gui-filter-') as name:
            stage = Path(name).resolve(); baseline = stage / 'baseline'; candidate = stage / 'candidate'
            baseline.mkdir(); candidate.mkdir()
            provenance = {'schema_version':1, 'candidate':spec['candidate'], 'contract_hash':spec['contract_hash'],
                'evidence_kind':'equivalent egui controls and paint; not a physical desktop or OS-process restart',
                'baseline_commit':spec['baseline_commit'], 'baseline_tree':spec['baseline_tree']}
            provenance['candidate_snapshot'] = candidate_copy(spec, candidate)
            provenance['baseline_snapshot'] = baseline_copy(spec, baseline)
            reports = {}
            for kind, source, test, filename in [('baseline', baseline, BASELINE_TEST, 'baseline-filter-verification.json'),
                    ('candidate', candidate, CANDIDATE_TEST, 'native-filter-verification.json')]:
                progress('Building and driving ' + kind + ' GUI controls offline')
                report_dir = stage / (kind + '-observations'); report_dir.mkdir()
                log = output / (kind + '-harness.log')
                try:
                    run_phase(spec, stage, source, report_dir, log, test)
                    data = regular(report_dir / filename); report = json.loads(data); validate_report(report, kind); reports[kind] = report
                    (output / filename).write_bytes(data); artifact(output / filename, 'Actual ' + kind + ' egui control/paint and storage observations')
                finally:
                    artifact(log, 'Offline sandboxed ' + kind + ' compile and exactly-one ignored-test output')
            if reports['baseline'].get('inventory', {}).get('entries') != reports['candidate']['inventory']['entries']:
                raise ValueError('The baseline and candidate controlled inventory classifications differ.')
            candidate_copy(spec, stage / 'candidate-after-read')
            write_json(output / 'provenance.json', provenance); artifact(output / 'provenance.json', 'Immutable source, baseline instrumentation and evidence attribution')
            for index in range(1, 11):
                if index == 9:
                    evidence = 'The exact current candidate passed all frozen formatting/Clippy/test checks; the reviewed repair is restricted to GUI/preferences/README. CLI and stopping sources remain unchanged.'
                elif index == 10:
                    evidence = 'At 1440x960 and 900x760, immutable-baseline controls required three observed filter changes after reconstruction; candidate first inventory required zero. See both actual reports and provenance.'
                else:
                    evidence = f'Actual production-widget/paint and storage observations for AC-{index:02d} passed at both reviewed widths. See native-filter-verification.json; fresh App/Context reconstruction is not an OS-window restart claim.'
                observations.append({'id':f'ac-{index:02d}', 'status':'passed', 'evidence':evidence})
            status = 'passed'; summary = 'Equivalent desktop harness passed all ten reviewed criteria observations. Independent QA and acceptance remain separate.'
    except Exception as error:
        summary = 'GUI verification stopped: ' + str(error)[:1600]
        write_json(output / 'failure.json', {'status':'failed', 'reason':summary}); artifact(output / 'failure.json', 'Observed verification failure; no criterion waiver or passing receipt')
    write_json(output / 'report.json', {'status':status, 'summary':summary, 'observations':observations, 'artifacts':artifacts})
    write_json(output / 'progress.json', {'status':'completed' if status == 'passed' else 'blocked', 'label':summary,
        'instructions':'Review the saved result before the separate QA decision.', 'can_capture':False, 'can_next':False, 'can_cancel':False})


if __name__ == '__main__':
    main()
