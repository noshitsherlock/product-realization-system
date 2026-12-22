# Colleague guide: from clone to a working local app

Follow this guide on macOS to build a first small local app with the factory. Choose either your existing Codex/OpenAI CLI login or your existing Claude Code login. No factory account or execution-config file is needed for either choice.

This is the local tester alpha on branch `main`. Completing this guide means a working, locally tested and accepted app; publishing or deployment is a separate step. The first-project wizard supports Python web, Rust CLI, React/TypeScript/Vite, Next.js/TypeScript, and Node.js/TypeScript API projects. It recommends a setup from your idea, lets you override it, and checks the tools needed for that choice. Other platforms and frameworks do not inherit verification.

## 1. Install the prerequisites

The repository is public: cloning requires no GitHub account or collaborator invitation. You need Git, Python **3.11+**, and **Codex CLI**. Codex is required even when Claude does the AI work: it supplies the protected runtime for project checks. Install **Claude Code** as well if you will use your Claude account.

| Tool | Official installation instructions | Check in Terminal |
| --- | --- | --- |
| Git | [Git for macOS](https://git-scm.com/install/mac) | `git --version` |
| Python 3.11+ | [Python for macOS](https://www.python.org/downloads/macos/) | `python3 --version` |
| Codex CLI | [OpenAI Codex CLI](https://github.com/openai/codex#quickstart) | `codex --version` |
| Claude Code, for the Claude route | [Claude Code setup](https://code.claude.com/docs/en/setup) | `claude --version` |

If you already use Homebrew, the official CLI installation commands are:

```sh
brew install --cask codex
```

For the Claude route, also install:

```sh
brew install --cask claude-code
```

Use your company's approved installation method when applicable. Open a new terminal after installation if commands are not found. The factory launcher installs its own Python environment and browser toolkit later; it does not install or sign in to these AI CLIs for you.

The development-machine verification used Codex 0.172.0 and Claude Code 2.1.316. Those observations are not a promise that every CLI version is compatible; the launcher checks the required runtime capabilities.

Project-specific tools are separate from these factory requirements. Python web needs no extra tools; Rust CLI needs Rust/Cargo 1.85+, rustfmt, Clippy and a working native linker/SDK; JavaScript profiles need Node.js 22.12+ and npm 10+. You can choose a setup first and follow its **Required tools** checklist in the dashboard. The factory does not install global tools. See [setup choices and installation guidance](project-profiles.md).

The selected runtime's bounded confinement preflight makes no model request. A successful preflight establishes that its introspection and required boundary worked on this machine, not that a future paid request will succeed. Resolve runtime errors through their concrete setup guidance; never disable the sandbox to get past a failed probe. See [first-run reliability and evidence limits](first-run-reliability.md) for the current implementation/verification status.

## 2. Choose your AI connection and sign in

A CLI login authenticates you. The factory's AI choice selects which CLI/provider to use. It does not create another login or store credentials in a JSON profile.

### Codex with your OpenAI/ChatGPT account

In Terminal, sign in with the account you intend to use:

```sh
codex login
codex login status
```

Complete the browser sign-in. If the intended account is already signed in, checking its status is enough. Select the ChatGPT sign-in route when using your supported ChatGPT subscription; API-key usage is a different billing route. Your account or administrator must permit Codex access.

Your factory launch command will be **`./start --ai codex`**.

### Claude Code with your personal or work account

Codex CLI must still be installed, but this route does not require a separate Codex model-account login for its protected checks. Sign in to Claude:

```sh
claude auth login
claude auth status
```

Complete the sign-in with your permitted Claude account. The factory's current macOS path uses the default native Claude Keychain login. Team/Enterprise subscription type alone is not a rejection; company policy stays in force. A mandatory integration that cannot run within the factory's confined runtime may need administrator review. See [Claude work-account setup and limits](claude-organization.md).

Your factory launch command will be **`./start --ai claude`**.

Both routes use your existing CLI account and its usage allowance. Model work can consume that allowance; the factory's role-call limit is not a currency budget. For OpenAI API keys or OpenRouter instead, see [API keys and custom profiles](#api-keys-and-custom-profiles).

## 3. Clone the factory

In a terminal folder where you keep source repositories:

```sh
git clone --branch main https://github.com/noshitsherlock/product-realization-system.git
cd product-realization-system
```

Use a real Git clone: the factory stores local decisions in this checkout's Git metadata. If GitHub reports that the repository cannot be found, check the URL and ask the owner whether its visibility has changed.

Public access allows cloning and pulling; it does not grant push access to the original repository. Keep your changes in your local clone or your own fork. The owner currently retains the only collaborator write permission.

A fresh clone starts with your own empty project registry. The developer's Alpha Notes, NoShitSherlock, test apps, credentials and private run history are not bundled with it.

## 4. Start the dashboard

Run **one** command, according to the account you chose:

| AI work uses | Command |
| --- | --- |
| Existing Codex/OpenAI CLI login | `./start --ai codex` |
| Existing Claude Code login | `./start --ai claude` |

With no AI option, `./start` defaults to the existing Codex login. You do not need to find or edit a JSON file for either named choice.

First launch creates this checkout's `.venv`, installs the declared Python dependencies and managed Chromium browser, checks readiness, and opens the dashboard with its private per-launch link. Installation needs network access and browser download space. Setup and readiness make **no model call**. Keep the terminal running.

In the dashboard, open **AI connection**. Confirm that it shows your intended route and inspect any setup remediation before requesting work. Claude's **setup checked** state means the account/runtime check passed; actual model results are recorded per run.

### Where your work is saved

By default, new projects go into `~/DeliveryProjects`, created if absent. Factory decisions and its registry stay locally under this clone's `.git/control-room`; each generated project's coordinator evidence stays under that project's `.git` directory. Credentials and private launch links are not shared by pushing factory source.

To choose a different existing project folder, pass it on your first launch:

```sh
./start --ai codex --workspace "$HOME/MyProjects"
```

Replace `codex` with `claude` for that route. The explicit folder must already exist and be a canonical regular directory. Quote paths containing spaces. Keep the same workspace and any custom `--state-dir` option on later launches; changing a registered workspace is refused instead of silently pointing existing state somewhere else.

## 5. Create a small first project

Choose **New project**. A good first trial is the same kind of small counter used in the real work-account rehearsal:

- **Name:** Tiny Counter.
- **Problem:** I want a simple local counter for keeping track of repetitions.
- **Users:** One person using a browser on their own computer.
- **First feature:** Start at 0, provide Increment and Reset buttons, and return to 0 on reload. Support keyboard use and a 320px-wide screen. Keep it local, dependency-free and without accounts, persistence or external integrations.

For this first counter trial, choose **Local web app** (Python) in **Setup for this idea** to keep it dependency-free. For your own idea, leave **Recommend from my idea**, save, and read the suggested setup and reason. Suggestions use rules, without an AI call. Your explicit selection takes priority; you can edit it before approval.

Choose **Save idea**, then **Check requirements**. Expand **Installation guidance** for any missing or incompatible tool, install it yourself using the official instructions, and choose **Check again**. Saving or refreshing does not run probes or install tools. If your terminal environment changed, stop the idle dashboard and relaunch it with the same workspace and AI choice.

Choose **Review setup**. Read the proposed folder, files, selected setup, frozen build/unit/smoke checks, dependency-installation effects and finite limits. JavaScript profiles install pinned dependencies into the new project from the npm registry after approval, with lifecycle scripts disabled. Enter your reviewer name and approve **Create project and plan first feature** when the setup is correct. Missing requirements block creation, and tool facts are rechecked before setup proceeds. A changed setup requires a fresh review.

That action creates a separate local project Git repository and asks the product lead for a proposal. It creates no project commit, remote or deployment. The first model call occurs during planning, after this explicit approval.

## 6. Review the scope and follow the build

For a new dashboard run, first read the verification-planning review alongside the exact criteria. It proposes how each result will be observed and identifies manual/device work or prerequisites before you approve engineering. Unsupported or unmapped work needs an explicit decision; a declared method is not a passing receipt or a promise of complete automation.

Read the remaining-call advisory too: used/current/remaining totals, minimum engineering/QA, likely verification follow-up and optional repair assumptions. A browser journey can still need engineering, initial QA, browser planning and another QA after approval. Checks/helper execution make no model call. The advice changes no limits and cannot guarantee completion. Older saved proposals/frozen reserved definitions remain valid under their original contract; their missing new plan does not create a new blocker. See [the early verification review](verification-aware-planning.md).

If the proposal misunderstands the task, choose **Request changes** before approving. Enter your name and what should change, review the one-reply cost and remaining call allowance, then choose **Request revised scope**. The product lead returns another proposal; inspect its scope and criteria before approving it. Building does not start from a revision request. **Scope revision history** keeps the previous proposal and your feedback. With no planning calls left, the current proposal stays unchanged; use a separately reviewed task/run with planning capacity. See [scope revisions](scope-revisions.md) for CLI use, interruption handling and boundaries.

Open the created project and its first feature. Read the exact scope, acceptance criteria, prerequisites, checks and limits. If they match your intent, enter your name and choose **Approve scope and run**.

Use **Activity** to follow observed engineering, frozen checks and independent QA. **Overview** and **Recommended next step** explain who acts next. A saved idea, a proposal, a passing test and your acceptance are different states.

A role call is one bounded AI execution by the product lead, engineer or QA. Saving a draft, refreshing the page and running frozen checks do not each spend a model call. A fix round sends requested corrections back through engineering and review.

The factory does not silently increase role/fix limits. If a capacity review appears, inspect its exact cumulative totals and reason. Approval records that decision; resume is a separate action. A failed or interrupted attempt stays in history, and refreshing the page never replays it.

New runs bind their nonsecret execution route so continuation cannot silently switch from Claude to the Codex default. Continue using the same selected route from CLI/chat; a conflicting override must be corrected before dispatch. Older unpinned runs retain their original definitions and require an explicit route selection rather than an invented historical account. Secret values are not stored in the binding.

Only a positively confirmed not-started invocation avoids consuming a role-call slot; it remains visible in a separate audit with a unique identity. Missing process/log files do not establish that no model execution started. Started or ambiguous failures stay charged, and no retry is automatically replayed or made free.

### Implementation complete, verification still pending

The engineer now separates real implementation blockers from `verification_pending` host-check, native-observation and QA items. An implemented report with no real blockers proceeds to the factory's frozen checks and existing evidence gates; pending verification is not reported as passed.

If **Review handoff report** appears, inspect the latest engineer report, explain what it should clarify and explicitly choose **Request corrected handoff**. That is another approved engineer call, not a free retry or source-adoption action. No correction starts automatically, and exhausted capacity still needs its separate exact extension decision. Real implementation obstacles remain real blockers. Historical reports and spent calls are preserved. See [engineer handoff guidance](engineer-handoff.md); the new correction flow's browser verification and broad regression gate are tracked there separately.

## 7. Supply browser evidence when QA asks

For a supported Python, React/Vite or Next.js web app, QA may stop because keyboard or layout behavior has not been observed. That is a request for evidence, not proof the app failed.

1. Choose **Prepare browser check**. This explicitly requests one role call from the approved run limit; only positive proof that it never started avoids a charge.
2. Review the proposed cases, exact criterion mappings, uncovered/manual reasons, candidate and local effects. New generated plans use a structural limit of 12 cases, 12 steps per case, and a separately enforced 96 total actions. Enter a reviewer name and choose **Run reviewed browser check**. A rejected reply shows its specific safe validation error; invalid output that consumed a model call is not a free retry.
3. Wait for the worker to finish. The trusted runner tests isolated app copies at desktop and 320px widths, records assertions/screenshots/layout/focus measurements, and stops its owned processes. It does not use your real saved app data or call a model during execution.
4. After matching evidence passes, choose **Continue to QA** when the evidence gate allows it. This requests the next approved QA role call. If the same candidate and substantive observations have already left QA blocked, another receipt ID/timestamp or repeated “passed” summary does not justify another call. Read the missing coverage and obtain genuinely new observations or review a suitable new plan first.

On an observed assertion failure, **Send failed check to QA** requests a bounded review/fix; failure is not passing evidence. If source changes, use **Review for this candidate** and run fresh checks. If no calls remain, review the explicit capacity request rather than assuming a retry is free. See [browser-check details](browser-self-service.md).

Passing browser checks means only the planned assertions passed. Version-3 plans can install a bounded browser virtual clock before app code, advance it, and test a per-case simulated clipboard available/unavailable/denied mode. These controls do not touch the OS clock or native clipboard; clipboard text persists across reloads, frames and popups within a case and resets on each fresh case/context. Review their effects and assert the resulting DOM/API behavior. Attribute/focus/minimum-size assertion verbs and configurable viewport widths remain unsupported: testing 320px is not proof of a 375px criterion. QA receives bounded verified observations and omissions, not unrestricted artifact access or an invented claim to have visually inspected every screenshot. See [timed and clipboard semantics](timed-verification-closure.md).

Do not invent a prerequisite-resolution statement or accept missing evidence just to make the status change. Follow the specific next action shown for the saved run.

### If the approved limit is exhausted

A stopped limit-exhausted run can explicitly **Close as not accepted** with its saved candidate, actor and reason. Missing evidence stays missing. The terminal state is Not accepted, preserving the original reports, evidence, source pointer and consumed limits; it does not enable accepted-version actions or reopen the old run. Current source changed outside the factory is not adopted by closure.

You may then separately **Save follow-up task**, review/edit the draft and save its exact original closure/candidate reference. **Open follow-up task** opens it without starting planning. This starts no model and changes no source. Normal profile review, Plan task and exact new scope/budgets happen later against the current source. Repeated clicks do not create duplicate drafts. See [closure and linked follow-up](timed-verification-closure.md#close-exhausted-work-without-acceptance); focused independent/browser/desktop-narrow verification passed; the broader regression gate is tracked separately in that guide.

### If evidence is missing and capacity is also exhausted

Read the current blocked criteria before requesting more calls. **Review verification setup** opens a model-free packet with the exact candidate/check/QA context, helper/receipt status and operator setup request. **Download setup request** saves that read-only request locally; keep it outside product source and do not treat it as a registered helper. A missing or ineligible native recipe is labelled setup work; no Run button implies that a verifier exists.

For Copy PID, native paste and visible two-second feedback remain unobserved even though frozen checks and several GUI criteria passed. The existing exact-port helper is not a Copy PID verifier, and an approved fixture PID is not an observed OS process. A suitable helper, eligibility and exact observation requirements still need operator review. The packet does not perform that setup or unblock the task.

**Capacity and closure options** stay available as secondary details, with unchanged authority; they cannot supply missing observations. A successful background action is not feature acceptance. See [evidence-first next steps](evidence-first-next-step.md), including the current verification status.

### Copy PID verification after the app changes

If the dashboard says **Verification receipt belongs to an earlier candidate or recipe**, your previous check is saved, but the engineer has changed the version under review. An operator must register a fresh setup; retrying the old helper or adding AI calls cannot fix that mismatch. Once **Verify Copy PID in the updated app** is registered, refresh and explicitly choose **Run verification**. Follow the fixture paste/timing steps and then the real-process steps in the [fresh verification guide](native-copy-pid-refresh.md). Both timing checks use the click-now recorder; there is no one-second countdown. After passing, continue to QA through the offered action. Acceptance remains a separate decision.

### Native Copy PID preparation is a separate review

The approved native Copy PID implementation prepares a labelled debug fixture using unchanged candidate GUI code and explicit synthetic fixture records, an owned paste destination and bounded captured feedback. It is not a packaged-app or live process-discovery test. Its final offline build/pure receiver checks and independent implementation QA passed, but real native execution has not occurred.

Before registering or running that helper, review its exact hashes, candidate, clipboard/capture effects, permissions and cleanup. The deliberate user Copy PID action replaces clipboard content with fixture text; the helper does not pre-read, seed, back up or restore it. Unchanged pre-session metadata refuses paste before reading content; unexpected text is rejected without display/log/persistence. Existing screenshot access must be available; no Accessibility permission grant is added.

A later genuine passing receipt can be recorded through **Record evidence; keep QA paused** at the narrow eligible QA-limit stop. This does not add a call, resume QA or accept the feature. Further QA capacity and resume remain separately reviewed decisions. Current real-run records and the seven-call total remain unchanged during implementation/preparation. See [native Copy PID verification](native-copy-pid-verification.md), including the outstanding native execution approval and QA limits.

## 8. Try the app and record acceptance

A passing handoff shows the exact candidate, host checks, QA and limitations. Open the project folder shown by the dashboard and read the generated project's own README.

For the dependency-free starter, in a **second terminal** inside that project folder, you can start a local preview with your installed Python 3.11+:

```sh
python3 app.py --port 0
```

It prints a JSON line such as `{"port": 54321}`. Open `http://127.0.0.1:54321/`, using the actual printed number. This is the generated app, separate from the factory dashboard. Test Increment, Reset, keyboard operation and reload. The requested counter intentionally resets to zero on reload.

Stop that preview with Ctrl-C when finished. Acceptance does not leave a preview server running: the factory's verification servers are temporary and reaped after their checks.

Back in the factory, review the exact handoff and choose **Record acceptance** when satisfied. This records your decision for that source candidate. It does not commit, push, merge, publish or deploy the app. A working local first version is the finish line for this guide; source publication and deployment need their own reviewed work.

For another setup, use the generated project's README. Rust CLI uses `cargo run --locked --offline -- --help`. JavaScript starters have manual `npm run build`, `npm test` and `npm run dev` commands. Their reviewed serving interface is `python3 .git/delivery-starter/recipe.py serve --port 0` after a successful build; it prints the actual loopback port. Node API uses HTTP checks rather than browser layout checks. These commands start your app separately from the factory; stop previews with Ctrl-C. See [the profile guide](project-profiles.md#run-and-check-the-generated-project).

After recording acceptance, the task's **Try and save the accepted version** panel offers **Start preview** for supported web/API profiles. This runs a temporary isolated copy; data entered there is discarded on stop. Choose **Stop preview**, enter your commit message and author details, and **Review changes**. Inspect the complete accepted delta against HEAD, then explicitly **Create local commit**. Existing staging must be clean; the factory does not reset it. Local commits do not push or deploy. See [the accepted-version handoff](accepted-handoff.md) for CLI commands, unsupported profiles and interruption guidance.

From the project view, reach that panel through **Delivery & GitHub → accepted version row → Review accepted task and local save**. It supports the first commit in a new repository. Reopening a saved review restores its reviewed message and author; changing those fields requires reviewing again before confirmation.

### Optionally set up GitHub and propose a change

These optional steps use an already installed, signed-in GitHub CLI account. The factory does not collect GitHub tokens, create credentials or grant account/repository permissions.

Open **Delivery & GitHub** and select the accepted delivery. If no app remote exists, choose a new personal repository or a verified matching existing destination, then **Review repository setup**. New repositories default to **Private**; select **Public** explicitly only when the reviewed reachable history should be public. Inspect the authenticated account, owner/name, visibility, baseline/commit history and proposed remote before entering your name, explicitly consenting and choosing **Confirm repository setup**. Public publication requires the confirmation checkbox with explicit **PUBLIC** text covering the reviewed reachable history. Nonempty existing destinations need push access and a default SHA already known as a local ancestor; verified empty destinations may receive the exact accepted baseline. Emptiness covers every advertised ref, including tags and notes, rather than only the branches list. Existing local remotes are not overwritten. Unrelated history, conflicting remotes, dirty staging or changed review facts stay blocked.

If setup publishes the accepted initial commit as the reviewed remote baseline branch, that version is the baseline; it does not need a PR against itself. Plan and accept a later change before using the feature PR flow. For an existing configured upstream with read-only access, the publication path still supports an existing writable contributor fork; this setup slice does not create a fork or change permissions.

Under **Share review**, inspect the exact repository/base, new branch, full unpublished commit range and PR title/description. Choose **Review GitHub handoff**, then separately confirm **Publish branch and open draft PR**. The first action prepares a read-only review; the second writes to GitHub. Normal refresh contacts no GitHub service.

Watch the immediate working status instead of clicking again. A stopped or ambiguous setup offers **Inspect setup outcome**; publication has its own read-only outcome check. Inspect first, then separately confirm any permitted continuation. If abandoning an interrupted setup, **Start a new setup review** requires your name and explicit acknowledgement that remote repositories/history remain. This closes only local authority, makes no network/delete/rollback request and requires a fresh exact review for another action; changed or attached Git configuration stays blocked for inspection. Branch-only publication offers **Create draft pull request** without a second push. See [the complete GitHub journey](dashboard-github-completion.md) and [publication/recovery details](github-handoff.md).

### Find the next decision

The project overview keeps waiting decisions, confirmed active work and queued tasks separate; open **Completed and closed work** for history. A saved task leads with its next controls; open **Task details and editing** to change an unplanned task, or **Saved task details** for frozen work. Activity and verification on a linked task open the actual run.

In **Delivery & GitHub**, select the recorded delivery, then choose **PR & feedback**, **Share changes**, **Local update** or **History**. These sections preserve your draft fields and confirmations through polling. The short next-step control navigates only; the consequential action still has its original review. See [the reviewed journey and verification limits](journey-design-review.md).

### Review draft readiness and merge

In **Delivery & GitHub → PR & feedback**, choose **Check PR readiness** and inspect the timestamped draft/CI/review/conflict observations. Missing or partial data stays unknown; an empty CI list or informational automated comment is not a passing check or colleague approval.

In **Review the next GitHub action**, use **Action to review** to choose **Mark a draft ready for review**, then **Review mark-ready → Mark ready for review** if needed. For merge, choose **Create a normal merge commit**, enter **Merge author email**, then **Review normal merge → Merge reviewed PR**. Each confirmation requires your name and explicit consent. The email is permanently recorded and visible to repository readers; no address is guessed. Read the actual account, repository/PR, head/base, current state and chosen author identity before confirming the remote action. A changed head or edited review requires a fresh review. If an identity is rejected, explicitly review a valid alternative; no private address is silently substituted. GitHub enforces current permissions and repository rules. No administrator bypass, auto-merge, force push, squash/rebase, branch deletion or deployment is included.

If the response is uncertain, use **Check operation outcome** to reconcile the saved exact result without replaying the mutation. A verified merge exposes the existing local-update handoff below; it does not pull automatically. See [the complete journey](dashboard-github-completion.md) and [readiness observations](pr-readiness.md).

### Address failed CI or requested changes

In **Delivery & GitHub**, select the recorded PR, choose **Read PR feedback** and inspect its commit, failed checks and requested review changes. **Plan a fix** prepares a saved draft with no AI call. Continue the conversation if useful, edit and save the task, then use the existing **Plan task** and separate scope approval. Repeated handoff opens the existing draft instead of duplicating it.

After engineering, QA, acceptance and a separately reviewed local commit, use **Review PR update**. Inspect the exact additional commits/files and expected PR head before explicitly publishing the fix to the existing branch. Changed heads stop the action. Publication does not mark comments resolved or merge the PR; explicitly check readiness again. See [the full fix workflow and recovery](pr-feedback-fixes.md).

### After the pull request merges

Open **Delivery & GitHub** and select that delivery explicitly. Inspect the saved PR state and last-checked time, then choose **Check GitHub** for a fresh observation. Use the existing **Review update** and separate **Update local project** confirmation. Earlier acceptance remains historical after the update; its PR receipt stays available. A recorded update proves the shown old/new local transition, not that remote main can never have changed again. See [the project delivery desk](project-github-handoff.md).

Choose **GitHub updates** in the project toolbar, then explicitly **Check GitHub**. This observes the actual PR/default-branch state and fetches into separate storage without changing your project. For a clean same-history update, choose **Review update**, inspect the incoming files/commits, then confirm **Update local project**. A merge on GitHub alone never pulls source automatically. Dirty or diverged/squashed history needs manual reconciliation. Historical task acceptance remains readable and cannot verify newly fetched changes. See [sync, interruption handling and CLI commands](github-sync.md).

## 9. Add the next feature

Open the project's **Recommended next step** first. It names who acts next, the saved task and the reason it is ahead of other work. **Open recommended task** opens that task for review; it starts no AI work. When no pending work remains, **Find your next task** opens the conversation/draft entry. Task-header **Review…** controls also navigate only: read the visible consequence and confirm separately in the action form.

For completed tasks, expand **Read the QA review summary** for long recorded QA text and **Details** for historical call use. A consumed allowance is not a new blocker after acceptance. Finished operation notices name their project/task; use **View task** to revisit the result or **Dismiss** to hide that notice for this dashboard session. Dismissal preserves saved evidence and receipts.

Return to the project's **Recommended next step** or work queue. Choose **Add task** to discuss an idea or ask what could be built next. You can also choose **Write task myself**.

Apply/edit a draft and **Save task**. Saving does not start delivery. Review/adopt the project's check profile when prompted, then choose **Plan task**. The next feature goes through its own proposal, exact scope approval, checks, QA and candidate acceptance.

### If the feature needs a new JavaScript package

For a factory-created React/Vite, Next.js or Node API project, describe the needed package and its feature purpose in the task. The lead can propose one to four new runtime/development packages with exact versions. Those are requests, not installation permission.

Choose **Prepare dependency review** to resolve the exact public npm manifest/lock graph in protected staging. This explicit action contacts the public registry but does not install into your project or start a model. Review the direct package changes, transitive graph, archive integrity and network/install effects. Correcting a proposed exact version creates a different review; it does not overwrite the lead's original proposal.

Review and approve the normal feature scope separately. Engineering pauses while dependencies need approval. Approve only the exact graph/install hash and local actor shown for this project. The factory installs project-local packages with lifecycle scripts disabled, verifies installed bytes and records the source/dependency transition. Then explicitly choose **Resume engineering** to start engineering; installation itself starts no model. Frozen checks, independent QA, candidate acceptance and local-commit review still follow.

Only adding new packages is supported in this slice. Upgrading/removing an existing package, changing its category, Rust packages and private/alternate registries require separate work. Do not manually edit the manifest/lock or run an ad hoc install to bypass the protected record. If interrupted, inspect the offered recovery or receipt-recording action; refresh does not reinstall. See [dependency reviews and recovery](dependency-updates.md).

## Restart, switch or update

### Switch between existing CLI accounts

Wait for active work to finish, then press Ctrl-C in the terminal running the dashboard. From the same factory checkout, run `./start --ai codex` or `./start --ai claude`, keeping any custom workspace/state options. Use the newly printed or automatically opened launch link. A running worker does not change just because you edit a profile file.

Your saved projects and decisions remain in their local state; restart makes no model call and does not replay work. If an agent started the server in the background, have that agent stop its owned idle server. An arbitrary process occupying a port should not be killed to free it.

### Update the factory source

Stop the idle dashboard first. In a clean factory checkout, switch to `main` (including if an older guide had you use the feature branch):

```sh
git fetch origin
git switch main
git pull --ff-only origin main
```

Then rerun the same launch command. The launcher checks the existing environment and updates declared dependencies/browser tooling as needed. Keep this clone's local state and project folders in place; a second fresh clone has its own registry.

### API keys and custom profiles

For separately billed OpenAI API usage, make `OPENAI_API_KEY` available in your terminal through your usual credential manager, then run:

```sh
./start --ai openai-api
```

This uses API billing rather than a ChatGPT subscription. A key being present is not a live account/model compatibility test. The launcher does not automatically load `.env` files.

The named choices map to bundled files under `examples/execution/`, relative to the repository containing `./start`:

| Named choice | Bundled profile |
| --- | --- |
| `--ai codex` | `examples/execution/codex-login.json` |
| `--ai claude` | `examples/execution/claude-login.example.json` |
| `--ai openai-api` | `examples/execution/openai-api.json` |

For a custom model or provider route, use `--execution-config /absolute/path/to/your-profile.json` instead of `--ai`. The two options cannot be combined. The launcher prints the selected file path without its contents. Profiles contain provider/model and **environment-variable names only**; credential values belong in the process environment.

For OpenRouter, choose the [Codex Responses example](../examples/execution/openrouter.example.json) or [Claude Anthropic-compatible example](../examples/execution/claude-openrouter.example.json). Copy the chosen example to an operator-owned file outside the repository, replace `provider/model-id` with an available compatible model ID, and make `OPENROUTER_API_KEY` available to the launch terminal. The selected model/route must support the harness and strict structured output; availability in the model catalog alone is insufficient.

For example, after preparing your own Claude/OpenRouter profile:

```sh
./start --execution-config "$HOME/.config/delivery/claude-openrouter.json"
```

OpenRouter API usage is billed separately from ChatGPT/Claude subscriptions. OpenRouter and OpenAI API routes have configuration/fixture coverage, but still need live account/model trials. The verified native Codex and Claude paths are the recommended first walkthrough routes. Do not treat this guide as evidence that an untested OpenRouter model will complete the flow. See [provider evidence and limits](alpha-release-checklist.md) and [Claude work accounts](claude-organization.md).

## Troubleshooting

If the browser verifier was already installed but a manually launched dashboard reports it unavailable, restart through `./start --ai codex` (or your chosen existing connection). The managed launcher uses the environment containing its browser dependencies. A global Python process can report a different availability result from the checkout’s `.venv`; reinstalling the browser is not the first step.

| What you see | Next action |
| --- | --- |
| `codex`, `claude` or Python not found | Finish the official installation, open a new terminal, and check its version. Codex is needed for checks even on the Claude route. |
| Missing login or expired Claude authentication | Sign in/refresh through the selected official CLI, then rerun the launcher. Inspect the specific doctor message; the factory does not create credentials or use a refresh token for you. |
| Claude account/runtime/admin issue | Read **AI connection** and [work-account requirements](claude-organization.md). A Team label is not itself a rejection; an incompatible mandatory company integration needs administrator review. |
| Address already in use | Use the existing dashboard's valid launch session, or stop your owned idle server before switching. `--port 0` is for an intentionally separate session, not automatic cleanup. |
| Launch session required or Connecting does not resolve | Open the private launch link from that running terminal. A bare localhost URL or another launch's saved browser session is insufficient. |
| Workspace changed | Relaunch with the original `--workspace` and state directory. A different workspace needs separate operator state; existing projects are not silently moved. |
| Missing or incompatible project tools | Save the setup choice, choose **Check requirements**, follow official installation guidance and choose **Check again**. The factory does not install system tools. |
| Dependency installation failed | Inspect the saved setup error and network access to the npm registry. Retry only the owned setup offered by the dashboard; do not delete or adopt an unrelated folder. |
| Review dependencies after scope approval | Prepare/review the exact new-package graph and explicitly authorize its project-local installation. After the verified receipt, Resume starts engineering. Scope approval alone does not install packages. |
| Dependency transaction interrupted or needs inspection | Inspect the saved transaction and use only its exact offered recovery/recording action. Do not remove backups, reset manifests or rerun a manual install; uncertain work is never replayed on refresh. |
| Setup changed or approval is stale | Review the current setup and exact hash again. Do not reuse an old approval. |
| Save changes before planning | Save the current task edits, wait for the save acknowledgement, then choose Plan task. |
| Runtime preflight fails or the selected execution route conflicts | Follow the specific no-model runtime/profile guidance. Keep the run's selected route; do not switch providers implicitly or relax confinement. Legacy unpinned runs require an explicit selection. |
| Browser plan exceeds the action limit or is invalid | Read the specific count/schema/action error. Review a new bounded plan only as an explicit further role call; the factory does not silently trim cases or give free model repair rounds. |
| Offline Rust checks cannot find a locked dependency | Use **Review missing dependencies**, review and explicitly authorize the public locked-cache download, then **Retry approved checks**. No AI step or repair round is used. A successful download is not a passing check; verification/QA remain separate. Existing repair history is retained. Unsupported dependency/configuration cases stay blocked. |
| Sending request / working spinner | The click has been received locally. Wait for acknowledgment and then the observed job result; do not click again. Conflicting actions stay disabled, while project/activity navigation remains available. A connection error does not prove that the server never started: inspect the observed activity/result before requesting another action. No request is automatically replayed. |
| QA says the same evidence still leaves criteria uncovered | Review the named omissions and obtain a relevant observation, supported configured verification or new reviewed plan. Newly captured, verified observations can enable independent assessment of partial assertions; repeating equivalent facts cannot. Missing capabilities need separately scoped work. |
| Blocked/interrupted run | Follow **Do this next**. For unchanged interrupted source, **Review interrupted work** checks the old process/group, then offers explicit recovery with an optional note. Recovery starts no AI; continue planning or approve scope separately. Unknown processes or partial edits stay blocked. See [recovery limits](interruption-recovery.md). |
| Planning failed before a proposal was saved | If offered, choose **Review a fresh planning request**. Review the unchanged source and failed attempt, then explicitly authorize one fresh request from the remaining allowance. |
| Waiting for AI capacity | Follow **View activity**. The same role request is waiting; clicking again does not help and no extra request is started automatically. |
| Engineer handoff needs review | Read the report and distinguish real implementation blockers from pending host/native/QA verification. Provide a correction reason before Request corrected handoff; it uses approved capacity and cannot turn an unobserved check into a pass. |
| QA needs evidence but the page also reports exhausted calls | Review verification setup first. Inspect exact blocked criteria and whether a suitable eligible helper exists; viewing/downloading the operator request starts no verifier or model. More capacity and closure remain separate secondary decisions. |
| Native Copy PID preparation says prepared but verification remains blocked | Offline compilation/pure guards are not native paste or screenshot evidence. The exact Copy PID recipe is now separately approved and registered. Refresh, choose Review configured verification, review the effects, and explicitly choose Run verification when ready. Registration starts no native work; the real task and QA budget remain paused. |
| Approved role-call limit exhausted | Inspect the stopped run and choose Close without acceptance if you want to end it honestly. A separately saved linked follow-up draft is optional; neither action waives missing criteria, resets the old budget or starts a model. |
| Timer/clipboard criterion needs evidence | Review a version-3 timed/simulated-clipboard case and run it explicitly. Virtual time is browser-only and clipboard state is in-memory; these controls do not verify native clipboard permissions or arbitrary real-time interval behavior. |
| Your app is not running after acceptance | Start it from its own README, as in step 8. The dashboard and app are separate processes. |

For model-free diagnosis after the first launch, use the checkout environment and an existing project workspace:

```sh
.venv/bin/python bin/delivery doctor --workspace "$HOME/DeliveryProjects" --port 0 --check-sandbox --check-browser
```

For Claude diagnosis, add `--execution-config examples/execution/claude-login.example.json`. The lower-level doctor uses the config-file flag; `--ai` is a launcher convenience. `./start --help` makes no setup changes. `DELIVERY_PYTHON` can name a particular installed Python 3.11+ interpreter if needed. A broken existing `.venv` is preserved for explicit inspection.

When reporting a problem, include the safe error, failed step, selected route and OS/Python/CLI versions. Keep private launch links, keys, `.git` operator state, private prompts and raw logs out of the report.

## What has been verified

Real Codex product work and a real Claude Team counter rehearsal have completed observed checks and human acceptance on the development Mac. The Claude rehearsal included actual browser evidence at 320px/1440px. [Work-account pilot](claude-organization-pilot.md), [independent QA](claude-organization-qa.md), [onboarding QA](alpha-onboarding-qa.md) and [release review](alpha-release-checklist.md) distinguish those observations from fixtures and clean-source tests.

Another person's machine, every company policy, every CLI version and live API/OpenRouter account/model access are not established by those results. Record your colleague's actual outcome separately. No hosted deployment or stable release is claimed by this local alpha guide.


For the Copy PID live-prerequisite repair, distinguish the earlier synthetic-fixture receipt from the original requirement for a controlled loopback listener and known OS PID. A passing criteria list can coexist with a globally blocked prerequisite. Review the [live route, setup-context repair and authority limits](native-copy-pid-live-repair.md); compilation alone does not establish native paste or timing behavior.

## When all criteria pass but QA still reports low findings

Treat each finding as real work to assess. The default remains blocked. An authorized operator can explicitly defer only the exact low findings on an unchanged, fully observed candidate, then request independent QA again. This cannot waive missing evidence, failed criteria, more severe findings or the approved step limit, and it grants no permission to edit extra files. Deferred issues remain in the QA report and handoff. The current review setup is an operator CLI action; see [the exact process](qa-finding-dispositions.md).

For Jul-quiz QA, use the four-stage **Test & verify** workspace: **Check version → Try the app → Record your test → Send to QA**. Notes autosave while testing; **Finish testing and save observations** captures the actual link/QR, stops the owned app and saves only confirmed tests. A phone test can be saved while the office display remains pending. If reopening invalidates saved check identities, **Re-run approved project checks** saves fresh sandboxed results without spending an AI step; prepare fresh technical verification next. See [the dashboard guide](guided-test-verify.md).

Other eligible Python web candidates retain their existing review-preview controls. Phone exposure always needs its own exact private-network review; no app readiness check substitutes for a real phone or projector observation. See [preview and network details](dashboard-review-preview.md).


## Finish software while event checks are pending

For the supported Jul-quiz Python profile, the task overview shows **Software completion & event readiness**. **Review software acceptance change** shows the exact criterion amendment before approval. It moves only the intended-display observation into **Before the event: Pending**; current technical and real-phone proof and independent QA still protect software acceptance.

After acceptance, open **Checks & history** to inspect saved results or explicitly review and run a fixed technical/display retest. Opening the view runs nothing. New results name their version/environment and preserve earlier QA/acceptance. The app-testing view includes **Return to Checks & history**, so an event retest has a visible route back to its observation/review form. See the [complete walkthrough](software-completion-event-readiness.md), including supported-profile and hosted-build boundaries.


## When QA stops the task

Start with the task's status panel: **Why work stopped**, **What is kept**, then **What happens next**. Use the recommended button to open its review. Navigation itself starts no AI work. Read the decision and its effect before approving. You should not need a downloaded JSON file or terminal command to review a supported LOW finding.

If the next action is a known-limitation review, read every listed finding and explain why it can be reviewed for this exact version. Prepare the decision, review the saved reasons and record it with your name. If you edit a reason, prepare an updated review first. Only the eligible LOW findings are covered; another independent QA step still needs to run. The review does not accept the app. A separate exact one-step allowance decision may appear if QA capacity is exhausted; it adds no repair round and starts nothing automatically.

For a real defect, use the reviewed repair route instead. For missing checks or observations, use the evidence review and repeat only what the current version requires. If work cannot continue within its approved limits, use **Other ways forward** to review closure without acceptance. A closed run retains its source/evidence/history and can seed a follow-up; it is not shown as completed successfully.

For the reviewed NoShitSherlock remembered-filter task, follow **Review source repair** first. Its exact review preserves the original ten criteria and permits only the GUI, preference module and focused README changes. The separate allowance review is six cumulative AI steps and two repair rounds; four steps and one repair were already consumed. Approving it starts nothing and refunds nothing. **Request reviewed source repair** uses the one engineer repair, runs the same frozen checks and pauses before QA.

After those checks pass, choose **Prepare automatic verification review**, inspect the candidate/baseline/helper identities and local effects, then **Register reviewed verification**. Registration starts no test. Choose **Run verification** in the configured verification panel and follow its working status; repeat/conflicting actions stay disabled. This run spends no AI step or repair round. It drives actual production egui controls against isolated preference storage and a controlled inventory in wide and compact layouts, including app reconstruction and a baseline comparison. It is an equivalent desktop harness, not a physical macOS-window test, and it does not use your real preferences or live process inventory.

Review the saved observations before separately choosing **Continue to QA** (a separate independent QA step). That is the remaining ordinary QA role step. Missing, failed, incomplete or stale evidence cannot become a pass through a text explanation, another generic Resume or a changed receipt timestamp. A passing verifier does not accept, commit, push or deploy the app. This fixed task-specific recipe is not a general desktop-testing platform; see [its exact scope and limits](gui-filter-automated-verification-scope.md).

After QA passes, review candidate acceptance separately from the local commit, GitHub push and deployment. The dashboard reports each recorded result; it does not infer a deployment from a URL or treat an old accepted version as acceptance of changed source.


### Planning did not finish

When no proposal was recorded and source is unchanged, open **Review a fresh planning request**. Review the failed attempt and cost, enter your name, confirm the exact retry, then choose **Retry planning · 1 AI step**. This starts a new request within the existing allowance; it does not reuse an unverified old output. If source changed, work is still in flight, or capacity is exhausted, this retry is unavailable. Use the other reviewed routes shown by the factory.

For browser observations in a normal web project, use its **Browser verification** plan/review controls. Jul-quiz phone/projector observations belong to that event-specific verification recipe and should not be requested for an unrelated counter or other ordinary web app.

### Fewer clicks through reviewed verification

When a stopped task has approved ready work or a supported current registered machine verifier, open **Automatic continuation → Review automatic continuation**. Preparing the review runs no check or AI request. Read its exact steps, existing limits and helper effects, enter your name, confirm, then choose **Run approved steps automatically**. Current passing verification may lead to the normal remaining QA step in that same requested sequence. QA still consumes its ordinary approved allowance; verification itself does not consume an AI role call.

The factory pauses for missing setup, stale evidence, manual observations, new dependencies/networking or exhausted capacity. It never approves a new helper or another scope for you. **Pause after current operation** lets the current bounded operation finish and prevents later dispatch; it is not force-cancel. Closing/reopening the dashboard does not resume a saved sequence automatically. See [the exact continuation behavior](automatic-continuation.md).


### If it is unclear what to click

Open the task and follow **Do this next**. Complete the fields with its current action and read the stated effect before clicking. You should not need a separate Review navigation button followed by a search for the real form. While the factory is working, wait for the observed result rather than clicking again; a failure stays with its recovery explanation and is not replayed automatically.

For a captured or edited idea, complete the problem/outcome and save it first. Once saved and ready, the same workspace offers **Plan task** as a separate AI request. If project checks are needed, choose **Completed version**, then **Review these checks**. Inspect the exact checks and limits before confirming **Use these project checks**; the factory returns to the originating task without starting planning. Remembered successful names do not approve later decisions.

Use **Full details** for the broader interface and exact historical/reference material, or Activity/evidence for observations. **Back to next step** restores the current step. Scope, capacity, networking, registered verification, independent QA and candidate acceptance keep their existing separate authority. See [the focused task guide](next-step-desk.md).

If QA asks for an independently comparable starter baseline or changed-file manifest, supported new runs now supply a protected initial snapshot automatically. Existing factory-created first runs can use their validated original setup snapshot. You do not need to invent a prerequisite explanation or edit product files to supply that proof. Missing or unverifiable history stays explicitly unavailable. QA still decides the result, and source evidence does not replace browser, phone or device observations. See [source evidence and limits](source-baseline.md).

To inspect a statement such as “all 13 acceptance criteria pass,” open the task and choose **View all 13 acceptance criteria** in Next step. Each entry shows its recorded verdict and QA evidence. You can reopen this list from a completed task after acceptance; reading it does not start work or change acceptance.

To reread what a project is for, select it and choose **Project brief** beside Overview. The inline panel shows the actual saved original idea: its problem, intended users, first useful feature and reviewed setup. It stays separate from the current task plan and acceptance criteria, and opening it starts no AI work. Projects registered without a saved intake explicitly show that no original idea is recorded. Close the brief with the same button to keep working on the selected task.
