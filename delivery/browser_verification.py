"""Reviewable browser plans over a fixed local-web verification runtime.

A plan is data, never a program. Preparing it consumes the coordinator's existing
role budget; running it uses the ordinary candidate-bound host receipt boundary.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import re
import stat

import jsonschema

from delivery.execution.port import ExecutionRequest
from delivery.host_verification import HostVerification, blocker_digest
from delivery.project_setup import _directory, _json, _read
from delivery.work import WorkError, atomic_json, digest, git, now, source_fingerprint

MAX_SOURCE_BYTES = 192_000
MAX_COPY_BYTES = 8 * 1024 * 1024
MAX_FILES = 256
MAX_ACTIONS = 96
MAX_CASE_CLOCK_MS = 600_000
MAX_PLAN_CLOCK_MS = 3_600_000
CLOCK_ACTIONS = ['clock_install', 'clock_advance', 'clipboard_mode', 'assert_clipboard']
ROLES = ['button', 'textbox', 'heading', 'link', 'list', 'listitem', 'status', 'alert',
         'checkbox', 'combobox', 'option', 'table', 'row', 'cell', 'columnheader',
         'main', 'region', 'form', 'paragraph', 'generic', 'radio', 'spinbutton']
ACTIONS = ['visit', 'fill', 'press', 'click', 'assert_text', 'assert_contains',
           'assert_count', 'assert_value', 'assert_visible', 'reload', 'restart', 'storage_readonly']
KEYS = {'Tab', 'Shift+Tab', 'Enter', 'Escape', 'Space', 'ArrowUp', 'ArrowDown',
        'ArrowLeft', 'ArrowRight', 'Home', 'End', 'Backspace', 'Delete', 'Control+A', 'Meta+A'}
TARGET_SCHEMA = {'anyOf': [{'type': 'null'}, {'type': 'object', 'additionalProperties': False,
    'required': ['by', 'name', 'role'], 'properties': {
        'by': {'type': 'string', 'enum': ['label', 'role', 'text']},
        'name': {'type': 'string', 'maxLength': 200},
        'role': {'anyOf': [{'type': 'null'}, {'type': 'string', 'enum': ROLES}]}}}]}
STEP_SCHEMA = {'type': 'object', 'additionalProperties': False,
    'required': ['action', 'target', 'value', 'path', 'count'], 'properties': {
        'action': {'type': 'string', 'enum': ACTIONS}, 'target': TARGET_SCHEMA,
        'value': {'anyOf': [{'type': 'null'}, {'type': 'string', 'maxLength': 2000}]},
        'path': {'anyOf': [{'type': 'null'}, {'type': 'string', 'maxLength': 500}]},
        'count': {'anyOf': [{'type': 'null'}, {'type': 'integer', 'minimum': 0, 'maximum': 1000}]}}}
LEGACY_PLAN_SCHEMA = {'type': 'object', 'additionalProperties': False,
    'required': ['schema_version', 'summary', 'cases'], 'properties': {
        'schema_version': {'type': 'integer', 'const': 1},
        'summary': {'type': 'string', 'minLength': 1, 'maxLength': 2000},
        'cases': {'type': 'array', 'minItems': 1, 'maxItems': 24, 'items': {
            'type': 'object', 'additionalProperties': False, 'required': ['id', 'title', 'steps'],
            'properties': {'id': {'type': 'string', 'pattern': '^[a-zA-Z0-9][a-zA-Z0-9_-]{0,59}$'},
                'title': {'type': 'string', 'minLength': 1, 'maxLength': 300},
                'steps': {'type': 'array', 'minItems': 1, 'maxItems': MAX_ACTIONS, 'items': STEP_SCHEMA}}}}}}
# Version two introduced a structural 12 x 8 bound. Stored version-one plans
# retain their original schema, payload and review identity.
PLAN_SCHEMA = copy.deepcopy(LEGACY_PLAN_SCHEMA)
PLAN_SCHEMA['properties']['schema_version']['const'] = 2
PLAN_SCHEMA['properties']['cases']['maxItems'] = 12
PLAN_SCHEMA['properties']['cases']['items']['properties']['steps']['maxItems'] = 8
PLAN_SCHEMA['required'].append('coverage')
PLAN_SCHEMA['properties']['coverage'] = {'type': 'array', 'maxItems': 64, 'items': {
    'type': 'object', 'additionalProperties': False,
    'required': ['criterion', 'case_ids', 'not_covered_reason'], 'properties': {
        'criterion': {'type': 'string', 'minLength': 1, 'maxLength': 8000},
        'case_ids': {'type': 'array', 'maxItems': 12, 'items': {'type': 'string', 'maxLength': 60}},
        'not_covered_reason': {'type': 'string', 'maxLength': 1200}}}}

# Preserve both published schemas byte-for-byte; only new plans gain capabilities.
VERSION_TWO_PLAN_SCHEMA = copy.deepcopy(PLAN_SCHEMA)
ACTIONS = ACTIONS + CLOCK_ACTIONS
PLAN_SCHEMA['properties']['schema_version']['const'] = 3
# Current version-three plans permit 12 steps per case so complete same-page
# sequences fit. validate_plan still enforces the unchanged aggregate 96-step cap.
PLAN_SCHEMA['properties']['cases']['items']['properties']['steps']['maxItems'] = 12
PLAN_SCHEMA['properties']['cases']['items']['properties']['steps']['items']['properties']['action']['enum'] += CLOCK_ACTIONS
PLAN_SCHEMA['properties']['cases']['items']['properties']['steps']['items']['properties']['count']['anyOf'][1]['maximum'] = MAX_CASE_CLOCK_MS

EFFECTS = [
    'Copy bounded candidate source and, when needed, reviewed starter recipes and verified dependencies into disposable runtimes; never copy original user data, credentials, agent configuration or other Git state.',
    'Build only copied JavaScript sources when required, then run the copied app on owned loopback ports and Chromium in separate protected local-only sandboxes. No dependency downloads occur during verification.',
    'Perform only the reviewed semantic browser actions and assertions at desktop and narrow widths.',
    'Observe bounded button click-event counts, targets and native/synthetic attribution during reviewed key presses; this does not add actions, prevent events or infer application callback counts.',
    'When explicitly reviewed, control bounded virtual browser time and replace clipboard text APIs with per-case memory or deterministic denial; never access the OS clipboard or grant clipboard permissions.',
    'Restart only owned children or make only copied .local test storage read-only when explicitly listed in the plan.',
    'Record immutable screenshots and machine observations, reap owned children, and leave the original source/data unchanged.']


def validate_plan(plan, *, generating=False, criteria=None):
    if isinstance(plan, dict) and isinstance(plan.get('cases'), list):
        total = sum(len(case.get('steps', [])) for case in plan['cases'] if isinstance(case, dict) and isinstance(case.get('steps'), list))
        if total > MAX_ACTIONS:
            raise WorkError(f'Browser plan has {total} steps; limit is {MAX_ACTIONS}. No steps were dropped. Prepare a smaller plan explicitly.')
    schema = PLAN_SCHEMA if generating else {1: LEGACY_PLAN_SCHEMA, 2: VERSION_TWO_PLAN_SCHEMA}.get(plan.get('schema_version') if isinstance(plan, dict) else None, PLAN_SCHEMA)
    try:
        jsonschema.Draft202012Validator(schema).validate(plan)
    except (jsonschema.ValidationError, TypeError) as error:
        if isinstance(error, jsonschema.ValidationError):
            location = '.'.join(str(part) for part in error.absolute_path) or 'plan'
            message = ' '.join(error.message.split())[:400]
            raise WorkError(f'Invalid browser plan at {location}: {message}') from None
        raise WorkError('Browser plan must be a bounded declarative JSON object.') from None
    cases = plan['cases']
    if len({case['id'] for case in cases}) != len(cases):
        raise WorkError('Browser check IDs must be unique.')
    if plan['schema_version'] >= 2:
        coverage = plan['coverage']
        names = [item['criterion'] for item in coverage]
        if len(set(names)) != len(names) or (criteria is not None and sorted(names) != sorted(criteria)):
            raise WorkError('Browser coverage must list every exact approved criterion once; omissions are not waivers.')
        case_ids = {case['id'] for case in cases}
        for item in coverage:
            # Case IDs with a reason is partial coverage: the reason names the gap. It is never a full pass.
            label = item['criterion'].split(':', 1)[0][:40]
            if len(set(item['case_ids'])) != len(item['case_ids']) or not set(item['case_ids']) <= case_ids:
                raise WorkError(f'Browser coverage for {label} names unknown or repeated case IDs.')
            if not item['case_ids'] and not item['not_covered_reason'].strip():
                raise WorkError(f'Browser coverage for {label} needs case IDs or a not-covered reason.')
    restarts = 0
    total_clock_ms = 0
    for case in cases:
        if not case['title'].strip():
            raise WorkError('Browser check titles cannot be blank.')
        if not any(step['action'].startswith('assert_') for step in case['steps']):
            raise WorkError('Each browser check must include an observable assertion.')
        clock_installed, clipboard_configured, setup_open, case_clock_ms = False, False, True, 0
        settled = True  # Async UI work (unlock, save, navigation) must be observed before virtual time moves.
        for step in case['steps']:
            action, target = step['action'], step['target']
            for value in (case['title'], step['value'], step['path'], target['name'] if target else None):
                if isinstance(value, str) and ('\0' in value or any(ord(char) < 32 for char in value if char not in '\n\r\t')):
                    raise WorkError('Browser plan text contains control characters.')
            wants_target = action in {'fill', 'click', 'assert_text', 'assert_contains', 'assert_count', 'assert_value', 'assert_visible'}
            if wants_target != bool(target) and action not in {'press', 'assert_text', 'assert_contains'}:
                raise WorkError('Browser action has an unexpected or missing semantic target.')
            if target and ((target['by'] == 'role') != bool(target['role']) or
                           (target['by'] != 'role' and not target['name'])):
                raise WorkError('Browser targets require a role or a nonempty label/text name.')
            if action in {'clock_install', 'clipboard_mode'}:
                if not setup_open:
                    raise WorkError('Clock and clipboard setup must precede all browser interactions.')
                if action == 'clock_install':
                    if clock_installed:
                        raise WorkError('A browser case may install its clock only once.')
                    clock_installed = True
                else:
                    if clipboard_configured:
                        raise WorkError('A browser case may configure its clipboard only once.')
                    clipboard_configured = True
            else:
                setup_open = False
            if action in {'visit', 'click', 'restart'}:
                settled = False
            elif action.startswith('assert_'):
                settled = True
            if action == 'clock_advance':
                if generating and not settled:  # Only new plans; saved reviewed plans keep validating.
                    raise WorkError(f"Browser case {case['id'][:60]} advances the clock right after a visit/click/restart. "
                                    'Assert the resulting visible state first so the async action has finished.')
                if not clock_installed or type(step['count']) is not int or not 1 <= step['count'] <= MAX_CASE_CLOCK_MS:
                    raise WorkError('Clock advancement needs an installed clock and 1..600000 integer milliseconds.')
                case_clock_ms += step['count']
                total_clock_ms += step['count']
                if case_clock_ms > MAX_CASE_CLOCK_MS or total_clock_ms > MAX_PLAN_CLOCK_MS:
                    raise WorkError('Virtual time exceeds the 600000ms case or 3600000ms plan bound.')
            if action == 'assert_clipboard' and not clipboard_configured:
                raise WorkError('Clipboard assertions require an explicitly configured isolated clipboard.')
            if action == 'clipboard_mode' and step['value'] not in {'available', 'unavailable', 'denied'}:
                raise WorkError('Clipboard mode must be available, unavailable or denied.')
            if action == 'visit':
                path = step['path']
                if (not path or not path.startswith('/') or path.startswith('//') or '\\' in path
                        or any(part == '..' for part in path.split('/')) or '#' in path):
                    raise WorkError('Browser visits must use a local relative path without traversal or fragments.')
            elif step['path'] is not None:
                raise WorkError('Only a visit may contain a browser path.')
            if action in {'fill', 'assert_text', 'assert_contains', 'assert_value', 'press', 'storage_readonly', 'clipboard_mode', 'assert_clipboard'}:
                if step['value'] is None:
                    raise WorkError('Browser action requires an explicit value.')
            elif step['value'] is not None:
                raise WorkError('Browser action contains an unused value.')
            if action == 'press' and step['value'] not in KEYS:
                raise WorkError('Browser key is outside the reviewed keyboard allowlist.')
            if action == 'storage_readonly' and step['value'] not in {'on', 'off'}:
                raise WorkError('Copied local storage can only be toggled on or off.')
            if action == 'assert_contains' and not step['value']:
                raise WorkError('A containment assertion needs nonempty expected text.')
            if (action in {'assert_count', 'clock_advance'}) != (step['count'] is not None):
                raise WorkError('Only assert_count or clock_advance may specify count.')
            if action == 'assert_count' and step['count'] > 1000:
                raise WorkError('A DOM count assertion is bounded to 1000 elements.')
            restarts += action == 'restart'
    if restarts > 6:
        raise WorkError('A browser plan may restart its owned app at most six times.')
    return copy.deepcopy(plan)


def source_files(target):
    """The source manifest is bounded and excludes runtime/private configuration."""
    names = git(target, 'ls-files', '--cached', '--others', '--exclude-standard', '-z').split('\0')
    result, total = [], 0
    excluded = {'.git', '.local', '.claude', '.codex', '.agents', '__pycache__', 'node_modules', '.venv', 'venv'}
    for name in sorted(set(names)):
        if not name:
            continue
        relative = Path(name)
        if relative.is_absolute() or '..' in relative.parts:
            raise WorkError('Unsafe source path in candidate snapshot.')
        if any(part in excluded or part.startswith('.venv') for part in relative.parts) or relative.name == '.env' or relative.name.startswith('.env.'):
            continue
        path = target / relative
        for parent in path.parents:
            if parent == target:
                break
            if parent.is_symlink():
                raise WorkError('Browser verification does not copy source symlinks.')
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode):
            raise WorkError('Browser verification requires regular source files, not symlinks.')
        total += info.st_size
        if len(result) >= MAX_FILES or total > MAX_COPY_BYTES:
            raise WorkError('Candidate source exceeds the browser runtime copy limit.')
        data = _read(path, MAX_COPY_BYTES)
        result.append({'path': name, 'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)})
    return result


def failure_evidence(work, state, failure_hash, *, allow_consumed=False):
    """Revalidate saved immutable failure facts; never a passing receipt."""
    if not isinstance(failure_hash, str) or not re.fullmatch('[a-f0-9]{64}', failure_hash):
        raise WorkError('A current recorded browser failure is required.')
    quiz_path = work.directory / 'quiz-failures' / f'failure-{failure_hash}.json'
    if quiz_path.exists() or quiz_path.is_symlink():
        from delivery.quiz_failures import QuizFailures
        return QuizFailures(work).evidence(state, failure_hash, allow_consumed=allow_consumed)
    directory = work.directory / 'browser-plan'
    proof = _json(directory / f'failure-{failure_hash}.json')
    if digest(proof) != failure_hash or proof['candidate'] != state['expected_fingerprint'] or proof['definition_digest'] != state['definition_digest']:
        raise WorkError('The browser failure belongs to different source or scope.')
    consumed = directory / f'failure-{failure_hash}.consumed.json'
    if consumed.exists() or consumed.is_symlink():
        marker = _json(consumed)
        if not allow_consumed or state.get('browser_failure_review_active') != failure_hash or marker.get('failure_hash') != failure_hash:
            raise WorkError('This browser failure was already sent to QA; it cannot be replayed.')
    elif allow_consumed:
        raise WorkError('The browser failure has no matching reserved review.')
    host = HostVerification(work)
    recipe = host._recipe()
    if recipe['recipe_hash'] != proof['recipe_hash']:
        raise WorkError('The browser failure recipe changed; inspect its new evidence.')
    attempt = host._attempt(proof['attempt_id'])
    report = host._report(attempt, recipe)
    if digest(report) != proof['report_hash'] or report != proof['report']:
        raise WorkError('The recorded browser failure artifacts changed.')
    machine = _json(attempt / 'host-observations.json')
    if (machine.get('candidate') != proof['candidate'] or machine.get('plan_hash') != proof['plan_hash']
            or machine.get('failure_kind') != 'assertion' or machine.get('source_unchanged') is not True
            or machine.get('cleanup_verified') is not True or not machine.get('cleanup')
            or any(item.get('returncode') is None for item in machine['cleanup'])):
        raise WorkError('Only completed, cleaned-up browser assertion failures can be reviewed by QA.')
    return proof


class BrowserVerification:
    def __init__(self, work, recipe_factory=None):
        self.work = work
        self.recipe_factory = recipe_factory
        self.directory = work.directory / 'browser-plan'
        self.path = self.directory / 'plan.json'

    def eligible(self):
        try:
            marker = self.work.root.parent / 'delivery-starter' / 'dependency-transition.json'
            if marker.exists() or marker.is_symlink():
                from delivery.dependency_updates import assert_dependency_consistent
                assert_dependency_consistent(self.work.target)
            state = self.work.load()
            checks = state['definition']['checks']
            recipe = str(self.work.root.parent / 'delivery-starter' / 'recipe.py')
            phases = {argv[2] for argv in checks if len(argv) == 3 and argv[1] == recipe}
            if phases != {'compile', 'unit', 'smoke'}:
                return False
            metadata = self.work.root.parent / 'delivery-starter' / 'manifest.json'
            if metadata.is_file() and not metadata.is_symlink():
                starter_id = _json(metadata).get('starter_id')
                if starter_id in {'react-ts-v1', 'next-ts-v1'}:
                    return True
                if starter_id and starter_id != 'local-web-v1':
                    return False
            return bool((self.work.target / 'app.py').is_file() and not (self.work.target / 'app.py').is_symlink())
        except (WorkError, OSError, KeyError, TypeError):
            return False

    def _record(self):
        _directory(self.directory)
        record = _json(self.path)
        if record.get('plan_hash') != digest(record['binding']):
            raise WorkError('The reviewed browser plan changed. Prepare it again.')
        validate_plan(record['binding']['plan'])
        if record['binding']['target'] != str(self.work.target) or record['binding']['run_id'] != self.work.run_id:
            raise WorkError('Browser plan belongs to another project or run.')
        return record



    def _preserve_current_plan(self):
        if not self.path.exists() and not self.path.is_symlink():
            return
        raw = _json(self.path)
        if raw.get('status') != 'review':
            return
        record = self._record()
        history = self.directory / 'history'
        _directory(history, create=True)
        destination = history / (digest(record) + '.json')
        if destination.exists() or destination.is_symlink():
            if _json(destination) != record:
                raise WorkError('The immutable browser-plan history changed. Inspect it before requesting a new plan.')
            return
        data = _read(self.path)
        if json.loads(data) != record:
            raise WorkError('Browser plan changed while preserving its history. Review it again.')
        with destination.open('xb') as stream:
            destination.chmod(0o600)
            stream.write(data)

    def _eligible_state(self, state):
        if not self.eligible() or state['status'] != 'blocked' or state.get('blocked_kind') not in {'prerequisite', 'execution_readiness'} or state.get('inflight') or state.get('phase') != 'qa':
            raise WorkError('Browser planning is available only for a supported local-web candidate waiting at QA.')
        self.work._assert_source(state)
        self.work._assert_approval(state)

    def view(self, active=False):
        state = self.work.load()
        available = self.eligible() and self.recipe_factory is not None
        waiting = state['status'] == 'blocked' and state.get('blocked_kind') in {'prerequisite', 'execution_readiness'} and state.get('phase') == 'qa'
        remaining = max(0, self.work.effective_limits(state)['max_invocations'] - len(state['attempts']))
        view = {'available': available, 'status': 'missing', 'plan_hash': None, 'candidate': None,
                'current_candidate': state['expected_fingerprint'], 'summary': '', 'cases': [],
                'effects': EFFECTS, 'error': None, 'can_prepare': bool(available and waiting and remaining and not state.get('inflight')),
                'can_review': False, 'can_rebind': False, 'remaining_calls': remaining,
                'can_review_failure': False, 'failure_hash': None}
        if not remaining:
            view['error'] = 'No AI planning steps remain. Running an existing reviewed plan uses no AI call; a new plan needs an approved allowance.'
        if not self.path.exists() and not self.path.is_symlink():
            return view
        try:
            raw = _json(self.path)
            if raw.get('status') in {'preparing', 'failed'}:
                view.update(status=raw['status'] if raw['status'] != 'preparing' or active else 'interrupted',
                            error=raw.get('error'), candidate=raw.get('candidate'), can_prepare=False if raw['status'] == 'preparing' else view['can_prepare'])
                return view
            record = self._record()
            binding = record['binding']
            stale = binding['candidate'] != state['expected_fingerprint'] or binding['definition_digest'] != state['definition_digest']
            view.update(status='stale' if stale else 'review', plan_hash=record['plan_hash'], candidate=binding['candidate'],
                        summary=binding['plan']['summary'], cases=binding['plan']['cases'],
                        coverage=binding['plan'].get('coverage'),
                        can_review=bool(waiting and not stale and not state.get('inflight')),
                        can_rebind=bool(waiting and stale and binding['definition_digest'] == state['definition_digest'] and not state.get('inflight')))
            if waiting and not stale and not state.get('inflight'):
                failure = self._current_failure(state, record)
                if failure:
                    view.update(can_review_failure=True, failure_hash=digest(failure))
            # A plan QA already reviewed as failed will fail the same way again: steer to a new plan.
            view['already_failed'] = self._reviewed_failures(record['plan_hash'], binding['candidate'])
        except (WorkError, OSError, ValueError, KeyError, TypeError):
            view.update(status='failed', error='Saved browser plan is unavailable or changed. Inspect it before preparing another.')
        return view

    def _reviewed_failures(self, plan_hash, candidate):
        count = 0
        for marker in self.directory.glob('failure-*.consumed.json'):
            identity = marker.name[len('failure-'):-len('.consumed.json')]
            if not re.fullmatch(r'[a-f0-9]{64}', identity):
                continue
            try:
                consumed = _json(marker)
                proof = _json(marker.with_name('failure-' + identity + '.json'))
                if (not isinstance(consumed, dict) or not isinstance(proof, dict)
                        or consumed.get('failure_hash') != identity or digest(proof) != identity
                        or consumed.get('candidate') != candidate or proof.get('candidate') != candidate
                        or proof.get('plan_hash') != plan_hash
                        or type(consumed.get('qa_attempt')) is not int or consumed['qa_attempt'] < 1
                        or not isinstance(proof.get('report'), dict) or proof['report'].get('status') != 'failed'
                        or proof.get('report_hash') != digest(proof['report'])):
                    continue
                count += 1
            except (WorkError, OSError, ValueError, TypeError, KeyError):
                continue
        return count

    def _current_failure(self, state, record):
        try:
            host = HostVerification(self.work)
            recipe = host._recipe()
            journal = host._read_json(host.directory / 'journal.json')
            if (journal.get('status') != 'failed' or journal.get('error') or not journal.get('report')
                    or recipe['recipe_hash'] != record.get('recipe_hash')
                    or journal.get('candidate') != state['expected_fingerprint']
                    or journal.get('blocker_hash') != blocker_digest(state)
                    or recipe['definition']['id'] != 'local-web-browser-v1'):
                return None
            attempt = host._attempt(journal['attempt_id'])
            report = host._report(attempt, recipe)
            if report != journal['report'] or report['status'] != 'failed':
                return None
            machine = _json(attempt / 'host-observations.json')
            if (machine.get('failure_kind') != 'assertion' or machine.get('source_unchanged') is not True
                    or machine.get('cleanup_verified') is not True or machine.get('candidate') != state['expected_fingerprint']
                    or machine.get('plan_hash') != record['plan_hash'] or not machine.get('cleanup')
                    or any(item.get('returncode') is None for item in machine['cleanup'])):
                return None
            proof = {'candidate': state['expected_fingerprint'], 'definition_digest': state['definition_digest'],
                     'plan_hash': record['plan_hash'], 'recipe_hash': recipe['recipe_hash'],
                     'attempt_id': journal['attempt_id'], 'report': report, 'report_hash': digest(report)}
            if (self.directory / f'failure-{digest(proof)}.consumed.json').exists():
                return None
            return proof
        except (WorkError, OSError, ValueError, KeyError, TypeError):
            return None

    def review_failure(self, plan_hash, candidate, actor, failure_hash):
        if not isinstance(actor, str) or not actor.strip() or len(actor) > 200:
            raise WorkError('Name the local reviewer for these failed browser observations.')
        if self.work.executor is None:
            raise WorkError('A QA execution adapter must be configured.')
        with self.work.locked():
            state = self.work.load()
            self._eligible_state(state)
            record = self._record()
            if record['plan_hash'] != plan_hash or state['expected_fingerprint'] != candidate:
                raise WorkError('Review the exact current browser plan and candidate.')
            proof = self._current_failure(state, record)
            if proof is None or digest(proof) != failure_hash:
                raise WorkError('The browser failure changed or is not eligible for one QA review.')
            atomic_json(self.directory / f'failure-{failure_hash}.json', proof)
        return self.work.resume(browser_failure_evidence=failure_hash)

    def prepare(self, executor):
        with self.work.locked():
            state = self.work.load()
            self._eligible_state(state)
            _directory(self.directory, create=True)
            host = HostVerification(self.work)
            host._root(True)
            atomic_json(host.directory / 'required.json', {'target': str(self.work.target), 'run_id': self.work.run_id,
                                                        'definition_digest': state['definition_digest']})
            if len(state['attempts']) >= self.work.effective_limits(state)['max_invocations']:
                state['limit_pending'] = {'action': 'browser_plan', 'role': 'product_lead', 'phase': 'qa'}
                self.work._block(state, 'Agent invocation limit reached; browser planning made no call.', 'limit')
                raise WorkError('Review an approved capacity extension before preparing browser checks.')
            manifest = source_files(self.work.target)
            source, size = [], 0
            for entry in manifest:
                data = _read(self.work.target / entry['path'], MAX_COPY_BYTES)
                try:
                    content = data.decode('utf-8')
                except UnicodeError:
                    continue
                if size + len(data) > MAX_SOURCE_BYTES:
                    continue
                source.append({'path': entry['path'], 'content': content})
                size += len(data)
            if not self.work._prepare_execution(state, executor=executor):
                state['execution_readiness']['action'] = 'browser_plan'
                self.work.save(state, 'browser.preflight_blocked')
                raise WorkError(state['reason'])
            self._preserve_current_plan()
            number = self.work.next_attempt_number(state)
            relative = f'attempts/{number:02d}-browser-plan'
            attempt = {'number': number, 'role': 'product_lead', 'purpose': 'browser_plan', 'directory': relative,
                       'started_at': now(), 'source_before': state['expected_fingerprint']}
            prompt = ('Prepare browser evidence for the approved local web app. The trusted runtime handles the selected starter and verifies at desktop1440px and narrow320px. Use only a bounded DECLARATIVE plan; '
                      'HARD LIMIT: schema_version 3; 12 cases maximum, 12 steps per case maximum, 96 total steps maximum. '
                      'When a criterion describes a dependent interaction sequence, execute the entire sequence and its intermediate assertions in one case on the same page. Do not claim a compound sequence fully covered by splitting it across fresh pages. '
                      'Coverage must list each exact approved criterion once with known case_ids and/or a not_covered_reason: case_ids with an empty reason means fully covered; case_ids plus a reason means partially covered and the reason names the uncovered part; no case_ids requires a reason. Unknown/manual evidence is never a pass. '
                      'never edit files, run commands, call tools, request secrets or invent passing observations. '
                      'HARD LIMIT: at most 96 steps total across all cases (sum of every case.steps length). Prefer fewer, sharper cases over exhaustive coverage. Plans with more than 96 steps are rejected. '
                      'All cases execute sequentially against a fresh copied app per desktop/narrow viewport. '
                      'Each case opens a fresh page at /. Data persists between cases. Use semantic label/role/text targets. '
                      'For assert_text/assert_contains only, target=null asserts the fixed document body text, including plaintext/JSON endpoints. '
                      'Other element actions still require semantic targets; press may use null for page keyboard. '
                      'For role targets an empty name selects all elements of that role. Inactive step fields are null. '
                      'Only visit uses path; fill/press/assert_text/assert_contains/assert_value use value; assert_count uses count. '
                  'Optional clock_install and clipboard_mode are setup steps before all interactions. clock_install pauses browser time at a fixed epoch before navigation. '
                  'clock_advance uses count milliseconds (1..600000), requires clock_install, at most 600000ms per case and 3600000ms total; it fast-forwards timers, never waits real minutes. After a visit, click or restart, put an assert_* step that observes the resulting state BEFORE any clock_advance (async work such as unlocking finishes in real time, so advancing first races it); plans that skip this are rejected. '
                  'clipboard_mode value available/unavailable/denied installs an isolated in-memory navigator.clipboard.writeText/readText; no OS clipboard or permissions are used. '
                  'assert_clipboard uses value for exact memory text after reviewed UI actions; unavailable removes the API; denied rejects text operations with NotAllowedError. Test each feedback path with semantic assertions. '
                  'These capabilities cover browser DOM timers and clipboard text only, not server time, native clipboard, browser permission UX, OS lock, encryption, or security guarantees. '
                      'press may target null for page keyboard; press value must be one of ' + ', '.join(sorted(KEYS)) + ' (use fill to type text). restart stops the owned app and opens the same page path on a new port. '
                      'storage_readonly value on/off affects only copied .local and is restored after the case. '
                      'Cover the approved browser criteria with meaningful observable assertions and reproducible test input. '
                      'Do not assert that a check passed: these instructions will be reviewed and then actually executed. '
                      'No external URLs, arbitrary selectors/code, unsupported tool or dependency installation.\n'
                      + json.dumps({'criteria': state['proposal']['acceptance_criteria'], 'qa': state.get('reports', {}).get('qa'),
                                    'source': source, 'source_truncated': len(source) < len(manifest)}, ensure_ascii=False))
            self.work._assert_source(state)
            state['attempts'].append(attempt)
            state['inflight'] = attempt
            self.work.save(state, 'execution.started', {'role': 'product_lead', 'purpose': 'browser_plan', 'attempt': number})
            atomic_json(self.path, {'status': 'preparing', 'candidate': state['expected_fingerprint'], 'error': None})
            error, plan, result = None, None, None
            try:
                result = executor.execute(ExecutionRequest(role='product_lead', prompt=prompt, target=self.work.target,
                    output_schema=copy.deepcopy(PLAN_SCHEMA), output_dir=self.work.directory / relative,
                    timeout_seconds=min(180, state['definition']['timeout_seconds'])))
                if result.status != 'completed' or result.returncode != 0:
                    raise WorkError('The browser-plan reply did not complete. Its reserved role call remains consumed.')
                plan = validate_plan(result.report, generating=True, criteria=state['proposal']['acceptance_criteria'])
            except WorkError as failure:
                error = str(failure)[:1500]
            except Exception as failure:
                from delivery.execution.port import ExecutionNotStarted
                if isinstance(failure, ExecutionNotStarted):
                    self.work._not_started(state, attempt, failure)
                    error = state['reason']
                    if state.get('execution_readiness'): state['execution_readiness']['action'] = 'browser_plan'
                else:
                    error = 'Browser planner dispatch failed without proof it never started. The reserved call remains charged; inspect its saved attempt before retrying.'
            after = source_fingerprint(self.work.target)
            attempt.update(status=attempt.get('status') if attempt.get('status') in {'not_started', 'dispatch_uncertain'} else 'completed' if plan else 'failed', source_after=after,
                           returncode=result.returncode if result else None, thread_id=result.thread_id if result else None,
                           stdout_path=str(result.stdout_path) if result else None, stderr_path=str(result.stderr_path) if result else None,
                           error=error)
            state['inflight'] = None
            self.work.save(state, 'execution.finished', {'role': 'product_lead', 'purpose': 'browser_plan', 'attempt': number, 'status': attempt['status']})
            if after != attempt['source_before']:
                self.work._block(state, 'Read-only browser planning changed candidate source. Inspect before recovery.', 'integrity')
                error = 'Read-only browser planning changed source; no plan can be reviewed.'
                plan = None
            if plan:
                binding = {'target': str(self.work.target), 'run_id': self.work.run_id,
                           'candidate': state['expected_fingerprint'], 'definition_digest': state['definition_digest'],
                           'plan': plan}
                atomic_json(self.path, {'status': 'review', 'binding': binding, 'plan_hash': digest(binding), 'created_at': now()})
            else:
                atomic_json(self.path, {'status': 'failed', 'candidate': state['expected_fingerprint'], 'error': error})
        return self.view()

    def rebind(self, plan_hash, candidate):
        with self.work.locked():
            state = self.work.load()
            self._eligible_state(state)
            old = self._record()
            if old['plan_hash'] != plan_hash or state['expected_fingerprint'] != candidate or old['binding']['definition_digest'] != state['definition_digest']:
                raise WorkError('Review the exact plan and current candidate before rebinding browser checks.')
            binding = dict(old['binding'], candidate=candidate)
            atomic_json(self.path, {'status': 'review', 'binding': binding, 'plan_hash': digest(binding),
                                   'created_at': now(), 'previous_plan_hash': old['plan_hash']})
        return self.view()

    def register(self, plan_hash, candidate, actor):
        if not isinstance(actor, str) or not actor.strip() or len(actor) > 200:
            raise WorkError('Name the local reviewer for this browser plan.')
        if self.recipe_factory is None:
            raise WorkError('The trusted browser runtime is not configured.')
        with self.work.locked():
            state = self.work.load()
            self._eligible_state(state)
            record = self._record()
            if record['plan_hash'] != plan_hash or record['binding']['candidate'] != candidate or candidate != state['expected_fingerprint']:
                raise WorkError('Review the exact current browser plan and candidate.')
            spec = dict(record['binding'], plan_hash=plan_hash, files=source_files(self.work.target))
            metadata = self.work.root.parent / 'delivery-starter' / 'manifest.json'
            if metadata.is_file() and not metadata.is_symlink():
                starter_id = _json(metadata).get('starter_id')
                if starter_id in {'react-ts-v1', 'next-ts-v1'}:
                    directory = metadata.parent
                    files = []
                    for name in ('recipe.py', 'manifest.json', 'dependencies.json'):
                        path = directory / name
                        _directory(path.parent)
                        data = _read(path, 20 * 1024 * 1024)
                        files.append({'path': name, 'sha256': hashlib.sha256(data).hexdigest()})
                    spec['starter_runtime'] = {'id': starter_id, 'files': files}
                    record['starter_files'] = [{'source': str(directory / item['path']), 'path': 'starter/' + item['path']} for item in files]
            spec_path = self.directory / f'spec-{plan_hash}.json'
            atomic_json(spec_path, spec)
            record['spec_path'] = str(spec_path)
        result = HostVerification(self.work).register(self.recipe_factory(record), actor)
        if result['candidate'] != candidate:
            raise WorkError('The candidate changed during browser registration. Review and rebind before running.')
        with self.work.locked():
            current = self._record()
            if current['plan_hash'] != plan_hash:
                raise WorkError('The browser plan changed during registration.')
            current['recipe_hash'] = result['recipe_hash']
            atomic_json(self.path, current)
        return result
