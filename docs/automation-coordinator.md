# Local agent coordinator: first slice

Status: implemented local coordinator with an accepted real-feature pilot (2026-11-24). Updated 2026-11-25. The exact-port pilot completed through observed checks, independent QA and human acceptance after explicitly authorized follow-ups; this does not establish Vklass integration, every adversarial case, or unattended delivery. See [current status](current-status.md), [pilot evidence](exact-port-pilot.md), and [ADR-0009](adr/0009-local-agent-execution-boundary.md).

## Purpose and boundaries

`delivery work` takes a user request and an existing, separate target Git repository through a real product lead, human scope approval, engineer, operator-defined project checks, independent QA, bounded fixes and human acceptance. It runs the existing local Codex CLI with the user's existing CLI authentication; no new API key or paid API service is required. Invocations may consume the user's existing Codex allowance. Process limits are not a dollar-denominated spending guarantee.

The coordinator belongs to the framework; product documents and code belong to the target. `delivery run` remains the separate sample-producing demonstration and must not run over actual product documents. No Paperclip, cloud scheduler, automatic push, merge, deployment or publication is included.

## Protected control state

The default run directory is `<git-dir>/delivery-work/<id>`, where the target's Git directory is resolved by Git using its absolute metadata path. For an ordinary checkout this is `.git/delivery-work/<id>`; do not assume `.git` is always a directory. The coordinator validates saved target/run identity and definition integrity and rejects symlinked control paths.

Do not put authoritative state, scope approvals, checks or acceptance records in an engineer-writable `.delivery/automation/` directory. Codex project-write sandboxing keeps Git metadata read-only to the guest roles/checks; the host coordinator writes their results outside the guest. This separation protects approval metadata from project changes, including modified tests. It is not protection against the human operator or another unsandboxed process with the same account.

Control files include the atomic `state.json`, event history, frozen definition, lead proposal, scope approval, process/check records and handoff. Raw outputs are private local operational material, not product source: do not copy them into Git, publish them or expose credentials in them.

## Roles and JSON handoffs

The execution boundary is distinct from orchestration and forge access. `ExecutionPort.execute(request)` launches one bounded role invocation and returns process observations plus its structured report. `ExecutionPort.check_command(argv, target, started_marker, *, network_mode="none")` builds a no-model local sandbox wrapper for an operator-approved check. Core coordination does not depend on provider CLI syntax.

The coordinator supplies actual request/target context, existing role prompts/templates, frozen scope and relevant prior reports. Reports are schema-validated objects with no extra fields:

| Role | Report content |
|---|---|
| Product lead | `status` (`ready`/`blocked`), `summary`, `brief`, `scope`, `implementation_plan`, `acceptance_criteria`, `execution_prerequisites`, `blockers` |
| Engineer | `status` (`implemented`/`blocked`), `summary`, `changed_files`, implementation `blockers`, typed `verification_pending` |
| Independent QA | `verdict` (`accept`/`changes_requested`/`blocked`), `summary`, `findings` with severity/description/path, per-criterion `acceptance` with criterion/verdict/evidence, `blockers` |

Lead `ready` means **proposal ready for human review**, not implementation or integration complete. Future credentials or scope approval belong in `execution_prerequisites`; they are not planning blockers if a concrete scope can still be proposed. Lead `blocked`/`blockers` are for an inability to produce that proposal at all.

New engineer calls must separate implementation prerequisites from unobserved verification. A complete implementation returns `status=implemented`, `blockers=[]`, and `verification_pending` containing up to 24 `{kind, detail}` objects. Allowed kinds are `frozen_checks`, `host_verification` and `independent_qa`; each detail is 1–2,000 characters. The coordinator then runs the unchanged frozen checks and enforces the existing host-verification and QA gates. A pending item is an explicit unknown, never a pass, waiver, recipe registration or permission to access the native clipboard. `status=blocked` with concrete implementation blockers still stops for prerequisites. Saved legacy four-field reports keep their original payload and validation; old blocker prose is never reclassified by text matching.

