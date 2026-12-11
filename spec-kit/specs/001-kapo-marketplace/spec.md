# Feature Specification: KAPO AI-First Marketplace MVP

**Feature Branch**: None — no branch hook is configured. The workspace is now a Git repository; Spec Kit feature `001-kapo-marketplace` has no dedicated branch, and implementation lands on topic branches merged into `main`.

**Created**: 2026-11-06

**Status**: Draft — validated for planning; production gates remain open. Implementation status reconciled against the code on 2026-12-11; see [Implementation Status Reconciliation](#implementation-status-reconciliation-2026-12-11). Requirements below are unchanged by that reconciliation.

**Input**: Approved KAPO project design dated 2026-10-22, Sections 0–14 and approval record, preserved in [project-design.md](project-design.md).

## Clarifications

### Session 2026-11-06

- Q: In the MVP, how should purchases work for vehicles, bulky furniture, and other items that supported carriers cannot deliver? → A: Also support protected checkout for personal pickup, with buyer and seller confirming handover (Option B).
- Q: If an item in a multi-seller cart becomes unavailable before payment, how should KAPO proceed? → A: Offer to remove the unavailable item and continue only after the buyer confirms the updated cart and total (Option A).
- Q: Can visitors use AI search without registering? → A: Allow guest AI search with a usage limit; when exhausted, offer sign-in or registration (Option A).
- Q: What happens to a published listing while seller edits await moderation? → A: Keep the previous approved version visible with a review label; pause new purchases and offer acceptance until moderation decides (Option A).
- Q: May KAPO use AI conversations to personalize future recommendations without separate user permission? → A: Use conversations for future recommendations only after separate opt-in consent; current-search context works independently of that consent (Option A).

### Session 2026-12-11

- Q: Should seller drafts save automatically, or only when the seller chooses to save? → A: Only on explicit save. A draft is created or updated when the seller presses "Save draft" or starts publication; leaving, closing or reloading without saving keeps the last explicitly saved version and discards unsaved edits (Q-001, Option A).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Find real items through conversation (Priority: P1)

A buyer describes an item in Slovak or English, refines the request, and inspects relevant listings without rebuilding filters manually.

**Why this priority**: Conversational discovery is the main product value.

**Independent Test**: Use a catalog with known matching and nonmatching listings to demonstrate discovery without checkout or messaging.

**Acceptance Scenarios**:

1. **Given** available listings, **When** a buyer asks for a pink wireless gaming mouse under €50 in Košice, **Then** exact results satisfy every stated hard constraint and the catalog updates without a separate apply action.
2. **Given** that search, **When** the buyer says “Only Logitech,” **Then** the brand changes while price, location, color, and wireless constraints remain.
3. **Given** no exact matches, **When** results appear, **Then** alternatives are labeled with their differences and saving an alert is offered but not performed automatically.
4. **Given** a selected item, **When** the buyer opens Quick View, the full page, or a comparison, **Then** AI uses current known item facts, identifies missing information, and preserves prior conversation; closing Quick View restores catalog context.
5. **Given** an invalid request or unavailable AI, **When** search cannot complete, **Then** the buyer receives clarification or a retry option, retains prior results, and can browse categories and sort manually.
6. **Given** a signed-out visitor with remaining guest allowance, **When** they submit an AI search, **Then** they can search and refine results without registration. Once the allowance is exhausted, further AI searches prompt sign-in or registration while existing results, category browsing, and sorting remain available.

### User Story 2 - Join and control one buyer-and-seller account (Priority: P1)

A person registers once, buys and sells with that account, and controls access and privacy.

**Why this priority**: Secure identity enables all private and transactional journeys.

**Independent Test**: Exercise registration, sign-in, recovery, account linking, and privacy settings using test accounts.

**Acceptance Scenarios**:

1. **Given** a new user, **When** they register with email/password or Continue with Google, **Then** either supported path creates one buyer-and-seller profile; password registration requires email verification.
2. **Given** an existing password account, **When** a Google sign-in has a matching email, **Then** the accounts are not merged without authenticated proof of ownership.
3. **Given** a Google-only account or failed sign-in, **When** recovery is requested, **Then** ownership must be verified before credentials change, and failure offers a clear supported recovery or sign-in route.
4. **Given** an authenticated user, **When** they disable personalization and clear recommendation history, **Then** subsequent recommendations stop using those signals and unrelated transaction records remain governed by retention policy.
5. **Given** another user's private resource or a restricted account, **When** access or a prohibited action is attempted, **Then** it is denied without revealing private data.
6. **Given** no separate consent to conversation-based personalization, **When** a user searches or receives recommendations, **Then** the active conversation can refine the current search but cannot supply signals to future recommendations. After explicit opt-in, those signals may be used while personalization is enabled; withdrawing consent stops their use in subsequent recommendations without disabling current-search context.

### User Story 3 - Publish a trustworthy listing with assistance (Priority: P1)

A seller uploads photos, answers necessary questions, reviews a draft, and confirms its publication for moderation.

**Why this priority**: Buyers need real supply, and simplified selling differentiates KAPO.

**Independent Test**: Create listings in multiple categories with photo samples, missing attributes, and simulated AI failures.

**Acceptance Scenarios**:

1. **Given** photos and a short description, **When** the seller starts a listing, **Then** the preview updates as questions are answered, and the draft is saved when the seller chooses to save it or starts publication; unsupported attributes remain unconfirmed or blank.
2. **Given** comparable items, **When** pricing advice is requested, **Then** quick-sale, optimal-price, and negotiable-price strategies distinguish asking prices from verified completed sales and identify insufficient evidence.
3. **Given** an incomplete draft, **When** publication is requested, **Then** missing category requirements prevent submission; a complete draft requires the seller's explicit confirmation of attributes and price.
4. **Given** a confirmed draft, **When** moderation approves it, **Then** it becomes discoverable; rejected or uncertain content remains unpublished with a reason or review status.
5. **Given** an interrupted session or AI outage, **When** the seller returns, **Then** the last explicitly saved draft content is recoverable and manual completion remains possible; edits that were never saved are not kept, and a failed save keeps the entered data in the open form so the seller can retry.
6. **Given** a published listing whose seller submits changes, **When** those changes await moderation, **Then** buyers see only the previous approved version with a review label, and new purchases and offer acceptance are blocked. Approval replaces the visible version with the approved revision; rejection leaves the prior version unchanged and explains the decision to the seller. Purchases resume only if that visible version remains approved and the item remains available.

### User Story 4 - Buy from multiple sellers with protection (Priority: P1)

A buyer pays for a cart with several sellers, follows each shipment or personal pickup, and can raise a dispute before seller payout eligibility.

**Why this priority**: Protected commerce is an explicit MVP commitment and the revenue model.

**Independent Test**: Use payment and carrier test environments with two sellers, concurrent buyers, delivery events, and dispute cases.

**Acceptance Scenarios**:

1. **Given** items from two sellers, **When** checkout is reviewed, **Then** availability, seller/shipment groups, item prices, shipping, applicable fees, and the overall payable total are visible before explicit payment authorization.
2. **Given** two buyers checking out the same unique item, **When** they attempt payment, **Then** at most one purchase succeeds and the other receives an availability explanation without a duplicate sale.
3. **Given** successful payment, **When** sellers prepare and ship items, **Then** each suborder exposes its own status and supported delivery choice, tracking, and shipping documentation.
4. **Given** confirmed delivery, **When** 24 hours pass without a dispute, **Then** payout becomes eligible; explicit earlier buyer acceptance may shorten the wait. Before either condition, payout is blocked.
5. **Given** a dispute filed before the inspection deadline, **When** payout would otherwise start, **Then** the transfer remains blocked pending resolution under the validated protection policy.
6. **Given** a completed €300 item sale, **When** commission is calculated, **Then** it is €9 excluding shipping, with a €291 baseline seller amount before separately disclosed fees or taxes.
7. **Given** a repeated payment, delivery, refund, or payout notification, **When** it is processed again, **Then** it does not cause duplicate charges, sales, refunds, or payouts.
8. **Given** a failed payment, delivery, or payout, **When** the user views the order, **Then** the correct failure or recovery status is shown and no unsupported completion is claimed.
9. **Given** an item requiring personal pickup, including a vehicle or bulky furniture, **When** the buyer chooses protected checkout, **Then** the order records personal pickup and requires both buyer and seller to confirm handover before starting the 24-hour inspection window; either confirmation alone is insufficient. Handover confirmation is distinct from optional early acceptance ending inspection.
10. **Given** a multi-seller cart with an item that becomes unavailable before payment, **When** availability is rechecked, **Then** KAPO identifies that item and offers its removal, displays the revised cart and total including recalculated shipping and fees, and proceeds only after the buyer confirms the revision. Declining does not initiate payment; any further availability or total change requires renewed confirmation.

### User Story 5 - Get alerts for a saved search (Priority: P2)

A buyer explicitly saves criteria and receives relevant alerts without continuously repeating searches.

**Why this priority**: Monitoring provides continuing value after an initial search.

**Independent Test**: Publish known matching listings against saved searches, including duplicates and paused searches.

**Acceptance Scenarios**:

1. **Given** displayed criteria, **When** the buyer confirms saving, **Then** My Searches contains an editable, pausable, deletable search; dismissing the offer creates nothing.
2. **Given** a €300 ceiling, **When** a €350 listing is approved, **Then** it produces no match notification even if semantically similar.
3. **Given** an active match, **When** notifications are delivered, **Then** there is one in-app alert per user/listing and no more than one matching email, respecting email preferences even if several searches match.
4. **Given** a paused/deleted search or an unavailable listing, **When** queued matches are evaluated, **Then** no further notification is sent solely for that search or stale listing.
5. **Given** missed processing or delivery failures, **When** service recovers, **Then** eligible matches are reconciled and retrying does not duplicate alerts.

### User Story 6 - Contact sellers and manage marketplace activity (Priority: P2)

Users chat directly, request optional writing or translation help, and manage activity in a personal Workspace.

**Why this priority**: Contact-based purchasing is part of the hybrid model and users need oversight of ongoing activity.

**Independent Test**: Seed conversations, listings, orders, and saved searches and test each user's private Workspace.

**Acceptance Scenarios**:

1. **Given** a listing, **When** a buyer contacts the seller, **Then** both can exchange messages and revisit history with delivery/read statuses, including after reconnection.
2. **Given** a draft message, **When** the user requests writing assistance or consents to SK/EN translation, **Then** the result can be reviewed before sending; no agent negotiates or pays autonomously.
3. **Given** a price offer, **When** the recipient accepts a current offer, **Then** the agreed terms are recorded separately from chat, both parties' approval is evidenced, and payment still requires an explicit buyer action.
4. **Given** a changed listing price/status or a superseded offer, **When** acceptance is attempted, **Then** invalid terms cannot silently create a purchase.
5. **Given** personal activity, **When** Workspace opens, **Then** the user can inspect listings, purchases, sales, searches, messages, and financial summaries; narrower screens retain these functions.
6. **Given** AI is unavailable, **When** users send manual messages or complete basic checkout, **Then** those journeys remain usable.

### User Story 7 - Resolve moderation and reputation issues (Priority: P2)

Participants see credible seller history, review verified transactions, and appeal moderation or inaccurate reviews.

**Why this priority**: Trust controls are necessary for a public marketplace.

**Independent Test**: Seed completed transactions and moderation cases with distinct participants and reviewers.

**Acceptance Scenarios**:

1. **Given** a verified transaction, **When** a participant reviews the other party, **Then** a 1–5 rating and written review are allowed with at most one primary review per party per transaction; unrelated users cannot review it.
2. **Given** a profile, **When** a buyer inspects it, **Then** registration date, successful sales, available reviews, and accurately labeled verification are shown; payment-method checks do not imply identity verification.
3. **Given** rejected or ambiguous content, **When** the owner views the decision or appeals it, **Then** reasons are available and a human reviewer can record the appeal outcome and any resulting publication change.
4. **Given** unavailable automated moderation, **When** a new listing is submitted, **Then** it stays pending until reviewed, rather than publishing automatically.

### User Story 8 - Use KAPO comfortably across devices (Priority: P2)

Users interact with a catalog-first Slovak/English marketplace and the Kapo capybara across desktop and mobile.

**Why this priority**: Responsive, accessible interaction enables the intended market to complete every journey.

**Independent Test**: Exercise representative screens at 1440, 1280, 1024, 768, and 390 pixel widths, with keyboard navigation and reduced motion.

**Acceptance Scenarios**:

1. **Given** a first visit, **When** the marketplace loads, **Then** Slovak and the warm dark theme are defaults; English and a light theme can be selected and retained.
2. **Given** desktop space, **When** the catalog is used, **Then** left navigation, central results, and right AI conversation coexist; after search begins, an introductory banner does not displace results.
3. **Given** a mobile viewport, **When** the assistant is opened, **Then** bottom navigation and a floating Kapo entry lead to a near-full-screen conversation while the catalog remains the main browsing view.
4. **Given** checkout or reduced-motion preferences, **When** the mascot appears, **Then** it never covers required controls, checkout keeps it collapsed by default, and static or reduced-motion behavior is available.
5. **Given** keyboard or assistive navigation, **When** users operate forms and dialogs, **Then** controls have usable labels, visible focus, readable contrast, and understandable validation errors.

### Edge Cases

- Contradictory search constraints trigger clarification; hard filters never silently relax. Malicious instructions inside listing text cannot override user intent, reveal private data, or authorize actions.
- A sold, withdrawn, rejected, or deleted listing is rechecked before a purchase or alert even when search results are stale.
- A listing with edits awaiting moderation remains viewable but cannot proceed through a new purchase or offer acceptance, including from a stale cart or open product page. Editing a listing does not alter terms already recorded on an existing order. A separate withdrawal or moderation restriction still overrides the prior version's visibility and availability.
- An unavailable cart item MUST NOT be silently removed and the remaining items charged. Before payment, the buyer must confirm the revised cart and total; declining or a further change prevents payment under the obsolete confirmation.
- Unsupported uploads and incomplete category attributes produce actionable errors without losing valid draft content.
- Repeated clicks and reconnects do not create duplicate messages, offers, payments, or financial movements.
- A payment whose outcome is unknown remains pending until reconciled; the buyer is not told to make a second payment blindly.
- Expired reservations release unpaid items according to a documented reservation duration established during planning.
- Locker placement, collection, partial delivery, uncollected parcels, and conflicting delivery reports use validated carrier-specific rules; uncertain delivery cannot start an unverified inspection clock.
- For personal pickup, missing or conflicting handover confirmations leave handover unconfirmed and do not start inspection or permit automatic payout; participants can raise a dispute for resolution.
- A dispute recorded before the deadline takes precedence over pending payout initiation; boundary times are authoritative and visible to the buyer.
- One seller's shipment failure does not falsely complete or cancel unrelated suborders. Partial cancellation/refund amounts follow the production-gated policy.
- Failed email delivery does not erase the in-app record; paused-search preferences are rechecked before delayed delivery.
- Exhausting guest AI allowance MUST NOT clear existing results, create an account, or block ordinary catalog browsing; requests beyond the allowance do not execute another AI search.
- Off-platform agreements receive no claim of KAPO payment protection or verified-transaction reputation without a verified platform transaction.

## Requirements *(mandatory)*

### Functional Requirements

Each requirement is accepted by demonstrating all its stated observable behaviors; the story references identify journey-level acceptance coverage.

- **FR-001 (Story 2)**: KAPO MUST offer one buyer-and-seller account with email/password registration, email verification, Google registration/sign-in, sign-out, and ownership-verified recovery.
- **FR-002 (Story 2)**: Account linking MUST require proof of ownership; an email match alone MUST NOT merge accounts or grant access. Google-only users MUST NOT receive a password implicitly.
- **FR-003 (Stories 2, 7)**: Private data and actions MUST be limited to authorized owners, participants, and permitted staff; account restrictions MUST prevent the corresponding actions.
- **FR-004 (Stories 1, 8)**: The marketplace MUST serve Slovakia in EUR, default to Slovak, and offer English across primary journeys and transactional communications.
- **FR-005 (Story 1)**: The catalog MUST support new and used goods across electronics, clothing, vehicles, furniture, and other configured categories, with category navigation, favorites, and relevance/newest/views/For You ordering. Cards MUST expose price, condition, and location.
- **FR-006 (Story 1)**: AI search MUST interpret and retain category, price bounds, condition, color, brand, shipping, geography, category attributes, and sorting across SK/EN turns, updating only requested criteria and refreshing results automatically.
- **FR-007 (Story 1)**: Exact results MUST satisfy all hard constraints and refer to real listings. Alternatives MUST be separately labeled with unmet constraints; unknown product facts MUST NOT be invented.
- **FR-008 (Story 1)**: Quick View and full product pages MUST provide photos, description/specifications, price, seller reputation, shipping information, favorites, buy/contact/offer actions, and contextual AI. Comparisons MUST use verified attributes; dismissing Quick View MUST preserve search context.
- **FR-009 (Stories 1, 6)**: Invalid AI requests MUST prompt clarification. AI failures MUST preserve prior usable state and offer retry; category browsing, manual messages, manual listing completion, and basic checkout MUST remain available.
- **FR-010 (Stories 1, 2)**: Basic recommendations MAY use views, favorites, and searches subject to privacy settings. Using AI conversation content or derived conversation signals for future recommendations MUST require separate explicit opt-in consent, disabled by default. Current-search context MUST remain usable regardless of that consent. Users MUST be able to withdraw conversation consent, disable personalization, and clear recommendation history; withdrawal MUST stop use of conversation-derived signals in subsequent recommendations, including previously derived signals. Conversation consent MUST NOT override a disabled personalization setting.
- **FR-011 (Story 5)**: Saved searches MUST require explicit confirmation and support viewing criteria, editing, pausing, resuming, and deletion.
- **FR-012 (Story 5)**: Only approved, currently available listings satisfying saved hard constraints MUST generate matches. Alerts MUST be deduplicated per user/listing, delivered in-app and by preference-controlled email, and reconciled after missed processing without repeated delivery.
- **FR-013 (Story 3)**: Sellers MUST be able to supply photos and text, answer missing category questions, inspect a continuously updated preview, save the draft explicitly, recover explicitly saved drafts, and correct suggested values. A draft MUST be created or updated only by an explicit save or a publication request. Invalid uploads MUST be rejected with an explanation.
- **FR-014 (Story 3)**: Pricing advice MUST show quick-sale, optimal-price, and negotiable-price options, distinguish asking prices from verified sale prices, and disclose low confidence when evidence is insufficient.
- **FR-015 (Stories 3, 7)**: Required category information and seller confirmation of the final content and price MUST precede moderation submission; only approved listings MUST become public. Owners MUST be able to edit or withdraw their listings, with changed public content subject to moderation. While submitted edits await review, the previous approved version MUST remain visible with a review label, but new purchases and offer acceptance MUST be blocked. Approved edits MUST replace that version; rejected edits MUST leave it unchanged and communicate the reason to the seller. Purchase eligibility MUST then be rechecked against the visible version's approval, availability, and any restrictions. Existing order terms MUST remain unchanged.
- **FR-016 (Story 6)**: Direct messaging MUST retain history and delivery/read state. Writing help and SK/EN translation MUST be user-requested or consented to, with user review before sending.
- **FR-017 (Story 6)**: Manual offers MUST record parties, amount, current version, and status separately from messages. Agreements MUST require both parties' approval, check current listing availability/terms, and never authorize payment implicitly.
- **FR-018 (Story 4)**: A cart MUST support multiple sellers, group orders and shipments by seller, and disclose the full item/shipping/fee total before the buyer explicitly authorizes payment. If an item becomes unavailable before payment, KAPO MUST identify it, offer removal, and require buyer confirmation of the revised cart and recalculated total before proceeding. Declining MUST NOT initiate payment; subsequent changes MUST require renewed confirmation.
- **FR-019 (Story 4)**: Item reservation and availability checks MUST prevent two successful purchases of a unique item. Failed or expired unpaid reservations MUST permit safe recovery without duplicate charges.
- **FR-020 (Story 4)**: Protected payments MUST use an approved licensed payment provider; KAPO MUST NOT hold customer funds itself or store payment-card details. Payment, refund, and payout repetition MUST have no duplicate financial effect.
- **FR-021 (Story 4)**: Each order MUST distinguish reserved, payment pending, paid, preparing, shipped, delivered, inspection, payout eligible, and completed/paid-out stages, plus cancellation, payment failure, refund, dispute, and payout failure where applicable. Personal pickup MUST use awaiting-handover and handover-confirmed stages instead of shipped and carrier-delivered stages.
- **FR-022 (Story 4)**: Supported Slovak shipping options MUST expose actual service availability, charges, address/pickup/locker choices where supported, shipping labels, and shipment tracking independently per shipment.
- **FR-023 (Story 4)**: The 24-hour inspection window MUST start at confirmed delivery under validated carrier rules or, for personal pickup, when both buyer and seller have confirmed handover. Handover confirmation alone MUST NOT constitute early acceptance ending inspection. Payout MUST require expiry or explicit earlier buyer acceptance, with no unresolved dispute and with provider eligibility in either case. This window MUST NOT be presented as limiting statutory rights.
- **FR-024 (Story 4)**: Buyers MUST be able to open a dispute, inspect its status, and obtain a recorded resolution; disputes opened before the deadline MUST block payout initiation under the validated payment arrangement. Unsupported protection arrangements MUST block launch of protected checkout.
- **FR-025 (Story 4)**: Commission MUST equal 3% of successfully completed item-sale value excluding shipping. Totals and seller proceeds MUST distinguish commission, shipping, and separately applicable fees/taxes. Refund and partial-cancellation treatment MUST follow the policy finalized before live checkout.
- **FR-026 (Story 7)**: Reputation MUST include 1–5 ratings, verified-transaction written reviews, one primary review per party/transaction, successful sales, registration date, and accurately labeled optional profile verification; users MUST have a route to dispute inaccurate reviews.
- **FR-027 (Stories 3, 7)**: Moderation MUST support approved, review-required, and rejected decisions, preserve reasons and the applied rule version, refer ambiguous cases to human review, and offer appeals with recorded outcomes. Unavailable moderation MUST leave listings pending.
- **FR-028 (Stories 2, 4, 5)**: Verification, recovery, saved-search, and order emails MUST use the recipient's supported language, have observable delivery status, and recover from transient failures without duplicates. Saved-search preferences MUST NOT suppress essential account or order notices.
- **FR-029 (Story 6)**: Workspace MUST provide private access to listings, orders, sales, saved searches, messages, and financial summaries, with responsive equivalents for tables. Future-only capabilities MUST NOT appear as usable controls.
- **FR-030 (Story 8)**: KAPO MUST provide dark/light themes, responsive catalog and Workspace layouts, keyboard-operable forms/dialogs, visible focus, readable contrast, and reduced-motion support across primary journeys.
- **FR-031 (Story 8)**: The warm charcoal/caramel identity and friendly 3D capybara MUST remain consistent. The mascot MUST support idle/thinking/searching/happy/alert/helper feedback and a static fallback without obstructing catalog or checkout controls.
- **FR-032 (Stories 2, 4, 7)**: Security-sensitive account actions, moderation decisions, dispute outcomes, and financial status changes MUST be auditable with actor, action, time, and outcome; private data MUST NOT be exposed through logs or AI responses to unauthorized users.
- **FR-033 (Stories 1–8)**: Recovery exercises MUST demonstrate that interrupted processing and restored records do not invent completed transactions, lose acknowledged financial state, or cause duplicate charges/payouts; operators MUST be alerted to payment, notification, and processing failures.
- **FR-034 (Stories 2, 6)**: AI MUST act only within the user's permissions. Publication, saved-search creation, message sending, agreed offers, and payment MUST retain their specified explicit human confirmation; listing text MUST NOT grant authority to the assistant.
- **FR-035 (Story 4)**: Protected checkout MUST support personal pickup in the MVP, including vehicles, bulky furniture, and other permitted items unsupported by carriers, subject to payment-provider eligibility. Checkout MUST identify personal pickup distinctly from carrier collection points and record each party's authenticated handover confirmation and time. Shipment tracking and labels MUST NOT be required for personal pickup.
- **FR-036 (Story 1)**: Signed-out visitors MUST be able to use conversational AI search within a configurable guest allowance. When exhausted, KAPO MUST explain the limit and offer sign-in or registration before further AI searches, while retaining results and access to category browsing and sorting. The allowance and reset policy MUST be established before beta and tested at the configured boundary.

### Key Entities *(include if feature involves data)*

- **Account and Profile**: One person acting as buyer/seller; sign-in identities, verification, restrictions, public reputation, language, and privacy preferences, including separate conversation-personalization consent and its grant/withdrawal history.
- **Category and Listing**: Seller-owned item with condition, EUR price, location, photos, category attributes, availability, draft, and publication/moderation status; separate approved public version and pending revision, with purchase eligibility suspended during revision review.
- **Favorite**: A user's retained interest in a listing.
- **Search Session and Criteria**: Conversation and accumulated hard constraints, ranking preferences, and active listing context.
- **Saved Search**: User-confirmed criteria and active/paused state used to identify eligible new listings.
- **Notification and Delivery Attempt**: User/listing or transactional notice, channel, preferences, delivery status, and duplicate-prevention history.
- **Conversation, Message, and Offer**: Participants, message history/read state, and separately recorded offer terms, version, consent, and validity.
- **Cart and Reservation**: Prospective items grouped by seller and temporary availability commitments before payment.
- **Order and Suborder**: Buyer commitment, seller/shipment grouping, item and shipping values, fees, and independent fulfillment states.
- **Payment, Refund, Commission, and Payout**: Authorized money movements, completed-sale commission, provider references, and reconciliation status.
- **Shipment, Personal Pickup, and Inspection**: Fulfillment method; destination and tracking for shipping, or buyer/seller handover confirmations and times for personal pickup; confirmed receipt evidence, inspection deadline, and separate early acceptance.
- **Dispute**: Buyer concern, affected order, supporting information, payout block, review, and resolution.
- **Review**: Verified transaction, author/recipient, 1–5 rating, text, and contested-review state.
- **Moderation Case, Decision, and Appeal**: Content under review, applicable rule, reason, reviewer, decision history, and appeal result.
- **Audit Record**: Authorized actor and outcome of a sensitive action at a recorded time.

## Success Criteria *(mandatory)*

### Measurable Outcomes

The approved design leaves beta targets unset. Numerical usability/performance targets below are provisional planning baselines, not claims of previously approved targets. Validate them in a controlled beta with a representative catalog, both languages, and recorded device/network conditions. Safety invariants apply to every tested case.

- **SC-001**: In at least 100 scripted searches split evenly between SK and EN, 100% of exact results meet hard constraints, no fabricated listing appears, and at least 85% of queries with known matches return a relevant item among the first five results, as assessed against labeled expected matches.
- **SC-002**: In 40 multi-turn search cases, all unmodified constraints survive refinements; at least 95% of successful search interactions show updated results within 5 seconds under a provisional load of 100 simultaneous active users.
- **SC-003**: In a study of at least 20 participants, at least 90% register and find a specified available item without staff help; at least 80% rate the search experience 4 or 5 out of 5.
- **SC-004**: At least 90% of 20 seller trials produce a complete reviewable draft within 5 minutes after photos are supplied; every published test listing has explicit seller confirmation and a moderation approval.
- **SC-005**: Across 100 saved-search match cases, 100% respect hard filters, no duplicate user/listing alert is delivered, and at least 95% of eligible matches appear in-app within 5 minutes of publication; fewer than 5% of alerts are judged semantically irrelevant against the labeled evaluation set.
- **SC-006**: At least 90% of 20 buyer trials complete a two-seller checkout without assistance within 3 minutes after starting checkout, excluding external identity/payment challenges; every trial shows a final total before payment consent.
- **SC-014**: All unavailable-item checkout cases display the revised cart and recalculated total; zero cases initiate payment for the remaining items without confirmation of that revision, including declined revisions and repeated availability changes.
- **SC-007**: All concurrency, duplicate-notification, and recovery acceptance cases produce zero double sales, duplicate charges, or duplicate payouts. All payout timing cases block premature payouts and all timely disputes block initiation until resolution.
- **SC-013**: All personal-pickup acceptance cases require both parties' handover confirmations before inspection begins; zero cases start inspection or release payout from one confirmation alone, and handover confirmation never silently ends inspection.
- **SC-008**: Every completed-sale test calculates 3% commission excluding shipping, including the €300/€9 example; all refund/partial-cancellation examples reconcile with the launch-approved policy before live payment activation.
- **SC-009**: All primary journeys pass at the five reference widths, in both themes, and with keyboard/reduced-motion operation; no required action is obscured by the mascot or a dialog.
- **SC-010**: All unauthorized-access, forged-review, account-linking, unconfirmed-action, and malicious-listing acceptance cases deny the prohibited action and expose no other user's private data.
- **SC-015**: All conversation-personalization consent cases exclude conversation content and derived signals from future recommendations before opt-in and after withdrawal; all corresponding current-search refinement cases remain usable. Global personalization disablement overrides conversation consent in every case.
- **SC-011**: During simulated AI outages, all manual messaging and basic checkout acceptance cases remain completable, saved drafts remain recoverable, and unreviewed content remains unpublished.
- **SC-012**: Before public beta, all launch gates below have recorded evidence and owners; payment/shipping recovery and backup restoration exercises pass without duplicate financial effects. Operational reporting exposes order completion, dispute incidence, notification failures, and AI cost per active user; their ongoing business thresholds are set in the beta plan.

## Assumptions

- **Scope**: This single feature covers the complete approved MVP, delivered in vertical slices. Story priority orders work; P2 does not mean excluded from MVP. The preserved project design remains the source for approved architecture and visual implementation decisions during planning.
- **Deferred scope**: Release 2 includes AI-led bargaining, deeper recommendation models, advanced Workspace action execution, auctions (including reserve prices, proxy bids, extensions, and bidder restrictions), expanded analytics, and scaling. MVP includes manual offers and optional drafting/translation; it does not expose nonfunctional future services or auction controls.
- **Browsing and ownership**: Public approved listings and limited conversational AI search are available before sign-in; exhausted guest AI allowance prompts sign-in or registration. Selling, private messaging, favorites, saved searches, checkout, and reviews require an account. Listings represent a single purchasable item unless a later approved extension adds stock quantities.
- **Transaction boundary**: Direct contact is supported, but off-platform deals do not automatically qualify for protected payment or verified reviews. Personal pickup paid through protected checkout is an on-platform transaction. No fees or tax treatment beyond the approved commission rule are invented here.
- **Persistence and presentation**: User-selected language/theme persist across visits where possible. Conversation-based personalization is off until separate opt-in; this does not disable current-search context. Withdrawing that consent stops recommendation use but does not itself define conversation deletion or retention. Search history clearing concerns recommendation data; transaction and dispute retention follow the reviewed policy rather than immediate blanket deletion.
- **Governance**: The existing constitution is an unfilled template and adds no ratified principles. Scope changes require a decision record against the approved design. Provisional success thresholds are assumptions to refine before beta.

### Dependencies and Production Launch Gates

These are explicitly unresolved items from the approved design. They do not prevent planning the agreed behavior, but affected live capabilities MUST remain disabled until their gate is resolved and reflected in detailed acceptance cases.

1. **Payment and financial policy**: Confirm provider eligibility and the protected-payment/payout model, including personal pickup and supported categories, enforceable dispute blocking, seller verification, fees, taxes, liability, cancellation/refund/dispute procedures, and the method for multi-seller payments and partial refunds. Validate handling of missing or conflicting personal-pickup confirmations. Record worked examples for mixed-success orders, fees, rounding, and refunds before live checkout. No candidate provider is considered finalized.
2. **Carrier fulfillment**: Verify carrier agreements, available services/prices, and authoritative delivery rules for lockers, collection, uncollected parcels, and partial delivery before enabling each shipping method.
3. **Policy and privacy**: Obtain reviewed prohibited-item rules, platform obligations, message/AI-data retention periods, and privacy handling. This spec records a review requirement and makes no assertion of legal compliance.
4. **Operations and capacity**: Select operating budgets, AI usage limits (including guest allowance and reset policy), load targets, reservation expiry, support ownership, recovery objectives, and beta alert thresholds; revise the provisional performance targets with evidence.
5. **Identity and communications**: Complete production Google sign-in configuration and transactional-email delivery validation for verification, recovery, orders, and alerts in both languages; development delivery must not send real user email.
6. **Brand and assets**: Check KAPO name/domain/trademark availability in Slovakia and the EU, localize the official SK/EN taglines, and verify mascot assets, animation feasibility, and licenses.
7. **Release evidence**: Record access-control, moderation, privacy, backup restoration, deployment recovery, and end-to-end purchase evidence in staging before a limited Slovak beta.

## Implementation Status Reconciliation (2026-12-11)

This section records how the current code relates to the agreed requirements above. It does not change, relax or replace any requirement, acceptance scenario or success criterion. Where the implementation differs from a requirement, the difference is listed as a defect or an open question, not as a new requirement.

**Baseline**: branch `fix/listing-gallery-tablet` at commit `d33b031` (based on `main` at `c41ae30`), plus uncommitted working-tree changes in 36 tracked files and several untracked files. The uncommitted work touches the seller editor (explicit draft save instead of autosave), draft-free AI listing assistance (`POST /api/v1/listing-drafts/assist`), a 504 `SEARCH_TIMEOUT` search response, search-panel feedback and motion styles (`frontend/src/app/presentation.tsx`, `frontend/src/styles/motion.css`, `tests/e2e/motion.spec.ts`). Statuses below describe the working tree and name uncommitted behavior where it matters.

**Verification run on 2026-12-11** (Windows host, Docker Desktop not running):

| Check | Result |
| --- | --- |
| `scripts/test/check.ps1 -Suite unit` | 89 passed |
| `scripts/test/check.ps1 -Suite contract` | 112 passed |
| `pytest tests/integration` without the Docker stack | 205 passed, 9 skipped (need `KAPO_TEST_SUPPLY`, Mailpit or pgvector), 5 failed only because they start Docker containers |
| `npm --prefix frontend run typecheck`, `npm --prefix frontend run test` | passed |
| Mocked Playwright suite on `test:serve` (:4175) | see the [verification record](#verification-record) below |
| Live journeys (:8080 / :18080), PostgreSQL/pgvector, Kafka, Mailpit, carriers | not rerun; earlier evidence is cited from `spec-kit/docs/release-evidence/` |

**Status legend**: **Implemented** — every observable behavior of the requirement exists and has passing local evidence (production gates may still be open). **Partial** — some behaviors exist; the gap is named. **Missing** — no runtime implementation. **Unverified** — code exists but no current passing evidence covers it.

### Requirement status

| FR | Status | Evidence | Remaining gap |
| --- | --- | --- | --- |
| FR-001 | Implemented (local) | `backend/identity/kapo/accounts.py`, `google.py`; `tests/integration/test_identity_api.py`, `test_identity_security.py`; [identity evidence](../../docs/release-evidence/identity.md) | Production Google and email delivery are launch gate 5. |
| FR-002 | Implemented (local) | Explicit linking in `backend/identity/kapo/google.py`; `tests/integration/test_identity_security.py` | — |
| FR-003 | Partial | Gateway strips forged headers (`backend/gateway/kapo/middleware.py`, `tests/unit/test_gateway.py`); owner checks in Identity, Marketplace, Commerce (404 for unrelated accounts, `tests/integration/test_commerce_orders.py`) and Messaging (`test_messaging_chat.py`) | Restrictions cover publishing only; reviews, disputes and offers do not exist to authorize. |
| FR-004 | Partial | SK default and EN UI, EUR integer cents, SK/EN account emails | No order or transactional emails; no complete bilingual copy audit. |
| FR-005 | Partial | `backend/marketplace/kapo/supply_catalog.py`, 16-category taxonomy (`frontend/src/app/categoryTaxonomy.ts`), favorites (`favorites.py`, `tests/integration/test_favorites.py`), sort tabs in `frontend/src/app/CatalogPage.tsx` | DEF-001 fixed 2026-12-11 for views (T172); relevance and For You use the recorded newest-first fallback. Remaining: catalog capacity evidence. |
| FR-006 | Partial | Criteria parsing and refinement in `backend/ai-search/kapo/understanding.py`, `refinement.py`, `conversations.py`; `tests/unit/test_search_understanding.py`, `test_search_matching.py`; 38/40 follow-ups in [search evidence](../../docs/release-evidence/search.md) | Independent SK/EN holdout, the conversational sort (T164), SC-001/SC-002 runs. |
| FR-007 | Partial | Hard filters, separately labeled alternatives (T168), hybrid lexical/pgvector index (`indexing.py`, `lexical.py`, `embeddings.py`); `tests/integration/test_indexed_search.py`, `test_search_quality.py` | Cached-result revalidation (T161); pgvector cases not rerun (need PostgreSQL). |
| FR-008 | Partial | Detail page with gallery, attributes, favorite, Kúpiť and "Message the seller" (`frontend/src/app/ListingDetailPage.tsx`); Quick View and comparisons (`CatalogPage.tsx`, `features/search/ListingComparison.tsx`) | No offer action; seller reputation is a placeholder (DEF-004). Quick View renders the same `ListingById` component, so it has the buy and message actions. |
| FR-009 | Partial | Search retry and preserved results (`features/search/SearchPanel.tsx`); manual chat works without AI | Basic protected checkout does not exist, so the checkout fallback cannot be accepted. |
| FR-010 | Partial | Consent and history controls (`backend/identity/kapo/privacy.py`, `features/privacy/PrivacySettings.tsx`); consumer in `backend/ai-search/kapo/recommendations.py` | History-clear acknowledgement (T166); SC-015 run (T061). |
| FR-011 | Partial | Explicit save (`features/searches/SaveSearchButton.tsx`), My Searches pause/resume/edit/delete (`MySearchesPage.tsx`), `backend/ai-search/kapo/monitor_api.py`; `tests/integration/test_monitoring.py` | No saved-search contract tests (T094); browser evidence for edit and delete is missing (T100); live test not rerun. |
| FR-012 | Partial | Hard-filter matching (`backend/ai-search/kapo/monitoring.py`), one KAPO-chat notice per user and listing, preference-controlled email (`backend/notifications/kapo/matches.py`), eligibility recheck before delivery | SC-005 100-case run; semantic relevance; provider-level email deduplication (T156). |
| FR-013 | Partial | Drafts, signed photo uploads, validation and preview (`backend/marketplace/kapo/drafts.py`, `media.py`, `frontend/src/app/MarketplaceSellPage.tsx`); `tests/integration/test_listing_drafts.py`, `test_listing_media.py` | Explicit save (Q-001, Option A) is in the uncommitted editor and `tests/e2e/seller-editor.spec.ts` passes (T171); real vision provider (T040). |
| FR-014 | Partial | Three strategies with asking and verified-sale provenance (`backend/ai-search/kapo/listing_assistant.py`, `pricing_evidence.py`) | Verified sales are synthetic; Commerce produces no completed sales yet. |
| FR-015 | Partial | Confirmed submission, pending revision, withdrawal (`backend/marketplace/kapo/publication.py`, `frontend/src/app/MyListingsPage.tsx`); purchase snapshot refuses unavailable items (`backend/marketplace/kapo/reservations.py`) | Offer acceptance does not exist; pending-revision blocking is proven only for the interim purchase request. |
| FR-016 | Partial | Persisted history, sent/delivered/read states, attachments (`backend/messaging/kapo/api.py`, `attachments.py`, `features/messaging/MessagesPage.tsx`); `tests/integration/test_messaging_chat.py` | Writing help and SK/EN translation are missing. |
| FR-017 | Missing | — | No manual offers. |
| FR-018 | Partial | Cart across sellers with versioned quote and reconfirmation (`backend/commerce/kapo/cart.py`), paid checkout creating one order per item (`checkout.py`), `/cart` page (`frontend/src/features/orders/CartPage.tsx`); `tests/integration/test_commerce_orders.py`, `tests/e2e/cart.spec.ts` | Orders are per item, not seller suborders; personal pickup is not offered in the cart. The interim single-item request (OBS-001) still runs beside it. |
| FR-019 | Partial | Seller acceptance holds the single unit; a second acceptance gets 409. Paid checkout holds every item before charging, releases them on a declined payment and keeps them on an unknown outcome until lookup settles it (`backend/commerce/kapo/checkout.py`, `tests/integration/test_commerce_orders.py`) | No reservation expiry; holds are taken item by item with compensation. |
| FR-020 | Partial | Labeled fake payment provider with idempotent charge and full refund when a paid order is declined or cancelled (`backend/commerce/kapo/payments.py`), enabled only in local and test profiles | No real or Stripe test-mode provider, no holding period, inspection or seller transfer; launch gate 1. |
| FR-021 | Partial | Order, shipment-registration and handover states; checkout attempt (reserving, paying, paid, failed, unknown), receipt, inspection, dispute, refund and seller-transfer fields (`backend/commerce/kapo/models.py`) | No single derived stage per order; personal pickup stages and payout failure are missing. |
| FR-022 | Partial | Packeta and GLS adapters, points, labels, status polling (`backend/commerce/kapo/carriers/`, `points.py`, `rates.py`); simulated carriers on the test stack | No carrier credentials or approved rates on Alpha; Q-003 on Slovenská pošta vs GLS. |
| FR-023 | Partial | 24-hour window from the buyer's confirmed receipt, started once; early acceptance separate; transfer only after expiry or acceptance with no open dispute (`backend/commerce/kapo/inspection.py`, `tests/integration/test_commerce_orders.py`) | Carrier delivery codes are not validated, so carrier delivery starts nothing; pickup handover is missing; fake provider only. |
| FR-024 | Partial | Buyer dispute before the deadline, status on the order page, staff resolution with a recorded note (`inspection.py`, `ProtectionPanel.tsx`, `DisputeConsole.tsx`, `tests/e2e/protection.spec.ts`) | Evidence uploads are missing; the validated payment arrangement (launch gate) is not in place. |
| FR-025 | Partial | 3% seller commission policy `kapo-commission-3pct-v1`; the seller transfer of a paid order is item price minus the commission; full refunds on decline, cancellation or a refund resolution | No ledger or accounting entries; partial-refund policy (T093) is not finalized. |
| FR-026 | Missing | Registration date and a reputation projection exist (`backend/marketplace/kapo/reputation.py`) | No reviews, review disputes or verified sale counts. |
| FR-027 | Partial | Exact-revision cases, human decisions, rule versions, pending on outage, optional local-model assessment (`backend/moderation/kapo/decisions.py`, `automation.py`); `tests/integration/test_moderation_decisions.py` | Appeals are missing. |
| FR-028 | Partial | Account and saved-search emails with attempts and retries (`backend/notifications/kapo/email.py`) | No order emails; production provider evidence (T156). |
| FR-029 | Partial | Separate pages for my listings with views, purchases, messages, saved searches and favorites | No unified Workspace; no sales list or financial summaries. |
| FR-030 | Partial | Two themes, responsive layout, five-width navigation test (`tests/e2e/navigation.spec.ts`) | Full accessibility audit (T130/T137); preference precedence (T158). |
| FR-031 | Partial | Static capybara art and tokens | Animated states, reduced-motion variants and licence review (T134/T135). |
| FR-032 | Partial | Audit/idempotency records (`packages/service-support/kapo_support/records.py`), immutable moderation decisions | Completeness check across account actions; no financial actions yet. |
| FR-033 | Partial | Outbox/inbox replay and ambiguous-outcome handling (`tests/integration/test_event_replay.py`, `test_records.py`) | Backup restore, financial reconciliation and operator alerts. |
| FR-034 | Partial | Explicit confirmation for publication, saved-search creation and message sending; AI proposals are suggestions | Offer and payment confirmations do not exist yet. |
| FR-035 | Missing | Listings can declare pickup; checkout tells the buyer to arrange it in Messages | No protected personal pickup or two-party handover. |
| FR-036 | Implemented (local) | Signed guest cookie and quotas in `backend/ai-search/kapo/limits.py` (10 guest successes/24 h, 30 attempts/IP/hour, 100 account successes/day), limit messages in `SearchPanel.tsx` | Approved allowance and reset policy are launch gate 4; abandoned quota reservations after process loss (T165) and concurrent guest-limit acceptance (T061) remain open. |

**Success criteria**: no SC-001–SC-015 is met yet. SC-001/SC-002 have synthetic offline measurements only; SC-003, SC-004 and SC-006 participant studies have not run; SC-005 has a small saved-search run; SC-007, SC-008, SC-013 and SC-014 depend on missing Commerce behavior; SC-009–SC-012 and SC-015 need the full runs named in tasks.md.

### Demos, stubs and simulations

These exist in the code and must not be counted as delivered behavior:

- **Legacy catalog previews**: `DemoListing` rows in `backend/marketplace/kapo/models.py` appear in the catalog only when `SEARCH_CATALOG_PREVIEWS` is on (test fixtures); their views order uses a stored `popularity` value, not counted views, and their detail returns placeholder reputation.
- **Simulated carriers**: `backend/commerce/kapo/carriers/simulated.py` with `test_rate_card.json`, labeled TEST and allowed only in local and test profiles.
- **Fake providers**: `PROVIDER_MODE=fake` and `AI_MODEL=fake` adapters (`packages/service-support/kapo_support/adapters.py`, `tests/fixtures/providers.py`); the offline SK/EN parser is the default search interpreter, Ollama models are optional.
- **Synthetic pricing evidence**: verified-sale comparables come from labeled fixtures (`backend/ai-search/kapo/pricing_evidence.py`).
- **Mailpit**: local SMTP sink; acceptance there is not recipient delivery.

### Defects

- **DEF-001 (FR-005, fixed 2026-12-11 by T172)**: the views, relevance and For You catalog sorts give every approved listing the same rank (`backend/marketplace/kapo/supply_catalog.py`, `public_items`), so they fall back to newest-first. Counted daily views exist (`ListingView`, `POST /api/v1/listings/{id}/views`) but only feed the seller dashboard, contrary to [catalog view counting](../../docs/decisions/catalog-view-counting.md).
- **DEF-002 (FR-008, withdrawn 2026-12-11)**: first reported as missing Quick View actions; Quick View renders `ListingById` from `frontend/src/app/ListingDetailPage.tsx`, so buy and message actions are present. Not a defect.
- **DEF-003 (FR-029)**: future Workspace areas (sales, financial summaries) have no page, and orders for sellers are reachable only through Messages cards.
- **DEF-004 (FR-008, FR-026)**: seller reputation on detail pages is a placeholder (`review_count=0`, `completed_sales=0`) for preview rows and has no review source for approved rows.

### Open questions

Answers recorded on 2026-12-11 in [MVP scope decisions](../../docs/decisions/mvp-scope-2026-12.md): Q-002 keep the interim flow and build protected checkout beside it; Q-003 approved (GLS replaces Slovenská pošta); Q-004 polling accepted for the MVP. Q-001 was answered with Option A: drafts save only on explicit save; FR-013 and US3 AC1/AC5 were updated in the 2026-12-11 clarification session.

- **Q-001 (FR-013, US3 AC1/AC5)**: the uncommitted seller editor saves drafts only on "Save draft" (`tests/e2e/seller-editor.spec.ts`). The requirement asks for a draft that updates as questions are answered and survives an interrupted session. Confirm whether explicit save replaces autosave (spec change through the specify workflow) or whether unsaved edits must still be recoverable.
- **Q-002 (FR-018–FR-025, FR-035)**: the shipped interim flow is a single-item purchase request without payment (OBS-001). Confirm whether it remains an interim surface until protected multi-seller checkout, or whether the MVP scope changes.
- **Q-003 (FR-022, plan)**: the plan names Packeta and Slovenská pošta; GLS Slovakia was implemented instead and DPD rejected ([decision](../../docs/decisions/single-item-ordering.md)). Confirm the carrier set.
- **Q-004 (FR-016)**: chat delivery uses polling (4 s / 10 s), not the planned Channels WebSocket replay. Confirm polling is acceptable for the MVP.

### Observed behavior needing confirmation

Implemented behavior that the older specification does not describe. It needs product confirmation before it becomes a requirement:

- **OBS-001**: single-item purchase request — buyer sends a request with a delivery method, seller accepts with parcel size or declines in Messages, seller can cancel before handover; no payment ([decision](../../docs/decisions/single-item-ordering.md), [evidence](../../docs/release-evidence/single-item-ordering-2026-12-07.md)).
- **OBS-002**: KAPO system chat pinned above direct chats; saved-search matches arrive there ([decision](../../docs/decisions/listing-chat.md)).
- **OBS-003**: chat attachments (photos re-encoded, macro-free documents, 10 MB) and twelve stickers.
- **OBS-004**: AI search history with rename, delete and restore (`backend/ai-search/kapo/history_api.py`, `features/search/SearchHistoryPage.tsx`).
- **OBS-005**: photo-based search and grounded site answers in the assistant (`visual_search.py`, `site_assistant.py`) and a local-model review that replaces indexed results (`POST /api/v1/search/sessions/{id}/review`).
- **OBS-006**: seller dashboard with daily view statistics and permanent deletion of own listings (`backend/marketplace/kapo/api/seller_dashboard.py`).
- **OBS-007**: optional local-model moderation assessment before human review (`backend/moderation/kapo/automation.py`, `ollama.py`).
- **OBS-008** (uncommitted): AI listing assistance before a draft exists (`POST /api/v1/listing-drafts/assist`) and a 504 `SEARCH_TIMEOUT` response.

### Verification record

The mocked Playwright suite ran on 2026-12-11 against `npm --prefix frontend run test:serve` with the system Chrome (`KAPO_E2E_CHANNEL=chrome`; the bundled Playwright browser is not installed). Result: 41 passed, 24 skipped (live journeys need the :18080 test stack and `KAPO_E2E_LIVE_*`), 4 failed:

- `tests/e2e/identity.spec.ts` (privacy commands) and `tests/e2e/moderation-queue.spec.ts` (reviewer decision): the expected confirmation text is shown, but the uncommitted search panel adds a second `role="status"` region, so the page-wide status locator is ambiguous. Tracked as T175.
- `tests/e2e/seller-editor.spec.ts` (both cases): the uncommitted explicit-save editor and its tests do not agree yet; the draft buttons the tests wait for never appear. Tracked with Q-001 in T171.

Later on 2026-12-11 T175 scoped the status locators and T171 updated the seller-editor spec to the signed-in My listings flow; all four specs then passed.
