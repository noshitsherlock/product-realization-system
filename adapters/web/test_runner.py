"""Adapter-local owned subprocess cleanup regressions."""
from __future__ import annotations
import subprocess
import sys
import unittest
from unittest.mock import patch


class BrowserCleanupTests(unittest.TestCase):
    def test_reaped_group_and_duplicate_cleanup_do_not_signal(self):
        from adapters.web import runner
        process = subprocess.Popen([sys.executable, '-c', 'pass'], start_new_session=True)
        process.wait(timeout=3)
        with patch.object(runner.os, 'killpg') as kill:
            runner.stop(process)
            runner.stop(process)
        kill.assert_not_called()
        self.assertIsNotNone(process.returncode)

    def test_live_child_permission_error_is_not_hidden(self):
        from adapters.web import runner
        from unittest.mock import Mock
        process = Mock(pid=123, spec=['pid', 'poll', 'wait'])
        process.poll.return_value = 0
        with patch.object(runner, '_group_alive', return_value=True), \
             patch.object(runner.os, 'killpg', side_effect=PermissionError('live child')):
            with self.assertRaises(PermissionError):
                runner.stop(process)

    def test_exited_group_permission_race_is_checked(self):
        from adapters.web import runner
        from unittest.mock import Mock
        process = Mock(pid=123, spec=['pid', 'poll', 'wait'])
        process.poll.return_value = 0
        with patch.object(runner, '_group_alive', side_effect=[True, False, False, False]), \
             patch.object(runner.os, 'killpg', side_effect=PermissionError('already exited')):
            runner.stop(process)
        self.assertTrue(process._delivery_stopped)


class BrowserDependencyCopyTests(unittest.TestCase):
    def test_javascript_recipe_freezes_runtime_files_and_bounded_build_time(self):
        from adapters.web.recipe import recipe
        plan = {'schema_version': 1, 'summary': 'Observe a heading', 'cases': [
            {'id': 'heading', 'title': 'Heading is visible', 'steps': [
                {'action': 'visit', 'target': None, 'value': None, 'path': '/', 'count': None},
                {'action': 'assert_visible', 'target': {'by': 'role', 'role': 'heading', 'name': 'Notes'},
                 'value': None, 'path': None, 'count': None}]}]}
        record = {'binding': {'plan': plan}, 'spec_path': '/trusted/spec.json',
                  'starter_files': [{'source': '/trusted/recipe.py', 'path': 'starter/recipe.py'}]}
        value = recipe(record)
        self.assertIn(record['starter_files'][0], value['files'])
        self.assertEqual(value['timeout_seconds'], 600)

    def test_relocated_helper_uses_source_root_and_frozen_metadata_without_source_imports(self):
        import json
        from pathlib import Path
        import tempfile
        from adapters.web.runner import copy_starter_dependencies
        with tempfile.TemporaryDirectory() as name:
            base = Path(name).resolve()
            source, frozen, destination = base / 'product', base / 'bundle' / 'starter', base / 'copy'
            source.mkdir(); frozen.mkdir(parents=True)
            (source / 'json.py').write_text('raise RuntimeError("Product import on host")')
            (source / 'observed.txt').write_text('reviewed dependency')
            (frozen / 'manifest.json').write_text(json.dumps({'authority': 'frozen'}))
            (frozen / 'recipe.py').write_text("""from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[2]
META=ROOT/'.git/delivery-starter'
def copy_dependencies(destination):
 assert json.loads((META/'manifest.json').read_text())['authority']=='frozen'
 Path(destination).write_text((ROOT/'observed.txt').read_text())
""")
            result = copy_starter_dependencies(sys.executable, frozen, source, destination, {})
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            self.assertEqual(destination.read_text(), 'reviewed dependency')


