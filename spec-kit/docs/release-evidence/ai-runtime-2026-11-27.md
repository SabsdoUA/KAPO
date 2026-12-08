# AI runtime investigation

27 November 2026 · Local Supply Alpha at `http://localhost:8080`

## Reproduction and repair

- Both English mouse searches returned HTTP 200 with zero results. Supplying the Logitech G305 Lilac detail page as active context returned HTTP 404. Marketplace showed this item from its legacy Alpha examples, while the signed Search export contained only approved seller listings. The product type shown in the detail view was also absent from the searchable record.
- The buyer model and embedding tags were empty at runtime. Search used its SK/EN parser and lexical ranking. Accent stripping and the literal PostgreSQL dictionary missed Slovak inflections such as `hernú` versus `herná`.
- Marketplace now exports current local Alpha example rows through a separately scoped signed inventory path and owns the searchable Logitech product type in its catalog data. Search revalidates result versions with Marketplace, preserves the submitted spelling for embeddings and normalizes shared SK/EN product terms for lexical search. The read-only examples are labeled and eligible for contextual lookup, with exact results, recommendations, comparables and alerts confined to approved inventory.
- The Search worker fills missing current-revision vectors. Seller assistance uses explicit draft text and approved asking prices in the `rules` profile. The provider has no tool permissions. Seller vision and completed-sale evidence are outside this verified runtime.

## Runtime and hardware

| Capability | Verified configuration |
| --- | --- |
| Buyer intent | Built-in SK/EN rules parser with an empty generative model tag |
| Search ranking | PostgreSQL lexical and pgvector retrieval with `bge-m3` via private CPU Ollama at `http://ollama:11434` |
| Search projection | 8 approved listings, 12 local catalog examples and 20 current 1,024-dimensional vectors |
| Seller help | `AI_MODEL=rules` using approved Marketplace asking-price evidence |
| Host capacity | Docker engine reports 8 logical CPUs and about 7.7 GiB RAM. Windows reports a Quadro M1000M with 4 GiB VRAM. The local Ollama runner reports 100% CPU. |

Direct warm BGE-M3 requests took approximately 50–173 ms. A cold start and CPU contention produced timeouts, so requests retain the model for 30 minutes and search retains its lexical path. The tested free generative alternatives missed the current eight-second adapter deadline. Qwen3 0.6B failed 11 of 12 cases and extracted no exact criteria. Qwen3.5 0.8B failed all six cases across Slovak and English. These are local adapter measurements on a small synthetic evaluation set.

## Acceptance evidence

| Spec Kit area | Observed result |
| --- | --- |
| FR-006–009 | Playwright exercised approved inventory and strict budget refinement, repeated the English and Slovak mouse searches against the live catalog, and reopened its detail page with the conversation intact. The browser verifies that the sample is unpurchasable. The separate 503 branch uses fault injection to verify preserving prior results. |
| FR-007 | The PostgreSQL integration probe passed with the actual embedding service. It exercised cross-language vector matches and strict price exclusion. |
| FR-014 | A signed-in Chromium session created a private draft through Marketplace and received eight approved asking-price comparables. The known approved catalog desk was returned at its current 3,000-cent asking price. |
| Regression checks | 137 unit, contract, catalog-search and monitoring tests passed. The public Alpha smoke test verified 6 categories and 20 listings, including schemas, media, paging and deep links. API generation and frontend type checks passed. |

The verification data comes from the running local Marketplace database with seeded Alpha listings. Live seller traffic, broader bilingual quality and release-wide load remain outside this verification.
