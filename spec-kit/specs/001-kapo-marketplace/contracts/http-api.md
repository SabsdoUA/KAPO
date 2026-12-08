# HTTP interface contracts — KAPO MVP v1

Design contract for the future implementation; no endpoint exists yet. Public base `/api/v1`; internal base `/internal/v1` is not exposed by the public gateway. JSON UTF-8, ISO-8601 UTC times, UUID IDs and integer EUR cents. All operations validate field lengths/types, reject unknown command fields, and enforce actor authorization on the server. Shared data definitions are in ../data-model.md. Implement machine-readable OpenAPI and generated client schemas from these contracts during the foundation slice; contract fixtures are committed with the first implementation.

## Common request and response rules

- Browser sessions use Secure/HttpOnly/SameSite cookies and CSRF tokens on unsafe methods. Guest AI uses a signed anonymous cookie, not an arbitrary client-supplied guest ID. OAuth redirect uses state/nonce/PKCE rather than a generic CSRF header.
- Public reads are available only for approved visible data. All other routes require owner/participant/staff rights as listed. Internal endpoints require service authentication plus signed user context where acting for a user. Reject forged gateway headers from browsers.
- `Idempotency-Key` required for side-effect POSTs (publish, message, offer, checkout, payment, pickup confirmation, dispute, refund, transfer). Unique scope is actor + route + key. Same key/body returns the same result; same key/different body returns 409 `IDEMPOTENCY_CONFLICT`. Pending duplicate returns 202 with the same operation ID. Persist keys durably for financial commands.
- Versioned updates use `If-Match` with the current aggregate version. Missing precondition: 428; stale version: 412. Critical commands also carry quote/offer/revision identifiers. Never resolve conflicts with last-write-wins.
- Success: 200 read/update/replayed result; 201 created; 202 durable pending operation; 204 delete/signout. Error body `{code,message,field_errors?,retryable,correlation_id,current_version?,action?}`. 400 malformed, 401 unauthenticated, 403 unauthorized, 404 absent or private resource, 409 domain conflict, 422 invalid content, 429 quota, 503 unavailable dependency.
- Domain codes: `LISTING_UNAVAILABLE`, `LISTING_UNDER_REVIEW`, `ACTIVE_RESERVATION`, `QUOTE_CHANGED`, `QUOTE_EXPIRED`, `OFFER_INVALID`, `PAYMENT_OUTCOME_UNKNOWN`, `INSPECTION_NOT_STARTED`, `DISPUTE_BLOCKS_TRANSFER`, `GUEST_AI_LIMIT_REACHED`, `POLICY_GATE_CLOSED`. User errors are localized SK/EN; codes remain stable.
- Lists use opaque cursor pagination, default 24 and max 100, with `{items,next_cursor}`. Private responses are not publicly cached. Dates/prices remain machine-readable independent of translated display strings.
- Correlation ID propagated across calls/events; do not log secrets or raw conversations. Enforce rate limits on auth, upload, search and messaging. Current usage-limit settings are test-readable in nonproduction, not security bypasses.

## Shared representations

| Type | Required fields / validation |
|---|---|
| Money | `{currency:"EUR",amount_cents:integer>=0}`; totals computed server-side |
| ListingSummary | id, revision_id, version, title, price, condition, location, image_url, seller summary, review_pending, purchase_eligible, fulfillment_options |
| ListingDetail | Summary plus description, validated attributes, gallery, category, seller reputation, shipping/pickup availability; unknown attributes explicitly absent/null |
| SearchCriteria | query?, category_id?, min/max_cents?, condition[], brand?, color?, geography?, fulfillment[], attributes{}, sort(relevance/newest/views/for_you). The optional query contains the lexical search terms. Conflicting bounds return clarification. |
| SearchResult | session_id, version, criteria, exact_matches[], alternatives[{listing,unmet_constraints[]}], clarification?, saved_search_offer?, usage{remaining,reset_at}; all listings grounded in Marketplace IDs |
| Draft | id, version, photos[], proposed_fields{}, confirmed_fields[], missing_required[], pricing_advice[]; pricing evidence distinguishes asking vs verified sold, confidence low/normal |
| Offer | id, version, listing_revision_id, buyer_id, seller_id, proposer_id, price, expires_at, status, acceptance_evidence; no private R2 bargaining limits |
| Quote | id, version/hash, cart_version, expires_at, items[{listing_id,revision_id,offer_id?,seller_id,amount}], fulfillment_groups[], shipping_total, fees[], total, policy_version, requires_confirmation |
| OrderView | id, total, payment_state, suborders[{id,seller_id,items,fulfillment,status,inspection_deadline?,dispute_status,transfer_status,bank_payout_status?}]; only actor-appropriate financial details |
| Operation | id, state(pending/succeeded/failed/unknown), resource_id?, status_url, retryable; unknown does not instruct a new financial action |

