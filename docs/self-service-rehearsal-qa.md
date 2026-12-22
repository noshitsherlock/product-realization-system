# Self-service rehearsal: independent QA

Date: 2026-12-22. Scope: [the rehearsal](self-service-rehearsal-scope.md). Final actual coordinator QA **passed all 13 exact approved criteria**, with no findings or blockers, after the user approved one additional QA assessment. The real candidate remains `d73636068890cdfc6ad74e25f4178937a92ac4f5b58b38f9cfaf7410f129b5f4`. Supporting independent evidence comprises 26 recovery checks, 24 source-baseline probes, 26 actual Chromium activation-observer checks, and 35 actual-app checks with the historical Reset qualification below. The user subsequently recorded local acceptance of that exact candidate. A separately reviewed local commit is also recorded below. External GitHub handoff remains separate and unapproved.

## Evidence boundaries

The framework checks use disposable Git repositories, actual stopped/live subprocess records, actual dashboard HTTP and rendered browser controls, and explicitly synthetic model replies. The separate app checks run a copy of the real provider-generated Factory Tally candidate at `d73636068890cdfc6ad74e25f4178937a92ac4f5b58b38f9cfaf7410f129b5f4`. Browser storage and application processes belong to the isolated copy. No product source, real app data, native clipboard, phone or remote repository was changed by independent QA.

Private evidence is under `.git/operator-preflight/self-service-rehearsal-001/qa/`. The QA scripts and screenshots are supplemental observations, not registered verification helpers, coordinator receipts or acceptance decisions. Actual provider reports and coordinator evidence remain separately recorded in the disposable project's protected run metadata.

## Actual interruption and recovery audit

The operator deliberately killed the isolated dashboard while its first actual Codex product-lead request was running. Independent inspection found:

- The dashboard and then the recorded provider PID were absent, while the actual provider output ended in `turn.completed` and contained a structured report.
- The wrapper's `process.json` still said `completed: false`, because the killed dashboard never recorded completion. This was not treated as an unstarted or free call.
- Before recovery, the run retained exactly one started attempt, its original definition and expected source fingerprint, and an unresolved inflight record. Independent source hashing matched the original fingerprint.
- After the explicit GUI recovery, the checkpoint was `ready`/`lead`, inflight and approval were clear, and the original attempt, definition, limits, fix count and source remained intact. The only new event was attributed `run.recovered`; no additional model attempt had started.

Artifacts: `interruption-independent-observation.json` and `recovery-independent-observation.json`. The recovery does not adopt the orphaned report or silently repeat it. A new planning request is a separate explicit decision and consumes the remaining allowance.

## Framework recovery checks

`interruption-independent-results.json` records 26 passing checks; `interruption-browser-final.log` contains the completed execution. The tests independently refused recovery for a live process, missing evidence, a symlinked process record, changed source, a stale state review, a forged process group and oversized evidence. Each refusal left saved state and model-call history unchanged.

At both 1440px and 320px, the actual focused form showed the stopped/unchanged-source facts and consequences, began with unchecked consent, and accepted a blank optional note. Reloading and reopening the task started no POST or model call. The single explicit recovery POST preserved the charged attempt, exact definition and repair counts, cleared old approval, and exposed the separate **Continue planning · 1 AI step** control without asking for a fabricated prerequisite. Both layouts fit the viewport and produced no JavaScript errors. The review and recovered-state screenshots were inspected.

The first private QA invocation assumed page reload reopened the selected task. The dashboard returns to the board; the test was corrected to reopen the saved card through its normal control. The corrected complete invocation passed. This was a test navigation assumption, not an implementation repair.

The completed recovery runner was promoted to `tools/interruption_recovery_browser_independent.py` and added to the existing CI browser job. Its exact portable command passed the same 26 checks with no JavaScript errors. It uses only temporary fixtures and writes output to `.git/operator-preflight/interruption-recovery-001/qa/`; it contains no live pilot metadata or credentials.

