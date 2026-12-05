# Local project control room

The dashboard is a browser interface to the existing local coordinator. It lists explicitly registered projects, durable tasks and decisions needing review. The [New project wizard](project-intake.md) creates supported projects and starts their first feature. [Add task and Plan task](project-backlog.md) capture and start additional work in existing repositories; `delivery work start` remains available.

## Start

From the framework directory, with its existing Python dependencies installed:

```sh
.venv/bin/python bin/delivery dashboard \
  --project 'Calendar=/path/to/family-calendar' \
  --project 'NoShitSherlock=/path/to/noshitsherlock' \
  --port 8765
```

Use existing Git repository roots. Names on the left are display labels; paths on the right are operator configuration. The server does not discover projects across the disk.

Open the launch URL printed in the terminal. Its fragment supplies this launch's capability to the page; the page removes it from the address and uses it for local API requests. After restarting the server, open the newly printed URL. Do not publish a real launch capability in documentation or shared evidence.

## Workflow

**Delivery & GitHub** opens the [project delivery desk](project-github-handoff.md). Select a recorded accepted version or PR explicitly, inspect its five saved lifecycle stages and last-checked GitHub observation, then use its existing publication/sync review. Older PRs remain accessible; current local HEAD is shown separately from historical acceptance. Rendering does not contact GitHub, and no newest task is selected automatically.

The project overview's **Recommended next step** uses saved task priorities and pending decisions. Its button opens the matching work without starting a model. Task-header navigation has visible effect/cost guidance; execution and approval stay in the reviewed forms. Accepted work keeps detailed QA text under disclosure and historical call totals under Details. Finished notices identify their source and support session dismissal; they do not carry another task's success into New project or an unrelated project. See [the board guide](readable-board.md).

Select a project to open its **Project overview**: **Needs you**, **Working now**, **Up next** and **Completed**. Open a task for its **Overview**, **Activity** and **Changes & verification** tabs. Overview explains the current outcome or decision and what the next action does. Detailed attempts and run IDs remain under History. [Reading project progress](readable-board.md) explains the view and evidence labels.

Start with **Recommended next step** on project overview. Task guidance explains what happened, who acts next and where to continue. After acceptance, **Try and save accepted version** opens the managed preview and exact local commit review; its navigation button does not submit a decision. A recorded commit provides its real ID and **Choose next task** returns to the queue. Publication remains separate. See [the handoff guide](accepted-handoff.md).

**Add task** now opens a [project conversation](task-discussions.md). Start with an idea or ask what could be built next, discuss suggestions, then explicitly apply/edit a draft and Save task. Replies use curated project records and the current draft; they do not inspect source files or start delivery. **Write task myself** preserves direct entry. Saving and planning remain separate.

After **Plan task**, the dashboard opens the requested run automatically. **Run activity** shows the current role, observed stage checkpoints, start/elapsed time, recent commands and bounded output excerpts. Scope approval, engineering, project checks, independent QA and candidate acceptance remain distinct stages. A correction round reopens the affected stages rather than leaving an earlier pass marked complete.

Activity refreshes every few seconds. Expand **Coordinator events** for recorded transitions. **Follow latest output** scrolls the output pane when enabled; leaving it off preserves your reading position. Command disclosures and typed approval fields survive polling. Open an existing task and choose its **Activity** tab to inspect its current run; do not plan it again.

The activity view serves curated command/tool records, concise agent messages and bounded latest-check stdout/stderr excerpts. It excludes prompts, reasoning, tool arguments/results and raw agent stderr. Logs are project data and can contain local paths or output text; no remote logging is added. Partial log writes wait for their complete record, and unsafe files are unavailable. A quiet interval is not treated as a failure.

**Live local worker** means this server confirms an active job. **Saved activity** reconstructs recorded work after a gate or restart. A persisted inflight marker alone does not prove work is still running; uncertain saved execution requires inspection through the existing recovery path. See [activity scope](run-activity-scope.md) and [verification](run-activity-qa.md).

Choose a project and inspect a saved run. The review pane shows its scope and acceptance conditions, frozen checks/network policy, candidate and original/effective/consumed budgets. It surfaces the exact decision appropriate to the current state.

- Scope approval names the exact saved scope hash and an actor.
- Candidate acceptance names the exact checked candidate and an actor.
- An extension proposal supplies absolute cumulative call/fix limits and a reason. Read the proposal before approving its exact hash and actor.
- Extension approval records authority; a separate resume starts the pending work.
- Prerequisite retry requires the operator's explanation, just as in the CLI.

For a prerequisite with a registered host verification recipe, the task instead offers **Run verification** and exact guided steps. The old explanation field is removed for that check. A passed, current evidence receipt enables **Continue to QA**, which resumes the existing role budget and supplies the recorded evidence. Native-window interaction may require your actions; the factory gives the exact expected state and checks captures. See [the GUI/CLI flow](host-verification.md) and [verification evidence](host-verification-qa.md).

The page calls existing coordinator methods. It cannot rewrite checks or scope, raise limits automatically, recover interrupted execution, kill processes or deploy a product. CLI inspection/recovery remains available for interruptions and source drift. Actor labels remain local attribution, not authenticated identity proof.

One mutation can run in the background at a time; status requests remain responsive. Refreshing or restarting the dashboard does not replay work. The durable coordinator records remain authoritative after the browser or server closes.

## Local boundary

The listener binds only to 127.0.0.1. API requests require a per-launch capability and validated Host/Origin; mutation requests also use a non-simple JSON/header boundary. No CORS or remote-access mode is provided. Registered project/work identifiers choose fixed routes, not arbitrary file paths or commands.

Only curated coordinator summaries and bounded activity excerpts are served. Raw role prompts and full execution logs remain in protected Git metadata. The GUI renders saved project text and activity as text. A source-model claim is not displayed as proof of a successful host check or a live integration.

## Verification

The approved scope is [local-dashboard-scope.md](local-dashboard-scope.md). Independent HTTP/authority testing and the batched desktop/narrow-window browser pass are recorded in [dashboard QA](local-dashboard-qa.md). Fixture mutations are distinct from read-only inspection of actual product projects. The [current status](current-status.md) records the latest completed work and limitations.

## Project setup choices

**New project** recommends a supported setup from the saved idea and explains its reason. You can override the suggestion before exact setup approval. Choose **Check requirements** to see required tools, observed versions and official manual installation guidance, then **Check again** after installing tools yourself. Python web, Rust CLI, React/TypeScript/Vite, Next.js/TypeScript and Node.js/TypeScript API profiles have their own protected checks. See [choosing a setup](project-profiles.md) and the [complete colleague walkthrough](tester-quickstart.md).
