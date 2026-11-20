# Tasks: KAPO AI-First Marketplace MVP

**Input**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [HTTP contracts](contracts/http-api.md), [events/adapters](contracts/events-and-adapters.md), [quickstart.md](quickstart.md).

**Prerequisites**: Approved MVP and five clarification answers. Constitution remains an unratified template; its example rules are not binding. Source directories are implementation targets, not existing code.

**Tests**: Included because the spec explicitly requires acceptance, security, concurrency, recovery, bilingual evaluation and usability checks. Write listed contract/integration tests before related implementation, confirm intended failure, then make them pass. Test completion requires evidence.

**Organization**: One phase per story. P1 ties are ordered US2 → US3 → US1 → US4 so identity and approved inventory exist before discovery/commerce. Original story IDs remain unchanged. P2 order is US5 → US6 → US7 → US8. US4 initially uses listed prices; US6 adds accepted-offer checkout without a circular dependency.

## Format: `[ID] [P?] [Story] Description`

Tasks use unchecked boxes, sequential IDs, story labels only in story phases, and exact repository-relative file paths. `[P]` applies only after prerequisites in the parallel-examples table, not permission to run every marked task immediately. Unmarked tasks run serially by default.

## Path Conventions

Use the plan's root-level `frontend/`, `services/<owner>/kapo/`, `packages/`, `infrastructure/`, `scripts/`, `tests/`, and `docs/`. Hyphenated service directories contain a valid `kapo` Python package. Model tasks include migrations under the owning service's `kapo/migrations/`. Quoted model fields/constraints are copied verbatim from data-model.md; implement every listed field, uniqueness, nullable distinction, enum and invariant.

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Reproducible toolchain and layout; no empty domain service deployment.

- [X] T001 Create the plan's monorepo directories and ownership/commands in `README.md`; add secret/build exclusions in `.gitignore`, preserving spec-kit files.
- [X] T002 Initialize React 19/TypeScript 5.9 strict/Vite/routing/query dependencies and Node 24 tooling in `frontend/package.json` and `frontend/tsconfig.json`; pin compatible patches in `frontend/package-lock.json`.
- [X] T003 Initialize Python 3.13/Django 5.2/DRF/Channels and per-service dependency manifests in `pyproject.toml` and `services/identity/pyproject.toml`; supply reusable service bootstrap metadata and lock dependencies in `uv.lock`.
- [X] T004 [P] Configure frontend/backend lint, formatting and type checks in `frontend/eslint.config.js` and `ruff.toml`; record runtime/image/library licenses including Redis in `docs/decisions/dependencies.md`.
- [X] T005 [P] Define pinned Linux images and PostgreSQL 17/Kafka 4/Redis 8/object-storage/Mailpit profiles in `infrastructure/docker/backend.Dockerfile` and `infrastructure/compose/compose.yml`; activate only implemented services.
- [X] T006 Define validated fake/sandbox/live configuration in `.env.example` and `infrastructure/compose/environment.schema.json`; include per-service secrets, SMTP TLS/SSL exclusivity, quotas and policy gates with no live-delivery default.
- [X] T007 Implement idempotent bootstrap, owner migrations, buckets and health waiting in `scripts/dev/bootstrap.ps1`; preserve existing environment files and expose localhost 8080/8025 as specified.
- [X] T008 Implement the quickstart's static/unit/contract/integration/e2e/load/recovery/provider/release-gates dispatcher in `scripts/test/check.ps1` and `.github/workflows/ci.yml`; missing suites fail clearly rather than pass empty tests.

**Checkpoint**: Toolchain resolves and infrastructure starts; unfinished application functions are not claimed complete.

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Complete shared contracts/security/infrastructure before any story.

- [X] T009 Implement service settings/health/database ownership in `packages/service-support/kapo_support/service.py` and `infrastructure/compose/database-init.sql`; separate credentials and migrations, no cross-database access.
- [X] T010 Implement common types in `packages/service-support/kapo_support/types.py` and boundary tests in `tests/unit/test_domain_types.py`: "All IDs are UUIDs unless stated", "timestamps are UTC", "Money is a nonnegative integer in EUR cents", "totals never use binary floating point", and "Mutable aggregates have a monotonically increasing integer version".
- [X] T011 Transcribe every HTTP operation/representation and event/adapter schema into `packages/contracts/http/openapi.yaml` and `packages/contracts/events/catalog.schema.json`; preserve actors, money, version/error/replay semantics and generate `frontend/src/app/api/generated.ts`.
  - Verified in the source workspace on 2026-11-19: all 91 design operations, all 23 domain event types and the public generation boundary passed the 48-test contract suite. The frontend passed typecheck, lint, formatting and build. See [verification evidence](../../docs/release-evidence/foundation-contracts.md).
- [ ] T012 Implement owner-local Outbox/Inbox/IdempotencyRecord/AuditRecord in `packages/service-support/kapo_support/records.py`; preserve "consumer,event_id unique", "actor,route,key unique", stable request hashes, durable financial keys and privacy-safe audits. Shared record contract (verbatim): "Each service owns its own Outbox(event_id, type, aggregate/version, payload, publish_state), Inbox(consumer,event_id unique, applied_at), IdempotencyRecord(actor,route,key unique, request_hash, result_ref/state), and AuditRecord(actor, action, target, outcome, time, correlation_id). Idempotency records for financial operations must survive the entire reconciliation/retention horizon; production retention is reviewed, never a short cache TTL. Encrypt sensitive records, restrict evidence access, and apply per-class retention with legal-hold exceptions. No raw passwords, tokens, card details or unnecessary conversation content in audit/telemetry."
- [ ] T013 Implement transactional outbox relay, inbox application, backoff/DLQ/version reconciliation in `packages/service-support/kapo_support/events.py`; verify crash/replay and offset ordering in `tests/integration/test_event_replay.py` with real PostgreSQL/Kafka.
- [ ] T014 Implement same-origin routing, signed actor/service authentication, CSRF/cookie controls and forged-header rejection in `services/gateway/kapo/middleware.py` and `packages/service-support/kapo_support/auth.py`; never trust client roles.
- [ ] T015 Implement standard errors/pagination/version preconditions and redacted correlated telemetry in `packages/service-support/kapo_support/http.py` and `packages/service-support/kapo_support/observability.py`; test 409/412/428 in `tests/contract/test_common_http.py`.
- [ ] T016 Define AI/payment/carrier/email protocols and deterministic failure doubles in `packages/service-support/kapo_support/adapters.py` and `tests/fixtures/providers.py`; distinguish unknown from failed outcomes and forbid fake-control endpoints in production.
- [ ] T017 Implement Notifications models/migrations, SK/EN transactional email jobs, stable Message-ID, safe retry/unknown reconciliation and Mailpit in `services/notifications/kapo/models.py` and `services/notifications/kapo/email.py`; SMTP acceptance is not recipient-delivery proof. Model fields/constraints (verbatim): Notification: "user_id, kind, subject_ref, dedup_key unique, localized content refs, read_at; saved-match key user/listing across all matching searches"; EmailDelivery: "notification_id, channel, stable_message_id, recipient, locale, state(queued/sending/accepted/delivered/failed/unknown/suppressed), attempts; unique(notification_id,channel)"; NotificationPreferences: "user_id, saved_search_email_enabled, locale, version; does not disable mandatory account/order notices".
- [ ] T018 Build accessible controls, approved dark/light tokens, initial responsive shell and SK/EN loading in `frontend/src/components/primitives.tsx`, `frontend/src/styles/tokens.css`, `frontend/src/app/AppShell.tsx` and `frontend/src/locales/index.ts`.
- [ ] T019 Implement profile-aware synthetic seeding/reset safeguards in `scripts/dev/seed.ps1` and `tests/fixtures/seed_manifest.json`; register story fixtures incrementally, generate local credentials, refuse destructive nonlocal resets.
- [ ] T020 Verify isolation, signed authorization, broker replay, email unknown handling and schema compatibility in `tests/integration/test_foundation.py` and `tests/contract/test_schema_compatibility.py`; connect result collection to T008.

