# Dashboard review preview and local-network phone testing

Status: implementation approved by the user in conversation on 2026-12-10; actual LAN enablement remains a separate dashboard review.

## Problem and intended result

Jul-quiz first-feature has a passing technical receipt for candidate `1a73f5e00134b56787a7b0eaab5d8b9161c60e51e105a76f084cab3d056ee1c6`, but needs firsthand phone/projector observations before independent QA can continue. Managed previews currently require acceptance. This prevents a dashboard-only user from starting the very app needed to finish verification. A manually started localhost server also cannot be reached by a phone on the same Wi-Fi.

Add a dashboard-first review preview for supported Python web starter candidates, demonstrated with Jul-quiz. Keep existing accepted previews for other supported starters unchanged. Do not claim universal support for native/CLI apps or arbitrary web projects.

## Approved implementation would include

1. A visible **Test the app** section in the task's QA recovery flow, available before acceptance when the current candidate, reviewed runtime and frozen project checks are valid. Show what is missing and a specific reason if preview cannot start. Opening the task starts nothing.
2. Explicit **Start app**, readiness/activity, **Open host screen**, **Open participant page**, **Stop**, and **Restart** actions. Open links only after observed readiness. Use the existing ownership/confinement model, isolated candidate source, temporary test storage and bounded logs. No terminal command or operator-created JSON is required. Preview data is clearly temporary.
3. A separate reviewed **Enable phone testing on this network** action. Display the exact selected private IPv4 interface/address, participant URL, effects and stop control before enabling. Multiple interfaces require an explicit choice; do not guess a public address. Never open a tunnel, router port or internet deployment.
4. A trusted participant-only LAN gateway forwarding to the owned loopback app. The factory dashboard remains loopback-only. LAN requests cannot access host pages, host claim/recovery/control endpoints, arbitrary upstreams or factory APIs, including through forged Host/Origin/forwarding headers or path variations. The host screen remains on this Mac. The fixed Jul-quiz launch integration configures QR and text link with the actual selected participant URL without editing product source. Do not generalize this adapter to unreviewed application interfaces.
5. Same-candidate local host and LAN participant links, clear same-Wi-Fi instructions, and troubleshooting for disconnected Wi-Fi, guest-network isolation, macOS firewall/local-network permission or VPN interference. Readiness on the Mac must not be presented as proof that a phone can connect.
6. Connect the running preview to the existing phone/projector instructions and observation forms. Show which screen to open, what to observe and where to record it. Stop/restart/refresh must explain state loss. Never record firsthand evidence automatically or pass QA/acceptance from preview readiness.
7. Preserve current candidate, frozen criteria/checks, approvals, technical receipt and AI allowance. Starting/reading/stopping previews uses no AI calls. Preserve the existing requirement to stop an owned preview before source-changing coordinator actions or commits. Always allow stopping owned resources even if the source becomes stale. No automatic replay after dashboard restart.
8. Document the complete standalone dashboard journey in README, tester quickstart and recovery/preview guides; record the circular acceptance prerequisite as concrete system feedback.

## Acceptance and checks

- An eligible, unaccepted Python web candidate can be started, opened and stopped entirely from the dashboard; accepted preview authority is unchanged.
- Source/runtime/recipe/candidate tampering refuses launch without changing product source, receipts, budgets or acceptance.
- Browser QA at 320px and desktop observes meaningful busy/readiness/error states, working links, persistent decisions across polling, disabled duplicate actions and next-step navigation.
- Loopback HTTP integration verifies the gateway's participant allowlist, actual configured QR/text link, guest flow and refusal of host/factory access, forged headers and path variants. Tests must verify exact upstream identity, not merely a listening port.
- Lifecycle checks cover owned process cleanup, failure, stale source, interrupted dashboard, stop/restart and port conflict; no unrelated process is killed or adopted.
- LAN exposure itself is enabled only by the user's separate exact in-dashboard review. Physical phone and projector observations remain human checks; implementation QA must not fabricate them.
- Run focused core/adapter tests, independent QA, CI coverage and identity checks, syntax/format checks appropriate to changed files. No dependency downloads or external product network is needed for automated tests.

## Boundaries

This approves implementation and loopback testing only. Real LAN enablement has its own finished in-dashboard review. No changes to Jul-quiz product source, event data, original acceptance criteria, AI limits or acceptance; no deployment, public exposure, new service, credentials, purchase or merge. Preserve the separately started manual test instance until the managed preview is ready; clean it up only using its recorded ownership.

The earlier recovery scope excluded new product networking. TEAM.md requires concrete scope approval before implementation; this review makes the new pre-acceptance execution path and optional LAN exposure explicit.
