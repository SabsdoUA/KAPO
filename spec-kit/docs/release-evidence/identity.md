# Identity verification evidence

Historical slice evidence is retained below. Current audit reruns, their limits and the distinction between previous operator-confirmed Google sign-in and this audit's synthetic token checks are recorded in [the technical audit](technical-audit-2026-11-21.md).

- T027 verified the signed Marketplace reputation read against owner-local fixture records. Private evidence intake encrypts document bytes in Identity and binds each reference to its owner and verification request.
- T030 validated the opt-in Identity Compose configuration. Gateway transport and fixture seed tests passed. Account screens, request handling, and privacy controls passed Node 24 build and lint checks.
- T031 verified the actual Identity resolver over loopback HTTP with a disposable database. Valid sessions reached private account routes, expired and revoked sessions were rejected, and an unavailable resolver closed protected access. The native Alpha signed-Google smoke passed separately.
- T032 passed two headless Chrome browser checks with mocked HTTP data, covering account forms and independent consent and history controls.
- T032 passed a headless Chrome journey using the local Compose Gateway, Identity, Notifications, and Mailpit. A synthetic account registered, received and redeemed its verification link, requested and redeemed a password reset, and authenticated with the new password. Each expected message appeared once in Mailpit. The focused Python suite passed 38 integration and contract checks, including sender authorization, handoff replay, and consumed challenge suppression.
- T032 local live OAuth passed with an authorized Google test account after registering the exact Identity redirect `http://localhost:8080/api/v1/auth/google/callback`. The operator completed Google sign-in and confirmed an authenticated KAPO session.

Set `KAPO_E2E_LIVE_IDENTITY=1` when running `tests/e2e/identity.spec.ts` against the local `-Identity` Compose profile. Mailpit capture verifies local delivery to the test sink. External email delivery and production Google approval are separate release gates.