## Identity, privacy and profiles

| Method / path | Authorization | Input → output / behavior |
|---|---|---|
| POST /auth/register | Guest | email,password,locale → pending-verification account; non-enumerating duplicate response |
| POST /auth/verify-email | Challenge holder | purpose-bound token → verified account; one-time token |
| POST /auth/login | Guest | email,password → session; rate-limited non-enumerating failures |
| POST /auth/logout | Session | revoke current session → 204 |
| POST /auth/recovery | Guest | email → generic accepted notice; never reveal registration method |
| POST /auth/reset-password | Challenge holder | verified recovery token,new_password → credential reset/revocation; Google-only ownership verification required |
| GET /auth/google/start | Guest or session | purpose login/link, safe return path → provider redirect with PKCE/state/nonce |
| GET /auth/google/callback | OAuth state holder | code,state → validated identity/session or explicit ownership-link-required result; no email auto-merge |
| GET /me | Session | → private account/preferences/restriction summary |
| GET /me/profile | Owner | → private editable profile and current revision |
| PATCH /me/profile | Owner + CSRF | Profile fields and revision → updated profile. Stale revisions or duplicate usernames return 409 |
| GET /me/profile/avatar | Owner | → sanitized JPEG or 404 |
| HEAD /me/profile/avatar | Owner | → avatar status and headers |
| PUT /me/profile/avatar | Owner + CSRF + If-Match | JPEG, PNG or WebP up to 4 MiB → updated profile |
| DELETE /me/profile/avatar | Owner + CSRF + If-Match | → updated profile after avatar removal |
| PATCH /me/preferences | Owner + If-Match | locale,theme,personalization_enabled,conversation_opt_in → new version; affirmative opt-in records consent purpose/policy |
| DELETE /me/recommendation-history | Owner | → deletion operation; immediate exclusion from recommendation retrieval |
| GET /profiles/{user_id} | Public | → public trust/registration/reviews only |
| POST /me/profile-verification | Owner | verification request/evidence refs → pending review; never accepts client-asserted verified status |

Withdrawal of conversation opt-in prevents further use of both stored and newly derived conversation features. AI/Search requests fail closed for conversation personalization if consent cannot be verified, while current search context remains usable.

## Listings, search and saved searches

| Method / path | Authorization | Input → output / behavior |
|---|---|---|
| GET /categories | Public | → localized categories/attribute definitions |
| GET /listings | Public | category/sort/cursor → visible ListingSummary list |
| GET /listings/{id} | Public for visible | → current approved ListingDetail, pending-edit marker |
| POST /listing-drafts | Seller | category?,description? → Draft |
| GET /listing-drafts | Owner | → saved drafts with version and last update |
| GET /listing-drafts/{id} | Owner | → recoverable Draft and image validation state |
| GET /me/listings | Seller | state/cursor → own drafts, published, pending-review, withdrawn and sold listing summaries |
| GET /me/listings/dashboard | Seller | cursor → own listings with current content, cover photo, status and 30 days of daily views and favorites |
| POST /me/listings/{id}/status | Owner + If-Match | action pause/resume/mark_sold/mark_available → listing version; invalid transition 409 |
| DELETE /me/listings/{id} | Owner | → 204; permanently removes revisions, statistics, favorites and photos; reserved listing 409 |
| POST /listings/{id}/views | Guest/user | → 204; one view per visitor and day for a visible listing, seller excluded |
| PATCH /listing-drafts/{id} | Owner + If-Match | editable fields/confirmed values → Draft; autosave conflict retains user's unsaved text |
| POST /listing-drafts/{id}/images | Owner | validated upload metadata → short-lived restricted upload URL and image ID |
| POST /listing-drafts/{id}/images/{image_id}/complete | Owner | → validation pending; bytes decoded/scanned before usable |
| DELETE /listing-drafts/{id}/images/{image_id} | Owner | If-Match → updated draft; submitted revisions keep their photos |
| POST /listing-drafts/assist | Owner | message,unsaved fields → suggestions for a form not yet saved; stores nothing |
| POST /listing-drafts/{id}/assist | Owner | message,photo IDs,draft_version,optional unsaved fields → proposed Draft; stores nothing, no publication |
| POST /listing-drafts/{id}/submit | Owner + If-Match | confirmed_revision_hash,explicit_confirmation=true → moderation case; missing fields 422, active reservation 409 |
| POST /listings/{id}/withdraw | Owner + If-Match | reason → withdrawn or cancellation-pending if payment hold exists |
| PUT /favorites/{listing_id} | User | → saved favorite (idempotent) |
| DELETE /favorites/{listing_id} | Owner | → 204 |
| GET /favorites | Owner | → visible favorite list with unavailable state where needed |
| POST /search/sessions | Guest/user | locale → owned session/version/guest allowance |
| POST /search/sessions/{id}/turns | Session owner + version | message,active_listing_id?,defer_review? → SearchResult or explicit clarification; model timeout retains last result; defer_review returns indexed results with model_review_pending |
| POST /search/sessions/{id}/review | Session owner + version | → SearchResult of the latest turn judged by the local model, same version; 409 when nothing is pending, indexed results kept when the model gives no answer |
| POST /search/comparisons | Guest/user | listing_ids (max 4),session_id? → verified fact comparison with unknowns labeled |
| GET /search/models | Signed-in user | Configured search and listing assistant models |
| GET /search/history | Signed-in owner | q?, cursor? → conversation titles and last activity, newest first |
| GET /search/history/{id} | Signed-in owner | cursor? → ordered message and reply pairs, plus current search context on the first page |
| PATCH /search/history/{id} | Signed-in owner | title → rename the conversation; returns the updated history entry |
| DELETE /search/history/{id} | Signed-in owner | Remove the conversation, criteria and messages |
| POST /saved-searches | User | criteria,explicit_confirmation=true → active saved search; no implicit creation from empty results |
| GET /saved-searches | Owner | → saved criteria/state/version |
| PATCH /saved-searches/{id} | Owner + If-Match | criteria and/or state(active/paused) → new version |
| DELETE /saved-searches/{id} | Owner | → terminal deleted state and suppression of pending delivery |