## Source-baseline provenance checks

`source-baseline-independent-results.json` records 24 passing probes; the completed output is `source-baseline-independent-complete.log`. Independent temporary-project tests rejected a changed or symlinked run-start baseline, an unbound current candidate, a wrong original source fingerprint, an unrelated owner, altered setup approval, altered original snapshot bytes, a changed frozen recipe, and a mismatched destination. Each refused comparison left the run state and source unchanged.

The valid legacy path reconstructed the original approved setup rather than treating current files as historical source. After a controlled edit in the temporary project, its candidate-bound delta retained the actual original byte hash and identified precisely the modified path. A genuinely new source comparison permitted one assessment of an explicitly approved source-review criterion. Identical evidence could not authorize another identical QA attempt, and an independent missing browser requirement remained blocked with browser coverage unchanged. The source observations did not create an acceptance verdict.

The private probe initially attempted to corrupt the deliberately read-only fixture recipe without changing that temporary file's permissions; it was corrected to construct the intended tampered input. A wording-exact assertion was also replaced with a semantic check that source attribution is present and browser-coverage/acceptance fields are absent. The completed final probe run passed without changing implementation. These tests are separate from the actual pilot's original-setup comparison and subsequent coordinator QA decision.

## Actual app observations

`app-independent-results.json` records 35 passing checks; the completed command output is `app-independent-final.log`. Source fingerprints before and after the checks matched the exact engineering candidate. `actual-app-320.png` and `actual-app-1440.png` were inspected and show readable controls, a visible focused Reset button, and no clipped content.

| Approved criterion | Independent observation |
| --- | --- |
| AC-01, AC-02 | Each fresh isolated browser context displayed 0 and exactly one native Increment and Reset button. |
| AC-03 | Three actual clicks visibly produced 1, 2 and 3 in sequence at both widths. |
| AC-04, AC-06 | Reset changed a nonzero count to 0; a repeated reset and same-origin reload kept 0. |
| AC-05 | Same-origin reload retained 3; the next increment displayed 4. |
| AC-07 | Independent Tab/Enter/Space checks established focus and expected visible counts; the original Reset result alone did not establish multiplicity. Fresh registered observations later counted exactly one trusted Reset click for Enter and Space at both widths. Actual coordinator QA8 passed this unchanged criterion using those new facts. |
| AC-08 | At 320px and 1440px, page width did not overflow; heading, count and controls had positive unclipped geometry within the viewport. Screenshots were inspected. |
| AC-09 | The real copied app accepted port 0 and reported a usable actual port. Its owned listener was observed on `127.0.0.1`; both test children were boundedly stopped/reaped and their ports closed. |
| AC-10 | Real HTTP health returned status 200, project Factory Tally and status ok. The token field was absent without the environment value, matched an ephemeral value when supplied, and that value was absent from all copied app files afterward. |
| AC-11 | All three recorded frozen checks had return code 0, `guest_started: true` and the exact candidate. Their stdout/stderr bytes matched the saved output hashes. QA did not replace the coordinator's recorded checks with its own assertions. |
| AC-12 | Independent source review confirmed the localStorage read and the writes reached from Increment and Reset. Persistence was also observed through the visible count across reloads. |
| AC-13 | Comparison with the reviewed original intake file hashes found exactly the three approved static files changed and no additional source files. Server, startup/health, tests and other original files matched their original hashes. The observed app made only owned-origin requests. This supplemental comparison does not imply the coordinator already had trusted baseline evidence. |

No browser JavaScript error occurred. The app probes never used the actual pilot's browser storage or saved application data. The initial QA script checked a nonexistent `passed` field in frozen results; it was corrected to verify the actual return code, guest-start flag, exact candidate and output identities before the completed run. No product code was changed to satisfy that assertion.

