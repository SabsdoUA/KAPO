# Spec Kit readiness — audit checkpoint, 2026-11-21

The current Alpha is a Docker deployment at **http://localhost:8080**, with service-owned PostgreSQL databases, Kafka supply workers, private S3 photos and Mailpit account email. The prior native-launcher/SQLite readiness summary is superseded by this checkpoint. SQLite remains an isolated test and legacy-import mechanism, not the primary application deployment.

The authoritative task file currently has **46 checked and 114 unchecked tasks**; the first unchecked task in file order is **T040**, the real seller AI provider evaluation. This is an observation of existing markers, not a new acceptance decision. This audit changes no task markers or approved requirements, plans or constitution files. In particular, code presence and a local test pass do not complete a whole functional requirement or a production gate.

| Status | Current evidence and remaining boundary |
| --- | --- |
| Implemented local Alpha | Public catalog, categories, detail/quick view, server keyword search, account favorites, password registration/verification/recovery, Google flow/linking, private profiles/avatars, privacy controls, owner drafts/photos, seller confirmation and staff moderation. |
| Implemented foundation | Signed gateway/service context, fail-closed private routing, independent owner databases, version/idempotency records, owner-local outbox/inbox delivery, replay probes and local transactional-email attempt handling. |
| Partial | Listing pricing/proposals use a fake provider and synthetic comparisons. Display-preference precedence, large-result paging, staff navigation discovery and broader accessibility/performance evidence remain open. |
| Planned | Conversational discovery and guest AI limits, saved monitors, messaging/manual offers, protected checkout/payments, delivery/pickup, verified reviews/appeals, complete Workspace, recovery/load and production deployment. |

Current commands, API/ownership maps and audit evidence are maintained in:

- [Local development runbook](../local-development.md)
- [Runtime architecture and mounted endpoints](../architecture.md)
- [Technical audit and validation results](technical-audit-2026-11-21.md)
- [Implementation/specification discrepancies](implementation-discrepancies-2026-11-21.md)

The [Identity](identity.md) and [selling](selling.md) documents retain earlier slice evidence, including a previously operator-confirmed Google test sign-in. The audit report distinguishes that historical result from verification rerun during this audit. Production Google approval, external email delivery, payments/carriers, recovery objectives and beta capacity remain separate gates.

The next dedicated Spec Kit phase may reconcile implementation evidence and remaining work. It was not invoked during this technical audit. Use the project skills under `spec-kit/.agents/skills/` and run their scripts from the application root. Root-level `.agents/` and `.specify/` copies discovered in the starting working tree were retained for review; they do not replace the authoritative project paths in `AGENTS.md`.