Turn updates apply a validated field patch: omitted fields are unchanged; explicit removals clear fields. Price/location/category hard filters are never relaxed in exact results. Quota exhaustion returns 429 with code, remaining=0, reset time and sign-in action; no new model call. Every result includes authoritative eligibility where an action is offered; action endpoints always recheck.

## Messaging and offers

| Method / path | Authorization | Input → output / behavior |
|---|---|---|
| POST /conversations | User | listing_id → buyer/seller conversation; no self-buy conversation |
| GET /conversations | Participant | → private conversation list |
| GET /conversations/{id}/messages | Participant | after_sequence/cursor → ordered persisted history |
| POST /conversations/{id}/messages | Participant | client_message_id,text,explicit_confirmation → durable Message with sequence; later realtime fan-out |
| POST /conversations/{id}/assist | Participant | draft,purpose(write/translate),target_language?,consent → draft suggestion only |
| PUT /conversations/{id}/read | Participant | last_read_sequence → monotonic cursor |
| POST /conversations/{id}/offers | Participant | listing_revision_id,price,expires_at,explicit_confirmation → Offer; creation confirms proposer terms |
| GET /conversations/{id}/offers | Participant | → versioned offer history/current status |
| POST /offers/{id}/accept | Counterparty + If-Match | explicit_confirmation → accepted current offer or 409; does not pay/reserve |
| POST /offers/{id}/reject | Counterparty + If-Match | → rejected |
| POST /offers/{id}/withdraw | Proposer + If-Match | → withdrawn |

Accepted offers are buyer-bound and version-bound. Checkout verifies the stored agreement through an authenticated service call; client-supplied discount fields are ignored/rejected.

## Cart, checkout and fulfillment

| Method / path | Authorization | Input → output / behavior |
|---|---|---|
| GET /cart | Buyer | → cart/version and eligibility hints |
| PUT /cart/items/{listing_id} | Buyer + cart If-Match | offer_id? → new cart version; no reservation |
| DELETE /cart/items/{listing_id} | Buyer + cart If-Match | → new cart version |
| POST /checkout/quotes | Buyer | cart_version,fulfillment choices,destination refs → Quote or proposed revision with unavailable item reasons |
| POST /checkout/attempts | Buyer | quote_id,quote_hash,confirmed_cart_version,explicit_confirmation → durable attempt/Operation after reservation, or 409 QUOTE_CHANGED/EXPIRED |
| POST /checkout/attempts/{id}/payment | Buyer | explicit_payment_confirmation=true,provider_token/reference → provider action/Operation; never raw card data |
| GET /checkout/attempts/{id} | Buyer | → reconciled operation/payment status |
| POST /checkout/attempts/{id}/cancel | Buyer | → pending cancellation; release inventory only after safe provider outcome |
| GET /orders | Buyer/seller | role filter → owned OrderViews |
| GET /orders/{id} | Participant | → authorized OrderView; seller sees only own suborders |
| POST /suborders/{id}/shipments | Seller | chosen carrier/service/parcel data → label operation; quoted fulfillment validated |
| GET /shipments/{id} | Participant | → authorized tracking/label links |
| POST /suborders/{id}/pickup-confirmations | Buyer or seller | explicit_confirmation=true → actor's confirmation and combined state; actor role derived from session |
| POST /suborders/{id}/inspection-acceptance | Buyer | explicit_early_acceptance=true → eligibility evaluation; confirmed receipt required, does not override dispute |
| POST /suborders/{id}/disputes | Buyer | affected_item_ids,reason,evidence refs → persisted open dispute and transfer block |
| GET /disputes/{id} | Participant or permitted staff | → authorized status/evidence/outcome |
| GET /me/finances | Seller | → own allocations, commission, transfers and bank payout states |