**Checkpoint**: Shared infrastructure is usable; transactional email exists before registration. Domain stories are still pending.

## Phase 3: User Story 2 — One secure buyer-and-seller account (Priority: P1)

**Goal**: Registration, Google sign-in, recovery and explicit privacy choices (FR-001–003, FR-010, FR-032).

**Independent Test**: Register/verify through Mailpit and a Google test identity; reject email-only linking/other-user access and revoke consent. Synthetic downstream consumers suffice initially; US1 proves actual recommendation exclusion.

### Tests for User Story 2

- [ ] T021 [US2] Define all Identity/privacy/profile route contracts, non-enumeration, stale versions, internal authorize and consent transitions in `tests/contract/test_identity.py`.

### Implementation for User Story 2

- [ ] T022 [US2] Implement User, ExternalIdentity, Session and VerificationChallenge plus migrations in `services/identity/kapo/models/accounts.py`; preserve quoted fields and ownership/lifecycle constraints. Model fields/constraints (verbatim): User: "id, normalized unique email, optional password_hash, email_verified_at, status(active/restricted/closed), language(sk/en), created_at; Google-only password unusable"; ExternalIdentity: "id, user_id, issuer, subject, linked_at; unique(issuer,subject); email is a claim, not linkage key"; Session: "id/token hash, user_id, created/expires/revoked times, last_auth_at; server-managed, revocable"; VerificationChallenge: "user_id, purpose, token_hash, expires_at, used_at, attempts; single use and purpose-bound".
- [ ] T023 [US2] Implement PrivacyPreferences, ConsentRecord, Restriction and ProfileVerification plus migrations in `services/identity/kapo/models/privacy.py`; retain separate opt-in history, action restrictions and private evidence. Model fields/constraints (verbatim): PrivacyPreferences: "user_id unique, personalization_enabled, conversation_opt_in default false, consent_version, updated_at"; ConsentRecord: "id, user_id, purpose, granted/withdrawn, policy_version, occurred_at; append-only history"; Restriction: "user_id, action_scope, reason, effective_from/until, staff_actor; enforced by action, not just hidden UI"; ProfileVerification: "user_id, kind, status, verified_at, evidence_ref private; never conflates payment instrument with identity".
- [ ] T024 [US2] Implement password registration/verification, sessions, logout and ownership-verified recovery in `services/identity/kapo/accounts.py`; rate-limit attempts, revoke compromised sessions and never implicitly assign Google-only passwords.
- [ ] T025 [US2] Implement Google code/PKCE/state/nonce, token validation, issuer/subject linkage and authenticated explicit linking in `services/identity/kapo/google.py`; keep secrets server-side and validate return URLs.
- [ ] T026 [US2] Implement privacy/history-clear/restriction/internal-authorization services in `services/identity/kapo/privacy.py`; emit consent versions, immediately exclude old conversation signals after withdrawal and respect global disablement.
- [ ] T027 [US2] Bind all identity/me/preferences/public-profile/verification routes in `services/identity/kapo/api/accounts.py`; add SK/EN verification/reset templates in `services/notifications/kapo/templates/accounts.json`.
- [ ] T028 [P] [US2] Build registration/sign-in/verification/recovery/explicit-linking screens in `frontend/src/features/identity/AuthPages.tsx`; offer supported alternatives without account enumeration.
- [ ] T029 [P] [US2] Build separate conversation consent, global personalization/history and language/theme controls in `frontend/src/features/privacy/PrivacySettings.tsx`; default opt-in off without disabling current-search context.
- [ ] T030 [US2] Register Identity routes/profile and seed roles in `services/gateway/kapo/routes/identity.py`, `infrastructure/compose/identity.yml` and `services/identity/kapo/management/commands/seed_identity.py`.
- [ ] T031 [US2] Exercise ownership denial, recovery replay, session revocation, invalid Google claims and consent-event lag in `tests/integration/test_identity_security.py`; isolate mocked and provider-test evidence.
- [ ] T032 [US2] Validate auth/privacy journeys in `tests/e2e/identity.spec.ts` and `docs/release-evidence/identity.md`; mocked tests do not constitute production Google approval.

**Checkpoint**: Identity and consent authority are available; registration yields one account for buying and selling.

## Phase 4: User Story 3 — Publish a trustworthy assisted listing (Priority: P1)

**Goal**: Recoverable drafts, grounded advice, confirmed publication and safe revisions (FR-013–015, FR-027, FR-034).

**Independent Test**: Upload/recover/confirm/approve a listing; submit edits and verify the old revision remains visible but not purchasable. AI failure permits manual completion and never automatic moderation approval.

### Tests for User Story 3

- [ ] T033 [P] [US3] Define draft/upload/assist/submit/withdraw and exact-revision moderation contract tests in `tests/contract/test_listings.py`.
- [ ] T034 [P] [US3] Define invalid uploads, autosave conflicts, missing fields, moderation outages and pending-revision eligibility tests in `tests/integration/test_listing_lifecycle.py`; no checkout dependency.

### Implementation for User Story 3

