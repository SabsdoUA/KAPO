# Tasks: KAPO AI-First Marketplace MVP

**Input**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [HTTP contracts](contracts/http-api.md), [events/adapters](contracts/events-and-adapters.md), [quickstart.md](quickstart.md).

**Prerequisites**: Approved MVP and five clarification answers. Constitution remains an unratified template; its example rules are not binding. Existing Alpha source and partial implementations must be extended in place; missing paths below are implementation targets. Preserve service-owned data boundaries and run the primary Alpha at http://localhost:8080.

**Tests**: Included because the spec explicitly requires acceptance, security, concurrency, recovery, bilingual evaluation and usability checks. Write listed contract/integration tests before related implementation, confirm intended failure, then make them pass. Test completion requires evidence.

**Organization**: One phase per story. P1 ties are ordered US2 → US3 → US1 → US4 so identity and approved inventory exist before discovery/commerce. Original story IDs remain unchanged. P2 order is US5 → US6 → US7 → US8. US4 initially uses listed prices; US6 adds accepted-offer checkout without a circular dependency.

## Format: `[ID] [P?] [Story] Description`

Every task has a checkbox, sequential ID and exact repository-relative file paths; pending tasks use unchecked boxes. Story labels appear only in story phases. `[P]` applies only after prerequisites in the parallel-examples table, not permission to run every marked task immediately. Unmarked tasks run serially by default. Previously recorded completion for T001–T011 is retained as history; this generation validates the task document and does not rerun or newly certify those implementation checks. See [foundation evidence](../../docs/release-evidence/foundation-contracts.md) and [current readiness](../../docs/release-evidence/spec-kit-readiness.md).

## Path Conventions

Use root-level `frontend/`, `backend/<owner>/kapo/`, `packages/`, `infrastructure/`, `scripts/`, `tests/`, and `spec-kit/docs/`. Historical `services/`, `specs/` and `.specify/` paths in design documents resolve to `backend/`, `spec-kit/specs/` and `spec-kit/.specify/`. Model tasks include migrations under the owning service's `kapo/migrations/`. Field citations in implementing tasks resolve to the named entity row in [data-model.md](data-model.md); implement its full definition and associated invariants, including global UUID, UTC, integer-money and version rules. Slash-separated/grouped field names retain the logical model's notation and do not invent physical schema names. Derive concrete schema names consistently during implementation.

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Reproducible toolchain and layout; no empty domain service deployment.

- [x] T001 Create the plan's monorepo directories and ownership/commands in `README.md`; add secret/build exclusions in `.gitignore`, preserving spec-kit files.
- [x] T002 Initialize React 19/TypeScript 5.9 strict/Vite/routing/query dependencies and Node 24 tooling in `frontend/package.json` and `frontend/tsconfig.json`; pin compatible patches in `frontend/package-lock.json`.
- [x] T003 Initialize Python 3.13/Django 5.2/DRF/Channels and per-service dependency manifests in `pyproject.toml` and `backend/identity/pyproject.toml`; supply reusable service bootstrap metadata and lock dependencies in `uv.lock`.
- [x] T004 [P] Configure frontend/backend lint, formatting and type checks in `frontend/eslint.config.js` and `ruff.toml`; record runtime/image/library licenses including Redis in `spec-kit/docs/decisions/dependencies.md`.
- [x] T005 [P] Define pinned Linux images and PostgreSQL 17/Kafka 4/Redis 8/object-storage/Mailpit profiles in `infrastructure/docker/backend.Dockerfile` and `infrastructure/compose/compose.yml`; activate only implemented services.
- [x] T006 Define validated fake/sandbox/live configuration in `.env.example` and `infrastructure/compose/environment.schema.json`; include per-service secrets, SMTP TLS/SSL exclusivity, quotas and policy gates with no live-delivery default.
- [x] T007 Implement idempotent bootstrap, owner migrations, buckets and health waiting in `scripts/dev/bootstrap.ps1`; preserve existing environment files and expose localhost 8080/8025 as specified.
- [x] T008 Implement the quickstart's static/unit/contract/integration/e2e/load/recovery/provider/release-gates dispatcher in `scripts/test/check.ps1` and `.github/workflows/ci.yml`; missing suites fail clearly rather than pass empty tests.

**Checkpoint**: Toolchain resolves and infrastructure starts; unfinished application functions are not claimed complete.

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Complete shared contracts/security/infrastructure before any story.

- [x] T009 Implement service settings/health/database ownership in `packages/service-support/kapo_support/service.py` and `infrastructure/compose/database-init.sql`; separate credentials and migrations, no cross-database access.
- [x] T010 Implement common types in `packages/service-support/kapo_support/types.py` and boundary tests in `tests/unit/test_domain_types.py`; apply the global UUID, UTC, integer-money and aggregate-version definitions from [data-model.md](data-model.md).
- [x] T011 Transcribe every HTTP operation/representation and event/adapter schema into `packages/contracts/http/openapi.yaml` and `packages/contracts/events/catalog.schema.json`; preserve actors, money, version/error/replay semantics and generate `frontend/src/app/api/generated.ts`.
  - Verified in the source workspace on 2026-11-19: all 91 design operations, all 23 domain event types and the public generation boundary passed the 48-test contract suite. The frontend passed typecheck, lint, formatting and build. See [verification evidence](../../docs/release-evidence/foundation-contracts.md).
