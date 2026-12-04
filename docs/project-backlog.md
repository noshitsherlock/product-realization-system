# Project tasks and next actions

Choose a registered project, then use **Add task** to [discuss an idea or ask what to build next](task-discussions.md). Explicitly apply a proposed draft and edit its title, problem, intended outcome and priority. **Write task myself** opens direct entry. Conversation messages request bounded read-only replies; **Save task** records the idea locally without invoking an agent or planning work. Saved tasks survive a browser refresh or dashboard restart.

The project overview separates **Needs you**, **Working now**, **Up next** and **Completed**. Each task explains its current state, next action and the consequence of that action. Explicit priority orders saved work; Normal is a labelled default, not an agent's business-value estimate. Runs that have not been linked to a task remain accessible. See [the project overview and task workspace](readable-board.md).

## Plan a task

Review the project's reusable check profile first. A proposal comes from an accepted coordinator run or the factory's protected reviewed starter recipe. Inspect the exact command argument arrays, network policy, timeout, role-call and fix limits, provenance and hash. Adopting this exact profile records your local decision for future tasks; proposing or viewing it invokes no agents. An actor name is attribution on this machine, not an authenticated user identity.

**Plan task** freezes the saved task revision and adopted profile into one coordinator run. The existing locally authenticated executor invokes the product lead. Read the resulting exact scope before approving engineering. Frozen checks, independent QA and exact candidate acceptance follow the existing coordinator rules.

Refreshing or repeating Plan does not launch another run for that task. An interrupted or uncertain invocation requires inspection and the coordinator's recovery path. Editing a task or reviewing another profile cannot alter a run already created from its frozen request.

## Correct a proposed scope

Before approving a planned task, use **Request changes** to submit attributed feedback against the displayed proposal. **Request revised scope** requests one product-lead reply within the existing allowance. It preserves the frozen task request, checks, connection and limits. A revised proposal has a fresh identity and needs separate approval even when its text is unchanged. Earlier proposals stay readable in **Scope revision history**. The same task and canonical run continue; the original task is not silently rewritten or replanned as a new run. See [scope revisions](scope-revisions.md).

Revision applies only to unapproved scope awaiting review. Approved, running and accepted work requires a separately scoped task. With no planning capacity, the request is refused and the current proposal is preserved.

## Historical attempts

Link related runs beneath a task and designate its canonical run. A completed task requires actual acceptance of that canonical candidate. Earlier blocked or unapproved attempts stay accessible with their original statuses and evidence; grouping them does not approve them, retry them or reset their budgets.

NoShitSherlock's four exact-port attempts belong to one feature, **Exact port filter**, whose canonical accepted run is `exact-port-context-001`. Its accepted frozen checks are suitable for a reusable profile proposal. Prior single-run approval does not automatically adopt those checks for future tasks.

## Boundaries and verification

Task/profile records live in each project's protected Git metadata under `delivery-backlog/`; original runs remain under `delivery-work/`. The control room keeps its project registry in the configured state directory. Preserve both when restarting, with the same canonical project roots and workspace binding.

The dashboard retains its loopback-only, per-launch capability and Host/Origin protections. Browser task text cannot supply arbitrary execution commands. New check recipes outside the supported provenance need operator configuration rather than generated browser argv. Saving an idea is distinct from authorizing an agent, approving a scope, accepting a candidate or publishing code.

See the [authorized acceptance conditions](project-backlog-scope.md), [QA evidence](project-backlog-qa.md), [coordinator contract](automation-coordinator.md) and [dashboard startup](local-dashboard.md).