- [ ] T035 [US3] Implement Category, Listing, ListingRevision, ListingImage and Draft plus migrations/category validators in `services/marketplace/kapo/models/listings.py`; preserve immutable submitted revisions and nullable pointers. Model fields/constraints (verbatim): Category: "id, parent_id, localized labels, attribute_schema_version, allowed fulfillment modes; acyclic hierarchy"; Listing: "id, seller_id external, category_id, published_revision_id nullable, pending_revision_id nullable, version, visibility, inventory_state, active_hold_id, created_at; one purchasable unit"; ListingRevision: "id, listing_id, revision_number, title/description, price_cents, condition(new/used), location, attributes, fulfillment_options, moderation_state; unique(listing_id,revision_number); submitted revision immutable"; ListingImage: "id, revision_id, private original_ref, sanitized derivative_ref, mime, bytes, checksum, position, validation_state; public only after validation/approval"; Draft: "listing_id, owner_id, draft_version, proposed content, confirmed_fields, updated_at; autosave compare-and-swap prevents lost edits".
- [ ] T036 [US3] Implement ModerationCase/Decision plus migrations and exact-revision rule/reviewer decisions in `services/moderation/kapo/models/cases.py` and `services/moderation/kapo/decisions.py`; uncertain/unavailable AI leaves content pending. Model fields/constraints (verbatim): ModerationCase: "content_type, listing/revision ID, immutable content hash, rule_version, status(pending/review_required/approved/rejected), created_at"; Decision: "case_id, version, outcome, reason_code/text, automated/staff actor, decided_at; immutable history".
- [ ] T037 [US3] Implement restricted uploads, byte/MIME checks, metadata stripping, safe derivatives and orphan cleanup in `services/marketplace/kapo/media.py`; 10 JPEG/PNG/WebP images maximum, 10 MiB each, private originals, no arbitrary remote fetches.
- [ ] T038 [US3] Implement draft CRUD/recovery/autosave and required/confirmed category fields in `services/marketplace/kapo/drafts.py`; retain unsaved edits on version conflicts.
- [ ] T039 [US3] Implement scoped proposal-only vision/conversation/pricing tools in `services/ai-search/kapo/listing_assistant.py`; show three strategies with asking/sold evidence and confidence, never publish automatically.
- [ ] T040 [US3] Evaluate SK/EN vision/structured-output providers on fixtures and implement the selected configurable adapter in `services/ai-search/kapo/providers/model.py`; record measured quality/cost/privacy in `docs/decisions/ai-provider.md`, retaining fake mode and closed live-data gates.
- [ ] T041 [US3] Implement confirmed submission, public/pending revision swap, rejection preservation, eligibility and withdrawal in `services/marketplace/kapo/publication.py`; lock Listing consistently with future reservations and preserve existing sale snapshots.
- [ ] T042 [US3] Bind draft/media/assist/submission/withdraw/owner-list and reviewer routes in `services/marketplace/kapo/api/listings.py` and `services/moderation/kapo/api/cases.py`; publish/consume exact-revision events idempotently.
- [ ] T043 [P] [US3] Build uploads, guided questions, draft editor/preview and explicit publication in `frontend/src/features/selling/ListingEditor.tsx`; manual fallback preserves saved state and unknown attributes stay unconfirmed.
- [ ] T044 [P] [US3] Build permission-scoped reviewer queue and seller decision reasons/status in `frontend/src/features/moderation/ReviewQueue.tsx`; protect staff/private evidence.
- [ ] T045 [US3] Register supply routes/workers/profile and approved/rejected/pending seeds in `services/gateway/kapo/routes/listings.py`, `infrastructure/compose/supply.yml` and `services/marketplace/kapo/management/commands/seed_listings.py`.
- [ ] T046 [US3] Implement verified-sale comparable ingestion and source versions in `services/ai-search/kapo/pricing_evidence.py`; use labeled fixtures before Commerce and never treat asking prices as completed sales.
- [ ] T047 [US3] Validate seller/revision/unauthorized-media journeys in `tests/e2e/selling.spec.ts` and `docs/release-evidence/selling.md`; publication must evidence seller consent and moderation approval.
- [ ] T048 [US3] Run SC-004's 20 seller trials in `docs/release-evidence/seller-usability.md`; measure completion/time and fix observed blockers in `frontend/src/features/selling/ListingEditor.tsx` before completion.

**Checkpoint**: Approved real inventory exists, revisions are safe, and manual publication works through review during AI outages.

## Phase 5: User Story 1 — Find real items through conversation (Priority: P1)

**Goal**: Bilingual discovery, verified facts, guest allowance and consent-aware recommendations (FR-004–010, FR-036).

**Independent Test**: Seed known listings and run SK/EN mouse/Logitech refinements, no-match/unknown-fact cases, quota boundaries and consent withdrawal without checkout/messaging.

### Tests for User Story 1

- [ ] T049 [P] [US1] Define category/catalog/detail/favorite/search-session/turn/comparison contracts in `tests/contract/test_search.py`; enforce ownership, 429 and exact/alternative distinctions.
- [ ] T050 [P] [US1] Create 100 labeled SK/EN searches and 40 multi-turn/injection cases in `tests/fixtures/search_cases.json` and `tests/integration/test_search_quality.py`; include missing facts/stale revisions.

### Implementation for User Story 1

- [ ] T051 [US1] Implement SearchSession/SearchCriteria/ListingProjection/ListingEmbedding plus migrations in `services/ai-search/kapo/models/search.py`; retain approved source versions and embedding model/dimensions. Model fields/constraints (verbatim): SearchSession: "id, owner_user_id or guest_session_hash, locale, criteria_version, active_listing_id, context, expires_at; owner check on every access"; SearchCriteria: "session_id, version, category, price_min/max_cents, condition_set, color, brand, shipping/pickup, geography, validated_attributes, sort; min <= max; explicit field removal separate from omitted fields"; ListingProjection: "listing_id unique, source_version, approved_revision_id, typed filters, verified attributes, eligible flag, indexed_at; source facts only"; ListingEmbedding: "listing_id, revision_id, model_version, dimensions, vector; current approved revision only".
- [ ] T052 [US1] Implement RecommendationSignal/GuestUsage plus migrations in `services/ai-search/kapo/models/usage.py`, and Favorite in `services/marketplace/kapo/models/favorites.py`; enforce durable quota/consent constraints. Model fields/constraints (verbatim): RecommendationSignal: "id, user_id, source_kind, source_ref, consent_version, derived_at, expires_at; conversation-derived signals require current opt-in during both generation and use"; GuestUsage: "guest_hash, window_start, successful_turns, pending_slots, expires_at; durable quota authority with atomic reservation/settlement; Redis may accelerate abuse limits"; Favorite: "user_id external, listing_id, created_at; unique(user_id,listing_id)".
- [ ] T053 [US1] Implement indexing/rebuild/reconciliation, deterministic hard filters, full-text and exact pgvector ranking in `services/ai-search/kapo/indexing.py` and `services/ai-search/kapo/search.py`; old events cannot overwrite new facts.
- [ ] T054 [US1] Implement validated multi-turn patching/field clearing, current-listing context/comparisons and clarification/timeout preservation in `services/ai-search/kapo/conversations.py`; no invented listings or unrestricted actions.
- [ ] T055 [US1] Implement signed guest identity, atomic quota reservations, abuse limits and global cost breaker in `services/ai-search/kapo/limits.py`; defaults 10 guest successes/24h, 30 attempts/IP/hour, 100 account successes/day; failed calls release success quota only.
- [ ] T056 [US1] Implement simple recommendations, current-consent checks/history clearing and withdrawal cleanup in `services/ai-search/kapo/recommendations.py`; stale consent fails closed for conversation features, not current search.
- [ ] T057 [US1] Bind category/catalog/detail/favorite/eligibility and search/turn/comparison routes in `services/marketplace/kapo/api/catalog.py` and `services/ai-search/kapo/api/search.py`; retain locale/cursors and authoritative action checks.
- [ ] T058 [P] [US1] Build catalog/categories/sorting/favorites, Quick View/full page and factual comparisons in `frontend/src/features/catalog/CatalogPage.tsx`; closing the modal restores catalog/context.
- [ ] T059 [P] [US1] Build contextual AI panel, automatic results, labeled alternatives, save-search offer, quota prompt and retry in `frontend/src/features/search/SearchPanel.tsx`; viewing an offer never creates a monitor.
- [ ] T060 [US1] Connect identity consent/history and publication events to search in `services/gateway/kapo/routes/search.py` and `frontend/src/features/search/SearchSessionProvider.tsx`; hide unavailable saved-search action until US5.
- [ ] T061 [US1] Validate SC-001/002/015 and concurrent guest limits in `tests/integration/test_search_acceptance.py`; record quality/consent/latency results in `docs/release-evidence/search.md`.
- [ ] T062 [US1] Exercise discovery, strict prices, no-results/context preservation, quota and AI-outage manual browsing in `tests/e2e/search.spec.ts`.
- [ ] T063 [US1] Run SC-003's 20-participant discovery study in `docs/release-evidence/search-usability.md`; record success/satisfaction and fix blockers in `frontend/src/features/search/SearchPanel.tsx`.

