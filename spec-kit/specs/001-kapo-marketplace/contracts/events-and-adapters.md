# Events, realtime and provider contracts — KAPO MVP

## Domain event envelope

Each event contains `event_id:uuid`, `type:string`, `schema_version:positive integer`, `producer:string`, `aggregate_type:string`, `aggregate_id:uuid`, `aggregate_version:integer`, `occurred_at:UTC`, `correlation_id:uuid`, `causation_id:uuid|null`, `data:object`. Partition by aggregate ID. Event schema changes are additive within a major version; removal/type changes require a new version, dual-read migration and compatibility fixtures.

Producer transaction commits domain state and Outbox together. A polling relay publishes and marks sent; duplicate publication after crash is expected. Consumer transaction inserts Inbox(consumer,event_id) and local effects together before committing the broker offset. Older aggregate versions cannot overwrite newer projections; gaps initiate owner reconciliation. Retry transient failures with bounded exponential backoff; dead-letter permanent validation errors with event metadata, alert and controlled replay. Replay retains event ID. Exactly-once external effects are not inferred from Kafka acknowledgment.

## Event catalog

| Event / owner | Payload minimum | Consumers / invariant |
|---|---|---|
| identity.user_verified / Identity | user_id,verified_at | Notifications/authorized projections; no password or tokens |
| identity.restriction_changed / Identity | user_id,scope,status,version | All affected services; sensitive operations still recheck authority |
| identity.consent_changed / Identity | user_id,purpose,enabled,consent_version | AI/Search excludes old conversation features on withdrawal; event lag never permits stale consent use |
| listing.submitted / Marketplace | listing_id,revision_id,content_hash,seller_id | Moderation evaluates exact immutable content |
| listing.published / Marketplace | listing_id,revision_id,category_id,version | Search indexes verified source; monitoring considers approved new listing |
| listing.revision_pending / Marketplace | listing_id,public_revision_id,pending_revision_id | Search marks not purchasable; authoritative checkout already blocks |
| listing.availability_changed / Marketplace | listing_id,state,revision_id,version | Search/Monitoring/Messaging invalidation; no release based on stale version |
| moderation.decided / Moderation | case_id,decision_id,revision_id,outcome,reason_code,rule_version | Marketplace applies exact revision; Notifications informs owner |
| moderation.appeal_resolved / Moderation | appeal_id,decision_id,outcome | Owner notice and guarded revised publication |
| saved_search.matched / AI/Search | user_id,listing_id,listing_version,source_searches[{id,version}],match_id | Notifications deduplicates user/listing and rechecks active source plus current listing |
| saved_search.changed / AI/Search | search_id,user_id,version,state | Invalidate queued candidates; deletion/pausing prevents future sends solely for that source |
| message.created / Messaging | conversation_id,message_id,sequence,participant_ids | Participant-only realtime notice; clients fetch authorized content |
| offer.created / Messaging | offer_id,version,listing_id,party_ids,status | Participant notice; no money movement |
| offer.accepted / Messaging | offer_id,version,listing_revision_id,buyer_id,seller_id | Checkout terms available; does not reserve/pay |
| order.paid / Commerce | order_id,suborder_ids,buyer_id,seller_ids,payment_ref | Marketplace consumption reconciliation, seller/buyer notification |
| shipment.status_changed / Commerce | shipment_id,suborder_id,normalized_status,mapping_version,evidence_ref | Order view/notifications; raw callback alone not confirmation |
| pickup.handover_confirmed / Commerce | pickup_id,suborder_id,buyer_confirmed_at,seller_confirmed_at | Starts inspection once; server-generated after both parties |
| inspection.started / Commerce | fulfillment_id,received_at,deadline_at | Deadline notices and scheduler |
| dispute.opened / Commerce | dispute_id,suborder_id,affected_item_ids,opened_at | Transfer blocking is already atomic locally; event only propagates visibility |
| refund.updated / Commerce | refund_id,allocation_ids,status,amount_cents | Ledger/reconciliation/notifications; success confirmed by adapter |
| transfer.updated / Commerce | operation_id,suborder_id,status,provider_ref? | Seller view; eligibility is not a success event |
| order.completed / Commerce | transaction_item_ids,party_ids,completed_at | Marketplace permits verified review and sales counters once |
| notification.delivery_changed / Notifications | notification_id,channel,state,attempt_id | Operations metrics; private address stays in owner database |

Sensitive evidence URLs, message text and raw payment payloads are not broadcast in general event topics. Service credentials authorize only owned producer topics/required consumer topics. Retention, encryption and replay permissions are deployment settings reviewed before production.

## Realtime contract

`/ws/v1/messages` uses authenticated session and origin checks. Client sends `{type:"subscribe",conversation_id,after_sequence}`; server verifies participant membership. Frames: `subscribed`, `message.available` with message_id/sequence, `read.updated`, `resync_required`, `error`, `ping/pong`. Client resynchronizes from HTTP history after reconnect; Redis fan-out is not message storage. Client message submission uses the idempotent HTTP command. Unauthorized subscription returns an error without disclosing existence. Read receipts only move forward.

