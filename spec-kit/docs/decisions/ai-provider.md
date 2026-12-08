# AI model evaluation

Reviewed 27 November 2026. KAPO defaults to its offline SK/EN parser and validated catalog tools. The optional local Ollama adapter handles structured extraction and seller photo proposals. Keeping the offline path as the default avoids model download, inference startup, and quota dependencies for Alpha. The selection for beta remains subject to the requirements and evidence under T040, T061 and T063.

| Candidate | Capability and operating limits | KAPO decision |
| --- | --- | --- |
| Offline SK/EN parser | Budget arithmetic, category and catalog facets, scoped follow-ups. Uses the existing Python runtime and incurs zero inference charges. Language coverage is bounded by the implemented grammar. | Alpha default and fallback on local model failure. |
| Qwen3.5 4B / 2B via Ollama | Apache 2.0 open weights. Text and vision with configurable JSON Schema output. Ollama lists approximate downloads of 3.3 GB and 2.7 GB for the tested quantizations. RAM, latency and throughput depend on quantization, context and hardware. The weights may be used commercially under their license and notices. Slovak marketplace extraction needs local evidence. | Enable per local deployment after the synthetic quality and latency gate. Tool calling remains disabled. [Qwen model card](https://huggingface.co/Qwen/Qwen3.5-4B) · [Ollama model sizes](https://ollama.com/library/qwen3.5) · [Structured output](https://docs.ollama.com/capabilities/structured-outputs) |
| BGE-M3 | MIT multilingual dense embedding model with 1,024 dimensions and published retrieval evaluations. A local runner consumes RAM and CPU or GPU. The query and document use the same version. | Implemented candidate for pgvector hybrid retrieval. [BAAI model card](https://huggingface.co/BAAI/bge-m3) · [Ollama model](https://ollama.com/library/bge-m3) |
| Multilingual E5 Small | MIT 384-dimensional embedding model. The published model card documents query and passage prefixes and multilingual benchmarks. Its smaller vectors save storage and offer a lower-resource candidate. | Revisit if BGE-M3 resource or quality targets fail. The current Ollama embedding adapter expects 1,024 dimensions. [E5 model card](https://huggingface.co/intfloat/multilingual-e5-small) |
| BGE Reranker v2 M3 | Apache 2.0 multilingual cross-encoder that evaluates each query and candidate together. Adds inference proportional to the candidate count. | Deferred until a judged holdout justifies a reranking stage. [Reranker model card](https://huggingface.co/BAAI/bge-reranker-v2-m3) |
| Gemini Developer API free tier | Structured output and multimodal models on selected free SKUs. Quotas vary by project and model. Free-tier data-use terms differ by offering and region, and production capacity is limited. | Synthetic-only candidate pending terms, account setup, and separate approval. [Pricing and data-use table](https://ai.google.dev/gemini-api/docs/pricing) · [Rate limits](https://aistudio.google.com/docs/rate-limits) · [Structured output](https://aistudio.google.com/docs/structured-output) |
| GroqCloud developer plan | Hosted model-dependent structured output and tool support. Account and model limits apply. Review retention and applicable model licenses before any marketplace data transfer. | Synthetic-only candidate pending terms and account setup. [Rate limits](https://console.groq.com/docs/rate-limits) · [Data controls](https://console.groq.com/docs/your-data) |

Model cards report external benchmarks. They do not establish SK/EN extraction or retrieval accuracy for KAPO. Local models have hardware, storage and electricity costs. The evaluation incurred no paid API charges.

## Reproduce

```powershell
$env:PYTHONPATH = 'backend/ai-search;packages/service-support'
.\.venv\Scripts\python.exe scripts/test/evaluate_search.py --multi-turn
.\.venv\Scripts\python.exe scripts/test/evaluate_search.py --model qwen3.5:4b --samples 8 --timeout 30
.\.venv\Scripts\python.exe scripts/test/evaluate_listing_provider.py
.\.venv\Scripts\python.exe scripts/test/evaluate_listing_provider.py --ollama-model qwen3.5:4b --timeout 30
```

The search evaluator runs the production interpretation and retrieval path against SQLite and the labeled synthetic fixture. It compares the existing case-insensitive whole-query title/location match, reports SK and EN separately, and counts returned IDs outside each labeled set and outside approved inventory. Its synthetic titles are derived from the fixture fields. The fixture informed parser development. Use a separate holdout to evaluate generalization.

Use only synthetic images and search messages when comparing models. Record exact extraction, unsupported and incorrect photo proposals, tail latency, and CPU/RAM against the same workloads. Require no unsupported proposals or hard-filter violations before advancing a candidate. T040 also requires operator-approved bilingual quality thresholds and a spending cap before selecting a live vision provider. Public beta requires reviewed retention, data handling and policy evidence.
