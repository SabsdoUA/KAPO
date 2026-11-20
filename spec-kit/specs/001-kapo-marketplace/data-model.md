# Data Model: KAPO MVP

Companion to spec.md and plan.md. Logical design only; migrations are implementation work. All IDs are UUIDs unless stated; timestamps are UTC, shown in the user's locale. Money is a nonnegative integer in EUR cents; totals never use binary floating point. Mutable aggregates have a monotonically increasing integer version. Foreign keys apply only inside an owning service database; cross-service references are opaque IDs validated by commands/events.

## Identity ownership

| Entity | Fields and constraints |
|---|---|
| User | id, normalized unique email, optional password_hash, email_verified_at, status(active/restricted/closed), language(sk/en), created_at; Google-only password unusable |
| ExternalIdentity | id, user_id, issuer, subject, linked_at; unique(issuer,subject); email is a claim, not linkage key |
| Session | id/token hash, user_id, created/expires/revoked times, last_auth_at; server-managed, revocable |
| VerificationChallenge | user_id, purpose, token_hash, expires_at, used_at, attempts; single use and purpose-bound |
| PrivacyPreferences | user_id unique, personalization_enabled, conversation_opt_in default false, consent_version, updated_at |
| ConsentRecord | id, user_id, purpose, granted/withdrawn, policy_version, occurred_at; append-only history |
| Restriction | user_id, action_scope, reason, effective_from/until, staff_actor; enforced by action, not just hidden UI |
| ProfileVerification | user_id, kind, status, verified_at, evidence_ref private; never conflates payment instrument with identity |

Identity owns access decisions; public profile projection contains no private email or verification evidence. Withdrawing conversation consent immediately excludes past derived signals from subsequent recommendation requests; deletion is separately scheduled under the reviewed retention policy.

## Marketplace ownership

| Entity | Fields and constraints |
|---|---|
| Category | id, parent_id, localized labels, attribute_schema_version, allowed fulfillment modes; acyclic hierarchy |
| Listing | id, seller_id external, category_id, published_revision_id nullable, pending_revision_id nullable, version, visibility, inventory_state, active_hold_id, created_at; one purchasable unit |
| ListingRevision | id, listing_id, revision_number, title/description, price_cents, condition(new/used), location, attributes, fulfillment_options, moderation_state; unique(listing_id,revision_number); submitted revision immutable |
| ListingImage | id, revision_id, private original_ref, sanitized derivative_ref, mime, bytes, checksum, position, validation_state; public only after validation/approval |
| Draft | listing_id, owner_id, draft_version, proposed content, confirmed_fields, updated_at; autosave compare-and-swap prevents lost edits |
| Favorite | user_id external, listing_id, created_at; unique(user_id,listing_id) |
| ReservationBatch | id, buyer_id, checkout_attempt_id unique, quote_hash, expires_at, state; owns Reservation rows |
| Reservation | id, batch_id, listing_id, revision_id, agreed_price_cents, offer_id nullable, state, version; at most one active reservation/payment hold per listing |
| Review | id, transaction_item_id external, author_id, recipient_id, rating 1..5, text, status, created_at; unique(transaction_item_id,author_id); Commerce confirms eligible completed transaction and parties |
| ReviewDispute | id, review_id, requester, reason, status, reviewer, outcome; audited |

Public visibility and purchase eligibility are separate. `purchase_eligible` is derived from approved visible revision, no pending review, available inventory, allowed seller/category and no restriction. A moderation restriction can hide even an older approved version.

### Listing and reservation transitions

- Draft → submitted → approved/published, review_required or rejected. Automated moderation outage leaves submitted/review_required. Appeals can create a superseding decision for the same immutable revision.
- Existing published listing + edit submission → previous approved revision visible, pending revision private, purchase blocked. Approval swaps public pointer atomically; rejection clears pending pointer but preserves the old revision. Recheck availability/restrictions before restoring purchase eligibility.
- Edit submission and reservation creation lock the same Listing row. Active reservation/payment hold rejects submission with conflict; private draft saving remains available. Existing orders retain purchased snapshots regardless of later edits.
- Reservation batch creation locks sorted listing IDs in one Marketplace transaction and succeeds for all requested items or none. Quote revision, price, buyer-bound accepted offer and eligibility must match.
- Reservation: reserved → payment_hold → consumed; reserved → expired/released; payment_hold → released only after confirmed payment failure/cancellation. An unknown provider result stays held for reconciliation.
- No network call occurs inside row-lock transactions. Saga commands are idempotent; timeout does not imply failure. An expired reserved lease cannot be upgraded; a consumed reservation cannot be released into available inventory automatically.
- Withdrawal with a payment hold cannot invalidate an already-started payment silently; it requests cancellation through Commerce and leaves the hold until outcome resolves. A sold listing remains unavailable even if a stale event claims publication.

