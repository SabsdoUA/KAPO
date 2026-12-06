# Local development and verification

This is the runtime runbook for the current Docker Alpha. Approved requirements and future interfaces remain in `spec-kit/specs/001-kapo-marketplace/`; they are not a claim of implemented behavior.

## Start the Alpha

Use Docker Desktop's **local Linux engine**, PowerShell 7, Python 3.13, uv 0.13.7 and Node 24. `frontend/.node-version` and `frontend/package.json` select Node 24; a newer system Node does not satisfy the static dispatcher. Each Django service uses a package named `kapo`, so install and run services in separate environments or containers.

From the workspace root:

```powershell
pwsh -File scripts/dev/bootstrap.ps1 -Profile full -Providers fake -Supply
```

The command generates `.env` only when absent, validates it without printing values, starts infrastructure, provisions seven owner databases and two private S3 buckets, installs locked dependencies, builds images, applies active-owner migrations and seeds missing synthetic rows. Catalog seeding also creates missing Supply category records after fresh migrations, without replacing existing category configuration. Existing `.env`, generated service keys, catalog edits and persistent volumes are preserved. Fixture credentials are generated only for newly created synthetic accounts and merged into the ignored credentials file; the command does not reset existing passwords.

`-Profile infra` starts only shared local infrastructure. `-Profile full` activates the catalog and gateway. `-Identity` adds Identity and transactional account email. `-Supply` also adds Moderation, AI/Search and the Marketplace, Moderation and Search Kafka workers, and implies `-Identity`. The full local Alpha uses `-Supply`. Messaging and Commerce remain inactive foundations.

| Local address | Purpose |
| --- | --- |
| `http://localhost:8080` | Primary application and all browser APIs |
| `http://localhost:8025` | Mailpit inbox for synthetic account email |
| `127.0.0.1:1025` | Local SMTP sink |
| `127.0.0.1:5432` | PostgreSQL; service-owned credentials |
| `127.0.0.1:19092` | Host Kafka listener; containers use `kafka:9092` |
| `127.0.0.1:8333` | Authenticated local S3 interface |

The Compose project is `kapo-local`, with network `kapo-local_default`. Named volumes `postgres-data`, `kafka-data` and `object-data` hold persistent state. Kafka also creates anonymous configuration/secret mounts. Do not prune images or volumes, use `down -v`, or remove a database to fix startup. Inspect resource ownership and preserve data first. Rebuild/restart through bootstrap after source changes; container images do not hot-reload repository code.

Compose names containers `kapo-local-<service>-1`. Notifications runs as `notifications-account-worker` for account mail, `notifications-search-worker` for saved search matches, and `notifications-api` for browser APIs. The API keeps the internal `notifications-web` alias used by the Gateway. The local services restart with Docker unless they were explicitly stopped. Health checks probe every second while a container starts and every 30 seconds once it is healthy (PostgreSQL every 10 seconds, Kafka every 60 seconds, because each Kafka probe starts a JVM). Application services wait for a healthy PostgreSQL, and Marketplace also waits for object storage. Kafka runs with a 512 MiB maximum heap.

The full profile runs Redis on a private Docker network shared with Marketplace. Redis has no host port and stores the first public category page for up to 30 seconds. PostgreSQL owns the category data and serves requests directly when the Redis cache is unavailable. Redis uses a 64 MiB eviction budget and keeps its cache in memory.

## Frontend development

Keep Docker Alpha running on port 8080, then run:

```powershell
npm --prefix frontend run dev
```

Vite previews the approved files in `artifacts/frontend-active/` and proxies `/api` to `http://127.0.0.1:8080`. `KAPO_DEV_API_ORIGIN` overrides that proxy. Account mutations and signed S3 photo uploads require the configured public origin. Use **`http://localhost:8080` for end-to-end authentication and selling**. Docker and the native launcher use the same files pinned by `frontend/approved-build.sha256`. Restore the approved snapshot before bootstrapping a fresh checkout. Playwright uses `test:serve` for isolated source tests.

## Secrets and environment settings

`.env.example` is a template, not a runnable credentials file. `scripts/dev/validate_environment.py` and `infrastructure/compose/environment.schema.json` validate its generated counterpart. Never print `.env`, expanded Compose configuration, authentication cookies, OAuth codes, or generated credentials into shared logs.

