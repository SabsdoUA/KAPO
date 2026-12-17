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

## Local development

Use Docker Desktop (Linux), Python 3.13, uv and Node 24. From PowerShell 7 at the root:

```powershell
uv --cache-dir artifacts/cache/uv sync --only-group dev --locked
pwsh -File scripts/dev/bootstrap.ps1 -Profile full -Providers fake -Supply
.\.venv\Scripts\python.exe scripts/test/alpha_smoke.py
npm --prefix frontend run test:serve
```

- Use http://localhost:8080 for sign-in, account changes, selling, uploads and Google OAuth.
  The exact origin matters. Mailpit is on :8025. Repeat bootstrap after Python changes
  to rebuild containers and apply migrations. For Docker-free guest search see the runbook.
- Vite at http://localhost:5173 serves source with HMR and proxies /api to :8080.
  Use it for read-only UI checks. Use `npm --prefix frontend run check:bundle` to compile
  source in memory. The build script verifies the approved snapshot. Dev and preview serve it.
- Both Docker builds use the repository root. The backend uses .dockerignore. The gateway
  uses infrastructure/docker/gateway.Dockerfile.dockerignore to admit only
  artifacts/frontend-active/ and frontend/approved-build.sha256 as COPY inputs.
  Keep both intact. Bootstrap needs an approved snapshot even on a fresh checkout.
- Only when publishing a UI change to :8080, stage a Vite build, swap the snapshot,
  regenerate the SHA-256 manifest, run `npm --prefix frontend run build`, rebuild the
  gateway image and recreate only gateway. If present, `pwsh -File artifacts/deploy-main.ps1`
  performs this local workflow. Compare served JS/CSS names with the snapshot index.html.

## Verification

- UI changes require frontend lint, typecheck, format:check and relevant Playwright specs.
  Run `npm --prefix frontend test` for account, profile, wishlist or search history changes.
- Start backend checks with `.\.venv\Scripts\python.exe -m pytest tests/unit/test_gateway.py`
  or the relevant test module. For search, include tests/contract/test_search.py and run
  scripts/test/evaluate_search.py with PYTHONPATH set to `backend/ai-search;packages/service-support`.
- After API changes run `npm --prefix frontend run api:generate` and `npm --prefix frontend run api:check`.
- CI runs `pwsh -File scripts/test/check.ps1 -Suite static`, then unit and contract.
  Results are under artifacts/<suite>/. Integration requires Alpha and Mailpit.
  For live e2e add -TestStack to the full bootstrap command (kapo-test on :18080,
  Mailpit :18025) and set KAPO_E2E_LIVE_IDENTITY and KAPO_E2E_LIVE_SUPPLY to 1.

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