**Checkpoint**: First integrated AI-discovery demonstration works on real approved inventory; this is not the complete public MVP.

## Phase 6: User Story 4 — Protected multi-seller purchases (Priority: P1)

**Goal**: Safe checkout, shipping/pickup, disputes, commission and recoverable money movements (FR-018–025, FR-035).

**Independent Test**: Two sellers/concurrent buyers with fake providers exercise quote decline/reconfirmation, duplicate callbacks, bilateral pickup, inspection boundaries and timely disputes. Provider approval is separate launch evidence.

### Tests for User Story 4

- [ ] T064 [P] [US4] Define cart/quote/attempt/payment/order/shipping/pickup/dispute/finance, reservation/refund/eligibility and webhook contracts in `tests/contract/test_commerce.py`; cover actor isolation and forged signatures.
- [ ] T065 [P] [US4] Define real-PostgreSQL races for buyers, edits/reservations, expiry/unknown payments, changed quotes and dispute/transfer in `tests/integration/test_commerce_races.py`; assert no duplicate effect or one-sided handover.

### Implementation for User Story 4

- [ ] T066 [US4] Implement ReservationBatch/Reservation plus migrations in `services/marketplace/kapo/models/reservations.py`; enforce one active hold, quote proof and safe transitions. Model fields/constraints (verbatim): ReservationBatch: "id, buyer_id, checkout_attempt_id unique, quote_hash, expires_at, state; owns Reservation rows"; Reservation: "id, batch_id, listing_id, revision_id, agreed_price_cents, offer_id nullable, state, version; at most one active reservation/payment hold per listing".
- [ ] T067 [US4] Implement Cart/CartItem, CheckoutQuote and CheckoutAttempt plus migrations in `services/commerce/kapo/models/checkout.py`; preserve exact quote hashes/totals and stable retry identity. Model fields/constraints (verbatim): Cart/CartItem: "buyer_id, version; item listing_id, desired revision/offer; availability is rechecked, not guaranteed by presence in cart"; CheckoutQuote: "id, cart_version, buyer_id, version/hash, item snapshots, shipping quotes, fee_policy_version, total_cents, expires_at, confirmation_at; totals bound to exact contents"; CheckoutAttempt: "id, buyer_id, quote_id/hash, idempotency_key, reservation_batch_id, state, payment_id, recovery_status; stable identity across retries".
- [ ] T068 [US4] Implement Order/Suborder/OrderItem plus immutable snapshot migrations in `services/commerce/kapo/models/orders.py`; derive aggregate state from seller/fulfillment suborders. Model fields/constraints (verbatim): Order: "id, buyer_id, checkout_attempt_id unique, total_cents, currency EUR, created_at; aggregate status derived from suborders"; Suborder/OrderItem: "seller/fulfillment grouping; immutable listing revision, description, agreed_price, fee policy, shipping allocation; item reservation_id unique; independent fulfillment/dispute states".
- [ ] T069 [US4] Implement Payment/Allocation/LedgerEntry plus migrations in `services/commerce/kapo/models/ledger.py`; enforce balanced append-only postings and provider/operation uniqueness. Model fields/constraints (verbatim): Payment: "id, provider, provider_payment_id unique, operation_key unique, authorized/captured/refunded cents, state(pending/action_required/succeeded/failed/canceled/unknown); total allocations reconcile"; Allocation: "payment_id, suborder_id/item_id, item_value, shipping, disclosed_fee, commission, refundable/released balances; sum equals payment amount"; LedgerEntry: "id, operation_id, account, debit_cents, credit_cents, currency, source_ref, created_at; append-only balanced postings per operation; no delete/edit to fix history".
- [ ] T070 [US4] Implement Shipment/PersonalPickup/Inspection/Dispute plus migrations in `services/commerce/kapo/models/fulfillment.py`; preserve private evidence, role-bound confirmations and authoritative receipt/deadline. Model fields/constraints (verbatim): Shipment: "id, suborder_id, carrier, service, destination_ref private, label_ref private, tracking_ref, raw_status, mapping_version, confirmed_delivery_at/evidence"; PersonalPickup: "id, suborder_id unique, buyer_confirmed_at, seller_confirmed_at, handover_confirmed_at; confirmations role-bound and idempotent"; Inspection: "id, fulfillment_id, confirmed_receipt_at, deadline_at, early_accepted_at, state; deadline = confirmed_receipt_at + 24 hours"; Dispute: "id, suborder_id/item_ids, kind(internal/provider), opened_at, evidence refs, status(open/review/resolved), decision, reviewer; unresolved state blocks affected transfer".
- [ ] T071 [US4] Implement Refund/TransferOperation/BankPayout plus migrations in `services/commerce/kapo/models/transfers.py`; distinguish failed/unknown outcomes and bank payout from seller transfer. Model fields/constraints (verbatim): Refund: "id, affected allocations, reason, policy_version, amount_cents, provider_ref, operation_key unique, state(requested/pending/succeeded/failed/unknown); cumulative refund <= captured value"; TransferOperation: "id, suborder/allocation IDs, eligible_at, amount_cents, operation_key unique, provider_transfer_ref, state(eligible/scheduled/submitting/succeeded/failed/unknown/reversed)"; BankPayout: "id, provider_payout_ref, related transfers, status, bank_arrival_estimate; bank payout is distinct from seller transfer".
- [ ] T072 [US4] Implement atomic sorted-lock reservation/payment-hold/consume/release and withdrawal cancellation in `services/marketplace/kapo/reservations.py`; no network call inside locks and no expiry release of unknown payments.
- [ ] T073 [US4] Implement versioned cart/quotes/reconfirmation in `services/commerce/kapo/quotes.py`; missing items propose recalculated shipping/fee totals, decline initiates no payment and later changes invalidate prior consent.
- [ ] T074 [US4] Implement durable checkout saga/reconciliation in `services/commerce/kapo/checkout.py`; payment hold precedes provider creation, confirmed outcomes consume/release, unknown outcomes retain keys/holds and prevent premature fulfillment.
- [ ] T075 [US4] Implement fake and Stripe test-mode payment/refund/transfer adapters and verified webhook ingestion in `services/commerce/kapo/providers/payments.py`; enforce seller/category capabilities and separate charge/transfer/bank payout without enabling live mode.
- [ ] T076 [US4] Implement allocation, half-up per-item 3% commission, full/partial refunds, reversals and compensating ledger entries in `services/commerce/kapo/accounting.py`; €300 yields €9 excluding shipping, canceled/refunded items earn no completed-sale commission, live fees require approved policy.
- [ ] T077 [US4] Implement normalized shipping quotes/labels/tracking and versioned receipt evidence in `services/commerce/kapo/shipping.py`; collection-ready, partial or uncertain delivery never starts an unverified timer.
- [ ] T078 [P] [US4] Implement Packeta adapter/recorded fixtures in `services/commerce/kapo/providers/packeta.py`; approved-account/test-sender integration only, no assumed sandbox or default production call.
- [ ] T079 [P] [US4] Implement Slovenská pošta submission/label and separate tracking adapter in `services/commerce/kapo/providers/posta.py`; isolate test credentials and reject submission status as receipt proof.
- [ ] T080 [US4] Implement bilateral pickup, inspection clock and separate early acceptance in `services/commerce/kapo/inspection.py`; second authenticated confirmation starts once, duplicates cannot reset it and unresolved disputes still block release.
- [ ] T081 [US4] Implement persisted dispute intake/evidence/reviewer resolution and transfer blocking in `services/commerce/kapo/disputes.py`; serialize suborder state, acknowledge only persisted intake and retain later card disputes separately.
- [ ] T082 [US4] Implement transfer scheduler, serialized eligibility checks and ambiguous-operation reconciliation in `services/commerce/kapo/transfers.py`; recheck disputes/capabilities, never retry unknown results under new keys, release only undisputed eligible allocations.
- [ ] T083 [US4] Bind Commerce public/internal/operations routes and participant-specific serialization in `services/commerce/kapo/api.py`; include transaction review eligibility and the manual-offer integration boundary for US6.
- [ ] T084 [P] [US4] Build multi-seller cart, quote reconfirmation, fulfillment selection and explicit provider payment in `frontend/src/features/checkout/CheckoutPage.tsx`; show total first and keep assistant collapsed.
- [ ] T085 [P] [US4] Build independent suborder tracking, pickup confirmation, inspection, dispute and seller-transfer views in `frontend/src/features/orders/OrderPage.tsx`; distinguish early acceptance and bank payout.
- [ ] T086 [P] [US4] Build permission-separated dispute/refund operations in `frontend/src/features/operations/DisputeConsole.tsx`; reviewed resolution and finance authorization remain explicit.
- [ ] T087 [US4] Wire Commerce routes/workers/profile and order/inspection notices in `services/gateway/kapo/routes/commerce.py`, `infrastructure/compose/commerce.yml` and `services/notifications/kapo/templates/orders.json`; connect US3 comparables to completed-item facts.
- [ ] T088 [US4] Implement capability-gated live checkout in `services/commerce/kapo/release_gates.py` and record provider/category/pickup/holding/fee/refund requirements in `docs/release-evidence/payments.md`; absent evidence keeps it disabled.
- [ ] T089 [US4] Validate SC-007/008/013/014, forged/replayed/out-of-order callbacks, partial refunds, unknown outcomes and deadline/pickup boundaries in `tests/integration/test_commerce_acceptance.py`; prove balance reconciliation/no stale consent charges.
- [ ] T090 [US4] Validate isolated Stripe test mode and recorded/carrier-test-environment mechanics in `tests/integration/test_provider_contracts.py`; record unsupported or untested cases honestly in `docs/release-evidence/carriers.md`.
- [ ] T091 [US4] Run shipping/pickup/dispute/unknown-payment E2E and AI-outage checkout in `tests/e2e/commerce.spec.ts`; collect `docs/release-evidence/commerce.md`.
- [ ] T092 [US4] Run SC-006's 20 buyer trials and record time/completion in `docs/release-evidence/checkout-usability.md`; fix blockers in `frontend/src/features/checkout/CheckoutPage.tsx`.
- [ ] T093 [US4] Complete worked full/partial cancellation/refund policies and carrier mappings in `docs/decisions/commerce-policy.md`; obtain product-owner/provider/legal/accounting evidence when available, keep pending reviews explicit and real capability off.

