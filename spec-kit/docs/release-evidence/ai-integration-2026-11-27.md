# AI integration audit and delivery plan

27 November 2026 · Feature 001 KAPO Marketplace

## Requirements and implementation

| Spec Kit scope | Audit and implementation status | Verification or dependency |
| --- | --- | --- |
| FR-006–009, FR-036 · T049–T062, T161–T165, T167–T168 | The repository already had versioned criteria, quota ledgers, approved projections, comparison logic and an exact pgvector primitive. The search endpoints, gateway and frontend were disconnected. This work integrates them and adds an offline parser, optional structured local inference, SQLite retrieval, current-revision hydration, scoped comparisons, near matches, outage UX and stale-reservation cleanup. | See the [search evidence](search.md). Views ordering, a separate bilingual holdout, and 100-user concurrency evidence remain open. |
| FR-010, SC-015 · T026, T056, T060, T061, T166 | Existing recommendation code checked consent inside AI/Search. Explicit signed-in listing context can now record a conversation-derived listing signal after separate opt-in. The For You query rechecks live Identity consent and falls back to relevance for guests and unavailable authorization. | Existing PostgreSQL consent tests exercise the recommendation core. Identity purge acknowledgement, Kafka publication from Identity, and browser opt-in/withdrawal cases remain open. |
| FR-013–015 · T036, T039–T046 | Seller drafts, human review and comparative pricing existed. Opt-in Ollama vision can use resized derivatives of validated photos from the exact owner draft, without writing back to it. In Ollama mode price advice uses currently approved asking evidence and labels it accordingly. The fake profile continues to exercise synthetic evidence. | Run the synthetic model harness before enabling. Verified sale ingestion from live Commerce, expanded seller trials, and launch approval remain open. |
| FR-011–012, FR-028 · T094–T104 | Confirmed saved searches support versioned edits, pause/resume and terminal deletion. Kafka publication events run typed and lexical matching. Notifications deduplicate per owner/listing and recheck active sources, current eligibility and opt-in before local delivery. The browser has a private inbox and email preferences. | See the [search and monitoring evidence](search.md). Semantic monitor relevance, missed-event reconciliation beyond broker replay, 100 labeled alert cases and launch-mode delivery remain open. |
| FR-016–017, FR-029, FR-034 · T105–T118 | Messaging and Commerce are service foundations. Private chat, manual offers, opt-in writing/translation, and the cross-service Workspace remain open. | Requires persisted participant and offer state, a private browser journey and confirmed checkout integration. Autonomous bargaining and advanced Workspace execution are Release 2 scope. |
| FR-027, FR-032 · T036, T119–T128 | Moderation already routes submitted revisions to human review and records exact decisions. Runtime automated moderation and appeals remain open. | Requires a reviewed policy, reason codes, adjudication workflow and outage/review evidence. |
| SC-003, SC-004, SC-009–012, SC-015 · T063, T139–T150 | Existing unit and contract checks cover parts of release readiness. Broader human testing, capacity, recovery, consent lifecycle, and legal/privacy gates remain open. | Record a separate holdout, the required participant studies, privacy review, deployed outage tests and load evidence before beta. |

## Implementation sequence and exit checks

1. Audit the approved spec, plan, task and HTTP contract against model, index, service and UI entry points. Record discrepancies against the existing task IDs.
2. Compare local and hosted providers. Run synthetic fixtures through the actual adapter, compare quality and latency, and keep the offline path active until the candidate passes deployment thresholds.
3. Wire Marketplace's signed approved-inventory API, versioned AI/Search projection, Kafka reconciliation and current listing hydration. Verify recovery after older events and withdrawals.
4. Run the conversational entry point through the gateway with guest and account ownership, CSRF, finite timeouts, schema-checked proposals and version preconditions. Verify manual search, alternatives, contextual facts, refinements and exhausted quota.
5. Verify the optional vision and embedding integrations on synthetic data. Record model and prompt versions, resource consumption and output validation.
6. Finish the monitoring and delivery chain, then the private Messaging/Workspace path, then approved moderation automation and appeals. Verify ownership, explicit confirmations, replay and provider failures before enabling each UI action.
7. Complete acceptance and launch evidence, including the 100-user load target, bilingual holdout, retention review and human trials. Mark only fully verified Spec Kit tasks.

## Runtime decisions

- Marketplace owns inventory, revisions and public summaries. Search ranks a scoped projection and re-reads result summaries from Marketplace before committing the turn. If a returned result changed version or disappeared, it is dropped.
- AI/Search owns criteria, model metadata, quotas, projections and signals. The gateway signs the actor and network bucket, verifies browser CSRF and strips input service credentials. Providers return proposals without tool permissions. Exact rows and alternatives come from typed filters and Marketplace facts.
- The full local stack uses PostgreSQL full-text and current-revision pgvector vectors. The native SQLite profile uses the same session and criteria code with bounded lexical retrieval. The Alpha inventory scan is capped at 1,000 rows with a short deadline. A Kafka consumer and periodic owner reconciliation repair missed projection events. Redis was unnecessary for the request path.
- Local inference has bounded concurrency, an explicit connection timeout, a versioned prompt and a deterministic fallback. Listing vectors are cached by listing revision and model tag. Search emits aggregate status and match counts without raw messages or customer identifiers. Search sessions expire after one day and the full profile worker deletes expired state in bounded batches.
- The native launcher binds all services to loopback and keeps separate owner databases under the ignored artifact directory. It runs guest discovery and the catalog. The full Supply profile is required for account, selling, photos, moderation and Kafka workflows.
- Product acceptance and beta work remain tracked in the authoritative task list. This evidence does not change the approved requirements.
