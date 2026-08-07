# Pilot finding audit — evidence samples

## Scope and contract

- Input: 03a LOCAL_ONLY pilot candidate and block artifacts; no parser, provider, or candidate state was changed.
- Primary audit targets: AREA suffix-rule collision risk, EVENT confidence, and DOM provenance fidelity.
- Precision/recall remains unavailable: `pilot_culture_key_gold.csv` is NOT_REVIEWED, so this report does not label a candidate as a confirmed false positive.

## Observed facts

- Candidates: 462; AREA: 337; EVENT: 6; EVENT HIGH: 0.
- AREA candidates produced by `E3_AREA`/`E3_ROAD`: 337/337.
- AREA short suffix-collision review flags: 313/337. This is a deterministic review-priority flag, not a human precision metric.
- Block provenance: 372/372 rows retain a `domPathHash`; stored value equals `sha256(sourceSelector|blockIndex)[:16]` for 100.0% of rows.
- No block field stores a DOM XPath/CSS path. The hash is therefore a documented proxy and must not be presented as DOM lineage.

## Fixed samples

- AREA: 39 rows, combining top-frequency mentions, fixed-seed random rows, and an explicit `모아시` anchor when present.
- EVENT: all 6 rows; each is retained because the cohort has few event candidates.
- DOM proxy: 16 rows stratified by `sourceSelector` / block type.

## Interpretation boundary

- The AREA chart makes lexical collisions inspectable; a reviewed Gold fixture is required before publishing numeric AREA precision.
- EVENT zero-HIGH means no current query-eligible EVENT row. It does not prove the absence of real-world events.
- The DOM panel proves current storage is proxy-only. A future parser revision must store a true DOM path per emitted block to close this gap.

## Generated files

- `*_area_sample.csv`, `*_event_sample.csv`, and `*_dom_proxy_sample.csv` are review-ready sample frames with article/block IDs and source context.
- PNG files are descriptive visual summaries of the same immutable input rows.
