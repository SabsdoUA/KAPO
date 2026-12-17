# KAPO frontend performance check

Measured on 2026-12-16 against the working source, including edits already present before this refactor. The approved snapshot was verified separately and left unchanged.

## Method

Build each revision from frontend with `node node_modules/vite/bin/vite.js build --outDir ../artifacts/perf-before`, changing the output directory to `perf-final` for the second build. Serve with Vite preview on localhost. Use headless Chrome via Playwright, a fresh context per journey, default motion, Slovak, 1440 × 900 desktop or 390 × 900 with 4× CDP CPU slowdown. Alternate desktop and mobile three times per build. Use local assets and intercepted API responses delayed by 60 ms each, with a signed-in synthetic account, empty catalog and dashboard, and a successful empty search. No bandwidth shaping.

Start at Home, wait 500 ms, open the navigation menu when needed, click Account overview, Sell an item, then My listings. Submit “Find desk” from the dashboard. Wait 350 ms after each target appears. Times run from click to the first profile input, editor input, or loaded dashboard section, and from just before Enter to the AI results container. They include browser automation overhead. These small samples describe frontend behavior with fixed responses. They do not measure backend inference or a populated seller inventory.

## Medians

| Metric                       | Desktop before | Desktop after | Mobile before | Mobile after |
| ---------------------------- | -------------: | ------------: | ------------: | -----------: |
| Profile (ms)                 |            111 |           113 |           353 |          331 |
| Create listing (ms)          |             47 |            46 |           228 |          240 |
| My listings (ms)             |             88 |            82 |           171 |          182 |
| AI results (ms)              |            177 |           165 |           333 |          312 |
| API requests                 |             13 |             9 |            13 |            9 |
| Layout shift sum             |        0.00131 |       0.00131 |       0.01923 |      0.00040 |
| Frame intervals over 33.4 ms |              1 |             2 |            16 |           17 |

Layout shift sums exclude entries with recent input and cover the whole journey without CLS session windowing. Frame intervals come from requestAnimationFrame and are a proxy for stalls. They cannot establish exact dropped frames or React render counts. The small timing differences were inconsistent across runs. There was no demonstrated frame-rate improvement.

The initial script, module preloads and stylesheet together changed from 489,261 to 489,338 bytes (149,727 to 149,782 bytes gzip level 6). Profile JS stayed at 9.46 kB and CSS at 8.71 kB. The shared seller chunk went from 51.84 to 51.64 kB JS with 5.86 kB CSS unchanged. My listings reused that chunk after Create listing.

## Findings and checks

- The count arriving on a second row moved the mobile grid. Reserving its place removed most measured shift. Sorting now keeps the same result set visible while fetching, scoped to the current category and query. The existing 180 ms pathname fade remains on main content and respects reduced motion.
- Hidden profile, sell and dashboard artwork cost 1,605,278 bytes per mobile journey. Lazy loading eliminated all three requests. The assistant still shows the images on desktop.
- Category reads fell from four to one through conditional loading and five-minute freshness. Rendering AI matches no longer starts a redundant catalog read. Each search still created one session and submitted one turn.
- Route definitions, dynamic imports, component and CSS references, tests, scripts, backend fixtures and production chunks were checked before removing superseded illustrations. The marketplace fixture still uses 22e50.png. The approved snapshot retains its own copies.
- Playwright covered slow loading, keyboard sorting, Back and Forward, responsive artwork, both languages and themes, reduced motion, draft handling and search. Three selected live journeys used production source assets served through Playwright interception on the isolated test origin with real gateway responses for API calls.