## AI/Search ownership

| Entity | Fields and constraints |
|---|---|
| SearchSession | id, owner_user_id or guest_session_hash, locale, criteria_version, active_listing_id, context, expires_at; owner check on every access |
| SearchCriteria | session_id, version, category, price_min/max_cents, condition_set, color, brand, shipping/pickup, geography, validated_attributes, sort; min <= max; explicit field removal separate from omitted fields |
| ListingProjection | listing_id unique, source_version, approved_revision_id, typed filters, verified attributes, eligible flag, indexed_at; source facts only |
| ListingEmbedding | listing_id, revision_id, model_version, dimensions, vector; current approved revision only |
| SavedSearch | id, user_id, criteria_snapshot, version, state(active/paused/deleted), created_at, last_reconciled_at |
| MatchCandidate | saved_search_id, saved_search_version, listing_id, listing_version, score, evidence, state; unique(search,search_version,listing,listing_version); delivery eligibility rechecked |
| RecommendationSignal | id, user_id, source_kind, source_ref, consent_version, derived_at, expires_at; conversation-derived signals require current opt-in during both generation and use |
| GuestUsage | guest_hash, window_start, successful_turns, pending_slots, expires_at; durable quota authority with atomic reservation/settlement; Redis may accelerate abuse limits |

Model output creates proposals, not facts. A failed model turn releases its pending successful-turn slot but retains the abuse attempt count. A signed guest identity does not prevent cookie-reset evasion: an additional coarse network limit applies. Login does not implicitly grant conversation-personalization consent or move other guests' search data.

SavedSearch deleted is terminal for delivery. Notification candidate references allow pause/edit checks without suppressing an unrelated active matching search. Paused/blocked listings do not emit purchase-ready alerts. Reconciliation catches missed new publications without retroactively notifying every existing catalog item unless it was a missed eligible publication.

## Messaging ownership

| Entity | Fields and constraints |
|---|---|
| Conversation | id, listing_id, buyer_id, seller_id, created_at; participant-only access |
| Message | id, conversation_id, sender_id, client_message_id, sequence, original_text, optional translation metadata, created_at; unique(conversation_id,sender_id,client_message_id) and unique(conversation_id,sequence) |
| ReadCursor | conversation_id, user_id, last_read_sequence; monotonic |
| Offer | id, conversation_id, listing_id, listing_revision_id, buyer_id, seller_id, proposed_by, price_cents, version, status(open/accepted/rejected/withdrawn/expired/invalidated), expires_at, both party acceptance evidence |

Creating an offer explicitly confirms the proposer’s exact terms; accepting that unchanged offer confirms the recipient’s terms. Counteroffers create a new version and reset acceptance. No offer authorizes payment or reserves stock. Checkout revalidates the accepted version, buyer and listing; changed listing revision invalidates it rather than silently repricing it. Private automated bargaining limits and negotiation actors are R2, not MVP entities.

## Commerce ownership

| Entity | Fields and constraints |
|---|---|
| Cart/CartItem | buyer_id, version; item listing_id, desired revision/offer; availability is rechecked, not guaranteed by presence in cart |
| CheckoutQuote | id, cart_version, buyer_id, version/hash, item snapshots, shipping quotes, fee_policy_version, total_cents, expires_at, confirmation_at; totals bound to exact contents |
| CheckoutAttempt | id, buyer_id, quote_id/hash, idempotency_key, reservation_batch_id, state, payment_id, recovery_status; stable identity across retries |
| Order | id, buyer_id, checkout_attempt_id unique, total_cents, currency EUR, created_at; aggregate status derived from suborders |
| Suborder/OrderItem | seller/fulfillment grouping; immutable listing revision, description, agreed_price, fee policy, shipping allocation; item reservation_id unique; independent fulfillment/dispute states |
| Payment | id, provider, provider_payment_id unique, operation_key unique, authorized/captured/refunded cents, state(pending/action_required/succeeded/failed/canceled/unknown); total allocations reconcile |
| Allocation | payment_id, suborder_id/item_id, item_value, shipping, disclosed_fee, commission, refundable/released balances; sum equals payment amount |
| LedgerEntry | id, operation_id, account, debit_cents, credit_cents, currency, source_ref, created_at; append-only balanced postings per operation; no delete/edit to fix history |
| Refund | id, affected allocations, reason, policy_version, amount_cents, provider_ref, operation_key unique, state(requested/pending/succeeded/failed/unknown); cumulative refund <= captured value |
| Shipment | id, suborder_id, carrier, service, destination_ref private, label_ref private, tracking_ref, raw_status, mapping_version, confirmed_delivery_at/evidence |
| PersonalPickup | id, suborder_id unique, buyer_confirmed_at, seller_confirmed_at, handover_confirmed_at; confirmations role-bound and idempotent |
| Inspection | id, fulfillment_id, confirmed_receipt_at, deadline_at, early_accepted_at, state; deadline = confirmed_receipt_at + 24 hours |
| Dispute | id, suborder_id/item_ids, kind(internal/provider), opened_at, evidence refs, status(open/review/resolved), decision, reviewer; unresolved state blocks affected transfer |
| TransferOperation | id, suborder/allocation IDs, eligible_at, amount_cents, operation_key unique, provider_transfer_ref, state(eligible/scheduled/submitting/succeeded/failed/unknown/reversed) |
| BankPayout | id, provider_payout_ref, related transfers, status, bank_arrival_estimate; bank payout is distinct from seller transfer |

