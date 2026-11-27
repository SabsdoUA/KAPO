# Setup evidence — 2026-11-07

Historical setup checkpoint. Statements such as “no domain owner is activated yet” describe this earlier date. Current services, commands and audit evidence are in [architecture](../architecture.md), [local development](../local-development.md) and [the technical audit](technical-audit-2026-11-21.md).

Completed tasks: T001–T010. Remaining tasks retain unchecked markers.

- Frontend strict typecheck and production build passed on Node 24.22.2.
- Python 3.13.18 service environment imported Django 5.2.19, DRF 3.18.3,
  Channels 4.3.2 and the Identity-owned `kapo` package.
- Linux backend Dockerfile built successfully with hashed runtime requirements.
- Docker Compose infrastructure started: PostgreSQL/pgvector, Kafka, Redis,
  SeaweedFS and Mailpit. Configured health checks passed.
- Authenticated S3 listing confirmed `kapo-originals` and `kapo-derivatives`.
- Repeated infra bootstrap preserved the existing .env SHA-256; the hash and
  secret values are deliberately not recorded here.
- Six environment unit tests passed; results are in ignored artifacts/unit/.
- Static dispatcher passed lint, formatting, typechecking, build and dependency
  audits. npm audit and pip-audit reported no known vulnerabilities in checked
  dependency sets at execution time. This is not a full security assessment.
- Missing contract suite returned nonzero as required.

Build warnings: third-party `use client` directives are ignored in the browser-only
Vite bundle. No React Server Components are used.

## Continuation evidence

- Full bootstrap ran twice; the existing .env stayed byte-for-byte unchanged.
- Gateway root returned HTTP 200 with the frontend entry; /health/live returned 200.
- Active-owner migration dispatch is implemented. No domain owner is activated yet.
- All missing suite branches were exercised and returned nonzero.
- 23 unit tests passed, covering config, local target validation, gateway traversal/
  method/API boundaries, service settings, cents arithmetic, UUIDs, UTC and versions.
- Two PostgreSQL integration tests passed: seven owner transactions work, all 42
  cross-owner connections are denied, and readiness returns 503 without leaking
  database exception details when its connection fails.
- Unit temporary-directory creation fails in this desktop sandbox; the same tests
  pass with ordinary filesystem access. This is recorded rather than skipped.
- Money's helper uses integer half-up rounding. It does not approve a production
  commission/refund policy; those release decisions remain pending.

## Still incomplete

Machine-readable contracts and the remaining foundation (T011 onward),
all product stories, user studies, recovery drills and external approvals remain
unimplemented/unverified. No beta readiness or live provider approval is claimed.

The six specification analysis findings remain open. Implementing setup does not
resolve seller onboarding, critical recovery, review granularity, chat delivery,
email deduplication semantics or view-count rules.