An engineer report combining `status=implemented` with nonempty `blockers`, reporting blocked without a concrete blocker, or supplying blank pending details stops with `blocked_kind=handoff`. No checks, QA, automatic correction or fix round starts. An operator may explicitly request a fresh engineer handoff with a nonblank correction reason; normal scope, source, execution-readiness and remaining-capacity gates still apply. The previous report and charged attempts remain intact. Missing remaining capacity requires the ordinary exact extension review. The next engineer sees bounded operator-resolution and approved-extension explanations as untrusted context, without evidence or additional authority.

The engineer writes only the approved change and preserves unrelated work. QA is a separate invocation with a fresh role context and read-only target access. Both use the same user's credential; separate invocations provide process/context independence, not separate authenticated identities.

QA must evaluate each exact approved acceptance-criterion string once. Missing, duplicate or unknown criteria cannot yield acceptance. Each required criterion needs `pass` and concrete evidence; `blocked` is not `fail`, and neither is a pass. An overall positive summary cannot hide a blocker or unresolved finding.

## Lifecycle and human gates

1. `start` freezes the request, target, operator checks and limits and runs the real product lead.
2. `awaiting_scope` saves the proposal and exposes its scope hash. Stop. No engineer starts until `approve` names this exact hash and a nonempty human actor.
3. `approve` records the human scope decision and advances through engineer → project checks → independent QA. `resume` continues eligible saved work without repeating cleanly completed phases.
4. Concrete in-scope check failures or QA findings can route to an engineer fix, followed by checks and targeted independent QA. Missing prerequisites produce a durable `blocked` state instead of fabricated passes or unrelated rework.
5. `awaiting_acceptance` saves the handoff and exact candidate fingerprint. This means the local coordination checks and QA accepted the candidate; it does not imply untested live integration, device behavior or CI.
6. `accept` requires that exact candidate and actor, then records `accepted`. It is sponsor disposition only. It does not push, merge, deploy, publish or grant those permissions.

`ready`/`running` describe internal active progression. `blocked` carries a reason/kind, including exhausted bounds; `interrupted` means an attempt began without recorded completion. There is no implemented reject/release/automatic-completion command. Holding a proposal or handoff is a real saved pause.

Definition/check changes invalidate integrity. Scope approval is bound to the proposal and frozen definition. Candidate fingerprinting includes relevant uncommitted target content; source drift prevents stale QA/acceptance reuse. A single target lock prevents competing mutating coordinator calls.

## First-run reliability and evidence-aware QA

The selected execution runtime performs bounded no-model readiness before paid role dispatch. New run definitions bind nonsecret effective harness/provider/model settings; CLI and dashboard continuation must preserve that route and construct the protected check runtime even for a checks-only phase. Legacy definitions/digests are not migrated to an inferred profile: an unpinned run needs explicit route selection. Readiness is an observed setup/confinement probe, not proof of future live-provider success.

Charged attempts and positively confirmed not-started audits are distinct. A trusted no-start result retains a unique audit identity without consuming a role-call slot. Missing process metadata or logs cannot establish no-start; ambiguous and started execution remain charged. History is never deleted/renumbered to refund a call, and no automatic replay/free repair is added. Existing role/fix ceilings and explicit extension authority stay unchanged.

Fresh browser generation uses version-3 structural bounds of 12 cases × 12 steps, with a separate 96-action total bound, exact acceptance-criterion/case mapping and explicit uncovered reasons. Legacy valid reviewed version-1 and version-2 plans keep their hashes. Specific bounded validation diagnostics survive a failed planning reply; a genuinely spent call remains consumed and no case is silently dropped.

Before repeat QA, a substantive evidence fingerprint compares the current candidate, frozen checks, validated host/browser observations and coverage with the context QA previously saw. New receipt IDs/timestamps alone do not establish new evidence. A same-evidence retry refuses before dispatch and preserves the budget, with explicit missing/unknown coverage guidance. Candidate-specific observation excerpts are bounded and integrity-checked, and omissions/truncation remain visible. Proposed coverage is not proof and passing planned steps cannot waive a criterion. Text evidence does not establish visual model inspection of screenshots.

No acceptance with exceptions, silent budget increase, arbitrary source adoption or relaxed sandbox is included. The subsequent [timed/clipboard and closure slice](timed-verification-closure.md) adds explicit version-3 browser capability and a distinct terminal not-accepted outcome; earlier plans, source/authority history and clean-acceptance requirements remain unchanged. See [first-run reliability](first-run-reliability.md), its [scope](first-run-reliability-scope.md) and [current status](current-status.md) for the earlier verified work.

