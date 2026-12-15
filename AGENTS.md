# KAPO agent guide

Shared instructions for Codex and Claude Code (CLAUDE.md imports this file). KAPO is a
marketplace: React 19 + Vite frontend and Django/ASGI microservices, run locally with Docker
Desktop on Windows. Use PowerShell 7 from the repository root. README.md is in Slovak; the
authoritative English references are `spec-kit/docs/architecture.md` (components, mounted
endpoints) and `spec-kit/docs/local-development.md` (startup, settings, verification).

## Where things are

| Area | Path / entry point |
| --- | --- |
| App shell, routes | `frontend/src/main.tsx` mounts `frontend/src/app/Alpha.tsx` (React Router + TanStack Query) |
| Homepage `/` | `Catalog` in `frontend/src/app/CatalogPage.tsx`; sidebar and assistant field in `app/HomeChrome.tsx` |
| Other pages | `frontend/src/app/*Page.tsx`; larger domains in `frontend/src/features/` (search, messaging, orders, moderation, ...) |
| SK/EN text | Shared strings in `frontend/src/app/messages.ts`; locale and theme selection in `frontend/src/locales/index.ts`. Most page text is inline in the component (`lang === 'sk' ? ... : ...` or `{ sk, en }` objects). Change both languages. |
| Styles | Global: `frontend/src/styles/tokens.css`, `components.css`, `motion.css`, `app/alpha.css`; page/feature CSS next to the component (`app/sell.css`, `features/orders/orders.css`, ...) |
| Browser API client | `frontend/src/app/api/*.ts`; generated types `app/api/generated.ts` from `packages/contracts/http/` (`npm --prefix frontend run api:generate`) |
| Gateway (public `/api` routing, SPA delivery, sessions, CSRF) | `backend/gateway/kapo/` (`routes/`, `middleware.py`) |
| Services | `backend/<service>/kapo/`: `identity`, `marketplace`, `moderation`, `ai-search`, `notifications`, `messaging`, `commerce`, shared code in `packages/service-support/kapo_support/` |
| AI search | `backend/ai-search/kapo/`: `search_api.py`, `conversations.py`, `understanding.py`, `search.py`, `providers/` (offline parser, Ollama); frontend in `frontend/src/features/search/` |
| Contracts | `packages/contracts/` (HTTP + events; includes planned operations, mounted ones are listed in architecture.md) |
| Docker | `infrastructure/compose/*.yml` (overlays combined by bootstrap), `infrastructure/docker/*.Dockerfile`, `infrastructure/docker/requirements.lock` |
| Dev/test scripts | `scripts/dev/` (bootstrap, seed, native search), `scripts/test/` (`check.ps1`, smoke, search evaluation); CI in `.github/workflows/ci.yml` |
| Tests | `tests/unit`, `tests/contract`, `tests/integration` (pytest), `tests/e2e` (Playwright), frontend scripts in `frontend/tests/` |

Every service is a Django project named `kapo`: never install two services into one Python
environment. Data ownership is strict (one PostgreSQL DB per service, no cross-service joins);
services talk via signed `/internal/v1/*` HTTP and Kafka. Details: architecture.md.

## Start and serve

Prerequisites: Docker Desktop, Python 3.13, uv, Node 24 (`frontend/.node-version`; the static
suite refuses other Node versions).

```powershell
# Full local Alpha (Compose project kapo-local); preserves .env, keys and volumes
pwsh -File scripts/dev/bootstrap.ps1 -Profile full -Providers fake -Supply
.\.venv\Scripts\python.exe scripts/test/alpha_smoke.py

# Refresh the Python dev environment (.venv) without Docker
uv --cache-dir artifacts/cache/uv sync --only-group dev --locked

# Isolated test stack for live E2E (project kapo-test, http://localhost:18080)
pwsh -File scripts/dev/bootstrap.ps1 -Profile full -Providers fake -Supply -TestStack

# Frontend source with hot reload; proxies /api to the running Alpha on :8080
npm --prefix frontend run test:serve
```

`-Profile infra` starts only shared infrastructure. The Ollama model server (`ollama` in
`supply.yml`, profile `ollama`) starts only when `.env` points `AI_SEARCH_OLLAMA_URL` or
`MODERATION_OLLAMA_URL` at `http://ollama:11434`. A Docker-free guest search profile exists
(`scripts/dev/alpha_search.py`, see local-development.md, "Native guest discovery").

| URL | What |
| --- | --- |
| http://localhost:8080 | Alpha: gateway container `kapo-local-gateway-1` serving the approved frontend snapshot + all `/api` |
| http://localhost:5173 | `test:serve`: Vite dev server on frontend source (HMR) |
| http://localhost:8025 | Mailpit (synthetic account email) |
| http://localhost:18080 / :18025 | Test stack gateway / Mailpit |
| 127.0.0.1:11434 | Ollama (when enabled) |

Use http://localhost:8080 (not 127.0.0.1 or a Vite port) for sign-in, account changes, photo
uploads and Google OAuth; they depend on that exact origin.

### What serves the site and when it updates

