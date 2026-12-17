#!/usr/bin/env python3
"""Exercise the real subprocess boundary with a local executable fixture, never a paid model."""

from __future__ import annotations

from dataclasses import replace
import json
import os
from pathlib import Path
import signal
import shlex
import sys
import tempfile
import time
import subprocess
import tomllib
import unittest
from unittest import mock
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from adapters.codex.executor import CodexExecutor, _read_protocol
from delivery.execution.port import ExecutionRequest
from delivery.execution.settings import ExecutionSettings, SettingsError, load_settings


STUB = r'''
import json, os, pathlib, re, subprocess, sys, time
argv = sys.argv[1:]
report = pathlib.Path(argv[argv.index("--output-last-message") + 1])
prompt = sys.stdin.read()
scenario = re.search(r"CASE:(\w+)", prompt).group(1)
(report.parent / "capture.json").write_text(json.dumps({"argv":argv,"cwd":os.getcwd(),"prompt":prompt,"env":dict(os.environ)}))
print(json.dumps({"type":"thread.started","thread_id":"fixture-thread"}),flush=True)
if scenario == "timeout":
    marker = str(report.parent / "survived-timeout")
    ready = str(report.parent / "descendant-ready.json")
    code = ("import json,os,signal,time,pathlib;signal.signal(signal.SIGTERM,signal.SIG_IGN);"
            "ready=pathlib.Path(" + repr(ready) + ");"
            "ready.with_suffix('.pending').write_text(json.dumps({'pid':os.getpid(),"
            "'ignores_term':signal.getsignal(signal.SIGTERM)==signal.SIG_IGN}));"
            "ready.with_suffix('.pending').replace(ready);time.sleep(0.8);pathlib.Path("
            + repr(marker) + ").write_text('still running')")
    subprocess.Popen([sys.executable,"-c",code])
    time.sleep(20)
if scenario == "bad_protocol": print("not-json",flush=True)
if scenario == "failed_event": print(json.dumps({"type":"turn.failed","error":{"message":"fixture"}}),flush=True)
if scenario != "missing_report":
    payload = {"status":"ready","summary":"fixture report"}
    if scenario == "bad_schema": payload["status"] = 99
    report.write_text("{" if scenario == "bad_json" else json.dumps(payload))
if scenario != "missing_turn": print(json.dumps({"type":"turn.completed","usage":{"input_tokens":1,"output_tokens":1}}),flush=True)
if scenario == "nonzero": sys.exit(9)
'''

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["status", "summary"],
    "properties": {"status": {"enum": ["ready"]}, "summary": {"type": "string"}},
}