**Checkpoint**: Commerce works in fake/test modes. External approval tasks stay open until evidence exists; writing a template is not approval.

## Phase 7: User Story 5 — Saved-search alerts (Priority: P2)

**Goal**: Explicit monitors and hard-filtered, deduplicated, preference-respecting notifications (FR-011–012, FR-028).

**Independent Test**: Save €300 ceiling, publish €350 and matching items, replay events, pause/delete sources and delay sends; verify in-app/Mailpit outcomes and reconciliation.

### Tests for User Story 5

- [ ] T094 [P] [US5] Define saved-search/notification/preference contracts in `tests/contract/test_saved_searches.py`; require confirmed creation and versioned edits.
- [ ] T095 [P] [US5] Define hard-filter, duplicate-user/listing, paused/deleted-source, stale-listing and missed-event cases in `tests/integration/test_monitoring.py`.

### Implementation for User Story 5

- [ ] T096 [US5] Implement SavedSearch/MatchCandidate plus migrations in `services/ai-search/kapo/models/monitoring.py`; retain source versions and terminal deletion. Model fields/constraints (verbatim): SavedSearch: "id, user_id, criteria_snapshot, version, state(active/paused/deleted), created_at, last_reconciled_at"; MatchCandidate: "saved_search_id, saved_search_version, listing_id, listing_version, score, evidence, state; unique(search,search_version,listing,listing_version); delivery eligibility rechecked".
- [ ] T097 [US5] Implement publication-driven hard-filter/semantic matching and reconciliation in `services/ai-search/kapo/monitoring.py`; no LLM call per listing/search pair or indiscriminate historical catalog alerts.
- [ ] T098 [US5] Bind monitor CRUD/pause/resume/delete and current delivery-eligibility authority in `services/ai-search/kapo/api/monitoring.py`; invalidate stale queued candidates.
- [ ] T099 [US5] Implement user/listing deduplication, any-active-source/current-listing/preference rechecks and inbox routes in `services/notifications/kapo/matches.py` and `services/notifications/kapo/api.py`; essential notices remain enabled.
- [ ] T100 [P] [US5] Build explicit save confirmation and My Searches edit/pause/delete in `frontend/src/features/searches/MySearchesPage.tsx`; activate US1 save offer only through confirmed creation.
- [ ] T101 [P] [US5] Build private inbox/read/email preferences in `frontend/src/features/notifications/NotificationInbox.tsx`; failed email never erases in-app notice.
- [ ] T102 [US5] Register monitoring consumers, lag/reconciliation metrics and SK/EN alerts in `services/ai-search/kapo/workers/monitoring.py` and `services/notifications/kapo/templates/searches.json`.
- [ ] T103 [US5] Validate SC-005's 100 labeled match cases in `tests/integration/test_alert_acceptance.py`; record hard-filter correctness, 95% under five minutes and under 5% irrelevant alerts in `docs/release-evidence/alerts.md`.
- [ ] T104 [US5] Run monitor/inbox/preference E2E in `tests/e2e/saved-searches.spec.ts`; exercise ambiguous SMTP submission and document provider reconciliation in `docs/runbooks/email-delivery.md`.

