# Search and monitoring verification

27 November 2026 · local KAPO Alpha

## Measured retrieval and model behavior

The offline parser ran the production criteria and retrieval code on SQLite with 100 labeled synthetic searches and 40 follow-ups. The title/location baseline used the existing Marketplace substring rule against the same synthetic catalog. The fixture informed the parser and warrants a separate holdout before beta.

| Measure | Offline parser | Manual keyword baseline |
| --- | ---: | ---: |
| Exact initial extraction | 99/100 (SK 49/50, EN 50/50) | — |
| Precision@5, five slots per query | 0.214 | 0.000 |
| Recall@5, including correct empty results | 0.980 | 0.260 |
| NDCG@5, including correct empty results | 0.980 | 0.260 |
| Returned listings outside the labeled exact set | 0 of 107 | — |
| Fabricated or ineligible listing IDs | 0 | — |
| Follow-ups with the labeled exact result set | 38/40 (SK 18/20, EN 20/20) | — |
| Local service-path latency, serial SQLite | p50 11.81 ms, p95 16.15 ms | — |

The tiny synthetic catalog has few relevant listings per query, so Precision@5 includes unused result slots. The unrelated cases in the manual baseline are scored as empty. The time measurement excludes browser, gateway and Marketplace transport and is separate from the 100-user SC-002 target.

Real requests went to Ollama 0.40.18 using a CPU-only Docker runner with 7.68 GiB available to the container. Qwen3.5 4B timed out on 8/8 synthetic SK/EN requests at 30 seconds. Qwen3.5 2B timed out on 4/4 at 20 seconds. These results rule out both models as the default for this host. They provide no extraction-accuracy estimate for the models. No paid API calls were made.

The real BGE-M3 endpoint returned three 1,024-dimensional vectors. The L2 distance from `detský bicykel` to `child's bicycle` was 0.518, and the distance to `solid oak dining table` was 1.119. This is a cross-language smoke test. The BGE score threshold and end-to-end relevance require a judged holdout.

In an isolated PostgreSQL schema, real BGE-M3 vectors retrieved the matching English listing for a Slovak query where lexical search returned no match. The price filter excluded the semantically matching but over-budget listing. The targeted integration test passed in 9.66 seconds, including setup and the other projection/overload assertions.

The deterministic listing-assistance baseline passed 4/6 synthetic text/vision cases with zero unsupported or incorrect proposals. The Qwen3.5 2B vision run also passed 4/6. Both photo-only calls timed out at 12 seconds and returned no proposal. In the full Alpha, the private photo boundary and optional Ollama vision adapter can be configured independently. T040 remains open until operator thresholds and successful vision acceptance are recorded. See the [provider decision](../decisions/ai-provider.md).

## Verification by runtime

- Two Chromium tests ran against the migrated PostgreSQL Alpha at localhost:8080. The live path returned the Marketplace's approved desk fixture, refined an inclusive €30 ceiling to 2,999 cents, labeled the now-over-budget item separately, enforced the 10-success guest allowance across sessions and denied another browser's session. The UI outage response was injected at its HTTP boundary and preserved the previous results and manual search option.
- The native Windows SQLite profile passed a loopback session and turn smoke test at port 18080 while the full Alpha owned 8080. A signed Slovak request returned a 3,000-cent maximum with nine guest turns remaining. This profile had an empty approved supply catalog.
- The rebuilt gateway passed the ordinary Alpha smoke suite over its IPv4 binding, including six categories and 20 listings, image responses, paging, filters, HTTP errors and deep links.
- The full unit, contract and integration run passed 331 tests. It covered PostgreSQL projection, quota concurrency, Kafka, Mailpit and draft privacy. Frontend build, TypeScript, ESLint, generated API checks and account/profile/wishlist tests passed on the host's Node 26.13.0. The documented Node 24 release dispatcher remains separate. Ruff passed on changed Python modules, and strict mypy passed for the shared modules.
- Outstanding acceptance includes an independent bilingual holdout, the two remaining labeled follow-up misses, the 100-user latency run, broad browser accessibility, participant studies, full recommendation history acknowledgement and approved privacy and retention policies.

## Saved-search acceptance

The three Chromium tests passed in 38.7 seconds after the AI/Search and Notifications migrations. The saved-search test rejected unconfirmed creation, replayed an idempotent create, published two synthetic listings with duplicate events, and checked the private inbox. The €299.99 listing produced one notice and its opt-in email reached Mailpit. The €400 listing exceeded the €300 maximum and produced no notice. The test also opened My Searches and paused the monitor. An isolated SQLite test exercised another account's denied update, versioned pause, two active sources for the same owner, terminal deletion and replay deduplication. Semantic alert ranking and the 100-case SC-005 acceptance run remain open.

## Reproduce

Set up the full or native profile using the [local runbook](../local-development.md). Run the following from the workspace root for the full Supply profile.

```powershell
$env:KAPO_TEST_SUPPLY = '1'
.\.venv\Scripts\python.exe -m pytest tests/integration/test_search_index.py tests/integration/test_monitoring.py -q
$env:KAPO_E2E_LIVE_SEARCH = '1'
$env:KAPO_E2E_LIVE_MONITORS = '1'
node frontend/node_modules/@playwright/test/cli.js test tests/e2e/search.spec.ts tests/e2e/saved-searches.spec.ts --workers=1
```

The browser monitor test uses a synthetic local identity and two synthetic published listings. It restores the test email preference and withdraws the synthetic listings through the Marketplace owner after the check. Mailpit acceptance confirms the local SMTP handoff.