class BrowserObservationTests(unittest.TestCase):
    def test_activation_interval_is_bounded_and_excludes_document_nonce_and_absolute_sequence(self):
        from adapters.web.runner import activation_delta
        before = {'document_id': 'private-document', 'total': 4, 'limit': 128, 'events': []}
        after = dict(before, total=5, events=[{'sequence': 5, 'type':'click', 'is_trusted':True, 'target':{'name':'Reset'}}])
        observed = activation_delta(before, after, 'Enter')
        self.assertTrue(observed['complete']); self.assertEqual(observed['click_count'], 1)
        self.assertEqual(observed['trusted_click_count'], 1); self.assertEqual(observed['synthetic_click_count'], 0)
        self.assertNotIn('document_id', observed); self.assertNotIn('sequence', observed['events'][0])
        moved_before = dict(before, document_id='another-document', total=14)
        moved_after = dict(after, document_id='another-document', total=15, events=[dict(after['events'][0],sequence=15)])
        self.assertEqual(observed, activation_delta(moved_before,moved_after,'Enter'))
        self.assertFalse(activation_delta(before,dict(after,document_id='navigated'),'Enter')['complete'])
        self.assertFalse(activation_delta(before,dict(after,total=129),'Enter')['complete'])

    def test_missing_measurements_are_null_even_after_semantic_pass(self):
        from adapters.web.runner import case_evidence, observe_dom
        from unittest.mock import Mock
        page = Mock()
        page.evaluate.side_effect = RuntimeError('Page unavailable')
        metrics = observe_dom(page)
        self.assertIsNone(metrics['no_horizontal_overflow'])
        self.assertIsNone(metrics['buttons'])
        self.assertIsNone(metrics['active_button'])
        evidence = case_evidence('counter', [], True)
        self.assertEqual(evidence, 'semantic=passed; narrow: metrics=null; desktop: metrics=null')

    def test_numeric_observations_fit_qa_context_and_keep_320_values(self):
        from adapters.web.runner import case_evidence
        metrics = {'viewport_width': 320, 'viewport_height': 844, 'document_width': 337,
                   'no_horizontal_overflow': False,
                   'buttons': [{'name': name, 'width': 44, 'height': 42} for name in ['Decrease', 'Reset', 'Increase']],
                   'keyboard_focus': [{'step': 0, 'active_button': {'name': 'Increase', 'focus_visible': True,
                       'outline_width': '2px', 'outline_style': 'solid', 'outline_color': 'rgb(0, 0, 0)'}}]}
        evidence = case_evidence('counter', [{'name': 'narrow', 'metrics': {'counter': metrics}}], True)
        self.assertLessEqual(len(evidence), 500)
        self.assertIn('narrow:320x844 doc=337 noOverflow=False', evidence)
        self.assertIn('Increase:44x42', evidence)
        self.assertIn('Increase:fv=True outline=2px/solid', evidence)
        self.assertIn('desktop: metrics=null', evidence)

    def test_observer_uses_only_fixed_code(self):
        from adapters.web.runner import DOM_OBSERVATION, observe_dom
        from unittest.mock import Mock
        page = Mock()
        page.evaluate.return_value = {'buttons': []}
        self.assertEqual(observe_dom(page), {'buttons': []})
        page.evaluate.assert_called_once_with(DOM_OBSERVATION)
        self.assertIn('.slice(0, 16)', DOM_OBSERVATION)