**Checkpoint**: Monitoring respects hard constraints and explicit consent; ambiguous email is not blindly resent.

## Phase 8: User Story 6 — Messaging, offers and Workspace (Priority: P2)

**Goal**: Durable private chat, requested assistance, human agreements and personal activity management (FR-016–017, FR-029, FR-034).

**Independent Test**: Seed participants/activity, reconnect/retry chat, preview translation, accept/counter offers, inspect isolated Workspace and complete separately confirmed US4 payment.

### Tests for User Story 6

- [ ] T105 [P] [US6] Define message/history/read/assist/offer/checkout-terms and WebSocket subscription/replay contracts in `tests/contract/test_messaging.py`.
- [ ] T106 [P] [US6] Define duplicate send/reconnect/read-cursor/stale-offer/listing-review races in `tests/integration/test_messaging.py`.

### Implementation for User Story 6

- [ ] T107 [US6] Implement Conversation/Message/ReadCursor/Offer plus migrations in `services/messaging/kapo/models.py`; enforce participant and sequence constraints and explicit acceptance evidence. Model fields/constraints (verbatim): Conversation: "id, listing_id, buyer_id, seller_id, created_at; participant-only access"; Message: "id, conversation_id, sender_id, client_message_id, sequence, original_text, optional translation metadata, created_at; unique(conversation_id,sender_id,client_message_id) and unique(conversation_id,sequence)"; ReadCursor: "conversation_id, user_id, last_read_sequence; monotonic"; Offer: "id, conversation_id, listing_id, listing_revision_id, buyer_id, seller_id, proposed_by, price_cents, version, status(open/accepted/rejected/withdrawn/expired/invalidated), expires_at, both party acceptance evidence".
- [ ] T108 [US6] Implement persisted-before-ack messaging/history/read and authorized Channels replay in `services/messaging/kapo/messages.py` and `services/messaging/kapo/consumers.py`; Redis loss cannot erase acknowledged messages.
- [ ] T109 [US6] Implement manual offer/counteroffer/accept/reject/withdraw/expiry/terms in `services/messaging/kapo/offers.py`; require both parties' exact agreement, reject pending review, never reserve/pay automatically.
- [ ] T110 [US6] Implement requested writing/consented SK–EN translation in `services/messaging/kapo/assistance.py`; return preview only, no automatic send or R2 bargaining-limit fields.
- [ ] T111 [US6] Bind messaging/offer/internal-terms routes in `services/messaging/kapo/api.py`; enforce actors and emit minimal participant-only events.
- [ ] T112 [P] [US6] Build messaging/read/reconnect, translation preview and manual offers in `frontend/src/features/messaging/MessengerPage.tsx`; preserve separate checkout confirmation.
- [ ] T113 [P] [US6] Build real private listings/orders/sales/searches/messages/finance Workspace in `frontend/src/features/workspace/WorkspacePage.tsx`; hide R2 actions and use available APIs.
- [ ] T114 [US6] Connect buyer-bound accepted offer versions to quote/reservation proof in `services/commerce/kapo/offer_terms.py` and `services/marketplace/kapo/offer_validation.py`; reject stale revisions/forged discounts and reconfirm changed quotes.
- [ ] T115 [US6] Register HTTP/WebSocket routes and worker profile in `services/gateway/kapo/routes/messaging.py` and `infrastructure/compose/messaging.yml`; enforce origins/participants.
- [ ] T116 [US6] Validate offer checkout and edit/acceptance/payment races in `tests/integration/test_offer_checkout.py`; changed terms never silently become a new agreement.
- [ ] T117 [US6] Run messaging/Workspace isolation and AI-outage manual chat/checkout in `tests/e2e/workspace.spec.ts`; ensure no nonfunctional Auction/negotiation UI.
- [ ] T118 [US6] Record replay/translation/offer evidence in `docs/release-evidence/messaging.md` and reconnect procedures in `docs/runbooks/messaging.md`.

**Checkpoint**: Human communication/agreements and real Workspace activity work; payment always remains a separate buyer action.

## Phase 9: User Story 7 — Reputation, moderation and appeals (Priority: P2)

**Goal**: Verified reviews, honest trust labels and human disputed-content review (FR-003, FR-026–027).

**Independent Test**: Completed transaction fixtures permit one review per party, reject fraud, support exact-revision appeals and audit restricted reviewer actions.

### Tests for User Story 7

- [ ] T119 [P] [US7] Define review/dispute/profile-verification/appeal/restriction/reviewer contracts in `tests/contract/test_trust.py`.
- [ ] T120 [P] [US7] Define duplicate reviews, unauthorized reviewers, stale appeals, restrictions and moderation-outage cases in `tests/integration/test_trust.py`.

### Implementation for User Story 7

