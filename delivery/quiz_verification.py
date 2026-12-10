"""Trusted, no-model verification setup for the supported Jul-quiz interface."""
from __future__ import annotations

from pathlib import Path
import sys

from delivery.browser_toolkit import toolkit_status
from delivery.browser_verification import BrowserVerification, source_files
from delivery.accepted_handoff import safe_path
from delivery.host_verification import HostVerification
from delivery.project_setup import _directory, _read
from delivery.work import WorkError, atomic_json, source_fingerprint

RECIPE_ID = 'jul-quiz-browser-v1'
CHECKS = [
    ('configured-qr', 'Decode the actual configured QR image and observe the exact join link'),
    ('same-profile-join', 'Overlapping joins from one browser do not strand an orphan participant'),
    ('independent-guests', 'Independent same-name guests, blank rejection and distinct sessions'),
    ('questions-authorization', 'Twenty native questions, invalid answers, frozen roster and guest authorization'),
    ('submitted-restart', 'Submitted identity and counts survive a real populated process restart'),
    ('reveal-restart', 'Concurrent final retry reveals one assignment set retained after process restart'),
    ('round-replacement', 'Host replacement creates a clean roster and rejects old participant sessions'),
    ('matching-fixtures', 'Independently scored highest-pair, tie and odd-trio browser fixtures'),
    ('host-recovery', 'Local-owner one-time recovery retains the round and excludes guest/old-host takeover'),
    ('unicode-validation', 'Malformed Unicode returns a validation response rather than dropping the request'),
    ('keyboard-layout', 'Native keyboard/focus and participant320/host1440 layout observations'),
    ('browser-integrity', 'No uncaught page errors, non-loopback requests or leaked owned listeners'),
]
MANUAL_CHECKS = [
    {'id': 'event-phone', 'title': 'Open the configured event URL on an actual phone',
     'status': 'pending', 'detail': 'The local fixture does not establish a deployed endpoint or a physical phone scan.'},
    {'id': 'projector-brand', 'title': 'Confirm the approved palette and projector viewing distance',
     'status': 'pending', 'detail': 'Chromium pixels do not establish organizer approval or physical projector readability.'},
]
JOIN_URL = 'https://julquiz.example/mingel?lang=sv&from=qr#start'


class QuizVerification:
    def __init__(self, work):
        self.work = work
        self.directory = work.directory / 'quiz-verification'

    def _supported(self):
        if not BrowserVerification(self.work).eligible():
            raise WorkError('This verifier requires the protected local Python web starter.')
        required = {
            'app.py': ['def make_server(', 'join_url', 'db_path'],
            'quiz.py': ['class Quiz', 'def participant(', 'def progress(', 'def submit('],
            'qr.py': ['def png('],
            'static/index.html': ['guest-view', 'join-template', 'quiz-template'],
            'static/host.html': ['join-qr', 'join-link', 'joined', 'completed'],
        }
        for name, markers in required.items():
            path = self.work.target / name
            _directory(path.parent)
            text = _read(path, 1024 * 1024).decode('utf-8')
            if any(marker not in text for marker in markers):
                raise WorkError('The candidate does not implement the supported Jul-quiz verification interface.')

    def view(self):
        result = {'supported': False, 'can_prepare': False, 'reason': None,
                  'recipe_id': RECIPE_ID, 'checks': [{'id': key, 'title': title} for key, title in CHECKS],
                  'manual_checks': MANUAL_CHECKS}
        try:
            self._supported()
            result['supported'] = True
            state = self.work.load()
            HostVerification(self.work)._eligible(state)
            if not toolkit_status()['available']:
                raise WorkError('The managed Chromium toolkit is unavailable; use the existing toolkit setup. No installation runs from this action.')
            result['can_prepare'] = True
        except (WorkError, OSError, ValueError, UnicodeError) as error:
            result['reason'] = str(error)
        from delivery.quiz_failures import QuizFailures
        result['failure_review'] = QuizFailures(self.work).view()
        return result

    def prepare(self, candidate, actor):
        if not isinstance(actor, str) or not actor.strip() or len(actor) > 120 or any(ord(c) < 32 for c in actor):
            raise WorkError('Name the operator preparing these exact local checks.')
        view = self.view()
        if not view['can_prepare']:
            raise WorkError(view['reason'] or 'Jul-quiz verification is unavailable.')
        with self.work.locked():
            state = self.work.load()
            HostVerification(self.work)._eligible(state)
            self._supported()
            if candidate != state['expected_fingerprint'] or candidate != source_fingerprint(self.work.target):
                raise WorkError('Candidate changed; inspect the current QA recovery before preparing checks.')
            manifest = source_files(self.work.target)
            for entry in manifest:
                path = safe_path(entry['path'])
                if path.suffix.lower() in {'.db', '.sqlite', '.sqlite3'} or path.name.endswith(('-wal', '-shm')):
                    raise WorkError('Quiz verification never copies existing database or SQLite journal files, even when tracked.')
            spec = {'schema_version': 1, 'target': str(self.work.target), 'run_id': self.work.run_id,
                    'candidate': candidate, 'definition_digest': state['definition_digest'],
                    'manifest': manifest, 'join_url': JOIN_URL}
            _directory(self.directory, create=True)
            spec_path = self.directory / 'quiz-spec.json'
            if spec_path.is_symlink():
                raise WorkError('Unsafe quiz verification metadata.')
            atomic_json(spec_path, spec)
        root = Path(__file__).resolve().parents[1]
        adapter = root / 'adapters' / 'web'
        recipe = {'schema_version': 1, 'id': RECIPE_ID, 'title': 'Verify Jul-quiz with independent participants',
                  'description': 'Run fixed local-only browser/process observations on a disposable candidate copy. Physical phone/projector checks remain separate and pending.',
                  'effects': [
                      'Copy bounded source only into disposable app storage; never copy real quiz data or private configuration.',
                      'Run the copied app and isolated Chromium worker in separate loopback-only Codex sandboxes with no dependency downloads.',
                      'Create isolated host and guest browser sessions, answer owned fixture rounds and inspect actual DOM, focus and screenshots.',
                      'Decode the generated QR image for a fixed non-local fixture URL without fetching that external endpoint.',
                      'Restart owned app processes on the same port and disposable database; replace owned rounds and test old-session refusal.',
                      'If supported, invoke the fixed local --recover-host --data-path operation only on the copied database; redeem its one-time token privately and never export it.',
                      'Capture immutable machine evidence, then stop all owned children and remove disposable browser/session data. No phone, projector or brand approval is claimed.',
                  ],
                  'checks': [{'id': key, 'title': title} for key, title in CHECKS],
                  'argv': [str(Path(sys.executable).absolute()), '{recipe_root}/jul_quiz_runner.py',
                           '--target', '{target}', '--output', '{output}', '--spec', '{recipe_root}/quiz-spec.json',
                           '--core', str(root), '--python', str(Path(sys.executable).absolute())],
                  'files': [{'source': str(adapter / name), 'path': name} for name in
                            ('jul_quiz_runner.py', 'jul_quiz_qr.py', 'runner.py')]
                           + [{'source': str(spec_path), 'path': 'quiz-spec.json'}],
                  'timeout_seconds': 480}
        # HostVerification performs a second locked eligibility/source check;
        # its frozen recipe binds this spec, helper bytes, candidate and blocker.
        result = HostVerification(self.work).register(recipe, actor)
        if result.get('candidate') != candidate:
            raise WorkError('Candidate changed while preparing checks; review and prepare the current source again.')
        from delivery.event_observations import EventObservations
        EventObservations(self.work).require()
        return result
