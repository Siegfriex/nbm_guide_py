<div align="center">

# MBN GUIDE 공개 재현·근거 저장소

**비정형 문화 기사에서 장소·의미 관계·추천·frontend release까지 이어지는 근거를<br>원문·credential·전체 vector 없이 다시 검증하는 공개 패키지**

[포트폴리오 인덱스](https://github.com/Siegfriex/nbm_guides) ·
[제품 데모](https://mbn-guide-front.vercel.app/) ·
[데이터 고지](DATA_NOTICE.md) ·
[기술적 의사결정](docs/TECHNICAL_DECISIONS.md) ·
[Taxonomy 권위](docs/TAXONOMY_AUTHORITY.md)

</div>

## 이 저장소의 역할

`mbN_GUIDE/nbM_GUIDE_PY`는 실제 Algorithm/Data SSOT이고 이 저장소는
공개 가능한 감사·재현 레이어입니다. 다음을 제공합니다.

- Vercel 배포와 동일한 releaseId의 sanitized JSON bundle
- M7·M8·M9·M12·M14 aggregate gate와 Claim Registry
- geo·semantic·ranking의 소수 공개 sample
- BODY_ONLY similarity와 missing-feature-aware ranking 재현 함수
- Kernel Restart → Run All 가능한 5개 한국어 Notebook
- bytes·SHA-256·row·PK/FK·좌표·secret·README claim 자동 검사

전체 기사 본문, raw HTML, provider raw response, credential, 전체 embedding
vector, model weight와 내부 LLM 기록은 포함하지 않습니다.

## 공개 기준

| 항목 | 공개 검증값 |
| --- | ---: |
| 기사 | <!-- claim:ARTICLE_COUNT -->461<!-- /claim --> |
| frontend Place | <!-- claim:PROJECTED_PLACE_COUNT -->19<!-- /claim --> |
| frontend 장소 추천 | <!-- claim:PROJECTED_RECOMMENDATION_COUNT -->109<!-- /claim --> |
| 관련 기사 관계 | <!-- claim:RELATED_ARTICLE_COUNT -->4610<!-- /claim --> |
| StoryBundle | <!-- claim:STORY_COUNT -->0<!-- /claim --> |
| 제품 taxonomy | <!-- claim:PRODUCT_TAXONOMY_COUNT -->8<!-- /claim --> |

공개 release는 `mbn-guide-701011c9608e4524`, profile은
`MINIMAL_SAFE_RELEASE_V1_1`입니다. 이 release의 source lineage commit
`afe4d57`은 공개 `mbN_GUIDE/nbM_GUIDE_PY` history에 존재합니다. 후속 build
commit `69cb899`은 원격 source branch에 없으므로 source HEAD로 주장하지
않습니다. 대신 sanitized bundle, M14R1 gate와 Vercel 배포 bundle의
releaseId를 함께 검증합니다.

## 장소 검증

| M7 상태 | 값 |
| --- | ---: |
| TourAPI query | <!-- claim:M7_PROVIDER_QUERY_COUNT -->265<!-- /claim --> |
| AUTO_RESOLVED | <!-- claim:M7_RESOLVED_COUNT -->32<!-- /claim --> |
| AMBIGUOUS | <!-- claim:M7_AMBIGUOUS_COUNT -->20<!-- /claim --> |
| NOT_FOUND | <!-- claim:M7_NOT_FOUND_COUNT -->213<!-- /claim --> |

![TourAPI resolution state](docs/images/data/geo_resolution.png)

`ProviderObservation`은 검색 결과이고 `CanonicalPlace`는 내부 검증 객체입니다.
이 둘을 합치지 않았기 때문에 AMBIGUOUS와 NOT_FOUND가 map pin으로 승격되지
않습니다. 공개 Place 19곳은 좌표, `whyItMatters`, article provenance와
제품 category를 모두 가진 projection입니다.

## 고정 Embedding과 의미 관계

| M8/M9 항목 | 값 |
| --- | ---: |
| 기사 제목 vector | <!-- claim:M8_TITLE_VECTOR_COUNT -->461<!-- /claim --> |
| 본문 chunk vector | <!-- claim:M8_BODY_CHUNK_COUNT -->1062<!-- /claim --> |
| 문화 entity vector | <!-- claim:M8_ENTITY_VECTOR_COUNT -->32<!-- /claim --> |
| 차원 | <!-- claim:M8_EMBEDDING_DIMENSION -->1024<!-- /claim --> |
| 기사 간 Top-20 관계 | <!-- claim:M9_ARTICLE_RELATION_COUNT -->9220<!-- /claim --> |
| 기사→entity Top-5 관계 | <!-- claim:M9_ENTITY_RELATION_COUNT -->2305<!-- /claim --> |
| BODY_ONLY Recall@5 | <!-- claim:M9_BODY_RECALL_AT_5 -->1.00<!-- /claim --> |
| BODY_ONLY MRR | <!-- claim:M9_BODY_MRR -->0.897<!-- /claim --> |

![Frozen BGE-M3 vector rows](docs/images/data/embedding_spaces.png)

모델은 `BAAI/bge-m3` revision
`5617a9f61b028005a4858fdac845db406aefb181`로 고정했습니다. 선택 authority는
Human Gold가 아니라 direct geo relation을 이용한 25-query weak Silver
benchmark입니다.

```text
BodySim(i, j) = 0.70 × max(chunk-pair cosine)
              + 0.30 × mean(top-3 chunk-pair cosine)
```

전체 vector는 공개하지 않습니다. 대신 100개 relation sample에 score
component를 보존하여 위 수식을 직접 재계산할 수 있습니다.

## 추천 후보와 frontend projection

| 단계 | 값 |
| --- | ---: |
| M11 후보 | <!-- claim:M11_CANDIDATE_COUNT -->13084<!-- /claim --> |
| M12 내부 Top-K 선택 | <!-- claim:M12_SELECTED_TOPK_COUNT -->7522<!-- /claim --> |

![Public frontend projection](docs/images/data/release_projection.png)

Candidate Retrieval과 Ranking은 다른 grain입니다. M12는 candidate-set별
가중치와 available-feature normalization을 적용하고 C1/C3에만 MMR을
사용합니다. `missing temporal`은 0점이 아니라 분모에서 제외됩니다.

M12의 7,522건을 모두 frontend recommendation으로 강제 변환하지 않았습니다.
현재 frontend enum과 FK가 맞는 장소→장소 추천 109건만 공개했고, 기사→기사
4,610건은 별도 `related_articles.json` 계약으로 전달했습니다.

## 실제 Vercel 화면 증거

| GUIDE 19개 지도 장소 | 장소 detail과 MBN provenance |
| --- | --- |
| ![Vercel GUIDE 화면](docs/images/vercel/guide.png) | ![Vercel 장소 상세](docs/images/vercel/place-detail.png) |

| DISCOVER 관련 기사 | LIVE unavailable state |
| --- | --- |
| ![Vercel DISCOVER 화면](docs/images/vercel/discover.png) | ![Vercel LIVE 화면](docs/images/vercel/live.png) |

2026-08-08에 `https://mbn-guide-front.vercel.app/`를 실제 브라우저로 열어
`/guide`, `/place/place_0001`, `/discover`, `/live`를 캡처했습니다. 배포 bundle
`index-DA6F9xmu.js`에는 releaseId `mbn-guide-701011c9608e4524`와 profile
`MINIMAL_SAFE_RELEASE_V1_1`이 존재합니다. 캡처 SHA와 관찰 항목은
[vercel_evidence.json](data/evidence/vercel_evidence.json)에 있습니다.

## Notebook 실행

```bash
git clone https://github.com/Siegfriex/nbm_guide_py.git
cd nbm_guide_py
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt

python scripts/run_notebooks.py
pytest
PYTHONPATH=src python scripts/verify_public_snapshot.py
PYTHONPATH=src python scripts/check_readme_claims.py
python scripts/check_no_secrets.py
python scripts/check_links.py
```

| 순서 | Notebook | 확인 내용 |
| ---: | --- | --- |
| 00 | [공개 스냅샷 검증](notebooks/00공개스냅샷검증.ipynb) | manifest, SHA, PK/FK, 좌표 |
| 01 | [장소 검증과 지오코딩 증거](notebooks/01장소검증과지오코딩증거.ipynb) | resolution state와 provenance |
| 02 | [임베딩과 의미 관계 검증](notebooks/02임베딩과의미관계검증.ipynb) | BGE-M3 contract와 BODY_ONLY 수식 |
| 03 | [추천 순위화 재현](notebooks/03추천순위화재현.ipynb) | feature contribution과 missing mask |
| 04 | [릴리스 무결성 검증](notebooks/04릴리스무결성검증.ipynb) | bytes/hash/row와 FRONTEND_READY gate |

## 공개 범위와 한계

- Canonical StoryBundle producer가 없어 `stories=[]`입니다.
- CultureEvent 7건은 frontend Event schema가 없어 Place로 강제 변환하지 않았습니다.
- 콘텐츠 locale은 한국어 중심이며 release Place의 EN locale은 없습니다.
- M10의 58개 label은 제품 taxonomy가 아니라 observed editorial weak signal입니다.
- BODY_ONLY 평가의 direct geo Silver query는 25개이고 shared-geo sample은 3개라
  Human relevance 성능으로 일반화하지 않습니다.
- LIVE 화면은 제품 계약과 unavailable state를 보여주지만 실제 LiveSession·Offer
  공급자는 현재 검증 release 범위 밖입니다.

세부 설계 근거는 [기술적 의사결정](docs/TECHNICAL_DECISIONS.md), 세 taxonomy의
권위 차이는 [Taxonomy 권위와 mapping](docs/TAXONOMY_AUTHORITY.md), TourAPI field와
공개 정책은 [TourAPI 근거](docs/TOURAPI_EVIDENCE.md)를 참고하십시오.
