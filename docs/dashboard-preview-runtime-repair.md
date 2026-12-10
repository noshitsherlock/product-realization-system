# Preview startup focus and gateway response checks

The operator reported that Start app moved the page and that the reviewed LAN URL returned no page on either the Mac or phone. The active gateway listened on the reviewed interface, but an actual HTTP request returned EOF without headers. The loopback app itself responded successfully. Standalone and loopback-supervisor reproductions passed, so those tests did not establish the cause of the existing live instance.

## Changes

| Before | After | Why |
| --- | --- | --- |
| Disabling/hiding the clicked preview button drops browser focus to the page | Focus stays on the nearby stable status text with `preventScroll` | Preserve the operator’s place through startup; retain a useful keyboard destination. |
| A live gateway thread and valid upstream nonce imply ready | A bounded HTTP request to the exact gateway address must also return its sanitized health response | A listening socket alone does not establish a working participant endpoint. |
| A gateway can remain ready while requests fail | Repeat the gateway response check during operation; failure clears links and tears down owned resources | Avoid continuing to offer a broken address. |
| Request-dispatch exceptions disappear into discarded worker stderr | Keep bounded class/phase/trusted-line diagnostics without messages, headers, cookies, names or URLs | Make the failure inspectable without exposing request data. |

Production-shaped regressions cover isolated `-I -u` supervisor launch, sanitized environment, actual gateway HTTP/assets/participant endpoints, refused host routes, secret-safe diagnostics, startup failure and failure after readiness. Injecting a handler-setup failure reproduces the empty-response symptom and must never establish readiness. It is not evidence that the original live error had that same exception.

A Chromium browser check observed unchanged viewport geometry through startup and confirmed that focus now remains on the preview status instead of the document body. This confirms focus handling in that browser; it does not claim that every browser’s original scrolling behavior was reproduced.

The updated actual launch reproduced an empty response with zero dispatched requests and no handler errors. A read-only macOS application-firewall query then confirmed that incoming connections to the actual Python.app hosting the preview were blocked. The local interface was active and its route was local. The user manually changed that application entry to allow incoming connections; a subsequent read-only query confirmed permission. The factory changed no firewall setting.

The dashboard now checks the exact runtime’s Python application and shows the blocked path plus setup instructions. A known block disables network enablement and is rechecked before stopping the local app or writing a phone-access approval. Unknown status never becomes a fabricated permission result; the actual HTTP readiness check still applies. Read-only diagnostics use only bounded socketfilterfw query flags, a minimal environment and a timeout.

The broken owned preview was stopped and the dashboard restarted. A fresh local app and an exact new private-interface review were prepared. LAN enablement remains a separate user action because the review binds the changed helper bytes. Old participant URLs are no longer live. After the user enabled the updated review, the actual LAN gateway served the participant HTML, JS, CSS, participant API and sanitized health with HTTP 200; host routes remained HTTP 404. The actual generated QR PNG independently decoded to the exact current LAN URL. The user separately reported in chat that the page opened on their phone, joining succeeded, and the host showed one joined participant. Those are attributed user observations, not an agent-observed physical test or an automatically recorded acceptance result. The preview was left running with that participant intact.

See [independent QA](dashboard-review-preview-qa.md) and [the dashboard walkthrough](dashboard-review-preview.md).
