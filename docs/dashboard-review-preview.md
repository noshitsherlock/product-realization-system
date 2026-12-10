# Test a candidate from the dashboard

Jul-quiz needs real phone and projector observations before QA can accept it. You can now start an eligible review copy before acceptance, without opening a terminal. The original source, data, AI allowance and acceptance record stay separate from the preview.

## Open the app on your Mac

1. Select the project and its QA task. Choose **Test the app** or open the testing section under **Resolve QA blockers**.
2. If the task first shows **Review technical checks**, use **Prepare technical checks → Run verification** and wait for a passing result. If an earlier preview is running, choose **Stop test app to unlock technical checks** first. Those checks use their own isolated app, so you do not need to start a preview for them. Then choose **Start app**. Wait for the observed **App is running** state. Readiness includes actual owned HTTP responses; a listening port alone is insufficient. Opening a task or refreshing never starts a server.
3. Choose **Open host screen** for Jul-quiz. In the new tab choose **Öppna som värd**. Keep this tab on the Mac running the factory.
4. For local participants, choose **Open participant page** in separate browser profiles or different browsers. Two ordinary tabs in the same profile share a participant identity. Join at least two participants, start the quiz from the host, and answer in the participant browsers.

The preview copies only bounded candidate source and uses temporary storage. **Stop app**, **Restart app**, a dashboard shutdown or the preview lifetime ending discards its test data. It does not erase the original project’s event database. Stop the preview before starting source-changing coordinator work or creating a local commit. Keep the factory running while testing.

Only eligible stopped Python web starter candidates with passing frozen checks have pre-acceptance review previews in this slice. Unsupported projects get an explicit reason. Existing supported accepted-version previews retain their own acceptance gate.

## Open the app on your phone

Same Wi-Fi works when a service is listening on your Mac’s network address. `127.0.0.1` and `localhost` on the phone refer to the phone itself, so a localhost preview alone cannot do this.

1. Start the local review preview above.
2. Open **Test on a phone**. Choose your Mac’s Wi-Fi/Ethernet private IPv4 address. If there are multiple interfaces, select the one your phone can reach.
3. Choose **Review phone access**. Review the exact interface, port, participant URL and effects. Preparing this review starts no network listener.
4. Enter your name, confirm the effects, and choose **Enable phone testing**. This separately authorized action restarts the isolated test copy and clears its test answers/participants so the QR uses the reviewed address.
5. Once ready, open the host screen on your Mac. On the phone, scan its QR or enter the displayed **Phone join address**. Confirm that the Swedish name-entry page opens and try joining.
6. To test multiple phone participants, use separate phones or browser profiles. The host can start the quiz after at least two participants join.
7. When finished, choose **Stop phone access and app**. The app and its participant gateway are owned by this dashboard; a restart never silently reopens network access.

Only the selected participant service is shared on the LAN. The dashboard and host pages/actions remain local. The gateway cannot serve arbitrary project files, proxy other destinations or expose host claim/recovery/control routes. No public tunnel, router configuration or internet deployment is created.

If the phone cannot connect, check the selected interface and exact URL, same Wi-Fi, guest-network isolation, VPN and macOS firewall/local-network permissions. The phone-testing section performs a read-only macOS firewall check for the exact Python app hosting the quiz. If it is blocked, allow that Python application in System Settings → Network → Firewall → Options, keeping the firewall enabled, then return to the dashboard. Allowing the terminal or Codex alone may not allow the Python listener. A known block is refused before the local preview is stopped. A successful readiness probe from the Mac does not prove that the phone can reach it. Re-review after an address, candidate, runtime or helper change; do not approve a stale address.

## Finish event verification

Put the host screen on the intended projector and inspect the QR, join link and counts from the expected viewing distance. Confirm the approved Forefront reference/palette with the organizer.

Under **Your event checks**, enter your name and write notes about observations you personally performed for this candidate and environment. Choose **Stop test app to record observations** before saving them; the preview holds the project execution lock while running. Your typed notes stay in the dashboard when it stops. Use the actual phone join URL. The phone and projector records are explicitly user-reported; preview readiness does not fill them in or pass acceptance. **Continue to QA** becomes available only when the required observations are ready. QA and candidate acceptance remain separate explicit steps.

The testing controls and preparation/review actions spend no AI steps. Continuing to independent QA uses the existing approved allowance.

See [QA recovery](jul-quiz-qa-recovery.md), [implementation QA](dashboard-review-preview-qa.md) and [the Vercel deployment prerequisite](jul-quiz-vercel-readiness.md).

If a preview address closes requests or stops responding, the supervisor removes its ready links and stops the owned services. Bounded diagnostics explain the failed phase without recording participant request data. A changed helper requires a fresh exact phone-access review; use its newly displayed URL rather than an old browser tab. See [runtime repair evidence](dashboard-preview-runtime-repair.md).
