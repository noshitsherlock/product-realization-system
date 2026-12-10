"""Read-only candidate preview eligibility and separately reviewed LAN exposure."""
from __future__ import annotations

import ipaddress
import json
from pathlib import Path
import re
import socket
import subprocess
import sys

from delivery.accepted_handoff import AcceptedHandoff
from delivery.project_preview import ACTIVE, CORE, runtime_snapshot, validate_snapshot
from delivery.project_setup import _directory, _json, _read
from delivery.work import WorkError, atomic_json, digest, now


def review_interface(target, run_id):
    from delivery.quiz_verification import QuizVerification
    from delivery.work import Coordinator
    try:
        QuizVerification(Coordinator(Path(target), run_id))._supported()
        return 'jul-quiz-v1'
    except (WorkError, OSError, ValueError, UnicodeError):
        return None


def private_ipv4(address):
    if not isinstance(address, str):
        return False
    try:
        value = ipaddress.IPv4Address(address)
    except (ValueError, TypeError):
        return False
    return any(value in ipaddress.ip_network(block) for block in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))


def local_addresses():
    """Inspect local interface configuration; never contact an external service."""
    executable = Path('/sbin/ifconfig')
    if not executable.is_file():
        return []
    try:
        output = subprocess.run([str(executable)], stdin=subprocess.DEVNULL, capture_output=True,
                                text=True, timeout=3, env={'PATH': '/usr/bin:/bin:/sbin'}).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    interface, result = '', []
    for line in output.splitlines():
        if line and not line[0].isspace():
            interface = line.split(':', 1)[0]
        found = re.search(r'\binet\s+(\d+\.\d+\.\d+\.\d+)\b', line)
        if found and private_ipv4(found[1]):
            result.append({'address': found[1], 'label': interface + ' — ' + found[1]})
    return sorted({item['address']: item for item in result}.values(), key=lambda item: item['address'])


FIREWALL_TOOL = Path('/usr/libexec/ApplicationFirewall/socketfilterfw')


def _python_application(runtime):
    """Find the app belonging to the actual protected Python executable."""
    try:
        executable = Path(runtime['tools']['python']['path']).resolve(strict=True)
    except (KeyError, OSError, TypeError, ValueError):
        return None
    if not executable.is_file():
        return None
    for parent in executable.parents:
        if parent.suffix == '.app' and parent.is_dir():
            return parent
    version = executable.parent.parent
    if executable.parent.name == 'bin' and version.parent.name == 'Versions' and version.parent.parent.name == 'Python.framework':
        application = version / 'Resources' / 'Python.app'
        if application.is_dir() and not application.is_symlink():
            return application
    return None


def network_check(runtime):
    """Read macOS application-firewall state; never change settings or permissions."""
    result = {'status': 'unknown', 'application_path': None,
              'reason': 'The runtime firewall status could not be established. Phone connectivity still needs an actual same-Wi-Fi check.',
              'steps': []}
    if sys.platform != 'darwin':
        result.update(status='not_applicable', reason='This application-firewall diagnostic applies to macOS only. Phone connectivity remains unverified.')
        return result
    application = _python_application(runtime)
    if application:
        result['application_path'] = str(application)
        result['steps'] = [
            'Open System Settings → Network → Firewall → Options.',
            'Find the Python entry for ' + str(application) + '.',
            'If it is missing, click +, press Shift-Command-G, paste that exact application path, and add Python.app.',
            'Choose Allow incoming connections for this exact application, then confirm the setting.',
            'Return to this task and review phone testing again. Keep your phone and Mac on the same Wi-Fi.',
        ]
    if not application or not FIREWALL_TOOL.is_file():
        return result

    def read(*arguments):
        try:
            completed = subprocess.run([str(FIREWALL_TOOL), *arguments], stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=2,
                cwd='/', env={'PATH': '/usr/bin:/bin:/usr/sbin:/sbin', 'LANG': 'C', 'LC_ALL': 'C'})
        except (OSError, subprocess.TimeoutExpired):
            return None
        if completed.returncode != 0:
            return None
        return completed.stdout[:8192].strip()

    global_state = read('--getglobalstate')
    if global_state and re.search(r'\bState\s*=\s*0\b', global_state):
        result.update(status='not_applicable', reason='The macOS application firewall is currently disabled. This does not establish phone connectivity.', steps=[])
        return result
    if not global_state or not re.search(r'\bState\s*=\s*1\b', global_state):
        return result
    app_state = read('--getappblocked', str(application))
    if app_state == 'Incoming connection to ' + str(application) + ' is blocked.':
        result.update(status='blocked', reason='macOS Firewall blocks incoming connections to the Python application running this preview. Allow this exact app before enabling phone testing.')
    elif app_state in {'Incoming connection to ' + str(application) + ' is permitted.',
                       'Incoming connection to ' + str(application) + ' is allowed.'}:
        result.update(status='allowed', reason='macOS Firewall permits incoming connections to this Python application. Wi-Fi isolation, VPN and local-network permissions can still prevent phone access.', steps=[])
    return result


