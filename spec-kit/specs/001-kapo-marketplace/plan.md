# Implementation Plan: KAPO AI-First Marketplace MVP

**Branch**: `001-kapo-marketplace` (feature identifier returned by setup-plan; no Git checkout exists yet) | **Date**: 2026-11-06 | **Spec**: [spec.md](spec.md)

**Input**: `specs/001-kapo-marketplace/spec.md`, including the five accepted clarifications; approved architecture and visual direction in [project-design.md](project-design.md).

## Summary

Deliver the Slovak/English C2C marketplace in vertical slices: identity and moderated listings, conversational search and listing drafts, saved alerts, messaging/manual offers, multi-seller protected checkout with shipping or personal pickup, then trust and beta validation. Retain one buyer/seller account, human confirmation for consequential actions, 3% completed-item-sale commission excluding shipping, and a 24-hour inspection period before seller-transfer eligibility.

Use a React browser client, thin same-origin gateway, and seven Django service ownership boundaries sharing infrastructure but not databases or credentials. Publish domain events through transactional outboxes to Kafka. Exact filtered search precedes optimization; financial and availability correctness remain in authoritative database transactions. Activate services as real functionality arrives. Do not deploy Auction, AI negotiation, advanced Workspace actions, or Kubernetes in the MVP.

## Technical Context

**Language/Version**: Python 3.13; TypeScript 5.9 strict; React 19.x; Node 24 LTS for tooling. Lock compatible patched releases during bootstrap.

**Primary Dependencies**: Django 5.2 LTS, Django REST Framework, Channels 4.x/channels_redis, Vite, React Router, TanStack Query, schema-validated JSON contracts, psycopg, pgvector 0.8.x, Kafka 4.x client, Redis 8.x, OpenTelemetry. Use pytest/pytest-django, Vitest/Testing Library, Playwright, axe and k6 for validation. Runtime/library pins, licenses and vulnerability checks are bootstrap deliverables, not invented lockfile versions.

**Storage**: PostgreSQL 17 cluster with identity_db, marketplace_db, ai_search_db, messaging_db, commerce_db, moderation_db, notifications_db; no cross-database foreign keys. S3-compatible private original uploads and public sanitized derivatives. Redis transient cache/fan-out only. PostgreSQL outbox/inbox/idempotency tables are durable.

**Testing**: Unit invariants, PostgreSQL transactional concurrency tests, provider-adapter contract tests, schema/event compatibility, bilingual golden search dataset, Playwright journeys, restore/replay/failure drills, and measured beta usability. Real provider tests are separately gated; local fake adapters prove application behavior only.

**Target Platform**: Linux containers; local Docker Compose on Windows/WSL2, macOS or Linux; current and previous major Chromium/Firefox/WebKit browser generations at release, including mobile Safari/Chrome. Check accessibility at 1440/1280/1024/768/390 widths, both themes and reduced motion.

**Project Type**: Web application and service APIs in one monorepo; public catalog and authenticated Workspace; internal operations UI for moderation/disputes.

**Performance Goals**: Provisional beta fixture 10,000 active listings, 1,000 saved searches, 100 concurrent users; p95 search results within 5 seconds, 95% eligible alerts within 5 minutes, manual core paths p95 under 1 second. Follow SC-001–015 for correctness and user trials. Report errors/timeouts alongside successful-request latency.

**Constraints**: Single developer assisted by AI; SK default, EN supported; EUR integer cents; no customer-card storage or direct platform custody; service-local transactions; no blind retries after ambiguous financial outcomes; no live checkout without approved protection policy. Personal pickup requires two confirmations; conversation personalization requires separate consent; updated carts require reconfirmation; pending listing edits block new purchases; guest AI has a configured allowance.

**Scale/Scope**: Eight MVP user journeys, 36 functional requirements and 15 measurable criteria. Engineering defaults and policy boundaries are documented in research.md R9–R10. Initial availability target 99.5% monthly, RTO 4 hours, database RPO 15 minutes with mandatory payment reconciliation after restore. No claim of validated capacity or production readiness yet.

## Constitution Check

*Gate evaluated before Phase 0 and again after Phase 1.*

