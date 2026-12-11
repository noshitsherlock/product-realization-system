# Test & verify from the dashboard

Open Jul-quiz and its task, then use **Test & verify**. The highlighted stage tells you what to do next. You can revisit other stages without losing notes. This guided flow currently supports the Jul-quiz Python web verification profile; other project types retain their existing controls.

## 1. Check version

After a source repair, the new version needs its own technical proof. Choose **Prepare technical checks**, review their local effects, then **Run verification**. These fixed checks start their own isolated app copy; do not start a preview first. If an earlier app copy is running, the stage offers a stop action first. Wait for the observed result. Preparing and running these checks uses no AI step.

If a fixed technical check fails, this stage offers a separately confirmed **Ask QA to review failed checks** action when the existing allowance permits it. It submits the recorded failure for an independent AI review; it does not turn the failed check into passing evidence.

Old observations remain historical. Source or session changes clear confirmations rather than silently verifying a new version.

## 2. Try the app

Choose **Start app** and wait for actual HTTP readiness, then **Open host screen** on your Mac. Choose **Öppna som värd** in the quiz. The separate participant link is for joining, not hosting. Use separate browser profiles/devices for distinct participants. A quiz needs at least two joined participants before it starts.

For a real phone, open **Test on phone**, choose the Mac's private IPv4 address, and **Review phone access**. Review the exact address and effects, enter your name, explicitly confirm, and **Enable phone testing**. This restarts the isolated copy with temporary event data so its QR uses the reviewed address. Keep the factory running and the phone on the same reachable network. Open the displayed phone link or scan the host QR; localhost on a phone refers to the phone itself.

The gateway shares only participant routes. Factory and host controls remain local. The dashboard checks macOS Firewall for the exact Python.app; if blocked, manually allow that app in System Settings → Network → Firewall → Options, keeping the firewall enabled. An HTTP check on the Mac does not prove phone access. Re-review changed launch metadata instead of using an old address. No tunnel, public hosting or deployment occurs.

## 3. Record your test

Your name and notes stay editable while testing. Drafts autosave on this Mac and are not evidence. If saving fails, the notes stay in the form and **Save draft** retries. Earlier-version notes are read-only and confer no approval.

Confirm the phone checkbox only after personally opening the exact displayed URL on a real phone and seeing the Swedish name-entry page. Add optional details about your test.

For the event display, enter the actual display/projector, viewing distance and approved palette/reference. Confirm the QR, join link and counts were readable, and explicitly confirm your firsthand check. You may use the current Forefront-inspired palette as your reference, but that button does not claim you checked a projector.

Choose **Finish testing and save observations**. The factory captures the owned app's actual link and QR, independently decodes the QR, stops the temporary app and saves only explicitly confirmed observations. Progress names each operation. A failure retains the notes; **Retry finishing this test** continues the frozen operation without inventing evidence or starting QA.

**You can save the phone test now and leave the office projector check pending.** Later, test the display on the same unchanged candidate with valid technical proof. The saved phone record stays attributed to its original session. A new source version needs fresh evidence. Starting another preview creates new temporary event data; stopping a preview does not erase the original project's stored event data.

Emergency stop remains available. If you stop before finishing, the factory cannot retroactively capture an app that is gone; start a fresh test session and confirm what you actually observe.

## 4. Send to QA

This stage names missing evidence beside its disabled action and shows your saved phone/display reports for review. Check those reports against the actual intended event environment; a personal-computer display check does not establish office/projector readability. The button becomes available only when current technical proof and the required physical observations are saved. Choose **Send this version to QA** once. It uses one approved independent AI review step. While QA works, the dashboard shows progress and blocks duplicate requests. A draft save, app start or technical check does not spend an AI review step.

If QA reports a source defect, review the exact repair and any separately required allowance. Preparing or approving an allowance does not itself run an engineer. Repairing source creates a new candidate and returns testing to version checks. Never keep retrying QA against unchanged missing proof.

QA success and **acceptance** are separate. Review the result before explicitly accepting the exact candidate. Acceptance does not commit, push or deploy it.

See [scope and boundaries](guided-test-verify-scope.md), [independent QA](guided-test-verify-qa.md), and [Vercel prerequisites](jul-quiz-vercel-readiness.md).

## When reopening invalidates saved checks

If Check version says **Frozen check output changed**, a saved artifact identity no longer matches. The contents may be identical while the operating system reports a different disk identity. Do not treat the old technical receipt as current proof or edit its saved identity.

Choose **Re-run approved project checks**. The stage shows the exact already-approved commands and their effects. This explicit action uses the existing sandbox, appends fresh check results, preserves old records, and spends no AI step or repair round. Stop any running test copy first. A failed rerun remains blocked. An interrupted rerun retains its checkpoint for inspection before any retry; neither starts an engineer or QA automatically.

After the project checks pass, prepare and run fresh technical verification, then continue with Try the app. A historical “passed” technical result cannot unlock the new session. The technical panel has no separate Continue to QA button: only **Send to QA** in stage 4 can request that review after all evidence is valid.

If finishing fails, read the specific message beside the Finish button. A failure after a durable capture may offer **Retry finishing this test**, which continues the frozen checkpoint. If the earlier app session has stopped and no resumable proof exists, its failure remains historical: use **Try the app** to start a fresh reviewed session. Your note text stays saved, but review the confirmations for that session's current link. Do not copy an old link or repeatedly request QA to replace missing evidence.


## Software completion and later event checks

The supported profile can now review the exact AC-09 amendment through **Software completion & event readiness**. After explicit approval, the intended projector remains **Pending** separately from software QA/acceptance. The saved computer and phone observations remain attributed to what they actually tested. Missing or failed software/phone proof still blocks continuation.

Use **Checks & history** to read earlier results and review an explicit retest, including after software acceptance. An accepted event retest opens the temporary app flow with **Return to Checks & history**; the original observation form is not repurposed as new event proof. Follow the [software/event walkthrough](software-completion-event-readiness.md) for the exact sequence and version/environment limits.
