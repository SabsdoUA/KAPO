# Local Alpha demonstration

> This page records the retired native Alpha. The supported local Alpha uses Docker Compose and service-owned Identity sessions. Follow the [README](../../../README.md) for current startup, OAuth setup and verification.

The native demonstration covers Marketplace discovery, Google registration/sign-in, private profiles, account-scoped favorites and local item publishing. The approved MVP sequence resumes at T012. Its durable command, event and audit records still require implementation. The constitution file currently contains template placeholders. See the [current readiness report](../../docs/release-evidence/spec-kit-readiness.md) for validation and remaining gaps.

| Capability | Alpha behavior |
| --- | --- |
| Home, categories, listing detail | React Router pages call the same-origin public API. GET categories and GET listings support cursors. Listings also support category and sort. Unknown listing IDs return 404. |
| Content and presentation | Twelve synthetic listings across five categories, EUR prices, existing Figma-export product imagery and capybara assets. Dark and cream themes, responsive navigation and SK/EN controls. Listing content stays in its authored language. |
| Saved items | Marketplace stores favorites by account and listing. Native Alpha resolves the Identity session for reads and writes. Unavailable listings remain removable. |
| Search | Case-insensitive title/city matching over the demo catalog. The assistant area identifies this as local search. AI proposals and monitoring are planned. |
| Publishing | The loopback profile validates item fields and 1 to 10 JPEG, PNG or WebP photos. It re-encodes photos and saves them with the listing in one SQLite transaction. |
| Transactions | Listings are ineligible for purchase. Chat, negotiation, checkout, delivery integration, auctions and moderation remain outside this slice. |

## Architecture

The canonical frontend uses generated T011 types, TanStack Query and React Router. Synthetic data lives in isolated Marketplace Django tables. Both profiles share the catalog models, migrations, fixture and read views. The Windows loopback launcher serves the frontend through the gateway static handler and dispatches Identity, favorites, catalog and local publication requests in process. The full Compose gateway proxies public catalog reads to Marketplace over HTTP. PostgreSQL credentials and tables stay with the service. SQLite is explicitly restricted to local/test mode. Catalog discovery runs offline. Live Google sign-in requires Google provider access.

## Verification on Windows, 2026-11-19

- Built the frontend, checked TypeScript, generated API freshness and ESLint. The available Node runtime was 26.13.0. Node 24 remains the project target.
- Started the Windows launcher and verified HTTP responses on localhost:8090. The smoke command validates all twelve detail documents and both paged responses against T011, retrieves media and SPA entry points, checks category filtering, invalid requests, pagination and read-only behavior. Five categories loaded.
- The contract and unit suites passed (71 tests). The Vite development proxy returned real listing JSON. The full Compose configuration resolved. Docker Desktop denied access to its engine, so both PostgreSQL integration probes failed before container startup.
- Headless Chrome exited before opening a debugging session. Browser interactions and visual comparison with Figma still require a walkthrough. HTTP deep-link checks verify delivery of the SPA entry point.

The central publishing form follows [Figma node 495:2353](https://www.figma.com/design/DqxBNWcOisanqw0IGguGTq/Untitled?node-id=495-2353). The Alpha write and media routes are enabled by the local launcher. The documented MVP contracts and moderated publishing workflow retain their existing scope.

## Home design implementation

The Alpha homepage implements [Figma node 582:1144](https://www.figma.com/design/DqxBNWcOisanqw0IGguGTq/Untitled?node-id=582-1144) using the original artwork, icons, and Inter font from the design export. Catalog cards remain backed by Django. Search uses the local catalog, and unavailable actions display an Alpha availability message. The production build, ESLint, formatting, API smoke check, and delivery of static assets passed. Automated browser capture remains pending.

## Google sign-in in the native Alpha

Both authentication pages start the same backend authorization-code flow. Configure a Google Web application with the exact redirect URI `http://localhost:8080/api/auth/google/callback`. Supply GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET through the local environment or the ignored root .env. Restart the native launcher after changing configuration. The Alpha requests openid, email and profile.

Identity owns `artifacts/alpha/identity.sqlite3`. An issuer and subject identify the account. A verified email collision blocks registration and directs the user to the original sign-in method. The backend consumes browser-bound authorization state once, validates PKCE and nonce, checks the Google signature and claims, and issues a revocable cookie with a fixed seven-day lifetime. Logout requires a same-origin POST. `GET /api/auth/session` returns the account email, username and avatar URL when signed in.

The isolated integration test in scripts/test/google_alpha_smoke.py exercises the Alpha WSGI entry point using an ephemeral signing key and simulated Google endpoints. A live Google consent and callback still require a test account. Password recovery and explicit account linking remain separate Spec Kit work items.

## Private account profiles

The native launcher creates the Identity profile table in the existing identity.sqlite3. It adds one profile to each older account and preserves existing sessions. A new Google account requests the profile scope and copies available signed given/family names and a supported Google avatar once. Later sign-ins resolve the same issuer and subject and leave the stored profile intact. An unavailable image uses the username initial.

The authenticated sidebar links to /profile and /account/settings. The profile resource lives under /api/auth/profile so the existing restricted session cookie applies. GET returns the current user's private profile. PATCH validates the editable fields and the revision, returning a conflict for stale saves or duplicate usernames. Email remains the verified sign-in address. The avatar subresource supports GET, PUT and DELETE. Writes require the configured origin. Images are limited to 4 MiB and converted to metadata-free JPEGs up to 384 pixels on the longest edge. Profile and avatar reads are private and uncached.

Run scripts/test/google_alpha_smoke.py with the native Alpha Python environment for the signed-provider fixture, migration, account isolation, edits, avatar lifecycle and reauthentication. Run npm --prefix frontend run test:profile for the React profile and navigation checks.
