# Quickstart and Validation Guide — KAPO MVP

## Current status

The native Windows Alpha includes the public catalog, Google sign-in, private profiles, account-scoped favorites and local photo publication. The full Docker profile exposes the public catalog through Marketplace. Follow [the startup guide](../../../README.md#rýchle-spustenie-vo-windowse), [Alpha verification](alpha.md) and the [readiness report](../../docs/release-evidence/spec-kit-readiness.md). The broader scenarios below are acceptance targets for the approved MVP plan.

See [plan.md](plan.md) for sequence, [data-model.md](data-model.md) for invariants, and [HTTP](contracts/http-api.md) / [events and adapters](contracts/events-and-adapters.md) for contract definitions.

## Prerequisites

- PowerShell 7 and Docker Engine/Desktop with Compose v2 and Linux containers; on Windows use WSL2-backed containers. Provision sufficient resources for PostgreSQL/Kafka/Redis and activated services; start with 8 CPU cores and 16 GiB memory for the full local profile, measure and tune.
- Node 24 LTS and Python 3.13 if running tools outside containers; otherwise use pinned tool images supplied by bootstrap.
- Local defaults: fake AI/payment/carrier providers, Mailpit, synthetic users/listings only. Production secrets and real customer data are not prerequisites.
- Before Google login integration checks: a dedicated test OAuth application with registered redirect URI and test identities. Before payment sandbox checks: test credentials and webhook signing secret. Packeta does not supply a sandbox; its controlled account test is separate from this guide's default fake-carrier mode.

## Target setup commands

Run from the repository root after implementation supplies the scripts:

```powershell
pwsh -File ./scripts/dev/bootstrap.ps1 -Profile full -Providers fake
pwsh -File ./scripts/dev/seed.ps1 -Scenario kapo-mvp -ResetSyntheticData
```

Bootstrap must validate dependencies, create a gitignored local environment from a documented example, build/start Compose profiles, create separate databases/users, apply each service's own migrations, initialize private object buckets, and wait for health checks. It must not overwrite an existing environment or production credentials. Re-running is safe. Synthetic reset refuses nonlocal database targets and never deletes production data.

Expected endpoints: marketplace/gateway `http://localhost:8080`, Mailpit `http://localhost:8025`. Seed credentials are generated and displayed locally, never hardcoded in this document. Seed roles: buyer, two sellers, moderator, dispute reviewer and restricted user. Seed a €300 item, a €350 hard-filter rejection item, unavailable/pending-revision items, shippable and personal-pickup items, and both SK/EN category data.

Required environment groups: per-service DATABASE_URL, broker/Redis connections, object-storage endpoint and credentials, session/CSRF/service-signing keys, `SMTP_HOST/PORT/USERNAME/PASSWORD/USE_TLS/USE_SSL`, `DEFAULT_FROM_EMAIL`, `EMAIL_REPLY_TO`, Google test configuration, provider mode, guest allowance/reset settings, model/cost limits, and reviewed-policy gate IDs. TLS/SSL email modes are mutually exclusive. Local fake modes require no live provider key. Environment example contains placeholders, never secrets.

## Target validation commands

```powershell
pwsh -File ./scripts/test/check.ps1 -Suite static
pwsh -File ./scripts/test/check.ps1 -Suite unit
pwsh -File ./scripts/test/check.ps1 -Suite contract
pwsh -File ./scripts/test/check.ps1 -Suite integration
pwsh -File ./scripts/test/check.ps1 -Suite e2e
pwsh -File ./scripts/test/check.ps1 -Suite load -Profile beta
pwsh -File ./scripts/test/check.ps1 -Suite recovery -Environment local
```

Each suite exits nonzero on failure and writes machine-readable results plus a human summary under a gitignored artifacts directory. Static includes frontend/backend lint/type checks and dependency/security scans; integration uses real database locking and broker replay. E2E exercises the full app with fake external adapters. Load uses the seeded 10,000 listings/1,000 saved searches and 100 active users. Recovery refuses any nonlocal target unless an explicitly authorized staging workflow is used.

## Required end-to-end scenarios

| Scenario / requirements | Steps | Expected evidence |
|---|---|---|
| Identity FR-001–003 | Register/verify through Mailpit; sign in; run Google test flow; attempt matching-email auto-link and unauthorized resource reads | Both login methods work; no automatic merge or unauthorized access; one buyer/seller profile |
| AI discovery FR-004–010,036 | Guest asks pink wireless gaming mouse under €50 in Košice; adds Logitech; inspect comparison; exhaust guest limit | Only real constraint-satisfying exact results, preserved criteria, labeled alternatives, retained catalog after quota; SK/EN golden suite meets SC-001/002 |
| Consent FR-010, SC-015 | No opt-in → generate recommendations; opt in → use conversation signal; withdraw and repeat | Signal excluded before/after consent, including previously derived features; current search remains functional |
| Seller FR-013–015,027 | Upload valid/invalid files; create AI draft; recover autosave; confirm submission; approve; submit revision | Unknown facts stay unknown; no premature publish; previous public revision remains visible but purchases/offers blocked during review |
| Monitoring FR-011–012,028 | Explicitly save €300 max search; publish €350 then eligible item; replay publication; pause one/all matching searches | Hard filter holds, one user/listing alert, proper preference suppression, delayed delivery rechecks state; Mailpit shows intended email |
| Chat/offers FR-016–017 | Send/reconnect/replay client message; request translation; counteroffer/accept; change listing status | One durable message, monotonic read state, no auto-send/pay; stale offer rejected; accepted terms tied to buyer and revision |
| Checkout FR-018–020 | Cart from two sellers; make one item unavailable; reject revised quote then explicitly confirm new quote; race two buyers for one item | No charge on decline; recalculated total confirmed; exactly one item sale; no silent removal/charge |
| Shipping FR-021–023 | Fake shipment ready-for-collection then confirmed receipt; advance injected test clock | Collection-ready does not start timer; confirmed receipt starts exactly 24 hours; no real clock changes required |
| Pickup FR-035, SC-013 | Pay for bulky item; seller confirms, retry; buyer confirms; optionally accept early separately | One confirmation never starts timer; second starts once; distinct early acceptance; no fake shipment/label required |
| Dispute/finance FR-024–025 | Dispute immediately before deadline; race payout worker; replay payment/transfer callbacks; partial refund fixture | Timely dispute blocks transfer; €300 commission €9 excluding shipping; no duplicate effects; balance reconciliation passes |
| Reputation/workspace FR-026,029 | Complete transaction, review as each party, attempt duplicate/unrelated review; inspect each seller workspace | One verified review per party/item; no cross-seller financial leakage; mobile tables remain usable |
| Moderation/appeal FR-027 | Reject revision; appeal; authorized human resolves; replay stale decision | Reason visible, audited outcome, only matching revision affected, pending outage never auto-publishes |
| Accessibility FR-030–031 | Five widths, both themes, keyboard/screen-reader checks, reduced motion | Required actions unobscured, focus/labels/contrast pass, static mascot fallback, checkout assistant collapsed |
| Recovery FR-009,032–034 | Disable AI, Kafka, Redis and email separately; inject ambiguous payment/SMTP outcome; restore backup and replay | Manual chat/checkout continue during AI outage; acknowledged data recovered/reconciled; no blind unknown-operation retry or duplicate financial effects |

Use an injected server clock only in tests; production never exposes clock-advance endpoints. Failure adapters and test-only operations must be disabled outside isolated test mode. Full criteria SC-003/004/006 also require the specified human usability trials, not merely automated test success.

## Integration and release checks

```powershell
pwsh -File ./scripts/test/check.ps1 -Suite provider -Provider stripe -Environment sandbox
pwsh -File ./scripts/test/check.ps1 -Suite release-gates -Environment staging
```

Provider tests use an explicit allowlist and isolated credentials. Do not run a generic real-carrier test against Packeta production implicitly; record the authorized test-sender procedure separately. Verify both successful and failed payment/refund/transfer paths; sandbox proof does not approve C2C categories or personal pickup.

Release-gate suite must reject live enablement unless evidence exists for payment/pickup/category capability, fee/refund policies, carrier receipt mapping, legal/privacy/prohibited-item/retention policies, Google production setup, email deliverability and ambiguous-delivery reconciliation, AI provider privacy/cost evaluation, licensed assets, backup restoration and rollback. Keep a manual evidence register with owner/date/document links in `docs/release-evidence/`; automation validates presence and configuration but does not claim legal review itself.

Before enabling payments after restore, reconcile provider payments/refunds/transfers, inventory holds and ledger balances. Before enabling recommendations after a consent-data restoration, reapply newer consent withdrawals. Metrics must cover latency, failures, consumer lag, email unknowns, AI cost and blocked/unknown transfer operations.

## Completion evidence

A working implementation supplies command outputs, test results, browser captures at reference widths, labeled AI evaluation scores, concurrency/replay results, restoration/rollback records and gate evidence. Phase 1 planning supplies only this guide and the linked design artifacts. Use `$speckit-tasks` next to turn them into ordered work.
