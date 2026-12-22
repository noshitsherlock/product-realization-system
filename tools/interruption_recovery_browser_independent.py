#!/usr/bin/env python3
"""Independent narrow interrupted-attempt checks. All roles synthetic; no provider.

Temporary Git projects, real stopped/live child records, actual dashboard HTTP
and actual rendered controls. No live pilot or product mutation.
"""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from playwright.sync_api import sync_playwright, expect
from delivery.browser_toolkit import browser_root
from delivery.work import WorkError
from test_interruption_recovery import InterruptionRecoveryTests
from test_blocked_run_recovery_independent import RecoveryIndependent

OUT = ROOT / '.git/operator-preflight/interruption-recovery-001/qa'
OUT.mkdir(parents=True, exist_ok=True)
checks = []
errors = []


def check(condition, label):
    checks.append({'passed': bool(condition), 'check': label})
    print(json.dumps(checks[-1]), flush=True)
    assert condition, label


def safety():
    for variant in ('missing', 'unsafe', 'source', 'state', 'alive', 'forged-group', 'oversized'):
        fixture = InterruptionRecoveryTests()
        try:
            case = fixture.build(live=variant == 'alive')
            review = case.recovery.view()
            before_calls = copy.deepcopy(case.executor.calls)
            if variant == 'missing':
                case.process_path.unlink()
            elif variant == 'unsafe':
                original = case.process_path.with_suffix('.saved')
                case.process_path.rename(original)
                case.process_path.symlink_to(original)
            elif variant == 'source':
                (case.target / 'README.md').write_text('Unreviewed edited bytes\n')
            elif variant == 'state':
                state = case.work.load()
                state['reason'] = 'State changed after review'
                case.work.state_path.write_text(json.dumps(state))
            elif variant == 'forged-group':
                case.process_path.write_text(json.dumps({'pid': case.child.pid, 'process_group': 1, 'completed': True}))
            elif variant == 'oversized':
                case.process_path.write_text(' ' * 17000)
            before = case.work.state_path.read_bytes()
            try:
                case.recovery.recover(review.get('review_hash') or '0' * 64, 'Independent QA', '', True)
            except WorkError:
                pass
            else:
                raise AssertionError('Unsafe recovery accepted: ' + variant)
            check(before == case.work.state_path.read_bytes() and before_calls == case.executor.calls,
                  variant + ': refused without state mutation, refund or model dispatch')
        finally:
            fixture.doCleanups()


def browser_case(browser, width):
    fixture = InterruptionRecoveryTests()
    http = RecoveryIndependent()
    context = None
    try:
        case = fixture.build()
        http.attach(case)
        before = copy.deepcopy(case.work.load())
        calls = copy.deepcopy(case.executor.calls)
        context = browser.new_context(viewport={'width': width, 'height': 1000},
                                      reduced_motion='reduce' if width == 320 else 'no-preference')
        page = context.new_page()
        page.on('pageerror', lambda error: errors.append(str(error)))
        posts = []
        page.on('request', lambda request: posts.append(request.post_data_json) if request.method == 'POST' else None)
        page.goto(case.server.launch_url)
        if width == 320:
            page.get_by_label('Choose project', exact=True).select_option('project-1')
        else:
            page.locator('#projects button').first.click()
        expect(page.locator('.board-task-open').first).to_be_visible(timeout=20000)
        page.locator('.board-task-open').first.click()
        panel = page.locator('.interruption-recovery')
        button = panel.get_by_role('button', name='Recover saved state · no AI work', exact=True)
        expect(button).to_be_visible(timeout=20000)
        expect(page.locator('.next-step-desk')).to_be_visible()
        check(not panel.get_by_role('checkbox').is_checked(), f'{width}: recovery consent initially unchecked')
        check(panel.get_by_label('Recovery note (optional)', exact=True).get_attribute('required') is None,
              f'{width}: operator need not invent prerequisite or recovery note')
        check('stays charged' in panel.inner_text() and 'no AI work' in button.inner_text(),
              f'{width}: reviewed effect explains preserved allowance and no execution')
        page.reload()
        expect(page.locator('.board-task-open').first).to_be_visible(timeout=20000)
        page.locator('.board-task-open').first.click()
        expect(button).to_be_visible(timeout=20000)
        check(case.work.load() == before and case.executor.calls == calls and not posts,
              f'{width}: page reload preserves exact saved state and dispatches no POST/model work')
        actor = panel.get_by_label('Your name', exact=True)
        actor.fill('Independent recovery QA')
        note = panel.get_by_label('Recovery note (optional)', exact=True)
        expect(note).to_have_value('')
        consent = panel.get_by_role('checkbox')
        consent.check()
        page.screenshot(path=str(OUT / f'interruption-review-{width}.png'), full_page=True)
        button.click()
        next_button = page.get_by_role('button', name='Continue planning · 1 AI step', exact=True)
        expect(next_button).to_be_visible(timeout=20000)
        current = case.work.load()
        check(current['status'] == 'ready' and current['phase'] == 'lead' and current['inflight'] is None,
              f'{width}: recovery ends at ready planning checkpoint')
        check(current['attempts'] == before['attempts'] and current['definition'] == before['definition']
              and current['fix_rounds'] == before['fix_rounds'] and current['approval'] is None,
              f'{width}: attempt charge, exact scope/limits and repair counts retained; old approval absent')
        check(case.executor.calls == calls and len(posts) == 1 and posts[0]['action'] == 'recover-interrupted',
              f'{width}: only explicit recovery POST occurred; planning remains separate and unstarted')
        check(page.locator('input[name=unblock_reason]:visible,textarea[name=unblock_reason]:visible').count() == 0,
              f'{width}: next planning action requires no fake prerequisite explanation')
        check(page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'),
              f'{width}: focused recovery and follow-up fit screen width')
        page.screenshot(path=str(OUT / f'interruption-recovered-{width}.png'), full_page=True)
    finally:
        if context:
            context.close()
        http.doCleanups()
        fixture.doCleanups()


def main():
    safety()
    with sync_playwright() as runtime:
        executable = json.loads((browser_root() / 'installation.json').read_text())['executable']
        browser = runtime.chromium.launch(executable_path=executable, headless=True)
        try:
            for width in (1440, 320):
                browser_case(browser, width)
        finally:
            browser.close()
    check(not errors, 'No dashboard JavaScript errors')
    result = {'checks': checks, 'page_errors': errors,
              'boundary': 'Independent synthetic-role fixtures only; real subprocess records, HTTP and browser controls; actual provider pilot audited separately.'}
    (OUT / 'interruption-independent-results.json').write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