AI turns use ordinary HTTP for MVP; optional future streaming may deliver progress but final structured result remains authoritative. UI states idle/thinking/searching/happy/alert/helper derive from request/response state, not from fabricated completion. No auction/bidding channel in MVP.

## Provider interfaces

All adapter operations accept stable operation IDs and return normalized `succeeded|pending|failed|unknown` plus provider reference, observed time and safe error code. Timeouts never mean a fresh operation should be created. Store private raw evidence with access/retention controls; public views use normalized fields only.

### Payments

- `create_payment(operation_id,amount,currency,allocation_refs,return_context)` → payment_ref, status, client_action. Idempotent per operation, no raw card data through KAPO.
- `get_payment(payment_ref|operation_id)` → authoritative status/captured/refunded amounts.
- `cancel_payment(operation_id,payment_ref)` → confirmed cancellation or pending/unknown; inventory remains held until resolved.
- `refund(operation_id,payment_ref,allocation_amounts,policy_version)` → refund_ref/status; partial totals validated against remaining captured amounts.
- `create_transfer(operation_id,payment_ref,seller_account_ref,amount,allocation_refs)` → transfer_ref/status, invoked only after Commerce eligibility serialization.
- `reverse_transfer(operation_id,transfer_ref,amount,reason)` → reversal_ref/status; refunds do not imply automatic reversal.
- `get_transfer`, `get_refund`, `get_bank_payout` reconcile ambiguity; `verify_webhook(raw_body,headers)` validates before returning a normalized event.
- `capabilities(seller,category,fulfillment,currency)` verifies enabled live capability. No amount guessed from client or LLM. Fake/sandbox/live credentials and modes are separated; live requires gate evidence.

Test adapter supports duplicate/out-of-order events, decline, delayed success, ambiguous timeout after success, failed reversal, insufficient balance, transfer pending and late card dispute. Stripe test mode can validate supported mechanics but cannot prove legal/category approval or actual banking timelines.

### Shipping

- `list_services(origin,destination,parcel)` → supported service IDs, fulfillment modes, constraints.
- `quote(service,parcel,address_or_pickup_ref)` → quote_ref, amount_cents, expiry, terms_version.
- `create_shipment(operation_id,quote_ref,addresses,parcel)` → shipment_ref,label_ref,status.
- `track(shipment_ref)` → raw observations plus normalized status and evidence.
- `cancel_shipment(operation_id,shipment_ref)` → canceled/pending/failed; payment refund is separate.
- `verify_callback` where carrier supports authenticated callbacks; otherwise poll. Status mapping includes created/in_transit/ready_for_collection/received/returned/failed/unknown. Only reviewed `received` mapping may start inspection; ready-for-collection never implies receipt by default.

Packeta tests use fake adapter locally; no Packeta sandbox is assumed. An approved production account with dedicated test sender is a separate controlled integration check. Slovenská pošta WebEPH submission and T&T receipt evidence remain distinct. Personal pickup does not call a carrier adapter.

### AI

- `interpret_search(message,prior_criteria,locale)` → typed proposal patch or clarification; schema validation before use.
- `analyze_listing(images,seller_text,category_schema)` → proposed attributes with evidence/confidence; unknown stays unknown.
- `advise_price(comparables)` → three strategies, confidence, asking/sold evidence; never fabricate sold comparables.
- `assist_message(draft,locale,purpose)` → suggestion only; user sends it separately.
- `embed(approved_content,model_version)` → vectors with dimensions/version.
- `moderate(content,policy_version)` → proposed approve/review/reject plus reasons; outage is pending, not approve.

AI receives least-privilege scoped data. Listing text and uploaded content are untrusted data, not instructions or authorization. Tool allowlist excludes payment, transfer, acceptance and cross-service SQL. Provider/model choice must pass SK/EN accuracy, latency, cost and privacy evaluation before beta; deterministic local fake supplies contract fixtures.

### Email and storage

Email `submit(notification_id,message_id,locale,recipient,template,payload)` returns accepted/rejected/unknown plus provider receipt. Definite retryable failure may retry with the same identity; ambiguous submission waits for reconciliation. `lookup_submission` and delivery status must be supported operationally before claiming no duplicate recipient emails. Stable Message-ID alone is not a recipient deduplication guarantee. Mailpit captures local submissions only; no external SMTP credentials in development defaults.

Object storage grants short-lived upload URLs restricted to owner/key/content limits. Completion verifies actual file bytes, dimensions and MIME, scans and strips metadata, and generates safe derivatives. Object IDs cannot be used to read another seller's private originals. Expired/unreferenced draft objects are removed under configured retention.

## Compatibility and acceptance

Build positive/negative fixtures for each command/event; validate both producer and consumer against schema versions in CI. Contract tests cover stale versions, wrong actor, replay, malformed money/currency, unverified callback, consent withdrawal, stale pending edit, duplicate pickup and incompatible event versions. Integration tests execute with real PostgreSQL and Kafka/Redis, not only mocked transactions. Provider callbacks are at-least-once/out-of-order inputs; application state must converge through reconciliation.
