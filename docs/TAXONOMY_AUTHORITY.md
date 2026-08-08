# Taxonomy 권위와 mapping

## 세 층을 합치지 않는 이유

| 층 | Authority | 역할 | 제품 category truth 여부 |
| --- | --- | --- | --- |
| MBN editorial label | `OBSERVED_MBN_EDITORIAL_LABEL` | 제목·bracket의 weak signal | 아니오 |
| TourAPI 분류 | `ContentTypeId`, `lclsSystm1/2/3` | provider 관광 분류 근거 | 아니오 |
| MBN GUIDE Product Taxonomy | `DOCS_PRODUCT_TAXONOMY_V2_1` | GUIDE/DISCOVER 탐색 계약 | 예 |

현재 제품 category는 공연, 전시, 음악, 음식, 뷰티·패션, 방송·미디어, 힐링,
액티비티 8개입니다.

## 공개 release bridge

현재 공개 release는 source pipeline의 `place_product_category_projection_v1.1`을
사용했습니다. 공개 config는 [taxonomy_layers.yaml](../config/taxonomy_layers.yaml)에
요약했습니다.

- provider exact rule은 `ContentTypeId`와 `lcls` prefix가 모두 맞아야 합니다.
- literal name/evidence token은 보조 근거이며 단독 world knowledge로 사용하지 않습니다.
- BGE-M3는 category 후보를 제시할 수 있지만 literal evidence 없이 Place를 승격하지
  않습니다.
- 현재 25 CanonicalPlace 중 19곳은 `RULE_EXACT`, 6곳은 `UNKNOWN`으로 남아 public
  primary Place에서 제외됐습니다.

요청에 언급된 `신분류체계정보 관광타입정보 연계 정의서.xlsx`는 작업 환경에서
발견되지 않았습니다. 따라서 전체 lcls codebook을 추정해 새 mapping으로 만들지
않고, 공개 source commit에 실제로 사용된 rule과 release 결과만 문서화했습니다.