class BrowserCapabilityTests(unittest.TestCase):
    def test_controls_install_before_navigation_and_only_use_fixed_script(self):
        from adapters.web.runner import install_case_controls, CLOCK_EPOCH
        from unittest.mock import Mock
        page = Mock()
        case = {'steps': [{'action': 'clock_install'}, {'action': 'clipboard_mode', 'value': 'denied'},
                          {'action': 'click'}, {'action': 'clock_install'}]}
        controls = install_case_controls(page, case)
        page.clock.install.assert_called_once_with(time=CLOCK_EPOCH)
        page.clock.pause_at.assert_called_once_with(CLOCK_EPOCH)
        page.goto.assert_not_called()
        script = page.add_init_script.call_args.args[0]
        self.assertIn('NotAllowedError', script)
        self.assertIn('Document.prototype', script)
        self.assertTrue(script.endswith('("denied")'))
        self.assertIn('simulated memory', controls['clipboard'])

    def test_v3_default_blocks_native_clipboard_without_claiming_reviewed_action(self):
        from adapters.web.runner import install_case_controls
        from unittest.mock import Mock
        page = Mock()
        self.assertEqual(install_case_controls(page, {'steps': []}, isolated_clipboard=True), {})
        self.assertTrue(page.add_init_script.call_args.args[0].endswith('("unavailable")'))
        legacy = Mock()
        install_case_controls(legacy, {'steps': []})
        legacy.add_init_script.assert_not_called()

    def test_missing_clipboard_installation_refuses_candidate_navigation(self):
        from adapters.web.runner import prepare_case_page, CLIPBOARD_ISOLATION_CHECK
        from unittest.mock import Mock, patch
        page = Mock()
        page.evaluate.return_value = None
        with patch('adapters.web.runner.install_case_controls', return_value={}):
            with self.assertRaisesRegex(ValueError, 'refusing to load candidate'):
                prepare_case_page(page, {'steps': []}, isolated_clipboard=True)
        page.goto.assert_called_once_with('about:blank', wait_until='domcontentloaded', timeout=5000)
        page.evaluate.assert_called_once_with(CLIPBOARD_ISOLATION_CHECK)

    def test_isolation_preflight_uses_empty_document_and_checks_exact_mode(self):
        from adapters.web.runner import prepare_case_page
        from unittest.mock import Mock
        page = Mock()
        page.evaluate.return_value = 'denied'
        controls = prepare_case_page(page, {'steps': [{'action': 'clipboard_mode', 'value': 'denied'}]}, isolated_clipboard=True)
        self.assertIn('denied', controls['clipboard'])
        page.goto.assert_called_once_with('about:blank', wait_until='domcontentloaded', timeout=5000)
        page.evaluate.return_value = 'available'
        with self.assertRaises(ValueError):
            prepare_case_page(page, {'steps': [{'action': 'clipboard_mode', 'value': 'denied'}]}, isolated_clipboard=True)

    def test_context_guard_registers_before_any_page_or_frame(self):
        from adapters.web.runner import install_context_clipboard, MEMORY_CLIPBOARD
        from unittest.mock import Mock
        context = Mock()
        install_context_clipboard(context, {'steps': []})
        context.add_init_script.assert_called_once_with('(' + MEMORY_CLIPBOARD + ')("unavailable")')
        context.new_page.assert_not_called()
        # Context scripts apply to new pages, child frames and popups. The fixed
        # script freezes the shared prototypes, preventing call(document) bypass.
        self.assertIn('Document.prototype', MEMORY_CLIPBOARD)
        self.assertIn('Navigator.prototype', MEMORY_CLIPBOARD)
        self.assertIn('configurable: false', MEMORY_CLIPBOARD)

    def test_memory_binding_is_text_only_bounded_and_case_isolated(self):
        from adapters.web.runner import memory_clipboard_binding
        first, second = memory_clipboard_binding(), memory_clipboard_binding()
        first(None, 'write', 'fixture')
        self.assertEqual(first(None, 'read'), 'fixture')
        self.assertEqual(second(None, 'read'), '')
        for mode in ('unavailable', 'denied'):
            for operation in ('read', 'write'):
                with self.assertRaises(ValueError):
                    memory_clipboard_binding(mode)(None, operation, 'fixture' if operation == 'write' else None)
        for operation, value in [('eval', 'code'), ('read', 'unexpected'), ('write', 'x' * 64001), ('write', {})]:
            with self.assertRaises(ValueError):
                first(None, operation, value)

    def test_schema_versions_and_virtual_time_bounds(self):
        import copy
        from delivery.browser_verification import validate_plan
        from delivery.work import WorkError, digest
        def step(action, **fields):
            return dict(action=action, target=None, value=None, count=None, path=None) | fields
        def plan(steps):
            return dict(schema_version=3, summary='Capability fixture', coverage=[],
                        cases=[dict(id='case', title='Fixture', steps=steps)])
        assertion = step('assert_text', value='Locked')
        good = plan([step('clock_install'), step('clock_advance', count=300000), assertion])
        self.assertEqual(validate_plan(good, generating=True), good)
        for steps in ([step('clock_advance', count=1), assertion],
                      [step('clock_install'), step('clock_advance', count=0), assertion],
                      [step('clock_install'), step('clock_advance', count=600001), assertion],
                      [step('clock_install'), step('clock_advance', count=400000), step('clock_advance', count=400000), assertion],
                      [assertion, step('clock_install')],
                      [step('clock_install'), step('clock_install'), assertion],
                      [step('clipboard_mode', value='native'), assertion],
                      [step('clipboard_mode', value='available'), step('clipboard_mode', value='denied'), assertion],
                      [step('assert_clipboard', value='secret')]):
            with self.subTest(steps=steps), self.assertRaises(WorkError):
                validate_plan(plan(steps))
        total = plan([step('clock_install'), step('clock_advance', count=600000), assertion])
        total['cases'] = [dict(copy.deepcopy(total['cases'][0]), id='case-' + str(i)) for i in range(7)]
        with self.assertRaisesRegex(WorkError, 'plan bound'):
            validate_plan(total)
        for version in (1, 2):
            old = plan([assertion]); old['schema_version'] = version
            if version == 1:
                del old['coverage']
            before = digest(old)
            self.assertEqual(validate_plan(old), old)
            self.assertEqual(digest(old), before)
            old['cases'][0]['steps'].insert(0, step('clock_install'))
            with self.assertRaises(WorkError):
                validate_plan(old)


