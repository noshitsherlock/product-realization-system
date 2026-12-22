"""Bounded host file observations, never a model's changed-file claim or verdict."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess

from delivery.work import WorkError, atomic_json, digest, source_fingerprint

MAX_FILES = 256
MAX_BYTES = 32 * 1024 * 1024
BASELINE = 'source-baseline.json'


def manifest(target):
    raw = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', '-C', str(target),
                                   'ls-files', '-z', '--cached', '--others', '--exclude-standard'])
    names = sorted(set(raw.split(b'\0')) - {b''})
    if len(names) > MAX_FILES:
        raise WorkError('Source comparison exceeds the bounded file count; no complete baseline comparison is available.')
    result, total = [], 0
    for raw_name in names:
        name = os.fsdecode(raw_name)
        path = target / name
        if not path.parent.resolve().is_relative_to(target):
            raise WorkError('A source path leaves the target; no baseline comparison is available.')
        if not path.exists() and not path.is_symlink():
            result.append({'path': name, 'kind': 'deleted'})
            continue
        info = path.lstat()
        item = {'path': name, 'mode': stat.S_IMODE(info.st_mode)}
        if stat.S_ISLNK(info.st_mode):
            value = os.readlink(path)
            item.update(kind='symlink', link=value)
        elif stat.S_ISREG(info.st_mode):
            total += info.st_size
            if total > MAX_BYTES:
                raise WorkError('Source comparison exceeds the bounded byte count; no complete baseline comparison is available.')
            item.update(kind='file', size=info.st_size, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        else:
            raise WorkError('Unsupported source entry; no complete baseline comparison is available.')
        result.append(item)
    return result


def capture(work, state):
    before = source_fingerprint(work.target)
    files = manifest(work.target)
    if before != state['expected_fingerprint'] or source_fingerprint(work.target) != before:
        raise WorkError('Source changed while recording its initial baseline.')
    return {'schema_version': 1, 'target': str(work.target), 'run_id': work.run_id,
            'initial_fingerprint': before, 'files': files, 'origin': {'kind': 'observed_at_run_creation'}}


def install(work, state, document):
    path = work.directory / BASELINE
    if path.exists() or path.is_symlink():
        raise WorkError('A run-start source baseline cannot be replaced.')
    atomic_json(path, document)


def context(work, state):
    """Pure reads. Legacy evidence may only come from a verified setup snapshot."""
    unavailable = {'status': 'unavailable', 'candidate': state['expected_fingerprint'],
                   'reason': 'No independently verified initial source baseline is available. Model changed_files is only a claim.'}
    try:
        reference = state.get('source_baseline')
        if reference:
            path = work.directory / BASELINE
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024 * 1024:
                raise WorkError('The protected run-start baseline is missing or unsafe.')
            document = json.loads(path.read_text())
            if digest(document) != reference:
                raise WorkError('The protected run-start baseline changed.')
        else:
            provider = getattr(work, 'source_baseline_provider', None)
            if provider is None:
                return unavailable
            document = provider(state)
        initial = state['attempts'][0]['source_before'] if state.get('attempts') else state['expected_fingerprint']
        if (document.get('schema_version') != 1 or document.get('target') != str(work.target)
                or document.get('run_id') != work.run_id or document.get('initial_fingerprint') != initial
                or not isinstance(document.get('files'), list) or len(document['files']) > MAX_FILES):
            raise WorkError('The source baseline does not match the original run identity and fingerprint.')
        candidate = source_fingerprint(work.target)
        if candidate != state['expected_fingerprint']:
            raise WorkError('The current candidate changed; source comparison is stale.')
        current = manifest(work.target)
        if source_fingerprint(work.target) != candidate:
            raise WorkError('The candidate changed during source comparison.')
        before = {item['path']: item for item in document['files']}
        after = {item['path']: item for item in current}
        if len(before) != len(document['files']):
            raise WorkError('The source baseline contains duplicate file identities.')
        added = sorted(set(after) - set(before))
        deleted = sorted(set(before) - set(after))
        modified = sorted(name for name in set(before) & set(after) if before[name] != after[name])
        unchanged = sorted(name for name in set(before) & set(after) if before[name] == after[name])
        result = {'status': 'verified', 'candidate': candidate, 'baseline_fingerprint': initial,
                  'baseline_hash': digest(document), 'origin': document['origin'],
                  'complete': True, 'added': added, 'deleted': deleted, 'modified': modified,
                  'unchanged': unchanged,
                  'changes': [{'path': name, 'before': before.get(name), 'after': after.get(name)}
                              for name in sorted(set(added + deleted + modified))],
                  'attribution': 'Host-observed complete tracked/nonignored file comparison. Ignored runtime data is excluded. This is source evidence, not browser coverage or an acceptance verdict.'}
        result['fingerprint'] = digest(result)
        return result
    except (WorkError, OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        return dict(unavailable, reason=str(error)[:1000])


def from_setup(store, target, run_id, state):
    """Recover actual original bytes from the approved, owned factory intake.

    No current-source bytes are used to invent a historical baseline. The
    reconstructed UNBORN fingerprint must equal the first saved attempt.
    """
    from delivery.project_setup import _json
    registered = [item for item in store.projects() if item['target'] == str(target)]
    if len(registered) != 1:
        raise WorkError('The original setup is not bound to this registered project.')
    owner = _json(target / '.git' / 'delivery-starter' / 'owner.json')
    value = store._load(owner['intake_id'])
    plan = value['plan']
    if (value.get('project_id') != registered[0]['id'] or value.get('run_id') != run_id
            or str(store._owned(value)) != str(target) or plan['destination'] != str(target)
            or not value.get('approval') or value['approval']['setup_hash'] != value.get('setup_hash')
            or store._setup_hash(value, plan) != value['setup_hash']):
        raise WorkError('The original reviewed setup, ownership or destination binding changed.')
    files, recipe, _ = store._snapshot(value)
    frozen = _json(target / '.git' / 'delivery-starter' / 'manifest.json')
    recipe_path = target / '.git' / 'delivery-starter' / 'recipe.py'
    if (frozen.get('starter_id', 'local-web-v1') != plan['starter_id']
            or any(frozen.get(key) != plan.get(key) for key in ('starter_hash', 'recipe_hash'))
            or frozen.get('setup_hash') != value['setup_hash']
            or recipe_path.is_symlink() or not recipe_path.is_file()
            or hashlib.sha256(recipe_path.read_bytes()).hexdigest() != plan['recipe_hash']):
        raise WorkError('The original frozen starter or recipe binding changed.')
    if len(files) > MAX_FILES or sum(len(data) for data in files.values()) > MAX_BYTES:
        raise WorkError('The original setup exceeds bounded source-comparison limits.')
    identity = hashlib.sha256(b'UNBORN')
    observations = []
    for name, data in sorted(files.items()):
        # FactoryStore._write_owned writes all scaffold source files as 0644.
        identity.update(os.fsencode(name) + b'\0' + b'420\0' + data + b'\0')
        observations.append({'path': name, 'kind': 'file', 'mode': 0o644,
                             'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()})
    initial = state['attempts'][0]['source_before'] if state.get('attempts') else state['expected_fingerprint']
    if identity.hexdigest() != initial:
        raise WorkError('The original approved setup bytes do not reconstruct this run\'s initial source fingerprint.')
    return {'schema_version': 1, 'target': str(target), 'run_id': run_id,
            'initial_fingerprint': initial, 'files': observations,
            'origin': {'kind': 'verified_original_factory_setup', 'intake_id': value['id'],
                       'setup_hash': value['setup_hash'], 'starter_hash': plan['starter_hash'],
                       'recipe_hash': plan['recipe_hash']}}
