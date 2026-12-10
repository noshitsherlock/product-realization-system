# Jul-quiz: next deployment target

The user selected Vercel as a subsequent target after dashboard-managed testing. This slice adds local review previews and separately enabled participant LAN access. It does not deploy Jul-quiz or create cloud services/accounts.

## What must change first

The current app runs a Python `ThreadingHTTPServer`, stores rounds/participants/answers/matches in a local SQLite file, and restricts host claiming/recovery to its local address. Those are local runtime choices, not a finished production deployment interface.

Vercel’s current Functions documentation states that function filesystems are read-only apart from temporary `/tmp` storage. That storage belongs to an instance, is not shared between instances and does not persist after the instance stops. Therefore copying Jul-quiz’s SQLite file into a function or `/tmp` would not provide durable event state.

The next deployment slice should cover these as one reviewable change:

- Adapt the request entry point to a supported Vercel Python application/function interface.
- Select and configure a durable hosted database, preserving transaction behavior, distinct participant identity, round replacement, matching and restart persistence. Do not select or purchase a service silently.
- Replace local-address-based host bootstrap/recovery with an explicitly reviewed production authentication and recovery flow. The private dashboard or LAN gateway is not a production host-login system.
- Configure the actual HTTPS participant URL and verify the generated QR, cookies, independent browser sessions and phone reachability against that deployment.
- Review accounts, environment variables/secrets, data retention and the exact deployment destination before publishing. Retain the current product’s acceptance/history; changed source requires fresh candidate-bound verification.

No production readiness, deployed URL or physical event success is claimed here. The local LAN preview is a way to exercise the current candidate on a phone while the production changes are separately scoped.

## Documentation checked

Retrieved through Context7 on 2026-12-10:

- [Vercel runtime filesystem support](https://vercel.com/docs/functions/runtimes#file-system-support)
- [Vercel Functions troubleshooting](https://vercel.com/docs/functions/troubleshooting)

These establish the storage limitation. The future deployment adapter/database choice still needs its own current documentation and tests when implemented.
