#!/usr/bin/env python3
"""Fail when core code names an orchestration adapter or platform access directly.

ADR-0002 places platform code under adapters/. Parsed Python is checked for direct
imports and for adapter module names, platform API routes, and PAPERCLIP_ variables
in literal strings or wholly literal expressions (addition, percent formatting,
f-strings, join, and format). This catches static indirection, including aliases
of import functions, because the adapter target remains a literal in the source.
Other text files and unparseable Python use a literal text scan.

Values assembled from runtime input remain a code-review concern. Contract tests
that intentionally import adapters are named in ALLOWED_FILES below.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Used for every non-Python text file, and as the fallback for a .py file that fails to parse.
FORBIDDEN = [
    (re.compile(r"^\s*(from|import)\s+adapters(\.|$|\s+import\b)", re.M), "imports an adapter module"),
    (re.compile(r"/api/(issues|companies|agents|decisions|approvals)\b"), "references a platform API path"),
    (re.compile(r"\bPAPERCLIP_[A-Z0-9_]+\b"), "reads a platform environment variable"),
]

# Used against folded string values found anywhere in a parsed .py file — the import pattern
# above has no equivalent here because imports are matched structurally (see ContainmentVisitor).
API_PATH_RE = re.compile(r"/api/(issues|companies|agents|decisions|approvals)\b")
ENV_VAR_RE = re.compile(r"\bPAPERCLIP_[A-Z0-9_]+\b")
ADAPTER_LITERAL_RE = re.compile(r"\badapters\.[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*")

# Code that is allowed to reach the platform, or to talk *about* reaching it.
ALLOWED_PREFIXES = ("adapters/", "docs/", "README.md", ".git/")

# Named individually, not by a wildcard, so the exemption stays reviewable (ADR-0004's
# allowlist is the same shape): the port contract suite has to import both adapters to prove
# the contract holds for each of them, and this file has to say the platform's own literals
# out loud to describe what it forbids.
ALLOWED_FILES = {
    # Concrete browser adapter outcome contracts; production access remains confined.
    "tools/test_pr26_independent.py",
    # Negative CLI composition contract: handoff/retirement must not initialize the adapter.
    "tools/test_github_handoff_cli.py",
    # PRO-43: `delivery run` is the first CLI command that touches an `OrchestrationPort` /
    # `ForgePort` at all, and something has to pick a concrete one — `delivery/run.py` itself
    # stays adapter-agnostic (`port_factory` and `forge` are parameters, same shape
    # `stage_runner.run_stage` and every runner already take), but `delivery/cli.py`'s
    # `cmd_run` is the one composition root that wires `FakeAdapter`/`FakeForge` as this
    # slice's default (ADR-0002's "M2 ships a minimal local/CLI adapter"). Exempted the same
    # way a contract test is: named here, reviewable, not a wildcard.
    "delivery/cli.py",
    "tools/test_codex_executor.py",
    "tools/test_orchestration_port.py",
    "tools/test_two_phase_adversarial.py",
    "tools/test_decision_request_key.py",
    "tools/test_decision_trail_robustness.py",
    "tools/test_two_phase_adversarial_followup.py",
    "tools/test_stage_runner.py",
    "tools/test_discovery_runner.py",
    "tools/test_architecture_runner.py",
    "tools/test_implementation_runner.py",
    "tools/test_requirements_runner.py",
    "tools/test_verification_runner.py",
    "tools/test_outcomes_runner.py",
    "tools/test_release_runner.py",
    "tools/test_seven_stage_candidate_commit.py",
    # PRO-47 finding 3: proving `delivery.run.run_lifecycle` is adapter-agnostic requires
    # driving it directly (not through `delivery/cli.py`) with a `FakeAdapter`-backed
    # orchestration port and a minimal, contract-only `ForgePort` stub that is *not*
    # `FakeForge` — the same reason every runner's own contract-test file above is exempted.
    "tools/test_delivery_run.py",
    "tools/test_forge_port.py",
    "tools/test_github_forge.py",
    "tools/check_containment.py",
    "tools/test_containment.py",
    "tools/test_containment_bypass.py",
    "tools/test_containment_bypass_m1_14.py",
    "tools/test_paperclip_transport.py",
}

SKIP_DIRS = {
    ".git", "node_modules", "__pycache__", "site-packages", ".tox", ".mypy_cache", "venv",
}

TEXT_SUFFIXES = {".md", ".yaml", ".yml", ".json", ".py", ".sh", ".js", ".ts", ".toml", ".cfg", ".txt", ""}


def is_vendored(path: Path) -> bool:
    """Exclude dependencies inside this repository, never its ancestor folders."""
    try:
        parts = path.relative_to(ROOT).parts
    except ValueError:
        parts = path.parts
    return any(part in SKIP_DIRS or part.startswith('.venv') for part in parts)


def is_allowed(rel: str) -> bool:
    if rel.startswith(ALLOWED_PREFIXES):
        return True
    return rel in ALLOWED_FILES


def violations_in_text(rel: str, text: str) -> list[str]:
    """Line-based regex scan. Used for every non-Python file, and as the fallback for a .py
    file ast.parse cannot read."""
    found: list[str] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for pattern, label in FORBIDDEN:
            if pattern.search(line):
                found.append(f"{rel}:{lineno}: {label} — {line.strip()[:120]}")
    return found


def fold(node: ast.AST) -> str | None:
    """Resolve small, wholly literal string expressions without executing source code."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp):
        left, right = fold(node.left), fold(node.right)
        if left is not None and right is not None:
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Mod):
                try:
                    return left % right
                except (TypeError, ValueError, OverflowError):
                    return None
    if isinstance(node, ast.JoinedStr):
        parts = []
        for value in node.values:
            part = fold(value.value) if isinstance(value, ast.FormattedValue) else fold(value)
            if part is None:
                return None
            parts.append(part)
        return "".join(parts)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        receiver = fold(node.func.value)
        if receiver is None or node.keywords:
            return None
        if node.func.attr == "join" and len(node.args) == 1 and isinstance(node.args[0], (ast.List, ast.Tuple)):
            parts = [fold(item) for item in node.args[0].elts]
            return receiver.join(parts) if all(part is not None for part in parts) else None
        if node.func.attr == "format":
            parts = [fold(item) for item in node.args]
            if all(part is not None for part in parts):
                try:
                    return receiver.format(*parts)
                except (IndexError, KeyError, ValueError, AttributeError):
                    return None
    return None


