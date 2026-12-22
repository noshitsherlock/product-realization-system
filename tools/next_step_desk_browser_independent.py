#!/usr/bin/env python3
"""Independent actual-dashboard journeys for the focused next action.

All writes target temporary repositories. Role replies are explicitly synthetic;
HTTP, protected metadata, frozen checks, helper execution and browser input are real.
No live project, provider, desktop or publication operation is used.
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tools')]
from playwright.sync_api import sync_playwright, expect
from delivery.browser_toolkit import browser_root
from delivery.project_tasks import TaskStore
from delivery.work import Coordinator
from test_dashboard import DashboardTests
from test_gui_filter_verification_independent import GuiFilterVerificationIndependent
from test_blocked_run_recovery_independent import RecoveryIndependent
from test_automatic_continuation_independent import AutomaticIndependent, HELPER as AUTOMATIC_HELPER
from test_host_verification import HostVerificationTests

OUT = ROOT/'.git/operator-preflight/next-step-desk-001/qa'
OUT.mkdir(parents=True, exist_ok=True)
checks, errors, posts = [], [], []


def check(condition, label):
    checks.append({'passed': bool(condition), 'check': label})
    print(json.dumps({'passed':bool(condition),'check':label}),flush=True)
    assert condition, label


def open_project(page, url, width):
    page.goto(url)
    if width == 320:
        page.get_by_label('Choose project', exact=True).select_option('project-1')
    else:
        page.locator('#projects button').first.click()
    expect(page.locator('.project-board')).to_be_visible(timeout=20000)


def observe(context, allowed):
    def intercept(route):
        request = route.request
        if request.method == 'POST':
            body = request.post_data_json
            posts.append({'action': body.get('action'), 'path': request.url.split('?')[0]})
            if body.get('action') not in allowed:
                route.abort()
                raise AssertionError('Unexpected fixture mutation: ' + str(body.get('action')))
        route.continue_()
    context.route('**/api/**', intercept)


def desk(page, width, label):
    panel = page.locator('.next-step-desk')
    expect(panel).to_be_visible(timeout=20000)
    expect(panel.get_by_role('heading', name='Do this next', exact=True)).to_be_visible()
    expect(page.get_by_role('tab', name='Next step', exact=True)).to_be_visible()
    check(page.locator('.overview-panel.next-step-focused').count() == 1,
          f'{width}: {label}: one current action view')
    check(not page.locator('.task-guidance .guidance-action').is_visible(),
          f'{width}: {label}: no navigation-only approval button competes')
    return panel


def current_button(page, name):
    return page.locator('.next-step-primary').get_by_role('button', name=name, exact=True)


def native_journey(browser, width):
    owner = GuiFilterVerificationIndependent(); http = RecoveryIndependent()
    case = owner.build(executable_fixture=True)
    owner.contract(case)  # Protected preparation only; zero additional role calls.
    http.attach(case)
    original_criteria = copy.deepcopy(case.work.load()['proposal']['acceptance_criteria'])
    original_qa = (case.work.directory/'reports/04-qa.json').read_bytes()
    calls = list(case.executor.calls)
    context = browser.new_context(viewport={'width': width, 'height': 1100},
                                  reduced_motion='reduce' if width == 320 else 'no-preference')
    context.on('page', lambda page: page.on('pageerror', lambda error: errors.append(str(error))))
    observe(context, {'prepare-gui-filter-capacity', 'approve-extension', 'request-gui-filter-repair',
                      'prepare-gui-filter-verification', 'register-gui-filter-verification',
                      'verify', 'continue-verified', 'accept'})
    page = context.new_page()
    try:
        open_project(page, case.server.launch_url, width)
        page.locator('.board-task-open').first.click()
        desk(page, width, 'capacity')
        prepare = current_button(page, 'Review one repair and final QA')
        # The fixture already prepared the exact extension; approval should be
        # the direct current action, with actor and consent next to it.
        if prepare.count() and prepare.is_visible():
            prepare.click()
        approve = current_button(page, 'Approve exact repair allowance')
        expect(approve).to_be_visible()
        panel = approve.locator('xpath=ancestor::section[1]')
        actor = panel.get_by_label('Your name for this decision', exact=True)
        consent = panel.get_by_role('checkbox')
        actor.fill('Independent next-step reviewer'); expect(approve).to_be_disabled()
        consent.check(); expect(approve).to_be_enabled()
        actor.focus(); page.evaluate('poll()'); expect(actor).to_be_focused()
        expect(actor).to_have_value('Independent next-step reviewer')
        check(case.executor.calls == calls, f'{width}: capacity fields/poll spend no role')
        page.evaluate('window.__nextDeskIdentity={host:state.refs.hostCheck.panel,hostParent:state.refs.hostCheck.panel.parentElement,form:state.refs.form,formParent:state.refs.form.parentElement}')
        page.get_by_role('button', name='Full details', exact=True).click()
        expect(page.get_by_role('button', name='Back to next step', exact=True)).to_be_visible()
        check(page.evaluate('window.__nextDeskIdentity.host===state.refs.hostCheck.panel && window.__nextDeskIdentity.hostParent===state.refs.hostCheck.panel.parentElement && window.__nextDeskIdentity.form===state.refs.form && window.__nextDeskIdentity.formParent===state.refs.form.parentElement'),
              f'{width}: Full details preserves existing form and host parent identity')
        page.get_by_role('button', name='Back to next step', exact=True).click()
        expect(actor).to_have_value('Independent next-step reviewer'); expect(consent).to_be_checked()
        approve.click()
        repair = current_button(page, 'Request reviewed source repair'); expect(repair).to_be_visible(timeout=15000)
        check(case.executor.calls == calls, f'{width}: allowance approval starts no repair or QA')
        consent = page.locator('.next-step-primary').get_by_role('checkbox')
        expect(consent).not_to_be_checked(); consent.check()
        page.locator('.next-step-primary').get_by_label('Your name for this decision', exact=True).fill('Independent next-step reviewer')
        repair.click()
        prepare_verification = current_button(page, 'Prepare automatic verification review')
        expect(prepare_verification).to_be_visible(timeout=20000)
        check(case.executor.calls == calls + ['engineer'], f'{width}: explicit repair spends exactly engineer five')
        prepare_verification.click()
        register = current_button(page, 'Register reviewed verification'); expect(register).to_be_visible(timeout=15000)
        primary = page.locator('.next-step-primary')
        registration_actor = primary.get_by_label('Your name for this decision', exact=True)
        expect(registration_actor).to_have_value('Independent next-step reviewer')
        expect(primary.get_by_role('checkbox')).not_to_be_checked()
        registration_actor.fill('')
        page.evaluate('poll()')
        expect(registration_actor).to_have_value('')
        check(not primary.get_by_role('checkbox').is_checked(), f'{width}: remembered actor grants no registration consent and a cleared name survives polling')
        registration_actor.fill('Independent next-step reviewer')
        primary.get_by_role('checkbox').check(); register.click()
        run = current_button(page, 'Run verification'); expect(run).to_be_visible(timeout=15000)
        check(not (case.work.directory/'verification/journal.json').exists(), f'{width}: registration starts no helper')
        primary = page.locator('.next-step-primary')
        actor = primary.get_by_label('Your name for this verification record', exact=True)
        actor.fill('Independent next-step reviewer'); actor.focus(); page.evaluate('poll()'); expect(actor).to_be_focused()
        run.click()
        qa = current_button(page, 'Continue to QA'); expect(qa).to_be_visible(timeout=20000)
        check(case.executor.calls == calls + ['engineer'], f'{width}: actual owned helper spends no QA role')
        check(page.locator('[name=unblock_reason]:visible').count() == 0, f'{width}: passing receipt needs no generic prerequisite text')
        check('passed' in page.locator('.next-step-instruction').inner_text().lower() and qa.is_visible(), f'{width}: passing result is announced beside actual QA action')
        action_box=qa.bounding_box();instruction_box=page.locator('.next-step-instruction').bounding_box()
        check(action_box['y']-(instruction_box['y']+instruction_box['height']) < (500 if width==320 else 350),
              f'{width}: actual QA action follows the instruction without a long checklist barrier')
        page.screenshot(path=str(OUT/f'next-native-ready-qa-{width}.png'), full_page=True)
        report = copy.deepcopy(case.executor.overrides['qa']); report.update(verdict='accept', findings=[], blockers=[])
        for item in report['acceptance']:
            item.update(verdict='pass', evidence='Synthetic independent QA fixture accepted its actual owned proof; not product GUI evidence.')
        case.executor.overrides['qa'] = report
        qa.click()
        accept = current_button(page, 'Accept'); expect(accept).to_be_visible(timeout=20000)
        check(case.executor.calls == calls + ['engineer', 'qa'], f'{width}: separate QA uses exactly reserved final step')
        check(case.work.load().get('acceptance') is None, f'{width}: no automatic candidate acceptance')
        check(case.work.load()['proposal']['acceptance_criteria'] == original_criteria and
              (case.work.directory/'reports/04-qa.json').read_bytes() == original_qa,
              f'{width}: original criteria and historical QA remain unchanged')
        check(not page.evaluate('document.documentElement.scrollWidth > innerWidth+1'), f'{width}: current-action view has no horizontal page overflow')
        page.screenshot(path=str(OUT/f'next-native-acceptance-{width}.png'), full_page=True)
        page.locator('.next-step-primary').get_by_role('textbox', name='Your name', exact=True).fill('Independent explicit acceptance reviewer')
        accept.click()
        expect(page.locator('.next-step-desk')).to_contain_text('Accepted locally', timeout=15000)
        check(case.work.load()['status']=='accepted' and case.executor.calls==calls+['engineer','qa'],
              f'{width}: explicit local acceptance completes without another role')
        check(not page.locator('.accepted-handoff').is_visible(),f'{width}: completed focus has no competing commit or testing request')
        page.screenshot(path=str(OUT/f'next-native-completed-{width}.png'),full_page=True)

    except Exception:
        page.screenshot(path=str(OUT/f'next-native-failure-{width}.png'), full_page=True)
        raise
    finally:
        context.close(); http.doCleanups(); owner.doCleanups()


def qa_criteria_journey(browser, width):
    """The real recorded QA list remains readable before/after explicit acceptance."""
    case = DashboardTests(); case.setUp(); initial = case.start()
    ready = case.work.approve(case.work.scope_digest(initial), 'Synthetic criteria scope reviewer')
    expected = copy.deepcopy(ready['reports']['qa']['acceptance'])
    calls = list(case.executor.calls)
    context = browser.new_context(viewport={'width': width, 'height': 1100},
                                  reduced_motion='reduce' if width == 320 else 'no-preference')
    page = context.new_page(); page.on('pageerror', lambda error: errors.append(str(error)))
    observe(context, {'accept'})
    try:
        open_project(page, case.server.launch_url, width)
        page.locator('.board-task-open').first.click()
        for stage in ('awaiting_acceptance', 'accepted'):
            panel = page.locator('.next-step-result'); summary = panel.locator('summary')
            noun = 'criterion' if len(expected) == 1 else 'criteria'
            expect(summary).to_have_text(f'View all {len(expected)} acceptance {noun}')
            expect(summary).to_be_visible()
            before_posts = len(posts)
            summary.focus(); summary.press('Enter'); expect(panel).to_have_attribute('open', '')
            entries = panel.locator('.next-step-criterion')
            expect(entries).to_have_count(len(expected))
            check(entries.locator('.next-step-criterion-text').all_text_contents() == [item['criterion'] for item in expected]
                  and entries.locator('.next-step-criterion-evidence').all_text_contents() == [item['evidence'] for item in expected]
                  and entries.locator('.next-step-criterion-status').evaluate_all('(elements)=>elements.map(item=>item.dataset.verdict)') == [item['verdict'] for item in expected],
                  f'{width}/{stage}: disclosure preserves every recorded criterion, verdict and evidence')
            page.evaluate('poll()'); expect(panel).to_have_attribute('open', ''); expect(summary).to_be_focused()
            check(len(posts) == before_posts and case.executor.calls == calls,
                  f'{width}/{stage}: keyboard reading/polling keeps focus and openness without POST or model work')
            check(page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'),
                  f'{width}/{stage}: expanded QA result has no horizontal page overflow')
            summary.press('Enter'); expect(panel).not_to_have_attribute('open', '')
            if stage == 'awaiting_acceptance':
                page.locator('.next-step-primary').get_by_role('textbox', name='Your name', exact=True).fill('Synthetic explicit acceptance reviewer')
                current_button(page, 'Accept').click()
                expect(page.locator('.next-step-desk')).to_contain_text('Accepted locally', timeout=15000)
        check(case.work.load()['status'] == 'accepted' and case.executor.calls == calls,
              f'{width}: recorded QA remains readable after separate explicit acceptance without another role')
    finally:
        context.close(); case.doCleanups()


def scope_journey(browser, width):
    case = DashboardTests(); case.setUp(); state = case.start()
    calls = list(case.executor.calls)
    context = browser.new_context(viewport={'width': width, 'height': 1100},
                                  reduced_motion='reduce' if width == 320 else 'no-preference')
    page = context.new_page(); page.on('pageerror', lambda error: errors.append(str(error)))
    observe(context, {'approve'})
    try:
        open_project(page, case.server.launch_url, width)
        page.locator('.board-task-open').first.click(); desk(page, width, 'scope review')
        expect(page.locator('.next-step-primary').filter(has_text=state['proposal']['scope'])).to_be_visible()
        page.evaluate('state.refs.criteria.dataset.independentTest="scope-criteria"')
        expect(page.locator('[data-independent-test=scope-criteria]')).to_be_visible()
        check(page.evaluate('state.refs.criteria.classList.contains("next-step-primary")'), f'{width}: exact criteria stay in the current approval area')
        approve = current_button(page, 'Approve and build'); expect(approve).to_be_visible()
        changes = page.locator('.scope-revision-request')
        request_changes = changes.locator('summary')
        expect(request_changes).to_be_visible()
        expect(changes).not_to_have_attribute('open', '')
        before_posts = len(posts)
        request_changes.click()
        expect(changes.get_by_role('textbox', name='What should change in this scope?', exact=True)).to_be_visible()
        expect(changes.get_by_role('button', name='Request revised scope', exact=True)).to_be_visible()
        expect(approve).not_to_be_visible()
        changes.get_by_role('textbox', name='What should change in this scope?', exact=True).fill('Keep this draft feedback without requesting a model revision.')
        page.evaluate('poll()')
        expect(changes.get_by_role('textbox', name='What should change in this scope?', exact=True)).to_have_value('Keep this draft feedback without requesting a model revision.')
        request_changes.click()
        expect(approve).to_be_visible()
        check(len(posts) == before_posts and case.executor.calls == calls,
              f'{width}: Request changes exposes one revision form, restores approval when closed, and dispatches nothing')
        actor = page.locator('.next-step-primary').get_by_role('textbox', name='Your name', exact=True)
        actor.fill('Independent scope reviewer'); actor.focus(); before = page.evaluate('scrollY')
        page.evaluate('poll()'); expect(actor).to_be_focused(); expect(actor).to_have_value('Independent scope reviewer')
        check(abs(page.evaluate('scrollY')-before) < 3, f'{width}: routine scope polling keeps reading position')
        check(case.executor.calls == calls, f'{width}: scope review and typing execute nothing')
        for tab in ['Activity', 'Changes & verification']:
            page.get_by_role('tab', name=tab, exact=True).click()
            navigation=page.locator('.task-guidance .guidance-action'); expect(navigation).to_be_visible()
            navigation.click();expect(page.locator('.next-step-desk')).to_be_visible()
            expect(actor).to_have_value('Independent scope reviewer')
            check(case.executor.calls==calls, f'{width}: {tab} retains an action route back without executing')

        approve.click()
        accept = current_button(page, 'Accept'); expect(accept).to_be_visible(timeout=20000)
        check(case.executor.calls == calls + ['engineer', 'qa'], f'{width}: explicit scope approval follows existing bounded coordinator')
        check(case.work.load()['status'] == 'awaiting_acceptance', f'{width}: next actual decision is shown without a navigation chain')
    except Exception:
        page.screenshot(path=str(OUT/f'next-scope-failure-{width}.png'), full_page=True)
        raise
    finally:
        context.close(); case.doCleanups()


def scope_revision_journey(browser, width):
    case = DashboardTests(); case.setUp(); initial = case.start()
    calls = list(case.executor.calls); old_hash = case.work.scope_digest(initial)
    definition = copy.deepcopy(initial['definition'])
    revised_proposal = copy.deepcopy(initial['proposal'])
    revised_proposal['scope'] = 'Revised synthetic plan: show the next real action clearly.'
    case.executor.overrides['product_lead'] = revised_proposal
    context = browser.new_context(viewport={'width': width, 'height': 1100},
                                  reduced_motion='reduce' if width == 320 else 'no-preference')
    page = context.new_page(); page.on('pageerror', lambda error: errors.append(str(error)))
    observe(context, {'revise-scope'})
    feedback = 'Clarify the next real action; preserve the frozen checks.'
    try:
        open_project(page, case.server.launch_url, width)
        page.locator('.board-task-open').first.click(); desk(page, width, 'actual scope revision')
        request = page.locator('.scope-revision-request')
        request.locator('summary').click()
        request.get_by_role('textbox', name='Your name for this change request', exact=True).fill('Independent revision reviewer')
        request.get_by_role('textbox', name='What should change in this scope?', exact=True).fill(feedback)
        request.get_by_role('button', name='Request revised scope', exact=True).click()
        expect(page.locator('.next-step-primary').filter(has_text=revised_proposal['scope'])).to_be_visible(timeout=20000)
        expect(request).not_to_have_attribute('open', '')
        expect(current_button(page, 'Approve and build')).to_be_visible()
        saved = case.work.load()
        check(case.work.scope_digest(saved) != old_hash and saved['approval'] is None and saved['status'] == 'awaiting_scope',
              f'{width}: actual scope revision closes its drawer and exposes separate fresh unapproved scope')
        history = case.work.scope_revision_view()['history']
        check(case.executor.calls == calls + ['product_lead'] and history[-1]['feedback'] == feedback and history[-1]['previous_proposal'] == initial['proposal'],
              f'{width}: explicit revision uses one planning role and preserves original plan and feedback history')
        check(saved['definition'] == definition and not (case.target/'feature.txt').exists(),
              f'{width}: revised proposal starts no engineering and preserves frozen checks')
        page.screenshot(path=str(OUT/f'next-scope-revised-{width}.png'), full_page=True)
    except Exception:
        page.screenshot(path=str(OUT/f'next-scope-revised-failure-{width}.png'), full_page=True)
        raise
    finally: context.close(); case.doCleanups()


def task_profile_journey(browser, width, with_scope=True):
    case = DashboardTests(); case.setUp()
    initial = case.start(); initial = case.work.approve(case.work.scope_digest(initial), 'Synthetic baseline reviewer')
    case.work.accept(initial['expected_fingerprint'], 'Synthetic baseline reviewer')
    store = TaskStore(case.target); task = store.capture('Complete this saved idea')
    calls = list(case.executor.calls); original = case.work.state_path.read_bytes()
    context = browser.new_context(viewport={'width': width, 'height': 1100},
                                  reduced_motion='reduce' if width == 320 else 'no-preference')
    page = context.new_page(); page.on('pageerror', lambda error: errors.append(str(error)))
    observe(context, {'save', 'propose', 'approve', 'plan'})
    try:
        open_project(page, case.server.launch_url, width)
        page.locator('.board-task').filter(has_text='Complete this saved idea').locator('.board-task-open').click()
        form = page.locator('#task-editor'); expect(form).to_be_visible()
        expect(page.get_by_role('button', name='Plan task', exact=True)).not_to_be_visible()
        form.locator('[name=problem]').fill('The operator cannot find the correct action.')
        outcome = form.locator('[name=outcome]'); outcome.fill('The next real action and required fields are together.')
        outcome.focus(); page.evaluate('poll()'); expect(outcome).to_be_focused()
        expect(outcome).to_have_value('The next real action and required fields are together.')
        check(case.executor.calls == calls, f'{width}: editing an incomplete brief starts no AI')
        form.locator('[name=title]').press('Enter')
        profile = page.locator('.task-next-controls').get_by_role('button', name='Review project checks', exact=True)
        expect(profile).to_be_visible(timeout=15000)
        expect(page.locator('#task-editor button[type=submit]')).not_to_be_visible()
        check(case.executor.calls == calls, f'{width}: saving transitions to the next actual action without planning')
        before_posts=len(posts);page.keyboard.press('Enter')
        expect(profile).to_be_visible()
        check(len(posts)==before_posts and page.evaluate('document.activeElement.tagName')!='BUTTON',
              f'{width}: repeated Enter after Save cannot activate the next decision')
        profile.click()
        expect(page.locator('.profile-step-focus')).to_be_visible()
        proposal = page.locator('.profile-proposal')
        expect(proposal.get_by_role('combobox', name='Completed version', exact=True)).to_be_visible()
        proposal.locator('button[type=submit]').click()
        approval = page.locator('.profile-approval'); expect(approval).to_be_visible(timeout=15000)
        actor = approval.locator('input:not([type=checkbox])'); actor.fill('Independent profile reviewer')
        checkbox = approval.get_by_role('checkbox'); expect(checkbox).not_to_be_checked()
        actor.focus(); page.evaluate('poll()'); expect(actor).to_be_focused()
        expect(checkbox).not_to_be_checked()
        checkbox.check(); approval.locator('button[type=submit]').click()
        plan = page.locator('.task-next-controls').get_by_role('button', name='Plan task', exact=True)
        expect(plan).to_be_visible(timeout=15000); expect(plan).to_be_enabled()
        check(case.executor.calls == calls, f'{width}: reviewing/adopting checks returns to task with no AI call')
        check(case.work.state_path.read_bytes() == original, f'{width}: check adoption preserves original accepted result')
        check(page.evaluate("localStorage.getItem('delivery.actor')") == 'Independent profile reviewer',
              f'{width}: successful attributed choice remembers actor without granting consent')
        plan.click()
        if not with_scope:
            expect(page.get_by_role('button', name='Approve and build', exact=True)).to_be_visible(timeout=20000)
            check(case.executor.calls == calls + ['product_lead'], f'{width}: partial brief/profile journey ends at explicit scope review')
            return
        desk(page, width, 'new task scope')
        actor = page.locator('.next-step-primary').get_by_role('textbox', name='Your name', exact=True)
        expect(actor).to_have_value('Independent profile reviewer', timeout=15000)
        expect(current_button(page, 'Approve and build')).to_be_visible()
        check(case.executor.calls == calls + ['product_lead'], f'{width}: only explicit Plan spends the one planning role')
        check(not store.get(task['id']).get('acceptance'), f'{width}: no scope or candidate approval inferred from remembered actor')
        page.screenshot(path=str(OUT/f'next-task-scope-{width}.png'), full_page=True)
    except Exception:
        page.screenshot(path=str(OUT/f'next-task-failure-{width}.png'), full_page=True)
        raise
    finally:
        context.close(); case.doCleanups()


def automatic_journey(browser, width):
    owner=AutomaticIndependent(); http=RecoveryIndependent();case=owner.build(recipe=False)
    case.helper.write_text(AUTOMATIC_HELPER.replace("out=Path(sys.argv[1])", "import time\nout=Path(sys.argv[1])\ntime.sleep(2)"))
    owner.register(case);http.attach(case);case.executor.overrides.pop('qa')
    calls=list(case.executor.calls);original=copy.deepcopy(case.work.load()['definition'])
    context=browser.new_context(viewport={'width':width,'height':1100},reduced_motion='reduce' if width==320 else 'no-preference')
    page=context.new_page();page.on('pageerror',lambda error:errors.append(str(error)))
    observe(context,{'prepare-automatic-continuation','start-automatic-continuation','pause-automatic-continuation'})
    try:
        open_project(page,case.server.launch_url,width)
        page.locator('.board-task-open').first.click();desk(page,width,'configured verification')
        prepare=page.get_by_role('button',name='Review automatic continuation',exact=True)
        expect(prepare).to_be_visible();prepare.click()
        panel=page.locator('.automatic-continuation');start=panel.get_by_role('button',name='Run approved steps automatically',exact=True)
        expect(start).to_be_visible(timeout=15000)
        expect(panel).to_have_class(re.compile('next-step-primary'))
        check(case.executor.calls==calls and not(case.host.directory/'journal.json').exists(),f'{width}: optional automatic review stays in current area and starts nothing')
        actor=panel.get_by_label('Your name for automatic continuation',exact=True);actor.fill('Independent automatic reviewer')
        consent=panel.get_by_role('checkbox');expect(consent).not_to_be_checked();expect(start).to_be_disabled()
        consent.check();actor.focus();page.evaluate('poll()');expect(actor).to_be_focused();expect(consent).to_be_checked()
        start.click();pause=panel.get_by_role('button',name='Pause after current operation',exact=True)
        expect(pause).to_be_visible(timeout=15000);expect(pause).to_be_enabled()
        check(page.locator('.next-step-desk').is_visible(),f'{width}: actual automatic Pause stays in current workspace')
        if width==320:
            pause.click()
            expect(page.locator('.next-step-instruction')).to_contain_text('passed',timeout=20000)
            check(case.executor.calls==calls,f'{width}: actual Pause prevents independent QA after helper completes')
            check(case.host.view()['can_continue'],f'{width}: pause keeps valid passing proof for later explicit continuation')
            check(page.get_by_role('button',name='Continue to QA',exact=True).is_visible(),f'{width}: next explicit QA action remains directly reachable after pause')
            page.screenshot(path=str(OUT/f'next-automatic-paused-{width}.png'),full_page=True)
        else:
            expect(current_button(page,'Accept')).to_be_visible(timeout=20000)
            check(case.executor.calls==calls+['qa'],f'{width}: one approved automatic start runs helper and one normal QA')
        check(case.work.load().get('acceptance') is None and case.work.load()['definition']==original,f'{width}: automatic focus does not accept or alter scope/limits')
        before=list(case.executor.calls);page.reload();page.locator('.board-task-open').first.click()
        expect(page.locator('.next-step-desk')).to_be_visible()
        check(case.executor.calls==before,f'{width}: reopening the focused desk replays no operation')
    except Exception:
        page.screenshot(path=str(OUT/f'next-automatic-failure-{width}.png'),full_page=True)
        raise
    finally:
        context.close();http.doCleanups();owner.doCleanups()


def generic_capacity_journey(browser,width):
    case=DashboardTests();case.setUp();state=case.start(max_invocations=1)
    case.work.approve(case.work.scope_digest(state),'Synthetic initial reviewer')
    calls=list(case.executor.calls);before=copy.deepcopy(case.work.load())
    context=browser.new_context(viewport={'width':width,'height':1100},reduced_motion='reduce' if width==320 else 'no-preference')
    page=context.new_page();page.on('pageerror',lambda error:errors.append(str(error)))
    observe(context,{'extend','approve-extension'})
    try:
        open_project(page,case.server.launch_url,width);page.locator('.board-task-open').first.click();desk(page,width,'exhausted allowance')
        primary=page.locator('.next-step-primary');primary.locator('[name=max_invocations]').fill('3')
        primary.locator('[name=fix_limit]').fill(str(case.work.effective_limits(before)['fix_limit']));primary.locator('[name=reason]').fill('Reserve one existing-scope engineer and independent QA step for this synthetic fixture.')
        primary.get_by_role('button',name='Prepare extension',exact=True).click()
        approve=current_button(page,'Approve extension');expect(approve).to_be_visible(timeout=15000)
        check(case.executor.calls==calls and case.work.effective_limits(case.work.load())['max_invocations']==1,
              f'{width}: preparing allowance does not change capacity or dispatch roles')
        page.locator('.next-step-primary').get_by_label('Your name',exact=True).fill('Independent allowance reviewer')
        approve.click();expect(current_button(page,'Resume')).to_be_visible(timeout=15000)
        check(case.executor.calls==calls and case.work.effective_limits(case.work.load())['max_invocations']==3,
              f'{width}: exact allowance approval exposes separate Resume without executing')
        check(case.work.load()['proposal']==before['proposal'] and case.work.load()['fix_rounds']==before['fix_rounds'],
              f'{width}: capacity desk preserves actual scope and consumed repairs')
        page.screenshot(path=str(OUT/f'next-capacity-approved-{width}.png'),full_page=True)
    except Exception:
        page.screenshot(path=str(OUT/f'next-capacity-failure-{width}.png'),full_page=True)
        raise
    finally:context.close();case.doCleanups()


MANUAL_HELPER = r'''import json,sys,time
from pathlib import Path
out=Path(sys.argv[1])
def progress(step,capture,next_):
 data={'status':'action_required','step':step,'label':'Synthetic '+step,'instructions':'Use the actual current control for this owned fixture.','can_capture':capture,'can_next':next_,'can_cancel':True}
 tmp=out/'progress.tmp';tmp.write_text(json.dumps(data));tmp.replace(out/'progress.json')
progress('inspect',True,False);last=0;status='blocked';end=time.monotonic()+15
while time.monotonic()<end:
 path=out/'control.json'
 if path.exists():
  command=json.loads(path.read_text());sequence=command['sequence']
  if sequence>last:
   last=sequence;action=command['action']
   if action=='cancel':status='cancelled';break
   if action=='capture':progress('review',True,True)
   if action=='next':status='passed';break
 time.sleep(.02)
(out/'proof.txt').write_text('Actual owned interactive fixture control sequence; not desktop evidence.')
report={'status':status,'summary':'Synthetic manual control '+status,'observations':[{'id':'native-case','status':'passed','evidence':'Actual owned control sequence completed.'}] if status=='passed' else [],'artifacts':[{'path':'proof.txt','description':'Synthetic manual control trace.'}]}
(out/'report.json').write_text(json.dumps(report))
'''


def manual_host_journey(browser,width):
    owner=HostVerificationTests();owner.setUp();http=RecoveryIndependent()
    owner.helper.write_text(MANUAL_HELPER);owner.register('guided');http.attach(owner)
    calls=list(owner.executor.calls);source=owner.work.state_path.read_bytes()
    context=browser.new_context(viewport={'width':width,'height':1100},reduced_motion='reduce' if width==320 else 'no-preference')
    page=context.new_page();page.on('pageerror',lambda error:errors.append(str(error)))
    observe(context,{'verify','verification-step'})
    try:
        open_project(page,owner.server.launch_url,width);page.locator('.board-task-open').first.click();desk(page,width,'guided verification')
        actor=page.locator('.next-step-primary').get_by_role('textbox',name='Your name for this verification record',exact=True)
        actor.fill('Independent guided fixture reviewer');current_button(page,'Run verification').click()
        capture=page.locator('.next-step-primary [data-host-action=capture]');expect(capture).to_be_visible(timeout=15000);expect(capture).to_be_enabled()
        capture.click()
        next_button=page.locator('.next-step-primary [data-host-action=next]');expect(next_button).to_be_visible(timeout=10000);expect(next_button).to_be_enabled()
        expect(page.locator('.next-step-primary [data-host-action=capture]')).not_to_be_visible()
        check(owner.host.view()['progress']['can_capture'] and owner.host.view()['progress']['can_next'],
              f'{width}: when helper allows Capture and Next, the focused view presents only Next')
        check(owner.executor.calls==calls,f'{width}: actual guided Capture click advances owned helper without AI')
        if width==320:
            cancel=page.locator('.next-step-primary [data-host-action=cancel]');expect(cancel).to_be_enabled();cancel.click()
            page.wait_for_function("() => state.detail?.verification_task?.status==='cancelled'",timeout=15000)
            check(owner.host.view()['status']=='cancelled' and not owner.host.view()['can_continue'],f'{width}: actual guided Cancel remains responsive and creates no passing receipt')
        else:
            next_button.click();expect(current_button(page,'Continue to QA')).to_be_visible(timeout=15000)
            check(owner.host.view()['status']=='passed',f'{width}: actual guided Next click completes owned observation')
        check(owner.executor.calls==calls and owner.work.state_path.read_bytes()==source,f'{width}: guided controls preserve source/coordinator state and spent roles')
        page.screenshot(path=str(OUT/f'next-manual-host-{width}.png'),full_page=True)
    except Exception:
        page.screenshot(path=str(OUT/f'next-manual-host-failure-{width}.png'),full_page=True)
        raise
    finally:context.close();http.doCleanups();owner.doCleanups()


def main():
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(executable_path=json.loads((browser_root()/'installation.json').read_text())['executable'], headless=True)
        try:
            for width in (1440, 320):
                task_profile_journey(browser, width)
                scope_journey(browser, width)
                qa_criteria_journey(browser, width)
                scope_revision_journey(browser, width)
                native_journey(browser, width)
                automatic_journey(browser, width)
                generic_capacity_journey(browser,width)
                manual_host_journey(browser,width)
        finally:
            browser.close()
    check(not errors, 'No dashboard JavaScript errors')
    result = {'status': 'passed', 'checks': checks, 'page_errors': errors, 'posts': posts,
              'limitation': 'Disposable Git projects, real HTTP/check/helper/browser input and synthetic role replies. No live product/provider or physical desktop observation.'}
    (OUT/'next-step-desk-browser-results.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({'status': 'passed', 'checks': len(checks), 'posts': len(posts), 'errors': errors}))


if __name__ == '__main__':
    main()
