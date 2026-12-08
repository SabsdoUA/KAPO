# kapo. — AI marketplace frontend

> Historical reference documentation only. This directory no longer contains the runnable frontend, its package manifest, tests or Figma render snapshots. The active application is `frontend/` at the workspace root; use the root README and `spec-kit/docs/local-development.md`. The commands and capability descriptions below describe the archived reference export, not the current Docker Alpha.

Production-oriented React frontend for **kapo.**, an AI-assisted second-hand marketplace (Slovak / English, EUR).
It implements the Figma prototype screens: **Domov** (Home), **Detail predmetu**, **Kategórie**, **Obľúbené**,
**Moje vyhľadávania**, **Predať predmet** and **Prihlásenie / Registrácia**, together with their dialogs and states. All backend
capabilities sit behind typed service boundaries with clearly labelled **mock adapters**; no backend logic lives here.

## Quick start

Requirements: Node.js 22 and pnpm 10 (see `.mise.toml`).

```bash
pnpm install
pnpm dev            # http://localhost:8443 (PORT overrides)
```

Without any environment variables the app runs entirely on in-browser mocks.

### Environment variables

| Variable            | Purpose                                                                |
| ------------------- | ---------------------------------------------------------------------- |
| `VITE_API_BASE_URL` | API Gateway / BFF base URL. When unset, every service uses its mock.   |
| `VITE_REALTIME_URL` | WebSocket gateway for messaging / notifications / auctions (optional). |
| `VITE_USE_MOCKS`    | `true` forces mocks even when `VITE_API_BASE_URL` is set.              |

Values are validated at startup (`src/lib/api/config.ts`). Never put secrets in `VITE_*` variables — they are
embedded in the client bundle.

## Scripts

| Script           | What it does                                                                |
| ---------------- | --------------------------------------------------------------------------- |
| `pnpm dev`       | Vite dev server                                                             |
| `pnpm build`     | Production build to `dist/`                                                 |
| `pnpm preview`   | Serve the production build                                                  |
| `pnpm typecheck` | Strict TypeScript for the app (`tsconfig.json`) and Vite config             |
| `pnpm lint`      | ESLint (typescript-eslint strict type-checked, react-hooks, jsx-a11y)       |
| `pnpm format`    | Prettier for given files (`format:all` / `format:check` for the whole repo) |
| `pnpm test`      | Vitest + React Testing Library (unit, component and integration tests)      |
| `pnpm test:e2e`  | Playwright against `vite preview` (desktop 1440×952 and Pixel 7 projects)   |
| `pnpm check`     | typecheck → lint → format check → unit tests → build                        |

Playwright uses its managed browser by default. To use a system Chromium set
`PLAYWRIGHT_CHROMIUM_EXECUTABLE=/usr/bin/chromium`. Tests serve the production bundle on loopback.
The original Inter and Noto fonts load locally as WOFF2 with their SIL Open Font License notices.

## Project structure

```text
src/
├── app/                      # Composition root
│   ├── App.tsx               # Router + providers
│   ├── layout/AppShell.tsx   # Sidebar · content · AI assistant (desktop) / drawers (compact)
│   ├── overlays/OverlayHost  # Dialogs opened from the Home prototype
│   ├── providers/            # QueryClient, services context, <html> lang/theme sync
│   ├── router/               # Lazy route table, paths and error boundary
│   └── services/             # Services interface + createServices (mock vs gateway adapters)
├── assets/registry.ts        # Semantic names for the original Figma assets in public/assets
├── components/
│   ├── layout/               # Sidebar, nav items, language/theme switchers, compact header
│   └── ui/                   # Icon, Dialog, Drawer, SegmentedControl, ScrollArea
├── features/
│   ├── listings/             # Catalog model (Zod), Listings service, card/grid/discovery banner
│   ├── favorites/            # Favourites service (with save dates), toggle, saved cards, sorting
│   ├── ai-assistant/         # AI Search service + history, assistant panel/scenes, history dialogs
│   ├── authentication/       # Auth service boundary, credential schemas, AuthField
│   └── sell/                 # Sell form schema (React Hook Form + Zod), photo picker, fields
├── hooks/                    # useMediaQuery, useDocumentTitle
├── lib/
│   ├── api/                  # Config, typed HTTP client, ApiError, real-time boundary
│   ├── i18n/                 # SK/EN dictionaries, useI18n
│   ├── format/ utils/        # Price formatting, helpers
├── mocks/                    # MOCK fixtures shared by mock adapters
├── pages/                    # One module per route (Home, ListingDetail, Categories, Favorites, …)
├── stores/                   # Zustand: preferences, session profile, overlays, assistant drawer
└── test/                     # Vitest setup and renderApp helper
e2e/                          # Playwright specs + Figma baseline screenshot
```