The initial supplemental result wording claimed exactly one Reset activation from its final displayed 0. That exceeded the observation: duplicate Reset activations would also produce 0. Actual coordinator QA correctly identified this distinction. The supplemental labels and this report were corrected; the original artifact is retained as `app-independent-results-original-wording.json`. No extra passing observation was invented, and these 35 checks do not establish the missing activation multiplicity.

## Registered browser evidence audit

The operator then ran the actual reviewed dashboard browser plan. Its registered attempt `9ea7591dc1cc9fd5b9a0564b` passed all five cases at both 1440px and 320px. Independent audit verified receipt hash `7107d52c8f1ed7c06572fdfd540131e2b8351d19397bb21f757a59cc161d31b7`, all 13 artifact hashes/sizes, the report observations against the registered receipt, the exact engineering candidate, and the recorded unchanged-source/owned-cleanup facts.

The actual observation JSON contains `no_horizontal_overflow: true` for every case and keyboard-focus observations for both Increment and Reset with `focus_visible: true` and solid 2px outlines. Both viewport files contain no page errors. The trusted desktop keyboard and narrow Reset screenshots were inspected and show readable controls and visible focus. These are existing adapter observations, even though arbitrary declarative focus-assertion verbs remain unsupported. No new browser capability or custom verifier was needed for these criteria. The initial documentation-based concern about focus/overflow evidence was resolved by inspecting these actual bound artifacts.

The audit is recorded separately in `trusted-browser-receipt-audit.json`. Unlike the supplemental app probes above, this browser output belongs to the coordinator's actual registered verification path; its passing status still does not imply candidate acceptance or establish how many Reset activations occurred. The existing runner supplies focus and overflow observations, but the reviewed traces currently show the Reset result rather than an activation count.

## Native activation observer checks

The real coordinator blocker led to a fixed trusted adapter measurement, not a product source change or a new model-supplied script. `python -m adapters.web.test_activation_browser_independent` passed 26 independent actual Chromium checks and was added to the existing CI browser job. Its synthetic documents and result are under `.git/operator-preflight/browser-activation-001/qa/results.json`; the completed pilot QA log is `activation-browser-independent.log`.

At both widths, a normal Reset button produced one trusted click for Enter and one for Space. A deliberately faulty keydown handler called `.click()` without preventing the browser's default activation. Both faulty presses still displayed 0, but the observer correctly recorded two clicks: one trusted and one synthetic. The event records retained the actual Reset identity, and both key/count pairs survived the compact case evidence. A bounded QA excerpt retained duplicate-activation facts before oversized unrelated sections. Source observations are still separate from acceptance verdicts.

An absent observer, document navigation and exhaustion of the 128-event buffer produced incomplete observations rather than a fabricated zero/one count. No JavaScript error occurred. The measurement describes button click events during reviewed key-down/key-up dispatch through the post-action snapshot; it does not claim to count internal application callbacks or arbitrary future activity.

These independent adapter checks do not rewrite the old registered browser receipt. The operator separately reviewed and ran the updated frozen recipe against the same candidate and declared browser plan. Its fresh actual attempt `3663cf4da73240f44233b5d5` passed all five cases at both widths. Independent audit verified new receipt `ae2041b32e30a5ec873a497a6cbd0e4cbf1d9386d617bdc10dbfc7e65ed886ad`, all 13 artifact hashes/sizes, unchanged candidate source, owned cleanup, and all 21 saved immutable original-receipt/bundle file hashes.

Both fresh viewport artifacts record Reset Enter and Reset Space as complete single-click observations, each with one trusted click and zero synthetic clicks. At the initial independent observation, the run still had seven charged attempts, the original effective seven-call/two-fix limits and its old saved receipt pointer. The operator subsequently used the actual budget-aware **Record result; review QA capacity** action. It saved the fresh receipt and stopped at the known QA limit without starting another model call. The historical blocked QA and original immutable receipt artifacts remained intact.

