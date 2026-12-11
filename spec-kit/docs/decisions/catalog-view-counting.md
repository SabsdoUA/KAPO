# Catalog view counting

Use one counted view per listing, viewer and UTC calendar day for FR-005.

- A successful full listing page open qualifies when the listing is public and its displayed revision is approved. Count a visible previous approved revision while an edit is pending. Catalog cards, Quick View, prefetches, HEAD requests and unavailable listings do not qualify. Refreshes and retries use the same daily deduplication key.
- Use the durable account UUID when the viewer is signed in. Otherwise use a service-verified signed guest session. A request without either identity can still open the listing. It contributes no view. Keep raw IP addresses and guest tokens out of Marketplace view records. Sign-in changes the viewer identity for subsequent views.
- Marketplace owns deduplication and totals. Increment the total only for the first qualifying record for the listing, viewer and day. Keep the listing ID in the deduplication key so a newly approved revision of the same listing does not reset it.
- Sort visible listings by total counted views descending, then creation time descending, then listing ID ascending. Listings with no counted views have a total of zero. Use the same order for category-filtered results.

This measures distinct daily interest, keeps the catalog usable for guests and prevents repeated refreshing from pushing a listing up the ranking.

## Relevance and For You in the plain catalog

Added 11 December 2026. The plain catalog (`GET /api/v1/listings`) is not personalized. For approved listings, relevance and For You use the newest-first order (creation time descending, then listing ID ascending). Personalized ordering exists only in conversational search, where consent is checked (T164, FR-010). Read-only preview rows keep their curated position.