class NativeBrowserCapabilityFixtures(unittest.TestCase):
    """Real Chromium over disposable fixture pages, not existing product proof."""
    @classmethod
    def setUpClass(cls):
        import importlib.util
        import os
        from pathlib import Path
        if os.environ.get('RUN_BROWSER_CAPABILITY_FIXTURES') != '1':
            raise unittest.SkipTest('Set RUN_BROWSER_CAPABILITY_FIXTURES=1 with the managed Chromium toolkit for actual browser fixtures.')
        if importlib.util.find_spec('playwright') is None or not (Path(sys.prefix) / 'delivery-browsers').is_dir():
            raise RuntimeError('Explicit native browser fixtures require the managed Playwright/Chromium toolkit.')

    def run_fixture(self, steps, *, broken_lock=False, broken_dom=False, broken_clipboard=False, extra_steps=None, broken_copy=False, broken_unavailable=False, html_override=None):
        import json
        import tempfile
        import threading
        import time
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from pathlib import Path
        from delivery.browser_verification import validate_plan
        from adapters.web import runner
        html = """<!doctype html><meta charset=utf-8>
        <p role=status>Unlocked</p><span>SECRET-VALUE</span><label>Password<input value=SECRET-VALUE></label>
        <button id=copy>Copy</button><button id=fallback>Fallback</button><button id=framecopy>Frame copy</button>
        <script>
        const descriptor = Object.getOwnPropertyDescriptor(navigator, 'clipboard');
        if (!descriptor || descriptor.configurable || descriptor.writable) throw Error('Fixture refuses native clipboard');
        const status = document.querySelector('[role=status]');
        setTimeout(() => { LOCK DOM }, 300000);
        copy.onclick = async () => {
          if (!navigator.clipboard) { status.textContent='Unavailable'; return; }
          try { await navigator.clipboard.writeText('SECRET-VALUE');
            status.textContent = 'Copied ' + await navigator.clipboard.readText();
            CLEAR
          } catch(error) { status.textContent = error.name; }
        };
        fallback.onclick = () => {status.textContent = ['copy','cut','paste'].map(x => String(Document.prototype.execCommand.call(document,x))).join(',');};
        framecopy.onclick = () => {
          const frame = document.createElement('iframe'); frame.srcdoc='<p>fixture frame</p>';
          frame.onload = async () => {
            const descriptor=Object.getOwnPropertyDescriptor(frame.contentWindow.navigator,'clipboard');
            if (!descriptor || descriptor.configurable || descriptor.writable) {status.textContent='Unsafe frame';return;}
            await frame.contentWindow.navigator.clipboard.writeText('FRAME-VALUE');
            localStorage.setItem('fixture-persisted','Stored'); status.textContent='Frame copied';
          }; document.body.append(frame);
        };
        if(localStorage.getItem('fixture-persisted')) status.textContent=localStorage.getItem('fixture-persisted');
        </script>""".replace('LOCK', '' if broken_lock else "status.textContent='Locked';").replace('DOM', '' if broken_dom else "document.querySelector('span').remove();document.querySelector('input').value='';").replace('CLEAR', '' if broken_clipboard else "setTimeout(() => navigator.clipboard.writeText(''), 30000);")
        if broken_copy:
            html = html.replace("writeText('SECRET-VALUE')", "writeText('WRONG-FIXTURE-VALUE')")
        if broken_unavailable:
            html = html.replace("status.textContent='Unavailable'", "status.textContent=''")
        if html_override is not None:
            html = html_override
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200); self.send_header('Content-Type', 'text/html'); self.end_headers(); self.wfile.write(html.encode())
            def log_message(self, *_):
                pass
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        try:
            with tempfile.TemporaryDirectory(prefix='delivery-browser-capability-fixture-') as name:
                root = Path(name)
                origin = 'http://127.0.0.1:' + str(server.server_port)
                plan = dict(schema_version=3, summary='Disposable capability fixture, not product evidence.', coverage=[],
                            cases=[dict(id='fixture', title='Actual browser fixture', steps=steps)])
                if extra_steps is not None:
                    plan['cases'].append(dict(id='next-case', title='Case isolation fixture', steps=extra_steps))
                validate_plan(plan, generating=True)
                config = dict(plan=plan, origin=origin, viewport=dict(width=320, height=844), deadline=time.monotonic()+25)
                (root / 'config.json').write_text(json.dumps(config))
                # This fixture has no host-control steps; acknowledge only the
                # final restore request. Production ownership runs separately.
                (root / 'response-1.json').write_text(json.dumps({'origin': origin}))
                (root / 'response-2.json').write_text(json.dumps({'origin': origin}))
                result = subprocess.run([sys.executable, str(Path(runner.__file__)), '--worker', str(root/'config.json'),
                                         '--python', sys.executable], capture_output=True, timeout=35)
                self.assertTrue((root/'browser-observations.json').is_file(), result.stderr.decode()[-3000:])
                observed = json.loads((root/'browser-observations.json').read_text())
                self.assertEqual(observed['page_errors'], [])
                self.assertEqual(observed['external_requests_blocked'], [])
                if extra_steps is not None and result.returncode:
                    observed['fixture_worker_error'] = result.stderr.decode()[-3000:]
                return result.returncode, observed if extra_steps is not None else observed['cases'][0]
        finally:
            server.shutdown(); server.server_close(); thread.join(timeout=3)

    @staticmethod
    def step(action, **fields):
        return dict(action=action, target=None, value=None, count=None, path=None) | fields

    @staticmethod
    def target(by, name, role=None):
        return dict(by=by, name=name, role=role)

    def test_keyboard_activation_distinguishes_single_and_duplicate_reset_at_the_same_zero(self):
        from adapters.web.runner import case_evidence
        for duplicate in (False, True):
            with self.subTest(duplicate=duplicate):
                html = '''<!doctype html><meta charset=utf-8><output id=count>5</output><button id=reset>Reset</button><script>
const reset=document.querySelector('button');const count=document.querySelector('output');
reset.addEventListener('click',()=>{count.textContent='0';});
DUPLICATE
</script>'''.replace('DUPLICATE', "reset.addEventListener('keydown',event=>{if(event.key==='Enter'||event.key===' ')reset.click();});" if duplicate else '')
                steps = [self.step('press', target=self.target('role','Reset','button'),value='Enter'),
                         self.step('assert_text',target=self.target('role','','status'),value='0'),
                         self.step('press', target=self.target('role','Reset','button'),value='Space'),
                         self.step('assert_text',target=self.target('role','','status'),value='0')]
                code, case = self.run_fixture(steps,html_override=html)
                self.assertEqual(code,0,case); self.assertEqual(case['status'],'passed')
                activations = [item['observed'] for item in case['steps'] if item['action']=='press']
                self.assertEqual(len(activations),2)
                for observed in activations:
                    self.assertTrue(observed['complete']); self.assertEqual(observed['click_count'],2 if duplicate else 1)
                    self.assertEqual(observed['trusted_click_count'],1); self.assertEqual(observed['synthetic_click_count'],int(duplicate))
                    self.assertTrue(all(event['target']['name']=='Reset' for event in observed['events']))
                proof = case_evidence('fixture',[{'name':'narrow','metrics':{'fixture':case['metrics']}}],True)
                self.assertIn('Enter:'+str(2 if duplicate else 1),proof)
                self.assertIn('script='+str(int(duplicate)),proof)

    def test_five_minute_lock_and_sensitive_dom_clear_reject_each_broken_fixture(self):
        step, target = self.step, self.target
        steps = [step('clock_install'), step('assert_count', target=target('text', 'SECRET-VALUE'), count=1),
                 step('clock_advance', count=299999), step('assert_count', target=target('text','SECRET-VALUE'), count=1),
                 step('clock_advance', count=1), step('assert_text', target=target('role','', 'status'), value='Locked'),
                 step('assert_count', target=target('text','SECRET-VALUE'), count=0),
                 step('assert_value', target=target('label','Password'), value='')]
        code, case = self.run_fixture(steps)
        self.assertEqual(code, 0, case)
        self.assertEqual(case['status'], 'passed')
        for broken in ('broken_lock', 'broken_dom'):
            with self.subTest(broken=broken):
                code, case = self.run_fixture(steps, **{broken: True})
                self.assertNotEqual(code, 0)
                self.assertEqual(case['status'], 'failed')

    def test_thirty_second_memory_clipboard_clear_rejects_broken_fixture(self):
        step, target = self.step, self.target
        steps = [step('clock_install'), step('clipboard_mode', value='available'),
                 step('click', target=target('role','Copy','button')),
                 step('assert_clipboard', value='SECRET-VALUE'), step('clock_advance', count=29999),
                 step('assert_clipboard', value='SECRET-VALUE'), step('clock_advance', count=1),
                 step('assert_clipboard', value='')]
        code, case = self.run_fixture(steps)
        self.assertEqual(code, 0, case)
        code, case = self.run_fixture(steps, broken_clipboard=True)
        self.assertNotEqual(code, 0)
        self.assertEqual(case['status'], 'failed')

    def test_memory_clipboard_survives_reload_within_case(self):
        step, target = self.step, self.target
        steps = [step('clipboard_mode', value='available'), step('click', target=target('role','Copy','button')),
                 step('assert_clipboard', value='SECRET-VALUE'), step('reload'), step('assert_clipboard', value='SECRET-VALUE')]
        code, case = self.run_fixture(steps)
        self.assertEqual(code, 0, case)

    def test_frames_share_memory_but_next_case_resets_clipboard_and_retains_storage(self):
        step, target = self.step, self.target
        steps = [step('clipboard_mode', value='available'), step('click', target=target('role','Frame copy','button')),
                 step('assert_text', target=target('role','','status'), value='Frame copied'),
                 step('assert_clipboard', value='FRAME-VALUE')]
        following = [step('clipboard_mode', value='available'), step('assert_clipboard', value=''),
                     step('assert_text', target=target('role','','status'), value='Stored')]
        code, result = self.run_fixture(steps, extra_steps=following)
        self.assertEqual(code, 0, result)
        self.assertEqual([case['status'] for case in result['cases']], ['passed', 'passed'])

    def test_clipboard_read_and_missing_or_denied_api_feedback_and_native_fallback_block(self):
        step, target = self.step, self.target
        for mode, expected in [('available', 'Copied SECRET-VALUE'), ('unavailable', 'Unavailable'), ('denied', 'NotAllowedError')]:
            steps = [step('clipboard_mode', value=mode), step('click', target=target('role','Copy','button')),
                     step('assert_text', target=target('role','','status'), value=expected),
                     step('click', target=target('role','Fallback','button')),
                     step('assert_text', target=target('role','','status'), value='false,false,false')]
            if mode == 'available':
                steps.insert(3, step('assert_clipboard', value='SECRET-VALUE'))
            with self.subTest(mode=mode):
                code, case = self.run_fixture(steps)
                self.assertEqual(code, 0, case)
            if mode in {'available', 'unavailable'}:
                broken = {'broken_copy': True} if mode == 'available' else {'broken_unavailable': True}
                with self.subTest(broken=broken):
                    code, case = self.run_fixture(steps, **broken)
                    self.assertNotEqual(code, 0)
                    self.assertEqual(case['status'], 'failed')

