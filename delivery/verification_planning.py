"""Read-only, candidate-bound verification feasibility at scope review.

A plan describes possible evidence, never evidence that a criterion passed.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

METHODS = ["frozen_checks", "browser", "source_review", "manual", "unresolved"]


def schema(base):
    result = copy.deepcopy(base)
    def obj(properties):
        return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}
    text = {"type": "string"}
    strings = {"type": "array", "items": text}
    result["properties"]["verification_plan"] = obj({
        "schema_version": {"type": "integer", "enum": [1]},
        "candidate": text, "definition_digest": text, "capability_hash": text,
        "criteria": {"type": "array", "items": obj({
            "criterion": text, "method": {"type": "string", "enum": METHODS},
            "assertion": text, "prerequisites": strings,
            "check_indexes": {"type": "array", "items": {"type": "integer"}},
            "capabilities": strings})}})
    result["required"].append("verification_plan")
    return result


class VerificationPlanning:
    def __init__(self, work):
        self.work = work

    def _catalog(self, state):
        catalog = [
            {"id": "source.static", "method": "source_review", "description": "Static inspection only; cannot establish runtime, device, timing or clipboard behavior."},
            {"id": "human.observation", "method": "manual", "description": "Explicit human/device observation deferred at scope approval; not recorded passing evidence."}]
        for index, argv in enumerate(state["definition"]["checks"]):
            catalog.append({"id": f"check.{index}", "method": "frozen_checks", "description": "Operator-frozen argv: " + json.dumps(argv), "check_index": index})
        # Only known byte-identical frozen recipes can promise the existing managed route.
        directory = self.work.root.parent / "delivery-starter"
        recipe, manifest = directory / "recipe.py", directory / "manifest.json"
        trusted = False
        try:
            if not directory.is_symlink() and not recipe.is_symlink() and not manifest.is_symlink():
                metadata = json.loads(manifest.read_text())
                starter = metadata.get("starter_id", "local-web-v1")
                names = {"local-web-v1": "local-web", "react-ts-v1": "react-ts", "next-ts-v1": "next-ts"}
                builtin = Path(__file__).resolve().parent.parent / "starters" / names[starter] / "recipe.py"
                raw = recipe.read_bytes()
                checks = state["definition"]["checks"]
                phases = {argv[2] for argv in checks if len(argv) == 3 and argv[1] == str(recipe)}
                trusted = (raw == builtin.read_bytes() and metadata.get("recipe_hash") == hashlib.sha256(raw).hexdigest()
                           and phases == {"compile", "unit", "smoke"} and state["definition"].get("check_network") == "loopback")
        except (OSError, ValueError, KeyError, TypeError):
            pass
        if trusted:
            from delivery.browser_verification import ACTIONS, CLOCK_ACTIONS
            descriptions = {
                "visit": "Navigate only within the owned copied local app; no event phone or external URL reachability proof.",
                "fill": "Fill a semantically labeled browser control; no arbitrary selectors, JavaScript or native input.",
                "press": "Press an allowed key in the browser page/control; no OS shortcuts or native app input.",
                "click": "Click a semantic role/label/text browser target; no arbitrary DOM or native app input.",
                "assert_text": "Compare exact semantic browser target/body text; no arbitrary JavaScript or native UI.",
                "assert_contains": "Observe contained semantic browser target/body text; no arbitrary JavaScript or native UI.",
                "assert_count": "Count semantic browser matches; no native processes or device counts without app-rendered proof.",
                "assert_value": "Observe a semantic browser control value only; no arbitrary DOM, JavaScript, localStorage or native OS state.",
                "assert_visible": "Observe semantic browser target visibility; not projector viewing distance or device legibility.",
                "reload": "Reload the copied local app browser page; not an actual phone or production session.",
                "restart": "Restart only the owned copied app process, preserving its copied local storage; not the original app, OS or deployed service.",
                "storage_readonly": "Toggle copied .local filesystem write access only; never inspect browser localStorage or run arbitrary JavaScript.",
                "clock_install": "Install bounded virtual browser time before interactions; never native, server or real OS time.",
                "clock_advance": "Advance virtual browser timers up to 600000ms per case and 3600000ms per plan; no real-time/native timing or guarantee every interval callback ran.",
                "clipboard_mode": "Install per-case simulated in-memory browser clipboard available/unavailable/denied; never access OS clipboard or native permissions.",
                "assert_clipboard": "Compare simulated per-case browser clipboard memory only; never verify native/system clipboard contents."}
            for action in dict.fromkeys(ACTIONS + CLOCK_ACTIONS):
                catalog.append({"id": "browser." + action, "method": "browser", "starter_id": starter, "recipe_hash": metadata["recipe_hash"], "description": descriptions[action] + " Plannable only: requires a separate reviewed browser plan and actual observations."})
        # A registered helper advertises its exact identity, never guessed native abilities.
        try:
            from delivery.host_verification import HostVerification
            helper = HostVerification(self.work)
            if helper.configured:
                record = helper._recipe()
                helper._matches(state, record)
                catalog.append({"id": "host." + record["definition"]["id"], "method": "manual", "recipe_hash": record["recipe_hash"], "description": "Registered fixed helper; follow its separate execution and observation review."})
        except (OSError, ValueError, KeyError, TypeError, RuntimeError):
            pass
        return catalog

    def prompt_context(self, state):
        from delivery.work import digest
        catalog = self._catalog(state)
        return {"schema_version": 1, "candidate": state["expected_fingerprint"],
                "definition_digest": state["definition_digest"], "capability_hash": digest(catalog), "catalog": catalog,
                "browser_bounds": {"cases": 12, "total_steps": 96, "steps_per_case": 12, "viewports": [1440, 320], "clock_per_case_ms": 600000, "clock_total_ms": 3600000},
                "prerequisites": ["Browser toolkit, browser runtime and project dependencies are not checked by this planning view; confirm/install through their existing reviewed setup before browser execution.", "A trusted recipe identifies a supported route, not installed tools or observed behavior."],
                "instruction": "Map EVERY exact acceptance criterion exactly once. Use only catalog capabilities and zero-based frozen check indexes. State observable assertions and prerequisites. Browser support is plannable, not observed. Source review is static only, never runtime proof. Use manual for explicit deferred human/device checks, unresolved for unsupported requirements; never invent capabilities. Preserve the actual user request; do not invent unsupported edge-case criteria merely to exercise tools. Original requirements needing native OS, real devices, projector distance, external reachability or unavailable inspection must use manual or unresolved, never browser/source review as runtime proof. Budget estimates are advisory, not authority to change limits."}

    def view(self, state=None):
        state = self.work.load() if state is None else state
        if state["definition"].get("verification_planning") != 1:
            return {"enabled": False}
        context = self.prompt_context(state)
        proposal = state.get("proposal") or {}
        plan = proposal.get("verification_plan") or {}
        issues, rows = [], []
        for key in ("schema_version", "candidate", "definition_digest", "capability_hash"):
            if plan.get(key) != context[key]:
                issues.append(f"Verification plan {key} does not match the current planning context.")
        criteria = proposal.get("acceptance_criteria", [])
        mappings = plan.get("criteria", [])
        seen = []
        catalog = {item["id"]: item for item in context["catalog"]}
        for item in mappings:
            row = copy.deepcopy(item)
            errors = []
            criterion, method = row["criterion"], row["method"]
            seen.append(criterion)
            if criterion not in criteria:
                errors.append("Criterion is not an exact acceptance criterion.")
            if not row["assertion"].strip() or any(not value.strip() for value in row["prerequisites"]):
                errors.append("Supply an observable assertion and nonblank prerequisites.")
            indexes, capabilities = row["check_indexes"], row["capabilities"]
            if len(set(indexes)) != len(indexes) or any(type(i) is not int or i < 0 or i >= len(state["definition"]["checks"]) for i in indexes):
                errors.append("Unknown or duplicate frozen check index.")
            if len(set(capabilities)) != len(capabilities) or any(c not in catalog or catalog[c]["method"] != method for c in capabilities):
                errors.append("Unknown, duplicate or incompatible verification capability.")
            if method == "frozen_checks":
                if not indexes or set(capabilities) != {f"check.{i}" for i in indexes}:
                    errors.append("Frozen checks must name matching check indexes and capabilities.")
            elif indexes:
                errors.append("Only frozen_checks may reference check indexes.")
            if method in {"browser", "source_review", "manual"} and not capabilities:
                errors.append("Choose an available capability for this method.")
            if method == "manual" and not row["prerequisites"]:
                errors.append("Manual verification must state the human/device prerequisites.")
            if method == "unresolved":
                errors.append("Verification remains unresolved; revise the scope or choose an explicit manual check.")
            row.update(status="unsupported" if errors and method != "unresolved" else "unresolved" if method == "unresolved" else "manual" if method == "manual" else "plannable", issues=errors)
            rows.append(row)
            issues.extend(f"{criterion}: {error}" for error in errors)
        for criterion in criteria:
            if seen.count(criterion) != 1:
                issues.append(f"Acceptance criterion must be mapped exactly once: {criterion}")
        if not criteria:
            issues.append("No acceptance criteria are available for verification review.")
        used = len(state.get("attempts", []))
        limit = self.work.effective_limits(state)["max_invocations"]
        browser = any(row["method"] == "browser" for row in rows)
        minimum = 4 if browser else 2
        budget = {"used": used, "limit": limit, "remaining": max(0, limit-used),
                  "minimum_remaining": minimum, "minimum_total": used+minimum,
                  "shortfall": max(0, used+minimum-limit), "repair_reserve": 2, "scope_revision_reserve": 1,
                  "assumptions": ["Advisory estimate only; no limits or approvals change.", "Engineering and independent QA require two further role calls.",
                    "A browser route can require initial QA, browser planning and post-observation QA: four further calls including engineering." if browser else "No separate browser-planning route included.",
                    "Deferred manual/device observations can require another QA call or further setup; this minimum is not a full-journey guarantee.",
                    "Each repair pair can use two more calls; a scope revision can use one more. Retries also consume calls."]}
        return dict(context, enabled=True, rows=rows, issues=issues, approval_allowed=not issues, budget=budget)

    def assert_approvable(self, state):
        from delivery.work import WorkError
        view = self.view(state)
        if view.get("enabled") and not view["approval_allowed"]:
            raise WorkError("Verification planning needs changes before approval: " + "; ".join(view["issues"]))
