# Recovery layout survives QA continuation

Jul-quiz’s first-feature QA continuation was accepted by the coordinator, but the browser then threw `insertBefore: the reference node is not a child of this node`. QA continued independently and completed its existing invocation.

The recovery view places the scope and criteria inside a disclosure. Ordinary detail rendering could move the action form next to those nested criteria. When recovery became unavailable during QA, restoration tried to insert the scope into the outer review beside that still-nested form.

| Before | After | Why |
| --- | --- | --- |
| Restore outer sections using a form that may still belong to a nested disclosure | Restore scope, criteria and the owned form against the stable outer scope-revision panel | Keep insertion anchors in their actual parent and preserve section order. |
| Restore an evidence-panel reason beside a problem section nested in task context | Restore it beside the outer extension section | The reason belongs to the outer review, not task context. |

No coordinator, evidence, approval or budget code changed. Refreshing loads the repaired JavaScript without restarting the server or requesting another QA call.

Verification: a CI JavaScript contract checks strict DOM ownership for disclosure, capacity, ordinary-review and secondary form locations; it also checks preserved field objects, host controls and idempotent restoration. Sixteen intercepted browser transitions at 1440px/320px cover recovery → running QA → candidate review → acceptance display → recovery, repeated twice. All passed with zero browser errors and zero backend mutations. Acceptance states in these tests are explicitly synthetic.

The real QA invocation completed once, bringing the task to eight used AI steps. It returned further product findings and evidence requirements; the layout repair does not turn that result into acceptance. In particular, QA reported mobile overflow for long unbroken names, event-specific URL/QR evidence, projector/palette observations and an unresolved attendance/capacity finding.