class BrowserIsolationTests(unittest.TestCase):
    """No native browser/clipboard is touched by these failure-path spies."""

    def test_missing_or_mismatched_init_cannot_reach_candidate_navigation(self):
        from unittest import mock
        from adapters.web.runner import prepare_case_page
        case={'steps':[{'action':'clipboard_mode','value':'available'}]}
        for observed in (None,'denied','unavailable'):
            with self.subTest(observed=observed):
                page=mock.Mock();page.evaluate.return_value=observed
                with mock.patch('adapters.web.runner.install_case_controls',return_value={}):
                    with self.assertRaisesRegex(ValueError,'isolation'):
                        prepare_case_page(page,case,isolated_clipboard=True)
                self.assertEqual([call.args[0] for call in page.goto.call_args_list],['about:blank'])
                page.get_by_role.assert_not_called()

    def test_context_controls_register_binding_before_init_and_never_grant_native_permissions(self):
        from unittest import mock
        from adapters.web.runner import install_context_clipboard
        context=mock.Mock()
        install_context_clipboard(context,{'steps':[{'action':'clipboard_mode','value':'available'}]})
        self.assertEqual([call[0] for call in context.mock_calls],['expose_binding','add_init_script'])
        callback=context.expose_binding.call_args.args[1]
        callback({},'write','Fixture memory value')
        self.assertEqual(callback({},'read'),'Fixture memory value')
        context.grant_permissions.assert_not_called()
        context.new_page.assert_not_called()

    def test_memory_binding_is_bounded_reset_and_denied_without_native_access(self):
        from adapters.web.runner import memory_clipboard_binding
        first=memory_clipboard_binding('available');second=memory_clipboard_binding('available')
        first({},'write','Only first context')
        self.assertEqual(second({},'read'),'')
        with self.assertRaises(ValueError):first({},'write','x'*64001)
        self.assertEqual(first({},'read'),'Only first context')
        for mode in ('denied','unavailable'):
            binding=memory_clipboard_binding(mode)
            with self.subTest(mode=mode),self.assertRaises(ValueError):binding({},'write','Never OS data')
        with self.assertRaises(ValueError):first({},'delete','unsupported')


if __name__ == '__main__':
    unittest.main()
