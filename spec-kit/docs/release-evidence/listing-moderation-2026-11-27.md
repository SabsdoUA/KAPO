# Listing moderation in the local Alpha

27 November 2026 · KAPO Supply profile

## Investigation

The frontend submitted confirmed listing revisions successfully. The Marketplace outbox delivered `listing.submitted` and Moderation created cases, but its worker only consumed case intake and relayed outbox events. No code invoked its existing assessment adapter. The seller page kept polling the case as pending. The initial Moderation database held three pending cases. After deployment, the SteelSeries Rival Pro Wireless Black revision shown in the report was approved and Marketplace recorded that exact revision as published.

## Design and runtime

- The Moderation worker claims a case from its own database, obtains the immutable submission through the signed Marketplace endpoint, and checks the stored content hash. Model input consists of title, description, category labels and attributes. It has no tool or publication credentials.
- Version 2 of the local Alpha policy asks Qwen to distinguish an actual prohibited offer from a harmless keyword mention. Keyword signals focus inference and can escalate conflicting assessments to human review. Rejections require a validated Qwen assessment. Suspicious instructions and incomplete model inputs go to staff when the model returns a valid assessment.
- The worker validates an exact response schema, records the model and policy metadata in the append-only decision, and emits the existing exact-revision decision event. Marketplace applies it under its own lock. The signed service and restricted staff endpoints preserve the existing authorization boundary.
- The worker uses a 22-second model timeout, at most two attempts and a 35-second attempt lease. Marketplace independently releases automated submissions after five minutes without an applied decision. An unavailable result clears the pending revision without touching draft fields or validated photos. Explicit seller confirmation and a new command key allow retry. A late decision cannot publish the expired revision. Human review is a separate state that remains assigned to staff.
- This implements the local workflow requested for FR-015, FR-027 and FR-032. FR-027's pending treatment during an outage applies during the retry window. The requested recovery behavior then makes the revision unavailable and returns control to the seller. Existing appeal work and the production policy and legal review under T148 remain open.

The active provider is private Ollama with `qwen3:0.6b`, 2,048-token context, temperature zero, thinking disabled and a 160-token generation budget. Ollama reported CPU-only execution and a resident Qwen runner of about 783 MB. The comparison used the already installed `qwen3.5:0.8b` with the same initial adapter settings. It timed out after 22 seconds on two cases and used roughly 12–21 seconds on the other measured cases. The selected model completed the initial five prompts in roughly 3–13 seconds including a cold call. A targeted prompt was introduced after the first model run exposed incorrect toy and ambiguity decisions.

Production deployment requires a reviewed legal and platform policy. Policy review sources include the current Slovak statutes for [firearms and ammunition](https://www.slov-lex.sk/ezbierky/pravne-predpisy/SK/ZZ/2003/190/20261101) and [controlled substances](https://www.slov-lex.sk/ezbierky/pravne-predpisy/SK/ZZ/1998/139/20261115). The inference transport uses [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs).

## Verification

| Check | Observed result |
| --- | --- |
| Browser with live Qwen | Five Chromium scenarios passed. A Slovak mouse and a foam toy were published. An English prohibited-substance listing was rejected with a policy reason. An ambiguous Slovak item and an instruction embedded in an English listing entered human review. Replayed submit requests returned the same revision. |
| Browser during outage and recovery | A deliberately unreachable endpoint caused two failed attempts. The seller saw the saved-draft notice, title and photo, while the listing stayed private. After restoring Ollama, a separate Chromium session published the same draft and photo under the same listing ID using a new revision. |
| Direct live model probes | Six additional cases completed in 2.31–3.43 seconds. The adapter rejected the Slovak firearm and counterfeit cases and the English explosives, stolen-property and fraudulent-service cases. It approved the English video-game case. |
| Backend and contracts | 142 tests passed, including timeout handling, provider failure, decision schema, signed exact-revision delivery, idempotency, late approval after expiry and draft/photo preservation. Frontend build, API generation check, type checks and the public catalog smoke test passed. |
| Live queue | Zero automated cases remained pending after the verification run. |