### Commerce invariants and state transitions

1. `quote_review → confirmed → reserved → payment_pending → paid`; failures enter `requires_cart_review`, `payment_failed`, `canceled` or `reconciling`. No payment creation against a changed quote hash. Availability changes generate a proposed new quote; declining does not charge.
2. `paid → preparing → shipped → delivered → inspection → eligible_for_transfer → transfer_succeeded → completed`; pickup substitutes `awaiting_handover → handover_confirmed`. Bank payout status is tracked independently and never inferred from transfer eligibility.
3. Both pickup confirmations must exist; `handover_confirmed_at` is the later server-recorded time. Duplicate confirmation cannot move that time or restart the clock. Early acceptance is a distinct buyer command and requires confirmed receipt.
4. An unresolved dispute blocks transfer even when early acceptance exists. Dispute recording and eligibility decisions lock the same suborder/inspection rows. Only authoritative server time determines deadline eligibility. Worker cutoff and provider submission must recheck dispute state; disputed/unknown transfers enter reconciliation rather than duplicate submission.
5. Internal dispute intake recorded before the inspection deadline wins over release. Eligibility begins only after that boundary (or distinct early acceptance) and serialized checks; API acknowledgments occur only after dispute persistence. Later disputes remain recordable without promising reversal of an already executed transfer.
6. A fulfillment unit with multiple item allocations releases only eligible undisputed allocations. Unknown/partial receipt does not start a blanket timer for all items. MVP groups only items that share seller, fulfillment choice and confirmed receipt; split fulfillment creates separate units.
7. Commission uses integer-cent rounding (half-up per completed item) at 3% excluding shipping. EUR 300.00 yields EUR 9.00. This is a deterministic test default; refund/fee/tax policy version must be approved before live checkout. Refunded/canceled items do not earn completed-sale commission; later adjustments use ledger compensations, not overwritten entries.
8. Local fixtures support full/partial refund allocation and transfer reversal; production fee/refund policy cannot be selected by AI or inferred from test fixtures. Seller fee responsibility and maximum holding duration are release-gated.
9. A payment is not completed because a browser redirect says success. Verified provider state establishes payment outcome. Refund, transfer and payout operations each have separate stable keys and reconciliation.
10. A restore puts money-changing jobs in reconciliation-only mode until provider records, consumed inventory, disputes and ledger balances agree; no automatic retry of unknown operations with new keys.

## Moderation and Notifications ownership

| Owner / entity | Fields and constraints |
|---|---|
| ModerationCase | content_type, listing/revision ID, immutable content hash, rule_version, status(pending/review_required/approved/rejected), created_at |
| Decision | case_id, version, outcome, reason_code/text, automated/staff actor, decided_at; immutable history |
| Appeal | case_id, appellant_id, grounds, status, reviewer, decision_ref; reviewer access explicit |
| Notification | user_id, kind, subject_ref, dedup_key unique, localized content refs, read_at; saved-match key user/listing across all matching searches |
| EmailDelivery | notification_id, channel, stable_message_id, recipient, locale, state(queued/sending/accepted/delivered/failed/unknown/suppressed), attempts; unique(notification_id,channel) |
| NotificationPreferences | user_id, saved_search_email_enabled, locale, version; does not disable mandatory account/order notices |

Moderation decision for revision N cannot approve revision N+1. Out-of-order cases reconcile by version. Email accepted by SMTP is not proof of recipient delivery; ambiguous submission is held for reconciliation and never blindly retried.

## Shared service-local infrastructure records

Each service owns its own Outbox(event_id, type, aggregate/version, payload, publish_state), Inbox(consumer,event_id unique, applied_at), IdempotencyRecord(actor,route,key unique, request_hash, result_ref/state), and AuditRecord(actor, action, target, outcome, time, correlation_id). Idempotency records for financial operations must survive the entire reconciliation/retention horizon; production retention is reviewed, never a short cache TTL. Encrypt sensitive records, restrict evidence access, and apply per-class retention with legal-hold exceptions. No raw passwords, tokens, card details or unnecessary conversation content in audit/telemetry.
