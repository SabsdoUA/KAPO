# MVP scope decisions, December 2026

Recorded 11 December 2026 for the open questions in
[spec.md](../../specs/001-kapo-marketplace/spec.md#open-questions). Only Q-001 changes a requirement (FR-013, US3 AC1/AC5).

| Question | Decision | Decided by |
| --- | --- | --- |
| Q-001: explicit draft save vs. FR-013 autosave and recovery | Option A: drafts are created or updated only by "Save draft" or a publication request; leaving without saving keeps the last saved version. FR-013 and US3 AC1/AC5 updated. | Product owner |
| Q-002: interim single-item purchase request vs. protected checkout | Keep the interim purchase request running as it is. Build protected multi-seller checkout (T064–T093) next to it, starting with fake and Stripe test-mode providers. Retire the interim flow once protected checkout passes its release gate (T088); until then live money movement stays disabled. | Claude, delegated by the product owner |
| Q-003: Packeta and GLS Slovakia instead of Packeta and Slovenská pošta | Approved. GLS Slovakia replaces Slovenská pošta; T079 is withdrawn. | Product owner |
| Q-004: HTTP polling vs. Channels WebSocket chat | Polling (4 s open chat, 10 s list) is accepted for the MVP. FR-016 asks for retained history and delivery/read state, which polling meets. A WebSocket push channel is deferred until load testing (T145) shows polling cost or latency is a problem. | Claude, delegated by the product owner |

## Why

- **Q-002**: the interim flow already works with real carriers and the Marketplace unit hold, so removing it would leave buyers with nothing while payments, pickup and disputes are built. FR-020 forbids KAPO from holding funds, so the interim flow must never take money; protected checkout is the only path that may.
- **Q-004**: a WebSocket layer adds Channels, Redis fan-out and origin checks for a gain the MVP does not need; message durability already comes from Messaging's database.
