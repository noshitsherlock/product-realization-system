#!/usr/bin/env python3
"""Fail if a repository identity literal has leaked into the core.

ADR-0004: no owner, organization, or repository name appears anywhere in the core.
A target repo's identity comes from .delivery/config.yaml; the core's own identity lives
in VERSION and nowhere else.

Documentation and fixtures are allowed to name things, because a usage guide that cannot
say where the repository is is useless. That allowlist is right here, in the check, so it
is reviewable rather than implicit.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Identity literals that must not appear in the core.
FORBIDDEN = [
    (re.compile(r"noshitsherlock", re.I), "account name"),
    (re.compile(r"\btretton37\b", re.I), "organization name"),
    (re.compile(r"\bffcg\b", re.I), "organization name"),
    (re.compile(r"product-realization-pilot-[ab]", re.I), "validation project repo name"),
    (re.compile(r"github\.com[:/][A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", re.I), "hard-coded repo URL"),
]

# These are protocol identifiers, not a deployment destination or ownership
# assumption. Cargo uses this exact canonical source identifier in lockfiles.
# Keep this list exact: a registry prefix alone never exempts a repository URL.
CANONICAL_PROTOCOL_IDENTIFIERS = frozenset({
    "registry+https://github.com/rust-lang/crates.io-index",
})
PROTOCOL_TOKEN_CHARACTERS = frozenset("_+./:@?%#=&~-\\")


def is_canonical_protocol_identifier(line: str, match: re.Match) -> bool:
    """Exempt only an entire, exactly delimited canonical protocol token."""
    for identifier in CANONICAL_PROTOCOL_IDENTIFIERS:
        prefix, separator, _ = identifier.partition("github.com/")
        if not separator:
            continue
        start = match.start() - len(prefix)
        end = match.end()
        if start < 0 or line[start:end] != identifier:
            continue
        before = line[start - 1] if start else ""
        after = line[end] if end < len(line) else ""
        if ((before and (before.isalnum() or before in PROTOCOL_TOKEN_CHARACTERS))
                or (after and (after.isalnum() or after in PROTOCOL_TOKEN_CHARACTERS))):
            continue
        return True
    return False


def line_identity_violations(line: str) -> list[str]:
    """Check every match; an allowed token cannot conceal a second repo URL."""
    labels = []
    for pattern, label in FORBIDDEN:
        matches = pattern.finditer(line)
        if any(label != "hard-coded repo URL" or not is_canonical_protocol_identifier(line, match)
               for match in matches):
            labels.append(label)
    return labels


# Paths permitted to name a real owner or repository.
ALLOWED_PREFIXES = ("docs/", "README.md", ".git/")
ALLOWED_SUBSTRINGS = ("/fixtures/", "/testdata/")

# Dependencies are not the core. CI installs packages globally and never trips this, but a
# local virtualenv otherwise buries real findings under thousands of upstream repo URLs —
# which makes the check unrunnable locally, and a gate only ever run in CI is a gate nobody
# runs before pushing.
SKIP_DIRS = {
    ".git", "node_modules", "__pycache__", "site-packages", ".tox", ".mypy_cache", "venv",
}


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
    return any(s in f"/{rel}" for s in ALLOWED_SUBSTRINGS)


def main() -> int:
    violations: list[str] = []

    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        if is_vendored(path):
            continue
        rel = path.relative_to(ROOT).as_posix()
        if is_allowed(rel):
            continue
        # The check may name what it forbids.
        if rel == "tools/check_identity.py":
            continue

        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue

        for lineno, line in enumerate(text.splitlines(), 1):
            for label in line_identity_violations(line):
                violations.append(f"{rel}:{lineno}: {label} — {line.strip()[:120]}")

    if violations:
        print("Repository identity leaked into the core (ADR-0004):\n")
        for v in violations:
            print(f"  {v}")
        print(
            "\nIdentity belongs in .delivery/config.yaml. If a core file genuinely needs "
            "to name a repository, that is a design problem, not an allowlist entry."
        )
        return 1

    print(f"check_identity: clean — no identity literals outside {', '.join(ALLOWED_PREFIXES)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
