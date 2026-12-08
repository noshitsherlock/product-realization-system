# Factory dashboard journey — independent design assessment A

Method: dual-agent (A: `/root/journey_design_a` · B: separate browser/detector assessment). The baseline portion is Assessment A, completed without detector findings or QA conclusions. The final synthesis records subsequent B evidence and implemented refinements.

Assessment date: 2026-12-08. Mode: Operate. Scope: the four user-approved journey priorities; refinement of the approved warm Review desk.

## Design specificity verdict

The interface feels authored for a local, deliberate software delivery desk. Evergreen decisions, warm paper tones, quiet ruled task rows and explicit accepted-version receipts fit a developer reviewing agent work. Its specificity comes from the separation of scope, checks, candidate review, local save and publication. Preserve that separation. The weak point is structural repetition: task guidance, saved fields, references, next-step sections and handoff records compete along the same reading path. Additional visual branding would not solve it.

## Evidence and limits

Read `TEAM.md`, `PRODUCT.md`, `DESIGN.md`, the required Emil skill, Impeccable skill and critique playbook. Reviewed `delivery/dashboard_assets/app.js`, `next_actions.js` and `style.css` before implementation. Baseline screenshots inspected: `.git/operator-preflight/pr-feedback-fixes-qa-001/saved-fix-task-desktop.png` and `reviewed-existing-pr-update-narrow.png`. The desktop screenshot is 1440px wide and 1793px tall; its full saved task editor pushes Next step near the bottom. The narrow publication screenshot has a much longer vertical reading path through records before exact confirmation.

Baseline screenshot timestamps (2026-12-07 19:53) follow the inspected app/CSS timestamps (19:33); palette, ruled rows, guidance, tabs and controls match source. These are historical fixtures, not proof of every current state. No native browser tool was exposed to A; live testing and current screenshots belong to independent B/QA. No real project was changed, no launch material was printed and no detector was run by A.

## Overall impression and strengths

The desk is calm and credible. The biggest opportunity is to make the current decision occupy the first reading path while keeping exact evidence and history available beside that decision.

- The Overview / Activity / Changes & verification division already gives purpose, execution and evidence distinct places.
- Explicit actor fields, exact reviewed identities and separate confirmation make consequences reviewable. They must survive simplification intact.
- Status includes text and icons; native controls, focus styling and restrained motion give a sound accessibility foundation.

## Design health

Scores are 0–4, higher is better. These are source-and-baseline assessments, not measured accessibility conformance or live usability results.

| # | Heuristic | Score | Key issue |
| --- | --- | --- | --- |
| 1 | Visibility of system status | 2 | Queue grouping and run guidance can infer different meanings for stale running work. |
| 2 | Match with the real world | 3 | Clear task titles and local/remote distinction; execution vocabulary still requires interpretation. |
| 3 | User control and freedom | 3 | Explicit actions and separate confirmation; long reading paths impede returning to the relevant decision. |
| 4 | Consistency and standards | 2 | `runKind`, `itemKind`, status labels and activity status do not share one presentation vocabulary. |
| 5 | Error prevention | 4 | Reviewed identities, actor input and separate confirmation protect consequential operations. Source evidence only; QA verifies behavior. |
| 6 | Recognition rather than recall | 2 | Finding action effects requires interpreting repeated prose and locating the matching controls farther down. |
| 7 | Flexibility and efficiency | 2 | Task navigation and disclosures exist; saved editors and complete history consume routine review space. |
| 8 | Aesthetic and minimalist design | 2 | Strong visual restraint, but repeated state/effect explanations and permanent saved fields add substantial reading. |
| 9 | Error recovery | 3 | Interruption/readiness states and recovery controls are explicit; status mapping can blur waiting versus blocked. |
| 10 | Help and documentation | 3 | Contextual consequence text is present, but sometimes repeats rather than clarifies the immediate action. |
| **Total** | | **26/40** | **Acceptable — significant journey improvements needed.** |

No heuristic is n/a for this operational surface.

## Priority findings

| Before | After | Why |
| --- | --- | --- |
| **P1 — overview scanning:** `app.js:235` renders every nonempty group and every historical completed row; empty categories disappear (`if (!group.items.length) continue`). | Keep current work, waiting decisions and queued work legible as distinct sections, with honest empty text. Put completed/closed history behind named, count-bearing native disclosure. Preserve source grouping and selection. | Operators must answer “what is happening and what needs me?” without scrolling accepted history or guessing whether a category is absent. Suggested approach: `$impeccable distill`. |
| **P1 — uncertain activity semantics:** `runKind` at `app.js:147` treats unconfirmed running work as blocked; `itemKind` at `app.js:158` maps the entire in-progress group to working and guesses blockers from a label regex. | Use one frontend presentation mapping for running, waiting, blocked, queued and finished, based on explicit saved state and confirmed ownership/activity. Keep descriptive status/reason alongside the shared state. | An in-progress record must not look like a confirmed worker. Waiting for a human is distinct from failed or blocked work. This changes presentation only. Suggested approach: `$impeccable clarify`. |
| **P1 — unclear next-action effect:** `next_actions.js:28` concatenates a generic no-AI sentence, `guide.consequence` and another effect sentence. The saved-task screenshot repeats no-AI information three times. | One primary next-action navigation button; a concise immediate effect and a separate eventual-action effect where relevant. Explicitly identify AI use, project-file changes and publication. Keep the actual review form authoritative. | Users need to understand what this click does before committing attention or authority. Repeated reassurance makes consequential distinctions harder to find. Suggested approach: `$impeccable clarify`. |
| **P2 — saved fields and repeated next steps:** `renderTask` at `app.js:1099` shows full task editor before `.task-next-controls`; the task reason repeats in subtitle, guidance and Next step. Handoff pages stack historical receipt/explanation before exact decisions. | For existing saved tasks, place current guidance and applicable controls first; retain editable saved details and references under stable native disclosure. Keep exact review facts, actor and confirmation open when needed. | The baseline desktop task consumes 1793px despite no agent having started. Reducing repeated reading improves both new and returning operator confidence. Suggested approach: `$impeccable distill`. |

