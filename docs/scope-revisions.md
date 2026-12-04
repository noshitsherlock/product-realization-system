# Request changes before approving a scope

Open the task's **Overview** while its scope is awaiting approval. Read the proposal and acceptance criteria, then open **Request changes** if it misses your intent. Enter your name and specific feedback, review the one-planning-reply cost and remaining allowance, and choose **Request revised scope**.

The form keeps the submitted feedback visible as read-only while the product lead works. Planning uses the run's saved AI connection and existing cumulative allowance. The original task request, checks, network policy and limits stay frozen. A revision request does not start engineering.

When the revised proposal arrives, read its full scope and criteria before choosing **Approve and build**. It has a new scope identity even if the returned text is unchanged. Earlier approval links cannot approve it. You can request another revision while it remains unapproved and capacity remains.

**Scope revision history** preserves the original and earlier proposals, criteria, requester, exact feedback and outcome. Historical identities are labeled separately from the current approval target. The current proposal remains in the normal scope review.

## Limits and interruptions

Scope revision is available only for an unapproved proposal awaiting scope review. Approved, running and accepted work needs a separately scoped task. With no planning calls left, revision is refused without replacing the current proposal or increasing capacity; keep the proposal or start a separately reviewed task/run with planning capacity.

Each explicit request permits one product-lead attempt. Confirmed nondispatch follows the existing call-accounting rules; uncertain or started attempts stay charged. Refreshing or restarting never automatically repeats a model call. An interrupted attempt requires the existing inspection/recovery flow; do not keep clicking Request revised scope. An incomplete archive also stops for inspection rather than overwriting earlier evidence.

Source or HEAD changes, altered review artifacts, stale proposal identities, missing execution configuration and concurrent actions can refuse a request. The browser preserves your typed feedback and shows the reason beside the form. Review the current saved state before retrying. This feature does not revise approved engineering work or waive verification, QA, acceptance or GitHub reviews.

## CLI

Use the same execution configuration that the run expects. Read the current scope hash with `delivery work status`, write your feedback to a file outside the product's source directory, then run:

```sh
.venv/bin/python bin/delivery work revise-scope \
  --target /path/to/project --id saved-run-id \
  --scope-hash displayed-current-scope-hash \
  --actor 'Your name' --feedback-file /path/outside/project/changes.txt \
  --execution-config /path/to/execution.json
```

Feedback is nonblank text, at most 4,000 UTF-8 bytes; attribution is at most 200 UTF-8 bytes. `work status` prints the revision history and protected archive paths. Earlier review files live under the run's `scope-revisions/NN/` directory. Reading status invokes no model. Approval of the new displayed hash is a separate `work approve` action.

See the [approved scope](scope-revision-scope.md) and [verification evidence](scope-revision-qa.md).
