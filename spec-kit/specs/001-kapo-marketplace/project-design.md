# KAPO — Project Design | AI-First Marketplace

> **Status:** Approved project design specification (Sections 1–14)  
> **Date:** October 22, 2026  
> **Market:** Slovakia · **Currency:** EUR (€) · **Languages:** SK (default), EN  
> **Development:** Solo developer assisted by AI · **Design:** Figma → **Frontend:** React · **Backend:** Python/Django

## 0. Vision, Value Proposition, and Scope

**Brand:** **KAPO** (`kapo.` as the wordmark); positioning: **Your AI Marketplace**. Original Ukrainian tagline for the brand concept: **“Знайди своє. Решту зробить Kapo.”** (meaning **“Find what you're looking for. Kapo will take care of the rest.”**). The 3D capybara is named **Kapo** and is the face of the AI assistant in the catalog, Workspace, and checkout. The palette remains warm charcoal and caramel; the official Slovak and English taglines still need to be localized. The name, domain availability, and trademark status must be checked in Slovakia and the EU.

A general-purpose consumer-to-consumer (C2C) marketplace for Slovakia, where any registered user can buy and sell new or used goods. The central idea is **AI as the way users interact with and control the marketplace**, rather than merely a standalone chatbot. On desktop, the product catalog occupies the center, JetBrains-inspired navigation sits on the left, and a conversation with a friendly animated 3D capybara mascot occupies the right. A message such as “I want a pink wireless gaming mouse for under €50” automatically changes the products shown in the catalog; subsequent refinements preserve the context.

**Goal:** Help users find relevant listings faster, avoid manually monitoring new listings, create listings with minimal effort, and buy and sell securely through the platform. **Success metrics (targets to be set before beta):** successful AI searches, proportion of queries producing relevant results, time to create a listing, order completion rate, saved-search matching accuracy, false notification rate, dispute rate, performance, and AI cost per user.

### Agreed Product Decisions

- General-purpose categories: electronics, clothing, vehicles, furniture, and others; new and used goods.
- Hybrid purchasing: direct contact with sellers and protected on-platform checkout.
- Every user can be a buyer and a seller; one primary account type.
- AI is the **primary search interface**: results in the catalog (left/center relative to the AI panel) update automatically without an “Apply filters” button. Category navigation and sorting remain available (newest, views, “For You,” etc.).
- If no exact match exists, show clearly labeled alternatives and **offer to create** a saved-search alert; do not create one automatically.
- “My Searches”: saved criteria that users can pause, edit, or delete; notifications on the site and by email.
- Hybrid personalized recommendations based on views, favorites, searches, and conversations, subject to privacy settings.
- Listing creation through an AI-guided conversation: photos, follow-up questions, draft, preview, and seller confirmation. AI recommends pricing and strategies for a quick sale, an optimal-price sale, or a negotiable-price sale.
- Semi-automated AI bargaining: the agent exchanges offers within predefined limits, but **final approval always belongs to the human parties**; writing assistance and SK/EN translation are supported.
- One cart can contain items from multiple sellers; checkout logically splits orders and shipments by seller.
- Integrated shipping with Slovak carriers (candidates: Packeta and Slovenská pošta; APIs and commercial agreements require verification).
- Protected payments through a payment provider, with seller payout after delivery and a **24-hour inspection period**, provided no dispute is open. The platform charges **3% of the value of a successfully completed sale, excluding shipping**.
- Advanced auctions in Release 2: reserve price, automatic proxy bidding, time extensions, payment-method verification, and restrictions for rule violations.
- Reputation: 1–5 ratings, reviews from verified transactions, history of successful sales, and profile verification.
- Predominantly automated AI content moderation with explanations, human review of disputed cases, and appeals.

### Release Plan

| MVP | After MVP |
|---|---|
| Registration, profiles, catalog, listings, AI search, AI-guided seller conversation, saved searches and email/in-app notifications, basic messaging, cart, Commerce, integrated shipping, protected payments, moderation, basic reputation, themes, responsive UI, mascot | Automated AI negotiation, deeper personalization, advanced AI actions in Workspace, Auction Service, expanded analytics, and scaling |

**YAGNI:** Define contracts for future features, but do not deploy nonfunctional services or build everything at once. Implementation should progress in vertical slices.

---

## 1. Overall Microservices Architecture — APPROVED

```text
React Web / responsive UI
         |
  HTTPS / WebSocket
         |
    API Gateway / BFF
         |
   +-----+---------+-----------+-------------+
   |               |           |             |
Identity       Marketplace   AI/Search    Messaging
   |               |           |             |
   +--------- Commerce ----- Moderation -----+
                 |               |
           Notifications       Auction [R2]
                 |
         Kafka (domain events)

PostgreSQL (service-owned databases; pgvector for AI search)
Redis (cache, rate limits, websocket fan-out, transient state)
S3-compatible object storage (photos and attachments)
```

**Service boundaries:** Identity (authentication and authorization), Marketplace (listings/categories), AI/Search (search, recommendations, and saved-search monitoring), Messaging (chats and offer models), Commerce (orders, payments, shipping, payouts, disputes), Moderation (decisions and appeals), Notifications (in-app/email); Auction is a separate service in R2. AI operates through controlled service tools/contracts and has no direct permission to modify other services' databases. During the MVP, some capabilities remain modules within existing services rather than separate processes for every operation.

**Synchronous operations:** REST through the gateway, WebSocket for chat and bidding, and optionally streamed AI responses. **Asynchronous operations:** Kafka for domain events, background generation, indexing, and notifications.

## 2. AI Search — APPROVED

1. React sends the user's message and a search-session identifier to the AI Service.
2. The LLM identifies the user's intent and produces validated, structured `SearchCriteria`: category, price range, condition, color, brand, shipping, geography, category-specific attributes, and sort order. Subsequent messages update only the relevant fields of the previous criteria.
3. The Search API applies deterministic filters in PostgreSQL, full-text/semantic search using **pgvector**, and ranking. The LLM must not invent listings.
4. React automatically refreshes the product grid without a page reload. If there are no exact matches, the UI explicitly distinguishes alternatives and offers to save the search.
5. On a product page, AI receives `active_listing_id`, retrieves current data through the Marketplace API, and retains the preceding conversation. Product comparisons include only verified attributes.

Example: “a pink wireless gaming mouse for under €50, used is fine, in Košice” → category gaming mice; color pink; wireless true; price_max 50 EUR; condition new|used; location Košice. “Only Logitech” changes the brand without resetting the entire query.

**Sorting:** newest, popular/by views, “For You,” relevance. AI is the main search tool; a large conventional search bar is not central to the UI. **Personalization:** the MVP uses simple signals and rules; a more sophisticated model is scheduled for R2. Users can clear their history and disable personalization.

**Failures:** invalid criteria → ask for clarification; LLM timeout → retain the last results and offer a retry; missing data → do not infer unsupported facts; delayed search index → Marketplace verifies the listing's current status. **Tests:** multi-turn conversations, SK/EN, strict price filters, relevance, empty result sets, prompt injection in listing text.

## 3. AI Listing Monitoring and Notifications — APPROVED

- A saved search is created **only after explicit user confirmation**; criteria and embeddings are stored in the AI/Search database. “My Searches” supports editing, pausing, and deleting.
- After a new listing is approved, Marketplace publishes `listing.published` via a transactional outbox → Kafka → Search Monitoring Worker.
- The worker first narrows candidate searches using hard filters and then ranks them semantically; it **does not run a separate LLM call for every listing/search pair**.
- On a match, it emits `saved_search.matched`. Notification Service records an in-app notification and sends an email. Deduplication is performed per user and listing; individual email preferences are respected.
- Missed events are detected by periodic reconciliation; retries, a dead-letter queue (DLQ), and idempotent consumers are required.

**Tests:** a €350 listing does not meet a €300 maximum-price constraint; duplicate events do not create duplicate notifications; a canceled/disabled monitor sends no further emails; a deleted listing is not treated as an active match.

## 4. AI-Assisted Listing Creation — APPROVED

**UX:** The seller uploads photos and a few words → AI identifies possible attributes → asks the minimum necessary follow-up questions → updates the draft/preview in real time → offers three pricing strategies → the seller checks and confirms publication → moderation takes place.

**Components:** Vision Analyzer, Conversation Manager, Listing Generator, Price Advisor, Draft Manager, Moderation Pipeline — logical components of the services already defined. Photos go into S3-compatible storage; metadata goes into the Marketplace database. AI has no direct write access to the Marketplace database; the API accepts only validated structures.

**Pricing:** quick sale / optimal price / price open to negotiation; based on comparable *listings* and, when available, verified completed sales. Do not present asking prices from active listings as actual sale prices. Show low confidence if the sample is insufficient. The seller always confirms final attributes and price.

**Failures and tests:** leave unverified attributes blank; autosave drafts; validate uploads; recover from AI outages; apply category-specific validators; prevent publication if required fields are missing.

## 5. Messaging and AI Negotiation — APPROVED

**MVP:** direct chats, message history, delivery/read statuses, spelling and writing assistance, and SK/EN translation with the user's consent. **R2:** semi-automated AI Negotiator.

**Modes:** manual; AI-assisted drafting; AI-led negotiation within specified limits. The buyer sets an opening offer and maximum price; the seller may define a minimum acceptable price. The agent makes and responds to offers **only** within those limits and does not disclose them to the counterparty. Both parties explicitly approve the final agreement; payment requires a separate explicit action.

**Architecture:** React Messenger ↔ Messaging Service (Django Channels/WebSocket/Redis) ↔ AI Service Negotiation Agent ↔ deterministic Negotiation Engine/Offer Manager ↔ Commerce Service. `Offer` is a separate structured object with status, version, price, and parties — not merely a line of chat text. Kafka events: `offer.created`, `offer.accepted`, `negotiation.completed`. Agent actions are restricted to an allowlist, with server-side authorization checks.

**Security:** “Stop AI” takes effect before the next automatic outgoing message; changes to listing price/status trigger offer validity checks; duplicate events are handled idempotently; a single item cannot be sold to two parties. **Tests:** price limits, race conditions, returning to manual mode, reconnects, and preventing disclosure of private price limits.

## 6. Orders, Payments, and Shipping — APPROVED

**Commerce Service** contains Order, Payment, Shipping, Dispute, and Payout modules. A buyer can build one cart containing items from multiple sellers; checkout creates seller-/shipment-specific suborders and tracks them independently. Item availability must be reserved atomically before payment acceptance. Payments are integrated through a licensed provider. **Stripe Connect** using separate charges and transfers is a *provisional candidate, not a finalized vendor decision*. The ability to delay payouts for 24 hours and the legal interpretation of buyer protection/escrow in Slovakia must be **confirmed** with the provider and legal counsel; the platform itself does not store payment card details or custody customer funds.

**State lifecycle:** draft/reserved → payment_pending → paid → preparing → shipped → delivered → inspection_24h → eligible_for_payout → paid_out/completed. Alternative branches: canceled, payment_failed, refunded, disputed, payout_failed. The inspection period starts at **confirmed delivery**, under the carrier's delivery rules, and is measured server-side; the buyer may confirm earlier. A dispute opened before the deadline blocks initiation of the transfer, to the extent supported by the payment provider. The 24-hour period is an internal platform inspection window and **does not restrict statutory consumer rights**.

**Commission:** 3% of the value of an actually completed item sale, excluding shipping. For €300, the commission is €9, leaving a baseline seller amount of €291 *before any applicable fees or taxes*. Payment-processing fees, partial refunds, tax accounting, and liability rules require separate specification before launch.

**Shipping:** integrations with Slovak carriers (Packeta and Slovenská pošta are candidates); address/pickup point/parcel locker as supported by actual APIs, shipping labels, tracking, and webhooks. Exact APIs, service availability, prices, and contracts remain to be validated.

**Reliability:** idempotent payments and webhooks, signature verification, states/events in audit logs, compensating actions rather than distributed transactions, and prevention of duplicate payouts. **Tests:** two checkouts for the same item, duplicate webhooks, failed delivery, refunds, disputes, and recovery after failures.

## 7. Advanced Auctions — APPROVED (R2)

A separate Django-based **Auction Service**. The seller specifies a starting price, hidden reserve price, and duration. A user with a verified payment method can bid manually or set a private maximum for proxy bidding. The highest eligible bid wins; equal maximum bids are resolved in favor of the one registered first. No sale is completed if the reserve price is not met.

**Anti-sniping:** a valid bid placed within the final two minutes moves `end_at` to two minutes after that bid; each subsequent valid bid may extend it again. Time and bid eligibility are checked server-side.

**Persistence:** PostgreSQL is the sole source of truth; concurrent changes use transactional locking; Redis supports WebSocket updates/fan-out; Kafka events are `auction.bid_placed`, `auction.extended`, `auction.ended`. Sellers cannot bid on their own listings. Problematic/unpaid auction wins are recorded and may lead to account restrictions. A verified card **does not guarantee** successful payment.

**Tests:** concurrent bids, time boundaries, proxy bidding, tie-breaking, dropped WebSocket connections, duplicates, reserve-price handling, and unpaid winning bids.

## 8. Users, Reputation, and Moderation — APPROVED

**Identity Service:** a single buyer-and-seller account, email/password **or Google Sign-In (OAuth 2.0 / OpenID Connect), both included in the MVP**, email verification for password-based accounts, sessions, account recovery, roles, and restrictions. Payment-card verification is not the same as identity verification.

**Google registration and sign-in (MVP):** “Continue with Google” on sign-up and sign-in screens; the server validates the OIDC ID token (signature, issuer, audience, expiration, and `email_verified`), uses the stable `sub` identifier for account linkage, and implements OAuth Authorization Code + PKCE with `state`/`nonce` protection. A matching email address **is not sufficient justification** for automatically and unsafely merging accounts; linking an existing password-based account to Google requires an authenticated session or another secure flow. A Google-only account has no KAPO password by default; email-based account recovery must not set a password without adequately verifying account ownership. If access is revoked or sign-in fails, the UI shows a clear error and an alternative sign-in method. Google OAuth client IDs/secrets are managed securely; secrets are never embedded in the frontend or committed to Git.

**SMTP server (MVP):** transactional email requires a configured SMTP provider or self-hosted SMTP server for email verification, password resets, saved-search alerts, and order notifications. **Notification Service** sends emails through a background queue. Templates are localized to SK/EN, with retries, deduplication, delivery statuses, and error logs. Configuration uses environment variables: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_USE_TLS` (or `SMTP_USE_SSL`), `DEFAULT_FROM_EMAIL`, `EMAIL_REPLY_TO`; passwords belong only in secrets storage. SPF/DKIM/DMARC must be configured for the sending domain, with rate limits and staging delivery checks. Local development uses Mailpit/MailHog, with no real emails sent.

**Reputation:** 1–5 stars, written reviews only after verified transactions, one primary review per party per transaction, successful sales, registration date, optional profile verification, and a process to dispute inaccurate reviews. Profile/review features remain a module rather than a new MVP service.

**Moderation Service:** rule-based checks plus AI analysis of text/photos → approved / review_required / rejected. Store the reason, rule version, status, decision, and appeal details. Clear violations are handled automatically; ambiguous cases go to a human reviewer; appeals are supported. If AI is unavailable, keep the listing pending rather than publishing automatically. Legal review of Digital Services Act duties and other EU rules is required before launch.

**Tests:** authorization, access to other users' resources, account takeover, rating fraud, moderation bypass, post-appeal decisions, and duplicate Kafka events.

## 9. Data and Integration — APPROVED

**Database per Service:** for the MVP, use one PostgreSQL cluster with separate logical databases (and access credentials); each service owns its schema and migrations. Direct writes to another service's database are prohibited.

| Database | Core Entities |
|---|---|
| identity_db | User, Session, UserVerification |
| marketplace_db | Listing, Category, ListingImage, ListingAttribute, Favorite |
| ai_search_db | SearchSession, SearchCriteria, SavedSearch, ListingEmbedding |
| messaging_db | Conversation, Message, Negotiation, Offer |
| commerce_db | Order, Payment, Shipment, Dispute, Payout |
| auction_db [R2] | Auction, Bid, AutoBidLimit |
| moderation_db | ModerationCase, Decision, Appeal |
| notifications_db | Notification, DeliveryAttempt, Preferences |

Category-specific attributes use **JSONB plus strict category-specific validation schemas**; commonly filtered core fields (price, condition, category, location) are typed and indexed. Semantic search uses pgvector. Cross-service models reference external IDs without foreign keys across databases.

**Kafka:** transactional outbox, schema versioning, `correlation_id`, idempotency, retry, DLQ, consumer-lag metrics, and periodic reconciliation. **Redis:** cache, rate limits, Django Channels channel layer, short-lived context, and fan-out; never the sole authoritative store for critical payment or bid data. **REST:** requests requiring immediate responses; **WebSocket:** live chat/auctions; **Kafka:** domain events.

**Failures:** timeouts/circuit breakers, bounded retries, no unsafe retries without idempotency keys, load smoothing/backpressure, and observability.

## 10. Infrastructure, CI/CD, and Security — APPROVED

**Development:** Docker Compose and local dependencies, bootstrapped with one command; monorepo:

```text
marketplace/
├── frontend/
├── services/
│   ├── identity/
│   ├── marketplace/
│   ├── ai-search/
│   ├── messaging/
│   ├── commerce/
│   ├── moderation/
│   ├── notifications/
│   └── auction/                # R2
├── packages/contracts/
├── infrastructure/{docker,compose,deployment}/
├── docs/
└── project-design.md
```

**Production:** containerized services, managed PostgreSQL, Kafka/Redis according to budget, S3-compatible storage, CDN, HTTPS, and reverse proxy/API gateway. **Do not introduce Kubernetes in the MVP**; specific cloud products and prices will be chosen later. **CI/CD:** GitHub Actions (lint/typecheck/test/security checks/build/staging/smoke/deploy), controlled backward-compatible migrations, service-version rollback, and secret isolation.

**Security:** server-side authorization on every action, TLS, modern password hashing, cookie/session protection and CSRF safeguards where applicable, rate limiting, upload validation, webhook signature verification, secrets outside the repository, encryption at rest, backups and restore testing, audit logs, GDPR privacy controls, AI tool allowlisting, and prompt-injection defenses. Granular permissions for critical financial operations.

**Observability:** OpenTelemetry, centralized logs, Prometheus/Grafana metrics, alerts for API latency, failed payments, Kafka consumer lag, queue backlog, email failures, and AI costs; backup restoration drills. **Tests:** Kafka/Redis/AI outages, deployment rollbacks, cross-service contract checks, performance/load tests.

## 11. UI Concept and Visual Style — APPROVED (REVISED)

**Design references:** primarily Artcraft, then GitHub and JetBrains. A warm, professional dark UI with balanced information density, clean dividers and cards, without an overly playful aesthetic. **Dark mode is the default**, with light mode as an alternative.

**Mascot:** a friendly, dimensional **3D capybara** with warm brown fur — the recognizable face of the AI assistant. On desktop, it appears in the right panel next to the title/in a compact header, without obstructing results. Animations are subtle, with a static fallback and reduced-motion support. States: idle, thinking, searching, happy, alert, negotiating/helper. On mobile, it appears as a floating button above the bottom navigation.

**Dark palette (approved as design guidance):** `background #171613`, `surface #23211E`, `elevated #302C27`, `border #454039`, `primary #C99A68`, `primary-hover #DDB486`, `text #F4EFE8`, `muted #A9A198`, `success #94B89A`. Light theme: a warm cream base, brown text, and sufficient WCAG contrast. Caramel is the accent color, replacing the previously proposed purple.

**Typography:** Inter for UI, JetBrains Mono for technical elements/identifiers. Page headings 28–32 px; sections 20–24 px; cards 15–16 px; body 14–16 px; supporting text 12–13 px. 4 px spacing scale, card radii of 10–12 px, and large modal radii of approximately 16 px.

**Desktop layout:** left vertical sidebar (~220–240 px), central product grid, persistent right-hand AI chat panel (~340–400 px), minimal top bar. A large introductory mascot banner may appear only before the first AI search. Once a search begins, the catalog takes priority and displays the results. Responsive behavior depends on available space.

## 12. UX of the Main Screens — APPROVED

- **Catalog:** “For You,” newest, and popular sorting, visible prices/condition/location, clickable product cards, and AI-driven results updating automatically.
- **Product Quick View:** modal with photos, description, price, seller, buy action, price offer, favorites, and a link to the full page; closing it preserves catalog and AI context.
- **Full Product Page:** full gallery, specifications, shipping, seller trust/reputation, buy, make offer, and chat. Contextual AI knows the active listing and previously viewed products, but checks current information via Marketplace API.
- **Cart:** items from multiple sellers in one cart, availability checked before checkout, separate orders and shipments, and an overall total shown before payment.
- **Checkout:** the AI capybara is collapsed but available on demand; it does not cover the payment form or act on behalf of the user.
- **Mobile:** catalog-first, bottom navigation, floating capybara button, nearly full-screen AI chat; two product cards per row or one on narrower displays.
- **Personal Workspace:** a dedicated JetBrains-style environment with sidebar, tables, orders, sales, searches, auctions, messages, and finances; responsively converts tables to cards.
- **Contextual AI in Workspace:** understands the active section and can locate listings, draft edits, and suggest better prices. Action sequence: `intent → permissions → plan → preview → explicit confirmation → execution`; critical changes without confirmation are prohibited, and actions are audited.

## 13. Detailed Figma Design System — APPROVED

**Figma pages:** `01 — Foundations`, `02 — Components`, `03 — Marketplace`, `04 — AI Experience`, `05 — Workspace`, `06 — Mobile`.

**Tokens:** semantic colors for dark/light themes, typography, spacing (4 px scale), radii, borders, shadows, and motion. **Components:** Buttons, Inputs, Textarea, Select, Checkbox, Tabs, Badge, Tooltip, Modal, Dropdown, Toast; ProductCard, Gallery, SellerCard, Offer, CartItem, OrderStatus, AuctionCard; AIChatPanel, MessageBubble, ResultList, SuggestedActions, SavedSearchCard, ConfirmationDialog; WorkspaceSidebar, DataTable, Filters, ActivityFeed, Statistics, Pagination.

**Component variants:** default/hover/focus/active/disabled, plus loading/success/error where needed. **Figma:** Variables, Auto Layout, Variants, and responsive frames. **Reference widths:** 1440, 1280, 1024, 768, 390 px (design targets, not rigid CSS breakpoints).

**Mascot:** consistent 3D capybara styling across all states; Figma for design and prototyping, Rive as a candidate for runtime state animations if suitable assets are available; static/low-motion versions are mandatory. **React handoff:** CSS custom properties for tokens, a shared component hierarchy, and responsiveness, focus, and accessibility checks.

## 14. Implementation Plan and Definition of Done — APPROVED

**Team:** one developer assisted by AI. **Strategy:** Vertical Slices (`Figma → React → Django API → PostgreSQL → tests`) without deploying every potential service upfront.

1. **Figma:** design tokens, base components, homepage, cards, AI panel, 3D capybara.
2. **Frontend + foundation:** React, router, themes, Docker, Identity/Marketplace, authentication, and standard listings.
3. **AI:** search and pgvector, conversation/context, AI-assisted listing generation, saved-search monitoring.
4. **Complete MVP:** messaging, cart, Commerce, shipping, protected payments, moderation, reputation, and notification channels.
5. **Testing + Slovak beta:** end-to-end checks, security, payment-provider onboarding, recovery, monitoring, and a limited public launch.
6. **R2:** AI negotiation, recommendations, advanced Workspace actions, and Auction Service.

**MVP acceptance criteria / Definition of Done:**

- A buyer can register, find products using natural-language SK/EN queries, see only real results, open Quick View/Full Page, save searches, and receive matching in-app/email alerts.
- A seller can complete an AI-guided conversation with photos, confirm a listing draft and price, pass moderation, and publish the listing.
- A buyer can contact the seller, place items from multiple sellers in one cart, see the final total, pay through a supported provider, track delivery, open a dispute, and complete the 24-hour inspection period.
- Commerce safely initiates seller payouts once conditions are met, transparently calculates the 3% commission, and handles duplicate events without duplicate charges/transfers.
- The UI works on desktop/mobile; the capybara does not obstruct essential actions; accessible reduced-motion mode and dark/light themes are available.
- Baseline moderation, authorization, privacy, validation of the payment model and carrier integrations, audit logging, backups, and recovery have been verified.
- CI, staging, smoke/integration/e2e tests, and monitoring work; an AI outage does not block basic checkout or chat.

### Open Validation Items Before Production (Do Not Change Approved Product Intent)

1. Legally and technically confirm the protected-payment model and 24-hour payout delay using Stripe Connect or an alternative; dispute and refund procedures, seller KYC/AML, and Slovak/EU tax treatment.
2. Verify carrier contracts/APIs and the rules governing the `delivered` trigger (parcel lockers, uncollected packages, partial delivery).
3. Define prohibited-items policy, DSA/GDPR compliance obligations, and retention periods for messages and AI recommendation data.
4. Select the cloud vendor, AI/Kafka/DB/storage budgets, free AI usage limits, and load/performance SLOs.
5. Specify the multi-seller payment method and handling of partial cancellations/refunds.
6. Confirm the 3D mascot animation production pipeline (Rive or an alternative) and asset licenses.
7. Check the KAPO name, domain, and trademark in Slovakia and the EU.
8. Select an SMTP provider, configure SPF/DKIM/DMARC, and verify transactional emails and the Google OAuth consent screen in production.

---

## Concise Approval Record

Sections **1–14 were approved** in the preceding conversation; Section 11 was revised to use a warm palette and an animated 3D capybara. Solo development with AI assistance and the phased implementation plan were also approved. This document is the single baseline statement of the project vision; subsequent changes should be introduced through separate proposals and a decision log.