- [ ] T121 [US7] Implement Review/ReviewDispute plus migrations in `services/marketplace/kapo/models/reputation.py` and Appeal in `services/moderation/kapo/models/appeals.py`; preserve completed-transaction checks and reviewer access. Model fields/constraints (verbatim): Review: "id, transaction_item_id external, author_id, recipient_id, rating 1..5, text, status, created_at; unique(transaction_item_id,author_id); Commerce confirms eligible completed transaction and parties"; ReviewDispute: "id, review_id, requester, reason, status, reviewer, outcome; audited"; Appeal: "case_id, appellant_id, grounds, status, reviewer, decision_ref; reviewer access explicit".
- [ ] T122 [US7] Implement review eligibility/disputes/sale counters in `services/marketplace/kapo/reputation.py`; verify Commerce parties, deduplicate completion events and exclude unverified off-platform deals.
- [ ] T123 [US7] Implement appeal review/superseding exact-revision decisions and rule explanations in `services/moderation/kapo/appeals.py`; stale decisions cannot approve another revision.
- [ ] T124 [US7] Implement authorized profile verification review and scoped restrictions in `services/identity/kapo/verification.py`; distinguish identity evidence from payment-method checks.
- [ ] T125 [US7] Bind public review/profile and private dispute/appeal/staff routes in `services/marketplace/kapo/api/reputation.py`, `services/moderation/kapo/api/appeals.py` and `services/identity/kapo/api/verification.py`.
- [ ] T126 [P] [US7] Build seller trust/verified reviews/inaccurate-review disputes in `frontend/src/features/reputation/SellerProfile.tsx`; show registration/sales history without private evidence.
- [ ] T127 [P] [US7] Build owner appeal/status and restricted appeal/review-dispute/verification controls in `frontend/src/features/moderation/AppealsPage.tsx`; require reasons and preserve history.
- [ ] T128 [US7] Validate trust/appeal/verification journeys in `tests/e2e/trust.spec.ts`; record fraud prevention/audit/policy evidence in `docs/release-evidence/trust.md`.

**Checkpoint**: Reviews are grounded in transactions and human appeal/verification operations are usable.

## Phase 10: User Story 8 — Accessible responsive KAPO (Priority: P2)

**Goal**: Complete SK/EN warm dark/light, catalog-first layouts and unobtrusive animated capybara (FR-004, FR-030–031).

**Independent Test**: All primary screens at 1440/1280/1024/768/390 widths, both themes/languages, keyboard/screen reader and reduced motion; no required action is obscured.

### Tests for User Story 8

- [ ] T129 [P] [US8] Define viewport/theme/SK–EN navigation cases in `tests/e2e/responsive.spec.ts`; include Quick View focus restoration and Workspace cards.
- [ ] T130 [P] [US8] Define axe plus explicit keyboard/dialog/reduced-motion/static-fallback/checkout-obstruction cases in `tests/e2e/accessibility.spec.ts`.

### Implementation for User Story 8

- [ ] T131 [US8] Consolidate approved typography/color/spacing/radius/motion variants in `frontend/src/styles/tokens.css` and `docs/design/foundations.md`; preserve Figma handoff inventory without creating an unsolicited remote file.
- [ ] T132 [US8] Finalize desktop sidebar/catalog/right AI and mobile catalog/bottom-nav/full-screen chat in `frontend/src/app/AppShell.tsx` and `frontend/src/features/search/SearchPanel.tsx`; deprioritize introductory banner after first search.
- [ ] T133 [US8] Finalize responsive Workspace cards/tables, modal focus/keyboard and validation announcements in `frontend/src/features/workspace/WorkspacePage.tsx` and `frontend/src/components/primitives.tsx`.
- [ ] T134 [US8] Produce or obtain consistent licensed 3D capybara animations/static/low-motion assets in `frontend/public/mascot/manifest.json`; record provenance/license/pipeline in `docs/design/mascot-assets.md`; an unlicensed placeholder is not completion.
- [ ] T135 [US8] Implement idle/thinking/searching/happy/alert/helper rendering and static/reduced-motion fallback in `frontend/src/components/KapoMascot.tsx`; floating mobile entry and checkout assistant cannot block controls.
- [ ] T136 [US8] Complete audited SK/EN strings, light-theme contrast and locale/theme persistence in `frontend/src/locales/sk.json`, `frontend/src/locales/en.json` and `tests/unit/localization.test.ts`; official taglines require product review.
- [ ] T137 [US8] Execute SC-009 viewport/theme/motion/screen-reader checks, fix barriers in `frontend/src/styles/responsive.css`, and record `docs/release-evidence/accessibility.md`.
- [ ] T138 [US8] Validate mascot loading/failure/performance and unobstructed journeys in `tests/e2e/mascot.spec.ts`; record license/name/domain/trademark/localization review status in `docs/release-evidence/brand.md`.

**Checkpoint**: Responsive/accessible visuals and licensed mascot states work; outstanding brand reviews remain release gates.

## Phase 11: Polish & Cross-Cutting Concerns

**Purpose**: Full approved MVP validation, recovery and launch evidence; no R2 work.

- [ ] T139 [P] Implement privacy-safe latency/error/lag/DLQ/email-unknown/AI-spend/payment/dispute/transfer dashboards and alerts in `infrastructure/deployment/observability.yml`.
- [ ] T140 [P] Implement reviewed per-class retention/legal holds/verified deletion in `packages/service-support/kapo_support/retention.py`; separate synthetic defaults from production and document consent restore safety in `docs/runbooks/privacy.md`.
- [ ] T141 Implement encrypted backups/restoration/reconciliation-only startup in `scripts/dev/restore.ps1` and `tests/recovery/test_restore.py`; prove RTO 4h/RPO 15m without losing acknowledged financial effects or reviving withdrawn consent.
- [ ] T142 Implement staged container deployment, expand/migrate/contract checks, rollback and smoke in `.github/workflows/deploy.yml` and `infrastructure/deployment/release.ps1`; authoring does not itself execute production deployment.
- [ ] T143 Run authorization/session/CSRF/upload/webhook/injection/key-isolation/dependency security checks in `tests/integration/test_security_acceptance.py`; record remediation in `docs/release-evidence/security.md`.
- [ ] T144 Run independent AI/Kafka/Redis/SMTP outage, DLQ replay and ambiguous-provider drills in `tests/recovery/test_dependency_failures.py`; prove SC-011 and reconciliation without duplicate money movements.
- [ ] T145 Seed 10,000 listings/1,000 monitors and measure 100-user latency, alert timing, errors and AI cost in `tests/load/beta.js`; record results/tuning in `docs/release-evidence/performance.md`.
- [ ] T146 Implement evidence-aware startup/capability checks and staging release-gates in `scripts/test/release-gates.ps1` and `docs/release-evidence/index.json`; missing/rejected/expired reviews cannot be auto-approved.
- [ ] T147 Complete provider/category/pickup/refund/tax/liability/carrier approvals with the product owner in `docs/release-evidence/commercial-approvals.md`; record qualified conclusions, never invent approvals or weaken protection silently.
- [ ] T148 Complete reviewed prohibited-items/privacy/retention and production Google/email evidence in `docs/release-evidence/production-policies.md`; include SPF/DKIM/DMARC and ambiguous-email reconciliation, block unsupported guarantees.
- [ ] T149 Complete hosting/model/budget/limits/support/availability and licensed brand/asset evidence in `docs/release-evidence/operations.md`; distinguish provisional test defaults from approved beta settings.
- [ ] T150 Run all quickstart suites in appropriate fake/sandbox/staging modes using `scripts/test/check.ps1` and reconcile SC-001–015 in `docs/release-evidence/acceptance.md`; absent external evidence is blocked, not passed.
- [ ] T151 Update actual bootstrap/seed/test/provider/recovery instructions in `README.md`, `docs/runbooks/operations.md` and `specs/001-kapo-marketplace/quickstart.md`; remove future-command wording only with execution evidence.
- [ ] T152 Validate FR-001–036 and every endpoint/event against implementation/acceptance evidence in `tests/contract/test_requirement_coverage.py` and `packages/contracts/fixtures/coverage.json`; fix generated-schema drift.
- [ ] T153 Prepare limited Slovak beta readiness in `docs/release-evidence/beta-readiness.md`; mark ready only after every story/gate passes, without treating task generation as permission to deploy or activate money movements.