## Architecture

- **Service boundaries.** Each backend microservice the UI talks to (via the gateway) has an interface
  (`ListingsService`, `FavoritesService`, `AiSearchService`, `RealtimeClient`) with a mock and an HTTP adapter.
  `createServices()` loads the adapter bundle for the configured mode; components reach services through hooks
  (`useServices()` → TanStack Query). Tests inject their own adapters through `renderApp({ services })`.
- **Untrusted data.** Every HTTP response is validated with Zod (`zod/mini`) before it reaches the UI; contract
  violations surface as `ApiError('validation')` and are not retried.
- **Server state** lives in TanStack Query (catalog, favourites, AI search results). Favourites update
  optimistically and roll back on failure. Favorites, AI history/results and personalized catalog queries are scoped
  to the current session. A session change drops the previous scope and resets route-local state.
- **Client state** is minimal: Zustand for persisted UI preferences (language, theme) and the active dialog. Catalog
  sort and the active AI search are URL state (`?sort=newest`, `?search=<searchId>`), so browser navigation and reload preserve results. Mock result IDs are local to the current browser session.
- **AI search flow.** The assistant sends text (or an image) to the AI Search service, which returns a `searchId`
  and ranked listing IDs; the Listings service hydrates them into the catalog. An empty result opens the designed
  “Žiadne výsledky” dialog. “Nová konverzácia” clears the search.
- **Per-route layout.** Routes declare a `handle` (`assistantScene`, `panel`) read by the app shell, so each screen
  shows its own assistant mascot/greeting (e.g. “Zaujíma ťa táto ponuka?” on the detail) and panel variant.
- **Forms.** The Sell and auth forms use React Hook Form with `zodResolver`; validation messages are i18n keys.
  Other inputs (composer, history rename) are single fields and use local state.
- **Session.** Only the profile returned by the Authentication service is kept (sessionStorage); tokens are expected
  as HttpOnly cookies set by the gateway. `RequireSession` is a UX guard — authorisation stays server-side.
  Post-login redirects only accept in-app paths (`safeRedirectTarget`).
- **Localisation.** All copy lives in `src/lib/i18n/messages/{sk,en}.ts`; the English dictionary is type-checked
  against the Slovak one. Prices use `Intl.NumberFormat` (EUR; `sk-SK` → “35 €”, `en-IE` → “€35”).
- **Theming & tokens.** Colours, radii, shadows and the Figma text styles are Tailwind v4 tokens in
  `src/index.css`, backed by CSS variables switched with `data-theme`. Controls that sit on photography pin
  `data-theme="dark"`. Original single-colour Figma icons are rendered as CSS masks filled with `currentColor`
  (pixel-identical in dark mode, re-colourable in light mode).
- **Responsive.** ≥1280 px renders the three fixed-height columns of the frame. Below that, a compact top bar
  opens the sidebar and the assistant as drawers (native `<dialog>`), and the page scrolls naturally.
- **Accessibility.** Landmarks and heading hierarchy, radio-group semantics with roving focus for tabs/switchers,
  native modal dialogs (focus trap, Escape, focus restore), labelled icon buttons, visible focus rings,
  `prefers-reduced-motion` support.

## Adding a feature

Keep the domain model, gateway adapter and query hooks together under `src/features/<feature>`. Compose the screen
in `src/pages` and register a lazy import in `src/app/router/routes.tsx`. Put URL builders in `paths.ts` and add
shared navigation entries in `Sidebar.tsx`, which both desktop and compact layouts use.
Wire new remote capabilities through the typed service interface and mode-specific adapter factories. When data
depends on who's signed in, use `sessionQueryKey()` and guard late mutation callbacks against session changes.
Add Slovak and English copy to the typed dictionaries.

## Integration status

| Capability                                            | Status in this frontend                                                                                                                                                                                                                                   |
| ----------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Listings / catalog / detail / categories / drafts     | **Mock** (design listings + mock detail fields; drafts saved to `localStorage`). HTTP adapter with _proposed_ paths.                                                                                                                                      |
| Favourites                                            | **Mock** (entries with save time, persisted to `localStorage`). HTTP adapter with _proposed_ paths.                                                                                                                                                       |
| AI search + search history                            | **Mock** — deterministic keyword + price-cap matching, **no AI inference**; image search returns no results; history and recent result IDs persist across reloads within the browser session, seeded from the design. HTTP adapter with _proposed_ paths. |
| Real-time (messages, notifications, auctions)         | Boundary only (`RealtimeClient`); no-op until `VITE_REALTIME_URL` is set; not consumed by any screen yet.                                                                                                                                                 |
| Authentication / users                                | **Mock** — performs no real authentication: `demo@kapo.sk` signs in with any password, new accounts are accepted, Google sign-in shows an “unavailable” dialog. HTTP adapter with _proposed_ paths (OAuth start URL included).                            |
| Orders & payments, messaging, auctions, notifications | **Not implemented.** Account overview, messages and purchases are guarded routes with placeholder bodies (no designs). Publishing a listing has no design or endpoint yet.                                                                                |

