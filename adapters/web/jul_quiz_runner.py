"""Fixed Jul-quiz observations; candidate and browser execute in separate sandboxes.

No model-authored browser program, browser-supplied argv, original data or public
event endpoint is executed. Human phone/projector checks are not part of this
machine report. Session/recovery secrets stay in temporary private memory/files.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit
import urllib.request
import uuid

CHECK_IDS = ['configured-qr', 'same-profile-join', 'independent-guests', 'questions-authorization',
             'submitted-restart', 'reveal-restart', 'round-replacement', 'matching-fixtures',
             'host-recovery', 'unicode-validation', 'keyboard-layout', 'browser-integrity']
JOIN_URL = 'https://julquiz.example/mingel?lang=sv&from=qr#start'
LAUNCHER = '''import json,os,sys
from pathlib import Path
os.environ['DELIVERY_SMOKE_TOKEN']=sys.argv.pop(1)
sys.path.insert(0,str(Path.cwd()))
from app import make_server
server=make_server(int(sys.argv[1]),db_path=Path('.local/quiz.sqlite3'),join_url=sys.argv[2])
print(json.dumps({'port':server.server_address[1]}),flush=True)
try:server.serve_forever()
finally:server.server_close()
'''
LAYOUT = '''() => ({width:innerWidth,scroll:Math.max(document.documentElement.scrollWidth,document.body.scrollWidth),
 controls:[...document.querySelectorAll('button:not([hidden]),input,a')].filter(e=>e.getBoundingClientRect().width).map(e=>{const r=e.getBoundingClientRect();return {tag:e.tagName,left:r.left,right:r.right,width:r.width,height:r.height}})})'''
FOCUS = '''e => ({focused:document.activeElement===e,visible:e.matches(':focus-visible'),outline:getComputedStyle(e).outlineStyle,width:getComputedStyle(e).outlineWidth})'''


def write(path, value):
    temporary = path.with_suffix(path.suffix + '.new')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2))
    temporary.replace(path)


def read(path, limit=1_000_000):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > limit:
        raise ValueError('Unsafe or oversized quiz evidence.')
    return json.loads(path.read_text())


class UnsupportedCheck(Exception):
    pass


def independently_match(responses):
    """Naive repeated maximum selection; does not import candidate matching."""
    remaining = list(range(len(responses)))
    groups = []

    def score(i, j):
        return sum(a == b for a, b in zip(responses[i], responses[j]))

    while len(remaining) >= 2:
        pairs = [(score(i, j), i, j) for pos, i in enumerate(remaining) for j in remaining[pos + 1:]]
        _, i, j = min(pairs, key=lambda x: (-x[0], x[1], x[2]))
        groups.append([i, j])
        remaining.remove(i)
        remaining.remove(j)
    if remaining:
        extra = remaining[0]
        best = min(groups, key=lambda group: (-sum(score(extra, i) for i in group), group[0], group[1]))
        best.append(extra)
    return groups


def browser_worker(config_path):
    # This branch runs inside the browser-only sandbox. It cannot read candidate
    # files/database, original source, credentials, or the controller metadata.
    os.environ['PLAYWRIGHT_BROWSERS_PATH'] = str(Path(sys.prefix) / 'delivery-browsers')
    from playwright.sync_api import sync_playwright, expect
    from jul_quiz_qr import decode_png
    from runner import install_context_clipboard

    workspace = config_path.parent
    config = read(config_path)
    origin = config['origin']
    port = urlsplit(origin).port
    contexts, observations, screenshots, errors, rejected = [], [], [], [], []
    sequence = 0
    browsers = []

    def operation(name):
        nonlocal sequence
        sequence += 1
        write(workspace / 'operation.json', {'sequence': sequence, 'operation': name})
        deadline = min(config['deadline'], time.monotonic() + 40)
        while time.monotonic() < deadline:
            path = workspace / 'operation-result.json'
            if path.exists():
                reply = read(path)
                if reply.get('sequence') == sequence:
                    if reply.get('status') == 'unsupported':
                        raise UnsupportedCheck(reply['message'])
                    if reply.get('status') != 'passed':
                        raise ValueError('Owned application operation failed: ' + name)
                    return reply
            time.sleep(.05)
        raise ValueError('Owned application operation timed out: ' + name)

    def context(width=320):
        if len(contexts) >= 20:
            raise ValueError('The fixed quiz observer exceeded its actor-launch bound.')
        # Chromium's confined single-process runtime cannot safely multiplex
        # browser contexts. A separate bounded process/context per actor keeps
        # true cookie isolation without relaxing any sandbox permission.
        instance = playwright.chromium.launch(headless=True, timeout=15000,
                                              downloads_path=str(workspace / ('.downloads-' + str(len(contexts)))),
                                              args=['--disable-background-networking', '--single-process', '--no-zygote'])
        browsers.append(instance)
        value = instance.new_context(viewport={'width': width, 'height': 960}, service_workers='block', accept_downloads=False)
        contexts.append(value)
        value.set_default_timeout(7000)
        install_context_clipboard(value, {'steps': []})

        def route(request):
            address = urlsplit(request.request.url)
            if address.scheme == 'http' and address.hostname == '127.0.0.1' and address.port == port:
                request.continue_()
            else:
                rejected.append({'scheme': address.scheme, 'host': address.hostname})
                request.abort('blockedbyclient')

        value.route('**/*', route)
        value.on('page', lambda page: page.on('pageerror', lambda error: errors.append(type(error).__name__)))
        page = value.new_page()
        page.on('dialog', lambda dialog: dialog.accept())
        return value, page

    def api(actor, route, data=None):
        # All API test URLs are fixed local routes. Browser data cannot choose
        # another endpoint, credential source or external host.
        assert route.startswith('/api/')
        request = actor.request
        if data is None:
            return request.get(origin + route, timeout=5000, max_redirects=0)
        return request.post(origin + route, data=data, timeout=5000, max_redirects=0)

    def snapshot(actor):
        reply = api(actor, '/api/participant')
        assert reply.status == 200
        return reply.json()

    def progress():
        reply = api(host_context, '/api/progress')
        assert reply.status == 200
        return reply.json()

    def screenshot(page, name):
        page.screenshot(path=str(workspace / name), full_page=True)
        screenshots.append(name)

    def counts(joined, completed):
        # The host page must update through its own scheduled poll, not reload.
        expect(host.locator('#joined')).to_have_text(str(joined), timeout=7000)
        expect(host.locator('#completed')).to_have_text(str(completed), timeout=7000)

    def replace_round():
        expect(host.locator('#replace')).to_be_visible(timeout=7000)
        before = progress()['round']
        host.locator('#replace').click()
        deadline = time.monotonic() + 7
        while time.monotonic() < deadline:
            if progress()['round'] != before:
                break
            host.wait_for_timeout(50)
        assert progress()['round'] != before
        counts(0, 0)
        return progress()['round']

    def enroll(name):
        actor, page = context()
        page.goto(origin + '/', wait_until='domcontentloaded')
        expect(page.get_by_label('Ditt namn', exact=True)).to_be_visible()
        page.get_by_label('Ditt namn', exact=True).fill(name)
        page.get_by_label('Ditt namn', exact=True).press('Enter')
        page.wait_for_function("() => !document.querySelector('#guest-name')")
        return actor, page

    def answer(page, values, *, keyboard=False):
        expect(page.locator('#questions fieldset')).to_have_count(20, timeout=7000)
        if keyboard:
            assert values == [0] * 20
            page.locator('input[name="q0"][value="0"]').focus()
            focus_observed = []
            for index in range(20):
                field = page.locator(f'input[name="q{index}"][value="0"]')
                assert field.evaluate('(e)=>e===document.activeElement')
                page.keyboard.press('Space')
                assert field.is_checked()
                metrics = field.evaluate(FOCUS)
                assert metrics['visible'] and metrics['outline'] != 'none' and metrics['width'] != '0px'
                focus_observed.append(metrics)
                page.keyboard.press('Tab')
            assert page.get_by_role('button', name='Skicka svar', exact=True).evaluate('(e)=>e===document.activeElement')
            return focus_observed
        for index, value in enumerate(values):
            page.locator(f'input[name="q{index}"][value="{value}"]').check()

    def submit(page, *, keyboard=False):
        button = page.get_by_role('button', name='Skicka svar', exact=True)
        button.press('Enter') if keyboard else button.click()
        page.wait_for_function("() => !document.querySelector('#questions')")

    def observe(key, fn):
        try:
            details = fn()
            observations.append({'id': key, 'status': 'passed', 'evidence': json.dumps(details, ensure_ascii=False)[:3900]})
            return True
        except UnsupportedCheck as error:
            observations.append({'id': key, 'status': 'blocked', 'evidence': str(error)[:2000]})
        except Exception as error:
            # Do not export Playwright cookie/header/token state or response
            # bodies from failed recovery. Summaries name only fixed tests.
            observations.append({'id': key, 'status': 'failed', 'evidence': type(error).__name__ + ': ' + str(error)[:1600]})
        return False

    playwright = None
    try:
        playwright = sync_playwright().start()
        if playwright:
            host_context, host = context(1440)
            host.goto(origin + '/host', wait_until='domcontentloaded')
            host.get_by_role('button', name='Öppna som värd', exact=True).click()
            expect(host.locator('#replace')).to_be_visible()

            def qr_case():
                expect(host.locator('#join-link')).to_have_text(JOIN_URL)
                assert host.locator('#join-link').get_attribute('href') == JOIN_URL
                image = host_context.request.get(origin + '/join-qr.png', max_redirects=0)
                assert image.status == 200
                decoded = decode_png(image.body())
                assert decoded == JOIN_URL
                (workspace / 'configured-qr-image.png').write_bytes(image.body())
                screenshots.append('configured-qr-image.png')
                guest_context, guest_page = context()
                guest_page.goto(origin + '/mingel?lang=sv&from=qr#start')
                expect(guest_page.get_by_label('Ditt namn', exact=True)).to_be_visible()
                assert guest_page.locator('html').get_attribute('lang') == 'sv'
                guest_context.close()
                qr_bounds = host.locator('#join-qr').bounding_box()
                assert qr_bounds and qr_bounds['width'] >= 200
                font_sizes = {name: host.locator('#' + name).evaluate('(e)=>getComputedStyle(e).fontSize')
                              for name in ('join-link', 'joined', 'completed')}
                screenshot(host, 'host-configured-qr.png')
                return {'configured': JOIN_URL, 'decoded': decoded, 'sameTextLink': True,
                        'swedishPathServedOverOwnedLoopback': True, 'eventPhone': 'not observed',
                        'desktopQRBounds': qr_bounds, 'desktopFontSizes': font_sizes}

            observe('configured-qr', qr_case)

            def race_case():
                race_context, race_page = context()
                try:
                    race_page.goto(origin + '/')
                    expect(race_page.get_by_label('Ditt namn', exact=True)).to_be_visible()
                    number = progress()['round']
                    codes = race_page.evaluate('''async number => { const attempt = await joinAttempt(); return Promise.all([0,1].map(() => fetch('/api/join', {
                      method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:'Samma profil',round:number,attempt})
                    }).then(response=>response.status))) }''', number)
                    assert 200 in codes and all(code in (200, 409) for code in codes), 'Overlapping joins must succeed once or reject a duplicate safely.'
                    assert progress()['joined'] == 1, 'Same profile created an orphaned roster entry.'
                    assert snapshot(race_context)['guest']['name'] == 'Samma profil'
                    return {'parallelJoinStatuses': codes, 'joined': 1, 'sameProfileIdempotent': True}
                finally:
                    race_context.close()
                    replace_round()

            observe('same-profile-join', race_case)
            actors, pages = [], []

            def independent_case():
                blank_context, blank = context()
                blank.goto(origin + '/')
                field = blank.get_by_label('Ditt namn', exact=True)
                field.fill('   ')
                blank.get_by_role('button', name='Gå med', exact=True).click()
                assert field.evaluate('(e) => !e.validity.valid && !!e.validationMessage')
                assert progress()['joined'] == 0
                blank_context.close()
                for name in ['Alex', 'Alex', 'Björn']:
                    actor, page = enroll(name)
                    actors.append(actor)
                    pages.append(page)
                    if len(actors) == 1:
                        counts(1, 0)
                        expect(host.locator('#start')).to_be_disabled()
                cookies = [[c['value'] for c in actor.cookies() if c['name'] == 'jul_guest'] for actor in actors]
                assert all(len(value) == 1 for value in cookies) and len({value[0] for value in cookies}) == 3, 'Guest sessions were not independent.'
                counts(3, 0)
                pages[0].reload()
                expect(pages[0].locator('#guest-heading')).to_contain_text('Alex')
                screenshot(pages[0], 'participant-waiting-320.png')
                return {'names': ['Alex', 'Alex', 'Björn'], 'distinctCookieCount': 3,
                        'joined': 3, 'blankRejected': True, 'reloadedIdentity': 'Alex'}

            if not observe('independent-guests', independent_case):
                raise ValueError('Independent guest setup failed; dependent observations were not run.')
            number = progress()['round']

            def questions_case():
                for action in ['start', 'replace']:
                    assert api(actors[0], '/api/host/' + action, {'round': number}).status == 403
                host.locator('#start').click()
                expect(pages[0].locator('#questions fieldset')).to_have_count(20, timeout=7000)
                lengths = pages[0].locator('#questions fieldset').evaluate_all('(es)=>es.map(e=>e.querySelectorAll("input[type=radio]").length)')
                assert 2 in lengths and any(value > 2 for value in lengths)
                layout = pages[0].evaluate(LAYOUT)
                assert layout['scroll'] <= 320
                assert all(-.5 <= c['left'] and c['right'] <= 320.5 for c in layout['controls'])
                screenshot(pages[0], 'all-questions-native-320.png')
                pages[0].get_by_role('button', name='Skicka svar', exact=True).click()
                assert pages[0].locator('#questions input:invalid').count() > 0
                assert progress()['completed'] == 0
                for invalid in [[], [99] * 20]:
                    assert api(actors[0], '/api/submit', {'round': number, 'answers': invalid}).status == 400
                    assert progress()['completed'] == 0
                late, late_page = context()
                try:
                    assert api(late, '/api/join', {'round': number, 'name': 'Sent namn', 'attempt': 'd' * 64}).status == 409
                finally:
                    late.close()
                return {'questionCount': 20, 'optionCounts': lengths, 'invalidAnswersRejected': True,
                        'guestHostActions': 403, 'lateJoin': 409, 'rosterFrozen': True,
                        'allQuestionsLayout': {'width': layout['width'], 'scroll': layout['scroll'],
                                               'nativeControlCount': len(layout['controls']),
                                               'allControlsInsideViewport': True}}

            if not observe('questions-authorization', questions_case):
                raise ValueError('Question setup failed; dependent observations were not run.')

            def submitted_case():
                focus_observed = answer(pages[0], [0] * 20, keyboard=True)
                submit(pages[0], keyboard=True)
                answer(pages[1], [0] * 20)
                submit(pages[1])
                counts(3, 2)
                first = snapshot(actors[0])
                assert first['guest']['submitted'] and not first.get('matches')
                pages[0].reload()
                expect(pages[0].locator('#guest-heading')).to_have_text('Dina svar är inskickade')
                assert snapshot(actors[0])['guest'] == first['guest']
                operation('restart')
                host.goto(origin + '/host')
                for page in pages:
                    page.goto(origin + '/')
                counts(3, 2)
                assert snapshot(actors[0])['guest'] == first['guest']
                assert progress()['phase'] == 'started'
                screenshot(pages[0], 'submitted-after-process-restart.png')
                return {'realProcessRestart': True, 'sameDatabaseAndPort': True, 'joined': 3,
                        'completed': 2, 'submittedIdentityRetained': True, 'matchesAbsent': True,
                        'allTwentyAnswersKeyboardActivated': len(focus_observed) == 20,
                        'allTwentyAnswersVisibleFocus': all(x['visible'] for x in focus_observed)}

            if not observe('submitted-restart', submitted_case):
                raise ValueError('Populated restart failed; dependent observations were not run.')

            def reveal_case():
                answer(pages[2], [0] * 20)
                codes = pages[2].evaluate('''async number => Promise.all([0,1].map(() => fetch('/api/submit', {
                  method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({round:number,answers:Array(20).fill(0)})
                }).then(response=>response.status)))''', number)
                assert codes == [200, 200]
                counts(3, 3)
                for page in pages:
                    expect(page.locator('.matches li')).to_have_count(2, timeout=7000)
                before = [snapshot(actor) for actor in actors]
                assert before[0]['matches'] == ['Alex', 'Björn'] and before[2]['matches'] == ['Alex', 'Alex']
                operation('restart')
                host.goto(origin + '/host')
                for page in pages:
                    page.goto(origin + '/')
                counts(3, 3)
                assert [snapshot(actor) for actor in actors] == before
                assert progress()['phase'] == 'revealed'
                screenshot(host, 'host-revealed-after-process-restart.png')
                screenshot(pages[0], 'participant-matches-320.png')
                return {'finalConcurrentStatuses': codes, 'completedOnce': 3, 'singleTrio': True,
                        'realRevealedProcessRestart': True, 'allParticipantSnapshotsUnchanged': True}

            if not observe('reveal-restart', reveal_case):
                raise ValueError('Revealed restart failed; dependent observations were not run.')

            def replacement_case():
                new_round = replace_round()
                assert new_round != number
                for submitted_round in (number, new_round):
                    assert api(actors[0], '/api/submit', {'round': submitted_round, 'answers': [0] * 20}).status in (403, 409)
                assert snapshot(actors[0])['guest'] is None
                assert progress()['phase'] == 'open'
                return {'nativeHostConfirmationAccepted': True, 'newRound': new_round,
                        'cleanRoster': True, 'oldRoundAndOldSessionRejected': True}

            observe('round-replacement', replacement_case)

            def layout_case():
                values = []
                for page in [host, *pages]:
                    metrics = page.evaluate(LAYOUT)
                    assert metrics['scroll'] <= metrics['width']
                    assert all(-.5 <= c['left'] and c['right'] <= metrics['width'] + .5 for c in metrics['controls'])
                    values.append(metrics)
                # Use a real native keyboard join on a fresh round after the
                # complete 320px question/submission/match journey above.
                page = pages[0]
                page.goto(origin + '/')
                field = page.get_by_label('Ditt namn', exact=True)
                expect(field).to_be_visible()
                page.keyboard.press('Tab')
                assert field.evaluate('(e)=>e===document.activeElement')
                focus = field.evaluate(FOCUS)
                assert focus['visible'] and focus['outline'] != 'none' and focus['width'] != '0px'
                page.keyboard.type('Tangentbord')
                page.keyboard.press('Enter')
                page.wait_for_function("() => !document.querySelector('#guest-name')")
                screenshot(page, 'keyboard-focus-320.png')
                replace_round()
                return {'measuredViewports': values, 'keyboardFocus': focus,
                        'full320ParticipantFlowObserved': True, 'projectorViewingDistance': 'not observed',
                        'paletteApproval': 'not observed'}

            observe('keyboard-layout', layout_case)
            for actor in actors:
                actor.close()
            actors.clear()

            def matching_case():
                scenarios = [
                    [[0] * 20, [0] * 19 + [1], [1] * 20, [1] * 18 + [0, 0], [0] * 10 + [1] * 10],
                    [[0] * 20 for _ in range(4)],
                ]
                evidence = []
                for scenario_index, responses in enumerate(scenarios):
                    if scenario_index:
                        replace_round()
                    participants = [enroll(f'Gäst {i + 1}') for i in range(len(responses))]
                    try:
                        counts(len(participants), 0)
                        host.locator('#start').click()
                        for (_, page), answers in zip(participants, responses):
                            answer(page, answers)
                            submit(page)
                        counts(len(participants), len(participants))
                        groups = independently_match(responses)
                        for index, (actor, page) in enumerate(participants):
                            expected = [f'Gäst {i + 1}' for group in groups if index in group for i in sorted(group) if i != index]
                            expect(page.locator('.matches li')).to_have_text(expected, timeout=7000)
                            assert snapshot(actor)['matches'] == expected
                        evidence.append({'fixture': 'highest-first-and-odd-trio' if scenario_index == 0 else 'join-order-ties',
                                         'independentlyScoredGroups': groups, 'eachGuestExactlyOnce': True})
                        if scenario_index == 1:
                            # Retain exactly one guest for the later owner test.
                            actors.append(participants[0][0])
                    finally:
                        for index, (actor, _) in enumerate(participants):
                            if scenario_index != 1 or index != 0:
                                actor.close()
                return evidence

            observe('matching-fixtures', matching_case)

            def recovery_case():
                nonlocal host_context, host
                before = {k: progress()[k] for k in ('round', 'phase', 'joined', 'completed')}
                guest_before = snapshot(actors[0]) if actors else None
                old_context = host_context
                reply = operation('recover-host')
                token = reply['recovery_token']  # Private temporary control file; never evidence.
                assert isinstance(token, str) and len(token) >= 24
                fresh_context, fresh_host = context(1440)
                assert api(fresh_context, '/api/host/claim', {}).status in (403, 409), 'Recovery reopened unauthenticated host claim.'
                if actors:
                    assert api(actors[0], '/api/host/recover', {'token': 'wrong-owned-fixture-token'}).status in (400, 403, 409)
                assert api(old_context, '/api/host/replace', {'round': before['round']}).status == 403
                redeemed = api(fresh_context, '/api/host/recover', {'token': token})
                assert redeemed.status == 200
                assert api(fresh_context, '/api/host/recover', {'token': token}).status in (400, 403, 409)
                host_context, host = fresh_context, fresh_host
                host.goto(origin + '/host')
                assert progress()['host'] is True
                assert {k: progress()[k] for k in before} == before
                if actors:
                    assert snapshot(actors[0]) == guest_before
                old_context.close()
                return {'localOwnerCLI': True, 'oneTimeRedemption': True, 'plainClaimLocked': True,
                        'oldHostAndWrongGuestTokenRejected': True, 'roundCountsAndResultsUnchanged': True,
                        'secrets': 'not exported'}

            observe('host-recovery', recovery_case)

            def unicode_case():
                replace_round()
                actor, _ = context()
                try:
                    response = actor.request.post(origin + '/api/join', headers={'Content-Type': 'application/json'},
                                                  data=json.dumps({'round': progress()['round'], 'name': '\ud800', 'attempt': 'e' * 64}),
                                                  timeout=5000, max_redirects=0)
                    assert response.status == 400
                    body = response.json()
                    assert isinstance(body.get('error'), str) and 'namn' in body['error'].lower()
                    assert progress()['joined'] == 0
                    return {'status': 400, 'swedishValidationResponsePresent': True, 'noRosterMutation': True}
                finally:
                    actor.close()

            observe('unicode-validation', unicode_case)
            observe('browser-integrity', lambda: {'uncaughtErrors': len(errors), 'externalRequests': len(rejected)}
                    if not errors and not rejected else (_ for _ in ()).throw(ValueError('Browser errors or non-loopback requests observed.')))
    except Exception as error:
        fatal = type(error).__name__ + ': ' + str(error)[:1200]
        for key in CHECK_IDS:
            if not any(item['id'] == key for item in observations):
                observations.append({'id': key, 'status': 'blocked', 'evidence': 'Not run after prerequisite failure: ' + fatal})
    finally:
        close_errors = []
        for actor in contexts:
            try:
                actor.close()
            except Exception:
                pass
        for instance in browsers:
            try:
                instance.close()
            except Exception as error:
                close_errors.append(type(error).__name__)
        if playwright is not None:
            try:
                playwright.stop()
            except Exception as error:
                close_errors.append(type(error).__name__)
        observations = [x for x in observations if x['id'] != 'browser-integrity']
        integrity = 'passed' if browsers and not errors and not rejected and not close_errors else 'failed' if errors or rejected or close_errors else 'blocked'
        observations.append({'id': 'browser-integrity', 'status': integrity,
                             'evidence': json.dumps({'uncaught_error_count': len(errors),
                                                     'external_request_count': len(rejected),
                                                     'browser_close_errors': close_errors})})
        write(workspace / 'observations.json', {'observations': observations, 'screenshots': screenshots,
                                               'uncaught_error_count': len(errors), 'external_requests_blocked': rejected})


def interpreter_runtime_root(python, environment):
    """Use the frozen child interpreter's prefix, never the outer launcher's."""
    return Path(subprocess.check_output(
        [python, '-I', '-c', 'import sys; print(sys.prefix)'],
        env=environment, text=True, timeout=5).strip()).resolve()


def run(args):
    sys.path.insert(0, args.core)
    from delivery.work import source_fingerprint
    from runner import environment, init_workspace, sandbox, source_bytes, stop

    target, output = Path(args.target).resolve(), Path(args.output).resolve()
    spec = read(Path(args.spec))
    if (spec.get('schema_version') != 1 or spec.get('target') != str(target)
            or spec.get('candidate') != source_fingerprint(target) or spec.get('join_url') != JOIN_URL):
        raise ValueError('Quiz specification or candidate identity changed.')
    output.mkdir(exist_ok=True, mode=0o700)
    observations, artifacts, children, lifecycle = [], [], [], []
    app_process, app_port = None, None
    deadline = time.monotonic() + 420
    core = Path(args.core).resolve()
    bundle = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix='delivery-quiz-') as name:
        base = Path(name).resolve()
        app, browser = base / 'owned-app', base / 'owned-browser'
        init_workspace(app)
        init_workspace(browser)
        for entry in spec['manifest']:
            relative = Path(entry['path'])
            if relative.is_absolute() or any(p in {'.git', '..', '.local'} for p in relative.parts):
                raise ValueError('Unsafe quiz source manifest path.')
            data = source_bytes(target, relative)
            if len(data) != entry['bytes'] or hashlib.sha256(data).hexdigest() != entry['sha256']:
                raise ValueError('Candidate source changed while copying.')
            destination = app / relative
            destination.parent.mkdir(exist_ok=True, parents=True)
            destination.write_bytes(data)
        launcher = app / '.git' / 'quiz-serve.py'
        launcher.write_text(LAUNCHER)
        for filename in ('jul_quiz_runner.py', 'jul_quiz_qr.py', 'runner.py'):
            shutil.copyfile(bundle / filename, browser / '.git' / filename)
        # macOS deny rules take precedence over child allows. Deny controller
        # children individually so the bundled Python environment can still
        # traverse its parent; never deny a child's own writable workspace.
        # HostVerification may resolve the outer executable to system Python,
        # while --python intentionally names the managed virtual environment.
        # Ask that frozen interpreter for its actual runtime prefix; using the
        # outer sys.prefix would deny its .venv under macOS deny precedence.
        runtime_root = interpreter_runtime_root(args.python, environment(app))
        controller_children = [path.resolve() for path in core.iterdir() if path.resolve() != runtime_root]
        protected = [target, output, *controller_children]
        for folder in (target, core):
            for command in (('rev-parse', '--path-format=absolute', '--git-dir'),
                            ('rev-parse', '--path-format=absolute', '--git-common-dir')):
                protected.append(Path(subprocess.check_output(['git', '-C', str(folder), *command], text=True).strip()))

        def start(port):
            nonce = uuid.uuid4().hex
            marker = app / ('.app-started-' + uuid.uuid4().hex)
            command = sandbox([args.python, str(launcher), nonce, str(port), JOIN_URL], app, marker, [*protected, browser])
            process = subprocess.Popen(command, cwd=app, env=environment(app), stdin=subprocess.DEVNULL,
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
            children.append((process, None))
            # Read only one bounded JSON startup line using an owned file
            # descriptor. Candidate stdout is not published as evidence.
            import selectors
            selector = selectors.DefaultSelector()
            selector.register(process.stdout, selectors.EVENT_READ)
            os.set_blocking(process.stdout.fileno(), False)
            buffer, actual_port = b'', None
            startup_deadline = min(deadline, time.monotonic() + 25)
            try:
                while time.monotonic() < startup_deadline and actual_port is None:
                    if not selector.select(.1):
                        if process.poll() is not None:
                            raise ValueError('Owned quiz sandbox stopped before startup; exit=' + str(process.returncode))
                        continue
                    chunk = os.read(process.stdout.fileno(), 4096)
                    if not chunk:
                        if process.poll() is not None:
                            # The diagnostic contains no source stdout, session
                            # values or recovered tokens.
                            raise ValueError('Owned quiz sandbox stopped before startup; exit=' + str(process.returncode))
                        continue
                    buffer += chunk
                    if len(buffer) > 65536:
                        raise ValueError('Oversized quiz startup response.')
                    for line in buffer.splitlines():
                        try:
                            value = json.loads(line)
                        except (ValueError, UnicodeError):
                            continue
                        if isinstance(value, dict) and type(value.get('port')) is int:
                            actual_port = value['port']
                            break
                if actual_port is None:
                    raise ValueError('Owned quiz startup timed out.')
            finally:
                selector.close()
            if type(actual_port) is not int or not 1 <= actual_port <= 65535:
                raise ValueError('Owned quiz did not report its port.')
            with urllib.request.urlopen(f'http://127.0.0.1:{actual_port}/health', timeout=3) as response:
                health = json.load(response)
            if health.get('smoke_token') != nonce or not marker.is_file():
                raise ValueError('Owned quiz listener/nonce/sandbox proof did not match.')
            children[-1] = (process, actual_port)
            lifecycle.append({'operation': 'start', 'pid': process.pid, 'port': actual_port,
                              'sandbox_started': True, 'nonce_matched': True})
            return process, actual_port

        def shutdown():
            nonlocal app_process
            if app_process is not None:
                stop(app_process, app_port)
                lifecycle.append({'operation': 'stop', 'port': app_port, 'owned_cleanup_verified': True})
                app_process = None

        try:
            app_process, app_port = start(0)
            config = {'origin': f'http://127.0.0.1:{app_port}', 'deadline': deadline}
            config_path = browser / 'config.json'
            write(config_path, config)
            worker_path = browser / '.git' / 'jul_quiz_runner.py'
            browser_marker = browser / '.worker-started'
            worker = subprocess.Popen(sandbox([args.python, str(worker_path), '--worker', str(config_path)],
                                              browser, browser_marker, [*protected, app]), cwd=browser, env=environment(browser),
                                      stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL, start_new_session=True)
            children.append((worker, None))
            last_sequence = 0
            while worker.poll() is None and time.monotonic() < deadline:
                request_path = browser / 'operation.json'
                if request_path.exists():
                    request = read(request_path, 2000)
                    if request.get('sequence') == last_sequence + 1:
                        last_sequence += 1
                        action = request.get('operation')
                        if action not in {'restart', 'recover-host'} or last_sequence > 5:
                            raise ValueError('Unreviewed or excessive quiz lifecycle operation.')
                        shutdown()
                        reply = {'sequence': last_sequence, 'status': 'passed'}
                        if action == 'recover-host':
                            marker = app / '.recovery-started'
                            command = sandbox([args.python, 'app.py', '--recover-host', '--data-path', str(app / '.local/quiz.sqlite3')],
                                              app, marker, [*protected, browser])
                            recovery = subprocess.Popen(command, cwd=app, env=environment(app), stdin=subprocess.DEVNULL,
                                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
                            children.append((recovery, None))
                            try:
                                stdout, _ = recovery.communicate(timeout=20)
                                token = json.loads(stdout).get('recovery_token') if recovery.returncode == 0 and len(stdout) < 8192 else None
                            except (ValueError, subprocess.TimeoutExpired):
                                token = None
                            finally:
                                stop(recovery)
                            if not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9_-]{24,256}', token):
                                reply = {'sequence': last_sequence, 'status': 'unsupported',
                                         'message': 'The candidate lacks the reviewed local-owner --recover-host --data-path JSON one-time-token interface. No unprotected host reset was attempted.'}
                            else:
                                reply['recovery_token'] = token
                        app_process, app_port = start(app_port)
                        # Secret-bearing operation replies stay private in the
                        # disposable browser workspace and are never artifacts.
                        write(browser / 'operation-result.json', reply)
                time.sleep(.025)
            if worker.poll() is None:
                raise ValueError('Quiz browser verification exceeded its deadline.')
            stop(worker)
            result = read(browser / 'observations.json')
            if worker.returncode != 0 or not browser_marker.is_file():
                raise ValueError('Browser worker did not complete inside its sandbox.')
            observations = result['observations']
            for filename in result['screenshots']:
                if not re.fullmatch(r'[a-z0-9-]+\.png', filename):
                    raise ValueError('Unsafe browser screenshot name.')
                data = source_bytes(browser, Path(filename))
                if len(data) > 5 * 1024 * 1024:
                    raise ValueError('Quiz screenshot exceeds evidence limit.')
                (output / filename).write_bytes(data)
                artifacts.append({'path': filename, 'description': 'Actual local Chromium quiz observation; no physical-device claim.'})
        except Exception as error:
            for key in CHECK_IDS:
                if not any(item['id'] == key for item in observations):
                    observations.append({'id': key, 'status': 'blocked', 'evidence': type(error).__name__ + ': ' + str(error)[:1200]})
        finally:
            cleanup_errors = []
            for process, port in reversed(children):
                try:
                    stop(process, port)
                    lifecycle.append({'operation': 'stop', 'pid': process.pid, 'port': port,
                                      'owned_cleanup_verified': True})
                except Exception as error:
                    cleanup_errors.append(type(error).__name__)
            if cleanup_errors:
                observations = [x for x in observations if x['id'] != 'browser-integrity']
                observations.append({'id': 'browser-integrity', 'status': 'failed', 'evidence': 'Owned process cleanup could not be established.'})
            unchanged = source_fingerprint(target) == spec['candidate']
            if not unchanged:
                observations = [x for x in observations if x['id'] != 'browser-integrity']
                observations.append({'id': 'browser-integrity', 'status': 'failed', 'evidence': 'Original candidate source changed during verification.'})
            write(output / 'quiz-observations.json', {'observations': observations, 'lifecycle': lifecycle,
                  'manual_checks': {'event-phone': 'not observed', 'projector-brand': 'not observed'},
                  'source_candidate': spec['candidate'], 'cleanup_errors': cleanup_errors,
                  'cleanup_verified': not cleanup_errors,
                  'owned_children_stopped': len(children) if not cleanup_errors else 0,
                  'source_unchanged': unchanged,
                  'failure_kind': None if len(observations) == len(CHECK_IDS) and all(x['status'] == 'passed' for x in observations) else 'observed_assertions' if any(x['status'] == 'failed' for x in observations)
                                  and any(x['id'] == 'browser-integrity' and x['status'] == 'passed' for x in observations)
                                  and not cleanup_errors else 'setup_or_incomplete'})
            artifacts.append({'path': 'quiz-observations.json', 'description': 'Actual technical observations and owned lifecycle; physical checks remain unobserved.'})
            statuses = [item['status'] for item in observations]
            status = 'passed' if len(observations) == len(CHECK_IDS) and all(x == 'passed' for x in statuses) else 'failed' if 'failed' in statuses else 'blocked'
            write(output / 'report.json', {'status': status,
                  'summary': 'Local-only multi-participant quiz verification. Phone reachability, projector distance, palette approval and attendance capacity are not established by this report.',
                  'observations': observations, 'artifacts': artifacts})


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--worker', type=Path)
    parser.add_argument('--target')
    parser.add_argument('--output')
    parser.add_argument('--spec')
    parser.add_argument('--core')
    parser.add_argument('--python', default=sys.executable)
    arguments = parser.parse_args()
    if arguments.worker:
        browser_worker(arguments.worker)
    else:
        if not all((arguments.target, arguments.output, arguments.spec, arguments.core)):
            parser.error('Supply the fixed verification runtime arguments.')
        run(arguments)
