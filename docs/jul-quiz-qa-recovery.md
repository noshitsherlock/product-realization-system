# Recovering a Jul-quiz QA checkpoint

**Current operator flow:** use [Test & verify](guided-test-verify.md), with one mounted workspace for version checks, app testing, editable drafts, combined finish/save and explicit QA. The sections below document the earlier recovery implementation and its history; do not follow the old separate stop-and-record order.


Open the project and its task, then choose **Test the app** or **Resolve QA blockers**. Use the [dashboard testing walkthrough](dashboard-review-preview.md) to start the candidate and separately enable same-Wi-Fi participant access. The next-action button opens app testing, phone setup or the first missing event observation according to the current preview state. **Continue to QA** stays disabled until both required observations are recorded. This keeps the original scope and acceptance criteria; preparing evidence does not approve the candidate.

1. If a repair needs more AI capacity, prepare and review an exact allowance. The number is a cumulative ceiling, including earlier steps. Approving it starts no AI work. **Start reviewed repair** is a separate action.
2. Material source findings can be repaired even when QA marked the related criteria passed or blocked. Findings must match the candidate; earlier reports remain historical after a repair.
3. Choose **Prepare technical checks**, review their local effects, then **Run verification**. The trusted Jul-quiz recipe uses an isolated source copy, disposable storage, owned loopback processes and independent browsers. It checks the configured QR image, concurrent joins, distinct sessions, restart persistence, round replacement, matching, local-owner host recovery, Unicode validation and keyboard/layout behavior. It makes no event deployment or external join request.
4. The passing technical receipt is saved automatically and QA stays paused. Under event checks, record firsthand phone and projector observations from an authorized real environment. These are explicitly **user-reported**, bound to the candidate and technical receipt. They do not automatically pass a criterion.
5. Continue to independent QA only when the required evidence is ready. Candidate acceptance remains a separate decision.

A failed technical assertion offers an explicit **Request QA review of failed checks** action. It spends one approved AI step on diagnosis, grants no acceptance, and never starts another repair automatically. Changed source, unverified cleanup, corrupted artifacts or an unrelated recipe cannot use that path. Exhausted capacity requires a separate exact review.

The phone check requires a supported, reachable event URL different from the local origin. The projector check requires the intended display, viewing distance and approved palette. A local fixture cannot prove either. Participant-only LAN access has its own exact dashboard review. Internet hosting, tunnels and deployment require their own authorization; until then those checks correctly remain pending.

## Implementation evidence

During this slice the operator approved a ceiling of 12 total AI steps, retaining two fix rounds, and started the actual Jul-quiz repair in the dashboard. Engineering completed step 7 and paused before another QA call. The repaired candidate `1a73f5e00134b56787a7b0eaab5d8b9161c60e51e105a76f084cab3d056ee1c6` passed all 12 technical groups in an isolated runtime preflight and then in the actual registered dashboard run, with verified cleanup and unchanged source. The task remains at the event-observation checkpoint with 7 of 12 AI steps used. This is technical evidence, not physical event evidence or final acceptance.

Independent recovery contracts and browser UI fixtures are documented in [the QA report](jul-quiz-qa-recovery-qa.md). Synthetic UI tests do not represent user approvals or physical observations. Attendance limits and load behavior remain separate follow-up work.

| Before | After | Why |
| --- | --- | --- |
| Repeated incomplete browser plans and generic retry messages | One ordered recovery panel | Show which prerequisite changes the next action. |
| Technical and physical checks mixed together | Trusted technical recipe plus attributed event observations | Keep evidence honest and actionable. |
| Call totals without a practical explanation | Cumulative AI-step allowance with separate approval and repair | Explain cost and avoid accidental repeated work. |
| Old details competing with the next action | Historical evidence and scope in disclosures | Keep the current decision readable. |

After a source repair, technical proof must be refreshed before starting another test preview. If a preview is already running, the next action opens **Stop test app to unlock technical checks**, then **Prepare technical checks → Run verification**. Observation fields unlock after that result passes. See [the ordering repair](verification-before-preview.md).
