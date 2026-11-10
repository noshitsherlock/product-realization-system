# product-realization-system

A reusable, automated software delivery system. It carries a full product lifecycle —
discovery through outcomes — as **executable assets** rather than as a written methodology,
and is **installed into** a target repository rather than copied into it.

Owned by Product Realization. Status: **M1 — the smallest working lifecycle**. Not yet
usable end to end; see [docs/milestones.md](docs/milestones.md).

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

By default this runs against the fake orchestration adapter and a fake forge (no network, no
real PR or CI) — `--answer` is how a test or a demo stands in for a human.

## Reaching a real inbox: `--adapter paperclip` (PRO-44)

`--adapter paperclip --paperclip-issue-id <issue>` switches the two human-decision pauses
(`requirements`, `release`) from the in-memory fake to `adapters/paperclip/adapter.py`'s
`PaperclipAdapter`, wired against the real control plane
(`adapters/paperclip/transport.py`'s `HttpPaperclipTransport`):

```
bin/delivery run --target <path> --work-item <id> --adapter paperclip \
  --paperclip-issue-id <a real Paperclip issue id>
```

A fresh run reaches `requirements`, opens a **real interaction** on that issue over HTTP, and
pauses (exit `2`) — there is nothing to `--answer` on the command line against this adapter
(`--answer` is refused outright if given with `--adapter paperclip`, before anything is written,
rather than being silently ignored: it has no meaning once an actual human is the one answering).
A human answers the interaction on the Paperclip issue itself; re-running the **exact same
command** — same `--work-item`, same `--commit`, same `--adapter paperclip
--paperclip-issue-id` — polls that answer, resumes from `requirements`, and carries on to
`release`, which opens its own real interaction on the same issue the same way.

**No silent fallback.** `HttpPaperclipTransport` reads `PAPERCLIP_API_URL`, `PAPERCLIP_API_KEY`
and `PAPERCLIP_COMPANY_ID` from the environment at call time and raises, naming the missing
variable (never a value), if one is absent; any failure to reach the real control plane — a
missing credential, a non-2xx response, an interaction that reached a terminal state with no
answer — propagates up through this command's existing catch-all and exits `3`, the same code a
corrupt evidence trail already does. This adapter never substitutes `FakeAdapter` on failure and
never records a `pass` it could not honestly obtain; `tools/test_delivery_run.py`'s
`case_adapter_paperclip_fails_closed_with_no_credentials_rather_than_falling_back_to_fake` plants
exactly this failure (no credentials in the environment) and checks the exit code, the error
text, and that `requirements` — the stage that actually needed Paperclip — never records a
`stage.exited` the way it would if something had quietly answered on a human's behalf.

**Known limitation, stated plainly rather than smoothed over: the forge stays fake in this
slice, regardless of `--adapter`.** `verification`'s "is CI green on the head commit" check
still runs against `FakeForge`, pre-scripted to report success — there is no real pull request
and no real GitHub Actions run behind it yet. A real-repository pilot with a real forge is Slice
C, deferred by board decision until the orchestration slice (this one) and the `run` slice
(PRO-43) have both been demonstrated working; this command does not quietly weaken `verification`
to make a real repository unnecessary, and does not pull Slice C's scope in to compensate.

`adapters/paperclip/adapter.py`'s own fix note (PRO-44) is worth restating here because it is
easy to get wrong by analogy with `--work-item`: every decision this wiring opens goes to the
**one** issue named by `--paperclip-issue-id`, regardless of `--work-item` — `work_item` is a
delivery-lifecycle label that scopes trail entries, not a Paperclip concept, and this command
never calls `create_work_item` to mint a separate issue per stage or per work item.

## What is deliberately not here yet

M0 fixed the architecture, the evidence schema and the checks; building the implementations
before the seam was agreed is how the seam gets ignored. M1 is adding them.

What is **not** here: a stage runner. Nothing yet reads `roles/`, `templates/` and `gates/`
and drives a stage from one to the next — the content exists and is checked against the
lifecycle that declares it, and a human or an agent currently carries it between stages by
hand. The orchestration adapters and the ledger generator are in flight on their own
branches.
