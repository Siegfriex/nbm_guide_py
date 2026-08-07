# Provider Promotion Integrity Audit

## 1. Executive Verdict

`PROVIDER_PROMOTION_SAFETY_FAIL`. `QUERY_READY` means an LLM-verified, evidence-consistent provider query candidate; it does **not** mean a resolved official place, Google-verified entity, or real-world accuracy.

## 2. Repository / Git Provenance

Branch and HEAD are captured in `repository_snapshot.json`; this audit created only its audit directory and the audit notebook.

## 3. Authority Limitations

Human Gold is unavailable. The 30-article reference is `AUTONOMOUS_LLM_GOLD`; full-corpus verification is `AUTONOMOUS_LLM_ENTITY_VERIFICATION`; Provider execution is `NOT EXECUTED`.

## 4. Gold Lineage Integrity

Distinct-role generator support and agreement recomputation pass; no role-count inflation is observed.

## 5. Full Corpus Cardinality

Eligible articles: 461; extracted mentions: 2901; mappable mentions: 1023.

## 6. Mention / Evidence Integrity

Literal/block/FK checks are in `mention_evidence_integrity_audit.csv`.

## 7. Entity Grouping Integrity

Membership conservation is checked; evidence-only overmerge risk remains a partial-verification concern where explicit branch forms co-occur.

## 8. Verifier Coverage / Independence

Both verifier coverage sets equal the 795-candidate universe. Role/prompt metadata exists, but artifact-only proof that each verifier was blind to the other's transient context is `NOT_IDENTIFIABLE`.

## 9. Correction / Split Integrity

Corrected canonical names are literal-evidence supported. Split parent/child membership conservation passes.

## 10. Adjudicator Routing

Only the deterministic 95-candidate conflict subset was adjudicated; no unexpected IDs appear.

## 11. Query Promotion Integrity

Query-ready: 270. Forbidden types, rejected, abstain, and unverified rule-only candidates are not promoted.

## 12. Query Text Evidence Audit

**Blocking finding:** 196 query rows contain unsupported name or region enrichment under verified-member evidence rules; 194 are unsupported region suffix cases.

## 13. Article–Entity Graph Integrity

Verified relations: 398; broken relation FK/evidence rows: 0.

## 14. Provider Execution Zero Check

Provider calls, provider IDs, lat/lng, and geocoding calls are all 0.

## 15. Embedding Cross-track Preservation

The prior title/body/readiness hashes match the previous manifest; embedding execution is 0.

## 16. Metric Semantics

Recomputed metrics and grains are recorded in `metric_semantics_audit.csv`.

## 17. Manifest / Hash Integrity

Promotion manifest mismatches: 0; audit manifest validation is recorded separately.

## 18. C1–C15 Verdict

See `claim_verdicts.csv`: C10, C14, and C15 are falsified; C4 is partially verified.

## 19. Blocking Defects

Unsupported query-region enrichment makes Provider promotion unsafe without repair.

## 20. Non-blocking Findings

`provider_request_drafts_verified.jsonl` is MISSING, so queue/request-draft parity is not identifiable. Priority semantics are code-defined but lack a standalone configuration contract.

## 21. Final Readiness Decision

PRE_PROVIDER: NOT_READY; PRE_EMBEDDING: PRESERVED.