The constitution file contains only template placeholders. No ratified rule can be inferred from examples, and no constitutional violation is asserted. Planning may proceed against the user's approved design; ratifying governance is a separate future activity, not a fabricated prerequisite.

| Gate | Before research | After design |
|---|---|---|
| Approved architecture, service-owned data | Pass: retain boundaries | Pass: ownership and saga contracts defined |
| MVP boundaries and vertical slices | Pass: no R2 delivery | Pass: no Auction service, Kubernetes or autonomous negotiation |
| Confirmation, consent and availability invariants | Pass: five clarifications authoritative | Pass: versioned commands, reservations, consent checks and pickup model |
| Unknown implementation decisions | Research required | Pass: R1–R9 decisions and test defaults defined |
| Real financial/carrier/legal approvals | Live launch blocked, planning allowed | Live launch still blocked by R10 evidence register |
| Constitution | Not ratified | Not ratified; no rule invented |

An approved provider that cannot enforce the stated protection model is a launch failure, not permission to weaken it. Required product-policy changes must return to the spec decision log. SMTP deduplication has an explicit provider-proof gate rather than an unsupported exactly-once claim.

## Project Structure

### Documentation (this feature)

```text
specs/001-kapo-marketplace/
├── spec.md
├── project-design.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── http-api.md
│   └── events-and-adapters.md
└── checklists/requirements.md
```

`tasks.md` is the subsequent speckit-tasks output and is not created during planning.

### Source Code (repository root)

```text
frontend/
  src/{app,components,features,locales,styles}/
  tests/
services/
  gateway/
  identity/
  marketplace/
  ai-search/
  messaging/
  commerce/
  moderation/
  notifications/
packages/
  contracts/{http,events,fixtures}/
  service-support/{auth,observability,outbox}/
infrastructure/
  docker/
  compose/
  deployment/
scripts/{dev,test}/
tests/{contract,integration,e2e,load,recovery}/
docs/{decisions,runbooks,release-evidence}/
```

**Structure Decision**: These source directories are planned, not existing implementation. Use the workspace root as the monorepo root rather than nest a second marketplace repository. `gateway` is a stateless entry point, not a new domain database. Shared support contains infrastructure helpers only; each service owns its models/migrations and explicit contracts. Each completed slice supplies its migrations, UI, fixtures, run commands and tests.

## Phase 0 — Research Results