No P0 issue was established in this assessment. P1 findings concern decision confidence and truthful status, not an allegation that backend gates are absent.

## Cognitive load and decision overload

Intrinsic load is real: scope, AI allowance, candidate acceptance, local commit and publication are distinct decisions. Preserve those boundaries and their exact facts. Extraneous load comes from repeating the same state and no-AI claim, maintaining a permanently expanded saved editor, and interleaving historical results with current action. Germane load is supported by the existing three workspace tabs and consistent review sections; a shared state vocabulary will make that learning reusable.

Single focus and one-decision-at-a-time are partial: guidance identifies a next step, but multiple green buttons and later repeated controls weaken hierarchy. Chunking and grouping are sound visually, weaker in information ordering. The four lifecycle categories are a manageable overview; task counts within them should not become four giant equal-priority histories. Keep one primary current action and a small set of secondary navigation options. Exact approval facts belong with their confirmation even when other details collapse.

## Emotional journey

Arrival feels calm and local. Overview starts to orient the operator, but hidden empty categories leave uncertainty about what is running. Opening a task reassures through named ownership and explicit consequences, then repeated reasons and a full saved form turn reassurance into hesitation. During active work, confirmed worker feedback should allow the operator to stop monitoring. Waiting should explain who acts next; blocked should state the recovery path. Completion should feel settled, with history and optional handoff available without implying that acceptance has published anything.

## Persona red flags

- **Alex, returning power user:** reopening a saved task exposes already-known editable fields before execution controls. Completed history scales the routine reading path with past work.
- **Jordan, first-time operator:** “Open recommended task,” “Review project checks,” and later Plan task require understanding navigation versus execution. Repeated no-AI prose does not reliably explain when AI actually starts.
- **Sam, keyboard/screen-reader user:** collapsing details must retain native summary labels, keyboard reachability, current action context and focus across polls. Source supports visible focus, but this assessment does not establish screen-reader announcements or live keyboard success.

## Bounded action summary

Apply clarify/distill work only to the four approved priorities. Keep the warm palette, type, ruled composition and three-tab model. Avoid a new visual world, decorative dashboard metrics or motion. Preserve exact actor/review/authority/worker gates and all source/evidence access. Acceptance and independent verification are defined in `journey-design-scope.md`.

Questions skipped: user explicitly requested no interaction and approved these four priorities. No additional approval is needed for this bounded refinement.

## Run notes for synthesis

Target: `delivery/dashboard_assets/app.js` and journey helpers/styles. A did not change ignore configuration, invoke Context7 (review needs no new library API), run detector, inject overlays, start a live server or create temporary files. Assessment independence maintained through this report. Native-browser absence is A's fallback signal; root should combine B's detector/browser evidence and report full-run slug, ignores, overlays, cleanup and persistence separately. This file is the independent assessment archive, not the combined critique snapshot.

## Synthesis and implemented refinements

Assessment B independently reviewed the current disposable journey and scored its baseline 25/40, without seeing Assessment A. Both assessments identified repetition and uncertain recovery hierarchy. Its actual desktop/narrow observations add concrete evidence: the native missing-evidence workspace was 2604px tall and showed optional closure/capacity controls ahead of the primary verification decision. The baseline scores are pre-implementation judgments; no post-change score or real-user research is claimed.

Implemented the approved scope: current overview groups with explicit empty states; stable completed/closed history; one concise navigation effect and separate later decision effect; state classification from coordinator state rather than prose; saved-task next controls before optional editor/history; actual linked-run activity/verification navigation; scope and criteria before approval; evidence-primary recovery with optional budget/closure collapsed; four focused delivery sections; and a native project selector on narrow screens. All existing exact mutation forms and evidence remain accessible.

Independent final browser checks verified the journey at 1440px and 320px, authority record immutability, zero navigation POSTs/provider/remote calls, keyboard tabs, editor/focus/disclosure/checkbox persistence, and full scope appearing before its confirmation. The native workspace capture reduced to 1692px in the controlled example; this is one fixture observation, not a measured productivity claim. A remaining verification/allowance label mismatch was fixed in the bounded confirmation pass. The sole mechanical detector warning was the explicitly approved warm cream palette; it was retained.

See [scope](journey-design-scope.md) and [independent verification and limits](journey-design-qa.md). Real colleague usability testing remains the next evidence source. Questions skipped: the user explicitly requested autonomous completion without interaction.