| Configuration | Actual use |
| --- | --- |
| `APP_ENV`, `PROVIDER_MODE`, `LIVE_*` | Environment validation. Bootstrap accepts local fake/sandbox configurations; the complete Identity/Supply Alpha requires fake mode. Live delivery and production startup fail closed. |
| `*_DATABASE_URL`, `*_SERVICE_SECRET`, `POSTGRES_ADMIN_PASSWORD` | Provisioning and owner-local PostgreSQL settings. Application services receive their own database and secret. |
| `S3_*` | Resource provisioning and Marketplace photo adapter. Current bucket names are `kapo-originals` and `kapo-derivatives`; private originals never become catalog image URLs. |
| `artifacts/identity-keys.env`, `artifacts/identity-notifications-key.env`, `artifacts/supply-keys.env` | Dedicated browser-CSRF, evidence and service-to-service signing keys generated by bootstrap. They are separate from generic reserved session/signing settings in `.env`. |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Optional real Google Web application configuration, passed only to Identity. An unconfigured start request returns a safe 503. |
| `GOOGLE_REDIRECT_URI` | Template value documents the callback. The local Identity Compose overlay derives the effective callback from its public origin, normally `http://localhost:8080/api/v1/auth/google/callback`. Register that exact URI with Google. |
| `SMTP_*`, sender/reply settings | Retained provider configuration foundations. The active worker uses the local Mailpit adapter; these settings do not enable real email. |
| `KAFKA_BOOTSTRAP_SERVERS` | Infrastructure setting. The current supply worker uses the fixed local `kafka:9092` transport. |
| `REDIS_URL` | Marketplace category cache. Compose defaults to `redis://redis:6379/0`; an empty value disables caching. |
| `AI_SEARCH_OLLAMA_MODEL`, `AI_SEARCH_EMBEDDING_MODEL`, `AI_SEARCH_VISION_MODEL`, `AI_SEARCH_OLLAMA_URL` | Local Ollama model tags and origin. Empty tags select the offline SK/EN parser and lexical retrieval, or disable photo analysis for the vision tag. |
| `AI_SEARCH_VISION_MODE` | Use `caption` for SmolVLM on a CPU or `structured` for a model that can reliably produce structured photo evidence. The default is `structured`. |
| `AI_MODEL`, `AI_SEARCH_LISTING_MODEL` | `rules` extracts explicitly supplied attributes from seller text and uses approved Marketplace asking prices for comparisons. `fake` selects synthetic pricing for designated fixture tests. `ollama` with a local vision tag adds scoped photo proposals and requires the evaluation in the [provider decision](decisions/ai-provider.md). |
| `GUEST_AI_SUCCESS_LIMIT`, `ACCOUNT_AI_SUCCESS_LIMIT`, `GUEST_AI_IP_ATTEMPTS_PER_HOUR` | Defaults are 10 and 100 successful turns each UTC day, and 30 gateway-network attempts each UTC hour. Quota reservations expire after 45 seconds. |

Google authentication uses server-side authorization-code exchange, PKCE, nonce, browser-bound single-use state and verified RSA ID tokens. Existing-email collisions require authenticated linking. Open **Settings → Link your Google account**; sign in again when recent authentication is required. Tokens from email verification/recovery links use fragments and are removed after successful submission. Real Google consent/callback needs a configured account and separate interactive verification; synthetic tests do not prove provider registration.

## Run local semantic search

The verified Alpha uses the bilingual parser and PostgreSQL lexical ranking with local BGE-M3 vectors. Marketplace search uses current approved seller listings. When those have no exact match, local Alpha may also show its separately labeled, non-purchasable catalog examples.

On a fresh machine, start the Supply profile once to create the Compose network, then create the private model server and download its embedding model.

```powershell
docker run -d --name kapo-local-ollama --restart unless-stopped --network kapo-local_default --network-alias ollama -e OLLAMA_NO_CLOUD=1 -e OLLAMA_NUM_PARALLEL=1 -e OLLAMA_MAX_LOADED_MODELS=3 -v kapo-local-models:/root/.ollama ollama/ollama:0.40.18
docker exec kapo-local-ollama ollama pull bge-m3
docker exec kapo-local-ollama ollama pull qwen3:0.6b
docker exec kapo-local-ollama ollama pull qwen3.5:9b
docker exec kapo-local-ollama ollama pull hf.co/ggml-org/SmolVLM-256M-Instruct-GGUF:Q8_0
```

