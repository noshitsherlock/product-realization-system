# ADR-0004 — No hard-coded repository identity

- **Status:** accepted
- **Date:** 2026-10-28
- **Milestone:** M0

## Context

The system currently lives under a personal GitHub account. The sponsor named a possible
future move to an organization but has not chosen a destination, and nothing may be created
in any organization until they do.

A GitHub transfer carries issues and pull requests. It does not carry org-level secrets,
branch-protection rulesets, or `CODEOWNERS` entries, and it changes every clone URL. That
cost grows with every project that depends on the core, so the time to make the move cheap
is before there are any.

The same discipline that keeps project A's assumptions out of the core (ADR-0001) applies
to ownership: an owner string is just another project assumption.

## Decision

**No owner, organization, or repository name appears anywhere in the core.** A target
repository's identity comes from `.delivery/config.yaml`. The core's own identity is a
single constant in one file.

**CI gates ship as repo-level workflows using repo-level secrets.** Nothing the core
generates may depend on organization-level configuration, because that is precisely what a
transfer does not carry.

**This is enforced, not promised.** [`tools/check_identity.py`](../../tools/check_identity.py)
fails CI on any forbidden identity literal outside an allowlist of documentation and
fixture paths. The check runs from the first commit, so the rule cannot be violated and
then discovered later.

**What the check catches, precisely.** `tools/check_identity.py` catches identity that leaks
**by accident**: a literal written into a file, in any file the repository contains. It does
not and cannot catch identity a contributor is deliberately hiding — a concatenation, an
encoding, or a value assembled at runtime defeats any literal scan, and the general case of
detecting that is undecidable. Claiming the check catches deliberate obfuscation would make
the gate look stronger than it is. Deliberate evasion is a code-review question, not a CI
question, and `tools/test_identity_bypass.py` asserts both halves of this: that an accidental
leak in any file is caught, and that a deliberately obfuscated one is not.

## Consequences

The M2 acceptance criterion — *no owner or org identifier is hard-coded, verified by
renaming a sample repository without editing core files* — becomes a real test rather than
a reading exercise. That test needs the GitHub `Administration` permission, which is
deliberately **not** granted today: the same permission allows deleting a repository, and
M0 and M1 touch nothing structural. It is requested at the M2 boundary and not before.

Documentation may name the current owner, because a usage guide that cannot say where the
repository is is useless. The allowlist is `docs/**`, `README.md`, and `**/fixtures/**`,
and that list is itself reviewable in the check.

## Alternatives rejected

**Hard-code now, sed later.** The usual answer, and it works right up until the identity
has leaked into generated files in other repositories, where nobody is looking.

**Decide the final home now and build for it.** Would remove the problem, and would require
guessing which organization the sponsor meant. Guessing wrong creates resources in someone
else's namespace, which is the one outcome that cannot be quietly undone.

## Clarification: package protocol identifiers (2026-12-22)

A canonical package-source protocol identifier is not the deployment owner or
repository identity prohibited by this decision. Cargo lockfiles identify the
standard public registry with the exact token
`registry+https://github.com/rust-lang/crates.io-index`. The cache-prerequisite
validator must compare that identifier literally to reject other registries;
encoding or splitting it to evade this guard would make the policy less clear.

The scanner therefore has one named, exact protocol-identifier exception. It
requires the entire delimited token, not merely a registry prefix or an upstream
owner. Bare GitHub URLs, other owners/repositories, lookalike prefixes and URL
suffixes remain forbidden. Every repository-URL match on a line is checked, so
a canonical identifier cannot conceal a separate deployment URL on that line.
Account and organization rules continue to apply independently. Raw positive
and negative examples live in the already allowed fixture-data directory and
are exercised both as match tests and through the real repository scanner.

This exception does not authorize an additional network destination, broaden the
cache recovery registry policy, or exempt upstream repository URLs generally.
The original accidental-leak and deliberate-obfuscation limits still apply.
