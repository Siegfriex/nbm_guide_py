# 03a.1 Detector Result Verification and Metric Audit

## Label authority

- `labelAuthority = AI_MULTI_AGENT_SILVER`
- `humanGoldAvailable = false`; AI Silver agreement is not final real-world accuracy.

## Claims

- C1 **verified for this AI Silver fixture**: v2/v3/v4 AREA agreement precision is 0.031 / 0.726 / 0.726. Source inspection confirms v2 suffix AREA regex was replaced by v3 exact/alias lexicon lookup.
- C2 **partially verified**: VENUE agreement is 0.269 / 0.280 / 0.280; this supports low Silver agreement, but does not isolate span extraction from lexical coverage as a causal share.
- C3 **partially verified**: deterministic execution confirms `카페&베이커리페어` emits `베이커리페어` (ampersand clipping = True). EVENT 0.0 also includes no suffix-lexicon emissions and strict exact-string failures.
- C4 **verified with scope**: AI Silver articleId loads as int64 and candidates as object/string. Raw typed mention-key intersections are zero, while canonical `str(value).strip()` restores the reported exact key intersections. v3/v4 intentionally have one Silver article with no emitted candidate rows, not a candidate-only ID mismatch.
- C5 **valid with limitations**: exact metrics are normalized set-based agreement, not span-level or semantic equivalence. v2 boundary=0 means boundary check absent, not proven zero invalid spans.
- C6 **SILVER_RULE_STOP_CONFIRMED**: mappable threshold and HIGH-FP zero requirements fail; Human-Gold-based decision remains unavailable.

## Fixture pass rate (all 10 deterministic cases)

| ruleVersion | total | passed | passRate |
| --- | --- | --- | --- |
| v2_baseline_replay | 10 | 3 | 0.3 |
| v3_area_lexicon_span_boundary | 10 | 4 | 0.4 |
| v4_context_gate_score_rebalance | 10 | 4 | 0.4 |

## EVENT fixture exact-span pass rate (7 cases)

| ruleVersion | total | passed | passRate |
| --- | --- | --- | --- |
| v2_baseline_replay | 7 | 1 | 0.14285714285714285 |
| v3_area_lexicon_span_boundary | 7 | 1 | 0.14285714285714285 |
| v4_context_gate_score_rebalance | 7 | 1 | 0.14285714285714285 |

## EVENT A–F contribution audit

| factor | count | denominator | meaning |
| --- | --- | --- | --- |
| A_TRUE_EXTRACTION_FAILURE | 16.0 | 24 | AI Silver EVENT row has no EVENT candidate in the same block |
| B_PARTIAL_ENTITY_DETECTION | 8.0 | 24 | same-block EVENT candidate exists but canonical span differs |
| B_AMPERSAND_SUBSET | 5.0 | 24 | partial same-block rows whose Silver mention contains & |
| C_STRICT_EXACT_EVALUATION_REJECTION | 8.0 | 24 | partial rows scored false by current exact normalized-string metric |
| D_AI_SILVER_ANNOTATION_MISMATCH | nan | 24 | not measurable without Human Gold |
| E_KEY_TYPE_CONFUSION_CONTEXT | 13.0 | 24 | no EVENT candidate but another candidate type exists in same block; not proof of causal confusion |
| F_ARTICLEID_JOIN_BUG_AFTER_NORMALIZATION | 0.0 | 24 | normalized article IDs are compared as strings; no residual ID-type mismatch explains the recomputation |
| EXACT_EVENT_MATCH | 0.0 | 24 | same-block exact normalized EVENT match |

## Boundary audit

| ruleVersion | boundaryCheckImplemented | candidateRows | invalidSpanDetectedCount | invalidSpanEmittedAsCandidateCount | invalidSpanPromotedToHighCount | highCandidateWithInvalidSpanCount | auditInterpretation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| v2_baseline_replay | False | 462 | 0 | 0 | 0 | 0 | v2 lacks a boundary field. v3/v4 emit rows flagged invalid; source _make_candidate demotes invalid HIGH, but v3 deduplicate_mentions recomputes HIGH without boundary recheck (observed v3 invalid HIGH=1). v4 rescoring restores demotion. |
| v3_area_lexicon_span_boundary | True | 266 | 32 | 32 | 1 | 1 | v2 lacks a boundary field. v3/v4 emit rows flagged invalid; source _make_candidate demotes invalid HIGH, but v3 deduplicate_mentions recomputes HIGH without boundary recheck (observed v3 invalid HIGH=1). v4 rescoring restores demotion. |
| v4_context_gate_score_rebalance | True | 266 | 32 | 32 | 0 | 0 | v2 lacks a boundary field. v3/v4 emit rows flagged invalid; source _make_candidate demotes invalid HIGH, but v3 deduplicate_mentions recomputes HIGH without boundary recheck (observed v3 invalid HIGH=1). v4 rescoring restores demotion. |

## Safety

- HIGH rows audited: 18; supported by exact AI Silver key and valid boundary: 13; query-ready: 0 by audit policy.

## Canonical quality report

- `EXPECTED_REFRESH`: Only executionTimestamp changed; coverage, counts, warnings, and qualityStatus are unchanged. The validation refresh timestamp precedes the 03a.1 final refinement timestamp.

## Next

- Obtain Human Gold review before any real-world rule decision; then consider a targeted regex patch only if the defect generalizes beyond this 20-article AI Silver fixture.
