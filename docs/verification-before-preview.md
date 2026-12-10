# Fresh technical checks precede app testing

**Updated interface:** [Test & verify](guided-test-verify.md) now guides this ordering. Drafts stay editable during preview; the combined finish action captures proof before stopping. The lock and current-version technical gates described below remain enforced.

After the Jul-quiz source repair, the current candidate was different from the prior technical receipt. The operator started a new preview and enabled phone testing, then could not enter event observations. The latest Prepare technical checks action had failed because that preview held the project execution lock. The old next-action logic prioritized starting previews over refreshing technical proof, and a generic preview hint concealed the reason the fields were disabled.

The dashboard now orders the recovery steps explicitly:

1. If an app is already running and technical proof is missing, **Stop app before technical checks** navigates to **Stop test app to unlock technical checks**. Stopping is explicit and clears only temporary preview data.
2. With the preview stopped, **Review technical checks** opens **Prepare technical checks → Run verification**.
3. Passing current-candidate technical proof unlocks Start app, phone setup and observation fields. Recording still requires stopping the preview, as before.

Source repair and exact capacity decisions retain higher priority. The preview’s Start/Restart and phone-setup controls cannot invite another lock conflict while required technical evidence is missing. The technical preparation control is disabled during an active preview, with a specific stop action and explanation beside it. The field explanation names the missing prerequisite rather than implying that typing should work already.

No locks, evidence requirements, approvals, budget limits or candidate identities were changed. The actual running preview was left intact; the operator decides when to stop it. No model or real verification invocation was requested by these UI tests.

Verification covers navigation ordering across active/stopped previews, source-repair/capacity priority, and progression from missing evidence to unlocked testing. Existing navigation contracts remain in place. Browser checks use the actual stopped-at-QA task as a read-only basis and intercept every mutation while checking desktop and narrow layouts.
