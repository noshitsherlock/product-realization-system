#!/usr/bin/env python3
"""Real local HTTP contracts with fixture roles; no model or human approval claim."""
from __future__ import annotations

import http.client
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from delivery.dashboard import DashboardServer, MAX_BODY, parse_projects
from delivery.work import Coordinator, WorkError
from delivery.project_setup import FactoryStore
from test_work_coordinator import FixtureExecutor
from delivery.host_verification import HostVerification


class DashboardTests(unittest.TestCase):
    def test_exact_local_commit_handoff_is_model_free_and_preserves_acceptance(self):
        state = self.start()
        state = self.work.approve(self.work.scope_digest(state), 'synthetic scope actor')
        self.work.accept(state['expected_fingerprint'], 'synthetic acceptance actor')
        original = self.work.state_path.read_bytes()
        calls = list(self.executor.calls)
        self.server.dashboard.executor_factory = None
        value = self.detail()['accepted_handoff']
        self.assertTrue(value['can_review'])
        self.assertEqual(value['status'], 'not_recorded')
        self.assertEqual(self.detail()['presentation']['guidance']['target'], 'handoff')
        review = {'action': 'review-commit', 'message': 'Accepted fixture version',
                  'author_name': 'Fixture Reviewer', 'author_email': 'fixture@example.test'}
        self.assertEqual(self.action(**dict(review, command=['unsafe']))[0], 409)
        path = '/api/projects/project-1/runs/feature-1/actions'
        self.assertEqual(self.request(path, review, origin=False)[0], 403)
        self.assertEqual(self.request(path, review, token=False)[0], 401)
        self.assertEqual(self.action(**review)[0], 202)
        self.assertEqual(self.wait_job()['status'], 'completed')
        proposal = self.detail()['accepted_handoff']['review']
        body = {'action': 'create-commit', 'candidate': proposal['candidate'], 'review_hash': proposal['review_hash'], 'actor': 'synthetic commit actor'}
        self.assertEqual(self.action(**body)[0], 202)
        self.assertEqual(self.wait_job()['status'], 'completed')
        handoff = self.detail()['accepted_handoff']
        self.assertEqual(handoff['status'], 'committed')
        self.assertIsNone(handoff['reason'])
        self.assertEqual(subprocess.check_output(['git', '-C', str(self.target), 'rev-parse', 'HEAD'], text=True).strip(), handoff['commit']['commit'])
        self.assertEqual(self.work.state_path.read_bytes(), original)
        self.assertEqual(self.executor.calls, calls)
        self.assertEqual(self.action(**body)[0], 202)
        self.assertEqual(self.wait_job()['status'], 'completed')
        self.assertEqual(self.detail()['accepted_handoff']['commit']['commit'], handoff['commit']['commit'])

    def test_task_discussion_uses_editable_draft_and_saves_without_planning(self):
        from test_task_discussions import ReplyFixture, FIELDS
        reply = ReplyFixture()
        self.server.dashboard.executor_factory = lambda target: reply
        path = '/api/projects/project-1/discussions'
        status, payload, _ = self.request(path, {})
        self.assertEqual(status, 201)
        value = payload['discussion']
        self.assertEqual(reply.calls, [])
        actions = f"{path}/{value['id']}/actions"
        body = {'action': 'send', 'revision': value['revision'], 'message': 'What could we build next?',
                'draft': dict(FIELDS, title='Operator-edited idea')}
        self.assertEqual(self.request(actions, dict(body, draft=dict(body['draft'], command='unsafe')))[0], 409)
        self.assertEqual(reply.calls, [])
        self.assertEqual(self.request(actions, body, origin=False)[0], 403)
        self.assertEqual(self.request(actions, body)[0], 202)
        self.assertEqual(self.wait_job()['status'], 'completed')
        self.assertEqual(reply.calls[0].role, 'product_lead')
        self.assertIn('Operator-edited idea', reply.calls[0].prompt)
        self.assertIn('not a saved task', reply.calls[0].prompt)
        value = self.request(f"{path}/{value['id']}")[1]['discussion']
        self.assertEqual(value['status'], 'ready')
        self.assertEqual(self.server.dashboard.task_store('project-1').list(), [])
        saved = self.request(actions, {'action': 'save-task', 'revision': value['revision'], 'fields': FIELDS})
        self.assertEqual(saved[0], 200)
        self.assertIsNone(saved[1]['task']['canonical_run_id'])
        again = self.request(actions, {'action': 'save-task', 'revision': value['revision'], 'fields': FIELDS})
        self.assertEqual(again[1]['task']['id'], saved[1]['task']['id'])
        self.assertEqual(len(reply.calls), 1)
        self.assertEqual(self.request('/discussions.js', token=False)[0], 200)

    def test_reviewed_guided_verification_and_receipt_continue_through_http(self):
        from test_host_verification import HELPER
        from test_work_coordinator import QA
        self.executor.overrides["qa"] = dict(QA, verdict="blocked", blockers=["Synthetic native evidence missing"])
        state = self.start()
        self.work.approve(self.work.scope_digest(state), "fixture-operator")
        host = HostVerification(self.work)
        helper = self.target.parent / "verification-helper.py"
        helper.write_text(HELPER)
        recipe = host.register({"schema_version": 1, "id": "fixture-http-v1", "title": "Guided synthetic verification",
                                "description": "Observe a disposable fixture action, not real desktop verification.",
                                "effects": ["Write local synthetic evidence"], "checks": [{"id": "native-case", "title": "Synthetic observation"}],
                                "argv": [sys.executable, "{recipe_root}/helper.py", "{output}", "guided"],
                                "files": [{"source": str(helper), "path": "helper.py"}], "timeout_seconds": 10}, "fixture-only")
        self.assertEqual(self.detail()["verification_task"]["status"], "review")
        self.assertEqual(self.detail()['presentation']['guidance']['action'], 'Run verification')
        self.assertEqual(self.detail()["verification_task"]["actor_suggestion"], "fixture-operator")
        body = {"action": "verify", "recipe_hash": recipe["recipe_hash"], "candidate": recipe["candidate"], "actor": "fixture-only"}
        self.assertEqual(self.action(**dict(body, argv=["unsafe"]))[0], 409)
        self.assertEqual(self.request("/api/projects/project-1/runs/feature-1/actions", body, token=False)[0], 401)
        self.assertEqual(self.request("/api/projects/project-1/runs/feature-1/actions", body, origin=False)[0], 403)
        self.assertEqual(self.action(**body)[0], 202)
        self.assertEqual(self.action(**body)[0], 409)
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            task = self.detail()["verification_task"]
            if task.get("can_capture"):
                break
            time.sleep(.02)
        self.assertTrue(task["can_capture"])
        self.assertEqual(self.detail()['presentation']['guidance']['owner'], 'You')
        self.assertEqual(self.detail()['presentation']['guidance']['target'], 'host')
        self.assertEqual(self.detail()["activity"]["current"]["label"], "Inspect fixture")
        self.assertEqual(self.detail()["verification"]["qa"]["status"], "blocked")
        self.assertEqual(self.executor.calls, ["product_lead", "engineer", "qa"])
        control = {"action": "verification-step", "attempt_id": task["attempt_id"], "step": "wrong", "operation": "capture"}
        self.assertEqual(self.action(**control)[0], 409)
        control["step"] = "inspect"
        self.assertEqual(self.action(**control)[0], 202)
        completed = self.wait_job()
        self.assertEqual(completed["status"], "completed", completed)
        task = self.detail()["verification_task"]
        self.assertTrue(task["can_continue"])
        self.assertEqual(self.detail()['presentation']['guidance']['action'], 'Continue to QA')
        self.assertEqual(self.executor.calls, ["product_lead", "engineer", "qa"])
        self.assertEqual(self.action(action="resume", unblock_reason="Pretend it is resolved")[0], 409)
        self.assertEqual(self.action(action="continue-verified", receipt_hash="stale")[0], 409)
        self.executor.overrides.pop("qa")
        self.assertEqual(self.action(action="continue-verified", receipt_hash=task["receipt_hash"])[0], 202)
        self.assertEqual(self.wait_job()["status"], "completed")
        final = self.detail()
        self.assertEqual(final["status"], "awaiting_acceptance")
        self.assertEqual(final['presentation']['guidance']['target'], 'review')
        self.assertEqual(final["verification_task"]["status"], "continued")
        self.assertEqual(self.executor.calls, ["product_lead", "engineer", "qa", "qa"])
        self.assertFalse(final["verification_task"]["can_continue"])

    def test_cli_started_verification_can_be_observed_and_captured_from_dashboard(self):
        from test_host_verification import HELPER
        from test_work_coordinator import QA
        self.executor.overrides["qa"] = dict(QA, verdict="blocked", blockers=["Synthetic evidence missing"])
        state = self.start()
        self.work.approve(self.work.scope_digest(state), "fixture-only")
        helper = self.target.parent / "cli-helper.py"
        helper.write_text(HELPER)
        recipe = HostVerification(self.work).register({"schema_version": 1, "id": "cross-client-fixture-v1",
                        "title": "Synthetic cross-client verification", "description": "A disposable fixture process.",
                        "effects": ["Write synthetic local evidence"], "checks": [{"id": "native-case", "title": "Synthetic observation"}],
                        "argv": [sys.executable, "{recipe_root}/helper.py", "{output}", "guided"],
                        "files": [{"source": str(helper), "path": "helper.py"}], "timeout_seconds": 10}, "fixture-only")
        process = subprocess.Popen([sys.executable, str(ROOT / "bin/delivery"), "work", "verify", "--target", str(self.target),
                                    "--id", "feature-1", "--recipe-hash", recipe["recipe_hash"], "--candidate", recipe["candidate"],
                                    "--actor", "fixture-only"], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        def cleanup():
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=2)
        self.addCleanup(cleanup)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            task = self.detail()["verification_task"]
            if task.get("can_capture"):
                break
            time.sleep(.03)
        self.assertTrue(task["can_capture"], task)
        self.assertEqual(task["status"], "running")
        self.assertIsNone(self.server.dashboard.job())
        self.assertEqual(self.detail()["verification"]["qa"]["status"], "blocked")
        self.assertEqual(self.action(action="verification-step", attempt_id=task["attempt_id"], step="inspect", operation="capture")[0], 202)
        output, error = process.communicate(timeout=5)
        self.assertEqual(process.returncode, 0, error)
        self.assertEqual(json.loads(output)["status"], "passed")
        self.assertTrue(self.detail()["verification_task"]["can_continue"])
        self.assertEqual(self.executor.calls, ["product_lead", "engineer", "qa"])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.target = (Path(self.temporary.name) / "product").resolve()
        self.target.mkdir()
        subprocess.run(["git", "init", "-q", str(self.target)], check=True)
        (self.target / "README.md").write_text("Original source\n")
        self.executor = FixtureExecutor(self.target)
        self.work = Coordinator(self.target, "feature-1", self.executor)
        self.checks = [[sys.executable, "-c", "from pathlib import Path; assert Path('feature.txt').read_text() == 'implemented'; print('actual local check')"]]
        self.server = DashboardServer({"Fixture project": self.target}, port=0, executor_factory=lambda target: self.executor)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        self.thread.start()
        self.addCleanup(self.close_server)

    def test_task_http_save_profile_plan_and_history(self):
        prefix = "/api/projects/project-1"
        fields = {"title": "HTTP fixture task", "problem": "Need a next action", "outcome": "Show a clear task"}
        status, body, _ = self.request(prefix + "/tasks", fields)
        self.assertEqual(status, 201)
        task = body["task"]
        self.assertEqual(self.executor.calls, [])
        status, board, _ = self.request(prefix + "/tasks")
        self.assertEqual(status, 200)
        self.assertEqual(board["tasks"][0]["id"], task["id"])
        self.assertEqual(board["tasks"][0]["section"], "up_next")
        self.assertEqual(self.request(prefix + "/tasks", fields, token=False)[0], 401)
        self.assertEqual(self.request(prefix + "/tasks", fields, headers={"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.request(prefix + "/tasks/" + task["id"] + "/actions",
                                      {"action": "plan", "revision": 1, "profile_hash": "missing"})[0], 409)
        state = self.start()
        state = self.work.approve(self.work.scope_digest(state), "fixture-operator")
        self.work.accept(state["expected_fingerprint"], "fixture-operator")
        before = list(self.executor.calls)
        status, profile_body, _ = self.request(prefix + "/profile/actions", {"action": "propose", "run_id": "feature-1"})
        self.assertEqual(status, 200)
        profile = profile_body["profile"]
        self.assertIsNone(profile["approval"])
        self.assertEqual(self.executor.calls, before)
        status, _, _ = self.request(prefix + "/profile/actions", {"action": "approve", "profile_hash": profile["profile_hash"], "actor": "fixture-operator"})
        self.assertEqual(status, 200)
        status, job, _ = self.request(prefix + "/tasks/" + task["id"] + "/actions",
                                     {"action": "plan", "revision": 1, "profile_hash": profile["profile_hash"]})
        self.assertEqual(status, 202)
        self.server.dashboard._future.result(timeout=5)
        status, detail, _ = self.request(prefix + "/tasks/" + task["id"])
        self.assertEqual(detail["task"]["next_action"], "Review scope")
        self.assertEqual(self.executor.calls[len(before):], ["product_lead"])
        self.assertEqual(self.request(prefix + "/tasks/" + task["id"] + "/actions",
                                      {"action": "plan", "revision": 1, "profile_hash": profile["profile_hash"]})[0], 409)
        status, history, _ = self.request(prefix + "/tasks", dict(fields, title="Completed fixture"))
        status, linked, _ = self.request(prefix + "/tasks/" + history["task"]["id"] + "/actions",
                                        {"action": "link-history", "revision": 1, "run_ids": ["feature-1"], "canonical_run_id": "feature-1"})
        self.assertEqual(status, 200)
        self.assertEqual(linked["task"]["section"], "done")
        _, board, _ = self.request(prefix + "/tasks")
        self.assertEqual(board["unlinked_runs"], [])

    def test_run_activity_reads_growing_logs_without_dispatch_or_private_artifacts(self):
        self.start()
        before = self.executor.calls.copy()
        directory = self.work.directory / "attempts/01-product_lead"
        stream = directory / "stdout.jsonl"
        event = {"type": "item.started", "item": {"id": "command-1", "type": "command_execution",
                 "command": "rg --files src", "status": "in_progress", "aggregated_output": ""}}
        stream.write_text(json.dumps(event) + "\n")
        (directory / "prompt.txt").write_text("PRIVATE_PROMPT_SENTINEL")
        (directory / "stderr.txt").write_text("PRIVATE_AGENT_STDERR_SENTINEL")
        run = self.detail()
        self.assertEqual(run["activity"]["items"][0]["command"], "rg --files src")
        self.assertFalse(run["activity"]["current"]["live"])
        event["type"] = "item.completed"
        event["item"].update(status="completed", exit_code=0, aggregated_output="src/main.rs")
        with stream.open("a") as output:
            output.write(json.dumps(event) + "\n" + '{"type":"item.completed"')
        run = self.detail()
        self.assertEqual(run["activity"]["items"][0]["output"], "src/main.rs")
        self.assertEqual(run["activity"]["items"][0]["status"], "completed")
        for sentinel in ("PRIVATE_PROMPT_SENTINEL", "PRIVATE_AGENT_STDERR_SENTINEL"):
            self.assertNotIn(sentinel, json.dumps(run))
        status, payload, _ = self.request("/api/projects/project-1/runs")
        self.assertEqual(status, 200)
        self.assertNotIn("activity", payload["runs"][0])
        self.assertEqual(self.executor.calls, before)
        stream.unlink()
        outside = self.target / "outside-log"
        outside.write_text(json.dumps(event) + "\n")
        stream.symlink_to(outside)
        self.assertEqual(self.detail()["activity"]["items"], [])
        self.assertEqual(self.request("/api/projects/project-1/runs/feature-1", token=False)[0], 401)

    def test_readable_project_overview_and_canonical_verification_are_read_only(self):
        fields = {'title': 'Human task title', 'problem': 'A clear operator problem', 'outcome': 'A desired improvement'}
        status, body, _ = self.request('/api/projects/project-1/tasks', fields)
        self.assertEqual(status, 201)
        task = body['task']
        state = self.start()
        state = self.work.approve(self.work.scope_digest(state), 'fixture-only')
        self.work.accept(state['expected_fingerprint'], 'fixture-only')
        status, _, _ = self.request('/api/projects/project-1/tasks/' + task['id'] + '/actions',
                                    {'action': 'link-history', 'revision': 1, 'run_ids': ['feature-1'], 'canonical_run_id': 'feature-1'})
        self.assertEqual(status, 200)
        before = self.work.state_path.read_bytes()
        calls = self.executor.calls.copy()
        with mock.patch('delivery.dashboard.project_activity', side_effect=AssertionError('Board reads must not load activity logs')):
            status, board, _ = self.request('/api/projects/project-1/tasks')
        self.assertEqual(status, 200)
        self.assertEqual([group['label'] for group in board['overview']['groups']], ['Needs you', 'Working now', 'Up next', 'Completed'])
        completed = board['overview']['groups'][3]['items']
        self.assertEqual(completed[0]['title'], 'Human task title')
        self.assertIn('1 of 1 project checks passed', completed[0]['verification_summary'])
        self.assertEqual(board['tasks'][0]['section'], 'done')
        status, detail, _ = self.request('/api/projects/project-1/runs/feature-1')
        self.assertEqual(status, 200)
        self.assertEqual(detail['run']['title'], 'Human task title')
        self.assertTrue(detail['run']['presentation']['is_canonical'])
        self.assertEqual(detail['run']['verification']['qa']['status'], 'passed')
        self.assertIn('feature.txt', detail['run']['verification']['changes']['files'])
        status, saved, _ = self.request('/api/projects/project-1/tasks/' + task['id'])
        self.assertEqual(status, 200)
        self.assertEqual(saved['task']['presentation']['section'], 'done')
        self.assertEqual(self.work.state_path.read_bytes(), before)
        self.assertEqual(self.executor.calls, calls)
        invalid = self.work.root / 'unreadable-history'
        invalid.mkdir()
        (invalid / 'state.json').write_text('{invalid')
        status, board, _ = self.request('/api/projects/project-1/tasks')
        self.assertEqual(status, 200)
        unresolved = board['overview']['groups'][0]['items']
        self.assertIn('unreadable-history', [item['id'] for item in unresolved])

    def close_server(self):
        self.server.shutdown()
        self.thread.join(timeout=2)
        self.server.server_close()

    def start(self, **limits):
        return self.work.create("Build synthetic fixture feature", self.checks, **limits)

    def request(self, path="/api/projects", body=None, *, token=True, origin=True, headers=None, method=None):
        request_headers = {}
        if token:
            request_headers["X-Delivery-Token"] = self.server.token if token is True else token
        if body is not None:
            request_headers["Content-Type"] = "application/json"
            if origin:
                request_headers["Origin"] = self.server.origin
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
        request_headers.update(headers or {})
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        try:
            connection.request(method or ("POST" if body is not None else "GET"), path, body=body, headers=request_headers)
            response = connection.getresponse()
            data = response.read()
            content_type = response.getheader("Content-Type", "")
            payload = json.loads(data) if content_type.startswith("application/json") else data.decode()
            return response.status, payload, dict(response.getheaders())
        finally:
            connection.close()

    def action(self, **body):
        return self.request("/api/projects/project-1/runs/feature-1/actions", body)[0:2]

    def detail(self):
        status, payload, _ = self.request("/api/projects/project-1/runs/feature-1")
        self.assertEqual(status, 200, payload)
        return payload["run"]

    def wait_job(self):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            status, payload, _ = self.request("/api/job")
            self.assertEqual(status, 200)
            if payload["job"] and payload["job"]["status"] != "running":
                return payload["job"]
            time.sleep(0.01)
        self.fail("Dashboard fixture job did not finish within five seconds")

    def test_explicit_registry_and_empty_project_have_no_discovery_or_execution(self):
        status, payload, _ = self.request()
        self.assertEqual(status, 200)
        self.assertEqual(payload["projects"], [{"id": "project-1", "label": "Fixture project", "path": str(self.target)}])
        status, payload, _ = self.request("/api/projects/project-1/runs")
        self.assertEqual(status, 200)
        self.assertEqual(payload, {"runs": []})
        self.assertEqual(self.executor.calls, [])
        self.assertEqual(parse_projects([f"Fixture={self.target}"]), {"Fixture": self.target})
        for values in (["No equals"], ["Relative=relative/path"], [f"Same={self.target}", f"Same={self.target}"]):
            with self.assertRaises(WorkError):
                parse_projects(values)
        with self.assertRaises(WorkError):
            DashboardServer({"One": self.target, "Two": self.target}, port=0)

    def test_api_capability_origin_host_and_body_guards(self):
        self.start()
        self.assertEqual(self.request(token=False)[0], 401)
        self.assertEqual(self.request(token="incorrect")[0], 401)
        self.assertEqual(self.request(headers={"Host": "attacker.invalid"})[0], 403)
        self.assertEqual(self.request(headers={"Origin": "https://attacker.invalid"})[0], 403)
        self.assertEqual(self.request("/api/projects?token=" + self.server.token)[0], 400)
        self.assertEqual(self.request(method="OPTIONS")[0], 403)
        self.assertEqual(self.request("/api/projects/project-1/runs/feature-1/actions", {"action": "resume"}, origin=False)[0], 403)
        self.assertEqual(self.request("/api/projects/project-1/runs/feature-1/actions", {"action": "resume"}, headers={"Origin": "null"})[0], 403)
        self.assertEqual(self.request("/api/projects/project-1/runs/feature-1/actions", b"{}", headers={"Content-Type": "text/plain"})[0], 409)
        self.assertEqual(self.request("/api/projects/project-1/runs/feature-1/actions", b"not JSON")[0], 409)
        self.assertEqual(self.request("/api/projects/project-1/runs/feature-1/actions", ["resume"])[0], 409)
        self.assertEqual(self.request("/api/projects/project-1/runs/feature-1/actions", b"x" * (MAX_BODY + 1))[0], 409)
        self.assertEqual(self.action(action="recover", reason="no")[0], 409)
        self.assertEqual(self.action(action="approve", scope_hash="wrong", actor="fixture", argv=["touch", "bad"])[0], 409)
        self.assertEqual(self.executor.calls, ["product_lead"])
        status, _, headers = self.request()
        self.assertEqual(status, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertNotIn("Access-Control-Allow-Origin", headers)

    def test_startup_runtime_snapshot_is_read_only_and_dispatch_rechecks_current_runtime(self):
        from delivery.execution.settings import ExecutionSettings
        class RuntimeFixture(FixtureExecutor):
            def __init__(self,target):
                super().__init__(target);self.ready=False;self.probes=[];self.settings=ExecutionSettings(provider='claude-login')
            def execution_binding(self):return self.settings.binding_view()
            def preflight(self,*,checks_only=False):
                self.probes.append(checks_only)
                return {'ready':self.ready,'code':'ready' if self.ready else 'admin_incompatible',
                        'message':'Fixture runtime ready.' if self.ready else 'A required organization integration is incompatible with confinement.',
                        'remediation':'' if self.ready else 'Review the factory boundary with your administrator.','model_verified':False}
        self.executor=RuntimeFixture(self.target)
        self.server.dashboard.execution_info=dict(provider='claude-login',harness='claude-code',runtime=dict(
            status='blocked',account_type='team',auth='ready',confinement='failed',code='admin_incompatible',
            message='A required organization integration is incompatible with confinement.',
            remediation='Ask your administrator to review the factory boundary; restart after changes.',model_verified=False))
        for _ in range(3):
            status,view,_=self.request('/api/factory');self.assertEqual(status,200);self.assertEqual(view['execution']['runtime']['account_type'],'team')
        self.assertEqual(self.executor.calls,[]);self.assertEqual(self.executor.probes,[])
        coordinator=self.server.dashboard.coordinator('project-1','feature-1',execute=True)
        self.assertFalse(coordinator.directory.exists())
        state=coordinator.create('Fixture readiness check',self.checks)
        self.assertEqual(state['blocked_kind'],'execution_readiness');self.assertEqual(state['attempts'],[]);self.assertEqual(self.executor.calls,[])
        self.executor.ready=True
        status,body=self.action(action='resume');self.assertEqual(status,202,body);self.assertEqual(self.wait_job()['status'],'completed')
        self.assertEqual(self.detail()['status'],'awaiting_scope');self.assertEqual(self.executor.calls,['product_lead'])
        # GET remains an honest startup snapshot; only dispatch established new readiness.
        self.assertEqual(self.request('/api/factory')[1]['execution']['runtime']['status'],'blocked')

    def test_curated_scope_projection_excludes_raw_private_data(self):
        state = self.start()
        state["events"].append({"event": "fixture.private", "detail": {"raw": "PRIVATE-OPERATIONAL-SENTINEL"}})
        self.work.state_path.write_text(json.dumps(state))
        (self.work.directory / "private-log.txt").write_text("PRIVATE-OPERATIONAL-SENTINEL")
        detail = self.detail()
        self.assertEqual(detail["actions"], ["approve", "revise-scope"])
        self.assertEqual(len(detail["scope"]["scope_hash"]), 64)
        self.assertEqual(detail["checks"]["argv"], self.checks)
        self.assertEqual(detail["budgets"]["consumed"], {"max_invocations": 1, "fix_limit": 0})
        self.assertNotIn("PRIVATE-OPERATIONAL-SENTINEL", json.dumps(detail))
        self.assertNotIn("stdout_path", json.dumps(detail))
        for path in ("/.git/delivery-work/feature-1/private-log.txt", "/api/projects/project-1/runs/../../private-log.txt", "/api/projects/project-1/runs/%2e%2e", "/api/projects/not-registered/runs"):
            self.assertNotEqual(self.request(path)[0], 200)
        status, html, _ = self.request("/", token=False)
        self.assertEqual(status, 200)
        self.assertIn('<h2 id="queue-title">Tasks</h2>', html)
        self.assertIn('id="project-overview"', html)
        self.assertNotIn(self.server.token, html)

    def test_actual_approval_checks_qa_and_exact_candidate_acceptance(self):
        self.start()
        detail = self.detail()
        self.assertEqual(self.action(action="approve", scope_hash="wrong", actor="fixture")[0], 202)
        self.assertEqual(self.wait_job()["status"], "failed")
        self.assertEqual(self.executor.calls, ["product_lead"])
        self.assertEqual(self.action(action="approve", scope_hash=detail["scope"]["scope_hash"], actor="fixture-operator")[0], 202)
        self.assertEqual(self.wait_job()["status"], "completed")
        detail = self.detail()
        self.assertEqual(detail["status"], "awaiting_acceptance")
        self.assertEqual(detail["actions"], ["accept"])
        self.assertEqual(self.executor.calls, ["product_lead", "engineer", "qa"])
        self.assertEqual(detail["handoff"]["checks"][0]["returncode"], 0)
        self.assertEqual(self.action(action="accept", candidate="stale", actor="fixture-operator")[0], 202)
        self.assertEqual(self.wait_job()["status"], "failed")
        self.assertEqual(self.action(action="accept", candidate=detail["candidate"], actor="fixture-operator")[0], 202)
        self.assertEqual(self.wait_job()["status"], "completed")
        self.assertEqual(self.detail()["status"], "accepted")
        self.assertEqual(self.action(action="resume")[0], 409)

    def test_planning_and_completed_work_use_current_report_summaries(self):
        state = self.start()
        planning_summary = state["proposal"]["summary"]
        self.assertEqual(self.detail()["summary"], planning_summary)
        state = self.work.approve(self.work.scope_digest(state), "fixture-operator")
        qa_summary = state["reports"]["qa"]["summary"]
        self.assertNotEqual(qa_summary, planning_summary)
        self.assertEqual(self.detail()["summary"], qa_summary)
        state = self.work.accept(state["expected_fingerprint"], "fixture-operator")
        self.assertEqual(self.detail()["summary"], qa_summary)
        status, payload, _ = self.request("/api/projects/project-1/runs")
        self.assertEqual(status, 200)
        self.assertEqual(payload["runs"][0]["summary"], qa_summary)
        state["reports"].pop("qa")
        self.work.state_path.write_text(json.dumps(state))
        self.assertEqual(self.detail()["summary"], state["reports"]["engineer"]["summary"])
        state["reports"].pop("engineer")
        self.work.state_path.write_text(json.dumps(state))
        self.assertEqual(self.detail()["summary"], "Human acceptance is recorded for this candidate.")
        self.assertNotEqual(self.detail()["summary"], planning_summary)

    def test_worker_keeps_reads_responsive_and_refuses_parallel_work(self):
        self.start()
        entered = threading.Event()
        release = threading.Event()
        self.addCleanup(release.set)
        def block(request):
            if request.role == "engineer":
                entered.set()
                if not release.wait(5):
                    raise RuntimeError("Test did not release fixture engineer")
        self.executor.on_role = block
        detail = self.detail()
        self.assertEqual(self.action(action="approve", scope_hash=detail["scope"]["scope_hash"], actor="fixture")[0], 202)
        self.assertTrue(entered.wait(2))
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.request("/api/job")[1]["job"]["status"], "running")
        self.assertFalse(release.is_set())
        self.assertEqual(self.action(action="approve", scope_hash=detail["scope"]["scope_hash"], actor="fixture")[0], 409)
        self.assertEqual(self.executor.calls, ["product_lead", "engineer"])
        release.set()
        self.assertEqual(self.wait_job()["status"], "completed")

    def test_extension_preparation_approval_and_resume_use_cumulative_authority(self):
        state = self.start(max_invocations=2)
        state = self.work.approve(self.work.scope_digest(state), "fixture-scope")
        self.assertEqual(state["blocked_kind"], "limit")
        checks_before = state["check_results"].copy()
        self.assertEqual(self.detail()["actions"], ["extend"])
        self.assertEqual(self.action(action="extend", max_invocations=3, fix_limit=2, reason="One pending QA invocation")[0], 202)
        self.assertEqual(self.wait_job()["status"], "completed")
        detail = self.detail()
        self.assertEqual(detail["actions"], ["approve-extension"])
        self.assertEqual(detail["budgets"]["effective"]["max_invocations"], 2)
        self.assertEqual(self.executor.calls, ["product_lead", "engineer"])
        self.assertEqual(self.action(action="approve-extension", extension_hash=detail["extension"]["extension_hash"], actor="fixture-operator")[0], 202)
        self.assertEqual(self.wait_job()["status"], "completed")
        detail = self.detail()
        self.assertEqual(detail["budgets"]["effective"]["max_invocations"], 3)
        self.assertEqual(detail["budgets"]["original"]["max_invocations"], 2)
        self.assertEqual(self.executor.calls, ["product_lead", "engineer"])
        self.assertEqual(self.action(action="resume")[0], 202)
        self.assertEqual(self.wait_job()["status"], "completed")
        self.assertEqual(self.executor.calls, ["product_lead", "engineer", "qa"])
        self.assertEqual(self.work.load()["check_results"], checks_before)

    def test_source_drift_and_edited_review_artifact_cannot_be_approved(self):
        self.start()
        detail = self.detail()
        (self.target / "README.md").write_text("Outside source change")
        self.assertEqual(self.action(action="approve", scope_hash=detail["scope"]["scope_hash"], actor="fixture")[0], 202)
        self.assertEqual(self.wait_job()["status"], "failed")
        self.assertEqual(self.executor.calls, ["product_lead"])
        (self.work.directory / "scope.md").write_text("Edited artifact")
        self.assertEqual(self.request("/api/projects/project-1/runs/feature-1")[0], 409)

    def test_unsafe_or_symlinked_metadata_is_unavailable(self):
        self.start()
        outside = Path(self.temporary.name) / "outside.txt"
        outside.write_text("PRIVATE-OUTSIDE-SENTINEL")
        scope = self.work.directory / "scope.md"
        original = scope.read_bytes()
        scope.unlink()
        scope.symlink_to(outside)
        status, payload, _ = self.request("/api/projects/project-1/runs/feature-1")
        self.assertEqual(status, 409)
        self.assertNotIn("PRIVATE-OUTSIDE-SENTINEL", json.dumps(payload))
        scope.unlink(); scope.write_bytes(original)
        state = self.work.state_path.read_bytes()
        self.work.state_path.unlink(); self.work.state_path.symlink_to(outside)
        status, payload, _ = self.request("/api/projects/project-1/runs")
        self.assertEqual(status, 200)
        self.assertEqual(payload["runs"][0]["status"], "unavailable")
        self.work.state_path.unlink(); self.work.state_path.write_bytes(state)
        self.work.directory.rename(self.work.directory.with_name("original"))
        self.work.directory.symlink_to(self.work.directory.with_name("original"), target_is_directory=True)
        status, payload, _ = self.request("/api/projects/project-1/runs")
        self.assertEqual(status, 200)
        self.assertTrue(any(run["id"] == "feature-1" and run["status"] == "unavailable" for run in payload["runs"]))

    def test_restart_has_new_session_and_never_replays_work(self):
        self.start()
        calls_before = self.executor.calls.copy()
        other = DashboardServer({"Fixture project": self.target}, port=0, executor_factory=lambda target: self.executor)
        try:
            self.assertNotEqual(other.token, self.server.token)
            self.assertIsNone(other.dashboard.job())
            self.assertEqual(other.dashboard.runs("project-1")[0]["status"], "awaiting_scope")
            self.assertEqual(self.executor.calls, calls_before)
            self.assertEqual(other.server_address[0], "127.0.0.1")
            self.assertNotIn("?", other.launch_url)
            self.assertIn("#token=", other.launch_url)
        finally:
            other.server_close()

    def test_cli_registry_options_do_not_allow_external_bind(self):
        from delivery.cli import build_parser
        parser = build_parser()
        args = parser.parse_args(["dashboard", "--project", f"Fixture={self.target}", "--port", "0"])
        self.assertEqual(args.project, [f"Fixture={self.target}"])
        self.assertEqual(args.port, 0)
        with mock.patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit):
            parser.parse_args(["dashboard", "--host", "0.0.0.0"])