[research.md](research.md) records decisions, rationale, alternatives and primary sources. Research agents checked stack/identity/event practices and payment/carrier constraints. Node 24 and Vite compatibility were additionally verified against [Node releases](https://nodejs.org/en/about/previous-releases) and [Vite requirements](https://vite.dev/guide/). No unresolved implementation placeholder remains. Commercial approval, legal review and exact production policy are evidence gates, not questions web research can answer for the user.

## Phase 1 — Design

### Ownership and critical paths

- Identity owns identities, sessions, restrictions and consent. The gateway resolves the session and strips incoming forged actor headers. Service identity and signed user context are verified at each boundary; sensitive commands recheck active restriction/consent state and fail closed on uncertainty.
- Marketplace owns listings, revisions, media, favorites, reputation and authoritative inventory reservations. Moderation decisions identify an exact revision. Pending revision status blocks checkout even when search results are stale.
- AI/Search owns conversations for search, structured criteria, search projections, draft-generation proposals and saved monitors. Only validated read tools and explicit draft commands are allowed. It never writes another service database or authorizes purchases.
- Messaging owns persisted messages and versioned manual offers. Send/accept commands carry user confirmation; making an offer does not reserve inventory or charge money. Accepted offers supply a buyer-bound price snapshot to checkout, subject to current eligibility.
- Commerce owns immutable order snapshots, payment allocation ledger, shipments/pickup, inspection, disputes and seller-transfer operations. Marketplace grants/resolves inventory holds through internal commands. The saga persists progress before each external effect and reconciles uncertainty.
- Moderation owns cases, versioned rules, decisions and appeals; reviewers have dedicated permissions. Notifications owns in-app records, localized email jobs and attempt history, rechecking source eligibility/preferences before delivery.

### Slice sequence and exit evidence

| Slice | Delivered behavior | Requirement coverage | Exit evidence |
|---|---|---|---|
| 1 — Foundation and supply | Design tokens/layout, themes, identity/Google, standard listing draft/upload, human moderation and private operations access | FR-001–005, 013, 015, 027, 030–032 | Registration/linking denial, published listing, responsive keyboard journey; email captured locally |
| 2 — AI discovery and selling | Real-result search, guest allowance, follow-up criteria, comparisons, AI seller drafts, pricing, consent-aware simple recommendations | FR-006–010, 014, 034, 036 | SK/EN labeled search suite; malicious listing tests; outage fallback; all five clarification rules carried forward |
| 3 — Monitoring and communication | Saved searches, in-app/email, reconnectable messaging, writing/translation, manual offers, Workspace | FR-011–012, 016–017, 028–029 | Duplicate/replay tests, paused-monitor suppression, message recovery and no autonomous sending |
| 4 — Protected transactions | Multi-seller quote/reconfirmation, inventory reservation, payment adapter, carrier shipping, personal pickup, inspection/dispute/ledger/payout | FR-018–025, 035 | Concurrent-buyer and edit-race tests; fake-provider end-to-end cases; sandbox evidence where available |
| 5 — Trust and beta | Verified reviews, appeals, recovery, monitoring, deployment rollback, accessibility and capacity | FR-003, 026–033 plus all earlier requirements | Full SC-001–015 results and release-gate evidence |

Dependencies are intentional: Notifications' minimal transactional-email path is delivered in slice 1, not postponed until monitoring. Moderation and basic authorized operations are present before listings become public. Commerce tests run with fakes before external contracts exist. Basic UI accessibility is checked in each slice, not retrofitted in slice 5.

### Financial safety sequence

1. Build a versioned quote from authoritative listings/offer terms and fulfillment rates. Quote changes produce a proposed cart revision; no silent removal or total substitution.
2. Buyer confirms exact quote revision. Marketplace atomically reserves all eligible items; failure returns affected items for another review. Persist Commerce attempt/idempotency identity.
3. Convert reservations into payment holds before creating the provider payment. Confirm explicit payment action. Unknown outcomes remain held while reconciled; confirmed cancellation/failure releases the hold.
4. On confirmed success, finalize inventory consumption idempotently and persist immutable seller/item allocations. Failure to finalize prevents fulfillment and triggers reconciliation/refund; never sell again based solely on an elapsed lease.
5. Authoritative carrier receipt or the second personal-pickup confirmation starts inspection. Early acceptance is a separate command. Dispute intake and payout scheduling serialize on the same suborder state.
6. Before a seller transfer, recheck eligibility/disputes and record a unique durable operation. An unknown external result is reconciled using that operation ID, never repeated under a new identity. Display transfer and bank-payout states separately.

See [data-model.md](data-model.md) for state invariants, [contracts/http-api.md](contracts/http-api.md) for command semantics and [contracts/events-and-adapters.md](contracts/events-and-adapters.md) for replay/provider behavior.

### Validation and deployment

Use contracts as the source for schema generation and consumer compatibility fixtures during implementation. CI checks lint/types, unit and PostgreSQL integration tests, contract compatibility, security/dependency scans, container build and staging smoke journeys. Backward-compatible expand/migrate/contract schema changes precede service rollout; rollback may revert code only when stored data remains compatible. Capture failure-rate, latency, queue age, consumer lag, AI spend, dispute/payout and email-unknown metrics with privacy-filtered traces. Alert operators; do not log raw conversations or payment secrets.

[quickstart.md](quickstart.md) defines the implementation target commands and reproducible acceptance scenarios. Commands are deliberately labeled future interfaces: the current repository has planning artifacts only. Completion of this planning phase is not a claim that those runtime tests passed.

## Complexity Tracking

No constitution violations were found because no constitution is ratified. The approved multi-service boundary is retained despite solo-development overhead; reuse deployment templates and start slices incrementally. Additional business services, Kubernetes, a separate vector store and automatic negotiation are excluded. No exception approval is needed for the design described here.