HTTP endpoint paths in `features/*/api/http*.ts` are placeholders marked **PROPOSED**; align them with the real
gateway contracts before enabling `VITE_API_BASE_URL`.

## Design fidelity

Implemented from Figma (desktop frames 1440×952): Home `582:1144`, Listing detail `263:3033`, Categories `206:729`,
Favourites `318:563` / `582:1145`, Saved searches `429:588` / `429:940` / `447:2605` with the history menus
`447:6124/6136/6146`, Sell `495:2353`, Sign-in `173:915` / Registration `173:962` with dialogs `398:636` / `398:640`,
and the Auth field states `173:908`. Details of the Home frame: (sidebar, discovery banner + sort tabs + listing count, 12 listing cards with
favourite toggle and custom scrollbar, AI assistant with mascot, quick actions, example prompt and composer) and the
dialogs _Aukcie_, _Moje inzeráty_, _Nastavenia_, _Pomoc a podpora_, _Žiadne výsledky_. All images and icons are the
original Figma imagery and icons. Large images are encoded as WebP at their original dimensions; the
Figma-resolved Inter and Noto faces are served locally.

Playwright compares eight desktop screens with their Figma renders at 1440×952
(`e2e/home.spec.ts`, `e2e/screens.spec.ts`). At 393×699, Playwright compares seven mobile Figma frames, covering Home, categories,
product details, sign-in, registration, the AI assistant, and search history. The responsive suite exercises the catalog, gallery, seller contact, authentication entry, keyboard focus and overflow
at 1440×952, 1920×1080, 768×1024, 390×844 and 375×812. Sell starts blank and has functional checks for validation and
preview. The Figma frame shows a populated example.

Documented assumptions (smallest reasonable choices where the design gave no data):

- **Light theme palette** — the light variable mode exists in Figma but its values are not exposed by the export;
  the light tokens are derived from the dark palette.
- **English copy** — translated from the Slovak source (the language variable mode values are not exposed).
- **Hover / active states** — not specified; subtle token-based hovers were added, and the active nav item reuses
  the selected-surface + accent colours seen on other frames.
- **Compact layout (< 1280 px)** — the mobile designs inform the navigation, catalog, product detail,
  categories, favourites, search history, sell flow, authentication, and assistant. The tablet view uses the
  shared compact navigation and responsive content layout. The mobile assistant keeps the working example prompt
  below the four quick actions.
- **Quick actions** — only “Pomôcť predať” is linked in the prototype (→ sell). “Nájsť produkt” and “Vyjednať cenu”
  focus the composer; “Vytvoriť sledovanie” opens saved searches.
- **Gallery views** — the exported image fills of the Logitech side/bottom views were 32×32 placeholders, so the
  Figma node renders (`498:3137`, `498:3138`, 247×146) are used instead.
- **Sell form** — the frame shows a filled sample; the form starts empty with example placeholders. “Zobraziť
  náhľad” validates and previews the catalog card; publishing is not designed. The photo remove buttons are added.
- **Filter chips on Home** — opening a category or an AI search shows a removable chip next to the listing count
  so the filtered state can be cleared (not in the frame).
- **Favourites** — “Ďalšie uložené” links to Saved searches; “Vrátiť odstránenie” appears after a removal.
- **Auth** — the prototype only succeeds for `demo@kapo.sk`; wrong credentials use the Auth field error state,
  empty submissions open “Skontroluj prihlasovacie údaje”. “Súkromie” has no destination in the design.
- **Empty categories** — the 11 categories without listings open “Žiadne výsledky” (as in the prototype); the other
  five open the filtered catalog.
- **Account areas** — account overview, messages and purchases have no designs; signed-in users see a labelled
  placeholder (`PendingScreenPage`).

## Known limitations

- Routes and service adapters use separate async chunks. The gateway mode loads its HTTP and WebSocket adapter bundle at startup.
- Re-encoding 28 original Figma raster assets as WebP reduced their combined size from 57.0 MB to 5.1 MB. In
  gateway mode, listing photos come from the Listings service and use its URLs directly.