class IntakeHTTPTests(unittest.TestCase):
    """Actual HTTP/filesystem flow with fixture role reports, never paid models."""

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name).resolve()
        self.workspace = self.base / "workspace"
        self.workspace.mkdir()
        self.store = FactoryStore(self.base / "operator", self.workspace)
        self.executors = {}
        self.factory_override = None
        self.start_server()
        self.addCleanup(self.close_server)

    def executor(self, target):
        if target in self.executors:
            return self.executors[target]
        value = self.factory_override(target) if self.factory_override else FixtureExecutor(target)
        self.executors[target] = value
        return value

    def start_server(self):
        self.server = DashboardServer({}, port=0, executor_factory=self.executor, factory_store=self.store)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        self.thread.start()

    def close_server(self):
        self.server.shutdown()
        self.thread.join(timeout=2)
        self.server.server_close()

    def request(self, path, body=None, headers=None):
        request_headers = {"X-Delivery-Token": self.server.token}
        if body is not None:
            request_headers.update({"Content-Type": "application/json", "Origin": self.server.origin})
        request_headers.update(headers or {})
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        try:
            connection.request("POST" if body is not None else "GET", path,
                               json.dumps(body).encode() if body is not None else None, request_headers)
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def test_requirements_are_explicit_model_free_and_share_worker(self):
        from test_starter_profiles import FIELDS, probe
        status, payload = self.request('/api/intakes', FIELDS | {'starter_id': 'react-ts-v1'})
        self.assertEqual(status, 201)
        intake_id = payload['intake']['id']
        path = f'/api/intakes/{intake_id}/actions'
        entered, release = threading.Event(), threading.Event()
        def local_probe(starter_id):
            self.assertEqual(starter_id, 'react-ts-v1')
            entered.set()
            self.assertTrue(release.wait(3))
            return probe()
        self.server.dashboard.executor_factory = None
        with mock.patch('delivery.project_prerequisites.check_prerequisites', side_effect=local_probe) as check:
            self.request('/api/factory')
            self.request('/api/intakes')
            self.request(f'/api/intakes/{intake_id}')
            check.assert_not_called()
            self.assertEqual(self.request(path, {'action': 'check-prerequisites', 'command': ['unsafe']})[0], 409)
            self.assertEqual(self.request(path, {'action': 'check-prerequisites'}, {'Origin': 'http://example.com'})[0], 403)
            self.assertEqual(self.request(path, {'action': 'check-prerequisites'}, {'X-Delivery-Token': 'wrong'})[0], 401)
            self.assertEqual(self.request(path, {'action': 'check-prerequisites'})[0], 202)
            try:
                self.assertTrue(entered.wait(2))
                self.assertEqual(self.request(path, {'action': 'check-prerequisites'})[0], 409)
                self.assertEqual(self.request('/api/job')[1]['job']['action'], 'check-prerequisites')
            finally:
                release.set()
            self.assertEqual(self.wait_job()['status'], 'completed')
            check.assert_called_once()
        value = self.request(f'/api/intakes/{intake_id}')[1]['intake']
        self.assertTrue(value['prerequisites']['ready'])
        self.assertEqual(list(self.workspace.iterdir()), [])
        self.assertEqual(self.executors, {})

    def saved_review(self):
        fields = {"name": "Browser fixture", "slug": "browser-fixture", "problem": "Synthetic testing problem",
                  "users": "Fixture users", "feature": "A bounded test feature"}
        status, payload = self.request("/api/intakes", fields)
        self.assertEqual(status, 201, payload)
        intake_id = payload["intake"]["id"]
        status, payload = self.request(f"/api/intakes/{intake_id}/actions", {"action": "review"})
        self.assertEqual(status, 200, payload)
        return payload["intake"]

    def wait_job(self):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            status, payload = self.request("/api/job")
            self.assertEqual(status, 200)
            if payload["job"] and payload["job"]["status"] != "running":
                return payload["job"]
            time.sleep(0.01)
        self.fail("Setup job did not finish within its test bound")

    def test_full_browser_transport_setup_to_existing_scope_acceptance_controls(self):
        self.assertTrue(self.request("/api/factory")[1]["enabled"])
        intake = self.saved_review()
        self.assertFalse((self.workspace / "browser-fixture").exists())
        action = f"/api/intakes/{intake['id']}/actions"
        self.assertEqual(self.request(action, {"action": "approve", "setup_hash": "stale", "actor": "fixture"})[0], 409)
        status, payload = self.request(action, {"action": "approve", "setup_hash": intake["setup_hash"], "actor": "fixture-setup"})
        self.assertEqual(status, 202, payload)
        self.assertEqual(payload["job"]["intake_id"], intake["id"])
        self.assertEqual(self.wait_job()["status"], "completed")
        intake = self.request(f"/api/intakes/{intake['id']}")[1]["intake"]
        self.assertEqual(intake["status"], "awaiting_scope")
        target = self.workspace / "browser-fixture"
        self.assertEqual(self.executors[target].calls, ["product_lead"])
        run_path = f"/api/projects/{intake['project_id']}/runs/{intake['run_id']}"
        run = self.request(run_path)[1]["run"]
        self.assertEqual(run["status"], "awaiting_scope")
        self.assertEqual(self.request(run_path + "/actions", {"action": "approve", "scope_hash": run["scope"]["scope_hash"], "actor": "fixture-scope"})[0], 202)
        self.assertEqual(self.wait_job()["status"], "completed")
        run = self.request(run_path)[1]["run"]
        self.assertEqual(run["status"], "awaiting_acceptance")
        self.assertEqual(self.request(run_path + "/actions", {"action": "accept", "candidate": run["candidate"], "actor": "fixture-acceptance"})[0], 202)
        self.assertEqual(self.wait_job()["status"], "completed")
        self.assertEqual(self.request(run_path)[1]["run"]["status"], "accepted")
        self.assertEqual(self.executors[target].calls, ["product_lead", "engineer", "qa"])
        self.assertEqual(self.request(action, {"action": "approve", "setup_hash": intake["setup_hash"], "actor": "replay"})[0], 409)

    def test_restart_keeps_drafts_projects_and_ids_without_execution(self):
        intake = self.saved_review()
        status, _ = self.request(f"/api/intakes/{intake['id']}/actions", {"action": "approve", "setup_hash": intake["setup_hash"], "actor": "fixture"})
        self.assertEqual(status, 202)
        self.wait_job()
        projects = self.request("/api/projects")[1]["projects"]
        old_token = self.server.token
        self.close_server()
        self.store = FactoryStore(self.base / "operator")
        self.start_server()
        self.assertEqual(self.request("/api/projects")[1]["projects"], projects)
        self.assertEqual(self.request("/api/job")[1]["job"], None)
        self.assertEqual(self.request("/api/intakes")[1]["intakes"][0]["id"], intake["id"])
        self.assertEqual(self.request("/api/projects", headers={"X-Delivery-Token": old_token})[0], 401)
        self.assertEqual(len(self.executors), 1)

    def test_slow_lead_does_not_hold_progress_reads_or_allow_duplicate_setup(self):
        entered, release = threading.Event(), threading.Event()
        def held(target):
            executor = FixtureExecutor(target)
            original = executor.execute
            def execute(request):
                entered.set()
                if not release.wait(timeout=5):
                    raise RuntimeError("Test fixture release deadline")
                return original(request)
            executor.execute = execute
            return executor
        self.factory_override = held
        intake = self.saved_review()
        body = {"action": "approve", "setup_hash": intake["setup_hash"], "actor": "fixture"}
        path = f"/api/intakes/{intake['id']}/actions"
        self.assertEqual(self.request(path, body)[0], 202)
        try:
            self.assertTrue(entered.wait(timeout=3))
            started = time.monotonic()
            self.assertEqual(self.request(f"/api/intakes/{intake['id']}")[1]["intake"]["status"], "planning")
            self.assertLess(time.monotonic() - started, 1)
            self.assertEqual(self.request(path, body)[0], 409)
            self.assertEqual(len(self.executors), 1)
        finally:
            release.set()
        self.assertEqual(self.wait_job()["status"], "completed")

    def test_intake_guard_routes_and_private_snapshot_withholding(self):
        self.assertEqual(self.request("/api/intakes", headers={"X-Delivery-Token": "wrong"})[0], 401)
        self.assertEqual(self.request("/api/factory", headers={"Origin": "https://attacker.invalid"})[0], 403)
        intake = self.saved_review()
        public = json.dumps(intake)
        self.assertNotIn('"snapshot"', public)
        self.assertNotIn('"ownership"', public)
        self.assertNotIn("def smoke()", public)
        self.assertEqual(self.request(f"/api/intakes/{intake['id']}/actions", {"action": "approve", "setup_hash": intake["setup_hash"], "actor": "fixture", "argv": ["touch", "outside"]})[0], 409)
        self.assertNotEqual(self.request("/api/intakes/../../operator/registry.json")[0], 200)
        self.assertEqual(list(self.workspace.iterdir()), [])

    def test_parallel_bootstrap_reads_work_while_mutation_lock_is_held(self):
        # Match the browser's Promise.all bootstrap, both for an empty store and
        # a saved intake. The mutation lock must exclude writers, not GETs.
        for saved in (False, True):
            intake = self.saved_review() if saved else None
            paths = ["/api/projects", "/api/factory", "/api/intakes"]
            if intake:
                paths.append(f"/api/intakes/{intake['id']}")
            barrier = threading.Barrier(len(paths))
            results = {}
            failures = []
            def read(path):
                try:
                    barrier.wait(timeout=2)
                    results[path] = self.request(path)
                except BaseException as exc:
                    failures.append(exc)
            threads = [threading.Thread(target=read, args=(path,)) for path in paths]
            with self.store.locked():
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join(timeout=4)
                self.assertTrue(all(not thread.is_alive() for thread in threads), "Snapshot reads must not block on mutation")
                self.assertEqual(failures, [])
                self.assertEqual({path: result[0] for path, result in results.items()}, {path: 200 for path in paths})
                self.assertTrue(results["/api/factory"][1]["enabled"])
                self.assertEqual(len(results["/api/intakes"][1]["intakes"]), int(saved))
                with self.assertRaises(WorkError):
                    self.store.save({"name": "Another", "slug": "another", "problem": "Test", "users": "Fixture", "feature": "Test"})


if __name__ == "__main__":
    unittest.main()
