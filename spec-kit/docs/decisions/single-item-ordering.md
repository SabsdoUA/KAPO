# Single-item purchase requests and carrier shipping

Status: implemented on branch `claude/single-item-ordering`, December 2026.

This slice lets a buyer send a purchase request for one item with a delivery method.
The seller accepts or declines it in Messages and, after acceptance, ships the item
through a carrier. Payments, the multi-seller cart, chat and in-person pickup are out of
scope. The MVP contract in `contracts/http-api.md` (cart quotes, checkout attempts and
payments) is unchanged; the routes below are an interim surface for this slice and are
not part of `openapi.yaml`.

## Ownership

| Owner | Holds |
| --- | --- |
| Commerce | orders, agreed terms, recipient details, shipments, carrier attempts, outbox of order notices |
| Marketplace | listing availability; the single-unit hold, keyed by the order id |
| Messaging | conversations, system cards and outcome messages, read cursors |
| Identity | display names, served to Commerce through `internal/v1/identity/display-names` |

Commerce never writes another owner's tables. It calls Marketplace and Identity through
signed private requests and delivers Messaging cards from its own outbox.

## Browser routes (gateway, signed-in only)

| Route | Purpose |
| --- | --- |
| `GET /api/v1/checkout/{listing_id}` | item, seller, offered delivery services with prices, why purchase is impossible |
| `POST /api/v1/checkout/{listing_id}/quote` | server-computed terms and `quote_hash` for one service |
| `GET /api/v1/delivery-points?carrier&service&q` | pickup points or lockers by city or postal code |
| `POST /api/v1/orders` (Idempotency-Key) | send the request; 409 `TERMS_CHANGED` returns the new quote |
| `GET /api/v1/orders?role=buyer\|seller`, `GET /api/v1/orders/{id}` | participant views, fields restricted by role and stage |
| `POST /api/v1/orders/{id}/decision` | seller only: `accept` with parcel size (and GLS sender address) or `decline` |
| `POST /api/v1/orders/{id}/shipment` | seller retry after a failed or unknown registration |
| `POST /api/v1/orders/{id}/shipment/handover`, `/refresh` | seller reports handover; carrier status check |
| `GET /api/v1/orders/{id}/shipment/label` | seller label PDF, only after the carrier returned it |
| `GET /api/v1/conversations`, `GET …/{id}/messages`, `PUT …/{id}/read` | Messaging, as in the MVP contract |

## Rules

- Fees: KAPO's 3% commission on the item value is charged to the seller
  (`kapo-commission-3pct-v1`, half-up integer cents). The buyer pays item price plus
  delivery; the buyer fee is EUR 0.00 and is shown as such.
- Prices: a delivery service is offered only when the item ships, the carrier can be
  called in the profile and KAPO's price list (`COMMERCE_RATE_CARD`) gives it a price.
  Without a price list nothing is offered.
- Revalidation: the order is created only if the server recomputes the same terms
  (item price, revision, service, delivery price, fee policy, price-list version).
- Several buyers may send requests. The unit is held in Marketplace when the seller
  accepts; a second acceptance is refused there. Other open requests become
  "no longer available" with a buyer message. A decline releases nothing because
  nothing was held.
- Registration stage: the shipment is registered immediately after acceptance, because
  there is no payment step in this slice. When payments arrive, registration moves after
  the payment is captured.
- Three states are tracked separately: purchase confirmation (order status), shipment
  registration (`not_started`, `submitting`, `registered`, `failed`, `unknown`) and
  physical handover (`awaiting_handover`, `seller_reported`, `carrier_confirmed`).
- No network call happens inside a database lock. The decision commits before the
  carrier call. A carrier timeout leaves the shipment `unknown`; the next attempt looks
  the parcel up first (GLS: `GetParcelList` by client reference), so a retry does not
  create a second label. Packeta has no lookup by order number, so an unknown Packeta
  registration waits for the seller's explicit retry instead of an automatic one. That
  retry can leave an orphan packet in the Packeta account if the lost call had in fact
  succeeded; KAPO shows only the packet it received, and the orphan is never handed
  over. Cancelling it automatically (`cancelPacket`) needs the packet id, which the lost
  response did not deliver.
- Access: before acceptance the seller sees the buyer's handle, delivery method and
  pickup point, not the buyer's contact details. After acceptance the seller sees the
  recipient name and town; the full address travels on the carrier label. Unrelated
  accounts receive 404.

## Carriers

| Carrier | Services | Status |
| --- | --- | --- |
| Packeta | pickup point, Z-BOX, home delivery | live adapter implemented (REST XML `createPacket`, `packetLabelPdf`, `packetStatus`); no sandbox exists |
| GLS Slovakia | ParcelShop, ParcelLocker, courier to address | live adapter implemented (MyGLS `PrintLabels`, `GetParcelList`, `GetPrintedLabels`, `GetParcelStatuses`); test host `api.test.mygls.sk` is the default |

DPD Slovakia was not chosen: no documented test API was reachable. GLS has a test
environment, a public pickup-point feed and a lookup by client reference, which makes a
duplicate-safe retry possible.

The isolated test stack (`KAPO_TEST_FIXTURES=1`) sets `COMMERCE_CARRIER_SIMULATION=1`.
Its adapter is labeled TEST in the UI and on the PDF label, never contacts a carrier and
can inject a lost response (`python -m django arm_carrier_fault --count 1`). Settings
refuse simulation outside the local and test profiles.

## Settings for real shipments

Put these in `.env` (all optional; without them the service is not offered):

- `COMMERCE_RATE_CARD`: JSON `{"version", "label", "max_weight_g", "max_dims_cm",
  "services": {"packeta.pickup_point": cents, "packeta.locker": cents,
  "packeta.address": cents, "gls.pickup_point": cents, "gls.locker": cents,
  "gls.address": cents}}`. Prices come from KAPO's carrier contracts.
- Packeta: `PACKETA_API_KEY` and `PACKETA_API_PASSWORD` (client section of the Packeta
  account), `PACKETA_ESHOP` (sender indication registered in Packeta),
  `PACKETA_SK_HOME_CARRIER_ID` (Slovak home-delivery carrier id from the carrier feed).
  Every packet created with these settings is real and billable.
- GLS: `GLS_USERNAME`, `GLS_PASSWORD`, `GLS_CLIENT_NUMBER` from a MyGLS contract, and
  `GLS_API_URL` (`https://api.test.mygls.sk` for GLS's test system,
  `https://api.mygls.sk` for production). `GLS_POINT_SOURCE=public` reads the public
  GLS Slovakia point map.
