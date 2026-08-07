# MBN GUIDE DATA AUTOPILOT COMPLETION

Run: `run_20260808_pre_api`

## Safety

- Provider calls: 0
- Geocoding calls: 0
- Embedding calls: 0
- Frontend and documentation mutations: 0

## Counts

- sourceLabeledArticleCount: 461
- bodyParsedArticleCount: 461
- entityExtractionEligibleArticleCount: 461
- articlesWithCultureMention: 426
- cultureMentionCount: 2901
- mappableMentionCount: 1023
- localEntityCandidateCount: 795
- queryReadyEntityCount: 0
- eventCandidateCount: 31
- articlesWithoutCultureEntity: 35
- titleEmbeddingInputCount: 461
- bodyChunkInputCount: 1062

## Gate verdicts

- PRE_PROVIDER: `PRE_PROVIDER_READY_WITH_FINDINGS`
- PRE_EMBEDDING: `PRE_EMBEDDING_READY`

## Limitation

Full-corpus rows are rule-v4 candidates only; no rule-only candidate is query-ready until an independent local LLM confirmation stage is executed.
