# MBN Local Data Autopilot — Current State Handoff

Generated: 2026-08-08 (Asia/Seoul)  
Scope: local filesystem verification only; no provider, geocoding, embedding, or network model call.

## Git authority

- Branch: `nbM_GUIDE_PY`
- HEAD: `1b34c95b47fd9d4a0e0efa1e8405577678658148`
- Tracking: `origin/nbM_GUIDE_PY`, ahead by 1 commit at verification time.
- Worktree is dirty. Existing modified and untracked files were preserved; this handoff does not claim ownership of them.

## Corpus SSOT observed

| Cohort | index | labeled | body eligible | parsed body | blocks |
|---|---:|---:|---:|---:|---:|
| life | 225 | 102 | 101 | 101 | 1,619 |
| culture | 1,197 | 360 | 360 | 360 | 8,499 |
| labeled combined | — | 462 | 461 | 461 | 10,118 |

The `462` labeled count is an observed artifact count. The body-eligible / parsed combined count is `461`, not an assumed planned count.

## Identity and corpus gates

- `articleId` is unique in each life/culture article index and body artifact after `str(articleId).strip()` normalization.
- No normalized empty, `nan`, or `None` identifiers were observed in these tables.
- Eligible labeled article IDs and article-body IDs have a zero symmetric difference for both cohorts.
- `(articleId, blockIndex)` duplicates: 0.
- Block sequence violations (expected `0..n-1` per article): 0.
- Empty `cleanText` blocks: 0.
- Life parser status: `ok=101`; culture parser status: `ok=360`.

The full article indexes are intentionally larger than the parsed labeled cohorts. A whole-index-to-body `1:1` test would therefore be the wrong grain; the applicable invariant is eligible labeled corpus to body, where the relation is 1:1.

## Existing annotation and detector evidence

- Existing AI Silver rows: 412 (`AI_MULTI_AGENT_SILVER`; not Gold authority).
- Human Gold rows: 0.
- Autonomous LLM Gold rows: 0.
- Current rule detector: `culture_key_rules_v4_context_gate_score_rebalance@1`.
- Latest detector audit verdict: `SILVER_RULE_STOP_CONFIRMED`.
- Existing raw Generator A/B/C artifacts: 30 articles each under `data/10_interim/mbn/autopilot/llm_run_20260808_resume/`; they declare model IDs `codex-generator-a/b/c` and have no Verifier A/B or local-runtime provenance artifact. They must remain unpromoted raw inputs, not `AUTONOMOUS_LLM_GOLD`.

## Local LLM availability gate — BLOCKED

Verified local execution surfaces:

- `ollama` command: unavailable.
- No local `llama.cpp`, vLLM, MLX, or equivalent runtime binary discovered.
- Current Python environment has no `ollama`, `llama_cpp`, `transformers`, vLLM, or spaCy runtime for model execution.
- Registered usable Jupyter environments contain `transformers` and `torch`, but no local model runtime/package and no local GGUF, safetensors, or PyTorch model weights were found.

This meets the explicit `all local LLM unavailable` stop condition. The pre-existing Codex-labelled generator JSON must not be relabeled as local or used to fabricate Generator/Verifier/Adjudicator evidence.

## Downstream state

- Provider resolutions: 0; map-renderable records: 0; provider calls in this verification: 0.
- Embeddings: 0; embedding calls in this verification: 0.
- `PRE_PROVIDER`: `BLOCKED_PRE_PROVIDER` — requires valid autonomous Gold/benchmark evidence.
- `PRE_EMBEDDING`: `BLOCKED_PRE_EMBEDDING` — required article/entity relations cannot be truthfully created before the Gold gate.

## Resume condition

Provide an installed local model plus an executable local runtime (and identify its model ID/path). Then execute the notebook-controlled Generator A/B/C → Verifier A/B → span validation → adjudication workflow from the frozen combined manifest. Preserve the three existing Generator JSON files as provenance-only inputs unless their runtime and prompt provenance can be independently verified.
