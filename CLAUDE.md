# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

KAPO is a Slovak/English second-hand marketplace with conversational AI search and seller assistance. React 19 frontend, Django microservices backend, PostgreSQL/pgvector + Kafka via Docker Compose. Tooling is Windows/PowerShell 7 first. README.md is in Slovak; AGENTS.md holds the workspace rules repeated below.

## Commands

Requirements: Node 24 (exactly; `engines` is `>=24 <25`), Python 3.13, uv, PowerShell 7 (`pwsh`), Docker Desktop for the running app.

Suites (what CI runs on `windows-latest`: static, unit, contract):

```
pwsh -File scripts/test/check.ps1 -Suite static     # ruff check + ruff format --check, mypy (kapo_support only), frontend api:check/lint/format:check/typecheck/test/check:bundle
pwsh -File scripts/test/check.ps1 -Suite unit       # pytest tests/unit
pwsh -File scripts/test/check.ps1 -Suite contract   # pytest tests/contract
pwsh -File scripts/test/check.ps1 -Suite integration
pwsh -File scripts/test/check.ps1 -Suite e2e        # Playwright, tests/e2e
```

Without pwsh (e.g. Linux/cloud), call the tools directly:

```
uv run --frozen pytest tests/unit/test_search_matching.py::test_name
uv run --frozen ruff check packages backend scripts tests
uv run --frozen ruff format --check packages backend scripts tests
npm --prefix frontend run typecheck | lint | format:check | test | api:check | check:bundle
node frontend/node_modules/@playwright/test/cli.js test --config playwright.config.ts tests/e2e/search.spec.ts
```

- `KAPO_TEST_SUPPLY=1` enables supply-profile probes in integration tests.
- Suite results go to `artifacts/<suite>/`.
- Playwright starts its own Vite source server (`test:serve` on :4175). Most e2e specs mock the API with `page.route`. Specs that need a signed-in user must mock `/api/v1/me`. The live-stack variants need `KAPO_E2E_LIVE_IDENTITY=1` / `KAPO_E2E_LIVE_SUPPLY=1` and the `-TestStack` profile on :18080.
- Contract changes: edit schemas in `packages/contracts/`, then `npm --prefix frontend run api:generate` to regenerate the public TypeScript client. `api:check` fails when it is stale.

Running the app:

```
pwsh -File scripts/dev/bootstrap.ps1 -Profile full -Providers fake -Supply   # Alpha on http://localhost:8080
.\.venv\Scripts\python.exe scripts/test/alpha_smoke.py                       # smoke check
npm --prefix frontend run test:serve                                           # Vite dev server from source
```

Bootstrap is non-destructive: it keeps volumes, keys and data. Never "fix" startup by removing Docker volumes or resetting databases.

### The frontend build is a verifier, not a compiler

`npm run build`, `dev` and `preview` do **not** compile the source. They check that `artifacts/frontend-active/` matches the SHA-256 list in `frontend/approved-build.sha256` exactly, and Docker/launcher startup refuses to run otherwise. `check:bundle` is the in-memory compile check of the source. Deploying a new frontend means replacing the approved snapshot and its manifest on purpose. Source edits alone don't do it.

## Architecture

Request flow: browser → **gateway** (stateless ASGI on :8080, SPA delivery, route allowlist, session resolution via Identity, CSRF/origin checks, strips forged actor headers, signs short-lived per-audience context) → domain services. The full service map, ownership table and event paths are in `spec-kit/docs/architecture.md`. Ports, profiles and env vars are in `spec-kit/docs/local-development.md`.

- **Each service owns exactly one database** (`identity_db`, `marketplace_db`, `moderation_db`, `ai_search_db`, `notifications_db`, …). No cross-service foreign keys, SQL joins or shared domain tables. Services call each other over signed HTTP (`kapo_support.auth`). `service_settings()` rejects a database URL owned by another service. Keep these boundaries.
- **Every service's Python package is named `kapo`** (`backend/<service>/kapo/`). They cannot coexist on one `sys.path`. Each runs in its own environment/container, and tests that import service code purge `kapo*` from `sys.modules` and prepend that one service dir (see the `kapo` fixture in `tests/unit/test_search_matching.py`). Follow that pattern in new tests.
- `packages/service-support/kapo_support/` is shared infrastructure only: settings, signed context, HTTP errors/cursors, telemetry, outbox/inbox records, adapter protocols, image safety. Its tables are migrated into each owner's database. It is the only mypy-strict-checked package in CI.
- **Events**: owner outbox → Kafka topic `kapo.supply.events` → inbox with event-ID dedup, offsets committed only after durable effects. Invalid messages go to `kapo.events.dlq`. Main flow: seller submit → Marketplace writes an immutable revision + `listing.submitted` → Moderation creates a case → staff decision publishes `moderation.decided` → Marketplace applies it only to that exact pending revision. AI Search also consumes listing changes to update its index. Event schemas: `packages/contracts/events/`.
- **Marketplace** decides all visibility and purchase eligibility. **AI Search** keeps its own projection of approved listings (Postgres full-text + optional pgvector, or deterministic lexical retrieval in the native SQLite profile) and re-reads result facts from Marketplace. Offline SK/EN understanding is the default. Ollama (`kapo/providers/ollama.py`) is optional. `-Providers fake` uses deterministic fakes. Dev provider gates refuse production startup.
- Frontend: `main.tsx` mounts `app/Alpha.tsx` (routes, session refresh) under React Router + TanStack Query. Pages are in `src/app/`, larger areas in `src/features/<area>/`. All user-facing text must exist in both Slovak and English (`sk`/`en` dictionaries in `app/messages.ts`, locale switching in `src/locales/`). Query keys include the active account.

## Repository rules (from AGENTS.md)

- Spec Kit lives entirely in `spec-kit/`. Before any Spec Kit command, read `spec-kit/.agents/skills/speckit-<command>/SKILL.md` and follow it. Run its scripts from the repo root (sources in `spec-kit/.specify/scripts/`). The authoritative feature is `spec-kit/specs/001-kapo-marketplace/`.
- Don't mark Spec Kit tasks complete without validation. Don't change specification content unless the user asks for a requirements or planning update.
- Older docs may say `services/` (now `backend/`), `specs/` (now `spec-kit/specs/`) or `.specify/` (now `spec-kit/.specify/`).
- Never commit `.env`, `artifacts/`, databases, uploads, dependencies or build outputs.
- Use `http://localhost:8080` (not 127.0.0.1 or a Vite port) for manual browser checks against the Alpha, so session cookies, photo uploads and Google OAuth return share one origin.
