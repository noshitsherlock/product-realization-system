# Browser checks and Claude Code

The default `./start` installs Playwright and its own Chromium under the checkout's virtual environment. This is separate from personal browser or Node caches. Installation needs network access and browser download space. Use `./start --no-browser` for CLI/API-only work; that mode cannot run browser verification. Run `bin/delivery doctor --check-browser` with the checkout environment to check a real browser launch.

## Complete a browser-feature review

For supported Python (`app.py --port NUMBER`), React/Vite and Next.js starters, a task blocked on missing browser observations offers **Prepare browser check**. This explicitly requests one product-lead call from the task's approved role budget. If that budget is exhausted, review the coordinator's extension request before preparing again.

Read the proposed cases and effects, enter your name, then choose **Run reviewed browser check**. The trusted runner exercises an isolated copy using declarative browser actions, records observations/screenshots and cleans up its own children. It does not use or change your real app's saved data. Preparation and verification are visible background jobs; opening or refreshing a page never starts them.

React/Vite and Next.js checks use the frozen starter serving interface, verify and copy the approved installed dependencies, then build each isolated candidate copy without installing or fetching packages. Missing or changed dependencies must be repaired through the reviewed setup; browser verification cannot authorize a new installation. Rust CLI and Node API starters use CLI/HTTP checks rather than browser plans. See [project profiles](project-profiles.md).

A successful current receipt is necessary for normal QA continuation; the evidence gate also checks whether it supplies substantively new information after a previous blocked review. On a genuine assertion failure, **Send failed check to QA** submits that exact failure for a bounded fix review. A failed result cannot authorize candidate acceptance. After code changes, **Review for this candidate** explicitly rebinds the plan, and a fresh run must produce new passing evidence. **Prepare another plan** makes another explicit model call if the plan needs to change. Native/other project types keep their existing host-verification paths.

Newly reviewed browser runs also record fixed, bounded button click-event observations around existing keyboard `press` actions. The proof includes the key, target and native (`isTrusted`) or scripted attribution; it counts both kinds so a faulty key handler calling `.click()` plus the browser default cannot hide behind an unchanged result such as Reset → 0. The observer adds no browser action, prevents no event and edits no application source. Navigation, missing observations or the 128-event per-document bound produce an incomplete interval, never an inferred pass. Event counts establish activation-event multiplicity, not arbitrary application callback counts; independent QA still combines the observations with source review. Fresh helper code is frozen only through a new explicit review/run, while earlier recipe bundles and receipts retain their original identities. QA receives compact activation facts and their substantive identity; document nonces, timestamps and absolute event sequence numbers do not manufacture progress on repeated identical runs.

When a current verified receipt supplies genuinely new evidence and the existing QA evidence gate permits another review, the next step shows the actual QA action instead of repeating the previous report's missing-evidence message. If the QA call allowance is exhausted, it shows **Prepare extension** with a suggestion of one additional QA call, unchanged repair rounds and an editable factual reason. Preparation, exact allowance approval and **Continue to independent QA** remain separate decisions. The hint is read-only and grants no budget, source or acceptance authority. Identical proof, unresolved browser coverage, required human observations and stale source still prevent this route.

## Plan bounds, coverage and repeated QA

New generated plans use schema version 3 with at most **12 cases, 12 steps per case and 96 steps in total**. The validator enforces the separate total bound; a 12-by-12 plan is not allowed to exceed 96 steps. Existing valid reviewed version-1 and version-2 plans remain readable with their original hashes. A specific validation failure is shown safely, including the observed step count and limit for an oversized plan. Cases are never silently dropped, and a model reply that actually consumed a role call remains charged even if its plan is invalid.

The plan must map exact approved acceptance criteria to case IDs or explicitly state why they are not covered. Review these declarations before execution. Planned coverage is not observed proof, and a passing plan does not establish requirements that its steps never exercised. Legacy plans without declarations have unknown coverage rather than inferred success.

