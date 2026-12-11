# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

KAPO is a marketplace: React 19 frontend + Django/ASGI microservices, run locally with Docker on Windows (PowerShell 7). README.md is in Slovak; `spec-kit/docs/architecture.md` and `spec-kit/docs/local-development.md` (English) are the authoritative architecture and command references. Read `AGENTS.md` too; its rules apply here.

## Commands

Run from the repo root. Requires Node 24 (static suite refuses other versions), Python 3.13, uv, Docker Desktop.

```powershell
# Start the primary Alpha on http://localhost:8080 (preserves existing data/keys)
pwsh -File scripts/dev/bootstrap.ps1 -Profile full -Providers fake -Supply
.\.venv\Scripts\python.exe scripts/test/alpha_smoke.py      # smoke-check running Alpha

# Suites (results -> artifacts/<suite>/result.json, junit.xml)
pwsh -File scripts/test/check.ps1 -Suite static       # ruff, ruff format, mypy, pip-audit, frontend api:check/lint/format/typecheck/test/bundle, npm audit
pwsh -File scripts/test/check.ps1 -Suite unit
pwsh -File scripts/test/check.ps1 -Suite contract
pwsh -File scripts/test/check.ps1 -Suite integration  # needs the Docker stack + Mailpit
pwsh -File scripts/test/check.ps1 -Suite e2e          # see "E2E" below

# Single Python test (pytest testpaths=tests, pythonpath includes packages/service-support)
.\.venv\Scripts\python.exe -m pytest tests/unit/test_x.py::test_name
uv --cache-dir artifacts/cache/uv sync --only-group dev --locked   # install/refresh Python dev deps

# Frontend (frontend/)
npm --prefix frontend run lint | typecheck | format:check | test
npm --prefix frontend run test:wishlist     # single frontend test script (also test:profile, test:search-history)
npm --prefix frontend run api:generate      # regenerate TS API types after editing packages/contracts/http/
npm --prefix frontend run api:check
npm --prefix frontend run test:serve        # Vite dev server on SOURCE (used by Playwright, port 4175)
```

E2E: mocked Playwright tests run against `test:serve` on :4175 (config in root `playwright.config.ts`, tests in `tests/e2e/`). Live journeys need the isolated test stack on :18080 (`bootstrap.ps1 ... -TestStack`, Docker project `kapo-test`) plus `$env:KAPO_E2E_LIVE_IDENTITY='1'` and `$env:KAPO_E2E_LIVE_SUPPLY='1'`. Single spec: `node frontend/node_modules/@playwright/test/cli.js test --config playwright.config.ts tests/e2e/search.spec.ts`.

Lint config: ruff (line-length 100, rules E,F,I,UP,B), mypy strict on `packages/service-support/kapo_support` only.

## Approved frontend (non-obvious)

The site served by Docker/gateway is NOT built from source on start. It serves `artifacts/frontend-active/`, whose exact file set and SHA-256s are pinned in `frontend/approved-build.sha256`. `npm run build` only *verifies* that snapshot (it does not compile); `npm run dev`/`preview` serve the snapshot and proxy `/api` to :8080. To ship a source change to localhost:8080 you must: vite-build into a staging dir, swap it into `artifacts/frontend-active/`, rewrite the manifest, run `npm --prefix frontend run build` to verify, then rebuild the gateway image (`infrastructure/docker/gateway.Dockerfile`) and `docker compose ... up -d --no-deps gateway`. Existing examples of this flow: `artifacts/deploy-*.ps1`. `check:bundle` compiles source in memory without writing.

## Architecture

- `frontend/src/`: `main.tsx` mounts `app/Alpha.tsx` (routes, presentation, session refresh) under React Router + TanStack Query. Pages live in `src/app/`, larger domains in `src/features/`. SK/EN dictionaries in `src/locales/`. Generated public API types come from `packages/contracts/http/` via `scripts/generate-api.mjs`.
- `backend/<service>/kapo/`: each service is its own uv workspace package and Django project, **all named `kapo`**, so never install two services in one Python env. Active: `gateway` (stateless ASGI entry, SPA delivery, session resolution, CSRF/origin checks, signs short-lived service context; no DB), `identity`, `marketplace` (catalog, drafts, revisions, publication, favorites), `moderation`, `ai-search` (conversational SK/EN search, pgvector, optional Ollama), `notifications`. `messaging` and `commerce` are foundations only, not started.
- Data ownership is strict: one PostgreSQL DB/role per service; no cross-service FKs, joins or credentials. Services talk via signed internal HTTP (`/internal/v1/*`, blocked at the gateway) and Kafka (`kapo.supply.events`, outbox/inbox in `kapo_support`, DLQ `kapo.events.dlq`). Each service runs its own migrations (`kapo/migrations/`); shared durability tables come from `kapo_support/migrations/`.
- Listing lifecycle: seller draft -> confirmed revision + `listing.submitted` outbox event -> Moderation case -> `moderation.decided` -> Marketplace applies it only to the exact pending revision.
- `packages/contracts/`: HTTP/event schemas (include planned, not-yet-mounted operations; the mounted endpoint table is in architecture.md). Change contracts together with runtime APIs, then `api:generate`.
- `infrastructure/compose/`: overlay files (compose, application, marketplace, identity, supply, orders) composed by bootstrap; Docker project `kapo-local`. Runtime Python deps are hash-pinned in `infrastructure/docker/requirements.lock` (exported from `uv.lock`).
- A Docker-free "native" search profile with SQLite exists: `scripts/dev/alpha_search.py` (see local-development.md).

## Rules

- Use http://localhost:8080 (not 127.0.0.1 or the Vite port) for auth, uploads and Google OAuth; they depend on that exact origin.
- Never wipe Docker volumes or reset databases to fix startup; bootstrap preserves data. `seed.ps1 -ResetSyntheticData` and `clear-alpha-catalog.ps1 -Apply` are destructive and need explicit user intent.
- Never commit `.env`, `artifacts/` (contains keys and credentials), databases, uploads or build outputs. Don't upload all of `artifacts/` anywhere.
- Spec Kit: everything is under `spec-kit/`; the authoritative feature is `spec-kit/specs/001-kapo-marketplace/`. For a Spec Kit command, follow `spec-kit/.agents/skills/speckit-<command>/SKILL.md` (copies also under `.claude/skills/`). Don't edit specs/plans/tasks or mark tasks complete without validation unless asked. Old docs may say `services/` (now `backend/`) or `specs/` (now `spec-kit/specs/`).