## Timed evidence and terminal unaccepted closure

Version-3 plans can install a fixed-epoch browser clock in the setup prefix and advance 1–600,000 ms, at most 600,000 per case/3,600,000 per plan. Fast-forward fires each due timer at most once per advance; it does not observe every intermediate interval. Per-case clipboard modes available/unavailable/denied provide deterministic in-memory API behavior and exact assertions up to 2,000 characters, with no native permission grant, OS clipboard access or copy/cut/paste fallback. Text persists across reloads, frames and popups within a case and resets for each fresh case/context. Existing semantic assertions observe sensitive DOM clearing and unavailable messages. Candidate/plan/receipt integrity, exact coverage, substantive-evidence QA gating and the real worker deadline remain required.

`close-unaccepted` applies only to stopped work exhausted at its approved limit and records `closed_not_accepted` with saved candidate, actor, reason and an immutable decision hash. It preserves reports, source identity, consumed limits and evidence rather than granting acceptance or another role. Current external source/HEAD changes are disclosed, not adopted. Closed work is terminal for resume, extension and normal acceptance; inspection remains available and accepted-version actions remain unavailable.

`create-follow-up` is a separate explicit draft-save action bound to the closure hash, actor and editable task fields. Its deterministic identity prevents duplicate drafts and preserves the original closed run. Provenance is a historical source pointer, not copied evidence, source restoration or a budget reset. New planning requires the normal current profile/source/scope checks and finite authority. No model or source/index mutation occurs from closing or saving the draft. See [usage and verification limits](timed-verification-closure.md).

## Host-observed project checks

Checks are JSON argument arrays supplied by the operator at `start`, not shell strings or commands selected from agent reports. They and the selected check-network policy are frozen in the run definition and its digest. A model cannot silently replace them with an easier command.

The host coordinator observes the actual check process, candidate, return code and private stdout/stderr paths. Checks execute through the no-model sandbox wrapper: project tests cannot write approval metadata. Network access is disabled by default. An explicit `start --check-network loopback` permits local socket fixtures using the managed proxy with an empty external allowlist; the mode is frozen in the definition, rendered scope, approval digest and check records. Direct external networking stays denied. Role invocations keep their original network-disabled/read-only or workspace policies. Unsupported sandbox capabilities block execution; there is no broader-permission fallback. Check environments are allowlisted/sanitized rather than inheriting API keys or GitHub credentials. The check environment does not support credentialed/external-source checks by secretly forwarding secrets. Loopback mode is for local fixtures, not permission to access external sources.

A guest-created started marker distinguishes a test that actually began from sandbox/bootstrap failure. An unavailable executable, failed sandbox launch or timeout blocks the run; it must not become an assertion failure sent repeatedly to the engineer. A normal nonzero exit from a started check can request a bounded fix. If a check changes tracked/relevant source, integrity blocks QA attachment to the changed candidate.

## Evidence and limitations

Record role/check attempt identity, working directory, start/end, exit/timeout state, output locations, validated reports, source fingerprints and human decisions. Keep these distinctions clear:

- Process evidence: the host launched a subprocess and observed its output/exit.
- Agent report: a role asserts a check or behavior.
- Host project check: the frozen operator command actually started and its result was observed.
- Independent QA: a separate role reviewed the candidate and recorded checks against approved conditions.
- Live source evidence: authorized real data was retrieved and compared with the source of record.

Schema-valid JSON or a successful process exit alone cannot establish green CI, correct iPhone behavior or a working live connector. Preserve blocked/unverified conditions in the handoff. Coordinator records do not manufacture lifecycle-demo events, approvals or gate passes to make a ledger look complete. Local actor attribution is not authenticated proof of a person's identity.

## Bounds, prerequisites and interruption

Defaults are two engineer fix rounds, seven total role invocations and a 900-second timeout for each role/check process. Limits are saved before execution; no automatic expansion occurs. Tighten them at start when useful. A zero-fix run stops on its first observed check failure or unresolved QA finding; unused role-call capacity does not override that fix bound. The accepted pilot demonstrated why host-only integration changes benefit from a bounded feedback round.

A missing prerequisite can be retried with `resume --unblock-reason` after the operator actually resolves it. This does not reset bounds or authorize secret access automatically. Other block kinds require their stated remediation rather than blind retry.