- **:8080 does not build from source.** The gateway image copies `artifacts/frontend-active/`,
  whose files and SHA-256s are pinned in `frontend/approved-build.sha256`. Bootstrap and
  `npm --prefix frontend run build` only *verify* that snapshot; `npm run dev`/`preview` serve the
  same snapshot. A source change appears on :8080 only after it is built into the snapshot and
  the gateway image is rebuilt (see the UI workflow below).
- **Vite `test:serve` updates the browser on save** (HMR) for `frontend/src`.
- **Backend containers do not hot-reload.** After a Python change, rebuild and restart through
  bootstrap (it rebuilds images and runs migrations).
- Check which build is live: compare the asset names in the served HTML with the snapshot.

```powershell
[regex]::Matches((Invoke-WebRequest http://localhost:8080/).Content, '/assets/index-[\w-]+\.(css|js)').Value
[regex]::Matches((Get-Content artifacts/frontend-active/index.html -Raw), '/assets/index-[\w-]+\.(css|js)').Value
docker inspect kapo-local-gateway-1 --format '{{.Config.Image}} {{.Created}}'
```

  A Vite page instead contains `/@vite/client`.

## Workflow

**Small UI change**

1. Find the page's route in `app/Alpha.tsx`, then edit the component, its CSS and both SK/EN strings.
2. With the Alpha running, start `npm --prefix frontend run test:serve` and check the affected page
   on http://localhost:5173 (read-only pages; use :8080 for sign-in, selling and uploads).
3. Run `npm --prefix frontend run lint`, `typecheck`, `format:check`; `test` if you touched
   accounts, profile, wishlist or search history; the matching `tests/e2e/*.spec.ts` if one covers the page.
4. Only if the change must be visible on :8080: build into a staging folder, swap it into
   `artifacts/frontend-active/`, rewrite `frontend/approved-build.sha256`, run
   `npm --prefix frontend run build`, then rebuild the gateway image and recreate only
   `gateway`. The local, untracked `artifacts/deploy-main.ps1` does exactly this and checks the
   served stylesheet: `pwsh -File artifacts/deploy-main.ps1`.

**Backend or AI search change**

- Targeted first: `.\.venv\Scripts\python.exe -m pytest tests/unit/test_x.py::test_name`.
  AI search: `tests/unit/test_search_*.py`, `test_quick_search.py`, `test_listing_assistant.py`,
  `tests/contract/test_search.py`; offline quality check
  `$env:PYTHONPATH='backend/ai-search;packages/service-support'; .\.venv\Scripts\python.exe scripts/test/evaluate_search.py`.
  Live probe against :8080: `scripts/test/live_search_probe.py` (see its docstring).
- API change: edit `packages/contracts/http/` with the runtime API, then
  `npm --prefix frontend run api:generate` and `api:check`; run `-Suite contract`.
- Broader suites when you change shared code (`kapo_support`, gateway, events, migrations) or before
  handing off a multi-service change. Integration needs the Docker stack + Mailpit; e2e live
  journeys need the test stack plus `$env:KAPO_E2E_LIVE_IDENTITY='1'` and `$env:KAPO_E2E_LIVE_SUPPLY='1'`.

```powershell
pwsh -File scripts/test/check.ps1 -Suite static       # Node 24 only; CI runs static, unit, contract
pwsh -File scripts/test/check.ps1 -Suite unit
pwsh -File scripts/test/check.ps1 -Suite contract
pwsh -File scripts/test/check.ps1 -Suite integration
pwsh -File scripts/test/check.ps1 -Suite e2e
node frontend/node_modules/@playwright/test/cli.js test --config playwright.config.ts tests/e2e/search.spec.ts
```

Results go to `artifacts/<suite>/result.json` and `junit.xml`. Lint: ruff (line length 100),
mypy strict on `packages/service-support/kapo_support` only.

## Spec Kit

Everything lives in `spec-kit/`; the authoritative feature is
`spec-kit/specs/001-kapo-marketplace/` (spec, plan, tasks, contracts, quickstart). For a
`speckit-<command>` request use the auto-loaded skill (`.agents/skills/` for Codex,
`.claude/skills/` for Claude Code; canonical copies in `spec-kit/.agents/skills/`). Their scripts
are `spec-kit/.specify/scripts/powershell/*.ps1`, run from the repository root. The root
`.specify/` (bash scripts, no feature set) is the Spec Kit installer's state, not the active
setup. Do not mark tasks complete without validation, and do not change spec content unless the
user asks for a requirements or planning update. Old docs may say `services/` (now `backend/`),
`specs/` (now `spec-kit/specs/`) or `.specify/` (now `spec-kit/.specify/`).

## Rules

- Never wipe Docker volumes, `down -v`, prune, or reset databases to fix startup.
  `scripts/dev/seed.ps1 -ResetSyntheticData` and `scripts/dev/clear-alpha-catalog.ps1 -Apply`
  are destructive and need explicit user intent.
- Never commit `.env`, `artifacts/` (keys, credentials, snapshots), databases, uploads,
  dependencies or build outputs, and never upload all of `artifacts/` anywhere.
- Keep service data boundaries; change contracts together with runtime APIs.
