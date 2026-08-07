# MBN Guide — current state and EDA report

## Snapshot contract

- Branch: `nbM_GUIDE_PY`; working-tree entries at snapshot: 24.
- Core Life survey: 225 articles; bracket-labeled: 102; label-eligible body cohort: 101.
- Body parse: 101/101 rows, 1619 blocks; author status has 12 `not_found` rows.
- Pilot: 20 articles, 462 culture-key candidates, 1 HIGH mappable candidate, 1 provider queue row.

## Readiness gates

- **Source-survey validation — PASS:** 225 rows / label totals / date and duplicate checks pass (`data/80_quality/label_survey_quality_report.json`)
- **Label normalization — PASS:** 102 rows; alias and excluded-label checks pass (`data/80_quality/label_normalization_report.json`)
- **Article-body collection — PASS:** 101/101 article bodies parsed (`data/80_quality/article_body_collection_report.json`)
- **Article-body validation — WARN:** 12 bylines absent; no blocking body failure (`data/80_quality/article_body_validation_report.json`)
- **Pilot parse / local safety — PASS:** 20/20 parsed; local safety gates pass (`data/80_quality/mbn/pilot/pilot_e2e_verdict.json`)
- **Candidate evaluation — BLOCKED:** 20 Gold rows are NOT_REVIEWED; precision/recall withheld (`data/80_quality/mbn/pilot/refinement/gold_review_gate_report.json`)
- **Detector refinement — BLOCKED:** 0 iterations run until reviewed Gold unlocks gate (`data/80_quality/mbn/pilot/refinement/gold_review_gate_report.json`)
- **Provider resolution — LOCAL_ONLY:** provider calls=0; coordinates=0 (`data/80_quality/mbn/pilot/pilot_local_provider_readiness_report.json`)
- **Canonical promotion — NO:** pilot e2e report sets canonicalPromotion=false (`data/80_quality/mbn/pilot/pilot_e2e_verdict.json`)

## Candidate profile

- AREA: 337 total (LOW 318, REVIEW 19, HIGH 0).
- VENUE: 61 total (LOW 22, REVIEW 38, HIGH 1).
- CULTURE_TOPIC: 36 total (LOW 0, REVIEW 36, HIGH 0).
- PRODUCT: 14 total (LOW 13, REVIEW 1, HIGH 0).
- BRAND: 7 total (LOW 7, REVIEW 0, HIGH 0).
- EVENT: 6 total (LOW 6, REVIEW 0, HIGH 0).
- OUTBOUND_LINK: 1 total (LOW 1, REVIEW 0, HIGH 0).

## What the dashboard can and cannot establish

- The charts establish observed row counts, quality-gate state, local candidate distribution, and pilot density.
- Gold is not reviewed, so precision, recall, false-positive rate, and any detector comparison are intentionally not computed.
- Provider calls and coordinates are zero by LOCAL_ONLY design; this is not map/product readiness.
- The primary next gate is human review of the 20-row Gold fixture, including explicit negative-control NONE labels.
