# Single-item ordering: verification, 7 December 2026

Design and settings: [decisions/single-item-ordering.md](../decisions/single-item-ordering.md).

## Environments

- Isolated test stack `kapo-test` at `http://localhost:18080`, started with
  `bootstrap.ps1 -Profile full -Providers fake -Supply -TestStack`. Carriers are the
  labeled simulated adapter (`COMMERCE_CARRIER_SIMULATION=1`); prices come from
  `backend/commerce/kapo/test_rate_card.json` (`test-2026-12`). Synthetic accounts:
  `buyer@`, `seller-one@`, `seller-two@kapo.invalid`. Four shippable synthetic listings
  were submitted for `seller-one` and approved as the synthetic moderator.
- Alpha `kapo-local` at `http://localhost:8080`: no carrier credentials and no price
  list, so checkout reports `NO_DELIVERY_SERVICE` and no shipment can be created.

## Browser walkthrough (test stack, two accounts)

| Step | Result |
| --- | --- |
| Signed-out buyer opens a listing and presses Kúpiť | sign-in page with `next=checkout`; after sign-in the buyer lands on the checkout of that item |
| Checkout, empty submit | error next to the delivery choice; focus moves there |
| Packeta pickup point, search `040` with the keyboard (↓, Enter) | `Košice, Hlavná 40 (TEST)` and its address shown as selected |
| Summary | item €45, delivery €2.90, KAPO buyer fee €0, total €47.90 |
| Double-click on "Odoslať žiadosť o kúpu" | one order `KP-EB10FC21`, confirmation with number, delivery method and "Čaká na potvrdenie predajcu" |
| Seller signs in, Správy | one card: item, buyer, price, delivery, commission €1.35, Prijať / Odmietnuť; no buyer contact details |
| Seller accepts with 1200 g, 40×25×20 cm | card updates; shipment registered, number `Z7737388421`, drop-off code, TEST label (PDF, "KAPO TEST LABEL") |
| Buyer signs in again | conversation shows the accepted card and the outcome message; buyer sees the shipment number, not the drop-off code |
| Packeta Z-BOX request with phone `12345` | server error next to the phone field, values kept; corrected number normalised to `+421901234567` |
| Seller declines it | order declined, no shipment row, listing stays `available` |
| English UI, GLS courier to address (Košice, 040 01) | total €32.90; order `KP-5BF68AB3` |
| One simulated timeout armed, seller accepts with sender address | registration `unknown`, "Check and try again" offered, no label shown |
| Seller retries | attempts `create:unknown`, `lookup:registered`; one simulated parcel for the reference; number `4277516084`, TEST label |

## Through the gateway (test stack, scripted HTTP with cookies and CSRF)

| Check | Result |
| --- | --- |
| Two buyers request the same GLS item (`KP-8E643AEF`, `KP-71748B5E`) | both requests created |
| Unrelated account reads / decides the buyer's order | 404 / 404 |
| Buyer tries to decide own order | 403 |
| Seller accepts both requests at the same moment | one 200 (accepted, shipment registered), one 409 `ITEM_NOT_AVAILABLE`; that request ends `unavailable` (`item_unavailable`) |
| Listing after acceptance | reserved; checkout reports it unavailable |
| Unrelated account's conversation list | only its own conversation |

## Alpha (`kapo-local`, http://localhost:8080)

Deployed with `bootstrap.ps1 -Profile full -Providers fake -Supply`; `commerce`,
`commerce-worker` and `messaging` healthy, existing data untouched.

- `/`, `/messages`, `/purchases`, `/checkout/<id>`: HTTP 200 (application shell).
- Signed out, `/api/v1/conversations`, `/api/v1/orders`, `/api/v1/checkout/<id>`,
  `/api/v1/delivery-points`: 401 `AUTHENTICATION_REQUIRED`.
- Signed in as the fixture buyer: conversations and orders 200 (empty); checkout of
  three published listings 200 with `NO_DELIVERY_SERVICE`; GLS point search 200.
  No order was created on Alpha.

## Automated checks

- `tests/integration/test_commerce_orders.py` (4 tests): offered services and prices,
  terms revalidation (`TERMS_CHANGED` with the new quote), field errors, self-purchase,
  idempotent replay and key conflict, one open request per buyer, role checks (404 for
  an unrelated account, 403 for the buyer deciding), parcel limits, one buyer wins and
  the other request becomes unavailable, a competing acceptance refused by the
  reservation, decline without shipment, GLS address with sender, timeout and retry
  with a single parcel, label access.
- `tests/integration/test_messaging_cards.py`: redelivered cards are not duplicated,
  older revisions do not overwrite newer ones, audiences, participant-only access,
  monotonic read cursor, forged Commerce context refused.
- `tests/unit/test_gateway.py`: order and conversation routes are allowlisted and
  authenticated.
- Run: `pytest tests/unit` plus the two new integration files, 91 passed; `ruff format
  --check` clean; `ruff check` reports one existing E501 in
  `tests/integration/test_indexed_search.py`; frontend `lint`, `typecheck`, `test`,
  `prettier --check src` and the approved build check (102 files) pass. The static
  suite pins Node 24 and was not run as a whole on Node 26.

## Carrier APIs (no shipment created)

- GLS Slovakia public point map: HTTP 200, 2,524 points (733 ParcelShops,
  1,791 ParcelLockers). It refuses the default Python user agent, so Commerce sends its own.
- GLS MyGLS test host `api.test.mygls.sk`, `GetParcelStatuses` without credentials:
  HTTP 200 with `ErrorCode -1 Unauthorized`; the host and JSON contract are reachable.
- Packeta REST `packetStatus` with an invalid password: `IncorrectApiPasswordFault`.
- No real label or packet was created: neither carrier has credentials here.

## Fixed during verification

- The Marketplace reservation locked an outer join (`FOR UPDATE cannot be applied to
  the nullable side of an outer join`) on PostgreSQL; it now locks the listing row only.
  SQLite tests did not catch this.
- GLS point search failed on HTTP 403 from the map host until a user agent was set.

## Readiness for real carriers (second pass, 7 December 2026)

- Bundled KAPO price list `kapo-sk-2026-12`; a service appears once its carrier's
  credentials are set. `scripts/dev/configure-carriers.ps1` stores them in `.env` and runs
  `check_carriers`.
- `check_carriers` against the real APIs with deliberately wrong credentials: Packeta
  `IncorrectApiPasswordFault`, GLS test host `-1: Unauthorized`; both reported as FAILED,
  nothing created. GLS public map: 632 ParcelShops, 1,184 ParcelLockers.
- Alpha after redeploy: `check_carriers` reports missing credentials and no offers;
  checkout shows `NO_DELIVERY_SERVICE`; order, conversation and cancel routes answer
  through the gateway (401 signed out, 200 signed in).
- Test stack, browser, two accounts: buyer chose the real GLS ParcelShop "Babymia,
  Ďurková 18, Nitra" (public feed), order `KP-31B2B012` €42.20; seller accepted with a
  GLS sender address (TEST parcel 8120242029), then cancelled before handover. Attempts
  `create:registered`, `cancel:cancelled`; the buyer, after signing in again, sees the
  acceptance and a separate cancellation message; the item is offered again.
- Integration test for cancellation: role checks, replay, refused after handover,
  Marketplace release retried by the worker.