`fresh-activation-receipt-audit.json` records the initial receipt/history facts. The earlier `fresh-activation-qa-context-preview.txt` remains explicitly an unpersisted preview, not a model prompt or state change. After the operator's capacity action, `persisted-fresh-activation-context-audit.json` and `fresh-activation-qa-context-persisted.txt` independently verified the real saved context. It retained all four Reset key facts in an untruncated native-observation section and passed the substantive new-evidence gate. At that observation the checkpoint remained blocked on the QA limit, with seven attempts, no inflight work, unchanged source and unchanged effective limits. These reads started no model work and changed neither saved run nor registry bytes. The separately approved eighth assessment is recorded below.

## Final coordinator QA and remaining handoff

The actual imported source baseline was independently checked against the exact candidate: it verified the original approved setup, exactly three modified static files and four unchanged original files, without changing source, saved run or registry bytes. `actual-imported-source-baseline-audit.json` records that result. The saved pre-QA dashboard artifact showed the current **Send this verified version to QA → Continue to QA** path with no missing-setup warning and no POST or JavaScript error. A concurrent read-only browser check reached the run after the operator had already started QA, so its obsolete-button timeout was not treated as a routing failure.

The seventh actual role attempt passed 12 of 13 criteria, including the newly supplied source-baseline evidence, and blocked AC-07 because the original result could not distinguish duplicate idempotent Reset activations. It reported no source defect or finding. That historical blocked report remains intact; neither a scope waiver nor repeated old evidence was used to pass it. Fresh actual activation observations supplied the previously missing facts for a separate QA assessment.

Before user approval, the operator prepared exact extension `8ff50eb5cd10561f4744dd7d35aa8982be8a308c3c458a1dedf62dc507869658`. Independent inspection at that checkpoint confirmed seven charged calls, zero consumed fixes, no inflight work, unchanged effective limits of seven calls/two fixes, a proposed total of eight calls/two fixes, and approval `null`. Candidate, original definition, pending QA action and all 21 saved immutable earlier receipt/bundle hashes matched. Pure API reads changed no saved state; the API offered only `approve-extension`. This pending observation is historical and is distinct from the user's later recorded approval.

The real rendered focused view was independently inspected: **Approve the exact QA allowance**, the proposed 7→8 total with one remaining call after approval, unchanged repair allowance, the actor field, and one **Approve extension** action. It showed no competing new-plan action, made no POST and produced no JavaScript error. Preparing this review started no AI; its approval and later QA continuation remain separate explicit steps. Evidence: `pending-eighth-qa-independent-audit.json`, `pending-eighth-qa-ui-independent-audit.json` and `pending-eighth-qa-approval-1440.png`. The old job banner/task-queue subtitle still used secondary evidence-attention wording in that captured view; this was reported as a historical-copy consistency issue, not mistaken for another missing current proof or an authority failure.

The user then approved the exact extension through the GUI; the saved actor is `Tommy`, and the matching `extension.approved` event precedes attempt 8. The user separately started QA. Independent audit verified eight unique attempts numbered 1–8, including the still-charged interrupted first request, zero fix rounds, effective limits of eight calls/two fixes and no inflight work. The exact original definition and scope approval remain unchanged.

The actual eighth provider process completed with return code 0 and a `turn.completed` event. Its structured report exactly matches both `reports/08-qa.json` and the saved coordinator report: verdict `accept`, all 13 original criterion strings in their approved order with passing evidence, findings `[]` and blockers `[]`. The actual prompt contains fresh receipt `ae2041b32e30a5ec873a497a6cbd0e4cbf1d9386d617bdc10dbfc7e65ed886ad`, native activation observations and verified source changes. The before/after source fingerprint is the unchanged candidate, the old 12-of-13 QA report remains blocked on its historical evidence, and the original 21 immutable artifact hashes still match.

