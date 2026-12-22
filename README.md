# product-realization-system

A reusable, automated software delivery system. It carries a full product lifecycle —
discovery through outcomes — as **executable assets** rather than as a written methodology,
and is **installed into** a target repository rather than copied into it.

Status: **local delivery framework with real three-role coordination**. `delivery work`
executes bounded agent work and observed checks in a separate product repository,
with scope and acceptance stops. One real CLI feature has reached human acceptance; the run and its manual interventions are documented in [the pilot report](docs/exact-port-pilot.md). `delivery run` remains a sample-driven lifecycle
demonstration. Live product integrations and end-to-end release readiness must be
verified per project. Historical milestone notes are in [docs/milestones.md](docs/milestones.md).

Current evidence and remaining work: [software automation status](docs/current-status.md). The original milestone plan is historical; use the current status page for implementation claims.

## Try the local tester alpha

Start with [the colleague guide: from clone to a working local app](docs/tester-quickstart.md). It covers installation, Codex/OpenAI or Claude login, dashboard startup, building and testing a first app, human acceptance, switching accounts and troubleshooting. On macOS, install Git, Python 3.11+ and Codex CLI for protected checks; install Claude Code as well if you choose its model account. Sign in with the CLI you selected. The launcher prepares this checkout's environment, checks readiness and opens the correct browser session. MIT licensing is in [LICENSE](LICENSE).

