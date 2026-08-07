# Data Scale EDA Report

generated_at: 2026-08-07T15:43:37.754555+00:00

## Git state

- **branch**: nbM_GUIDE_PY
- **HEAD**: 1b34c95
- **dirty file count**: 147

## Overall data/ disk usage

- **total files under data/**: 576
- **total size**: 104.4MB
                zone  files     size
0             00_raw    463   85.4MB
1         10_interim     18  314.3KB
2       20_processed     30   17.8MB
3             30_geo     13  495.1KB
4  50_recommendation      2    7.6KB
5         80_quality     50  406.0KB
6         90_exports      0     0.0B

## Life corpus

- **article_index rows**: 225
- **title_labels rows**: 102
- **article_body rows**: 101
- **article_body_block rows**: 1619
- **raw html files on disk**: 101
- **parseStatus distribution**: {'ok': np.int64(101)}
- **excluded label rows**: 1

Top normalized labels (life):
normalizedBracketToken
Find Dining      24
Health Recipe    20
Style            20
AI기상캐스터          11
Consumer News    11
Mind Note         7
Issue Pick        2
Season Item       1
Travel Trend      1
Travel News       1
반론보도              1
Hotel News        1
진료는 의사에게          1
MBN이 본 신간         1
- **author status distribution**: {'found': np.int64(87), 'not_found': np.int64(12), 'partial': np.int64(2)}

## Culture corpus

- **article_index rows**: 1197
- **title_labels rows**: 360
- **article_body rows**: 360
- **article_body_block rows**: 8499
- **raw html files on disk**: 360
- **parseStatus distribution**: {'ok': np.int64(360)}
- **excluded label rows**: 0

Top normalized labels (culture):
normalizedBracketToken
Movie            31
굿모닝문화            29
Music            28
Tour List        27
Pet              24
Musical          17
Overseas Trip    16
Issue Pick       16
Mind Note        16
Travel           16
Book             15
Cover Story      14
Culture          12
Gallery          11
Travel News      11
Book City        10
MBN이 본 신간         7
Buzz Buzz         6
현장M               6
남도마실              5
- **author status distribution**: {'found': np.int64(282), 'not_found': np.int64(64), 'partial': np.int64(14)}

## Combined life+culture totals

- **total article_index rows (life+culture)**: 1422
- **total labeled rows (life+culture)**: 462
- **total body-parsed-ok rows (life+culture)**: 461
- **total body_block rows (life+culture)**: 10118

## Pilot manifest (original life-only 20-article pilot)

- **rows**: 20

By stratum/pilotRole:
stratum  pilotRole       
S1       POSITIVE_PLACE      6
S2       POSITIVE_PLACE      4
S3       POSITIVE_MIXED      4
S4       POSITIVE_PLACE      3
S5       NEGATIVE_CONTROL    3

## Combined Gold manifest (life+culture, this session's autopilot task)

- **rows**: 30
- **by section**: {'life': np.int64(20), 'culture': np.int64(10)}
- **by pilotRole**: {'POSITIVE_PLACE': np.int64(16), 'POSITIVE_MIXED': np.int64(9), 'NEGATIVE_CONTROL': np.int64(5)}

Full manifest:
        pilotRowId articleId  section          label         pilotRole
0     pilot_row_01   5168194     life    Find Dining    POSITIVE_PLACE
1     pilot_row_02   5180085     life    Find Dining    POSITIVE_PLACE
2     pilot_row_03   5187792     life    Find Dining    POSITIVE_PLACE
3     pilot_row_04   5194018     life    Find Dining    POSITIVE_PLACE
4     pilot_row_05   5202639     life    Find Dining    POSITIVE_PLACE
5     pilot_row_06   5209482     life    Find Dining    POSITIVE_PLACE
6     pilot_row_07   5207975     life   Travel Trend    POSITIVE_PLACE
7     pilot_row_08   5200560     life    Travel News    POSITIVE_PLACE
8     pilot_row_09   5166117     life  Consumer News    POSITIVE_PLACE
9     pilot_row_10   5208065     life  Consumer News    POSITIVE_PLACE
10    pilot_row_11   5179259     life      Mind Note    POSITIVE_MIXED
11    pilot_row_12   5190776     life     Issue Pick    POSITIVE_MIXED
12    pilot_row_13   5187832     life       진료는 의사에게    POSITIVE_MIXED
13    pilot_row_14   5187391     life      MBN이 본 신간    POSITIVE_MIXED
14    pilot_row_15   5210752     life    Season Item    POSITIVE_PLACE
15    pilot_row_16   5193172     life     Hotel News    POSITIVE_PLACE
16    pilot_row_17   5184969     life          Style    POSITIVE_PLACE
17    pilot_row_18   5170666     life  Health Recipe  NEGATIVE_CONTROL
18    pilot_row_19   5210310     life  Health Recipe  NEGATIVE_CONTROL
19    pilot_row_20   5203626     life        AI기상캐스터  NEGATIVE_CONTROL
20  culture_row_01   5167628  culture          Movie    POSITIVE_MIXED
21  culture_row_02   5184287  culture          Music    POSITIVE_MIXED
22  culture_row_03   5206928  culture      Tour List    POSITIVE_PLACE
23  culture_row_04   5194024  culture        Musical    POSITIVE_MIXED
24  culture_row_05   5193266  culture            Pet    POSITIVE_MIXED
25  culture_row_06   5167948  culture  Overseas Trip    POSITIVE_PLACE
26  culture_row_07   5191853  culture        Gallery    POSITIVE_PLACE
27  culture_row_08   5176810  culture           Book    POSITIVE_MIXED
28  culture_row_09   5184387  culture             속보  NEGATIVE_CONTROL
29  culture_row_10   5183296  culture           뉴스추적  NEGATIVE_CONTROL

## Existing AI-panel Silver Gold (pilot_culture_key_gold.csv, life-only 20 articles)

- **rows**: 412
- **reviewStatus distribution**: {'APPROVED': np.int64(412)}
- **expectedKeyType distribution**: {'PRODUCT': np.int64(107), 'VENUE': np.int64(91), 'AREA': np.int64(80), 'BRAND': np.int64(63), 'CULTURE_TOPIC': np.int64(31), 'EVENT': np.int64(24), 'PLACE_POI': np.int64(12), 'NONE': np.int64(3), 'OUTBOUND_LINK': np.int64(1)}
- **expectedShouldMap=true count**: 103

## Autonomous LLM Gold generator progress (this session, in-flight)

- **generator result files persisted to disk so far**: 1
- **note**: 17/18 generator calls (3 variants x 6 chunks) completed this session before hitting the session usage limit; only 1 was persisted to a file before the EDA request interrupted the save loop -- the rest exist only in conversation history and would need to be re-saved or re-run.
- **expected total when complete**: 18 generator calls + 12 verifier calls = 30 LLM calls covering 30 articles

## Local rule-based detector iterations (v1-v4, pre-Autonomous-Gold benchmark)

- **v1 (original 03a pilot) candidate rows**: 462
- **v1 (original 03a pilot) keyType distribution**: {'AREA': np.int64(337), 'VENUE': np.int64(61), 'CULTURE_TOPIC': np.int64(36), 'PRODUCT': np.int64(14), 'BRAND': np.int64(7), 'EVENT': np.int64(6), 'OUTBOUND_LINK': np.int64(1)}
- **culture_key_rules_v2_baseline_replay candidate rows**: 462
- **culture_key_rules_v3_area_lexicon_span_boundary candidate rows**: 266
- **culture_key_rules_v4_context_gate_score_rebalance candidate rows**: 266

Iteration comparison (against AI-panel Silver Gold):
                       ruleVersion  candidateCount  mappableCandidatePrecision  mappableCandidateRecall  areaPrecision  venuePrecision  eventPrecision  negativeControlPassRate  falseMappableCandidateCount  highConfidenceFalsePositiveCount  evidenceCoverage  spanBoundaryFailureCount
0               v2_baseline_replay             462                    0.269231                 0.208955       0.030717        0.269231             0.0                      1.0                           38                                 1               1.0                         0
1    v3_area_lexicon_span_boundary             266                    0.280000                 0.208955       0.725806        0.280000             0.0                      1.0                           36                                 2               1.0                        32
2  v4_context_gate_score_rebalance             266                    0.280000                 0.208955       0.725806        0.280000             0.0                      1.0                           36                                 1               1.0                        32

## Notebooks inventory

                                            notebook  cells  code_cells  has_output
0                        00ProjectStatusAndEDA.ipynb      3           2       False
1                       02aValidateLabelSurvey.ipynb     17           9        True
2                  02bNormalizeEditorialLabels.ipynb     13           7        True
3                       02cIngestCultureCorpus.ipynb     14           7        True
4                 02dBuildCombinedGoldManifest.ipynb      6           5        True
5                       03CollectArticleBodies.ipynb     13           7        True
6            03a1RefineLocalCultureKeyDetector.ipynb     23          11        True
7                 03a2VisualizePilotRefinement.ipynb      3           2       False
8                   03a3PrepareHumanGoldReview.ipynb      2           1       False
9   03aPilotLabeledArticleBodyAndCultureEntity.ipynb     39          20        True
10                    03aValidateArticleBodies.ipynb     17           9        True
11                       03bAuditPilotFindings.ipynb      4           3       False

## src/ modules inventory

- **total .py files under src/**: 39
  - src/__init__.py
  - src/analysis/__init__.py
  - src/analysis/label_survey_eda.py
  - src/analysis/pilot_issue_audit.py
  - src/analysis/pilot_refinement_eda.py
  - src/analysis/project_status_eda.py
  - src/collection/__init__.py
  - src/collection/http_client.py
  - src/collection/mbn_article_collector.py
  - src/geo/__init__.py
  - src/geo/article_relations.py
  - src/geo/entity_canonicalization.py
  - src/geo/entity_resolver.py
  - src/geo/event_candidates.py
  - src/geo/provider_adapter.py
  - src/geo/query_builder.py
  - src/io/__init__.py
  - src/io/hashing.py
  - src/io/parquet_io.py
  - src/io/paths.py
  - src/parsing/__init__.py
  - src/parsing/mbn_article_parser.py
  - src/parsing/mbn_html_fix.py
  - src/parsing/mbn_index_parser.py
  - src/text/__init__.py
  - src/text/admin_region_lexicon.py
  - src/text/block_normalizer.py
  - src/text/clean.py
  - src/text/culture_key_rules.py
  - src/text/culture_key_rules_v3.py
  - src/text/culture_key_rules_v4.py
  - src/text/embedding_input_prep.py
  - src/text/why_it_matters.py
  - src/validation/__init__.py
  - src/validation/autonomous_gold.py
  - src/validation/checks.py
  - src/validation/pilot_evaluation.py
  - src/validation/pilot_quality.py
  - src/validation/readiness_gates.py