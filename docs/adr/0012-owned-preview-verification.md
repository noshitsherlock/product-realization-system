# ADR-0012 — owned preview observations and frozen QR compatibility

- **Status:** accepted for the guided Test & verify slice.
- **Date:** 2026-12-10

The guided flow needs to independently decode the actual owned preview's QR image before stopping its temporary app. Its evidence controller belongs to the delivery core. It must not import a concrete adapter merely to reuse a pure image decoder or validate a private address. ADR-0002's containment rule remains unchanged.

`delivery/qr_observation.py` owns the pure, bounded QR decoding utility used by new guided observation code. It currently has exactly the same bytes as `adapters/web/jul_quiz_qr.py`. The existing adapter file remains an immutable compatibility bridge: a reviewed technical recipe freezes that file, and a real product's passing receipt already binds its bytes. Changing its imports or replacing it with a wrapper would invalidate that receipt.

This temporary duplication is deliberate. `tools/test_qr_observation.py` pins the legacy hash and checks byte-for-byte parity, so the two copies cannot silently drift. A later technical-recipe migration may consolidate them only with explicit recipe preparation and fresh verification. It must not rewrite the frozen helper as an incidental cleanup.

The preview manager validates canonical private IPv4 input using core policy. The concrete participant gateway independently validates its listener at the adapter boundary. This repeated validation avoids a core-to-adapter dependency and does not widen network permission. Exact user review is still required before exposure.

Concrete supervisor and gateway HTTP tests live under `adapters/web/`; core tests exercise delivery authority and contracts without importing those adapters. CI runs both test sets. The fixed supervisor remains the existing runtime boundary, while core code records only bounded, sanitized observations and helper identities.

This decision adds no orchestration-port operation, provider dependency, permission bypass, containment exception or approval waiver. Existing technical helper bytes and product receipts remain unchanged.