Choose an existing CLI account without finding a config file: `./start --ai codex` or `./start --ai claude`. Stop the previous dashboard after its active work finishes, then relaunch; the running connection is shown under **AI connection**. `./start --ai openai-api` selects separately billed API usage and requires `OPENAI_API_KEY` in the terminal. See [switching connections and locating profiles](docs/tester-quickstart.md#switch-between-existing-cli-accounts).

Explicit OpenAI API, OpenRouter and bounded Claude Code profiles are available through `--execution-config`. Codex remains required for protected local checks. Claude profiles use bounded source snapshots, validated edits and disabled model tools. The macOS organization runtime supports work accounts while externally confining the CLI and its managed customizations; see [Claude work accounts](docs/claude-organization.md) for prerequisites and current evidence. API-key presence is not live account/model compatibility. See [browser verification and Claude support](docs/browser-self-service.md). The tester branch is `main`; see [alpha release review](docs/alpha-release-checklist.md) for its evidence and remaining limits.

The repository is public. Colleagues can clone and pull without an invitation; this does not grant push access to this repository. Follow the [tester quickstart](docs/tester-quickstart.md) from `main`.

## Requirements

Python 3.11+, standard library plus two dependencies (`PyYAML`, `jsonschema`): `pip install -r requirements.txt`. `./start` handles an isolated environment and a managed Playwright/Chromium installation for the tester flow (`--no-browser` skips browser setup for CLI/API-only work); `delivery doctor` checks runtime prerequisites without a model call.

## The claim this repository has to earn

> It can be applied to another repository without copying a bespoke setup, and without
> inheriting the previous project's assumptions.

Everything in the layout below bends around that one sentence. The test of it is not an
argument, it is M2: applying the system to a second, differently-shaped project and
measuring **how many lines of the core had to change**. A core that needs surgery to accept
project B has leaked project A's assumptions, and that number is reported rather than
smoothed over.

## Layout

| Path | What lives here | Changes per project? |
|---|---|---|
| `lifecycle/` | the seven stages as declarative definitions | no |
| `roles/` | agent role prompts, one per role a stage names | no |
| `skills/` | portable skill packages — a procedure more than one role performs | no |
| `templates/` | one per artifact a stage declares as an output | no |
| `gates/` | each gate's criteria, with a stable id per criterion | no |
| `policies/` | guardrails, spend rules, and where a human decides | no |
| `evidence/` | event schema and the ledger generator | no |
| `adapters/` | orchestration and forge bindings | no |
| `config/` | the schema that target-repo configuration must satisfy | no |
| `tools/` | the checks that keep the above honest | no |
| `tests/` | cases the checks are themselves tested against | no |

And in the **target** repository, the only project-specific surface:

```
<target-repo>/
  .delivery/
    config.yaml        # the one file that differs between projects
    overrides/         # project-specific prompt/template overrides, if any
    evidence/          # this project's evidence trail (JSONL)
```

## Architecture decisions

The design is recorded as ADRs, not as prose in this README. Read them in order:

- [ADR-0001 — the core/config seam](docs/adr/0001-core-config-seam.md)
- [ADR-0002 — the orchestration port](docs/adr/0002-orchestration-port.md)
- [ADR-0003 — the evidence trail is the measurement system](docs/adr/0003-evidence-trail.md)
- [ADR-0004 — no hard-coded repository identity](docs/adr/0004-no-hardcoded-identity.md)
- [ADR-0005 — the human release decision is not configurable](docs/adr/0005-release-decision-is-non-configurable.md)
- [ADR-0006 — human decision points are declared, and unplanned ones are the measurement](docs/adr/0006-human-decision-points.md)

## How the layers connect

`lifecycle/stages.yaml` is the only document that declares anything. Everything else is
pointed at from it, and `tools/validate.py` fails CI if a pointer leads nowhere — so the
lifecycle cannot declare content the core does not have, which is exactly what it did
before M1-5.

```
lifecycle/stages.yaml
  role           -> roles/<role>.md                  six prompts, platform-neutral
  outputs        -> templates/<output>.md            twelve, one per declared output
  gate.spec      -> gates/<gate>.yaml                criteria, each with a stable id
  human_decision -> policies/human-decisions.yaml    required, optional, and the taxonomy
```

A gate result cites a criterion as `<gate-id>/<criterion-id>` —
`verification/ci-green-on-head`. Templates cite the criteria their sections satisfy, role
prompts cite the criteria they must clear, and an evaluation produces one verdict per
criterion against [`gates/gate-result.schema.json`](gates/gate-result.schema.json).

Those verdicts roll up to the gate's outcome in [`delivery/gates.py`](delivery/gates.py) —
computed, never chosen, and `tools/validate.py` rejects a result whose outcome does not
follow from its own criteria. **A skipped criterion never rolls up to `pass`.** A skip is
recorded, with the reason, and the gate reports `blocked`; a gate that could not evaluate a
criterion has not been passed, it has been left unfinished. The alternative makes every
blocking gate optional — including the one whose verdicts the human release decision reads.

Whether a gate blocks is the **project's** call, not the core's: a project may make any gate
but `release` advisory in its `.delivery/config.yaml` (ADR-0001), and that resolved value —
not the core gate file's — is what the result is rolled up under. One function computes it
([`delivery/stages.py`](delivery/stages.py) `effective_gate`), so what `delivery status`
shows you, what `.delivery/generated/stages.resolved.yaml` dumps, and what validation judges
a recorded result against cannot drift apart.

## Real product work: `delivery work`

`delivery work` coordinates real local agent executions against a **separate product
Git repository**. It reuses the role prompts and templates, saves a concrete scope
proposal, pauses for its exact approval, then runs engineering, observed project
checks and independent QA. It permits two fix rounds and seven agent calls by
default and stops at a candidate-bound human handoff. It does not merge or deploy.
The `delivery run` demonstration below still generates sample inputs; do not use
that command over actual product documents.

Requires the installed local Codex CLI and its existing login (`codex login status`).
No new API key or Paperclip server is required. Normal authenticated service usage
still applies; process/call limits are not a dollar-denominated budget control.

```sh
bin/delivery work start --target /path/to/product --id feature-1 \
  --request-file /path/to/request.md \
  --check '["python3", "-m", "unittest"]'

bin/delivery work status --target /path/to/product --id feature-1

# Read the saved brief/scope/plan, then approve only its displayed hash:
bin/delivery work approve --target /path/to/product --id feature-1 \
  --scope-hash <displayed-hash> --actor <human-operator>
```

Checks are operator-defined argument arrays, run in the local command sandbox;
agent-proposed commands are never executed. Reports are claims, not test evidence.
Logs, approvals and resumable state live under the product's **Git metadata** at
`delivery-work/<id>`, protected from the engineer's normal workspace writes. They
remain local/private; export only reviewed deliverables, never raw private logs.
`--actor` is local operator attribution, not an authenticated-person identity claim.

A normal pause or pending extension review exits 2. Extension approval also exits 2 pending explicit resume. Other blocked/interrupted runs exit 1; invalid input or identity
drift exits 3. `work resume` preserves limits and does not retry blocked calls
without an explicit prerequisite-resolution reason. Interrupted execution requires
inspection and explicit `work recover`; do not blindly retry possibly partial work.
Failed host checks provide bounded, integrity-checked diagnostic excerpts to the next engineer/QA invocation. The logs are diagnostic data and grant no extra permissions.

A limit-blocked run can request extra cumulative capacity without changing its approved scope or check policy:

```sh
bin/delivery work extend --target /path/to/product --id feature-1 \
  --max-invocations 9 --fix-limit 3 --reason "One additional in-scope repair"

# Read the generated extension artifact, then approve its exact hash:
bin/delivery work approve-extension --target /path/to/product --id feature-1 \
  --extension-hash '<displayed-extension-hash>' --actor '<human-operator>'

# Approval records authority; this separate command starts the pending work:
bin/delivery work resume --target /path/to/product --id feature-1
```

Extensions retain consumed counts and original scope/definition; absolute totals cannot exceed 20 role calls or 5 fixes. Accepted work, interrupted execution and non-limit blockers cannot use this path.

See [the coordinator contract](docs/automation-coordinator.md) and
[ADR-0009](docs/adr/0009-local-agent-execution-boundary.md).

## Local project dashboard

For the supported Jul-quiz profile, [software completion and event checks](docs/software-completion-event-readiness.md) are separate: finish independently verified software while keeping venue checks visibly pending, then use **Checks & history** for explicit version-bound retests.

Each project opens with a readable overview of **Needs you**, **Working now**, **Up next** and **Completed**. Tasks use human titles and explain the next action. Their workspace separates **Overview**, **Activity** and **Changes & verification**, with original attempts under History. See [reading project progress](docs/readable-board.md).

Start with **Recommended next step**. Each task explains what happened, whether you or the factory acts next, and where to continue. Accepted results offer **Try and save accepted version** for supported previews and exact local commit review. Recorded commits remain separate from publication; **Choose next task** returns to the project queue after saving.

The overview separates **Needs you**, **Working now** and **Up next**; completed/closed history stays available under disclosure. Saved tasks lead with their next controls and keep editing/history in disclosures. Review buttons distinguish opening a section from the later AI or publication decision. On narrow screens, use the project selector. **Delivery & GitHub** groups controls into **PR & feedback**, **Share changes**, **Local update** and **History**; switching sections changes no files and contacts no service. See [the journey review and improvements](docs/journey-design-review.md).

A local control room shows explicitly registered projects, a durable task backlog and pending reviews. **Add task** opens a [project conversation](docs/task-discussions.md): describe an idea, ask for suggestions or explore what could be built next. Each explicit message requests a bounded read-only reply. Apply/edit a draft and **Save task** without starting delivery, or use **Write task myself** for direct entry. **Plan task** uses a reviewed project check profile and starts the existing coordinator, retaining its exact scope/candidate/extension approvals. The New project wizard starts supported projects and their first feature; CLI work creation remains available.

```sh
.venv/bin/python bin/delivery dashboard \
  --project 'Project A=/path/to/project-a' \
  --project 'Project B=/path/to/project-b' --port 8765
```

Open the launch URL printed in the terminal. The server binds only to 127.0.0.1 and uses a per-launch capability; the page removes its fragment from the address. It exposes curated summaries rather than private raw logs. Actions run through one bounded background worker, and restarting never replays work.

Plan task opens a live activity pane with observed stages, commands, bounded output and coordinator events. It follows planning through human approvals, engineering, checks and QA; saved activity remains available after refresh. See [activity verification](docs/run-activity-qa.md).

Start with **Recommended next step** on the project overview: it shows the existing priority decision, who acts next and why. Task-header buttons open reviews; their nearby text explains the separate action's AI effect. Completed tasks keep call totals under Details and long QA summaries under a disclosure. Finished notices name their project/task and can be dismissed without returning on the next poll. See [reading the board](docs/readable-board.md).

**Delivery & GitHub** lists the project's recorded accepted deliveries and PRs. Select the right delivery to inspect acceptance → local commit → PR → observed merge → local update, with current local HEAD separate from history and timestamped GitHub observations. Check GitHub explicitly, then use the existing exact publication or fast-forward update review. See [the project delivery desk](docs/project-github-handoff.md).

For a selected recorded PR, **Check PR readiness** reads draft status, CI checks, reviews and conflicts without changing GitHub or requesting AI work. Separate exact dashboard reviews can mark a draft ready and merge normally with explicit author identity and expected-head guards; GitHub rules remain authoritative and partial/unknown CI stays unknown. Merge never pulls source automatically. See [the complete GitHub journey](docs/dashboard-github-completion.md) and [PR readiness](docs/pr-readiness.md).

To address failed CI or requested changes, use **Read PR feedback → Plan a fix**. This prepares an editable saved conversation without an AI call. Saving, planning, scope approval and accepted-fix publication are separate steps; the reviewed update targets the same PR branch. See [PR feedback fixes](docs/pr-feedback-fixes.md).

New dashboard scopes include a criterion-by-criterion verification-planning review before engineering approval: proposed observations, current capability context, prerequisites and explicit manual/device work. The adjacent allowance advisory separates minimum engineering/QA from likely verification follow-up and optional repair assumptions using actual used/current/remaining totals. Plans are not proof, shortfall advice grants no extra budget, and **Request changes** remains the explicit way to steer the scope. Legacy saved proposals and frozen reserved definitions keep their hashes/approval rules; direct/CLI callers retain legacy behavior unless opted in. See [verification-aware planning](docs/verification-aware-planning.md).

If the proposed scope misses your intent, open **Request changes**, enter your feedback and choose **Request revised scope**. This requests one planning reply within the run's existing call allowance. Review the revised proposal before separately approving engineering. Previous proposals and attributed feedback remain in **Scope revision history**. See [scope revisions and CLI use](docs/scope-revisions.md).

Configured verification blockers offer **Run verification**, guided **Check this step**/cancel controls, and **Continue to QA** after candidate-bound evidence passes. The native port-filter check uses a freshly built app, owned loopback fixtures and window capture/OCR; native interactions are guided when automated input is unavailable. The same attempt can be controlled from the CLI/chat. See [host verification](docs/host-verification.md).

See [usage and boundaries](docs/local-dashboard.md), [task planning](docs/project-backlog.md), [dashboard verification](docs/local-dashboard-qa.md) and the [accepted second-product pilot](docs/family-calendar-reuse-pilot.md).

## First-run reliability

First-run reliability work adds selected-runtime no-model preflight, credential-free execution-route binding for new runs, specific browser-plan errors and an evidence-aware QA retry gate. New generated browser plans use 12 cases × 12 steps, with a separate 96-action total bound, map exact criteria to observed cases and list omissions; legacy reviewed plans keep their identities. A repeated passing receipt alone cannot establish new coverage. Only positively confirmed not-started work avoids a charged role call; ambiguous execution remains charged. Implementation and final QA status are tracked in [first-run reliability](docs/first-run-reliability.md).

## Timed checks, clipboard checks and exhausted work

New browser plans add bounded virtual-clock advancement and a per-case in-memory clipboard API so timers, clearing and unavailable-message behavior can be observed without changing the OS clock or touching the user clipboard. Legacy reviewed plans stay unchanged; the 12×8 action bound, coverage and evidence gates remain. Stopped exhausted runs can explicitly close as **Not accepted**, then separately save a linked follow-up draft without resetting history/budgets or starting a model. Focused independent browser/closure and desktop/narrow QA passed; the broader regression gate is tracked separately. See [semantics, closure and colleague handoff](docs/timed-verification-closure.md).

Stopped work with approved calls remaining can be explicitly **Retired** without acceptance; source, evidence and spent capacity stay preserved. Active, interrupted or acceptance-pending work cannot be retired. Exhausted work keeps its separate **Close as not accepted** action. See [retirement and closure](docs/timed-verification-closure.md).

## Implementation complete, verification pending

Engineer handoffs now distinguish real implementation blockers from structured pending host checks, native verification and independent QA. An implemented report with empty blockers proceeds to the unchanged verification gates. Contradictory handoffs stop for explicit review and a reasoned **Request corrected handoff**, within the same scope and approved call budget. No pending observation becomes a pass, and historical reports stay unchanged. See [the report contract and limits](docs/engineer-handoff.md).

## Missing evidence before more capacity

When current QA still needs observations, task guidance leads with the exact evidence gap and **Review verification setup**, rather than a budget extension or successful-action banner. The read-only packet and **Download setup request** show the candidate/check context, missing or ineligible helper state and a concrete operator setup request; it does not pretend an unregistered native check can run. **Capacity and closure options** remain available secondarily under their existing authority. Independent read-only/HTTP and 44 desktop/narrow observations passed; the original task stays paused with its native evidence still missing. See [the next-step guide and limits](docs/evidence-first-next-step.md).

## Native Copy PID verification

Copy PID verification uses reviewed, candidate-bound helpers: a labelled same-source fixture for exact paste and isolated two-second feedback, plus the actual CLI/GUI against owned loopback listener PIDs. Registration launches nothing; the user explicitly starts native verification in the dashboard. Copy PID replaces clipboard text; only explicit guarded paste reads it. Existing screenshot permission is required, with no Accessibility input or permission grant.

**After an engineer fix, earlier successful evidence remains in history and cannot verify the updated app.** The [fresh verification flow](docs/native-copy-pid-refresh.md) collects both fixture and real-process evidence for the new candidate in one guided run, using the reliable timing recorder. An operator must review and register the current candidate's setup before **Run verification** becomes available. Do not retry an old recipe or increase AI capacity to repair a stale receipt. QA continuation and acceptance remain separate.

See the [original fixture guide](docs/native-copy-pid-verification.md), [live-process guide](docs/native-copy-pid-live-repair.md) and [timing repair](docs/native-feedback-timing-repair-scope.md) for the individual adapters and their historical implementation evidence. Other native capabilities remain operator handoffs; no generic automatic verifier catalog is claimed.

## After acceptance

Accepted tasks offer managed temporary previews for supported web/API starters, bounded logs and owned Stop/Restart controls. **Review changes** shows the full accepted candidate against HEAD; **Create local commit** saves an exactly reviewed version without pushing or changing historical acceptance. Existing staged work is preserved through refusal. See [the handoff guide](docs/accepted-handoff.md).

## Add a package for a JavaScript feature

React/Vite, Next.js and Node API tasks can declare up to four new runtime or development packages with exact versions and a reason. **Prepare dependency review** contacts the public npm registry to prepare the pinned manifest/lock graph; it does not install into the project. Normal scope approval and a separate exact graph/install approval are required before the reviewed project-local installation. A verified receipt refreshes the protected dependency record; **Resume** then starts engineering within the original scope and budgets.

This first slice adds packages only. Upgrades, removals, Rust dependencies, alternate registries, package lifecycle scripts and global installs remain unsupported. Manual manifest or installed-byte changes do not authorize a refresh. See [the workflow, recovery and limits](docs/dependency-updates.md); final verification of this new slice is recorded separately from earlier starter checks.

## New project from the browser

Configure an existing workspace, then use **New project** to save an idea, review exact local setup and authorize the starter. The factory registers the project and plans its first feature; existing scope/check/QA/candidate decisions continue in the same interface.

```sh
.venv/bin/python bin/delivery dashboard --workspace '/path/to/projects' --port 8765
```

The wizard recommends a setup from your saved idea and explains its choice. You can override it with Python web, Rust CLI, React/TypeScript with Vite, Next.js/TypeScript, or a Node.js/TypeScript API. **Check requirements** shows installed tools, missing versions and official installation guidance; missing requirements block creation. The factory installs only the reviewed project dependencies after exact setup approval. Each starter has a protected build/unit/smoke recipe. See [choosing a setup and prerequisites](docs/project-profiles.md). Saved ideas, setup progress and registered projects survive restart; startup does not replay work. Existing destinations are never overwritten. See [the flow and configuration](docs/project-intake.md) and [verification/live-pilot status](docs/project-intake-qa.md).

## Publish an accepted change as a draft pull request

After **Create local commit**, use **Delivery & GitHub** to set up a missing personal repository, or review the existing verified destination/fork. New-repository setup defaults to private and separately reviews explicit visibility, baseline/history and remote effects; it never infers an app repository from a username. Publishing a later accepted change still needs its exact branch/commit/PR review and separate **Publish branch and open draft PR** confirmation. Setup, publication, draft readiness, normal merge and local update have distinct reviews and read-only interruption reconciliation. See [the complete GitHub journey](docs/dashboard-github-completion.md) and [publication details](docs/github-handoff.md).

After a PR merges, choose **GitHub updates → Check GitHub → Review update → Update local project**. This separately reviewed sync only fast-forwards a clean local project; inspection fetches into isolated storage. Dirty or diverged history stops for manual handling. Old acceptance remains historical and remote changes do not inherit its QA result. See [the sync guide](docs/github-sync.md).

Handoff steps acknowledge the click immediately and show observed working stages with repeat actions disabled. Genuine inspection/recovery appears after a stopped or unconfirmed operation, rather than flashing during an owned live worker. See [live handoff progress](docs/handoff-progress.md).

## Running the lifecycle: `delivery run`

Every lifecycle demonstration before PRO-43 was a hand-written, uncommitted Python script, and
none of them drove all seven stages in one run. `delivery run` is the one command:

```
bin/delivery run --target <path> --work-item <id> \
  --answer requirements=approve --answer release=approve
```

Against a bare target (no `delivery apply` needed first — `run` falls back to the core's plain
stage definitions when `.delivery/config.yaml` does not exist yet), this drives discovery
through outcomes, in declared order, against the real stage runners in
[`delivery/runners/`](delivery/runners/) — the same `delivery.stage_runner.run_stage` machinery
every other entry point uses — and prints one line per stage:

```
delivery run: work_item=demo-1 commit=b92ba5f2f61dfa7f436e231c007a03bced8e6793

  discovery      exited        outcome=pass
  requirements   exited        outcome=pass
  architecture   exited        outcome=pass
  implementation exited        outcome=pass
  verification   exited        outcome=pass
  release        exited        outcome=pass
  outcomes       exited        outcome=pass

run: complete — 7/7 stages accounted for (7 ran and passed, 0 already done, 0 disabled)
```

`requirements` and `release` each carry a required human decision (ADR-0005), so a run with no
`--answer` for one of them stops there instead of guessing:

```
  discovery      exited        outcome=pass
  requirements   PAUSED        Approve the requirements and success measures for 'sample
                                change'? (approve | approve-with-changes | reject)

run: paused at 'requirements' awaiting a human decision — re-run this same command with
--work-item demo-1 --commit b92ba... and --answer requirements=<option> to continue
```

(exit code `2`). Re-running the **same command** with `--work-item` and `--commit` unchanged
and that stage's `--answer` now supplied resumes from exactly that point — stages already
closed in the trail *for that same commit* are never redone, and a decision already answered is
never asked again (PR #16, PR #21's pause/resume paths; `delivery/run.py`'s module docstring has
the detail). A stage whose gate does not pass (`fail` or `blocked`), or a rejected decision,
stops the run the same way a missing answer does, but with exit code `1`. The completion line
breaks the count down by what actually happened to each stage — ran and passed this invocation,
already done from an earlier one, or disabled in this project's `.delivery/config.yaml` —
rather than reporting one number that reads as "N stages ran" when some of them did not run at
all.

**Completed-stage reuse is bound to the candidate commit, not just `--work-item` (PRO-49, board
rejection of PR #22's first round).** A `--work-item` that **completed** at commit A and is then
re-run with a *different* `--commit` (explicit, or derived from a changed `--work-item` default)
is refused outright, naming both commits — exit `3`: the mismatch is caught by reading the trail,
stage by stage in declared order, the moment an already-*closed* stage's recorded commit
disagrees with the new one. If every stage reached up to that point is also already closed (the
ordinary case), the trail is untouched and no stage runner is called at all. That is not
guaranteed, though, for a stage that was **disabled** when the work item completed and has since
been **re-enabled** (a `.delivery/config.yaml` change between the two invocations): that stage
was never closed, so this check has nothing to compare it against and does not stop there — its
runner *is* called, for real, and may write its own `stage.entered`/`artifact.produced`/
`gate.evaluated`/`stage.exited` evidence to the trail before a later, already-closed stage is
reached and the mismatch is finally found. The trail is append-only (ADR-0003): whatever that
earlier stage wrote in this run stands regardless of how the run then ends (PRO-55, round 5 on
PR #22, correcting an earlier, too-strong "trail untouched" claim at this same spot). None of
that changes why the mismatch is refused at all: a human decision captured for commit A
(`requirements`'s or `release`'s approval) must never be read as satisfying the same decision for
commit B, and the only way to guarantee that without inventing a second notion of "the same work
item" is to refuse the mismatch rather than quietly re-run or quietly reuse. A `stage.exited`
written before this check existed, with no commit recorded at all, is treated the same as a
mismatch — not as a free pass — for the same reason.

A `--work-item` **paused mid-way** at commit A — a human decision still open on some stage — and
then resumed at a *different* commit is refused the same way, exit `3` — and "trail untouched" is,
as above, the ordinary case rather than a guarantee: a stage disabled-then-re-enabled ahead of the
paused one can still have written real evidence before the refusal is reached. The guarantee
underneath is narrower than "no stage called" in a second way, too: the paused stage's runner
*is* entered (`stage_runner.run_stage` is reached and begins resuming it) before the refusal,
because only the trail it is about to resume from tells it the candidate changed. What is
actually guaranteed, there and in `delivery/cli.py`'s own commit-bind check on the `--answer` it
is about to hand that runner (PRO-51, fix round 4 on PR #22 — the eager per-stage answer this CLI
applies before calling the runner at all is commit-bound the same way, so it refuses before
writing either), is that **this check writes nothing of its own** — not a new `stage.exited` for
the stage it refuses to resume, not the `--answer` to the trail, not to `FakeAdapter`'s sidecar
answer file. That is not "the stage is never called," and it is not "nothing in this run was
written" either: an earlier stage, reached before the paused one, may already have written real
trail evidence, and the trail is append-only, so that evidence stands regardless of this refusal.
Run a changed candidate under a **new `--work-item`**; it gets its own trail scope and its own
approvals, same as always.

Exit codes: `0` complete, `1` a gate did not pass or the command line was rejected (a bad
`--answer` or `--commit`), `2` paused awaiting a human decision, `3` an unexpected error (a
corrupt evidence trail, a `--commit` that disagrees with this work item's trail, or any other
case this loop or a runner refuses to guess past rather than resolve). `3` is deliberately
distinct from `1`: a corrupt trail and a gate that failed as designed are not the same outcome,
and reading only `$?` must be able to tell them apart.

**A rejected decision is terminal for that work item, at that commit.** `requirements` and
`release`'s `stage.exited` with `outcome=fail` — what a `reject` answer records — is, like any
other closed stage, never redone *for the commit it closed at*: the next invocation at the same
commit sees `requirements` already closed and reports `already done outcome=fail`, then stops
the run the same way a failing gate does. (The same invocation at a *different* commit is
refused outright per the commit-binding rule above, not reported as `already done`.) Answering the
same `--work-item` with `--answer requirements=approve` after that does **not** reopen it — the
new answer is never looked at, because the loop only calls a stage's runner when the trail has
no `stage.exited` for it yet, and `fail` is as closed as `pass`. This may well be correct for an
append-only evidence trail — a decision, once recorded, is not something a later `--answer`
should be able to overwrite — but it is currently silent: nothing in the CLI's output says a
work item has reached a dead end versus merely needing an answer. There is no recovery command
in this slice (out of scope for PRO-47 by design — the fix for a silent dead end is making it
visible, not building an undo for a trail that is append-only on purpose); the manual recovery
is to re-run with a **different `--work-item`**, which starts a fresh trail scope with no
decision recorded against it.

This slice runs against the fake orchestration adapter and a fake forge (no network, no real PR
or CI) — wiring a real adapter is a later slice's job, not this command's.

## Remaining validation

The local coordinator has delivered accepted product changes, reused the flow across product types, and completed a Claude Team first-app rehearsal with actual browser evidence. Another machine, live OpenRouter/model compatibility, additional platforms and deployment readiness still need their own verification. New starter build checks are distinct from live-model product delivery. See [current status](docs/current-status.md) and [independent coordinator QA](docs/local-coordinator-qa.md).

## Feedback from real products

Each real delivery should feed observed reusable fixes and missing automation back into this framework. See [product feedback](docs/product-feedback.md) for the contribution/verification loop and the distinction between recorded lessons and verified automation. For a separately hosted test build, use the [hosted deployment evidence guide](docs/hosted-test-deployment.md); deployment does not rewrite factory acceptance or pending physical checks.


For product checks that create local socket fixtures, `delivery work start` accepts `--check-network loopback`. The default remains `none`. The policy is operator-selected and frozen into scope approval; managed sandboxing continues to deny external traffic and protect Git metadata. This does not change role-command permissions. See [local socket check contract](docs/automation-coordinator.md#local-socket-fixtures-2026-11-24-extension) and its independent QA evidence.

When QA reports both source failures and missing observations, **Request source corrections** routes the recorded findings to engineering within the existing allowance. It preserves the evidence checkpoint and validates the original approval separately from the current candidate. See [source corrections](docs/qa-source-corrections.md) and [independent QA](docs/qa-corrections-qa.md).

A separate operator review can defer exact **low** QA findings only on an unchanged candidate with every criterion and frozen check already observed passing. It preserves those findings, requires another independent QA invocation, and changes no scope, source permission or budget. Default behavior stays strict. See [the review boundaries](docs/qa-finding-dispositions.md), [independent verification](docs/qa-dispositions-qa.md) and [the real Todo pilot](docs/factory-todo-real-pilot.md).

For Jul-quiz QA, use the four-stage **Test & verify** workspace: **Check version → Try the app → Record your test → Send to QA**. Notes autosave while testing; **Finish testing and save observations** captures the actual link/QR, stops the owned app and saves only confirmed tests. A phone test can be saved while the office display remains pending. If reopening invalidates saved check identities, **Re-run approved project checks** saves fresh sandboxed results without spending an AI step; prepare fresh technical verification next. See [the dashboard guide](docs/guided-test-verify.md).

Other eligible Python web candidates retain their existing review-preview controls. Phone exposure always needs its own exact private-network review; no app readiness check substitutes for a real phone or projector observation. See [preview and network details](docs/dashboard-review-preview.md).


### Recover a blocked run from the dashboard

Open the task's current run and follow **Do this next**. Its current instruction, required review and fields, and actual action appear together. Read the action's stated consequence before submitting; opening or reading the task starts nothing. **Full details** retains the broader recovery controls, saved history and **Other ways forward** alternatives. **Back to next step** returns to the current focused action.

Mutation requests show **Sending request** immediately, before the server replies. The clicked dependency action, its section and the global work notice show loading feedback; conflicting submissions are disabled while navigation remains available. Once the server acknowledges the request, the notice follows the observed job. A stale poll cannot dismiss that pending state. Errors never automatically replay an action. See [action-feedback scope](docs/action-feedback-scope.md).

If an approved locked/offline Cargo check reports a missing cached dependency, choose **Review missing dependencies**. Inspect the existing lockfile graph and public-registry/cache effects, enter your name and explicitly choose **Download reviewed dependencies**. Then choose **Retry approved checks**. These are separate operations: restoring the cache is not a passing build, and the retry uses the unchanged frozen sandbox/network policy without an AI step or repair round. Passing checks pause before verification/QA. Existing consumed repairs remain in history. Unsupported registry, manifest or Cargo configuration remains blocked rather than silently broadening permissions. See [the bounded recovery scope](docs/check-prerequisite-recovery-scope.md) and [local validation and limits](docs/check-prerequisite-recovery-qa.md).

For NoShitSherlock's reviewed **Remember my last-used GUI filters** task, material source findings lead to **Review source repair**. Review the exact findings, three permitted product files and unchanged ten criteria, then separately approve the six-step/two-repair cumulative allowance and request the repair. Approval starts nothing. The one engineer repair runs the frozen checks and pauses before independent QA.

Next use **Prepare automatic verification review → Register reviewed verification → Run verification**. Preparation and registration start no native test or AI call. Running the exact helper uses isolated preferences and a controlled, nonempty inventory to exercise production egui controls at wide and compact sizes, reconstruct the app, and compare the immutable baseline with the repaired candidate. It uses no AI step or repair round. This is an equivalent desktop harness: it does not open a macOS application window or establish general physical-desktop behavior. Review its actual results, then separately choose **Continue to QA** (a separate independent QA step). Failed, incomplete or stale observations remain blocked; a passing helper is not acceptance. Generic Resume and source-correction actions cannot bypass the prepared contract. See [the repair and verification scope](docs/gui-filter-automated-verification-scope.md).

For eligible LOW-severity findings, **Review a known QA limitation** shows the exact findings for the current candidate. Write a technical reason for each finding, prepare the review, then explicitly record the exact decision with your name. Changed reasons must be prepared again. This does not pass failed acceptance criteria, waive higher-severity findings or accept the candidate. A fresh independent QA review is still required. If no QA step remains, prepare and separately approve the exact one-step allowance; repair rounds and the absolute ceiling remain enforced. Then explicitly continue to QA, without a generic prerequisite-explanation field.

The delivery record distinguishes acceptance, a matching source commit, a verified push and deployment evidence. An absent factory deployment record means **not recorded**, even if an operator has deployed the product separately. Earlier accepted versions and observations remain historical when the candidate changes. See [the scope and acceptance conditions](docs/blocked-run-recovery-scope.md) and [validation evidence and limits](docs/blocked-run-recovery-validation.md). Closing a run without acceptance preserves its evidence and does not mark its criteria passed.

To save an accepted version locally, open **Delivery & GitHub**, choose its accepted-version row, then **Review accepted task and local save**. Review the full changes, message and author before the separate **Create local commit** confirmation. A new project can make its first commit here; no baseline commit or GitHub repository is required.


If planning itself fails before recording a proposal and the source is unchanged, **Review a fresh planning request** opens a candidate- and failed-attempt-bound retry. It requires your name and explicit confirmation, uses one existing AI step, and preserves the failed attempt. It cannot retry changed source, an in-flight role, another phase or an exhausted allowance. Runtime readiness runs again before the fresh request. The current Codex adapter recognises only narrowly defined recoverable CLI reconnect notices followed by a verified final completion; unknown errors and incomplete/failed streams remain failures.

During actual provider-capacity waits, activity reports **Waiting for AI capacity** instead of active implementation. The view clears when real progress arrives. **View activity** is navigation and remains available while work runs; execution decisions remain guarded.

### Continue already approved work

A supported stopped task offers **Review automatic continuation**. Inspect the current candidate, finite allowance and any already registered verifier, then enter your name and explicitly choose **Run approved steps automatically**. The factory can run that exact machine verifier and continue to ordinary independent QA, or continue an existing approved coordinator sequence. Missing evidence, changed source, exhausted capacity and new decisions stay paused. Acceptance and publication are separate. **Pause after current operation** stops later dispatch without force-killing the current bounded operation; refresh/restart never replays work. See [automatic continuation and its limits](docs/automatic-continuation.md).


### One current task action

Open a board card to use **Do this next**. The current instruction, required fields and actual action stay together; after a recorded result, the next step appears in that same workspace. Edited/incomplete briefs show Save, then a saved ready task shows Plan. Project-check setup uses **Completed version → Review these checks → Use these project checks** and returns to the task; adoption starts no AI work. **Full details**, Activity and evidence remain available. A remembered successful name is attribution only, never automatic consent. All existing scope, source, helper, allowance and acceptance gates remain in force. See [the focused task guide](docs/next-step-desk.md) and [scope](docs/next-step-desk-scope.md).

### Interrupted dashboard work

For a stopped coordinator request with unchanged source, open the task and follow **Review interrupted work → Recover saved state · no AI work**. The factory verifies that the old process and its group are gone; enter your name and explicit consent, with an optional note. Recovery preserves consumed attempts and limits, clears prior approval and starts no AI. Continue planning or approve the scope as the next separate action. Partial source changes and uncertain process evidence remain blocked for inspection. See [recovery and its limits](docs/interruption-recovery.md).

New runs also save a protected initial source baseline so QA can independently compare the candidate’s changed files instead of trusting an engineer claim. Existing factory first runs can use a proven original approved setup snapshot; unproven legacy evidence stays unavailable. This source comparison is not browser proof or acceptance. See [source evidence and QA retry limits](docs/source-baseline.md).

The [real Factory Tally rehearsal](docs/self-service-rehearsal.md) completed actual intake, interruption recovery, two accepted app runs, browser/source/activation evidence, private PR publication, recorded informational review, normal merge and dashboard local fast-forward at 14 of 15 approved calls with zero repairs. Repository bootstrap and merge were explicit operator interventions; the new dashboard setup/merge controls have their own controlled-test evidence and do not claim a second actual publication or deployment.

Choose **Project brief** in a selected project’s toolbar to reread its saved original idea, users, first feature and setup without leaving the current task. Imported projects without a saved idea say so explicitly; reading a brief makes no AI call.