If the Ollama container already exists and is stopped, run `docker start kapo-local-ollama` instead. If the Compose network was recreated, attach the existing container to the new network with `docker network connect --alias ollama kapo-local_default kapo-local-ollama`.

Set these values in the local `.env`, then rerun the Supply bootstrap command. The Search worker indexes missing vectors. Run `docker exec kapo-local-ai-search-1 python -m django index_embeddings` to fill the index immediately.

```dotenv
AI_MODEL=rules
AI_SEARCH_OLLAMA_URL=http://kapo-local-ollama:11434
AI_SEARCH_OLLAMA_MODEL=qwen3.5:9b
KAPO_OLLAMA_THREADS=4
AI_SEARCH_EMBEDDING_MODEL=bge-m3
AI_SEARCH_VISION_MODEL=hf.co/ggml-org/SmolVLM-256M-Instruct-GGUF:Q8_0
AI_SEARCH_VISION_MODE=caption
MODERATION_OLLAMA_URL=http://ollama:11434
MODERATION_OLLAMA_MODEL=qwen3:0.6b
KAPO_OLLAMA_KEEP_RESIDENT=1
```

The resident-model option is intended for the dedicated Docker runner at `http://ollama:11434`. It keeps BGE-M3, the Moderation Qwen model and the search model loaded across idle periods. With `qwen3.5:9b` the three runners use roughly 9 GB on this host. The Search and Moderation workers check for unloaded models every 30 seconds and preload them separately from user requests. After an Ollama restart, check both models with `docker exec kapo-local-ollama ollama ps`. To restore idle expiry, set `KAPO_OLLAMA_KEEP_RESIDENT=0`, recreate the application services, and restart Ollama to clear the models already in memory.

### Described needs

`AI_SEARCH_OLLAMA_MODEL` lets buyers describe what they need in their own words ("I want to get into music", "something for my new car"). The model first reads the whole request with the earlier messages of the same search and names kinds of items that would serve it, a budget, exclusions, or one question it must ask first. Retrieval then embeds the request and every named kind and fuses the nearest listings from all active listings that pass the hard filters, so a listing is found even when its title shares no word with the request. The model finally reads the best eight candidates and returns the ones that help, each with a short reason shown on its card. Model names and short queries whose words appear in a listing title ("iphone 16 pro", "gucci bag") skip the model and answer from the index at once.

Ollama reloads a model whenever the thread count or context size changes, so every AI/Search call sends the same `num_ctx` and the `KAPO_OLLAMA_THREADS` value, and the Search worker keeps the search model resident next to BGE-M3 and the Moderation model; the runner therefore needs `OLLAMA_MAX_LOADED_MODELS=3`. On an 8-core CPU shared with the rest of the stack, 4 threads generated about 3.4 tokens per second against about 1 with all 8. Expect about 25–35 seconds for the first, indexed answer to a described need and about 60 more for the model's review of the candidates.

Buyer photo search uses SmolVLM captions for similarity on the CPU profile. Exact model matches require legible brand and model evidence from a structured vision model and independent agreement with the catalog. Both installed Qwen3.5 tags exceeded the inference deadline in local CPU probes. Qwen3 0.6B handles text and BGE-M3 embeds text, including product terms extracted from photos. AI/Search decodes and resizes up to three JPEG, PNG or WebP images per turn and sends the cleaned pixels to the local runner. Conversation history stores search terms and result references. Labelled Alpha examples remain unavailable for purchase.

The Moderation worker reads confirmed text and attributes from Marketplace and runs Qwen locally. Clear approvals publish the exact revision. Human-review cases appear in the staff queue. If two attempts fail or the automated submission reaches its five-minute deadline without a decision, the seller can confirm and retry the saved draft and photos. During a revision check, the previous published revision is protected by the existing Marketplace rules.

## Implemented navigation