class CodexExecutorTests(unittest.TestCase):
    def test_recovered_capacity_notice_requires_unique_final_turn_and_exact_report(self):
        events = [json.loads(line) for line in (ROOT / 'tools/fixtures/codex-recovered-capacity.jsonl').read_text().splitlines()]
        final = {'status': 'ready', 'summary': 'fixture report'}
        cases = {'recovered': (events, final, True),
                 'unknown_error': ([*events[:3], {'type': 'error', 'message': 'Unrecoverable service error'}, *events[3:]], final, False),
                 'terminal_failure': ([*events[:-1], {'type': 'turn.failed', 'error': {'message': 'failed'}}, events[-1]], final, False),
                 'missing_completion': (events[:-1], final, False),
                 'duplicate_completion': ([*events, events[-1]], final, False),
                 'reconnect_after_completion': ([*events, events[2]], final, False),
                 'report_mismatch': (events, {'status': 'ready', 'summary': 'different'}, False),
                 'missing_final_message': ([*events[:5], events[-1]], final, False),
                 'message_before_notice': ([*events[:2], events[-2], *events[2:5], events[-1]], final, False),
                 'unknown_reconnect_shape': ([*events[:2], {'type': 'error', 'message': 'Reconnecting... service failed'}, *events[3:]], final, False)}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); report = root / 'report.json'; stream = root / 'stdout.jsonl'
            for name, (items, payload, success) in cases.items():
                with self.subTest(case=name):
                    report.write_text(json.dumps(payload)); stream.write_text(''.join(json.dumps(item) + '\n' for item in items))
                    _, completed, failed = _read_protocol(stream, report)
                    self.assertEqual(completed and not failed, success)

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name).resolve()
        self.target = self.root / "target"
        self.target.mkdir()
        (self.target / ".git").mkdir()
        self.binary = self.root / "codex-fixture"
        self.binary.write_text("#!/bin/sh\n'''exec' " + shlex.quote(sys.executable) + ' "$0" "$@"\n' + "' '''\n" + STUB)
        self.binary.chmod(0o755)
        self.executor = CodexExecutor(str(self.binary))

    def tearDown(self):
        self.temporary.cleanup()

    def request(self, scenario="normal", **kwargs):
        return ExecutionRequest(role=kwargs.pop("role", "engineer"), prompt="CASE:" + scenario,
                                target=self.target, output_schema=SCHEMA,
                                output_dir=self.root / kwargs.pop("attempt", "attempt"),
                                **kwargs)

    def test_success_captures_fresh_context_logs_schema_and_report(self):
        request = self.request()
        result = self.executor.execute(request)
        self.assertEqual(result.status, "completed")
        self.assertEqual(result.thread_id, "fixture-thread")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.report, {"status": "ready", "summary": "fixture report"})
        capture = json.loads((request.output_dir / "capture.json").read_text())
        self.assertEqual(capture["cwd"], str(self.target))
        self.assertEqual(capture["argv"][0], "exec")
        self.assertEqual(capture["argv"][-1], "-")
        self.assertNotIn(request.prompt, capture["argv"])
        self.assertIn(request.prompt, capture["prompt"])
        self.assertIn("--ignore-user-config", capture["argv"])
        self.assertNotIn("resume", capture["argv"])
        self.assertNotIn("--dangerously-bypass-approvals-and-sandbox", capture["argv"])
        self.assertTrue(result.stdout_path.exists())
        self.assertTrue(result.stderr_path.exists())
        self.assertEqual(request.output_dir.stat().st_mode & 0o777, 0o700)
        self.assertEqual(result.stdout_path.stat().st_mode & 0o777, 0o600)
        process = json.loads((request.output_dir / "process.json").read_text())
        self.assertTrue(process["completed"])
        self.assertEqual(process["returncode"], 0)
        self.assertGreater(process["pid"], 0)
        self.assertIn("started_at", process)

    def test_each_role_has_enforced_sandbox_and_no_network_or_approval(self):
        for role, sandbox in [("product_lead", "read-only"), ("engineer", "workspace-write"), ("qa", "read-only")]:
            with self.subTest(role=role):
                request = self.request(role=role, attempt=role)
                self.assertEqual(self.executor.execute(request).status, "completed")
                argv = json.loads((request.output_dir / "capture.json").read_text())["argv"]
                self.assertEqual(argv[argv.index("--sandbox") + 1], sandbox)
                self.assertIn('approval_policy="never"', argv)
                self.assertIn("sandbox_workspace_write.network_access=false", argv)
                self.assertIn('web_search="disabled"', argv)
                self.assertIn("features.multi_agent=false", argv)

    def test_auth_location_preserved_but_tokens_and_agent_context_not_forwarded(self):
        with patch.dict(os.environ, {"CODEX_HOME": str(self.root / "login"),
                                     "OPENAI_API_KEY": "fixture-private-key", "GITHUB_TOKEN": "fixture-private-token",
                                     "CODEX_THREAD_ID": "parent-thread", "CUSTOM_PRIVATE": "private"}):
            request = self.request()
            self.executor.execute(request)
        environment = json.loads((request.output_dir / "capture.json").read_text())["env"]
        self.assertEqual(environment["CODEX_HOME"], str(self.root / "login"))
        for name in ("OPENAI_API_KEY", "GITHUB_TOKEN", "CODEX_THREAD_ID", "CUSTOM_PRIVATE"):
            self.assertNotIn(name, environment)

    def test_nonzero_exit_cannot_be_promoted_by_a_valid_report(self):
        result = self.executor.execute(self.request("nonzero"))
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.returncode, 9)
        self.assertIsNone(result.report)
        self.assertEqual(result.thread_id, "fixture-thread")

    def test_missing_malformed_or_wrong_schema_report_fails(self):
        for scenario in ("missing_report", "bad_json", "bad_schema"):
            with self.subTest(scenario=scenario):
                result = self.executor.execute(self.request(scenario, attempt=scenario))
                self.assertEqual(result.status, "failed")
                self.assertIsNone(result.report)

    def test_missing_or_failed_completion_protocol_fails(self):
        for scenario in ("bad_protocol", "missing_turn", "failed_event"):
            with self.subTest(scenario=scenario):
                result = self.executor.execute(self.request(scenario, attempt=scenario))
                self.assertEqual(result.status, "failed")

    def test_timeout_preserves_logs_and_kills_descendant(self):
        request = self.request("timeout", timeout_seconds=0.2)
        ready = request.output_dir / "descendant-ready.json"
        communicate = subprocess.Popen.communicate
        started = []

        def after_descendant_ready(process, input=None, timeout=None):
            # This test exercises timeout cleanup after execution has begun. Give
            # interpreter startup its own bounded readiness window rather than
            # charging it to the 0.2-second cleanup deadline. The production
            # adapter and the real communicate timeout are unchanged.
            started.append(process)
            process.stdin.write(input)
            process.stdin.close()
            process.stdin = None
            deadline = time.monotonic() + 5
            while not ready.is_file():
                self.assertIsNone(process.poll(), "Fixture exited before descendant readiness")
                self.assertLess(time.monotonic(), deadline, "Descendant did not become ready within 5 seconds")
                time.sleep(0.01)
            return communicate(process, timeout=timeout)

        try:
            with patch.object(subprocess.Popen, "communicate", after_descendant_ready):
                result = self.executor.execute(request)
            descendant = json.loads(ready.read_text())
            self.assertGreater(descendant["pid"], 0)
            self.assertTrue(descendant["ignores_term"], "Cleanup must exercise a child that ignores SIGTERM")
            self.assertEqual(result.status, "timed_out")
            self.assertEqual(result.thread_id, "fixture-thread")
            self.assertTrue(result.stdout_path.exists())
            self.assertIn('"thread_id": "fixture-thread"', result.stdout_path.read_text())
            process_record = json.loads((request.output_dir / "process.json").read_text())
            self.assertTrue(process_record["completed"])
            self.assertEqual(process_record["returncode"], result.returncode)
            time.sleep(0.9)
            self.assertFalse((request.output_dir / "survived-timeout").exists(),
                             "Timed-out descendant wrote the survived-timeout marker")
        finally:
            # Also reap/kill on readiness or assertion failures, so a broken
            # adapter cannot leave this deliberately resistant fixture running.
            for process in started:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait(timeout=2)

    def test_existing_attempt_is_not_reused_or_overwritten(self):
        request = self.request()
        self.assertEqual(self.executor.execute(request).status, "completed")
        original = (request.output_dir / "report.json").read_bytes()
        self.assertEqual(self.executor.execute(request).status, "blocked")
        self.assertEqual((request.output_dir / "report.json").read_bytes(), original)

    def test_inside_workspace_evidence_refused_except_protected_git_metadata(self):
        request = self.request()
        for directory in (self.target / "ordinary-attempt", self.target / ".delivery" / "attempt"):
            result = self.executor.execute(replace(request, output_dir=directory))
            self.assertEqual(result.status, "blocked")
            self.assertFalse(directory.exists())
        allowed = self.target / ".git" / "delivery-work" / "attempt"
        self.assertEqual(self.executor.execute(replace(request, output_dir=allowed)).status, "completed")

    def test_keyboard_interrupt_stops_process_and_records_exit(self):
        request = self.request()
        with patch("subprocess.Popen.communicate", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.executor.execute(request)
        process = json.loads((request.output_dir / "process.json").read_text())
        self.assertTrue(process["completed"])
        with self.assertRaises(ProcessLookupError):
            os.kill(process["pid"], 0)

    def test_invalid_role_schema_and_timeout_do_not_start_process(self):
        base = self.request()
        for request in (replace(base, role="release_admin"), replace(base, timeout_seconds=0),
                        replace(base, output_schema={"type": "nonsense"})):
            self.assertEqual(self.executor.execute(request).status, "blocked")
            self.assertFalse(request.output_dir.exists())

    def test_project_config_and_ancestor_hooks_require_review(self):
        runtime = self.target / ".codex"
        runtime.mkdir()
        for name in ("config.toml", "hooks.json"):
            fixture = runtime / name
            fixture.write_text("fixture")
            request = self.request()
            self.assertEqual(self.executor.execute(request).status, "blocked")
            nested = self.target / "nested"
            nested.mkdir(exist_ok=True)
            self.assertEqual(self.executor.execute(replace(request, target=nested)).status, "blocked")
            self.assertFalse(request.output_dir.exists())
            fixture.unlink()

    def test_missing_cli_is_blocked_with_durable_attempt(self):
        request = self.request()
        result = CodexExecutor(str(self.root / "missing-cli")).execute(request)
        self.assertEqual(result.status, "blocked")
        self.assertTrue(result.stderr_path.exists())
        self.assertIsNone(result.report)


    def _profile(self, value):
        path = self.root / 'execution.json'
        path.write_text(json.dumps(value))
        return path

    def _execute_profile(self, settings, attempt='attempt'):
        request = self.request(role='product_lead', attempt=attempt, timeout_seconds=5)
        result = CodexExecutor(str(self.binary), settings=settings).execute(request)
        self.assertEqual(result.status, 'completed', result.error)
        return request, json.loads((request.output_dir / 'capture.json').read_text())

    def test_default_preserves_file_login_and_filters_all_api_keys(self):
        settings = load_settings()
        self.assertEqual(settings.cli_flags(), [])
        self.assertEqual(settings.credential_environment(), {})
        self.assertEqual(settings.preflight()['credential'], 'codex-login')
        with mock.patch.dict(os.environ, {'OPENAI_API_KEY': 'private-openai', 'OPENROUTER_API_KEY': 'private-router'}):
            request, capture = self._execute_profile(settings)
        self.assertNotIn('OPENAI_API_KEY', capture['env'])
        self.assertNotIn('OPENROUTER_API_KEY', capture['env'])
        self.assertIn('--ignore-user-config', capture['argv'])
        self.assertIn('read-only', capture['argv'])

    def test_openrouter_routes_explicit_model_and_only_selected_key(self):
        settings = load_settings(self._profile({'schema_version': 1, 'provider': 'openrouter',
                                              'model': 'example/fixture-model:free', 'api_key_env': 'TEAM_API_KEY'}))
        with mock.patch.dict(os.environ, {'TEAM_API_KEY': 'private-selected-token',
                                         'OPENAI_API_KEY': 'unselected-openai-token', 'OPENROUTER_API_KEY': 'unselected-router-token'}):
            request, capture = self._execute_profile(settings)
        self.assertEqual(capture['env']['TEAM_API_KEY'], 'private-selected-token')
        self.assertNotIn('OPENAI_API_KEY', capture['env'])
        self.assertNotIn('OPENROUTER_API_KEY', capture['env'])
        argv = capture['argv']
        self.assertEqual(argv[argv.index('--model') + 1], settings.model)
        config = '\n'.join(argv[index + 1] for index, value in enumerate(argv) if value == '-c')
        parsed = tomllib.loads(config)
        route = parsed['model_providers']['delivery_openrouter']
        self.assertEqual(route['base_url'], 'https://openrouter.ai/api/v1')
        self.assertEqual(route['wire_api'], 'responses')
        self.assertEqual(route['env_key'], 'TEAM_API_KEY')
        self.assertFalse(route['requires_openai_auth'])
        self.assertFalse(route['supports_websockets'])
        self.assertEqual(parsed['approval_policy'], 'never')
        self.assertEqual(parsed['shell_environment_policy']['inherit'], 'core')
        for path in ('command.json', 'prompt.txt', 'report-schema.json', 'report.json'):
            self.assertNotIn('private-selected-token', (request.output_dir / path).read_text())
        self.assertNotIn('private-selected-token', repr(settings))
        self.assertNotIn('private-selected-token', json.dumps(settings.public_view()))

    def test_openai_key_mode_does_not_select_stored_chatgpt_auth(self):
        settings = ExecutionSettings(provider='openai-api', model='fixture-model')
        with mock.patch.dict(os.environ, {'OPENAI_API_KEY': 'fixture-api-key'}):
            _, capture = self._execute_profile(settings)
        config = '\n'.join(capture['argv'][i + 1] for i, value in enumerate(capture['argv']) if value == '-c')
        parsed = tomllib.loads(config)
        self.assertEqual(parsed['model_provider'], 'delivery_openai_api')
        route = parsed['model_providers']['delivery_openai_api']
        self.assertEqual(route['env_key'], 'OPENAI_API_KEY')
        self.assertEqual(route['base_url'], 'https://api.openai.com/v1')
        self.assertFalse(route['requires_openai_auth'])

    def test_missing_key_blocks_before_a_process_or_attempt_is_created(self):
        settings = ExecutionSettings(provider='openrouter', model='example/model', api_key_env='MISSING_API_KEY')
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertFalse(settings.preflight()['ready'])
            result = CodexExecutor(str(self.binary), settings=settings).execute(self.request())
        self.assertEqual(result.status, 'blocked')
        self.assertIn('MISSING_API_KEY', result.error)
        self.assertFalse(self.request().output_dir.exists())

    def test_check_runner_never_receives_selected_api_credentials(self):
        settings = ExecutionSettings(provider='openrouter', model='example/model')
        executor = CodexExecutor(str(self.binary), settings=settings)
        def fake_git(command, **kwargs):
            self.assertNotIn('OPENROUTER_API_KEY', kwargs['env'])
            self.assertNotIn('OPENAI_API_KEY', kwargs['env'])
            return mock.Mock(stdout=str(self.target / '.git') + '\n')
        with mock.patch.dict(os.environ, {'OPENROUTER_API_KEY': 'private-key'}), mock.patch(
                'adapters.codex.executor.subprocess.run', side_effect=fake_git):
            argv = executor.check_command(['python3', '-V'], self.target, self.root / 'guest-start')
        self.assertNotIn('private-key', repr(argv))
        self.assertFalse(any('model_provider' in part for part in argv))
        self.assertEqual(argv[1], 'sandbox')


class CheckCommandTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name).resolve()
        self.target = self.root / 'git "quoted" \\ path'
        subprocess.run(["git", "init", "-q", str(self.target)], check=True)
        self.executor = CodexExecutor("fixture-codex-never-launched")
        self.marker = self.root / "guest-started"

    def tearDown(self):
        self.temporary.cleanup()

    def profile(self, command):
        return tomllib.loads(command[command.index("-c") + 1])["permissions"]["delivery-checks"]

    def test_wraps_exact_argv_without_model_or_shell(self):
        original = ["python", "-c", 'print("literal ; $(not-a-shell)")']
        with patch.object(self.executor, "execute", side_effect=AssertionError("No model call")):
            command = self.executor.check_command(original, self.target, self.marker)
        self.assertEqual(command[:4], ["fixture-codex-never-launched", "sandbox", "--permission-profile", "delivery-checks"])
        guest = command[command.index("--") + 1:]
        self.assertEqual(guest[:2], [sys.executable, "-c"])
        self.assertEqual(guest[3], str(self.marker))
        self.assertEqual(guest[4:], original)
        self.assertIn("os.execvpe", guest[2])
        self.assertEqual(command[command.index("-C") + 1], str(self.target))
        self.assertNotIn("exec", command)
        self.assertEqual(original, ["python", "-c", 'print("literal ; $(not-a-shell)")'])

    def test_inline_profile_quotes_paths_and_protects_metadata_and_runtime_directories(self):
        for name in (".codex", ".agents", ".aws"):
            (self.target / name).mkdir()
        profile = self.profile(self.executor.check_command(["python", "--version"], self.target, self.marker))
        self.assertEqual(profile["extends"], ":workspace")
        self.assertEqual(profile["network"], {"enabled": False})
        for name in (".git", ".codex", ".agents", ".aws"):
            self.assertEqual(profile["filesystem"][str(self.target / name)], "read")
        self.assertTrue(all(value == "read" for value in profile["filesystem"].values()))

    def test_worktree_protects_git_pointer_and_common_repository_metadata(self):
        subprocess.run(["git", "-C", str(self.target), "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                        "commit", "--allow-empty", "-qm", "fixture"], check=True)
        worktree = self.root / "worktree"
        subprocess.run(["git", "-C", str(self.target), "worktree", "add", "--detach", "-q", str(worktree)], check=True)
        profile = self.profile(self.executor.check_command(["python", "--version"], worktree, self.marker))
        gitdir = subprocess.check_output(["git", "-C", str(worktree), "rev-parse", "--absolute-git-dir"], text=True).strip()
        for path in (worktree / ".git", self.target / ".git", Path(gitdir)):
            self.assertEqual(profile["filesystem"][str(path)], "read")

    def test_loopback_requires_managed_proxy_and_blocks_external_domains(self):
        command = self.executor.check_command(["python", "--version"], self.target, self.marker,
                                              network_mode="loopback")
        self.assertIn("network_proxy", command)
        profile = self.profile(command)
        network = profile["network"]
        self.assertTrue(network["enabled"])
        self.assertTrue(network["allow_local_binding"])
        self.assertEqual(network["domains"], {})
        self.assertNotIn("allowed_domains", network)
        self.assertEqual(profile["filesystem"][str(self.target / ".git")], "read")
        default = self.executor.check_command(["python", "--version"], self.target, self.marker)
        self.assertNotIn("network_proxy", default)
        self.assertFalse(self.profile(default)["network"]["enabled"])
        with self.assertRaises(ValueError):
            self.executor.check_command(["python", "--version"], self.target, self.marker,
                                         network_mode="unrestricted")

    def test_invalid_argv_or_untrusted_config_cannot_fall_back(self):
        for argv in ([], "echo bad", [""], ["python", "\0"]):
            with self.subTest(argv=argv), self.assertRaises(ValueError):
                self.executor.check_command(argv, self.target, self.marker)
        runtime = self.target / ".codex"
        runtime.mkdir()
        (runtime / "config.toml").write_text("fixture")
        with self.assertRaises(ValueError):
            self.executor.check_command(["python", "--version"], self.target, self.marker)

    def test_missing_git_metadata_does_not_run_unsandboxed(self):
        plain = self.root / "not-a-repo"
        plain.mkdir()
        with self.assertRaises(ValueError):
            self.executor.check_command(["python", "--version"], plain, self.marker)

    def test_guest_shim_marks_actual_start_and_executes_exact_argv(self):
        command = self.executor.check_command(
            [sys.executable, "-c", "import sys;print(sys.argv[1]);raise SystemExit(7)", "literal ; $(no-shell)"],
            self.target, self.marker,
        )
        guest = command[command.index("--") + 1:]
        result = subprocess.run(guest, text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 7)
        self.assertEqual(result.stdout.strip(), "literal ; $(no-shell)")
        self.assertEqual(self.marker.read_text(), "started")
        self.assertEqual(self.marker.stat().st_mode & 0o777, 0o600)

    def test_stale_start_marker_is_refused(self):
        self.marker.write_text("old")
        with self.assertRaises(ValueError):
            self.executor.check_command(["python", "--version"], self.target, self.marker)


if __name__ == "__main__":
    unittest.main()
