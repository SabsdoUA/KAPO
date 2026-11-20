# Local Alpha demonstration

The demonstration covers Marketplace discovery and local item publishing. The approved MVP sequence resumes at T012. Its durable command, event and audit records still require implementation. The constitution file currently contains template placeholders.

| Capability | Alpha behavior |
| --- | --- |
| Home, categories, listing detail | React Router pages call the same-origin public API. GET categories and GET listings support cursors. Listings also support category and sort. Unknown listing IDs return 404. |
| Content and presentation | Twelve synthetic listings across five categories, EUR prices, existing Figma-export product imagery and capybara assets. Dark and cream themes, responsive navigation and SK/EN controls. Listing content stays in its authored language. |
| Saved items | Local browser storage, including after reload. Account synchronization is planned. |
| Search | Case-insensitive title/city matching over the demo catalog. The assistant area identifies this as local search. AI proposals and monitoring are planned. |
| Publishing | The loopback profile validates item fields and 1 to 10 JPEG, PNG or WebP photos. It re-encodes photos and saves them with the listing in one SQLite transaction. |
| Transactions | Listings are ineligible for purchase. Authentication, chat, negotiation, checkout, delivery integration, auctions and moderation remain outside this slice. |

## Architecture

The canonical frontend uses generated T011 types, TanStack Query and React Router. Synthetic data lives in isolated Marketplace Django tables. Both profiles use the same migrations, fixture and views. The Windows loopback launcher dispatches read requests directly to the Django WSGI application and serves the frontend with the gateway static handler. The full Compose gateway proxies the same routes to Marketplace over HTTP. PostgreSQL credentials and tables stay with the service. SQLite is explicitly restricted to local/test mode. No cross-service writes or external provider calls are needed for this demo.

## Verification on Windows, 2026-11-19

- Built the frontend, checked TypeScript, generated API freshness and ESLint. The available Node runtime was 26.13.0. Node 24 remains the project target.
- Started the Windows launcher and verified HTTP responses on localhost:8090. The smoke command validates all twelve detail documents and both paged responses against T011, retrieves media and SPA entry points, checks category filtering, invalid requests, pagination and read-only behavior. Five categories loaded.
- The contract and unit suites passed (71 tests). The Vite development proxy returned real listing JSON. The full Compose configuration resolved. Docker Desktop denied access to its engine, so both PostgreSQL integration probes failed before container startup.
- Headless Chrome exited before opening a debugging session. Browser interactions and visual comparison with Figma still require a walkthrough. HTTP deep-link checks verify delivery of the SPA entry point.

Use the [README](../../README.md) for native startup, readiness checks and the optional full infrastructure profile.

The central publishing form follows [Figma node 495:2353](https://www.figma.com/design/DqxBNWcOisanqw0IGguGTq/Untitled?node-id=495-2353). The Alpha write and media routes are enabled by the local launcher. The documented MVP contracts and moderated publishing workflow retain their existing scope.

## Home design implementation

The Alpha homepage implements [Figma node 582:1144](https://www.figma.com/design/DqxBNWcOisanqw0IGguGTq/Untitled?node-id=582-1144) using the original artwork, icons, and Inter font from the design export. Catalog cards remain backed by Django. Search uses the local catalog, and unavailable actions display an Alpha availability message. The production build, ESLint, formatting, API smoke check, and delivery of static assets passed. Automated browser capture remains pending.
