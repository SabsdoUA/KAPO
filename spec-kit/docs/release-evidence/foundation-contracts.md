# KAPO foundation audit and implementation evidence — 2026-11-19

## Analysis

The local ZIP contains 281 files. A byte comparison of every archived file against its corresponding extracted path found zero differences. There is no Git checkout at the workspace root. The approved feature is `specs/001-kapo-marketplace`. The following clients have different entry points and deployment roles.

| Area | Gateway client, `frontend/` | Imported Figma client, `Build-Figma-Marketplace-Frontend/` |
| --- | --- | --- |
| Runtime and dependencies | React 19, TypeScript 5.9, Node 24, npm lock, React Router DOM 7, TanStack Query and Vite | React 19, Node 22, pnpm 10, React Router 8, TanStack Query, Zustand, Zod, React Hook Form, Tailwind 4 and Vite |
| Composition | One entry with StrictMode, QueryClientProvider, BrowserRouter and a placeholder page | Lazy page routes, providers, service factory, responsive shell with sidebar and assistant, reusable dialogs, drawers and form controls |
| User journeys | Static entry and gateway health | Home/catalog, detail, categories, favorites, saved searches, sell form and account screens. Other protected routes have pending-screen handling. Mock services provide the default data. |
| Validation | Monorepo CI, Python test dispatcher, strict TS and production build | 26 unit/component test files and four Playwright spec files. The archive includes Figma comparison assets. |
| Deployment | Same-origin gateway; no activated domain owners in the Compose registry | Optional gateway and realtime URLs. Feature adapters contain proposed paths and separate response validators. |

Seven Django domain owners have separate databases and migrations. The gateway owns no domain data. The plan requires PostgreSQL for durable state, Kafka for outbox publication, Redis for transient fan-out and S3-compatible storage for objects. Existing support code validates service ownership, UUIDs, UTC, aggregate versions and integer EUR cents. Setup evidence for T001–T010 predates this run.

The first integration issue is visible before any network call. The imported sign-in adapter posts to `/auth/v1/sessions`, while the approved route is `POST /api/v1/auth/login`. Its catalog expects `items,total`, string IDs and `price.amountMinor`; the approved list uses a cursor, UUIDs and `price.amount_cents`. Registration maps to a session-user response in the prototype, while the design requires pending verification. These differences belong at the feature adapter boundary. Replacing the canonical directory wholesale would also change the toolchain and routing major version.

For T018, reuse the prototype's visual tokens, SK/EN dictionaries, shells and primitives within the canonical frontend. Preserve lazy loading and feature ownership. Port screen behavior with its corresponding story and validate its wire adapter against the generated contract. Keep the existing browser test cases as input to those checks. The approved MVP defers auctions, automated negotiation and advanced Workspace execution.

## Specification validation

The local Spec Kit 1.3.1 Codex integration selects the feature via `.specify/feature.json`. Its PowerShell prerequisite check found the spec, plan, research, data model, contracts, quickstart and tasks. The project design records the approved architecture and R2 exclusions. The constitution contains unresolved template placeholders. The plan explicitly permits work to proceed under the approved design.

The initial requirements checklist recorded 34 requirements and 12 outcomes. After five clarifications the spec and plan contain 36 requirements and 15 outcomes across eight stories. The historical checklist now distinguishes those snapshots. Of 153 tasks, T001–T008 close setup, T009–T010 start the foundation and T011 is the first open task. Six prior findings in setup evidence remain open: seller onboarding, critical recovery, review granularity, chat delivery, email deduplication and view-count rules.

## Implementation

- Added a Draft 2020-12 event schema with 23 discriminated event types, owner names, required fields, typed IDs, UTC times, nonnegative counters and integer amounts. The 23 fixtures exercise the different payloads. Additive fields are accepted within v1. Changing the major envelope version requires separate compatibility support.
- Added directional WebSocket frame schemas and 25 named provider request/response definitions covering payments, shipping, AI and email. Provider exchanges carry an operation ID and normalized outcome. The schema distinguishes SMTP acceptance, ambiguous submission and carrier collection status. These are design artifacts; Kafka, WebSocket and provider operations are future runtime tasks.
- Added OpenAPI 3.1 contracts for confirming a quote, reading an attempt, authorizing payment and requesting cancellation. They describe the buyer, session/CSRF requirements, replay keys, cents, operation states and changed-quote reconfirmation. The document uses JSON-compatible YAML.
- Generated TypeScript schema and operation types from the public contract. Run `npm --prefix frontend run api:generate` after a contract edit. Static checks now detect drift. CI runs the contract suite with unit tests.
- The four HTTP operations are a first slice of the 79 public routes. Remaining T011 work includes 75 public operations, ten internal calls, two authenticated webhook routes, remaining representations, storage contracts, producer/consumer fixtures and full compatibility review. Domain runtime tasks start at T012. No service was activated.

## Verification