`final-qa8-independent-audit.json` records that final actual QA audit. Its observed state was `awaiting_acceptance`; the audit changed no run or source. The user then recorded acceptance through the GUI at 11:58:01 UTC, with saved actor `Tommy` and the exact candidate. A separate independent read verified state `accepted`, the matching `handoff.accepted` event, the 13 passing criteria, eight charged calls, zero fixes and no inflight work. `user-acceptance-independent-audit.json` records those facts and the accepted source file hashes. No second acceptance was submitted by the operator or independent QA.

## Read the recorded criteria after acceptance

After the user accepted the app and returned to the board, the focused result gained a native **View all 13 acceptance criteria** disclosure. Independent read-only testing of the actual accepted task passed 14 checks at 1440px and 320px. Every criterion, status and evidence string exactly matched the actual eighth QA report in its approved order. Enter opened and closed the disclosure; it remained open and focused across actual dashboard polling, without horizontal overflow, POSTs, JavaScript errors, a second acceptance or a saved-state change. Evidence: `accepted-criteria-independent-results.json` and `accepted-criteria-1440.png`/`accepted-criteria-320.png`.

A small `qa_criteria_journey` was added to the existing `tools/next_step_desk_browser_independent.py` CI runner. Its targeted execution passed 14 additional synthetic-fixture checks covering the same recorded verdict/evidence rendering before and after explicit acceptance at both widths. No broader browser suite or live provider was rerun for this presentation change. Unknown/failing QA lists were not separately exercised in this narrow follow-up; source inspection confirmed that the renderer uses each recorded verdict and supplies neutral missing-evidence text rather than inventing a passing result.

## Read the original project brief

The subsequent project-header **Project brief** control passed 14 independent read-only checks on the actual Factory Tally project at 1440px and 320px. The displayed project name, problem, intended users and first feature exactly matched its linked original saved intake. The setup name/description matched the approved `local-web-v1` starter, rather than a task or newly inferred idea. The narrow screenshot was inspected and the original text remained readable without horizontal overflow.

Keyboard activation opened and closed the inline panel. Actual polling preserved its open state, button focus and scroll position, while the same accepted task remained selected. No POST, model work or JavaScript error occurred; the run, original intake and registry bytes stayed unchanged, and the committed product tree remained clean. Evidence: `actual-project-brief-independent-results.json` and `actual-project-brief-1440.png`/`actual-project-brief-320.png`. These actual linked-project checks are separate from the engineer's 25 fixture-browser checks of imported/no-idea handling, literal text and other projects; the actual pilot does not establish those branches by itself.

## Local commit handoff

After the user's acceptance, the operator separately reviewed the accepted delta and created local commit `98ae498814178cae72c7a0948932da85a91924e8` through the dashboard. Independent Git inspection verified that HEAD is this initial commit on `refs/heads/main`, with no parent. Its seven committed file contents exactly match the hashes captured at the user's acceptance. The actual tree, candidate, branch, parent, review hash, completed intent, receipt hashes and manifest agree. Both author and committer use the reviewed generic `Factory rehearsal operator <factory-rehearsal@example.invalid>` identity.

`local-commit-independent-audit.json` records that audit. The product tree is clean and has no configured remote. It retains the same single user acceptance, one exact extension approval, eight charged calls, zero fixes and no inflight work; QA submitted no second acceptance or mutation. Comparing accepted file bytes is deliberate: the commit changes HEAD, so the historical precommit candidate fingerprint is not claimed to be a new QA pass for arbitrary later Git state.

External repository creation, publication, PR feedback, merge, reviewed local update and their final restart audit have not been independently closed here and remain outside the current external authorization. Another provider, machine, native application, physical device, larger project and fully unattended operation are not established by this rehearsal.

Coordinator follow-up: the completed-job banner now labels its outcome as a previous recorded step and points to Do this next, avoiding a stale missing-evidence instruction. The queue retains its broader verification-attention subtitle while the exact current allowance review is shown prominently. This text-only follow-up does not alter saved outcomes, evidence or authority.