| Route | Entry and access |
| --- | --- |
| `/` | Brand link; public catalog and server-side title/location keyword filtering |
| `/categories`, `/listings/:id` | Public category navigation, cards and quick view |
| `/favorites` | Favorites navigation; account collection, guest sign-in prompt |
| `/saved-searches` | Private search conversation history, filter, reopen and delete |
| `/saved-searches/alerts` | Confirmed search monitors, pause/resume/delete, price ceiling edits, owner inbox and email preference |
| `/profile` | Signed-in Account overview or avatar menu; private profile and avatar |
| `/account/settings` | Signed-in Settings, avatar menu or profile tab; privacy and display preferences |
| `/link-google` | Account settings; backend requires recent authentication to link |
| `/sell?new=…` | Sell an item or Help me sell opens a new authenticated listing draft |
| `/my-listings` | My listings opens saved drafts and their editors |
| `/review-queue` | Dedicated operations URL; Identity staff grants enforced by Moderation. A role-aware sidebar entry is still absent. |
| `/sign-in`, `/sign-up`, `/recover-account`, `/verify-email`, `/reset-password` | Account forms, recovery links and local account emails |

Saved searches match new approved, purchase-eligible publications by current typed criteria and keywords. Email is opt-in and stays in Mailpit in this profile. Semantic alert relevance, reconciliation beyond retained broker replay, messaging, and purchases remain in the MVP task list. Auctions and autonomous negotiation are Release 2 scope.

## Native guest discovery

Verify the approved frontend with Node 24, then launch the native profile from the workspace root. Use a free port if the Docker Alpha already owns 8080.

```powershell
npm --prefix frontend run build
uv run --locked --only-group dev --with uvicorn==0.54.0 --with boto3==1.43.126 python scripts/dev/alpha_search.py
```

Open `http://localhost:8080` and use the KAPO assistant field. The launcher keeps SQLite owner databases and generated keys under `artifacts/native-search/`. It provisions only categories. Conversational search uses approved Marketplace supply, which starts empty in a fresh native database. The native profile provides guest discovery. Use full Supply for accounts, listing publication, photo storage, Kafka and PostgreSQL semantic ranking.

## Local model configuration

Install a local Ollama runtime, disable its cloud features with `OLLAMA_NO_CLOUD=1`, and pull only the models you intend to evaluate. Bind the model API to loopback or the private Docker network. Keep customer inputs out of evaluation.

```powershell
ollama pull qwen3.5:4b
ollama pull bge-m3
$env:AI_SEARCH_EMBEDDING_MODEL = 'bge-m3'
pwsh -File scripts/dev/bootstrap.ps1 -Profile full -Providers fake -Supply
docker exec kapo-local-ai-search-1 python -m django index_embeddings
```

The default Docker host alias is `http://host.docker.internal:11434`. Set `AI_SEARCH_OLLAMA_URL` to `http://ollama:11434` when the local runner joins the compose network at alias `ollama`. Keep `AI_SEARCH_OLLAMA_MODEL` empty for the measured Alpha setup. Set it temporarily for synthetic structured-output evaluation, or use `--ollama-model qwen3.5:4b` with the native launcher. The search request falls back to the offline parser on model failure and to lexical ranking when vectors are unavailable. The embedding command resumes across reruns and writes only vectors for current approved revisions. Re-run it after supplying new approved listings or switching model tags.

For general multilingual search, set `AI_SEARCH_OLLAMA_MODEL` to a locally installed multilingual text model. The interpreter translates product terms for catalog search and passes conditions, EUR budgets and other supported requirements through the existing criteria checks. `AI_SEARCH_INTERPRET_TIMEOUT` defaults to eight seconds and accepts values from one to fifteen. For conversational requests that indexed retrieval cannot settle (a purpose, a recipient or a described need rather than a product name), the same model reads the buyer's words and up to 10 candidate listings that already pass every hard filter, and rates each one as a fit, a possible fit or unrelated; possible fits are shown as similar listings. `AI_SEARCH_JUDGE_TIMEOUT` bounds that step (default 85 seconds, 5 to 90); on CPU-only hosts it typically takes 35 to 55 seconds, and one judgment runs at a time. Short product and model queries that the index already matches skip it, and the indexed result is used whenever the model is busy, slow or unavailable. The site shows the indexed result at once (`defer_review` on the turn) and then asks for the model's review with `POST /api/v1/search/sessions/{id}/review`, which replaces the results of the same turn; a new turn discards a review that is still running. When the search model is configured, the Search worker also asks it once per approved revision for short English and Slovak search words (other names, uses and typical buyers of the item). They extend the indexed description and the listing's embedding, never the listing itself. This background work runs only after two quiet minutes without search turns, one listing at a time, and stops as soon as a buyer searches. Common multilingual product phrases can still use the offline index when the interpreter is disabled or unavailable. Coverage for free-form queries depends on the configured model.