- [X] T012 Implement owner-local Outbox/Inbox/IdempotencyRecord/AuditRecord in `packages/service-support/kapo_support/records.py`; implement canonical service-local record constraints from [data-model.md](data-model.md#shared-service-local-infrastructure-records): `Outbox.event_id`, `Outbox.type`, `Outbox.aggregate/version`, `Outbox.payload`, `Outbox.publish_state`; `Inbox.consumer`, `Inbox.event_id`, `Inbox.applied_at`; `IdempotencyRecord.actor`, `IdempotencyRecord.route`, `IdempotencyRecord.key`, `IdempotencyRecord.request_hash`, `IdempotencyRecord.result_ref/state`; `AuditRecord.actor`, `AuditRecord.action`, `AuditRecord.target`, `AuditRecord.outcome`, `AuditRecord.time`, `AuditRecord.correlation_id`. Include owner-local migrations, durable retention, privacy filtering and verification in `tests/integration/test_records.py` before T013.
  - T012 verification: 15 targeted tests passed, including the shared migration in two isolated SQLite owner databases, rollback, deduplication, durable replay and audit validation. Django system and migration consistency checks passed. T013 still requires real PostgreSQL and Kafka.
- [X] T013 Implement transactional outbox relay, inbox application, backoff/DLQ/version reconciliation in `packages/service-support/kapo_support/events.py`; verify crash/replay and offset ordering in `tests/integration/test_event_replay.py` with real PostgreSQL/Kafka.
  - T013 verification: 11 integration tests passed. The PostgreSQL 17 and Kafka 4.1 probe verified replay after simulated crashes on both sides of the broker, one durable effect per event ID, and synchronous offset commits after DB commit. SQLite cases verified version reconciliation, rollback, and metadata-only DLQ delivery.
- [X] T014 Implement same-origin routing, signed actor/service authentication, CSRF/cookie controls and forged-header rejection in `backend/gateway/kapo/middleware.py` and `packages/service-support/kapo_support/auth.py`. Define an injectable Identity session resolver with distinct outcomes for authenticated, absent, invalid (including expired/revoked), and Identity unavailable. Strip browser-supplied identity and role headers before routing. Validate the resolver boundary with a stub in `tests/integration/test_gateway_auth.py`, including anonymous public access, protected routes failing closed, signed context verification, and CSRF enforcement. T030 and T031 wire and verify the real Identity integration.
  - T014 verification: 78 gateway, unit, and contract tests passed. The stubbed Identity boundary verified anonymous access, failure closure, signed context, internal route isolation, CSRF, and cookie flags. Real resolver wiring and integration verification remain in T030/T031.
- [X] T015 Implement standard errors/pagination/version preconditions and redacted correlated telemetry in `packages/service-support/kapo_support/http.py` and `packages/service-support/kapo_support/observability.py`; test 409/412/428 in `tests/contract/test_common_http.py`.
  - T015 verification: 84 tests passed across contract, unit and gateway suites. Checks cover version and conflict errors, signed cursor scoping and telemetry redaction. Ruff and mypy passed.
- [X] T016 Define AI/payment/carrier/email protocols and deterministic failure doubles in `packages/service-support/kapo_support/adapters.py` and `tests/fixtures/providers.py`; distinguish unknown from failed outcomes and forbid fake-control endpoints in production.
  - T016 verification: 65 contract and environment tests passed, including stable operation identity, unknown outcomes, definite retry eligibility, and closed production gates. Ruff and mypy passed.
- [X] T017 Implement Notifications models/migrations, SK/EN transactional email jobs, stable Message-ID, safe retry/unknown reconciliation and Mailpit in `backend/notifications/kapo/models.py` and `backend/notifications/kapo/email.py`; SMTP acceptance is not recipient-delivery proof. Implement canonical fields and invariants from [data-model.md](data-model.md): `Notification.user_id`, `Notification.kind`, `Notification.subject_ref`, `Notification.dedup_key`, `Notification.localized content refs`, `Notification.read_at`; `EmailDelivery.notification_id`, `EmailDelivery.channel`, `EmailDelivery.stable_message_id`, `EmailDelivery.recipient`, `EmailDelivery.locale`, `EmailDelivery.state`, `EmailDelivery.attempts`; `NotificationPreferences.user_id`, `NotificationPreferences.saved_search_email_enabled`, `NotificationPreferences.locale`, `NotificationPreferences.version`.
  - T017 verification: the notification migration and state machine passed, including deduplication, suppression, stable retries and ambiguous-outcome reconciliation. A synthetic message reached the local Mailpit sink. SMTP evidence records acceptance only.
- [X] T018 Build accessible controls, approved dark/light tokens, initial responsive shell and SK/EN loading in `frontend/src/components/primitives.tsx`, `frontend/src/styles/tokens.css`, `frontend/src/app/AppShell.tsx` and `frontend/src/locales/index.ts`.
  - T018 verification: frontend lint, typecheck, build and profile/wishlist render checks passed. The existing Alpha shell now consumes shared tokens and locale loading. Full viewport and accessibility acceptance remains in US8.
- [X] T019 Implement profile-aware synthetic seeding/reset safeguards in `scripts/dev/seed.ps1` and `tests/fixtures/seed_manifest.json`; register story fixtures incrementally, generate local credentials, refuse destructive nonlocal resets.
  - T019 verification: the Marketplace seed integration test passed against a fresh in-memory database. It verified additive seeding, reserved row restoration, preservation of unrelated rows and refusal of remote/staging targets. Both PowerShell profiles passed dry runs.
- [X] T020 Verify isolation, signed authorization with the T014 resolver stub, broker replay, email unknown handling and schema compatibility in `tests/integration/test_foundation.py` and `tests/contract/test_schema_compatibility.py`; Connect result collection to T008. T031 covers the deployed Identity resolver.

**Checkpoint**: Shared infrastructure is usable; transactional email exists before registration. Domain stories are still pending.

  - T020 verification: the project integration runner passed all 22 tests and wrote JUnit evidence. The contract, unit and focused foundation run passed 85 tests.

## Phase 3: User Story 2 — One secure buyer-and-seller account (Priority: P1)

**Goal**: Registration, Google sign-in, recovery and explicit privacy choices (FR-001–003, FR-010, FR-032).

**Independent Test**: Register/verify through Mailpit and a Google test identity; reject email-only linking/other-user access and revoke consent. Synthetic downstream consumers suffice initially; US1 proves actual recommendation exclusion.

### Tests for User Story 2

- [X] T021 [US2] Define all Identity/privacy/profile route contracts, non-enumeration, stale versions, internal authorize and consent transitions in `tests/contract/test_identity.py`.

  - T021 verification: all 80 contract tests passed, including route security, generic notices, versioned preferences and internal authority response structure.

### Implementation for User Story 2

- [X] T022 [US2] Reconcile Alpha Identity persistence with User, ExternalIdentity, Session and VerificationChallenge plus migrations in `backend/identity/kapo/models.py`; preserve the canonical ownership/lifecycle constraints. Implement canonical fields and invariants from [data-model.md](data-model.md): `User.id`, `User.email`, `User.password_hash`, `User.email_verified_at`, `User.status`, `User.language`, `User.created_at`; `ExternalIdentity.id`, `ExternalIdentity.user_id`, `ExternalIdentity.issuer`, `ExternalIdentity.subject`, `ExternalIdentity.linked_at`; `Session.id/token hash`, `Session.user_id`, `Session.created/expires/revoked times`, `Session.last_auth_at`; `VerificationChallenge.user_id`, `VerificationChallenge.purpose`, `VerificationChallenge.token_hash`, `VerificationChallenge.expires_at`, `VerificationChallenge.used_at`, `VerificationChallenge.attempts`.
  - T022 verification: isolated migrations and Alpha reconciliation passed. The probe verified normalized uniqueness, stable provider mapping without session transfer, and refusal to merge an existing account by email.
- [X] T023 [US2] Implement PrivacyPreferences, ConsentRecord, Restriction and ProfileVerification plus migrations in `backend/identity/kapo/models.py`; retain separate opt-in history, action restrictions and private evidence. Implement canonical fields and invariants from [data-model.md](data-model.md): `PrivacyPreferences.user_id`, `PrivacyPreferences.personalization_enabled`, `PrivacyPreferences.conversation_opt_in`, `PrivacyPreferences.consent_version`, `PrivacyPreferences.updated_at`; `ConsentRecord.id`, `ConsentRecord.user_id`, `ConsentRecord.purpose`, `ConsentRecord.granted/withdrawn`, `ConsentRecord.policy_version`, `ConsentRecord.occurred_at`; `Restriction.user_id`, `Restriction.action_scope`, `Restriction.reason`, `Restriction.effective_from/until`, `Restriction.staff_actor`; `ProfileVerification.user_id`, `ProfileVerification.kind`, `ProfileVerification.status`, `ProfileVerification.verified_at`, `ProfileVerification.evidence_ref`.
  - T023 verification: isolated Identity model and migration tests passed, including opt-in defaults, append-only consent writes, and invalid restriction/verification rejection.
- [X] T024 [US2] Implement password registration/verification, sessions, logout and ownership-verified recovery in `backend/identity/kapo/accounts.py`; rate-limit attempts, revoke compromised sessions and never implicitly assign Google-only passwords. Provide service-owned session resolution that distinguishes valid, expired and revoked sessions without exposing raw credentials.
  - T024 verification: isolated account lifecycle tests passed for verification, password reset, logout, expired sessions and rate limits. The native signed-Google Alpha smoke also passed after fixing the gateway import.
- [X] T025 [US2] Extend the Alpha Google adapter to implement production-contract code/PKCE/state/nonce, token validation, issuer/subject linkage and authenticated explicit linking in `backend/identity/kapo/google.py`; keep secrets server-side and validate return URLs.
  - T025 verification: browser-bound OAuth flow tests passed with a stub exchange, and the native signed-token Google smoke passed. Live OAuth and deployment verification remain in the subsequent integration tasks.
- [X] T026 [US2] Implement privacy/history-clear/restriction/internal-authorization services in `backend/identity/kapo/privacy.py`; emit consent versions and expose authoritative withdrawal and global-disablement state. This checkpoint verifies the Identity authority and event contract. AI/Search must apply the exclusion when generating and serving recommendations in T056/T060/T061.
  - T026 verification: 24 Identity integration and contract tests passed. They verified immediate consent withdrawal, history version changes, stale update denial, scoped staff authorization, and schema-valid privacy-safe events.
- [X] T027 [US2] Bind all identity/me/preferences/public-profile/verification routes in `backend/identity/kapo/api/accounts.py`; add SK/EN verification/reset templates in `backend/notifications/kapo/templates/accounts.json`. Expose the service-authenticated session resolver for the gateway per T014, with Identity as the session authority. Keep it off the public route table.
  - T027 verification: 87 contract and integration tests passed. The signed Marketplace reputation read uses owner-local projections, and encrypted Identity evidence is owner-checked, single-use, and safely replayable under its original command key. T030 wires the new routes and keys into the gateway. T121/T122 still own review and sale event ingestion.
- [X] T028 [P] [US2] Build registration/sign-in/verification/recovery/explicit-linking screens in `frontend/src/app/AuthPage.tsx`; offer supported alternatives without account enumeration.
  - T028 verification: the account request, CSRF cookie parsing and explicit Google link parameter checks passed, along with Node 24 build, typecheck and lint. Browser-to-service wiring is covered by T030/T032.
- [X] T029 [P] [US2] Build separate conversation consent, global personalization/history and language/theme controls in `frontend/src/features/privacy/PrivacySettings.tsx`; default opt-in off without disabling current-search context.
  - T029 verification: Node 24 build, typecheck, and lint passed with independent consent and recommendation controls, versioned saves, and native Alpha profile fallback. End-to-end privacy acceptance remains in T032.
- [X] T030 [US2] Register Identity routes/profile and seed roles in `backend/gateway/kapo/routes/identity.py`, `infrastructure/compose/identity.yml` and `backend/identity/kapo/management/commands/seed_identity.py`. Wire T014 to the Identity-owned resolver from T027 without changing the native Alpha startup path.
  - T030 verification: 114 unit, contract, and focused integration tests passed, including the gateway transport and local role seeding. The opt-in Identity Compose configuration validated, and the native Alpha smoke passed. T031 covers live gateway-to-Identity verification.
- [X] T031 [US2] Exercise ownership denial, recovery replay, session revocation, invalid Google claims and consent-event lag in `tests/integration/test_identity_security.py`; isolate mocked and provider-test evidence. Verify the real gateway-to-Identity boundary for valid, expired, revoked and unavailable sessions. Verify protected requests fail closed and ordinary anonymous public reads remain usable.
  - T031 verification: 8 Identity model, API and loopback HTTP tests passed. Valid, absent, expired, revoked, and unavailable sessions were checked through the actual Identity resolver. The native Alpha signed-Google smoke passed separately.
- [X] T032 [US2] Validate auth/privacy journeys in `tests/e2e/identity.spec.ts` and `spec-kit/docs/release-evidence/identity.md`; mocked tests do not constitute production Google approval.

  - T032 verification: three Chrome tests passed, including deployed verification and recovery through Mailpit. All 38 focused Python checks passed. The operator confirmed the live Google test sign-in on the MVP callback. See [Identity evidence](../../docs/release-evidence/identity.md).

**Checkpoint**: Identity and consent authority are available; registration yields one account for buying and selling.

## Phase 4: User Story 3 — Publish a trustworthy assisted listing (Priority: P1)

**Goal**: Recoverable drafts, grounded advice, confirmed publication and safe revisions (FR-013–015, FR-027, FR-034).

**Independent Test**: Upload/recover/confirm/approve a listing; submit edits and verify the old revision remains visible but not purchasable. AI failure permits manual completion and never automatic moderation approval.

### Tests for User Story 3

- [X] T033 [P] [US3] Define draft/upload/assist/submit/withdraw and exact-revision moderation contract tests in `tests/contract/test_listings.py`.
  - T033 verification: all 23 listing and shared HTTP contract checks passed.
- [X] T034 [P] [US3] Define invalid uploads, autosave conflicts, missing fields, moderation outages and pending-revision eligibility tests in `tests/integration/test_listing_lifecycle.py`; no checkout dependency.
  - T034 verification: all four scenarios passed with the T041 publication service.

### Implementation for User Story 3

- [X] T035 [US3] Extend the Alpha catalog models with Category, Listing, ListingRevision, ListingImage and Draft plus migrations/category validators in `backend/marketplace/kapo/models.py`; preserve immutable submitted revisions and nullable pointers; add explicit compatibility/data migrations for Alpha catalog rows without fabricating seller identity or moderation approval. Implement canonical fields and invariants from [data-model.md](data-model.md): `Category.id`, `Category.parent_id`, `Category.localized labels`, `Category.attribute_schema_version`, `Category.allowed fulfillment modes`; `Listing.id`, `Listing.seller_id`, `Listing.category_id`, `Listing.published_revision_id`, `Listing.pending_revision_id`, `Listing.version`, `Listing.visibility`, `Listing.inventory_state`, `Listing.active_hold_id`, `Listing.created_at`; `ListingRevision.id`, `ListingRevision.listing_id`, `ListingRevision.revision_number`, `ListingRevision.title/description`, `ListingRevision.price_cents`, `ListingRevision.condition`, `ListingRevision.location`, `ListingRevision.attributes`, `ListingRevision.fulfillment_options`, `ListingRevision.moderation_state`; `ListingImage.id`, `ListingImage.revision_id`, `ListingImage.original_ref`, `ListingImage.derivative_ref`, `ListingImage.mime`, `ListingImage.bytes`, `ListingImage.checksum`, `ListingImage.position`, `ListingImage.validation_state`; `Draft.listing_id`, `Draft.owner_id`, `Draft.draft_version`, `Draft.proposed content`, `Draft.confirmed_fields`, `Draft.updated_at`.
  - T035 verification: migrations, archived Alpha data, rollback and reapply, category cycle rejection, revision immutability, and cross-listing revision rejection passed on SQLite and isolated PostgreSQL. Alpha fixture and reputation tests also passed.
- [X] T036 [US3] Implement ModerationCase/Decision plus migrations and exact-revision rule/reviewer decisions in `backend/moderation/kapo/models/cases.py` and `backend/moderation/kapo/decisions.py`; uncertain/unavailable AI leaves content pending. Implement canonical fields and invariants from [data-model.md](data-model.md): `ModerationCase.content_type`, `ModerationCase.listing/revision ID`, `ModerationCase.content hash`, `ModerationCase.rule_version`, `ModerationCase.status`, `ModerationCase.created_at`; `Decision.case_id`, `Decision.version`, `Decision.outcome`, `Decision.reason_code/text`, `Decision.automated/staff actor`, `Decision.decided_at`.
  - T036 verification: 54 moderation, listing-contract, and event-contract checks passed, including provider outage, case replay, stale reviewer decisions, exact revision digest validation, and immutable history.
- [X] T037 [US3] Implement restricted uploads, byte/MIME checks, metadata stripping, safe derivatives and orphan cleanup in `backend/marketplace/kapo/media.py`; 10 JPEG/PNG/WebP images maximum, 10 MiB each, private originals, no arbitrary remote fetches.
  - T037 verification: three focused integration tests passed. Local object storage accepted the scoped signed PUT and rejected a mismatched MIME, altered bytes, and an anonymous GET for the original. Worker activation remains part of the supply profile.
- [X] T038 [US3] Implement draft CRUD/recovery/autosave and required/confirmed category fields in `backend/marketplace/kapo/drafts.py`; retain unsaved edits on version conflicts.
  - T038 verification: five focused integration checks passed, including draft recovery, stale-autosave protection, ownership, category rules, and renewed confirmation after a price or attribute changes.
- [X] T039 [US3] Implement scoped proposal-only vision/conversation/pricing tools in `backend/ai-search/kapo/listing_assistant.py`; show three strategies with asking/sold evidence and confidence, never publish automatically.
  - T039 verification: 21 assistant and provider-contract checks passed, including owner, draft revision and photo scope, provenance, and pricing confidence during provider outages.
- [ ] T040 [US3] Evaluate SK/EN vision/structured-output providers on fixtures and implement the selected configurable adapter in `backend/ai-search/kapo/providers/model.py`; record measured quality/cost/privacy in `spec-kit/docs/decisions/ai-provider.md`, retaining fake mode and closed live-data gates. Before selecting the adapter, record operator-approved SK/EN quality thresholds, the test provider and spending cap, and how to reject candidates for unsupported proposals, cost or data-handling terms. Keep any provider evaluation confined to synthetic fixtures.
  - T040 progress: synthetic SK/EN evaluation and deterministic fake mode are available. Live evaluation requires an operator-approved test provider and spending limit. See [provider evaluation](../../docs/decisions/ai-provider.md).
  - Status 2026-12-11 (partial): optional Ollama adapters exist in `backend/ai-search/kapo/providers/ollama.py`, but no operator-approved SK/EN thresholds, test provider or spending cap are recorded. Complete when those are recorded in `spec-kit/docs/decisions/ai-provider.md` and the selected adapter passes the synthetic vision cases without unsupported proposals.
- [X] T041 [US3] Implement confirmed submission, public/pending revision swap, rejection preservation, eligibility and withdrawal in `backend/marketplace/kapo/publication.py`; lock Listing consistently with future reservations and preserve existing sale snapshots.
  - T041 verification: 60 SQLite integration and contract checks passed. An isolated PostgreSQL schema passed migration rollback/reapply, explicit submission, approval and purchase eligibility. Tests also verified immutable approved content, replay handling and withdrawal with a pending payment hold.
- [X] T042 [US3] Bind draft/media/assist/submission/withdraw/owner-list and reviewer routes in `backend/marketplace/kapo/api/listings.py` and `backend/moderation/kapo/api/cases.py`; publish/consume exact-revision events idempotently.
  - T042 verification: 65 Python checks passed, including owner/reviewer API authorization, private previews, replay of both event directions, and catalog visibility on approval and withdrawal. The PostgreSQL catalog query passed in an isolated schema. Gateway and worker activation remain T045.
- [X] T043 [P] [US3] Extend the Alpha selling page with uploads, guided questions, draft editor/preview and explicit publication in `frontend/src/app/SellPage.tsx`; manual fallback preserves saved state and unknown attributes stay unconfirmed.
  - T043 verification: Node 24 lint and build passed. Chrome verified draft recovery and retention of local edits across a stale autosave.
- [X] T044 [P] [US3] Build permission-scoped reviewer queue and seller decision reasons/status in `frontend/src/features/moderation/ReviewQueue.tsx`; protect staff/private evidence.
  - T044 verification: Node 24 lint and build passed. Chrome verified exact-revision and rule-version submission, reason display, and denied reviewer access.
- [X] T045 [US3] Register supply routes/workers/profile and approved/rejected/pending seeds in `backend/gateway/kapo/routes/listings.py`, `infrastructure/compose/supply.yml` and `backend/marketplace/kapo/management/commands/seed_listings.py`.
  - T045 verification: the local Supply Compose profile started, both event workers processed fixture revisions, and the catalog served only the approved supply fixture and sanitized photo. The signed PUT and Gateway reviewer routes passed in the live Chrome journey.
- [X] T046 [US3] Implement verified-sale comparable ingestion and source versions in `backend/ai-search/kapo/pricing_evidence.py`; use labeled fixtures before Commerce and never treat asking prices as completed sales.
  - T046 verification: SQLite tests passed for stale and conflicting versions and completed-sale eligibility. The local PostgreSQL migration and synthetic seed passed. Chrome verified three strategies with both asking and verified-sale provenance.
- [X] T047 [US3] Validate seller/revision/unauthorized-media journeys in `tests/e2e/selling.spec.ts` and `spec-kit/docs/release-evidence/selling.md`; publication must evidence seller consent and moderation approval.
  - T047 verification: the live Chrome journey passed through the local Supply profile after fixing autosave comparison of reordered PostgreSQL JSON fields.
- [ ] T048 [US3] Run SC-004's 20 seller trials in `spec-kit/docs/release-evidence/seller-usability.md`; measure completion/time and fix observed blockers in `frontend/src/app/SellPage.tsx` before completion.
  - T048 progress: the local trial procedure is ready. The 20 timed seller sessions and observed usability fixes remain pending.

**Checkpoint**: Approved real inventory exists, revisions are safe, and manual publication works through review during AI outages.

## Phase 5: User Story 1 — Find real items through conversation (Priority: P1)

**Goal**: Bilingual discovery, verified facts, guest allowance and consent-aware recommendations (FR-004–010, FR-036).

**Independent Test**: Seed known listings and run SK/EN mouse/Logitech refinements, no-match/unknown-fact cases, quota boundaries and consent withdrawal without checkout/messaging.

### Tests for User Story 1

- [X] T049 [P] [US1] Define category/catalog/detail/favorite/search-session/turn/comparison contracts in `tests/contract/test_search.py`; enforce ownership, 429 and exact/alternative distinctions.
- [X] T050 [P] [US1] Create 100 labeled SK/EN searches and 40 multi-turn/injection cases in `tests/fixtures/search_cases.json` and `tests/integration/test_search_quality.py`; include missing facts/stale revisions.

### Implementation for User Story 1

- [X] T051 [US1] Implement SearchSession/SearchCriteria/ListingProjection/ListingEmbedding plus migrations in `backend/ai-search/kapo/models/search.py`; retain approved source versions and embedding model/dimensions. Implement canonical fields and invariants from [data-model.md](data-model.md): `SearchSession.id`, `SearchSession.owner_user_id`, `SearchSession.guest_session_hash`, `SearchSession.locale`, `SearchSession.criteria_version`, `SearchSession.active_listing_id`, `SearchSession.context`, `SearchSession.expires_at`; `SearchCriteria.session_id`, `SearchCriteria.version`, `SearchCriteria.category`, `SearchCriteria.price_min/max_cents`, `SearchCriteria.condition_set`, `SearchCriteria.color`, `SearchCriteria.brand`, `SearchCriteria.shipping/pickup`, `SearchCriteria.geography`, `SearchCriteria.validated_attributes`, `SearchCriteria.sort`; `ListingProjection.listing_id`, `ListingProjection.source_version`, `ListingProjection.approved_revision_id`, `ListingProjection.typed filters`, `ListingProjection.verified attributes`, `ListingProjection.eligible flag`, `ListingProjection.indexed_at`; `ListingEmbedding.listing_id`, `ListingEmbedding.revision_id`, `ListingEmbedding.model_version`, `ListingEmbedding.dimensions`, `ListingEmbedding.vector`.
- [X] T052 [US1] Implement RecommendationSignal/GuestUsage plus migrations in `backend/ai-search/kapo/models/usage.py`, and reconcile the existing Alpha Favorite in `backend/marketplace/kapo/models.py`; enforce durable quota/consent constraints; migrate Alpha owner references to durable cross-service actor IDs with account-isolation evidence in `tests/integration/test_favorites.py`. Implement canonical fields and invariants from [data-model.md](data-model.md): `Favorite.user_id`, `Favorite.listing_id`, `Favorite.created_at`; `RecommendationSignal.id`, `RecommendationSignal.user_id`, `RecommendationSignal.source_kind`, `RecommendationSignal.source_ref`, `RecommendationSignal.consent_version`, `RecommendationSignal.derived_at`, `RecommendationSignal.expires_at`; `GuestUsage.guest_hash`, `GuestUsage.window_start`, `GuestUsage.successful_turns`, `GuestUsage.pending_slots`, `GuestUsage.expires_at`.
- [X] T053 [US1] Implement indexing/rebuild/reconciliation, deterministic hard filters, full-text and exact pgvector ranking in `backend/ai-search/kapo/indexing.py` and `backend/ai-search/kapo/search.py`; old events cannot overwrite new facts.
- [X] T054 [US1] Implement validated multi-turn patching/field clearing, current-listing context/comparisons and clarification/timeout preservation in `backend/ai-search/kapo/conversations.py`; no invented listings or unrestricted actions.
- [X] T055 [US1] Implement signed guest identity, atomic quota reservations, abuse limits and global cost breaker in `backend/ai-search/kapo/limits.py`; defaults 10 guest successes/24h, 30 attempts/IP/hour, 100 account successes/day; failed calls release success quota only.
- [X] T056 [US1] Implement simple recommendations, current-consent checks/history clearing and withdrawal cleanup in `backend/ai-search/kapo/recommendations.py`; stale consent fails closed for conversation features, not current search. Implement the FR-010 boundary for both generation and use: exclude previously derived conversation signals after withdrawal, and give global disablement precedence. Preserve current-search refinement regardless of recommendation consent.
- [ ] T057 [US1] Bind category/catalog/detail/favorite/eligibility and search/turn/comparison routes in `backend/marketplace/kapo/api/catalog.py` and `backend/ai-search/kapo/api/search.py`; retain locale/cursors and authoritative action checks. For FR-005, record the approved view-counting rule in `spec-kit/docs/decisions/catalog-view-counting.md` before implementing views ordering. Define eligible view events, repeat and anonymous views, and tie-breaking. Verify the chosen rules in `tests/contract/test_search.py` and `tests/e2e/search.spec.ts` with fixture counts and ties.
  - Status 2026-12-11 (partial): routes are bound in `backend/marketplace/kapo/urls.py` and `backend/ai-search/kapo/urls.py`; the view-counting rule is recorded and daily views are stored (`ListingView`, `POST /api/v1/listings/{id}/views`). Remaining: the views sort ignores those counts for approved listings (spec DEF-001), tracked in T172.
- [ ] T058 [P] [US1] Extend the Alpha catalog and account-scoped Wishlist integration in `frontend/src/app/Wishlist.tsx` with catalog/categories/sorting/favorites, Quick View/full page and factual comparisons in `frontend/src/app/CatalogPage.tsx`; closing the modal restores catalog/context.
  - Status 2026-12-11 (partial): catalog, categories, account favorites, Quick View, full page and factual comparisons exist (`frontend/src/app/CatalogPage.tsx`, `frontend/src/features/search/ListingComparison.tsx`, `frontend/src/app/Wishlist.tsx`); the mocked Chrome navigation and catalog cases passed on 2026-12-11. Views ordering was fixed by T172 and the listing actions are covered by T155's new spec. Remaining: a browser case for factual comparisons (`frontend/src/features/search/ListingComparison.tsx`).
- [X] T059 [P] [US1] Build contextual AI panel, automatic results, labeled alternatives, save-search offer, quota prompt and retry in `frontend/src/features/search/SearchPanel.tsx`; viewing an offer never creates a monitor.
  - T059 verification 2026-12-11 (working tree): mocked Chrome e2e passed for the limit message and recovery (`tests/e2e/assistant-composer.spec.ts`), slow, empty, failed and timed-out requests with retry (`tests/e2e/motion.spec.ts`, uncommitted) and indexed results replaced by the model review (`tests/e2e/search-session.spec.ts`). Labeled alternatives were verified under T168; explicit save confirmation and the guest allowance passed in the live runs recorded in [search evidence](../../docs/release-evidence/search.md).
- [ ] T060 [US1] Connect identity consent/history and publication events to search in `backend/gateway/kapo/routes/search.py` and `frontend/src/features/search/SearchSessionProvider.tsx`; hide unavailable saved-search action until US5.
  - Status 2026-12-11 (partial): `backend/ai-search/kapo/management/commands/work_search.py` applies Identity consent events (`apply_consent_event`) and publication events update the projection; the save-search action is live. Remaining: the history-clear acknowledgement (T166) and the reconciliation pass (T167).
- [ ] T061 [US1] Validate SC-001/002/015 and concurrent guest limits in `tests/integration/test_search_acceptance.py`; record quality/consent/latency results in `spec-kit/docs/release-evidence/search.md`. Exercise generation and serving before opt-in, after withdrawal with previously derived signals and a lagging event consumer, and with global personalization disabled. Verify current-search refinement stays usable.
  - Status 2026-12-11 (partial): synthetic offline SC-001/SC-002 measurements and live guest-limit checks are recorded in [search evidence](../../docs/release-evidence/search.md). Remaining: an independent SK/EN holdout, the 100-user latency run and the SC-015 consent cases with a lagging consumer.
- [ ] T062 [US1] Exercise discovery, strict prices, no-results/context preservation, quota and AI-outage manual browsing in `tests/e2e/search.spec.ts`.
  - Status 2026-12-11 (unverified): `tests/e2e/search.spec.ts` covers approved-inventory discovery, strict budgets, outage preservation and the shared guest quota. It passed against the live Alpha on 2026-11-27 and was skipped on 2026-12-11 because no live stack ran. Complete when it passes against the :18080 test stack with `KAPO_E2E_LIVE_SEARCH=1` and the result is recorded in `spec-kit/docs/release-evidence/search.md`.
- [ ] T063 [US1] Run SC-003's 20-participant discovery study in `spec-kit/docs/release-evidence/search-usability.md`; record success/satisfaction and fix blockers in `frontend/src/features/search/SearchPanel.tsx`.

**Checkpoint**: First integrated AI-discovery demonstration works on real approved inventory; this is not the complete public MVP.

## Phase 6: User Story 4 — Protected multi-seller purchases (Priority: P1)

**Goal**: Safe checkout, shipping/pickup, disputes, commission and recoverable money movements (FR-018–025, FR-035).

**Independent Test**: Two sellers/concurrent buyers with fake providers exercise quote decline/reconfirmation, duplicate callbacks, bilateral pickup, inspection boundaries and timely disputes. Provider approval is separate launch evidence.

### Tests for User Story 4

- [ ] T064 [P] [US4] Define cart/quote/attempt/payment/order/shipping/pickup/dispute/finance, reservation/refund/eligibility and webhook contracts in `tests/contract/test_commerce.py`; cover actor isolation and forged signatures.
- [ ] T065 [P] [US4] Define real-PostgreSQL races for buyers, edits/reservations, expiry/unknown payments, changed quotes and dispute/transfer in `tests/integration/test_commerce_races.py`; assert no duplicate effect or one-sided handover.

### Implementation for User Story 4

- [ ] T066 [US4] Implement ReservationBatch/Reservation plus migrations in `backend/marketplace/kapo/models.py`; enforce one active hold, quote proof and safe transitions. Implement canonical fields and invariants from [data-model.md](data-model.md): `ReservationBatch.id`, `ReservationBatch.buyer_id`, `ReservationBatch.checkout_attempt_id`, `ReservationBatch.quote_hash`, `ReservationBatch.expires_at`, `ReservationBatch.state`; `Reservation.id`, `Reservation.batch_id`, `Reservation.listing_id`, `Reservation.revision_id`, `Reservation.agreed_price_cents`, `Reservation.offer_id`, `Reservation.state`, `Reservation.version`.
- [ ] T067 [US4] Implement Cart/CartItem, CheckoutQuote and CheckoutAttempt plus migrations in `backend/commerce/kapo/models/checkout.py`; preserve exact quote hashes/totals and stable retry identity. Implement canonical fields and invariants from [data-model.md](data-model.md): `Cart/CartItem.buyer_id`, `Cart/CartItem.version`, `Cart/CartItem.listing_id`, `Cart/CartItem.desired revision/offer`; `CheckoutQuote.id`, `CheckoutQuote.cart_version`, `CheckoutQuote.buyer_id`, `CheckoutQuote.version/hash`, `CheckoutQuote.item snapshots`, `CheckoutQuote.shipping quotes`, `CheckoutQuote.fee_policy_version`, `CheckoutQuote.total_cents`, `CheckoutQuote.expires_at`, `CheckoutQuote.confirmation_at`; `CheckoutAttempt.id`, `CheckoutAttempt.buyer_id`, `CheckoutAttempt.quote_id/hash`, `CheckoutAttempt.idempotency_key`, `CheckoutAttempt.reservation_batch_id`, `CheckoutAttempt.state`, `CheckoutAttempt.payment_id`, `CheckoutAttempt.recovery_status`.
  - Status 2026-12-11 (partial): the interim `Order` stores agreed terms and a `quote_hash` (`backend/commerce/kapo/models.py`). Cart, CartItem, CheckoutQuote and CheckoutAttempt are missing (spec Q-002).
  - Status 2026-12-11 (partial, US4 stage 1-2): `Cart`/`CartItem` and `CheckoutAttempt` exist (`backend/commerce/kapo/models.py`, migrations 0003-0004). The quote is computed on read in `backend/commerce/kapo/cart.py` and bound by a hash over cart version and priced lines; it is not stored as a separate CheckoutQuote row.
- [ ] T068 [US4] Implement Order/Suborder/OrderItem plus immutable snapshot migrations in `backend/commerce/kapo/models/orders.py`; derive aggregate state from seller/fulfillment suborders. Implement canonical fields and invariants from [data-model.md](data-model.md): `Order.id`, `Order.buyer_id`, `Order.checkout_attempt_id`, `Order.total_cents`, `Order.currency`, `Order.created_at`; `Suborder/OrderItem.seller/fulfillment grouping`, `Suborder/OrderItem.listing revision`, `Suborder/OrderItem.description`, `Suborder/OrderItem.agreed_price`, `Suborder/OrderItem.fee policy`, `Suborder/OrderItem.shipping allocation`, `Suborder/OrderItem.reservation_id`, `Suborder/OrderItem.fulfillment/dispute states`.
  - Status 2026-12-11 (partial): a single-item Order keeps immutable agreed terms; Suborder, OrderItem and multi-seller grouping are missing.
- [ ] T069 [US4] Implement Payment/Allocation/LedgerEntry plus migrations in `backend/commerce/kapo/models/ledger.py`; enforce balanced append-only postings and provider/operation uniqueness. Implement canonical fields and invariants from [data-model.md](data-model.md): `Payment.id`, `Payment.provider`, `Payment.provider_payment_id`, `Payment.operation_key`, `Payment.authorized/captured/refunded cents`, `Payment.state`; `Allocation.payment_id`, `Allocation.suborder_id/item_id`, `Allocation.item_value`, `Allocation.shipping`, `Allocation.disclosed_fee`, `Allocation.commission`, `Allocation.refundable/released balances`; `LedgerEntry.id`, `LedgerEntry.operation_id`, `LedgerEntry.account`, `LedgerEntry.debit_cents`, `LedgerEntry.credit_cents`, `LedgerEntry.currency`, `LedgerEntry.source_ref`, `LedgerEntry.created_at`.
  - Status 2026-12-11 (partial): a labeled fake payment (`FakePayment`, `backend/commerce/kapo/payments.py`) records charges and refunds by operation key. Allocation and ledger entries are missing.
- [ ] T070 [US4] Implement Shipment/PersonalPickup/Inspection/Dispute plus migrations in `backend/commerce/kapo/models/fulfillment.py`; preserve private evidence, role-bound confirmations and authoritative receipt/deadline. Implement canonical fields and invariants from [data-model.md](data-model.md): `Shipment.id`, `Shipment.suborder_id`, `Shipment.carrier`, `Shipment.service`, `Shipment.destination_ref`, `Shipment.label_ref`, `Shipment.tracking_ref`, `Shipment.raw_status`, `Shipment.mapping_version`, `Shipment.confirmed_delivery_at/evidence`; `PersonalPickup.id`, `PersonalPickup.suborder_id`, `PersonalPickup.buyer_confirmed_at`, `PersonalPickup.seller_confirmed_at`, `PersonalPickup.handover_confirmed_at`; `Inspection.id`, `Inspection.fulfillment_id`, `Inspection.confirmed_receipt_at`, `Inspection.deadline_at`, `Inspection.early_accepted_at`, `Inspection.state`; `Dispute.id`, `Dispute.suborder_id/item_ids`, `Dispute.kind`, `Dispute.opened_at`, `Dispute.evidence refs`, `Dispute.status`, `Dispute.decision`, `Dispute.reviewer`.
  - Status 2026-12-11 (partial): Shipment with registration and handover states exists; PersonalPickup, Inspection and Dispute are missing.
  - Status 2026-12-11 (stage 4): `Dispute` (reason, details, status, resolver, note) and inspection fields on `Order` exist (`backend/commerce/kapo/models.py`, migration 0005). PersonalPickup and evidence files are missing.
- [ ] T071 [US4] Implement Refund/TransferOperation/BankPayout plus migrations in `backend/commerce/kapo/models/transfers.py`; distinguish failed/unknown outcomes and bank payout from seller transfer. Implement canonical fields and invariants from [data-model.md](data-model.md): `Refund.id`, `Refund.affected allocations`, `Refund.reason`, `Refund.policy_version`, `Refund.amount_cents`, `Refund.provider_ref`, `Refund.operation_key`, `Refund.state`; `TransferOperation.id`, `TransferOperation.suborder/allocation IDs`, `TransferOperation.eligible_at`, `TransferOperation.amount_cents`, `TransferOperation.operation_key`, `TransferOperation.provider_transfer_ref`, `TransferOperation.state`; `BankPayout.id`, `BankPayout.provider_payout_ref`, `BankPayout.related transfers`, `BankPayout.status`, `BankPayout.bank_arrival_estimate`.
- [ ] T072 [US4] Implement atomic sorted-lock reservation/payment-hold/consume/release and withdrawal cancellation in `backend/marketplace/kapo/reservations.py`; no network call inside locks and no expiry release of unknown payments.
  - Status 2026-12-11 (partial): `backend/marketplace/kapo/reservations.py` holds one unit at seller acceptance (hold id = order id) and releases it on cancellation; `tests/integration/test_commerce_orders.py` proves a second acceptance gets 409. Batch reservations, payment holds and expiry are missing.
  - Status 2026-12-11 (partial, stage 2): paid checkout holds every item through the same reservation endpoint, one hold per order ID, in listing order, and releases them on a declined payment or a failed reservation (`backend/commerce/kapo/checkout.py`). Holds are taken one call at a time with compensation, not in one Marketplace transaction; expiry is missing.
- [x] T073 [US4] Implement versioned cart/quotes/reconfirmation in `backend/commerce/kapo/quotes.py`; missing items propose recalculated shipping/fee totals, decline initiates no payment and later changes invalidate prior consent.
  - Done 2026-12-11: `backend/commerce/kapo/cart.py` (instead of quotes.py). Every cart change bumps the version; sold, removed or repriced items give new totals and a new hash; checkout with an old hash is refused with the new quote and starts no payment. Verified by `tests/integration/test_commerce_orders.py::test_cart_groups_sellers_and_any_change_needs_a_new_confirmation` and `::test_paid_checkout_holds_charges_once_and_refunds_a_declined_order`.
- [ ] T074 [US4] Implement durable checkout saga/reconciliation in `backend/commerce/kapo/checkout.py`; payment hold precedes provider creation, confirmed outcomes consume/release, unknown outcomes retain keys/holds and prevent premature fulfillment.
  - Status 2026-12-11 (partial, stage 2): `backend/commerce/kapo/checkout.py` holds before charging, keeps holds on an unknown outcome and settles it by lookup (`reconcile()` in `work_commerce`), creates one order per item and replays by key. Suborders, expiry and real-provider waiting rules are missing.
- [ ] T075 [US4] Implement fake and Stripe test-mode payment/refund/transfer adapters and verified webhook ingestion in `backend/commerce/kapo/providers/payments.py`; enforce seller/category capabilities and separate charge/transfer/bank payout without enabling live mode.
  - Status 2026-12-11 (partial): fake provider only (`backend/commerce/kapo/payments.py`, `COMMERCE_FAKE_PAYMENTS`, local/test profiles only). Stripe test mode and webhooks are missing and need the product owner's test keys.
- [ ] T076 [US4] Implement allocation, commission, full/partial refunds, reversals and compensating ledger entries in `backend/commerce/kapo/accounting.py` against [data-model.md Commerce invariants](data-model.md#commerce-invariants-and-state-transitions), including its worked commission example and production-policy gate; resolve `Allocation.commission`, `Allocation.refundable/released balances`, `Refund.amount_cents` and `LedgerEntry.debit_cents`/`LedgerEntry.credit_cents` to their entity definitions in [data-model.md](data-model.md).
- [ ] T077 [US4] Implement normalized shipping quotes/labels/tracking and versioned receipt evidence in `backend/commerce/kapo/shipping.py`; collection-ready, partial or uncertain delivery never starts an unverified timer.
  - Status 2026-12-11 (partial): rate card, delivery points, labels and 30-minute status polling exist (`backend/commerce/kapo/rates.py`, `points.py`, `orders.py`). Receipt evidence starts nothing because inspection does not exist.
- [ ] T078 [P] [US4] Implement Packeta adapter/recorded fixtures in `backend/commerce/kapo/providers/packeta.py`; approved-account/test-sender integration only, no assumed sandbox or default production call.
  - Status 2026-12-11 (partial): `backend/commerce/kapo/carriers/packeta.py` is implemented with a simulated counterpart; no Packeta account or credentials have been verified with `check_carriers`.
- [ ] T079 [P] [US4] Implement Slovenská pošta submission/label and separate tracking adapter in `backend/commerce/kapo/providers/posta.py`; isolate test credentials and reject submission status as receipt proof.
  - Status 2026-12-11 (missing): not implemented. GLS Slovakia was built instead (`backend/commerce/kapo/carriers/gls.py`, test host `api.test.mygls.sk`). Decide under T173 whether GLS replaces this task.
  - Decision 2026-12-11: withdrawn. The product owner approved GLS Slovakia instead of Slovenská pošta (Q-003, [MVP scope decisions](../../docs/decisions/mvp-scope-2026-12.md)); GLS is tracked under T077/T090.
- [ ] T080 [US4] Implement bilateral pickup, inspection clock and separate early acceptance in `backend/commerce/kapo/inspection.py`; second authenticated confirmation starts once, duplicates cannot reset it and unresolved disputes still block release.
  - Status 2026-12-11 (partial, stage 4): `backend/commerce/kapo/inspection.py` starts the 24-hour window once at the buyer's confirmed receipt (only after the parcel left the seller), and early acceptance is a separate step. Carrier delivery codes start nothing until validated (T077); bilateral pickup is missing.
- [ ] T081 [US4] Implement persisted dispute intake/evidence/reviewer resolution and transfer blocking in `backend/commerce/kapo/disputes.py`; serialize suborder state, acknowledge only persisted intake and retain later card disputes separately.
  - Status 2026-12-11 (partial, stage 4): one persisted dispute per order, opened before the deadline (only "not received" before receipt), blocks the transfer; staff with `ops.disputes.*` resolve it with a written note, and a refund outcome refunds in full. Evidence uploads and card-dispute records are missing.
- [ ] T082 [US4] Implement transfer scheduler, serialized eligibility checks and ambiguous-operation reconciliation in `backend/commerce/kapo/transfers.py`; recheck disputes/capabilities, never retry unknown results under new keys, release only undisputed eligible allocations.
  - Status 2026-12-11 (partial, stage 4): `release_payouts()` (run by `work_commerce`) transfers item price minus the 3% commission once per order through the fake adapter, after expiry or early acceptance, with no open or refunded dispute. Real provider capabilities and ambiguous-result reconciliation are missing.
- [ ] T083 [US4] Bind Commerce public/internal/operations routes and participant-specific serialization in `backend/commerce/kapo/api.py`; Include the manual-offer integration boundary for US6. Implement review eligibility only after the T157 review-unit decision is recorded. Other Commerce routes can proceed independently.
  - Status 2026-12-11 (partial): interim participant routes exist in `backend/commerce/kapo/urls.py` (checkout view, quote, orders, decision, cancel, shipment, label). Cart, payment, dispute, finance and operations routes are missing.
  - Status 2026-12-11 (stage 1-2): cart (`/api/v1/cart`, `/cart/items/{id}`, `/cart/items/{id}/delivery`) and checkout attempt (`/api/v1/checkout/attempts`, `/{id}`) routes are mounted in Commerce and allowlisted in the gateway.
- [ ] T084 [P] [US4] Build multi-seller cart, quote reconfirmation, fulfillment selection and explicit provider payment in `frontend/src/features/checkout/CheckoutPage.tsx`; show total first and keep assistant collapsed.
  - Status 2026-12-11 (partial): `frontend/src/features/orders/CheckoutPage.tsx` shows single-item terms, the delivery choice and the total before the request is sent. No cart, quote reconfirmation or payment.
  - Status 2026-12-11 (partial, stage 3): `frontend/src/features/orders/CartPage.tsx` at `/cart` groups items by seller, takes delivery per item and one recipient, shows the changed total after TERMS_CHANGED and pays once per confirmed quote with the labeled test payment; "Add to cart" is on the listing page. Covered by `tests/e2e/cart.spec.ts`. Inspection, dispute and payment-unknown views remain.
- [ ] T085 [P] [US4] Build independent suborder tracking, pickup confirmation, inspection, dispute and seller-transfer views in `frontend/src/features/orders/OrderPage.tsx`; distinguish early acceptance and bank payout.
  - Status 2026-12-11 (partial): `frontend/src/features/orders/OrdersPages.tsx` and `OrderParts.tsx` show order, shipment and handover state. Pickup, inspection, dispute and transfer views are missing.
  - Status 2026-12-11 (partial, stage 4): `frontend/src/features/orders/ProtectionPanel.tsx` on the order page shows receipt, the inspection deadline, early acceptance, the dispute form and status, refunds and the seller transfer (bank payout named as a separate step). Covered by `tests/e2e/protection.spec.ts`. Pickup confirmation is missing.
- [ ] T086 [P] [US4] Build permission-separated dispute/refund operations in `frontend/src/features/operations/DisputeConsole.tsx`; reviewed resolution and finance authorization remain explicit.
  - Status 2026-12-11 (partial, stage 4): `frontend/src/features/operations/DisputeConsole.tsx` at `/operations/disputes` lists open disputes and needs a written reason for each resolution; the server checks `ops.disputes.resolve`. Refunds and resolution share one permission; a separate finance authorization is missing.
- [ ] T087 [US4] Wire Commerce routes/workers/profile and order/inspection notices in `backend/gateway/kapo/routes/commerce.py`, `infrastructure/compose/commerce.yml` and `backend/notifications/kapo/templates/orders.json`; connect US3 comparables to completed-item facts.
  - Status 2026-12-11 (partial): gateway routes in `backend/gateway/kapo/routes/commerce.py`, Compose overlay `infrastructure/compose/orders.yml`, order notices delivered as Messaging cards. `backend/notifications/kapo/templates/orders.json` and the comparables link are missing.
- [ ] T088 [US4] Implement capability-gated live checkout in `backend/commerce/kapo/release_gates.py` and record provider/category/pickup/holding/fee/refund requirements in `spec-kit/docs/release-evidence/payments.md`; absent evidence keeps it disabled.
- [ ] T089 [US4] Validate SC-007/008/013/014, forged/replayed/out-of-order callbacks, partial refunds, unknown outcomes and deadline/pickup boundaries in `tests/integration/test_commerce_acceptance.py`; prove balance reconciliation/no stale consent charges.
- [ ] T090 [US4] Validate isolated Stripe test mode and recorded/carrier-test-environment mechanics in `tests/integration/test_provider_contracts.py`; record unsupported or untested cases honestly in `spec-kit/docs/release-evidence/carriers.md`.
- [ ] T091 [US4] Run shipping/pickup/dispute/unknown-payment E2E and AI-outage checkout in `tests/e2e/commerce.spec.ts`; collect `spec-kit/docs/release-evidence/commerce.md`.
- [ ] T092 [US4] Run SC-006's 20 buyer trials and record time/completion in `spec-kit/docs/release-evidence/checkout-usability.md`; fix blockers in `frontend/src/features/checkout/CheckoutPage.tsx`.
- [ ] T093 [US4] Complete worked full/partial cancellation/refund policies and carrier mappings in `spec-kit/docs/decisions/commerce-policy.md`; obtain product-owner/provider/legal/accounting evidence when available, keep pending reviews explicit and real capability off.

**Checkpoint**: Commerce works in fake/test modes. External approval tasks stay open until evidence exists; writing a template is not approval.

## Phase 7: User Story 5 — Saved-search alerts (Priority: P2)

**Goal**: Explicit monitors and hard-filtered, deduplicated, preference-respecting notifications (FR-011–012, FR-028).

**Independent Test**: Save €300 ceiling, publish €350 and matching items, replay events, pause/delete sources and delay sends; verify in-app/Mailpit outcomes and reconciliation.

### Tests for User Story 5

- [ ] T094 [P] [US5] Define saved-search/notification/preference contracts in `tests/contract/test_saved_searches.py`; require confirmed creation and versioned edits.
  - Status 2026-12-11 (missing): no saved-search contract test file exists; only the `saved_search.matched` event schema is checked in `tests/contract/test_event_catalog.py`. Complete when confirmed creation, versioned edits and owner isolation have passing contract cases.
- [ ] T095 [P] [US5] Define hard-filter, duplicate-user/listing, paused/deleted-source, stale-listing and missed-event cases in `tests/integration/test_monitoring.py`.
  - Status 2026-12-11 (partial): `tests/integration/test_monitoring.py` (2 tests, passed 2026-12-11) covers confirmation, the strict price ceiling, deduplication and pause. Remaining: deleted source, stale listing and missed-event cases.

### Implementation for User Story 5

- [X] T096 [US5] Implement SavedSearch/MatchCandidate plus migrations in `backend/ai-search/kapo/models/monitoring.py`; retain source versions and terminal deletion. Implement canonical fields and invariants from [data-model.md](data-model.md): `SavedSearch.id`, `SavedSearch.user_id`, `SavedSearch.criteria_snapshot`, `SavedSearch.version`, `SavedSearch.state`, `SavedSearch.created_at`, `SavedSearch.last_reconciled_at`; `MatchCandidate.saved_search_id`, `MatchCandidate.saved_search_version`, `MatchCandidate.listing_id`, `MatchCandidate.listing_version`, `MatchCandidate.score`, `MatchCandidate.evidence`, `MatchCandidate.state`.
  - T096 verification. The PostgreSQL migration and the SQLite monitoring probe passed. Duplicate publication and terminal deletion were exercised.
- [ ] T097 [US5] Implement publication-driven hard-filter/semantic matching and reconciliation in `backend/ai-search/kapo/monitoring.py`; no LLM call per listing/search pair or indiscriminate historical catalog alerts.
  - Status 2026-12-11 (partial): publication-driven hard-filter matching runs in `backend/ai-search/kapo/monitoring.py` and the `ai-search-worker`. Remaining: semantic matching and reconciliation of missed events, proven by the cases added under T095.
- [X] T098 [US5] Bind monitor CRUD/pause/resume/delete and current delivery-eligibility authority in `backend/ai-search/kapo/api/monitoring.py`; invalidate stale queued candidates.
  - T098 verification. The implementation lives in `backend/ai-search/kapo/monitor_api.py`. The SQLite probe covered owner isolation and superseded candidates. The live browser test covered confirmation, idempotent create, listing, pause and deletion.
- [ ] T099 [US5] Implement user/listing deduplication, any-active-source/current-listing/preference rechecks and inbox routes in `backend/notifications/kapo/matches.py` and `backend/notifications/kapo/api.py`; essential notices remain enabled.
  - Status 2026-12-11 (partial): `backend/notifications/kapo/matches.py` deduplicates per user and listing (`saved_match:{user}:{listing}`), rechecks eligibility through `internal/v1/ai/match-eligibility` and delivers to the KAPO chat; `GET /api/v1/notifications` exists. Remaining: PostgreSQL evidence for the any-active-source and preference rechecks (the Mailpit case in `tests/integration/test_notification_delivery.py` was skipped without the stack).
- [ ] T100 [P] [US5] Build explicit save confirmation and My Searches edit/pause/delete in `frontend/src/features/searches/MySearchesPage.tsx`; activate US1 save offer only through confirmed creation.
  - Status 2026-12-11 (partial): `frontend/src/features/searches/SaveSearchButton.tsx` and `MySearchesPage.tsx` implement explicit save, pause and resume, edit and delete. The 2026-11-27 live run covered confirmation, create replay and pause. Remaining: browser evidence for edit and delete.
- [ ] T101 [P] [US5] Build private inbox/read/email preferences in `frontend/src/features/notifications/NotificationInbox.tsx`; failed email never erases in-app notice.
  - Status 2026-12-11 (partial): there is no inbox page; in-app match notices appear in the pinned KAPO chat (spec OBS-002) and the email preference is set from My Searches (`frontend/src/features/searches/notificationPreference.ts`). Remaining: confirm the KAPO chat as the inbox under T174 or build the inbox, and show that a failed email keeps the in-app notice.
- [ ] T102 [US5] Register monitoring consumers, lag/reconciliation metrics and SK/EN alerts in `backend/ai-search/kapo/workers/monitoring.py` and `backend/notifications/kapo/templates/searches.json`.
  - Status 2026-12-11 (partial): `notifications-search-worker` and `ai-search-worker` run in Compose. `backend/notifications/kapo/templates/searches.json` does not exist and no lag or reconciliation metrics are exported. Remaining: localized alert templates and the metrics.
- [ ] T103 [US5] Validate SC-005's 100 labeled match cases in `tests/integration/test_alert_acceptance.py`; record hard-filter correctness, 95% under five minutes and under 5% irrelevant alerts in `spec-kit/docs/release-evidence/alerts.md`.
- [ ] T104 [US5] Run monitor/inbox/preference E2E in `tests/e2e/saved-searches.spec.ts`; exercise ambiguous SMTP submission and document provider reconciliation in `spec-kit/docs/runbooks/email-delivery.md`.
  - Status 2026-12-11 (partial): `tests/e2e/saved-searches.spec.ts` exists (live; passed 2026-11-27, skipped 2026-12-11). The ambiguous-SMTP case and `spec-kit/docs/runbooks/email-delivery.md` are missing.

**Checkpoint**: Monitoring respects hard constraints and explicit consent; ambiguous email is not blindly resent.

## Phase 8: User Story 6 — Messaging, offers and Workspace (Priority: P2)

**Goal**: Durable private chat, requested assistance, human agreements and personal activity management (FR-016–017, FR-029, FR-034).

**Independent Test**: Seed participants/activity, reconnect/retry chat, preview translation, accept/counter offers, inspect isolated Workspace and complete separately confirmed US4 payment.

### Tests for User Story 6

- [ ] T105 [P] [US6] Define message/history/read/assist/offer/checkout-terms and WebSocket subscription/replay contracts in `tests/contract/test_messaging.py`.
- [ ] T106 [P] [US6] Define duplicate send/reconnect/read-cursor/stale-offer/listing-review races in `tests/integration/test_messaging.py`.

### Implementation for User Story 6

- [ ] T107 [US6] Implement Conversation/Message/ReadCursor/Offer plus migrations in `backend/messaging/kapo/models.py`; enforce participant and sequence constraints and explicit acceptance evidence. Implement canonical fields and invariants from [data-model.md](data-model.md): `Conversation.id`, `Conversation.listing_id`, `Conversation.buyer_id`, `Conversation.seller_id`, `Conversation.created_at`; `Message.id`, `Message.conversation_id`, `Message.sender_id`, `Message.client_message_id`, `Message.sequence`, `Message.original_text`, `Message.translation metadata`, `Message.created_at`; `ReadCursor.conversation_id`, `ReadCursor.user_id`, `ReadCursor.last_read_sequence`; `Offer.id`, `Offer.conversation_id`, `Offer.listing_id`, `Offer.listing_revision_id`, `Offer.buyer_id`, `Offer.seller_id`, `Offer.proposed_by`, `Offer.price_cents`, `Offer.version`, `Offer.status`, `Offer.expires_at`, `Offer.both party acceptance evidence`.
  - Status 2026-12-11 (partial): Conversation, Message and read cursors exist in `backend/messaging/kapo/models.py` (migrations 0001–0002). Offer is missing.
- [X] T108 [US6] Implement persisted-before-ack messaging/history/read and authorized Channels replay in `backend/messaging/kapo/messages.py` and `backend/messaging/kapo/consumers.py`; Redis loss cannot erase acknowledged messages.
  - Status 2026-12-11 (partial): persisted-before-ack sending with `client_id` replay, history pages and delivered/read states exist (`backend/messaging/kapo/api.py`; `tests/integration/test_messaging_chat.py` passed 2026-12-11). There is no Channels consumer; clients poll (spec Q-004).
  - Decision 2026-12-11: polling is accepted for the MVP (Q-004, [MVP scope decisions](../../docs/decisions/mvp-scope-2026-12.md)). Marked complete on the 2026-12-11 evidence above (`tests/integration/test_messaging_chat.py` passed); the Channels consumer is deferred until T145 shows a need.
- [ ] T109 [US6] Implement manual offer/counteroffer/accept/reject/withdraw/expiry/terms in `backend/messaging/kapo/offers.py`; require both parties' exact agreement, reject pending review, never reserve/pay automatically.
- [ ] T110 [US6] Implement requested writing/consented SK–EN translation in `backend/messaging/kapo/assistance.py`; return preview only, no automatic send or R2 bargaining-limit fields.
- [ ] T111 [US6] Bind messaging/offer/internal-terms routes in `backend/messaging/kapo/api.py`; enforce actors and emit minimal participant-only events.
  - Status 2026-12-11 (partial): message, read, attachment and internal system-inbox routes exist in `backend/messaging/kapo/urls.py`; offer and internal-terms routes are missing.
- [ ] T112 [P] [US6] Build messaging/read/reconnect, translation preview and manual offers in `frontend/src/features/messaging/MessengerPage.tsx`; preserve separate checkout confirmation.
  - Status 2026-12-11 (partial): `frontend/src/features/messaging/MessagesPage.tsx` covers chats, read state, attachments, stickers and polling reconnect. Translation preview and manual offers are missing.
- [ ] T113 [P] [US6] Build real private listings/orders/sales/searches/messages/finance Workspace in `frontend/src/features/workspace/WorkspacePage.tsx`; hide R2 actions and use available APIs. Expose seller-owned withdrawal using the existing Marketplace command and status endpoints in `backend/marketplace/kapo/urls.py`, with the current listing version and reason. Show cancellation pending while a payment hold is unresolved and show withdrawn after completion. Preserve existing order terms (FR-015, T041/T042/T072).
  - Status 2026-12-11 (partial): seller withdrawal and a view dashboard exist in `frontend/src/app/MyListingsPage.tsx`; purchases are at `/purchases`. Remaining: one Workspace with sales, saved searches, messages and financial summaries (spec DEF-003).
- [ ] T114 [US6] Connect buyer-bound accepted offer versions to quote/reservation proof in `backend/commerce/kapo/offer_terms.py` and `backend/marketplace/kapo/offer_validation.py`; reject stale revisions/forged discounts and reconfirm changed quotes.
- [X] T115 [US6] Register HTTP/WebSocket routes and worker profile in `backend/gateway/kapo/routes/messaging.py` and `infrastructure/compose/messaging.yml`; enforce origins/participants.
  - Status 2026-12-11 (partial): Messaging routes are allowlisted in `backend/gateway/kapo/routes/commerce.py` and the service runs from `infrastructure/compose/orders.yml`. WebSocket routes and `infrastructure/compose/messaging.yml` do not exist (spec Q-004).
  - Decision 2026-12-11: WebSocket routes are deferred (Q-004, [MVP scope decisions](../../docs/decisions/mvp-scope-2026-12.md)); HTTP routes in `backend/gateway/kapo/routes/commerce.py` and `infrastructure/compose/orders.yml` satisfy the MVP; `tests/unit/test_gateway.py` (passed 2026-12-11) checks that the routes are allowlisted and authenticated.
- [ ] T116 [US6] Validate offer checkout and edit/acceptance/payment races in `tests/integration/test_offer_checkout.py`; changed terms never silently become a new agreement.
- [ ] T117 [US6] Run messaging/Workspace isolation and AI-outage manual chat/checkout in `tests/e2e/workspace.spec.ts`; ensure no nonfunctional Auction/negotiation UI. Verify owner withdrawal in Workspace, denial for another account, removal from public results, and the pending cancellation state during an unresolved payment hold. Confirm existing order terms stay intact (FR-015).
- [ ] T118 [US6] Record replay/translation/offer evidence in `spec-kit/docs/release-evidence/messaging.md` and reconnect procedures in `spec-kit/docs/runbooks/messaging.md`.

**Checkpoint**: Human communication/agreements and real Workspace activity work; payment always remains a separate buyer action.

## Phase 9: User Story 7 — Reputation, moderation and appeals (Priority: P2)

**Goal**: Verified reviews, honest trust labels and human disputed-content review (FR-003, FR-026–027).

**Independent Test**: Completed transaction fixtures permit one review per party, reject fraud, support exact-revision appeals and audit restricted reviewer actions.

### Tests for User Story 7

- [ ] T119 [P] [US7] Define review/dispute/profile-verification/appeal/restriction/reviewer contracts in `tests/contract/test_trust.py`.
- [ ] T120 [P] [US7] Define duplicate reviews, unauthorized reviewers, stale appeals, restrictions and moderation-outage cases in `tests/integration/test_trust.py`.

### Implementation for User Story 7

- [ ] T121 [US7] Implement Review/ReviewDispute plus migrations in `backend/marketplace/kapo/models.py` and Appeal in `backend/moderation/kapo/models/appeals.py`; preserve completed-transaction checks and reviewer access. Implement canonical fields and invariants from [data-model.md](data-model.md): `Review.id`, `Review.transaction_item_id`, `Review.author_id`, `Review.recipient_id`, `Review.rating`, `Review.text`, `Review.status`, `Review.created_at`; `ReviewDispute.id`, `ReviewDispute.review_id`, `ReviewDispute.requester`, `ReviewDispute.reason`, `ReviewDispute.status`, `ReviewDispute.reviewer`, `ReviewDispute.outcome`; `Appeal.case_id`, `Appeal.appellant_id`, `Appeal.grounds`, `Appeal.status`, `Appeal.reviewer`, `Appeal.decision_ref`.
- [ ] T122 [US7] Implement review eligibility/disputes/sale counters in `backend/marketplace/kapo/reputation.py`; verify Commerce parties, deduplicate completion events and exclude unverified off-platform deals.
- [ ] T123 [US7] Implement appeal review/superseding exact-revision decisions and rule explanations in `backend/moderation/kapo/appeals.py`; stale decisions cannot approve another revision.
- [ ] T124 [US7] Implement authorized profile verification review and scoped restrictions in `backend/identity/kapo/verification.py`; distinguish identity evidence from payment-method checks.
- [ ] T125 [US7] Bind public review/profile and private dispute/appeal/staff routes in `backend/marketplace/kapo/api/reputation.py`, `backend/moderation/kapo/api/appeals.py` and `backend/identity/kapo/api/verification.py`.
- [ ] T126 [P] [US7] Build seller trust/verified reviews/inaccurate-review disputes in `frontend/src/features/reputation/SellerProfile.tsx`; show registration/sales history without private evidence.
- [ ] T127 [P] [US7] Build owner appeal/status and restricted appeal/review-dispute/verification controls in `frontend/src/features/moderation/AppealsPage.tsx`; require reasons and preserve history.
- [ ] T128 [US7] Validate trust/appeal/verification journeys in `tests/e2e/trust.spec.ts`; record fraud prevention/audit/policy evidence in `spec-kit/docs/release-evidence/trust.md`.

**Checkpoint**: Reviews are grounded in transactions and human appeal/verification operations are usable.

## Phase 10: User Story 8 — Accessible responsive KAPO (Priority: P2)

**Goal**: Complete SK/EN warm dark/light, catalog-first layouts and unobtrusive animated capybara (FR-004, FR-030–031).

**Independent Test**: All primary screens at 1440/1280/1024/768/390 widths, both themes/languages, keyboard/screen reader and reduced motion; no required action is obscured.

### Tests for User Story 8

- [ ] T129 [P] [US8] Define viewport/theme/SK–EN navigation cases in `tests/e2e/responsive.spec.ts`; include Quick View focus restoration and Workspace cards.
- [ ] T130 [P] [US8] Define axe plus explicit keyboard/dialog/reduced-motion/static-fallback/checkout-obstruction cases in `tests/e2e/accessibility.spec.ts`.

### Implementation for User Story 8

- [ ] T131 [US8] Consolidate approved typography/color/spacing/radius/motion variants in `frontend/src/styles/tokens.css` and `spec-kit/docs/design/foundations.md`; preserve Figma handoff inventory without creating an unsolicited remote file.
- [ ] T132 [US8] Finalize desktop sidebar/catalog/right AI and mobile catalog/bottom-nav/full-screen chat in `frontend/src/app/AppShell.tsx` and `frontend/src/features/search/SearchPanel.tsx`; deprioritize introductory banner after first search.
- [ ] T133 [US8] Finalize responsive Workspace cards/tables, modal focus/keyboard and validation announcements in `frontend/src/features/workspace/WorkspacePage.tsx` and `frontend/src/components/primitives.tsx`.
- [ ] T134 [US8] Produce or obtain consistent licensed 3D capybara animations/static/low-motion assets in `frontend/public/mascot/manifest.json`; record provenance/license/pipeline in `spec-kit/docs/design/mascot-assets.md`; an unlicensed placeholder is not completion.
- [ ] T135 [US8] Implement idle/thinking/searching/happy/alert/helper rendering and static/reduced-motion fallback in `frontend/src/components/KapoMascot.tsx`; floating mobile entry and checkout assistant cannot block controls.
  - Status 2026-12-11 (partial): only static capybara art exists (`frontend/src/app/HomeChrome.tsx`, `frontend/src/app/alpha.css`); no state animations or reduced-motion variants.
- [ ] T136 [US8] Complete audited SK/EN strings, light-theme contrast and locale/theme persistence in `frontend/src/locales/sk.json`, `frontend/src/locales/en.json` and `tests/unit/localization.test.ts`; official taglines require product review.
- [ ] T137 [US8] Execute SC-009 viewport/theme/motion/screen-reader checks, fix barriers in `frontend/src/styles/responsive.css`, and record `spec-kit/docs/release-evidence/accessibility.md`.
- [ ] T138 [US8] Validate mascot loading/failure/performance and unobstructed journeys in `tests/e2e/mascot.spec.ts`; record license/name/domain/trademark/localization review status in `spec-kit/docs/release-evidence/brand.md`.

**Checkpoint**: Responsive/accessible visuals and licensed mascot states work; outstanding brand reviews remain release gates.

## Phase 11: Polish & Cross-Cutting Concerns

**Purpose**: Full approved MVP validation, recovery and launch evidence; no R2 work.

- [ ] T139 [P] Implement privacy-safe latency/error/lag/DLQ/email-unknown/AI-spend/payment/dispute/transfer dashboards and alerts in `infrastructure/deployment/observability.yml`.
- [ ] T140 [P] Implement reviewed per-class retention/legal holds/verified deletion in `packages/service-support/kapo_support/retention.py`; separate synthetic defaults from production and document consent restore safety in `spec-kit/docs/runbooks/privacy.md`.
- [ ] T141 Implement encrypted backups/restoration/reconciliation-only startup in `scripts/dev/restore.ps1` and `tests/recovery/test_restore.py`; prove RTO 4h/RPO 15m without losing acknowledged financial effects or reviving withdrawn consent.
- [ ] T142 Implement staged container deployment, expand/migrate/contract checks, rollback and smoke in `.github/workflows/deploy.yml` and `infrastructure/deployment/release.ps1`; authoring does not itself execute production deployment.
- [ ] T143 Run authorization/session/CSRF/upload/webhook/injection/key-isolation/dependency security checks in `tests/integration/test_security_acceptance.py`; record remediation in `spec-kit/docs/release-evidence/security.md`.
- [ ] T144 Run independent AI/Kafka/Redis/SMTP outage, DLQ replay and ambiguous-provider drills in `tests/recovery/test_dependency_failures.py`; prove SC-011 and reconciliation without duplicate money movements.
- [ ] T145 Seed 10,000 listings/1,000 monitors and measure 100-user latency, alert timing, errors and AI cost in `tests/load/beta.js`; record results/tuning in `spec-kit/docs/release-evidence/performance.md`.
- [ ] T146 Implement evidence-aware startup/capability checks and staging release-gates in `scripts/test/release-gates.ps1` and `spec-kit/docs/release-evidence/index.json`; missing/rejected/expired reviews cannot be auto-approved.
- [ ] T147 Complete provider/category/pickup/refund/tax/liability/carrier approvals with the product owner in `spec-kit/docs/release-evidence/commercial-approvals.md`; record qualified conclusions, never invent approvals or weaken protection silently.
- [ ] T148 Complete reviewed prohibited-items/privacy/retention and production Google/email evidence in `spec-kit/docs/release-evidence/production-policies.md`; include SPF/DKIM/DMARC and ambiguous-email reconciliation, block unsupported guarantees.
- [ ] T149 Complete hosting/model/budget/limits/support/availability and licensed brand/asset evidence in `spec-kit/docs/release-evidence/operations.md`; distinguish provisional test defaults from approved beta settings.
- [ ] T150 Verify the full Compose profile and localhost:8080 visual walkthrough, then run all quickstart suites in appropriate fake/sandbox/staging modes using `scripts/test/check.ps1` and reconcile SC-001–015 in `spec-kit/docs/release-evidence/acceptance.md`; absent external evidence is blocked, not passed.
- [ ] T151 Update actual bootstrap/seed/test/provider/recovery instructions in `README.md`, `spec-kit/docs/runbooks/operations.md` and `spec-kit/specs/001-kapo-marketplace/quickstart.md`; remove future-command wording only with execution evidence.
- [ ] T152 Validate FR-001–036 and every endpoint/event against implementation/acceptance evidence in `tests/contract/test_requirement_coverage.py` and `packages/contracts/fixtures/coverage.json`; fix generated-schema drift.
- [ ] T153 Prepare limited Slovak beta readiness in `spec-kit/docs/release-evidence/beta-readiness.md`; mark ready only after every story/gate passes, without treating task generation as permission to deploy or activate money movements.

## Dependencies & Execution Order

### Phase Dependencies

Default single-developer order: T001–T008 → T009–T020 → US2 T021–T032 → US3 T033–T048 → US1 T049–T063 → US4 T064–T093 → US5 T094–T104 → US6 T105–T118 → US7 T119–T128 → US8 T129–T138 → T139–T153. Complete related test evidence before marking each checkpoint.

US1 can start with defined interfaces and local fixtures while T040 provider evaluation and T048 seller trials remain open. T049 and T050 can run in parallel after T011 and the established seller/catalog contracts (T033 and T042). T051 and T052 require the shared database/identity foundations (T009/T012/T022/T026) and the Marketplace listing and category model from T035. T053 requires T051 and the approved-revision lifecycle and published event contracts in T041/T042. Use the T045 local supply profile when verifying real event application and replay. A validated T040 provider is needed for its provider checkpoint, and T048 evidence is needed for SC-004.

T014 and T020 use a stubbed Identity resolver. The production resolver lands in T024/T027 and is connected and verified in T030/T031. Start T157’s review-unit decision before the review eligibility portion of T083 and carry its acceptance work into US7 after T121–T122. The Phase 12 IDs track convergence work and are scheduled alongside the affected tasks where their descriptions specify a dependency.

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
| US1 tests | T049 + T050 | T011, T033 and T042; contract tests vs labeled dataset |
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
| FR-001, FR-002, FR-003 | T014, T020, T021–T032, T119–T128, T143 |
| FR-004, FR-005 | T018, T049–T063, T136, T172 |
| FR-006, FR-007, FR-008, FR-009, FR-010, FR-036 | T049–T063, T026–T029, T117, T144, T155 |
| FR-011, FR-012, FR-028 | T017, T027, T087, T094–T104, T148, T156 |
| FR-013, FR-014, FR-015 | T033–T048, T065, T072, T113, T117, T155, T171 |
| FR-016, FR-017, FR-029 | T105–T118 |
| FR-018, FR-019, FR-020, FR-021, FR-022, FR-023, FR-024, FR-025, FR-035 | T064–T093, T114, T116, T173, T176 |
| FR-026, FR-027 | T036, T041–T044, T119–T128, T157 |
| FR-030, FR-031 | T018, T129–T138, T158, T175 |
| FR-032, FR-033, FR-034 | T012–T016, T039, T074–T082, T110, T139–T153, T154 |
| SC-001, SC-002, SC-003 | T050, T061–T063, T145, T159 (manual baseline) |
| SC-004 | T047–T048 |
| SC-005 | T095, T103–T104, T145 |
| SC-006, SC-007, SC-008, SC-013, SC-014 | T065, T089–T092, T141, T144 |
| SC-009 | T129–T138, T158 |
| SC-010, SC-011 | T014, T020, T031, T061, T117, T128, T143–T144 |
| SC-012 | T139–T153, T154, T156, T159, T160, T174 |
| SC-015 | T026, T029, T056, T061, T140–T141 |

## Notes

Tasks remain unchecked until implementation/evidence exists. Preserve original design and clarification decisions. Use dependency-aware commits and the actual repository state when creating implementation branches. Provider fixtures do not prove production approval. No task may mark an external approval complete just by recording it as pending. Keep `.env`, `artifacts/`, databases, uploads, dependencies and build outputs out of commits. Existing Alpha entry points remain available while stories integrate the approved contracts; avoid parallel replacement implementations.



## Local Alpha demonstration history

The historical synthetic Windows catalog demonstration is recorded in [alpha.md](alpha.md). The current Docker Alpha includes profiles, account-scoped favorites, seller drafts and moderated publication. The [technical audit](../../docs/release-evidence/technical-audit-2026-11-21.md) records a successful full local Supply bootstrap, a visual walkthrough, 176 Python tests and 30 browser tests. Use that evidence for the local portion of T150. T150 remains open for full MVP acceptance, applicable environment suites and the other pending evidence in [readiness](../../docs/release-evidence/spec-kit-readiness.md).

## Task generation validation — 2026-11-21

At task generation, 11 of 153 tasks were recorded complete (T001–T011), with 142 open. The task checkboxes above record subsequent implementation progress.

| Scope | Tasks |
|---|---:|
| Setup | 8 |
| Foundation | 12 |
| US1 — Discovery | 15 |
| US2 — Accounts | 12 |
| US3 — Selling | 16 |
| US4 — Commerce | 30 |
| US5 — Alerts | 11 |
| US6 — Messaging/Workspace | 14 |
| US7 — Trust | 10 |
| US8 — Accessible responsive UI | 10 |
| Polish | 15 |

Document checks: sequential unique IDs, phase/story labels, file paths on every task, local document links and all eight independent-test sections pass. All 51 table entities and 341 logical fields have resolving data-model citations in implementing tasks; all four shared record definitions are cited in T012. 35 tasks carry conditional `[P]` markers, with prerequisite-aware examples for every story above. Neither `spec-kit/.specify/extensions.yml` nor root `.specify/extensions.yml` exists; no before/after task hooks are registered. This is document validation; runtime suites were not rerun.

## Phase 12: Convergence

- [ ] T154 Preserve replay of retained command fingerprints in `packages/service-support/kapo_support/records.py` and the owner configuration in `packages/service-support/kapo_support/service.py` across secret rotation. Verify in `tests/integration/test_records.py` that an existing key resumes the same operation after rotation and that a changed body still conflicts per T012 / plan durable reconciliation (partial)
- [ ] T155 After T058, T084 and T112 are available, wire buy, contact and offer actions from both Quick View in `frontend/src/app/CatalogPage.tsx` and the full detail view in `frontend/src/app/ListingDetailPage.tsx`. Verify search and focus restoration, sign-in and correct listing context, and denial of purchase or offer acceptance for pending or unavailable revisions in `tests/e2e/listing-actions.spec.ts` per FR-008 / FR-015 (partial)
  - Status 2026-12-11 (partial): the full page and Quick View share `ListingById` (`frontend/src/app/ListingDetailPage.tsx`) with Kúpiť and Message the seller; the earlier DEF-002 was withdrawn. `tests/e2e/listing-actions.spec.ts` (added 2026-12-11) passes: Quick View offers Buy and Message the seller, sends guests to sign-in with the listing, restores focus on close and catalog context, and a listing with edits under review shows no Buy in Quick View or on the full page. Remaining: the offer action once T109/T112 exist.
- [ ] T156 Extend T104 and T148 with an isolated accepted-then-timeout email provider scenario in `tests/integration/test_email_provider_reconciliation.py`. Record evidence in `spec-kit/docs/release-evidence/production-policies.md` that accepted deliveries are not resent, definite failures retry safely, and unresolved submissions stay pending. Keep the email provider gate closed while this evidence is unavailable per FR-012 / FR-028 (missing)
- [ ] T157 Before the review eligibility portion of T083, resolve and record the approved review unit for multiple items in one order in `spec-kit/docs/decisions/review-eligibility.md`. Implement the recorded decision in T083 and T121–T122. After those tasks, add cases for two completed items from the same seller, multiple sellers and duplicate attempts in `tests/integration/test_trust.py` per FR-026 / US7/AC1. Reconcile FR-026, the Review uniqueness rule in `spec-kit/specs/001-kapo-marketplace/data-model.md`, the review endpoints in `spec-kit/specs/001-kapo-marketplace/contracts/http-api.md` and their machine-readable contracts through the approved specification workflow.
- [ ] T158 As part of T027, T029 and T136, define how local theme storage in `frontend/src/app/storage.ts` and authenticated preferences in `backend/identity/kapo/api/accounts.py` interact. Verify first visit, reload, sign-in and sign-out without a silent preference reset in `tests/e2e/identity.spec.ts` per US8/AC1 / FR-030 (partial) Record the precedence decision in `spec-kit/docs/decisions/presentation-preferences.md`, covering guest preferences, authenticated preferences and sign-in on another device before synchronizing the two stores.
- [ ] T159 Extend T145 in `tests/load/beta.js` to exercise catalog browsing, manual messaging and basic checkout as separate manual paths. Record per-path p95 against the provisional one-second target plus errors and timeouts in `spec-kit/docs/release-evidence/performance.md` per plan performance goals (missing)
- [ ] T160 Extend T139 in `infrastructure/deployment/observability.yml` and T150 evidence in `spec-kit/docs/release-evidence/acceptance.md` to verify order completion, dispute incidence, notification failures and AI cost per active user. Define the user population and reporting window for the denominator and verify calculations with synthetic activity per SC-012 (missing)

## Phase 13: Convergence

- [ ] T161 Revalidate cached exact results against the saved criteria and current approved projections before returning them on clarification in `backend/ai-search/kapo/conversations.py`. Preserve result order and criteria version. Add PostgreSQL cases for a new approved revision that changes price, condition, or a verified attribute while remaining visible per FR-007 / US1/AC5 / T054 (contradicts)
- [ ] T162 Allow an ordinary refinement to continue when the session's previously selected listing becomes unavailable in `backend/ai-search/kapo/conversations.py`. Clear obsolete context on a successful refinement, preserve the other criteria, and keep the explicit selection and comparison checks for inaccessible listings. Test withdrawal before the provider call and before commit per FR-008 / FR-009 / US1/AC4 / T054 (partial)
- [ ] T163 Connect conversational search to the configured embedding adapter after T057/T060, using the interpreted query and only embeddings for the current approved revision and matching model/dimensions in `backend/ai-search/kapo/conversations.py` and `backend/ai-search/kapo/search.py`. Verify through the service entry point that vectors affect ranking within hard filters and that missing vectors or an embedding outage retain lexical retrieval per FR-006 / FR-007 / SC-001 / T053 (partial)
  - Status 2026-12-11 (unverified): conversations call the embedding adapter (`backend/ai-search/kapo/conversations.py`, `embeddings.py`). The pgvector cases need PostgreSQL and were skipped on 2026-12-11. Complete when the `tests/integration/test_search_index.py` pgvector cases pass and the embedding-outage fallback is shown.
- [ ] T164 Apply the persisted conversational `sort` in `backend/ai-search/kapo/search.py` after T057 and T060 provide authoritative catalog data. Verify that switching newest, views, relevance, or For You preserves every unmodified hard filter and stable ties, and that anonymous or nonconsenting users get an allowed default for personalization per FR-005 / FR-006 / US1/AC2 (partial)
  - Status 2026-12-11 (partial): `backend/ai-search/kapo/search.py` applies the newest sort; the other sorts keep the indexed order.
- [ ] T165 Persist a deadline for AI quota reservations and add an idempotent restart reconciler in `backend/ai-search/kapo/limits.py` and `backend/ai-search/kapo/models/usage.py`. Release abandoned success slots after the invocation deadline, retain the network attempt, and charge the reserved cost conservatively when the provider outcome is unknown. Test process loss and a late settlement racing cleanup on PostgreSQL per FR-033 / FR-036 / T055 / T144 (partial)
- [ ] T166 Complete the Identity recommendation-history operation after T060 with an authenticated, idempotent acknowledgement from AI/Search after the versioned purge commits. Update `backend/identity/kapo/api/accounts.py` to report the actual outcome for the owner. Cover lagging or duplicate acknowledgements, stale writes racing purge, and a delayed purge with newer consent per FR-010 / US2/AC4 / SC-015 / T026 / T056 (partial)
- [ ] T167 Build the Marketplace-to-AI/Search reconciliation pass within T060 using a paginated authoritative snapshot with source versions and explicit removals. Wire it to `backend/ai-search/kapo/indexing.py` and exercise the T045 broker profile. Verify repair of missed publication and missed withdrawal, safe restart after an incomplete scan, and retention of newer facts when older events arrive per FR-007 / plan: versioned projections / T053 / T060 (partial)
- [X] T168 Implement the no-exact-match alternative selection behind T057 in `backend/ai-search/kapo/search.py` and serialize it separately from exact matches. Derive each unmet constraint from approved facts, label unknown values, and exclude withdrawn or unapproved inventory. Add cases for an over-budget candidate, an unknown required attribute, and no eligible alternative per FR-007 / US1/AC3 / T049 / T059 (missing)
  - T168 verification. The PostgreSQL projection test covered all three conditions. Chromium confirmed that the Marketplace-approved desk moved from exact results to the labeled alternatives section after an exclusive budget refinement.
- [ ] T169 Add automated pull-request coverage for the local fake-provider PostgreSQL integration profile and a container build smoke in `.github/workflows/ci.yml`. Check owner migrations, pgvector availability, and replay from the built image using synthetic data. Keep provider and staging approvals behind their existing gates per plan: validation and deployment / T008 / T142 (partial)
- [ ] T170 Wire the planned Vitest and Testing Library component suite into `frontend/package.json` and local and CI checks. Add a focused component regression for an accessible search fallback and reuse the browser suite for end-to-end evidence per plan: frontend validation stack / FR-009 / SC-009 (missing)
  - Status 2026-12-11 (missing): the frontend `test` script still runs SSR build checks (`frontend/package.json`); no Vitest or Testing Library suite.

## Phase 14: Implementation Reconciliation — 2026-12-11

Added by the 2026-12-11 reconciliation recorded in [spec.md](spec.md#implementation-status-reconciliation-2026-12-11). Statuses above were rechecked against the working tree on branch `fix/listing-gallery-tablet` (commit `d33b031` plus uncommitted changes). Only T059 was newly marked complete in the reconciliation; T108 and T115 followed after the Q-004 decision. Every other existing marker is unchanged. Status notes dated 2026-12-11 under T040, T057–T062, T067–T087, T094–T115, T135, T155, T163, T164 and T170 say what exists and what remains.

**Order and mapping**: run T175 and T171 first, because they stabilize the uncommitted working tree; T172 precedes completion of T057 and T058; T173 precedes T064–T093, T079, T108 and T115; T174 precedes any requirement change for OBS-001 to OBS-008; T176 can run at any time after T173. Spec defects map to tasks as follows: DEF-001 to T057/T172, DEF-003 to T113/T133, DEF-004 to T122/T126.

- [X] T171 [US3] Resolve spec Q-001 with the product owner and record it in `spec-kit/docs/decisions/draft-saving.md`. If explicit save replaces autosave, update FR-013 and US3 AC1/AC5 through the specify workflow; otherwise restore recovery of unsaved edits in `frontend/src/app/MarketplaceSellPage.tsx`. Done when `tests/e2e/seller-editor.spec.ts` passes both cases and an interrupted session behaves as the recorded decision says (FR-013).
- [X] T172 [US1] Order approved listings by counted daily views for the views sort, following `spec-kit/docs/decisions/catalog-view-counting.md`, and give For You and relevance a documented non-personalized fallback in `backend/marketplace/kapo/supply_catalog.py`. Done when `tests/integration/test_catalog_search.py` has fixture counts and ties for approved and preview rows and passes, and the catalog sort tabs show the new order (spec DEF-001, FR-005).
  - Progress 2026-12-11: `public_items` in `backend/marketplace/kapo/supply_catalog.py` now ranks approved listings by counted views for the views sort; the fallback for relevance and For You is recorded in `spec-kit/docs/decisions/catalog-view-counting.md`. The new fixture-count, tie and cursor case in `tests/integration/test_catalog_search.py` passes on SQLite. T172 verification 2026-12-11: on the rebuilt Alpha (PostgreSQL), a cursor walk of `GET /api/v1/listings?sort=views&limit=3` returned all 19 approved listings in exactly the order of a direct SQL count of `kapo_listingview` rows (count desc, created_at desc, id), including ties; the catalog sort tabs call the same endpoint.
- [X] T173 Record product decisions for spec Q-002 (interim single-item purchase request vs. protected checkout), Q-003 (Packeta and GLS vs. Slovenská pošta) and Q-004 (polling vs. WebSocket chat) in `spec-kit/docs/decisions/mvp-scope-2026-12.md`. Done when each question has an owner decision and the affected tasks (T064–T093, T079, T108, T115) are updated to match; no requirement changes without the specify workflow.
  - Progress 2026-12-11: Q-001 to Q-004 are recorded in [MVP scope decisions](../../docs/decisions/mvp-scope-2026-12.md); Q-001 chose explicit save and FR-013 was updated.
  - T171 verification 2026-12-11: `tests/e2e/seller-editor.spec.ts` now signs in a mocked seller and opens drafts through My listings (the routes the explicit-save editor uses); both cases pass in the mocked Chrome suite.
- [ ] T174 Confirm or reject observed behavior OBS-001 to OBS-008 from spec.md with the product owner and record the outcome in `spec-kit/docs/decisions/observed-behavior-2026-12.md`. Done when each confirmed item has a requirement added through the specify workflow and each rejected item has a removal task.
- [X] T175 [US8] Scope the page-wide status locators in `tests/e2e/identity.spec.ts` and `tests/e2e/moderation-queue.spec.ts` to their own region, now that the assistant panel has its own `role="status"`. Done when both specs pass in the mocked suite without weakening their assertions (FR-030 test stability).
  - T175 verification 2026-12-11: the status locators in `identity.spec.ts`, `moderation-queue.spec.ts` and the live `selling.spec.ts` are scoped to `main`; both mocked specs pass (4 passed, 1 live case skipped).
- [ ] T176 Add the interim Commerce and Messaging routes from `spec-kit/docs/decisions/single-item-ordering.md` and `listing-chat.md` to `packages/contracts/http/openapi.yaml` as interim operations, or record in `tests/contract/test_http_coverage.py` why they are excluded, then run `npm --prefix frontend run api:generate`. Done when `scripts/test/check.ps1 -Suite contract` passes and every mounted public route is either in the contract or listed as an exclusion (plan: contracts as source of truth).
  - Status 2026-12-11: US4 stages 1-4 added mounted routes that are not yet in `openapi.yaml`: `/cart`, `/cart/items/{id}` (PUT, DELETE), `/cart/items/{id}/delivery`, `/checkout/attempts`, `/checkout/attempts/{id}`, `/orders/{id}/receipt`, `/orders/{id}/inspection-acceptance`, `/orders/{id}/disputes`, `/ops/disputes`, `/ops/disputes/{id}/resolution`. Their shapes differ from the planned suborder contract; include them in this task.

### Reconciliation counts

After this reconciliation the file has 176 tasks: 65 checked (T108, T115 and T173 closed after the 2026-12-11 decisions, T171, T172 and T175 after their fixes, T073 with US4 stage 1-2) and 111 open, of which T079 is withdrawn under Q-003. Of the open tasks, 43 carry a 2026-12-11 status note: 38 partial, 3 missing and 2 unverified (T069, T074, T075, T080, T081, T082, T086 gained notes with US4 stages 1-4). The table lists open story tasks by whether code exists; T040 (US3) is partial and T154–T170 are convergence tasks.

| Area | Open tasks with existing code (partial) | Open tasks with no code |
| --- | --- | --- |
| US1 discovery | T057, T058, T060, T061, T155, T164; unverified T062, T163 | T063 |
| US4 commerce | T067, T068, T070, T072, T077, T078, T083, T084, T085, T087 | T064–T066, T069, T071, T073–T076, T079–T082, T086, T088–T093 |
| US5 alerts | T095, T097, T099–T102, T104 | T094, T103 |
| US6 messaging | T107, T108, T111–T113, T115 | T105, T106, T109, T110, T114, T116–T118 |
| US7 trust | — | T119–T128 |
| US8 accessibility | T135 | T129–T134, T136–T138 |
