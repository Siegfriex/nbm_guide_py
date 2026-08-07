# Pilot refinement EDA report

## Decision

- Final verdict is **RULE_BASELINE_STOP**. no iteration met the acceptance gate after 3 iterations; v4 still fails: ['mappableCandidatePrecision_ok', 'highConfidenceFalsePositiveCount_ok', 'spanBoundaryFailureCount_ok']
- The primary acceptance target is mappable-candidate precision ≥ 0.85; observed v2/v3/v4 values are 0.269, 0.280, 0.280.
- Gold has 412 APPROVED rows but provenance is `ai_panel_independent_read`: AI-panel review, not domain-expert human review.

## Measured movement

- AREA precision: 0.031 → 0.726.
- Candidate rows: 462 → 266.
- v4 improves HIGH false positives from 2 (v3) to 1, but candidate and mappable precision remain unchanged from v3.
- EVENT exact-match precision remains 0.000.

## EVENT diagnosis boundary

- The current regex character class `[가-힣A-Za-z0-9]` excludes spaces and `&`; this produces suffix-side spans such as `베이커리페어` from longer Gold mentions containing `카페&`.
- The diagnostic also shows no-candidate cases for event names outside the suffix lexicon (for example `빵트레일런`) and strict-substring mismatches such as a dropped year/location prefix. Therefore the ampersand defect is a confirmed cause, but not the sole explanation for EVENT 0.000.
- The event diagnostic CSV is block-aligned for explanation only. The official evaluation is set-based `(articleId, keyType, canonical mention)`.

## Guardrails

- Provider calls: 0; coordinates generated: 0; approved HIGH candidates: 0.
- No map/product readiness or production-release claim follows from these local artifacts.