## Verification commands

Run from the repository root with Node 24 selected:

```powershell
pwsh -File scripts/test/check.ps1 -Suite static
pwsh -File scripts/test/check.ps1 -Suite unit
pwsh -File scripts/test/check.ps1 -Suite contract
pwsh -File scripts/test/check.ps1 -Suite integration
.\.venv\Scripts\python.exe scripts/test/alpha_smoke.py
```

Static verification includes Ruff lint/format, the configured strict mypy targets, Python runtime dependency audit, generated API checks, frontend lint/format/types, account/profile/wishlist tests, build and npm audit. It does not type-check every unannotated Django view. Integration needs the local Docker stack and Mailpit and explicitly enables the supply lifecycle probes. Most domain probes use fresh isolated SQLite databases; PostgreSQL role isolation and Kafka replay probes exercise real local infrastructure. This does not replace future PostgreSQL concurrency/load coverage.

Install the matching Playwright browser once, then enable both deployed journeys:

```powershell
node frontend/node_modules/@playwright/test/cli.js install chromium
$env:KAPO_E2E_LIVE_IDENTITY = '1'
$env:KAPO_E2E_LIVE_SUPPLY = '1'
pwsh -File scripts/test/check.ps1 -Suite e2e
```

`PLAYWRIGHT_BROWSERS_PATH` can point to an ignored workspace cache. `KAPO_E2E_CHANNEL` can select an installed compatible browser. The suite starts Vite on port 4175 for mocked tests. Live journeys use port 18080 and credentials under `artifacts/test-stack/`. Start the isolated Docker project with `pwsh -File scripts/dev/bootstrap.ps1 -Profile full -Providers fake -Supply -TestStack`. Its database, Kafka, object store, Mailpit and test fixtures use separate resources from Alpha.

Suite results live in ignored `artifacts/<suite>/result.json` and `junit.xml`; Playwright failure details live in ignored `test-results/`. CI uploads only the explicit suite reports. Never upload all of `artifacts/`, because it also contains local keys and credentials. Load, recovery, live provider and release-gate suites still fail explicitly when their fixtures/workflows are absent; empty suites are not successes.

## Contracts, database changes and packaging

Machine-readable HTTP documents in `packages/contracts/http/` include both implemented and planned operations. The actual mounted endpoints are listed in [architecture.md](architecture.md). Edit public machine contracts when changing runtime APIs, run `npm --prefix frontend run api:generate`, and verify `api:check`. Keep approved Spec Kit requirements/plans/tasks unchanged until the dedicated workflow.

Owner migrations live under each service's `kapo/migrations/`; common durability tables are installed separately in each active owner's database from `kapo_support/migrations/`. Never point a service at another owner's credentials or install multiple `kapo` applications in one Python environment. `seed_catalog` preserves existing rows by default. `scripts/dev/seed.ps1 -ResetSyntheticData` deliberately restores reserved synthetic catalog rows and requires the caller to choose that behavior.

The local bootstrap provisions the `vector` extension in `ai_search_db` before the AI/Search migrations. A separately provisioned database needs its administrator to install that extension before the AI/Search owner runs migrations.

After importing verified Alpha accounts into Identity and applying the current Marketplace migrations, reconcile their saved listings using the updated local containers.

```powershell
docker exec kapo-local-identity-1 python -m django export_alpha_actor_links |
    docker exec -i kapo-local-marketplace-1 python -m django reconcile_alpha_favorites
```

The reconciliation keeps the earliest save when both owner IDs already have the same listing. Legacy favorites without a verified link stay pending, and the same reconciliation can run again after more links are imported.

ASGI request connections close at request completion (`CONN_MAX_AGE=0`). If an older running image has already exhausted PostgreSQL connections, stop only this project's application containers before rebuilding; leave PostgreSQL/Kafka/object volumes intact. Do not increase the database limit to conceal an accumulating connection lifecycle bug. The integration suite sends 120 real catalog requests and checks that idle connections remain bounded.

For source handoff, run `python scripts/release/package-source.py` and inspect the resulting ignored `artifacts/github/kapo-source.zip`. The packager excludes local credentials, databases, dependencies, uploads, caches and build outputs and refuses symlinks for review. Commit only reviewed source changes; do not stage `.env`, `artifacts/` or runtime data.
