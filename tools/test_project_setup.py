#!/usr/bin/env python3
"""Actual local setup/recipe contracts; roles and human actors are test fixtures."""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from delivery import project_setup
from delivery.project_setup import FactoryStore, OWNER_FILE
from delivery.work import Coordinator, WorkError, source_fingerprint
from test_work_coordinator import FixtureExecutor


FIELDS = {"name": "Fixture notes", "slug": "fixture-notes", "problem": "A synthetic local testing need.",
          "users": "Test fixtures, not real customers.", "feature": "A small locally stored notes feature."}


class ProjectSetupTests(unittest.TestCase):
    def test_interrupted_bootstrap_view_follows_existing_run_without_replaying(self):
        intake = self.create()
        path = self.store.intakes / (intake['id'] + '.json')
        value = json.loads(path.read_text()); value['status'] = 'planning'; path.write_text(json.dumps(value))
        target = self.workspace / FIELDS['slug']
        work = Coordinator(target, 'first-feature'); before = work.state_path.read_bytes(); intake_before = path.read_bytes()
        calls = list(self.executors[target].calls)
        shown = self.store.get(intake['id'])
        self.assertEqual(shown['status'], 'awaiting_scope'); self.assertEqual(shown['setup_status'], 'planning')
        self.assertFalse(shown['can_retry']); self.assertEqual(self.store.list()[0]['status'], 'awaiting_scope')
        self.assertEqual(work.state_path.read_bytes(), before); self.assertEqual(path.read_bytes(), intake_before)
        self.assertEqual(self.executors[target].calls, calls)

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name).resolve()
        self.workspace = self.base / "workspace"
        self.workspace.mkdir()
        self.state_dir = self.base / "operator"
        self.store = FactoryStore(self.state_dir, self.workspace)
        self.executors = {}

    def executor(self, target):
        self.assertNotIn(target, self.executors, "A setup retry must not dispatch the first lead twice")
        result = FixtureExecutor(target)
        self.executors[target] = result
        return result

    def review(self, fields=None):
        intake = self.store.save(fields or FIELDS)
        return self.store.review(intake["id"])

    def approve(self, intake):
        return self.store.approve(intake["id"], intake["setup_hash"], "fixture-human-decision")

    def create(self):
        intake = self.review()
        self.approve(intake)
        return self.store.perform(intake["id"], self.executor)

    def test_saved_draft_edit_and_restart_preserve_without_project_or_role(self):
        intake = self.store.save(FIELDS)
        self.assertEqual(intake["status"], "draft")
        restored = FactoryStore(self.state_dir)
        self.assertEqual(restored.get(intake["id"])["fields"], FIELDS)
        reviewed = restored.review(intake["id"])
        self.assertEqual(reviewed["status"], "review")
        self.assertFalse((self.workspace / FIELDS["slug"]).exists())
        self.assertEqual(self.executors, {})
        edited = restored.save({**FIELDS, "feature": "A changed first feature"}, intake["id"])
        self.assertEqual(edited["status"], "draft")
        self.assertIsNone(edited["plan"])
        self.assertIsNone(edited["setup_hash"])
        with self.assertRaises(WorkError):
            restored.approve(edited["id"], reviewed["setup_hash"], "fixture")

    def test_exact_setup_plan_records_manifest_checks_limits_and_no_execution(self):
        intake = self.review()
        plan = intake["plan"]
        self.assertEqual(plan["destination"], str(self.workspace / FIELDS["slug"]))
        self.assertEqual(plan["network"], "loopback")
        self.assertEqual(plan["limits"], {"max_invocations": 7, "fix_limit": 2, "timeout_seconds": 900})
        self.assertEqual({check[-1] for check in plan["checks"]}, {"compile", "unit", "smoke"})
        self.assertEqual(len(plan["recipe_hash"]), 64)
        self.assertTrue(any(item["path"] == "app.py" for item in plan["files"]))
        for bad_hash, actor in (("wrong", "fixture"), (intake["setup_hash"], " ")):
            with self.assertRaises(WorkError):
                self.store.approve(intake["id"], bad_hash, actor)
        self.assertEqual(list(self.workspace.iterdir()), [])
        self.assertEqual(self.executors, {})

    def test_actual_git_scaffold_recipe_registration_and_real_lead_boundary(self):
        intake = self.create()
        target = self.workspace / FIELDS["slug"]
        self.assertEqual(intake["status"], "awaiting_scope")
        self.assertEqual(intake["run_id"], "first-feature")
        self.assertEqual(self.executors[target].calls, ["product_lead"])
        work = Coordinator(target, "first-feature")
        state = work.load()
        self.assertEqual(state["status"], "awaiting_scope")
        self.assertIsNone(state["approval"])
        self.assertEqual(state["definition"]["check_network"], "loopback")
        self.assertEqual(state["definition"]["checks"], intake["plan"]["checks"])
        self.assertNotEqual(subprocess.run(["git", "-C", str(target), "rev-parse", "--verify", "HEAD"], capture_output=True).returncode, 0)
        self.assertEqual(subprocess.check_output(["git", "-C", str(target), "remote"], text=True), "")
        recipe = target / ".git/delivery-starter/recipe.py"
        self.assertEqual(hashlib.sha256(recipe.read_bytes()).hexdigest(), intake["plan"]["recipe_hash"])
        self.assertFalse((target / OWNER_FILE).exists())
        self.assertEqual({item["step"] for item in intake["progress"]},
                         {"reserved", "scaffolded", "git_initialized", "recipe_installed", "registered", "run_requested", "first_run_saved"})

    def test_review_and_approval_refuse_existing_empty_and_populated_destinations(self):
        target = self.workspace / FIELDS["slug"]
        target.mkdir()
        intake = self.store.save(FIELDS)
        with self.assertRaises(WorkError):
            self.store.review(intake["id"])
        sentinel = target / "keep.txt"
        sentinel.write_text("Preserve this user data")
        with self.assertRaises(WorkError):
            self.store.review(intake["id"])
        self.assertEqual(sentinel.read_text(), "Preserve this user data")
        target.rename(self.workspace / "existing-data")
        intake = self.store.review(intake["id"])
        target.mkdir()
        with self.assertRaises(WorkError):
            self.approve(intake)
        self.assertEqual(list(target.iterdir()), [])

    def test_traversal_unsupported_fields_symlinks_and_workspace_replacement_refused(self):
        for slug in ("../outside", "/absolute", ".git", "a/b", "UPPER", "a.b"):
            with self.subTest(slug=slug), self.assertRaises(WorkError):
                self.store.save({**FIELDS, "slug": slug})
        with self.assertRaises(WorkError):
            self.store.save({**FIELDS, "argv": ["touch", "outside"]})
        outside = self.base / "outside"
        outside.mkdir()
        (self.workspace / FIELDS["slug"]).symlink_to(outside, target_is_directory=True)
        with self.assertRaises(WorkError):
            self.review()
        (self.workspace / FIELDS["slug"]).unlink()
        intake = self.review()
        self.workspace.rename(self.base / "old-workspace")
        self.workspace.mkdir()
        with self.assertRaises(WorkError):
            self.approve(intake)
        self.assertEqual(list(self.workspace.iterdir()), [])

    def test_conflicting_review_reservations_and_approved_edit_replay_refused(self):
        first = self.review()
        second = self.store.save({**FIELDS, "name": "Another fixture"})
        with self.assertRaises(WorkError):
            self.store.review(second["id"])
        self.approve(first)
        with self.assertRaises(WorkError):
            self.approve(first)
        with self.assertRaises(WorkError):
            self.store.save({**FIELDS, "feature": "Replace approved work"}, first["id"])

    def test_stale_template_before_approval_and_modified_plan_refused(self):
        copied = self.base / "starter"
        shutil.copytree(project_setup.STARTER, copied)
        with mock.patch.object(project_setup, "STARTER", copied):
            intake = self.review()
            app = copied / "files/app.py"
            app.write_text(app.read_text() + "\n# changed after review\n")
            with self.assertRaises(WorkError):
                self.approve(intake)
        path = self.store.intakes / f"{intake['id']}.json"
        raw = json.loads(path.read_text())
        raw["plan"]["limits"]["max_invocations"] = 20
        path.write_text(json.dumps(raw))
        with self.assertRaises(WorkError):
            self.approve(intake)

    def test_owned_checkpoint_retries_never_duplicate_project_or_lead(self):
        for index, step in enumerate(("reserved", "scaffolded", "git_initialized", "recipe_installed", "registered", "run_requested", "first_run_saved")):
            with self.subTest(step=step):
                fields = {**FIELDS, "name": f"Fixture {index}", "slug": f"fixture-{index}"}
                intake = self.review(fields)
                self.approve(intake)
                original = self.store._step
                failed = []
                def interrupt(value, current):
                    original(value, current)
                    if current == step and not failed:
                        failed.append(True)
                        raise RuntimeError("Synthetic process interruption after durable checkpoint")
                with mock.patch.object(self.store, "_step", side_effect=interrupt), self.assertRaises(RuntimeError):
                    self.store.perform(intake["id"], self.executor)
                self.store.retry(intake["id"], intake["setup_hash"], "fixture-explicit-retry")
                result = self.store.perform(intake["id"], self.executor)
                self.assertEqual(result["status"], "awaiting_scope")
                self.assertEqual(self.executors[self.workspace / fields["slug"]].calls, ["product_lead"])
                self.assertEqual(len([p for p in self.store.projects() if p["target"] == str(self.workspace / fields["slug"])]), 1)

    def test_ambiguous_reservation_and_edited_owned_partial_preserve_data(self):
        intake = self.review()
        self.approve(intake)
        original = self.store._write_owned
        def fail_marker(target, relative, content, mode=0o644):
            if relative == OWNER_FILE:
                raise OSError("Synthetic interruption before marker")
            return original(target, relative, content, mode)
        with mock.patch.object(self.store, "_write_owned", side_effect=fail_marker), self.assertRaises(OSError):
            self.store.perform(intake["id"], self.executor)
        target = self.workspace / FIELDS["slug"]
        sentinel = target / "user-data.txt"
        sentinel.write_text("Do not delete")
        self.store.retry(intake["id"], intake["setup_hash"], "fixture")
        with self.assertRaises(WorkError):
            self.store.perform(intake["id"], self.executor)
        self.assertEqual(sentinel.read_text(), "Do not delete")
        self.assertEqual(self.executors, {})

    def test_owned_retry_keeps_snapshot_after_core_template_update(self):
        intake = self.review()
        self.approve(intake)
        original = self.store._step
        def stop(value, step):
            original(value, step)
            if step == "scaffolded":
                raise RuntimeError("Stop after snapshot was installed")
        with mock.patch.object(self.store, "_step", side_effect=stop), self.assertRaises(RuntimeError):
            self.store.perform(intake["id"], self.executor)
        copied = self.base / "changed-starter"
        shutil.copytree(project_setup.STARTER, copied)
        (copied / "recipe.py").write_text("raise RuntimeError('replacement must not run')")
        self.store.retry(intake["id"], intake["setup_hash"], "fixture")
        with mock.patch.object(project_setup, "STARTER", copied):
            result = self.store.perform(intake["id"], self.executor)
        recipe = Path(result["plan"]["destination"]) / ".git/delivery-starter/recipe.py"
        self.assertEqual(hashlib.sha256(recipe.read_bytes()).hexdigest(), intake["plan"]["recipe_hash"])

    def test_completed_setup_preserves_later_source_and_never_replays_lead(self):
        intake = self.create()
        target = self.workspace / FIELDS["slug"]
        app = target / "app.py"
        app.write_text("# Later engineering work must not be overwritten\n")
        result = self.store.perform(intake["id"], self.executor)
        self.assertEqual(result["status"], "awaiting_scope")
        self.assertEqual(app.read_text(), "# Later engineering work must not be overwritten\n")
        self.assertEqual(self.executors[target].calls, ["product_lead"])
        with self.assertRaises(WorkError):
            self.store.retry(intake["id"], intake["setup_hash"], "fixture")

    def test_live_or_interrupted_first_lead_is_not_replayed(self):
        intake = self.review()
        self.approve(intake)
        calls = []
        def crashing(target):
            executor = FixtureExecutor(target)
            executor.crash = "product_lead"
            calls.append(executor)
            return executor
        with self.assertRaises(RuntimeError):
            self.store.perform(intake["id"], crashing)
        self.store.retry(intake["id"], intake["setup_hash"], "fixture")
        result = self.store.perform(intake["id"], self.executor)
        self.assertEqual(result["status"], "blocked")
        self.assertIn("not be replayed", result["error"])
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.executors, {})

    def test_registry_stable_on_restart_and_changed_order_without_auto_execution(self):
        created = self.create()
        restored = FactoryStore(self.state_dir)
        self.assertEqual(restored.projects(), self.store.projects())
        self.assertEqual(restored.get(created["id"])["status"], "awaiting_scope")
        target = self.workspace / FIELDS["slug"]
        restored.register_projects({"Renamed fixture": target})
        self.assertEqual(restored.projects()[0]["id"], created["project_id"])
        self.assertEqual(self.executors[target].calls, ["product_lead"])

    def test_metadata_symlinks_and_operation_lock_refused(self):
        intake = self.review()
        path = self.store.intakes / f"{intake['id']}.json"
        outside = self.base / "outside.json"
        path.rename(outside)
        path.symlink_to(outside)
        with self.assertRaises((OSError, WorkError)):
            self.store.get(intake["id"])
        path.unlink()
        outside.rename(path)
        self.approve(intake)
        with self.store.locked(intake["id"]), self.assertRaises(WorkError):
            self.store.perform(intake["id"], self.executor)
        self.assertEqual(self.executors, {})

    def test_snapshot_recipe_runs_compile_unit_and_actual_http_without_source_drift(self):
        intake = self.create()
        target = self.workspace / FIELDS["slug"]
        before = source_fingerprint(target)
        recipe = target / ".git/delivery-starter/recipe.py"
        for mode in ("compile", "unit", "smoke"):
            result = subprocess.run([sys.executable, str(recipe), mode], cwd=target, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            if mode == "smoke":
                self.assertTrue(json.loads(result.stdout)["server_stopped"])
        self.assertEqual(source_fingerprint(target), before)

    def test_snapshot_modified_recipe_is_refused_before_registration(self):
        intake = self.review()
        self.approve(intake)
        original = self.store._step
        def stop(value, step):
            original(value, step)
            if step == "recipe_installed":
                raise RuntimeError("Stop after recipe snapshot")
        with mock.patch.object(self.store, "_step", side_effect=stop), self.assertRaises(RuntimeError):
            self.store.perform(intake["id"], self.executor)
        recipe = self.workspace / FIELDS["slug"] / ".git/delivery-starter/recipe.py"
        recipe.chmod(0o600)
        recipe.write_text("print('changed')")
        self.store.retry(intake["id"], intake["setup_hash"], "fixture")
        with self.assertRaises(WorkError):
            self.store.perform(intake["id"], self.executor)
        self.assertEqual(self.executors, {})


if __name__ == "__main__":
    unittest.main()