def _call_name(func: ast.expr) -> str | None:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def _is_adapters_target(value: str) -> bool:
    return value == "adapters" or value.startswith("adapters.")


class ContainmentVisitor(ast.NodeVisitor):
    """Walks a parsed .py file looking for the same three things check_identity.py's
    predecessor looked for as text, but structurally: an import of `adapters` in any form or
    location, a dynamic import of it by a statically-resolvable literal, and a folded string
    literal (anywhere in the file) matching the platform API path or env var patterns.

    Overriding visit_Import/visit_ImportFrom/visit_Call/visit_BinOp/visit_JoinedStr/
    visit_Constant and calling generic_visit at the end of each is what makes this
    location-independent: ast.NodeVisitor's default traversal already descends into every
    function body, every branch of an `if`, every `try` block, and every statement on a line
    shared with another — there is no separate "nested" case to handle.
    """

    def __init__(self, rel: str) -> None:
        self.rel = rel
        self.violations: list[str] = []

    def _add(self, lineno: int, label: str, detail: str) -> None:
        self.violations.append(f"{self.rel}:{lineno}: {label} — {detail[:120]}")

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            if _is_adapters_target(alias.name):
                self._add(node.lineno, "imports an adapter module", f"import {alias.name}")
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.module and _is_adapters_target(node.module):
            names = ", ".join(alias.name for alias in node.names)
            self._add(node.lineno, "imports an adapter module", f"from {node.module} import {names}")
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        folded = fold(node)
        if folded is not None:
            self._check_literal(node.lineno, folded)
        func_name = _call_name(node.func)
        if func_name in ("import_module", "__import__") and node.args:
            target = fold(node.args[0])
            if target is not None and _is_adapters_target(target):
                self._add(node.lineno, "imports an adapter module", f"{func_name}({target!r})")
        self.generic_visit(node)

    def visit_BinOp(self, node: ast.BinOp) -> None:
        folded = fold(node)
        if folded is not None:
            self._check_literal(node.lineno, folded)
        else:
            # Not fully foldable (e.g. a name on one side) — descend in case a sub-expression
            # or a sibling statement still has something to report.
            self.generic_visit(node)

    def visit_JoinedStr(self, node: ast.JoinedStr) -> None:
        folded = fold(node)
        if folded is not None:
            self._check_literal(node.lineno, folded)
        else:
            self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:
        if isinstance(node.value, str):
            self._check_literal(node.lineno, node.value)

    def _check_literal(self, lineno: int, value: str) -> None:
        if ADAPTER_LITERAL_RE.search(value):
            self._add(lineno, "names an adapter module", value)
        if API_PATH_RE.search(value):
            self._add(lineno, "references a platform API path", value)
        if ENV_VAR_RE.search(value):
            self._add(lineno, "reads a platform environment variable", value)


def violations_in_python(rel: str, text: str) -> list[str]:
    """AST-based scan for a .py file. Falls back to the text scan if the file does not parse,
    so a syntax error degrades the check rather than silently disabling it."""
    try:
        tree = ast.parse(text, filename=rel)
    except SyntaxError:
        return violations_in_text(rel, text)

    visitor = ContainmentVisitor(rel)
    visitor.visit(tree)
    return visitor.violations


def main() -> int:
    violations: list[str] = []

    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or is_vendored(path):
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue

        rel = path.relative_to(ROOT).as_posix()
        if is_allowed(rel):
            continue

        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue

        if path.suffix.lower() == ".py":
            violations.extend(violations_in_python(rel, text))
        else:
            violations.extend(violations_in_text(rel, text))

    if violations:
        print("Orchestration platform reached directly from outside adapters/ (ADR-0002):\n")
        for v in violations:
            print(f"  {v}")
        print(
            "\nGo through delivery/orchestration/port.py instead. If the port genuinely "
            "cannot express what this code needs, that is a new ADR-0002 entry, not an "
            "allowlist addition."
        )
        return 1

    print(f"check_containment: clean — no direct platform access outside {', '.join(ALLOWED_PREFIXES)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
