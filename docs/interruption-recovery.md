# Recover an interrupted coordinator attempt

Closing the browser does not cancel the factory's background worker. Reopening or refreshing the dashboard does not start another AI call. If the dashboard process itself stops during a coordinator attempt, the saved attempt remains charged and cannot be silently replayed.

Open the task's **Next step** view. **Review interrupted work** shows what can be confirmed about the old process and saved source:

1. If its process or owned process group is still alive, wait. Recovery does not kill it or start another copy. The view updates when the recorded process and its group are gone.
2. With a stopped process and unchanged source, read the recovery effects, enter your name and confirm **Recover saved state · no AI work**. A recovery note is optional; the system records the verified process/source facts with your attribution.
3. If planning had not produced a scope, the next action is **Continue planning · 1 AI step**. It starts a fresh request only when you choose it. If a scope already existed, review and approve it again before engineering starts.

Recovery clears the previous approval and in-flight marker. It preserves the original attempts, consumed AI steps, repair count, scope, checks, limits and history. It does not adopt an unrecorded report, refund a failed attempt, run checks, accept a candidate or publish anything. The exact state/source/process review is checked again inside the coordinator lock before the existing recovery transition.

Missing, malformed or unsafe process metadata; an unknown process status; a surviving process/group; changed source; or an unfinished allowance review prevents this recovery. These cases stay visibly blocked for inspection. In particular, interrupted engineering that left partial source edits is not silently adopted by the dashboard. The existing CLI inspection/recovery path remains available to a technically authorized operator; the simple dashboard route deliberately covers unchanged-source recovery only.

This is coordinator-attempt recovery. Verification helpers, package installation and GitHub publication retain their own bound recovery flows. A historical automatic-continuation sequence never replays after restart; inspect the current task and prepare a fresh explicit sequence review where available.

Owner checks: `python3 tools/test_interruption_recovery.py` uses disposable repositories, synthetic AI roles and actual owned child processes. It verifies no replay/refund, separate planning and scope approval, exact-review drift, process/group liveness, uncertain metadata and shared dashboard-worker behavior. These checks do not claim that every external provider or interrupted partial source edit can be recovered automatically.
