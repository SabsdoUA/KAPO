# Local moderated selling verification

This records the earlier slice verification. Use [the technical audit](technical-audit-2026-11-21.md) for the current rebuilt deployment, rerun results and unresolved boundaries.

The full fake-provider Supply profile ran on `http://localhost:8080` with Gateway, Identity, Marketplace, Moderation, AI/Search, PostgreSQL, Kafka, and local S3. The seeded approved listing and its JPEG were public. The pending and rejected fixture listings stayed private.

The live Chrome journey in `tests/e2e/selling.spec.ts` passed using separate synthetic seller and moderator sessions. It uploaded a new PNG through the signed PUT route, verified the sanitized preview, denied another account access to the draft photo, and required seller confirmation to submit. Kafka delivered the submitted revision to the reviewer and its approval back to Marketplace. The catalog served the approved listing and photo. During review of a later edit the catalog kept the original content and disabled purchase eligibility. After rejection it retained the original approved title and showed the reviewer reason to the seller.

The initial live run exposed an autosave race when PostgreSQL returned JSON fields in a different key order. The editor now compares content independently of key order. The same live journey passed after the fix. Three Chrome fixture checks also passed for recovery of local edits, exact-revision review, and access denial.

The final pass ran four Chrome tests. The live test also verified three pricing strategies with separately labeled asking and verified-sale comparisons from synthetic fixtures in the AI/Search owner database.

Set `KAPO_E2E_LIVE_SUPPLY=1` to enable the local live browser test. Synthetic credentials are read from the ignored `artifacts/identity-fixture-credentials.json` file.