| Check | Outcome |
| --- | --- |
| Pre-implementation tests | Failed on the missing event schema, OpenAPI file and payment adapter definition before each was added. |
| Contract tests | 42 passed with the installed Python 3.13.18 interpreter and locked site-packages. Includes event coverage, mutations, source-search versions, forward-compatible fields, money, consent to payment, replay headers, changed quotes, frame direction and selected provider outcomes. |
| Existing unit tests | 19 passed. Four gateway tests stalled during Windows asyncio loop creation in socketpair/accept, before their assertions, and were interrupted. |
| Frontend checks | Generated type drift, ESLint, Prettier, TypeScript and production build passed with the available Node 26.13.0. The release toolchain requires Node 24. |
| Application smoke | Passed in-process against the actual ASGI entry using the production frontend build: root HTML, referenced JS asset, liveness, HEAD and unpublished checkout route returning 404. Browser/network behavior remains unverified. |
| Standard dispatchers | Static stopped at the Node 24 requirement. Application Control blocked uv from launching the workspace virtualenv executable for unit/contract. Direct Python checks above used the same installed site-packages. |
| PostgreSQL integration | Both existing tests failed to reach the Docker Desktop Linux engine. The Desktop start command could not locate its launcher registration. Previous setup evidence records an earlier passing run. |
| Imported frontend | Source and archive parity checked. pnpm and its installed dependencies were unavailable, and npm registry DNS failed. Its Vitest, Playwright and visual checks were not executed. |

## Original continuation plan (superseded by the verification section below)

1. In PowerShell at the repository root, run `pwsh -File .specify/scripts/powershell/check-prerequisites.ps1 -RequireSpec -RequireTasks -IncludeTasks -Json`.
2. In Codex, run `$speckit-analyze Analyze specs/001-kapo-marketplace. Compare T011 with both design contracts, existing schemas, generated types and fixtures; report remaining coverage and unresolved decisions.`
3. In Codex, run `$speckit-implement Continue T011 only in specs/001-kapo-marketplace. Complete the missing HTTP, storage and adapter contracts and compatibility fixtures, regenerate client types, run checks, and record evidence before marking T011 complete.`
4. With Node 24 selected and the local Docker Linux engine available, run the fake-provider bootstrap, then the static, unit, contract and integration suites:
   ```powershell
   pwsh -File scripts/dev/bootstrap.ps1 -Profile full -Providers fake
   pwsh -File scripts/test/check.ps1 -Suite static
   pwsh -File scripts/test/check.ps1 -Suite unit
   pwsh -File scripts/test/check.ps1 -Suite contract
   pwsh -File scripts/test/check.ps1 -Suite integration
   ```
5. After T011 passes and is checked, run `$speckit-implement Implement T012 in specs/001-kapo-marketplace: owner-local Outbox, Inbox, IdempotencyRecord and AuditRecord, with persistence and replay tests. Update tasks.md only after verification.` T013 follows T012 and requires real PostgreSQL and Kafka replay evidence.

## T011 verification in the recovered workspace

The three OpenAPI 3.1 documents contain 79 public operations, 10 service-to-service calls and two provider receivers. Only the public document generates browser types. The public document includes 88 schema components. Request fixtures cover all 51 operations with structured JSON command bodies across the public and service APIs. The provider-specific webhook body stays opaque until signature verification.

The storage catalog now defines scoped upload grants, completion using actual image metadata and a scan result, sanitized derivative access, and expiry of unreferenced draft objects. Payment confirmations enforce exactly one credential in JSON Schema and TypeScript. Pricing advice distinguishes asking prices and verified sales and represents an empty evidence set with low confidence.

Verification passed for OpenAPI model parsing of all three files, embedded schema checks, local reference resolution, required path parameters, browser operation parity, 51 valid request bodies and 51 unknown-field mutations, 23 positive and 23 wrong-owner event examples, storage/price boundary checks, version and idempotency headers, pagination, and strict TypeScript contract assertions. Generated output passed the drift and formatting checks with Node 24, TypeScript 5.9.3 and the available Prettier 3.10.1.

## Final source-workspace verification — 2026-11-19

Applied the updated contracts in the original Windows workspace and regenerated the browser types with the installed project dependencies. All 48 contract tests passed against the original HTTP and event design files. The inventory matched 79 public operations, 10 service calls and two webhook receivers. The event catalog matched all 23 documented event names. JUnit evidence is in `artifacts/contract/t011.xml`.

Frontend generation, generated type drift and compile-time boundary assertions, full frontend typecheck, ESLint, Prettier and production build passed. Application Control prevented execution of the virtualenv launcher. The installed Python 3.13 interpreter ran pytest using the virtualenv site-packages. Reproduce from the project root in PowerShell:

```powershell
$env:PYTHONPATH = (Resolve-Path .venv/Lib/site-packages).Path
$basePython = Join-Path ((Get-Content .venv/pyvenv.cfg -TotalCount 1).Substring(7)) 'python.exe'
& $basePython -m pytest tests/contract -q
```

T011 is complete; T012 is the next open foundation task.