### Checkout conflict example

A quote includes items A and B. Before reservation B becomes unavailable. The attempt returns `409 QUOTE_CHANGED` with unavailable B and a proposed replacement quote showing A, recalculated shipping/fees and new total. This response does not confirm the quote, mutate paid orders or initiate payment. The buyer must explicitly accept the new quote/hash; declining leaves checkout unpaid. Another change repeats this process. No old consent is reused.

### Pickup and inspection boundary

The second valid handover confirmation records receipt and starts the 24-hour timer. Duplicate requests return the original timestamp. A seller cannot confirm as the buyer. Early acceptance is a different route requiring buyer action. Missing confirmation leaves pickup unconfirmed with dispute support. Server clock decides deadlines, not device time. The browser cannot change an inspection deadline or transfer state.

## Trust, notifications and operations

| Method / path | Authorization | Input → output / behavior |
|---|---|---|
| POST /order-items/{id}/reviews | Verified participant | rating 1..5,text → one primary review per party/item transaction |
| GET /profiles/{id}/reviews | Public | → visible verified reviews |
| POST /reviews/{id}/disputes | Affected user | reason → review dispute |
| GET /notifications | Owner | → in-app notices/read state |
| PUT /notifications/{id}/read | Owner | → idempotent read state |
| PATCH /me/notification-preferences | Owner + If-Match | saved_search_email_enabled → preferences; cannot disable essential account/order notices |
| GET /me/notification-preferences | Owner | Current email preference and version for updates |
| GET /moderation/cases/{id} | Content owner or reviewer | → reason/status/appeal route; private evidence restricted |
| POST /moderation/cases/{id}/appeals | Content owner | grounds → appeal |
| GET /ops/moderation/cases | Moderator | queue filters → review queue |
| POST /ops/moderation/cases/{id}/decisions | Moderator + If-Match | revision_id,outcome,reason,rule_version → audited decision |
| POST /ops/appeals/{id}/decisions | Appeal reviewer | outcome,reason → superseding audited decision |
| POST /ops/disputes/{id}/resolution | Dispute reviewer | decision,policy_version,allocation adjustments → recorded resolution/refund operation; separate finance permission for money movement |
| POST /ops/review-disputes/{id}/resolution | Reviewer | outcome,reason → audited review visibility result |
| POST /ops/users/{id}/restrictions | Authorized staff | scope,reason,expiry → audited restriction |
| POST /ops/refunds | Finance permission | affected allocation IDs,amounts,reason,policy_version → durable refund operation |

## Internal authority interfaces

| Route | Caller → owner | Required behavior |
|---|---|---|
| POST /internal/v1/identity/authorize | Services → Identity | actor,action,resource context → current permissions/restrictions/consent version; deny or fail closed on sensitive uncertainty |
| POST /internal/v1/listings/eligibility | Search/Messaging/Commerce → Marketplace | listing IDs/revisions → authoritative visibility, purchase state and current version |
| POST /internal/v1/reservation-batches | Commerce → Marketplace | attempt_id,buyer,quote hash,items with revision/agreed-price proof,expiry → atomic all-or-none batch |
| POST /internal/v1/reservation-batches/{id}/payment-hold | Commerce → Marketplace | attempt/version → durable non-expiring unresolved-payment hold |
| POST /internal/v1/reservation-batches/{id}/consume | Commerce → Marketplace | verified paid-operation ref → consumed once |
| POST /internal/v1/reservation-batches/{id}/release | Commerce → Marketplace | confirmed cancellation/failure evidence or unpaid lease expiry → release only safe state |
| GET /internal/v1/offers/{id}/checkout-terms | Commerce → Messaging | buyer/version → accepted price/revision or invalid |
| POST /internal/v1/transactions/review-eligibility | Marketplace → Commerce | item,author → verified completion/recipient or denial |
| POST /internal/v1/saved-searches/delivery-eligibility | Notifications → AI/Search | candidate search versions/listing/user → any active qualifying source or suppression |
| POST /internal/v1/moderation/decisions/apply | Moderation → Marketplace | decision ID,revision,outcome,version → guarded publication update |

Webhook endpoints `/integrations/v1/payments/{provider}/events` and `/integrations/v1/carriers/{carrier}/events` are outside session authentication; require verified provider signature/authentication, replay checks and durable inbox acceptance before 2xx. If a carrier lacks trustworthy callbacks, use authenticated polling and store observation evidence. Never accept a caller-supplied delivered or paid flag without adapter verification.
