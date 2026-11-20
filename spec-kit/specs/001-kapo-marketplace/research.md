# Research: KAPO marketplace MVP

Date: 2026-11-06. Baseline: spec.md including all five clarification decisions; approved implementation constraints remain in project-design.md. Decisions below resolve implementation choices for planning. External commercial/legal approvals remain explicit release gates rather than invented conclusions.

## R1 — Supported application baseline

**Decision:** Python 3.13, Django 5.2 LTS, Django REST Framework, Channels 4.x, React 19.x, TypeScript 5.9 strict mode, Vite, and Node 24 LTS for frontend builds. Pin patched releases and transitive dependencies in lockfiles during bootstrap; do not use floating production image tags.

**Rationale:** This follows the approved React/Django direction while choosing a maintained Django LTS rather than introducing a new backend framework. Django 5.2 supports Python 3.13; backend production processes use ASGI. Frontend is a same-origin browser app with a thin gateway; server-rendering is not required for the first beta.

**Alternatives considered:** Django 6.x is unnecessary for the MVP; a JavaScript backend contradicts the approved direction; a large frontend meta-framework adds an unrequested deployment boundary.

Sources: [Django 5.2 release notes](https://docs.djangoproject.com/en/5.2/releases/5.2/), [Django supported releases](https://www.djangoproject.com/download/), [React versions](https://react.dev/versions), [Channels](https://channels.readthedocs.io/en/stable/).

Build compatibility sources: [Node supported releases](https://nodejs.org/en/about/previous-releases), [Vite runtime requirements](https://vite.dev/guide/), [TypeScript 5.9](https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-9.html). These are selected supported baselines, not claims that every choice is the newest release.

## R2 — Service ownership and incremental deployment

**Decision:** Preserve Identity, Marketplace, AI/Search, Messaging, Commerce, Moderation, and Notifications boundaries. Start only runnable services needed by a slice. One PostgreSQL 17 cluster holds separate databases and least-privilege credentials per service. Gateway authenticates and forwards short-lived signed user context; services independently authorize domain actions. No cross-service SQL joins/writes. Internal calls require authenticated service identity. Auction is only a future boundary, not an MVP process or UI route.

**Rationale:** Service-owned transactions are an approved constraint. A shared repository and shared contract library limit solo-developer overhead without sharing domain tables.

**Alternatives considered:** A single shared schema would simplify local transactions but violate approved ownership; deploying empty services or Kubernetes adds no usable slice.

Evidence: project-design.md §§1, 9–10, 14. This is a project decision, not a claim that microservices are required for all marketplaces.

## R3 — Search correctness before approximate ranking

**Decision:** Use PostgreSQL full-text and pgvector 0.8.x in AI/Search. Start with exact vector ranking over a deterministic, hard-filtered candidate set for a 10,000-listing beta fixture. Keep typed price/condition/category/location plus validated category attributes. Store embedding model/version and dimensions with projections; rebuild when model changes. Consider approximate indexes only after measurements, retaining hard-filter validation and recall tests.

**Rationale:** Exact matching must not violate price, location, or category constraints. Model output is untrusted structured criteria, never listing facts. The authoritative Marketplace eligibility check runs before actions and alert delivery; search projections carry version and staleness information.

**Alternatives considered:** LLM-generated results are prohibited; per-listing/per-search LLM monitoring is too expensive; approximate-only results can lose recall under filters.

Source: [pgvector filtering and exact search](https://github.com/pgvector/pgvector#filtering).

## R4 — Reservations, payment and editing races

**Decision:** Marketplace owns the single-item availability row and reservations. Reserve all requested items in one local transaction with row locks in deterministic ID order. Commerce coordinates a durable saga and never writes Marketplace tables. Reservation states distinguish a short checkout lease from a payment-in-progress hold; expiry alone must not release an item while payment outcome is unknown. Release only after provider cancellation/failure is confirmed. Reject listing edit submission while an active reservation/payment hold exists; seller can save a private draft. A published edit submitted first blocks reservation until review completes.

**Rationale:** This closes the cross-service race between editing, availability checks and successful payment. Long external calls never run while holding database locks.

**Alternatives considered:** Redis-only locks cannot be the authority for sales; distributed transactions are not necessary; releasing an unresolved payment hold could allow a second sale.

Source: [PostgreSQL row locks](https://www.postgresql.org/docs/17/explicit-locking.html). The saga and edit policy are design decisions derived from FR-015/018/019, not database guarantees.

## R5 — Payment provider boundary

**Decision:** Prototype Stripe Connect separate charges and transfers behind a payment adapter, with one payment allocated to seller suborders. Keep payment, transfer, and external bank payout separate. Delay seller transfer creation until eligibility; model refunds and transfer reversals explicitly. Stripe documents this charge type for Slovakia and says refunds do not automatically reverse associated transfers. Do not describe it as escrow. Manual bank-payout scheduling is not a substitute for withholding the seller transfer.

**Rationale:** A unified buyer payment aligns with the cart experience while seller allocations remain independently releasable. Provider settlement can delay execution beyond the inspection deadline.

**Alternatives considered:** Seller-specific payments change the unified payment experience; immediate transfers with delayed bank payouts weaken the transfer-blocking rule.

Sources: [Separate charges and transfers](https://docs.stripe.com/connect/separate-charges-and-transfers), [Manual payouts](https://docs.stripe.com/connect/manual-payouts), [Marketplace refunds/disputes](https://docs.stripe.com/connect/marketplace/tasks/refunds-disputes).

**Release boundary:** Provider/category approval, personal pickup, maximum holding duration, dispute operations, fee allocation, partial-refund rules and legal/tax review require recorded evidence. Live checkout remains off. Internal disputes and later card disputes are separate cases. Local simulations do not prove provider eligibility.

## R6 — Shipping and personal pickup

**Decision:** Use a normalized carrier interface for service selection, quote, label, tracking and delivery evidence. Packeta and Slovenská pošta remain candidate adapters. Use local fakes by default. Packeta documents no sandbox: provider tests require an approved account and dedicated test sender. Slovenská pošta documents WebEPH submission/labels and a distinct tracking interface/test environment; submission status alone is not receipt evidence.

**Rationale:** Carrier statuses such as ready-for-collection cannot automatically start inspection. Store raw provider status plus a versioned, reviewed mapping. Personal pickup uses authenticated buyer/seller confirmations; the second confirmation starts inspection and does not imply early acceptance.

**Alternatives considered:** One generic delivered flag would obscure collection semantics; one-sided pickup confirmation contradicts the clarification.

Sources: [Packeta API/testing](https://docs.packeta.com/docs/getting-started/packeta-api), [Packeta onboarding](https://docs.packeta.com/docs/introduction), [Slovenská pošta WebEPH](https://mojezasielky.posta.sk/pomoc/webeph-api/).

## R7 — Identity, guest usage and consent

**Decision:** Use same-origin secure HttpOnly sessions, CSRF protection, verified password registration, and Google Authorization Code flow with PKCE, state and nonce. Validate token issuer/audience/expiry/signature and verified email; identify Google identity by issuer/sub. Matching emails never auto-link accounts. A signed-in ownership-confirmed linking action is separate from login. Google-only accounts have unusable local passwords until an ownership-verified credential setup flow.

**Rationale:** A stable provider subject is the account key; browser-visible identity hints are not proof. Guest AI usage is limited by a signed anonymous session plus a coarse abuse limit; do not use invasive device fingerprinting. Persist conversation consent in Identity with a version; AI/Search must recheck it before recommendation use and discard previously derived conversation signals after withdrawal. Current-session search remains separate.

**Alternatives considered:** Storing bearer tokens in browser persistent storage or email-based auto-merging increases avoidable risk; implicit conversation consent contradicts the accepted clarification.

Source: [Google OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect).

## R8 — Events, notifications and real-time recovery

**Decision:** Kafka 4.x carries durable domain events from transactional outboxes. Consumers commit an inbox deduplication record with local effects. Use retry backoff, dead-letter handling, aggregate versions and reconciliation. Redis 8.x is transient cache/rate-limit/Channels fan-out only. Pin a compatible JVM-bearing Kafka image and record the selected Redis distribution/license in the dependency inventory. Persist chat messages before acknowledgment and use replay cursors after reconnect.

**Rationale:** Exactly-once business effects come from uniqueness and idempotent commands, not a claim of exactly-once delivery across external providers.

**Alternatives considered:** Fire-and-forget notifications lose state; retrying financial side effects without a stable operation ID is unsafe.

Sources: [Kafka delivery semantics](https://kafka.apache.org/documentation/#semantics), [Channels channel layers](https://channels.readthedocs.io/en/stable/topics/channel_layers.html).

Deployment compatibility sources: [Kafka Java requirements](https://kafka.apache.org/41/operations/java-version/), [Redis licenses](https://redis.io/legal/licenses/).

**SMTP decision:** Store one delivery job per logical notification/channel with a stable Message-ID. Retry only definite failures. An ambiguous timeout after submission becomes `delivery_unknown`, requiring provider reconciliation before retry. Prefer a provider with searchable submission records or idempotent sending support. This prevents blind duplicate submission; arbitrary SMTP cannot prove exactly-once recipient delivery. Validate provider behavior before claiming FR-012/028's no-duplicate email outcome; retain in-app notice meanwhile. [RFC 5321 timeout considerations](https://datatracker.ietf.org/doc/html/rfc5321#section-4.5.3.2).

## R9 — Operational defaults for implementation and tests

**Decision:** Adopt the following configurable, provisional engineering defaults, not newly approved commercial promises:

- Guest AI: 10 successful turns per anonymous session per rolling 24 hours; coarse abuse ceiling 30 attempts/IP/hour, with allowances configurable for shared networks. Failed model calls do not consume successful-turn allowance; attempts still count toward abuse protection. Account AI: 100 successful turns/day initially; global cost budget disables AI gracefully while core journeys remain available.
- Checkout quote and unpaid lease: 10 minutes. Transition to payment hold before requesting a provider payment; unknown outcomes have no automatic release.
- Uploads: up to 10 images/listing, 10 MiB each, decoded JPEG/PNG/WebP, sanitized derivatives and stripped metadata. Private originals; no arbitrary remote image fetches.
- Beta load fixture: 10,000 active listings, 1,000 saved searches and 100 concurrent users; retain spec targets of p95 AI results within 5 seconds and 95% match alerts within 5 minutes. Run separately measured manual-path p95 under 1 second. Budget excludes deliberately slow/failing providers from success latency but reports their failure rate.
- Operational target: 99.5% monthly core-journey availability, recovery within 4 hours, database recovery point within 15 minutes. Reconcile provider money movements before reopening writes after restore; these backup targets do not permit unreconciled acknowledged payments to disappear.
- Local/staging synthetic AI conversation history: 30 days, guest context 24 hours, security logs 90 days; no production retention policy inferred. Production startup requires a reviewed per-data-class retention configuration, legal-hold handling and deletion verification.
- Accessibility acceptance: WCAG 2.2 AA checks plus keyboard/dialog/screen-reader and reduced-motion testing at the five specified widths. Use a static licensed mascot first, then licensed animation assets without changing layout contracts.

**Rationale:** Concrete defaults make acceptance executable and cost-controlled. All configurable values must be visible to tests and recorded in beta evidence.

**Alternatives considered:** Unlimited anonymous AI and unspecified recovery objectives leave cost and operations untestable. Specifying invented legal retention periods as production policy is unacceptable.

Source for accessibility standard: [WCAG 2.2](https://www.w3.org/TR/WCAG22/). Remaining values are explicit planning assumptions.

## R10 — Open external validations, with bounded implementation impact

| Gate | Required evidence / owner | Implementation boundary |
|---|---|---|
| Payments, categories, pickup, refund/fee rules | Product owner with provider and legal/accounting reviewers | Implement fake + sandbox adapter, ledger and blocked live capability; no asserted escrow or legal approval |
| Carrier agreements and receipt mapping | Product owner with carrier | Fake local shipments; carrier-specific integration tests only with authorized credentials |
| Privacy, prohibited items, retention | Product owner with qualified reviewer | Versioned policy inputs; production startup refuses missing reviewed policy |
| Email and Google production setup | Operator | Mailpit local sink and test OAuth application; no live-email defaults |
| Hosting, AI provider/model and budget | Operator | Container deployment and AI adapter; choose model using bilingual labeled evaluation, cost ceiling and data-processing review before beta |
| Brand, mascot and localization licenses | Product/design owner | Approved palette and static fallback; obtain assets and official taglines before release |

All implementation unknowns have an explicit decision or adapter boundary. These external validations remain release blockers, not silently resolved research results. No implementation gate requires a production account to author tasks or test against fakes.