class ReviewPreview:
    def __init__(self, work, manager, project_id, addresses=None):
        self.work, self.manager, self.project_id = work, manager, project_id
        self.directory = work.directory / 'review-preview'
        self.addresses = addresses or local_addresses

    def authorize(self, candidate):
        state = self.work.load()
        if (state['status'] != 'blocked' or state.get('phase') != 'qa' or state.get('inflight')
                or state.get('acceptance') or state.get('closure')):
            raise WorkError('Start a review preview only for a stopped, unaccepted candidate waiting at QA.')
        self.work._assert_source(state)
        self.work._assert_approval(state)
        if candidate != state['expected_fingerprint']:
            raise WorkError('The review candidate changed; refresh this task.')
        runtime = runtime_snapshot(self.work.target, verify_tools=True)
        if runtime['starter_id'] != 'local-web-v1':
            raise WorkError('Review previews currently support the Python web starter only.')
        checks = state.get('check_results', [])
        frozen = state['definition']['checks']
        if (not frozen or len(checks) != len(frozen)
                or any(record.get('argv') != argv or record.get('candidate') != candidate
                       or record.get('returncode') != 0 or record.get('error')
                       for argv, record in zip(frozen, checks))
                or not any(event.get('event') == 'checks.passed' and event.get('detail', {}).get('candidate') == candidate
                           for event in state['events'])):
            raise WorkError('Passing frozen checks for this exact candidate are required before preview.')
        from delivery.work import CHECK_DIRECTORY, DIAGNOSTIC_FILE_BYTES
        for record in checks:
            if not any(event.get('event') == 'check.finished' and event.get('detail') == record
                       for event in state['events']):
                raise WorkError('A frozen check is missing its matching execution record.')
            relative = record.get('directory', '')
            if not isinstance(relative, str) or not CHECK_DIRECTORY.fullmatch(relative):
                raise WorkError('A frozen check has an unsafe evidence directory.')
            for name in ('stdout', 'stderr'):
                expected = record.get('output_identity', {}).get(name)
                _, observed = self.work._read_owned(relative + '/' + name + '.txt', DIAGNOSTIC_FILE_BYTES)
                if not expected or expected != observed:
                    raise WorkError('Frozen check output changed; fresh passing checks are required.')
        handoff = AcceptedHandoff(self.work)
        handoff._no_other_work(candidate)
        files = handoff._manifest(handoff._files())
        snapshot = {'target': str(self.work.target), 'candidate': candidate, 'source_fingerprint': candidate, 'files': files}
        validate_snapshot(snapshot)
        for item in files:
            path = Path(item['path'])
            if path.suffix.lower() in {'.db', '.sqlite', '.sqlite3'} or path.name.endswith(('-wal', '-shm')):
                raise WorkError('Review previews never copy existing databases or SQLite journals, even tracked. Temporary test storage is created separately.')
        return snapshot

    def _binding(self, candidate, record):
        snapshot = self.authorize(candidate)
        runtime = runtime_snapshot(self.work.target, verify_tools=True)
        if review_interface(self.work.target, self.work.run_id) != 'jul-quiz-v1':
            raise WorkError('Phone testing requires the trusted Jul-quiz launch interface.')
        paths = ('adapters/web/preview.py', 'adapters/web/participant_gateway.py')
        adapters = {name: digest((CORE / name).read_bytes().hex()) for name in paths}
        return {'candidate': candidate, 'preview_id': record['preview_id'], 'source': digest(snapshot),
                'runtime': digest(runtime), 'adapters': adapters}

    def _pending(self):
        path = self.directory / 'phone-review.json'
        if not path.exists() and not path.is_symlink():
            return None
        _directory(self.directory)
        record = _json(path)
        if not isinstance(record, dict) or set(record) != {'review_hash', 'review'}:
            raise WorkError('The saved phone-testing review is invalid.')
        review = record.get('review')
        if (not isinstance(review, dict) or not isinstance(review.get('binding'), dict)
                or not private_ipv4(review.get('address')) or type(review.get('port')) is not int
                or not 1 <= review['port'] <= 65535
                or review.get('participant_url') != f"http://{review['address']}:{review['port']}/"
                or not isinstance(review.get('effects'), list)
                or any(not isinstance(effect, str) for effect in review['effects'])
                or record.get('review_hash') != digest(review)):
            raise WorkError('The saved phone-testing review changed.')
        return record

    def view(self):
        state = self.work.load()
        candidate = state['expected_fingerprint']
        result = {'supported': False, 'reason': None, 'status': 'not_started', 'candidate': candidate,
                  'preview_id': None, 'owned_candidate': None, 'url': None, 'host_url': None, 'participant_url': None, 'logs': {},
                  'can_start': False, 'can_stop': False, 'can_restart': False,
                  'temporary_data': True, 'lan': {'supported': False, 'reason': None, 'addresses': [],
                    'status': 'disabled', 'can_prepare': False, 'can_enable': False, 'can_disable': False,
                    'participant_url': None, 'review': None,
                    'network_check': {'status': 'not_applicable', 'application_path': None, 'reason': 'Start a supported quiz review preview to check its network runtime.', 'steps': []}}}
        record = self.manager.status(self.project_id, self.work.run_id) if self.manager else None
        owned = bool(record and record.get('purpose') == 'review')
        active = owned and self.manager.active(self.project_id)
        if owned:
            result['owned_candidate'] = record['candidate']
            result.update({key: record.get(key) for key in ('status', 'preview_id', 'logs', 'error')})
            result['can_stop'] = bool(active)
            if record.get('status') == 'ready' and active:
                result.update(url=record.get('url'), host_url=record.get('host_url') if record.get('review_interface') == 'jul-quiz-v1' else None,
                              participant_url=record.get('url'))
            if record.get('lan') and active:
                result['lan'].update(status='enabled', can_disable=True, participant_url=record.get('participant_url'))
        try:
            if not self.manager:
                raise WorkError('Managed previews are unavailable in this dashboard.')
            self.authorize(candidate)
            result.update(supported=True, can_start=not self.manager.active(self.project_id), can_restart=bool(owned))
            interface = review_interface(self.work.target, self.work.run_id)
            if interface == 'jul-quiz-v1':
                diagnostic = network_check(runtime_snapshot(self.work.target))
                result['lan']['network_check'] = diagnostic
                addresses = self.addresses()
                if not addresses:
                    result['lan']['reason'] = 'No supported local private IPv4 interface is available. Connect this Mac and your phone to the same Wi-Fi, then refresh.'
                if diagnostic['status'] == 'blocked':
                    result['lan']['reason'] = diagnostic['reason']
                result['lan'].update(supported=True, addresses=addresses,
                    can_prepare=bool(active and record['status'] == 'ready' and record['candidate'] == candidate and addresses))
                pending = self._pending()
                if pending and owned and pending['review']['binding'] == self._binding(candidate, record):
                    review = dict(pending['review'], review_hash=pending['review_hash'])
                    result['lan'].update(review=review, can_enable=bool(active and record['status'] == 'ready'
                        and diagnostic['status'] != 'blocked'
                        and any(item['address'] == review['address'] for item in addresses)))
            else:
                result['lan']['reason'] = 'Phone testing supports the trusted Jul-quiz interface only.'
        except (WorkError, OSError, ValueError, KeyError) as error:
            result['reason'] = str(error)
            result.update(url=None, host_url=None, participant_url=None)
        return result

    def start(self, candidate):
        return self.manager.start(self.project_id, self.work.run_id, candidate, purpose='review')

    def stop(self, candidate):
        record = self.manager.status(self.project_id, self.work.run_id)
        if not record or record.get('purpose') != 'review' or record.get('candidate') != candidate:
            raise WorkError('No matching owned review preview is available to stop.')
        return self.manager.stop(self.project_id, self.work.run_id, candidate)

    def restart(self, candidate):
        self.authorize(candidate)
        return self.manager.restart(self.project_id, self.work.run_id, candidate, purpose='review')

    def prepare_phone(self, candidate, address):
        if not private_ipv4(address) or address not in {item['address'] for item in self.addresses()}:
            raise WorkError('Choose an actual local private IPv4 interface from this Mac.')
        record = self.manager.status(self.project_id, self.work.run_id)
        if not record or record.get('purpose') != 'review' or record.get('status') != 'ready' or not self.manager.active(self.project_id):
            raise WorkError('Start this candidate review preview and wait until it is ready first.')
        binding = self._binding(candidate, record)
        # Reserve nothing and expose no listener during preparation. A conflicting port at enable is a refusal.
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', 0))
            port = probe.getsockname()[1]
        review = {'binding': binding, 'address': address, 'port': port,
                  'participant_url': f'http://{address}:{port}/', 'prepared_at': now(),
                  'effects': ['Restart the isolated test app; all temporary preview data is reset.',
                              'Expose participant pages only on this selected private interface.',
                              'Keep host controls and the factory dashboard on this Mac.',
                              'Stop or disable phone testing to close the owned listener.',
                              'Mac readiness does not prove phone or projector checks.']}
        _directory(self.directory, create=True)
        record = {'review': review, 'review_hash': digest(review)}
        atomic_json(self.directory / 'phone-review.json', record)
        return dict(review, review_hash=record['review_hash'])

    def enable_phone(self, candidate, review_hash, actor, confirmed):
        if confirmed is not True or not isinstance(actor, str) or not actor.strip() or len(actor.encode()) > 200:
            raise WorkError('Confirm this exact network review and supply your name.')
        pending = self._pending()
        record = self.manager.status(self.project_id, self.work.run_id)
        if not pending or pending['review_hash'] != review_hash or not record or record.get('status') != 'ready' or not self.manager.active(self.project_id):
            raise WorkError('The exact reviewed active preview is no longer available.')
        review = pending['review']
        if review['binding'] != self._binding(candidate, record):
            raise WorkError('Candidate, preview, runtime or gateway changed; prepare a new review.')
        if review['address'] not in {item['address'] for item in self.addresses()}:
            raise WorkError('The selected network interface is no longer available.')
        diagnostic = network_check(runtime_snapshot(self.work.target))
        if diagnostic['status'] == 'blocked':
            raise WorkError(diagnostic['reason'] + ' Application: ' + diagnostic['application_path'])
        atomic_json(self.directory / 'phone-approval.json', {'review_hash': review_hash, 'actor': actor.strip(), 'confirmed': True, 'at': now()})
        return self.manager.restart(self.project_id, self.work.run_id, candidate, purpose='review',
                                    lan={'address': review['address'], 'port': review['port']})

    def disable_phone(self, candidate):
        # Stop remains available even when source/runtime/interface identity has become stale.
        return self.stop(candidate)