An in-flight attempt found on resume becomes `interrupted`; it is not automatically replayed. Inspect/stop old processes and partial changes before `recover --reason ... --confirm-stopped`. Recovery refuses a known still-live recorded execution, preserves limits, reconciles the candidate and clears scope approval. Review and approve the proposal again before mutation resumes. The flag records an operator confirmation, not a claim that the runtime can prove every possible descendant process is gone.

## Generic CLI examples

From the framework root, using an environment with its dependencies and existing Codex CLI authentication:

```sh
python3 bin/delivery work start --target /path/to/product --id calendar-feature \
  --request-file /path/to/request.txt \
  --check '["python3", "-m", "unittest", "discover"]' \
  --fix-limit 2 --max-invocations 7 --timeout-seconds 900
python3 bin/delivery work status --target /path/to/product --id calendar-feature
python3 bin/delivery work approve --target /path/to/product --id calendar-feature \
  --scope-hash '<displayed-scope-hash>' --actor '<your-name>'
python3 bin/delivery work resume --target /path/to/product --id calendar-feature
python3 bin/delivery work accept --target /path/to/product --id calendar-feature \
  --candidate '<displayed-candidate-fingerprint>' --actor '<your-name>'
```

Choose a real existing test command for that target; the example is not a claim that every product uses Python. Multiple `--check` options are supported. An interrupted attempt requires explicit recovery, for example:

```sh
python3 bin/delivery work recover --target /path/to/product --id calendar-feature \
  --reason 'Inspected partial changes and confirmed previous processes stopped' --confirm-stopped
```

Run this only after that inspection is true. Re-approve the resulting scope as instructed; do not use recovery to bypass an old process or a limit.

## Product pilots and current evidence

The original family-calendar pilot remains at its saved scope-approval gate. Its first lead attempt exposed a planning/prerequisite protocol issue; a subsequent real lead produced a proposal. No engineer/QA cycle, live guardian feed, homework coverage or school-message integration is established by that calendar run. Do not expose subscription URLs or credentials to advance it.

The first accepted real-feature result is NoShitSherlock's exact TCP port filter, completed on 2026-11-24. It exercised actual local lead/engineer/QA invocations, frozen host checks, human scope gates, bounded failures/fixes and final candidate acceptance. Earlier blocked runs remain preserved. The accepted result required operator setup, a reusable loopback-check improvement, two explicitly authorized follow-ups and manual packaging; it is not evidence of fully unattended delivery. See the [pilot report](exact-port-pilot.md) and [observed run summary](exact-port-pilot-results.json).

The previous [coordinator QA report](local-coordinator-qa.md) is a dated component/pilot snapshot. The newer [loopback QA report](loopback-check-qa.md) and accepted feature report extend its evidence without retroactively changing its observations.

## Acceptance plan and deferred scope

Verify target isolation; a real CLI invocation separately from fake tests; exact scope/acceptance binding; frozen host checks; sandbox bootstrap versus genuine test failure; read-only independent QA; bounded fixes; durable clean resume; explicit interrupted recovery; candidate-drift rejection; and absence of automatic external actions. Report which checks actually ran and what remains unverified.

Parallel scheduling, cloud operation, automatic uncertain-write recovery, provider discovery, dollar-budget enforcement, automatic PR management and a seven-runner rewrite are outside this slice.


## Local socket fixtures (2026-11-24 extension)

Use `--check-network loopback` at `work start` only when the product checks require local TCP/UDP fixtures. Default is `none`, including for older saved definitions without this field. This is operator input, never an agent-chosen command or permission. A changed policy requires a new definition/review, and resume keeps the saved mode. The mode does not grant network access to lead, engineering or QA role commands; those roles use actual host-check evidence for socket-dependent validation.

The loopback adapter requires the Codex managed network proxy (`--enable network_proxy`), `allow_local_binding=true`, and an empty external allowlist. Merely setting `network.enabled=true` is unsafe and is not used without the managed proxy. macOS OS-level probe evidence and limits belong in [loopback QA](loopback-check-qa.md). No Linux/Windows runtime claim is implied.


## Reading an accepted handoff