## Dependencies & Execution Order

### Phase Dependencies

Safe single-developer order: T001–T008 → T009–T020 → US2 T021–T032 → US3 T033–T048 → US1 T049–T063 → US4 T064–T093 → US5 T094–T104 → US6 T105–T118 → US7 T119–T128 → US8 T129–T138 → T139–T153. Complete related test evidence before marking each checkpoint.

P1 ties are reordered for actual dependencies. US4 works at listed prices before manual offers; T114/T116 complete offer integration. US2 privacy contracts can use synthetic downstream consumers until T056/T060/T061 prove real recommendation handling. US3 supplies basic moderation; US7 extends it with appeals/reputation.

### User Story Dependency Graph

```text
Setup → Foundation → US2 → US3 → US1
                             └────→ US4
                       US1 ───────→ US5
                       US3 + US4 + US5 → US6
                       US3 + US4 → US7
                       US1–US7 → US8 final visual acceptance
                       US1–US8 → final evidence/launch gates
```

The graph concerns full integrated acceptance. Contract/model work can use defined interfaces, but missing dependencies never count as passed E2E. US5 can precede US4 once US1 is complete. US7 can run alongside US6 after US3/US4 if ownership stays separate. US8 asset/design work may start earlier; final acceptance needs all screens.

### Within Each User Story

Tests → models/migrations → services → endpoints → frontend integration → acceptance. Unmarked tasks are serial. External account/license/review tasks stay open until evidence exists; continue unaffected fake/test work. Do not send external messages or run production transactions merely because they appear in this list.

### Parallel Execution Examples

| Scope | Tasks together | Required completed prerequisite / separate files |
|---|---|---|
| Setup | T004 + T005 | T003; tooling vs containers |
| US2 | T028 + T029 | T027; auth vs privacy screens |
| US3 tests | T033 + T034 | US2; contracts vs lifecycle tests |
| US3 UI | T043 + T044 | T042; seller vs moderator |
| US1 tests | T049 + T050 | US3; routes vs labeled dataset |
| US1 UI | T058 + T059 | T057; catalog vs AI panel |
| US4 tests | T064 + T065 | US1 in default order; contracts vs DB races |
| US4 carriers | T078 + T079 | T077; different adapter files |
| US4 UI | T084 + T085 + T086 | T083; checkout vs order vs staff |
| US5 tests | T094 + T095 | US1; routes vs monitor cases |
| US5 UI | T100 + T101 | T099; searches vs inbox |
| US6 tests | T105 + T106 | Prior story prerequisites; contracts vs reconnect |
| US6 UI | T112 + T113 | T111 and US4/US5; messenger vs Workspace |
| US7 tests | T119 + T120 | US3/US4; contracts vs trust cases |
| US7 UI | T126 + T127 | T125; profile vs appeals |
| US8 tests | T129 + T130 | Earlier story screens; viewport vs accessibility |
| Polish | T139 + T140 | All story checkpoints; monitoring vs retention |

These are future implementation opportunities, not a request to spawn agents during task generation.

## Implementation Strategy

### First Useful Increment

Complete foundation, US2, US3 and US1 for an internal account/listing/AI-discovery demonstration. This is the smallest integrated demo under the approved architecture, not a reduction of MVP scope. A US1-only fixture demo can test search but cannot launch a public marketplace.

### Incremental Delivery

Deliver runnable profiles, migrations, fixtures and passing evidence per checkpoint. Add fake/test Commerce, monitoring, Messaging/Workspace, trust and full responsive UX. Hide incomplete actions. Do not build Auction, automated bargaining, advanced Workspace execution or empty future services. Enable real integrations only after recorded gates pass.

### Complete MVP

All eight stories, 36 functional requirements, 15 measurable outcomes, recovery and seven production-gate groups remain required. P2 is not optional. Generating this file implements no runtime code.

## Requirement and Acceptance Coverage

| Requirements / criteria | Primary tasks |
|---|---|
| FR-001, FR-002, FR-003 | T021–T032, T119–T128, T143 |
| FR-004, FR-005 | T018, T049–T063, T136 |
| FR-006, FR-007, FR-008, FR-009, FR-010, FR-036 | T049–T063, T026–T029, T117, T144 |
| FR-011, FR-012, FR-028 | T017, T027, T087, T094–T104, T148 |
| FR-013, FR-014, FR-015 | T033–T048, T065, T072 |
| FR-016, FR-017, FR-029 | T105–T118 |
| FR-018, FR-019, FR-020, FR-021, FR-022, FR-023, FR-024, FR-025, FR-035 | T064–T093, T114, T116 |
| FR-026, FR-027 | T036, T041–T044, T119–T128 |
| FR-030, FR-031 | T018, T129–T138 |
| FR-032, FR-033, FR-034 | T012–T016, T039, T074–T082, T110, T139–T153 |
| SC-001, SC-002, SC-003 | T050, T061–T063, T145 |
| SC-004 | T047–T048 |
| SC-005 | T095, T103–T104, T145 |
| SC-006, SC-007, SC-008, SC-013, SC-014 | T065, T089–T092, T141, T144 |
| SC-009 | T129–T138 |
| SC-010, SC-011 | T031, T061, T117, T128, T143–T144 |
| SC-012 | T139–T153 |
| SC-015 | T026, T029, T056, T061, T140–T141 |

## Notes

Tasks remain unchecked until implementation/evidence exists. Preserve original design and clarification decisions. Use dependency-aware commits if Git is initialized during implementation; do not fabricate a branch for this workspace. Provider fixtures do not prove production approval. No task may mark an external approval complete just by recording it as pending.



## Local Alpha demonstration checkpoint

- [x] Integrate and verify the read-only synthetic catalog on Windows localhost. Scope and test evidence are recorded in [alpha.md](alpha.md).
- [ ] Verify the full Compose profile and complete the visual walkthrough on the target presentation machine.