QA receives bounded, integrity-checked browser/machine observation excerpts and coverage omissions, labelled when truncated or unavailable. These are untrusted evidence text, not instructions. The model's receipt of text observations is not proof that it visually inspected screenshot artifacts.

Before another QA call, the coordinator compares the substantive candidate/check/host/browser/coverage context with what QA already saw. Repeating the same observation under a new receipt ID, timestamp or actor does not answer the same blocked criterion. Such a retry stops before model dispatch and explains the outstanding or unknown coverage. A genuinely changed candidate or relevant observed evidence can permit the next bounded review through the existing receipt and source checks.

Version-3 plans now add bounded `clock_install`/`clock_advance`, `clipboard_mode` and `assert_clipboard`. Install setup controls before automatic application navigation; advances are 1–600,000 ms, at most 600,000 per case and 3,600,000 per plan. Due timers fire at most once per advance. Clipboard mode is available/unavailable/denied with isolated in-memory text, no native permissions or OS clipboard access, and copy/cut/paste fallback blocked. Text persists across reloads, frames and popups within a case; it resets for each fresh case/context. Setup steps still count toward 12×8=96. Use existing semantic assertions to prove DOM clearing and visible error behavior; a “locked” label alone does not establish empty sensitive values.

Attribute/focus/minimum-size assertion verbs and configurable viewport widths remain unsupported. Browser virtual-time and simulated clipboard results are not substitute evidence for native clipboard behavior, a specifically untested width or every intermediate interval callback. Use supported configured verification or separately scoped capability work for remaining gaps; no acceptance exceptions or automatic budget increase is added. See [timed/clipboard checks and honest closure](timed-verification-closure.md) for precise effects and current verification status.

## Select Claude Code

For the existing native CLI login, use `./start --ai claude`; switch to an existing Codex login with `./start --ai codex` after stopping the idle dashboard. Common choices need no JSON file. The examples below are for custom model/provider profiles; the [colleague guide](tester-quickstart.md) walks through initial installation and sign-in.

Codex CLI is still required for protected compile/test/HTTP checks. Claude Code can provide the model work for small text repositories. It receives a bounded source snapshot and returns structured reports plus proposed edits; built-in tools and MCP are disabled. The host validates every edit and applies them transactionally. This mode does not support arbitrary binary assets, large repositories or tool-driven shell work.

Copy the [login example](../examples/execution/claude-login.example.json) or [OpenRouter example](../examples/execution/claude-openrouter.example.json) to an operator-owned file. A schema-version 1 execution config selects one profile:

```json
{"schema_version": 1, "provider": "claude-login", "model": "sonnet"}
```

```json
{"schema_version": 1, "provider": "claude-openrouter", "model": "provider/model-id", "api_key_env": "OPENROUTER_API_KEY"}
```

The model identifiers above are examples; choose an available model supporting structured output for your account. Pass the operator-owned file with `./start --execution-config /absolute/path/to/execution.json`. Keep credential values in your terminal environment, never in the JSON file or repository. The Claude OpenRouter route uses the Anthropic-compatible endpoint; the existing `openrouter` profile uses the Codex Responses route.

The native macOS runtime now supports work accounts through whole-process confinement; subscription category alone is no longer a rejection. It preserves company policy and limits the CLI and managed hooks together. Unsupported authentication, unavailable confinement and incompatible mandatory company integrations remain explicit stops. See [Claude work accounts](claude-organization.md) and its independent QA for the credential, platform and administrator boundaries. Missing keys or a successful readiness check do not prove model compatibility; live account observations remain separate from fixture tests.

## Alpha Notes

Alpha Notes is the real first-app onboarding rehearsal. It is registered in the normal dashboard as **Alpha Notes**, with its first-feature candidate awaiting your acceptance. Refresh Projects to see it; open the first feature and its next-step review to record acceptance. Its test location and existing notes are preserved. Registration is local dashboard state and is not included in the public source checkout.