`handoff.md` is the review artifact produced at `awaiting_acceptance`, so its opening text describes that saved pause. After `work accept`, use `work status` and the protected state’s `acceptance` record for the current disposition. Acceptance does not imply a feature commit, push, merge, deployment, or publication. Operator-authorized repository publication is separate from actions the coordinator may perform.

The separate [accepted-version handoff](accepted-handoff.md) now supports `work handoff-status`, `work review-commit` and `work create-commit`. These local Git actions invoke no model and require an exact accepted candidate plus a separately reviewed parent, source/tree, index, message and author. `work accept` itself still creates no commit; historical acceptance is preserved through a distinct commit receipt.

## Bounded check feedback and approved extensions

The approved [continuation scope](work-continuation-scope.md) adds two narrowly related capabilities. Host-captured check diagnostics reach a later engineer/QA invocation; this is not an interactive check tool inside a running role. Output remains untrusted diagnostic data and cannot grant commands, credentials or broader permissions. The excerpt budget is 4,096 source bytes per stdout/stderr stream, 32,768 total excerpt bytes and at most four recent checks. Output identity capture reads at most 8 MiB per file; oversized logs are unavailable for verified excerpts. Raw logs stay private in Git metadata. Changed, unavailable or unsafe output is identified explicitly rather than presented as verified evidence. Legacy records without captured output integrity metadata cannot supply verified excerpts.

A run stopped specifically by its call/fix limits can prepare a limit-only extension:

```sh
python3 bin/delivery work extend --target /path/to/product --id feature-1 \
  --max-invocations 9 --fix-limit 3 --reason 'One additional in-scope repair'
python3 bin/delivery work approve-extension --target /path/to/product --id feature-1 \
  --extension-hash '<displayed-extension-hash>' --actor '<human-operator>'
python3 bin/delivery work resume --target /path/to/product --id feature-1
```

Read the generated extension JSON/Markdown before approving. It binds the original scope and definition, current source candidate/checkpoint, used/current/proposed absolute limits, reason and next action. Preparation and approval launch no role or check. Approval records extra authority; a separate resume executes it. Status distinguishes original bounds, effective approved bounds and consumed totals. There is no automatic increase.

An extension never rewrites the original request, proposal, scope approval, checks, network mode or timeout. Totals stay cumulative, with hard ceilings of 20 role invocations and 5 fixes; a budget cannot be reduced and at least one must increase. Original execution/check events remain evidence. Broader scope changes need a separately reviewed workflow. Local actor attribution still does not authenticate a person's identity.

A pending fix consumes one fix round when scheduled. A role-call stop resumes its pending role rather than repeating completed phases. Stale candidate/checkpoint approvals, changed review artifacts, repeated approval and concurrent mutation are refused. Acceptance, uncertain in-flight execution, missing prerequisites and execution/integrity failures cannot be bypassed. Ambiguous old limit blocks are refused rather than inferred.

Existing runs without these fields keep their original scope rendering and policy. Downgrading to a runtime that cannot validate approved extensions is unsupported: preserve their records and use a capable runtime. See the [focused QA evidence](work-continuation-qa.md) for actual verification and remaining limitations.


## Supplemental host verification

A QA prerequisite may need observations outside the original frozen check recipe, such as an actual desktop session. The operator can register a reviewed bounded helper through `work verify-register`, then explicitly invoke `work verify` or the dashboard Run verification action. Registration freezes helper bytes, executable identity, declared effects/checks, timeout, candidate and blocker. It adds no role calls and changes neither the frozen check definition nor scope approval.

The helper writes typed progress and observations/artifacts into protected attempt metadata. Passing requires all reviewed observations, successful execution, unchanged candidate and valid artifact hashes. Configured verification cannot be bypassed by free-text `resume`. `continue-verified` validates the receipt and returns to the existing independent QA role; QA still judges the approved criteria, remaining budgets stay cumulative, and acceptance remains human. Evidence is revalidated before QA dispatch and candidate acceptance. Failed/interrupted work never replays automatically; a dead uncertain helper requires explicit recovery after process inspection.

GUI and CLI/chat share attempt identity and capture/cancel controls. A live recorded helper may be observed across clients without claiming the original QA role is running. The current native adapter uses guided owned-window capture/OCR and local listeners; its capability-only probe is blocked/nonverifying by design. [Usage](host-verification.md) and [QA](host-verification-qa.md).
